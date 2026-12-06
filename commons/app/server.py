"""Local HTTP adapter: the engine's only door. It serves the API and nothing else.

UIs are separate programs (clients/) that talk to this API, started only when
someone wants to look. The engine runs the same with or without them.

Run headless with:  python -m commons.app.server   (or python run.py)

Routes (all under /api/v1):
    GET  health                      anyone
    GET  world, events?after=N       an agent (its own senses) or anonymous
    GET  frame, stream               an agent: its own view, now / live (players)
    POST join                        anyone with the join code: a new agent and its credential
    POST actions, agents/claim       an agent
    GET  research/world, research/events?after=N
    GET  research/map                static terrain and time units, for viewers
    GET  research/frame              the current true frame
    GET  research/frames?from=T&count=N   recorded frames, for replay
    GET  research/stream             live true frames as server-sent events
    GET  research/conversations?agent=ID[&with=ID|nobody][&version=V]   who someone spoke with / one thread
    GET/POST research/admission      is joining open / open it with {"code"} or close with {"code": null}
    POST research/god                intervene, e.g. {"power": "speak", "x": 3, "y": 4, "text": "..."}
    POST agents, clock, clock/step   admit by hand; tick_seconds / paused; one tick while paused

Credentials go in an `Authorization: Bearer` header, never in a URL. Browsers on
this machine (localhost origins) may call the API from another port, so a UI can
be served by any local static server; `--allow-origin` adds others (for a UI
hosted elsewhere, e.g. online play; put the engine behind TLS first).
"""
import argparse
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from ..config import load_config
from .service import Service, Unauthorized
from ..rules import RuleError
from .clock import SimulationClock

ROOT = Path(__file__).resolve().parents[2]
LOCAL_ORIGIN = re.compile(r'^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?$')
STREAM_HEARTBEAT_SECONDS = 15


class LocalServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second server bind a port already in use and
    # silently share it; refuse instead, so "port taken" is an error you can see.
    allow_reuse_address = os.name != "nt"


