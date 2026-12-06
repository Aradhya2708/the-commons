"""Host The Commons on one port: the API, the website, the game UI and the docs.

This is the deployment entry point (Docker, Hugging Face Spaces, Render, a VPS).
The engine itself is unchanged: requests under /api/ go to the same handler as
`python run.py`; everything else is the website in clients/web/.

    python serve.py                     then open http://localhost:7860

Configuration is by environment variable, so a hosting service can set it:

    PORT                   port to listen on (default 7860, the Hugging Face default)
    HOST                   interface (default 0.0.0.0)
    COMMONS_ADMIN_TOKEN    researcher token; generated and printed if unset.
                           Set it yourself on a server so it survives restarts.
    COMMONS_JOIN_CODE      opens joining with this code (6+ characters). Unset: joining
                           stays as it was (closed in a new world).
    COMMONS_PUBLIC_JOIN    "1" (default when a join code is set) shows the code on the
                           landing page, so anyone can join; "0" keeps it private.
    COMMONS_MAX_PLAYERS    most living people a world may hold before joining refuses (default 60)
    COMMONS_JOINS_PER_HOUR joins allowed per visitor address per hour (default 6)
    COMMONS_DB             database file (default data/world.sqlite3)
    COMMONS_CONFIG         world config (default config/world.json)
    COMMONS_TITLE          name shown on the landing page (default "The Commons")
    COMMONS_REPO_URL       where the code lives, for "run your own" instructions
    COMMONS_NO_RECORD      "1" to skip storing frames for replay (saves disk; disables spectating)
    COMMONS_SPECTATE_DELAY ticks the public spectator view runs behind the world
                           (default 512, half a day); "live" for none; "off" disables
                           public spectating
    COMMONS_SPECTATE_NAMES "1" shows people's names to public spectators (default hidden)

Public spectating (no token needed): GET /api/v1/public/map and
/api/v1/public/frames?from=T&count=N give recorded true frames, but only up to
the delay ago, so watching cannot help anyone playing now. People appear by face
only: internal ids and private events are removed, and names unless shown.
GET /api/v1/public/conversations?agent=FACE[&with=FACE|nobody][&version=V] lists
who someone has spoken with, or one conversation, under the same delay and naming rules.

What the public sees can be changed while the world runs, by the researcher:
    GET  /api/v1/public/settings   {"spectate": bool, "delay": ticks, "names": bool}
    POST /api/v1/public/settings   same fields, any subset; needs the researcher token
The researcher's choice is kept next to the database, so it outlives restarts
(on hosts whose disk does) and overrides the environment.

Site routes:
    /             landing page             /world     the game (watch, play, god)
    /docs         API guide for builders   /agent.md  instructions an AI agent can follow
    /site.json    title, join code if public, links
    /sdk/commons_client.py  the one-file Python client
"""
import hmac
import json
import mimetypes
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs
from commons.app import conversations, server
from commons.rules import RuleError
from commons.senses.observation import faces, mask
from commons.state import living

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'clients' / 'web'
SDK = ROOT / 'sdk'
PAGES = {'/': 'home.html', '/world': 'index.html', '/docs': 'docs.html'}
FILES = {'/agent.md': (WEB / 'agent.md', 'text/markdown; charset=utf-8'),
         '/sdk/commons_client.py': (SDK / 'commons_client.py', 'text/x-python; charset=utf-8'),
         '/sdk/example_agent.py': (SDK / 'example_agent.py', 'text/x-python; charset=utf-8')}
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('text/markdown', '.md')


def settings():
    env = os.environ.get
    code = env('COMMONS_JOIN_CODE') or None
    return SimpleNamespace(
        port=int(env('PORT', '7860')), host=env('HOST', '0.0.0.0'),
        db=env('COMMONS_DB', str(ROOT / 'data' / 'world.sqlite3')),
        config=env('COMMONS_CONFIG', str(ROOT / 'config' / 'world.json')),
        join_code=code, public_join=bool(code) and env('COMMONS_PUBLIC_JOIN', '1') != '0',
        max_players=int(env('COMMONS_MAX_PLAYERS', '60')),
        joins_per_hour=int(env('COMMONS_JOINS_PER_HOUR', '6')),
        title=env('COMMONS_TITLE', 'The Commons'),
        repo_url=env('COMMONS_REPO_URL', '<the project repository URL>'),
        no_record=env('COMMONS_NO_RECORD') == '1',
        spectate_delay=spectate_delay(env('COMMONS_SPECTATE_DELAY', '512')),
        spectate_names=env('COMMONS_SPECTATE_NAMES') == '1')


def spectate_delay(text):
    """'off' -> None (no public view), 'live' -> 0, otherwise ticks."""
    text = text.strip().lower()
    return None if text == 'off' else 0 if text == 'live' else max(0, int(text))


class JoinLimiter:
    """At most `per_hour` joins per visitor address in any rolling hour."""

    def __init__(self, per_hour):
        self.per_hour, self.seen, self.lock = per_hour, defaultdict(deque), threading.Lock()

    def allow(self, address):
        now = time.monotonic()
        with self.lock:
            times = self.seen[address]
            while times and now - times[0] > 3600:
                times.popleft()
            if len(times) >= self.per_hour:
                return False
            times.append(now)
            return True


