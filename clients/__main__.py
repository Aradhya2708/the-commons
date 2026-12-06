"""Serve one client's static files on a local port, pointed at an engine.

The only dynamic file is /engine.json, which tells the client where the engine's
API is. Everything else is read from the client's folder; nothing outside it is
served. Stop with Ctrl+C; the engine keeps running.
"""
import argparse
import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from commons.app.server import LocalServer

HERE = Path(__file__).resolve().parent
CLIENTS = sorted(p.name for p in HERE.iterdir() if p.is_dir() and (p / 'index.html').exists())
mimetypes.add_type('text/javascript', '.js')


def handler_for(folder, engine):
    folder = folder.resolve()
    settings = json.dumps({'engine': engine.rstrip('/')}).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split('?', 1)[0]
            if path == '/engine.json':
                return self.send(200, settings, 'application/json')
            target = (folder / path.lstrip('/')).resolve()
            if target.is_dir():
                target = target / 'index.html'
            if folder not in target.parents or not target.is_file():
                return self.send(404, b'Not found', 'text/plain')
            mime = mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
            self.send(200, target.read_bytes(), mime)

        def send(self, code, body, mime):
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    return Handler


def start(client, engine, host='127.0.0.1', port=8080):
    """Serve a client in a background thread; returns the server (call shutdown() to stop)."""
    if client not in CLIENTS:
        raise SystemExit(f'Unknown client {client!r}; choose from {", ".join(CLIENTS)}')
    try:
        server = LocalServer((host, port), handler_for(HERE / client, engine))
    except OSError as error:
        raise SystemExit(f'Cannot serve the {client} on {host}:{port} ({error.strerror}). Try --port.')
    threading.Thread(target=server.serve_forever, name=f'client-{client}', daemon=True).start()
    print(f'The Commons {client}: http://{host}:{port}  (engine {engine})', flush=True)
    return server


def main():
    p = argparse.ArgumentParser(description='Serve a Commons user interface (optional; the engine runs without it)')
    p.add_argument('client', choices=CLIENTS)
    p.add_argument('--engine', default='http://127.0.0.1:8000')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8080)
    args = p.parse_args()
    server = start(args.client, args.engine, args.host, args.port)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == '__main__':
    main()
