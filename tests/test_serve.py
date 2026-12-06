"""The one-port host (serve.py): website routes, public spectating, join limits.

The host only wraps the engine's handler, so these tests check what it adds:
pages and files, the delayed nameless spectator feed, and the guards on joining.
"""
import json
import os
import threading
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import serve
from commons.app.server import LocalServer
from support import WorldCase


def site(**changes):
    values = dict(port=0, host='127.0.0.1', db='', config='', join_code='open-sesame', public_join=True,
                  max_players=60, joins_per_hour=6, title='Test World', repo_url='https://example.org/commons',
                  no_record=False, spectate_delay=4)
    return SimpleNamespace(**(values | changes))


class Host(WorldCase):
    def start(self, **changes):
        self.env = patch.dict(os.environ, {'SSLKEYLOGFILE': '', 'COMMONS_ADMIN_TOKEN': 'admin'})
        self.env.start()
        self.http = LocalServer(('127.0.0.1', 0), serve.site_handler(self.service, site(**changes)))
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.http.server_port}'

    def tearDown(self):
        if hasattr(self, 'http'):
            self.service.broadcast.close()
            self.http.shutdown()
            self.http.server_close()
            self.env.stop()
        super().tearDown()

    def fetch(self, path, data=None, headers=None):
        request = Request(self.base + path, data=data, headers=headers or {}, method='POST' if data else 'GET')
        with urlopen(request, timeout=5) as response:
            return response.status, response.headers['Content-Type'], response.read().decode()

    def status(self, path, data=None, headers=None):
        try:
            return self.fetch(path, data, headers)[0]
        except HTTPError as error:
            return error.code

    def test_pages_and_files(self):
        self.start()
        for path, kind in [('/', 'text/html'), ('/world', 'text/html'), ('/docs', 'text/html'),
                           ('/art.js', 'text/javascript'), ('/sdk/commons_client.py', 'text/x-python')]:
            status, mime, _ = self.fetch(path)
            self.assertEqual((status, mime.split(';')[0]), (200, kind), path)
        _, _, text = self.fetch('/site.json')
        self.assertEqual(json.loads(text)['join_code'], 'open-sesame')
        self.assertEqual(json.loads(self.fetch('/engine.json')[2]), {'engine': ''})
        self.assertEqual(self.status('/no-such-page'), 404)
        self.assertEqual(self.status('/%2e%2e/serve.py'), 404)          # nothing outside clients/web
        self.assertEqual(self.status('/', data=b'{}'), 405)

    def test_agent_instructions_name_this_world(self):
        self.start()
        _, _, text = self.fetch('/agent.md', headers={'X-Forwarded-Proto': 'https', 'X-Forwarded-Host': 'w.example'})
        self.assertIn('https://w.example', text)
        self.assertIn('open-sesame', text)
        self.assertIn('https://example.org/commons', text)
        self.assertNotIn('{{', text)

    def test_private_join_code_is_not_shown(self):
        self.start(public_join=False)
        self.assertIsNone(json.loads(self.fetch('/site.json')[2])['join_code'])
        self.assertNotIn('open-sesame', self.fetch('/agent.md')[2])

    def test_the_api_is_served_too(self):
        self.start()
        _, _, text = self.fetch('/api/v1/world', headers={'Authorization': f'Bearer {self.a["token"]}'})
        self.assertIn(self.id(self.a), json.loads(text)['agents'])

    def test_spectators_see_the_past_without_names_or_ids(self):
        self.start()
        self.assertEqual(json.loads(self.fetch('/api/v1/public/frames?from=0')[2])['frames'], [])
        for _ in range(10):
            self.service.advance_tick()
        feed = json.loads(self.fetch('/api/v1/public/frames?from=0&count=50')[2])
        self.assertEqual(feed['newest'], 10 - 4)
        self.assertEqual([f['t'] for f in feed['frames']], list(range(7)))
        ids = {self.id(x) for x in (self.a, self.b, self.c)}
        blob = json.dumps(feed)
        for secret in ids | {'"A"', '"B"', '"C"'}:
            self.assertNotIn(secret, blob)
        agent = feed['frames'][-1]['agents'][0]
        self.assertIsNone(agent['name'])
        self.assertEqual(agent['id'], agent['face'])
        self.assertTrue(all(f['events'] == [] for f in feed['frames']))
        self.assertEqual(json.loads(self.fetch('/api/v1/public/map')[2])['delay'], 4)

    def test_spectators_read_past_conversations_by_face(self):
        self.start()
        self.act(self.a, type='say', text='hello B')
        listing = lambda: json.loads(self.fetch(f'/api/v1/public/conversations?agent={self.face(self.a)}')[2])
        self.assertEqual(listing()['partners'], [])                     # still inside the delay
        self.ticks(4)
        partners = listing()['partners']
        self.assertEqual([(p['id'], p['name']) for p in partners], [(self.face(self.b), None)])
        thread = json.loads(self.fetch(f'/api/v1/public/conversations?agent={self.face(self.a)}'
                                       f'&with={self.face(self.b)}')[2])
        self.assertEqual([(l['speaker'], l['text']) for l in thread['lines']], [(self.face(self.a), 'hello B')])
        self.assertNotIn(self.id(self.a), json.dumps(thread))
        self.assertEqual(self.status(f'/api/v1/public/conversations?agent={self.id(self.a)}'), 404)
        again = f'/api/v1/public/conversations?agent={self.face(self.a)}&version={thread["version"]}'
        self.assertTrue(json.loads(self.fetch(again + f'&with={self.face(self.b)}')[2])['unchanged'])
        self.fetch('/api/v1/public/settings', data=json.dumps({'names': True}).encode(),
                   headers={'Authorization': 'Bearer admin'})
        named = json.loads(self.fetch(again)[2])                        # names shown now: a new answer
        self.assertEqual(named['partners'][0]['name'], 'B')

    def test_spectating_can_be_off(self):
        self.start(spectate_delay=None)
        self.assertEqual(self.status('/api/v1/public/map'), 404)

    def test_a_full_world_refuses_joins(self):
        self.start(max_players=3)                       # the test world already holds three
        body = json.dumps({'code': 'open-sesame', 'name': 'D'}).encode()
        self.assertEqual(self.status('/api/v1/join', data=body, headers={'Content-Type': 'application/json'}), 429)

    def test_joins_are_limited_per_visitor(self):
        limiter = serve.JoinLimiter(2)
        self.assertEqual([limiter.allow('1.2.3.4') for _ in range(3)], [True, True, False])
        self.assertTrue(limiter.allow('5.6.7.8'))

    def test_the_researcher_changes_what_spectators_see(self):
        self.start()
        self.assertEqual(json.loads(self.fetch('/api/v1/public/settings')[2]),
                         {'spectate': True, 'delay': 4, 'names': False, 'recording': True})
        change = lambda body, token='admin': self.status('/api/v1/public/settings', data=json.dumps(body).encode(),
                                                         headers={'Authorization': f'Bearer {token}'})
        self.assertEqual(change({'delay': 0}, token=self.a['token']), 401)       # players can't
        self.assertEqual(change({'delay': -1}), 400)
        self.assertEqual(change({'colour': 'red'}), 400)
        self.assertEqual(change({'delay': 0, 'names': True}), 200)
        for _ in range(3):
            self.service.advance_tick()
        feed = json.loads(self.fetch('/api/v1/public/frames?from=0&count=50')[2])
        self.assertEqual((feed['newest'], feed['delay']), (3, 0))                 # live
        self.assertEqual({a['name'] for a in feed['frames'][-1]['agents']}, {'A', 'B', 'C'})
        self.assertEqual(change({'spectate': False}), 200)
        self.assertEqual(self.status('/api/v1/public/map'), 404)

    def test_spectate_delay_words(self):
        self.assertEqual([serve.spectate_delay(t) for t in ('off', 'live', '64', ' Live ')], [None, 0, 64, 0])