def spectator_frame(frame, mapping, names=False):
    """A recorded true frame made fit for the public: faces instead of ids, no private
    events, and no names unless the researcher shows them."""
    agents = frame['agents'] if names else [a | {'name': None} for a in frame['agents']]
    return mask({**frame, 'agents': agents, 'events': []}, mapping)


def unnamed(result):
    """A conversation listing with every name removed (the host hides names)."""
    result = dict(result)
    if 'name' in result:
        result['name'] = None
    if 'names' in result:
        result['names'] = {}
    if 'partners' in result:
        result['partners'] = [p | {'name': None} for p in result['partners']]
    return result


class PublicView:
    """What public spectators see; the researcher may change it while the world runs."""

    def __init__(self, site):
        self.path = Path(site.db).with_suffix('.public.json') if site.db else None
        self.spectate = site.spectate_delay is not None
        self.delay = site.spectate_delay if self.spectate else 512
        self.names = bool(getattr(site, 'spectate_names', False))
        if self.path and self.path.is_file():
            try:
                self.update(json.loads(self.path.read_text()), save=False)
            except (ValueError, TypeError):
                pass                                    # a damaged file: keep the environment's choice

    def settings(self):
        return {'spectate': self.spectate, 'delay': self.delay, 'names': self.names}

    def update(self, data, save=True):
        if not isinstance(data, dict) or not set(data) <= {'spectate', 'delay', 'names'}:
            raise ValueError('Send any of: spectate (true/false), delay (ticks), names (true/false)')
        for key in ('spectate', 'names'):
            if key in data and not isinstance(data[key], bool):
                raise ValueError(f'{key} must be true or false')
        if 'delay' in data and (not isinstance(data['delay'], int) or isinstance(data['delay'], bool)
                                or not 0 <= data['delay'] <= 1_000_000):
            raise ValueError('delay must be a whole number of ticks, 0 or more')
        self.spectate = data.get('spectate', self.spectate)
        self.delay = data.get('delay', self.delay)
        self.names = data.get('names', self.names)
        if save and self.path:
            self.path.write_text(json.dumps(self.settings()))
        return self.settings()