def handler_for(service, allowed_origins=()):
    allowed_origins = set(allowed_origins)

    class Handler(BaseHTTPRequestHandler):
        # ---- response helpers -------------------------------------------------------

        def cors(self):
            origin = self.headers.get("Origin", "")
            if LOCAL_ORIGIN.match(origin) or origin in allowed_origins:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")

        def respond(self, code, data):
            body = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.cors()
            self.end_headers()
            self.wfile.write(body)

        def query(self, parsed, name, default):
            return int(parse_qs(parsed.query).get(name, [default])[0])

        def token(self):
            auth = self.headers.get("Authorization", "")
            return auth[7:] if auth.startswith("Bearer ") else None

        # ---- routes -----------------------------------------------------------------

        def dispatch(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            token = self.token()
            research = "/research/" in path
            if self.command == "GET":
                if path == "/api/v1/health":
                    return self.respond(200, {"status": "ok", "api_version": 1})
                if path in ("/api/v1/world", "/api/v1/research/world"):
                    return self.respond(200, service.read(token, researcher=research))
                if path in ("/api/v1/events", "/api/v1/research/events"):
                    after = self.query(parsed, "after", 0)
                    if after < 0:
                        raise RuleError("after must be nonnegative")
                    return self.respond(200, service.read(token, after, research))
                if path == "/api/v1/research/map":
                    return self.respond(200, service.world_map(token))
                if path == "/api/v1/research/frame":
                    return self.respond(200, service.current_frame(token))
                if path == "/api/v1/research/frames":
                    return self.respond(200, service.recorded_frames(
                        token, self.query(parsed, "from", 0), self.query(parsed, "count", 256)))
                if path == "/api/v1/research/conversations":
                    query = parse_qs(parsed.query)
                    return self.respond(200, service.conversations(
                        token, query.get("agent", [""])[0], query.get("with", [None])[0],
                        version=query.get("version", [None])[0]))
                if path == "/api/v1/research/stream":
                    return self.stream(service.current_frame(token))
                if path == "/api/v1/frame":
                    return self.respond(200, service.player_view(token)[1])
                if path == "/api/v1/stream":
                    identity, first = service.player_view(token)
                    with service.broadcast.watch(identity):
                        return self.stream(first, identity)
                if path == "/api/v1/research/admission":
                    return self.respond(200, service.admission(token))
            elif self.command == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    return self.respond(413, {"error": "Provide a JSON body of at most 16384 bytes"})
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise RuleError("JSON body must be an object")
                if path == "/api/v1/agents":
                    return self.respond(201, service.register(token, data))
                if path == "/api/v1/actions":
                    return self.respond(200, service.command(token, data))
                if path == "/api/v1/agents/claim":
                    return self.respond(200, service.claim(token, data))
                if path == "/api/v1/clock":
                    return self.respond(200, service.configure_clock(token, data))
                if path == "/api/v1/clock/step":
                    return self.respond(200, service.step(token))
                if path == "/api/v1/join":
                    return self.respond(201, service.join(data))
                if path == "/api/v1/research/admission":
                    return self.respond(200, service.set_admission(token, data))
                if path == "/api/v1/research/god":
                    return self.respond(200, service.intervene(token, data))
            self.respond(404, {"error": "Route not found"})

        def stream(self, first, viewer=None):
            """Server-sent events: the current frame at once, then each new one (the
            true frame, or one agent's view). A comment line every few seconds keeps
            idle connections open. The caller has already checked the credential."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.cors()
            self.end_headers()
            self.close_connection = True
            frame, sent = first, -1
            try:
                while True:
                    if frame is not None:
                        self.wfile.write(b"data: " + json.dumps(frame, separators=(",", ":")).encode() + b"\n\n")
                        sent = frame["t"]
                    else:
                        self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
                    if service.broadcast.closed:
                        return
                    frame = service.broadcast.next_after(sent, viewer, STREAM_HEARTBEAT_SECONDS)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return                                      # the viewer went away

        def handle_request(self):
            try:
                self.dispatch()
            except Unauthorized as error:
                self.respond(401, {"error": str(error)})
            except (RuleError, ValueError, TypeError, KeyError) as error:
                self.respond(400, {"error": str(error)})
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception:
                self.log_error("Internal request failure")
                self.respond(500, {"error": "Internal server error"})

        def do_OPTIONS(self):
            """CORS preflight for browsers on this machine."""
            self.send_response(204)
            self.cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format, *args):
            pass                                            # keep the console for the clock and errors

        do_GET = handle_request
        do_POST = handle_request

    return Handler


def parser():
    p = argparse.ArgumentParser(description="The Commons research world (headless engine)")
    p.add_argument("--config", default=str(ROOT / "config" / "world.json"))
    p.add_argument("--db", default=str(ROOT / "commons-v4.sqlite3"))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--allow-origin", action="append", default=[], metavar="URL",
                   help="also let browsers on this origin call the API (repeatable), e.g. https://play.example.org")
    p.add_argument("--no-record", action="store_true",
                   help="do not store per-tick frames (no replay later; live viewing still works)")
    return p


def start(args):
    """Start the engine and its clock; returns (http_server, clock, service)."""
    token = os.environ.get("COMMONS_ADMIN_TOKEN")
    if not token:
        raise SystemExit("Set COMMONS_ADMIN_TOKEN before starting the server")
    service = Service(args.db, load_config(args.config), token, record_frames=not args.no_record)
    try:
        server = LocalServer((args.host, args.port), handler_for(service, args.allow_origin))
    except OSError as error:
        raise SystemExit(f"Cannot listen on {args.host}:{args.port} ({error.strerror}). Is another engine running? Try --port.")
    clock = SimulationClock(service)
    clock.start()
    print(f"The Commons engine: http://{args.host}:{args.port}/api/v1  "
          f"(frames {'recorded' if service.record_frames else 'not recorded'})", flush=True)
    return server, clock, service


def serve(server, clock, service):
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.broadcast.close()
        clock.stop()
        server.server_close()


def main(argv=None):
    serve(*start(parser().parse_args(argv)))


if __name__ == "__main__":
    main()