def site_handler(service, site):
    Engine = server.handler_for(service, allowed_origins=())
    limiter = JoinLimiter(site.joins_per_hour)
    view = PublicView(site)
    public = {'title': site.title, 'join_code': site.join_code if site.public_join else None,
              'api': '/api/v1', 'docs': '/docs', 'agent_instructions': '/agent.md',
              'client': '/sdk/commons_client.py', 'repo': site.repo_url}

    class Handler(Engine):
        server_version = 'TheCommons'
        sys_version = ''

        def visitor(self):
            forwarded = self.headers.get('X-Forwarded-For', '')
            return forwarded.split(',')[0].strip() or self.client_address[0]

        def handle_request(self):
            path = self.path.split('?', 1)[0]
            if path.startswith('/api/v1/public/'):
                return self.spectate(path)
            if path.startswith('/api/'):
                if self.command == 'POST' and path == '/api/v1/join':
                    if not limiter.allow(self.visitor()):
                        return self.respond(429, {'error': 'Too many joins from here; try again later'})
                    with service.store.transaction() as db:
                        crowd = len(living(service.store.read(db)))
                    if crowd >= site.max_players:
                        return self.respond(429, {'error': 'This world is full right now'})
                return super().handle_request()
            if self.command != 'GET':
                return self.respond(405, {'error': 'Only GET outside /api/'})
            if path == '/site.json':
                return self.respond(200, public)
            if path == '/engine.json':                    # the game UI talks to this same origin
                return self.respond(200, {'engine': ''})
            if path == '/agent.md':
                return self.instructions()
            if path in FILES:
                return self.file(*FILES[path])
            if path.rstrip('/') in PAGES or path == '/':
                return self.file(WEB / PAGES.get(path.rstrip('/') or '/', 'home.html'), 'text/html; charset=utf-8')
            target = (WEB / path.lstrip('/')).resolve()
            if WEB.resolve() not in target.parents or not target.is_file():
                return self.file(WEB / 'home.html', 'text/html; charset=utf-8', code=404)
            self.file(target, mimetypes.guess_type(target.name)[0] or 'application/octet-stream')

        def spectate(self, path):
            admin = os.environ['COMMONS_ADMIN_TOKEN']
            if path == '/api/v1/public/settings':
                return self.public_settings(admin)
            if self.command != 'GET':
                return self.respond(405, {'error': 'Only GET here'})
            if not view.spectate or not service.record_frames:
                return self.respond(404, {'error': 'Public spectating is off in this world'})
            delay = view.delay
            if path == '/api/v1/public/map':
                return self.respond(200, service.world_map(admin) | {'delay': delay})
            if path == '/api/v1/public/conversations':
                return self.public_conversations(admin, delay)
            if path != '/api/v1/public/frames':
                return self.respond(404, {'error': 'Route not found'})
            query = dict(part.split('=', 1) for part in self.path.partition('?')[2].split('&') if '=' in part)
            try:
                start, count = int(query.get('from', 0)), min(256, int(query.get('count', 64)))
            except ValueError:
                return self.respond(400, {'error': 'from and count must be integers'})
            with service.store.transaction() as db:
                state = service.store.read(db)
            newest = state['tick'] - delay
            if start > newest:
                return self.respond(200, {'frames': [], 'newest': newest, 'delay': delay})
            record = service.recorded_frames(admin, max(0, start), max(1, min(count, newest - start + 1)))
            mapping = faces(state)
            shown = [spectator_frame(f, mapping, view.names) for f in record['frames'] if f['t'] <= newest]
            return self.respond(200, {'frames': shown, 'first': record['first'], 'newest': newest,
                                      'delay': delay})

        def public_conversations(self, admin, delay):
            """Who someone spoke with (or one conversation), as of the public delay, by face."""
            query = parse_qs(self.path.partition('?')[2])
            log = service.speech
            log.refresh()
            mapping = log.faces()
            by_face = {face: identity for identity, face in mapping.items()}
            agent, partner = by_face.get(query.get('agent', [''])[0]), query.get('with', [None])[0]
            if partner not in (None, conversations.NOBODY):
                partner = by_face.get(partner, '')
            if agent is None or partner == '':
                return self.respond(404, {'error': 'No such person'})
            naming = f'.{int(view.names)}'                  # showing or hiding names changes the answer too
            seen = query.get('version', [''])[0]
            try:
                result = service.conversations(admin, agent, partner, until=log.tick - delay,
                                               version=seen[:-len(naming)] if seen.endswith(naming) else None)
            except RuleError as error:
                return self.respond(400, {'error': str(error)})
            if not view.names:
                result = unnamed(result)
            return self.respond(200, mask(result | {'version': result['version'] + naming}, mapping))

        def public_settings(self, admin):
            if self.command == 'GET':
                return self.respond(200, view.settings() | {'recording': service.record_frames})
            if self.command != 'POST':
                return self.respond(405, {'error': 'GET or POST'})
            if not hmac.compare_digest((self.token() or '').encode(), admin.encode()):
                return self.respond(401, {'error': 'Changing what the public sees needs the researcher token'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096:
                    raise ValueError('Send a small JSON object')
                return self.respond(200, view.update(json.loads(self.rfile.read(length))))
            except ValueError as error:
                return self.respond(400, {'error': str(error)})

        def origin(self):
            scheme = self.headers.get('X-Forwarded-Proto', 'http').split(',')[0].strip()
            return f"{scheme}://{self.headers.get('X-Forwarded-Host') or self.headers.get('Host', 'localhost')}"

        def instructions(self):
            """agent.md with this world's own address and join code filled in."""
            code = (f'`{site.join_code}` (public)' if site.public_join else
                    '**ask** your person for it; the world\'s host shares it.')
            text = FILES['/agent.md'][0].read_text(encoding='utf-8')
            text = (text.replace('{{WORLD_URL}}', self.origin()).replace('{{JOIN_CODE_LINE}}', code)
                    .replace('{{REPO_URL}}', site.repo_url))
            self.send_body(200, text.encode('utf-8'), FILES['/agent.md'][1])

        def file(self, target, mime, code=200):
            self.send_body(code, target.read_bytes(), mime, cache='vendor' in str(target) or 'assets' in str(target))

        def send_body(self, code, body, mime, cache=False):
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'public, max-age=300' if cache else 'no-cache')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)

        do_GET = handle_request
        do_POST = handle_request

    return Handler


def main():
    site = settings()
    if site.join_code and not 6 <= len(site.join_code) <= 128:
        raise SystemExit('COMMONS_JOIN_CODE must be 6-128 characters')
    generated = not os.environ.get('COMMONS_ADMIN_TOKEN')
    os.environ.setdefault('COMMONS_ADMIN_TOKEN', secrets.token_urlsafe(24))
    Path(site.db).parent.mkdir(parents=True, exist_ok=True)
    args = SimpleNamespace(db=site.db, config=site.config, host='127.0.0.1', port=0,
                           allow_origin=[], no_record=site.no_record)
    engine_server, clock, service = server.start(args)       # engine + clock (its own port is unused)
    engine_server.server_close()
    if site.join_code:
        service.set_admission(os.environ['COMMONS_ADMIN_TOKEN'], {'code': site.join_code})
    http = server.LocalServer((site.host, site.port), site_handler(service, site))
    print(f'{site.title}: http://localhost:{site.port}   (API at /api/v1, docs at /docs)', flush=True)
    print('Joining: ' + ('open, code shown on the landing page' if site.public_join else
                         'open with a private code' if site.join_code else 'closed (set COMMONS_JOIN_CODE)'), flush=True)
    if generated:
        print('Researcher token (set COMMONS_ADMIN_TOKEN to keep one across restarts):', flush=True)
        print(os.environ['COMMONS_ADMIN_TOKEN'], flush=True)
    server.serve(http, clock, service)


if __name__ == '__main__':
    main()
