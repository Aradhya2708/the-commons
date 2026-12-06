"""Watching the world: frames, replay, the live stream, and the separate UI launcher.

None of this may affect the physics; the engine must run the same without it.
"""
import json
import os
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from commons.app import frames
from commons.app.server import handler_for
from commons.app.service import Service, Unauthorized
from support import WorldCase


class Frames(WorldCase):
    def test_every_tick_is_recorded_and_replayable(self):
        for _ in range(5):
            self.service.advance_tick()
        replay = self.service.recorded_frames('admin', 0, 100)
        self.assertEqual([f['t'] for f in replay['frames']], [0, 1, 2, 3, 4, 5])
        self.assertEqual((replay['first'], replay['last']), (0, 5))
        last = replay['frames'][-1]
        self.assertEqual({a['name'] for a in last['agents']}, {'A', 'B', 'C'})
        self.assertEqual(last, json.loads(json.dumps(last)))             # plain JSON
        self.assertEqual(self.service.recorded_frames('admin', 3, 2)['frames'][0]['t'], 3)

    def test_frames_show_doings_and_speech(self):
        self.service.command(self.a['token'], {'type': 'say', 'text': 'hello'})
        self.ticks(self.config['action_rules']['say']['duration'])
        recorded = self.service.recorded_frames('admin', 0, 1024)['frames']
        said = [s for f in recorded for s in f['speech']]
        self.assertEqual(said[0]['text'], 'hello')
        self.assertEqual(said[0]['source'], self.id(self.a))
        self.assertTrue(any(e['kind'] == 'action.completed' for f in recorded for e in f['events']))
        self.assertFalse(any(e['kind'] == 'survival' for f in recorded for e in f['events']))

    def test_only_researchers_watch(self):
        for call in (self.service.world_map, self.service.current_frame, self.service.recorded_frames):
            with self.assertRaises(Unauthorized): call(None)
            with self.assertRaises(Unauthorized): call(self.a['token'])
        self.assertEqual(self.service.world_map('admin')['width'], self.config['width'])

    def test_recording_can_be_off_and_live_viewing_still_works(self):
        quiet = Service(Path(self.temp.name) / 'quiet.sqlite3', self.config, 'admin', record_frames=False)
        quiet.advance_tick()
        self.assertEqual(quiet.recorded_frames('admin')['frames'], [])
        self.assertEqual(quiet.broadcast.frame['t'], 1)

    def test_frames_compress(self):
        frame = self.service.current_frame('admin')
        self.assertEqual(frames.unpack(frames.pack(frame)), frame)
        self.assertLess(len(frames.pack(frame)), len(json.dumps(frame)) / 2)


class Http(WorldCase):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(self.service))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}/api/v1'
        self.env = patch.dict(os.environ, {'SSLKEYLOGFILE': ''})
        self.env.start()

    def tearDown(self):
        self.service.broadcast.close()
        self.server.shutdown()
        self.server.server_close()
        self.env.stop()
        super().tearDown()

    def get(self, path, token='admin', origin=None):
        request = Request(self.base + path, headers={'Authorization': f'Bearer {token}'})
        if origin:
            request.add_header('Origin', origin)
        return urlopen(request, timeout=5)

    def test_local_browsers_may_call_from_another_port(self):
        with self.get('/research/map', origin='http://127.0.0.1:8080') as response:
            self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'http://127.0.0.1:8080')
        with self.get('/research/map', origin='https://elsewhere.example') as response:
            self.assertIsNone(response.headers['Access-Control-Allow-Origin'])
        preflight = Request(self.base + '/research/map', method='OPTIONS', headers={'Origin': 'http://localhost:8080'})
        with urlopen(preflight) as response:
            self.assertEqual(response.status, 204)
            self.assertIn('Authorization', response.headers['Access-Control-Allow-Headers'])

    def test_replay_route(self):
        self.service.advance_tick()
        with self.get('/research/frames?from=0&count=10') as response:
            self.assertEqual([f['t'] for f in json.load(response)['frames']], [0, 1])
        with self.assertRaises(HTTPError) as error:
            self.get('/research/frames', token=self.a['token'])
        self.assertEqual(error.exception.code, 401)

    def test_live_stream_sends_new_ticks(self):
        with self.get('/research/stream') as response:
            self.assertEqual(response.headers['Content-Type'], 'text/event-stream')
            first = json.loads(response.readline()[6:])
            response.readline()
            self.service.advance_tick()
            second = json.loads(response.readline()[6:])
        self.assertEqual(second['t'], first['t'] + 1)


class Launcher(WorldCase):
    def test_serves_only_its_client_folder_and_the_engine_address(self):
        import clients.__main__ as launcher
        server = ThreadingHTTPServer(('127.0.0.1', 0), launcher.handler_for(launcher.HERE / 'console', 'http://127.0.0.1:9'))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with patch.dict(os.environ, {'SSLKEYLOGFILE': ''}):
                with urlopen(base + '/engine.json') as r:
                    self.assertEqual(json.load(r)['engine'], 'http://127.0.0.1:9')
                with urlopen(base + '/') as r:
                    self.assertIn(b'<html', r.read().lower())
                for escape in ('/../viewer/index.html', '/%2e%2e/__main__.py', '/../../run.py'):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(base + escape)
                    self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()


class Conversations(WorldCase):
    """Who said what to whom, rebuilt from the event history for viewers."""

    def say(self, who, text, volume='speak'):
        self.act(who, type='say', text=text, volume=volume)

    def test_a_conversation_is_grouped_by_the_other_person(self):
        self.say(self.a, 'hello B')
        self.say(self.b, 'hello A')
        self.say(self.c, 'anyone there?')                     # C is far away: nobody hears
        listing = self.service.conversations('admin', self.id(self.a))
        self.assertEqual(listing['name'], 'A')
        self.assertEqual([(p['id'], p['name'], p['said'], p['heard']) for p in listing['partners']],
                         [(self.id(self.b), 'B', 1, 1)])
        self.assertEqual(listing['partners'][0]['last']['text'], 'hello A')
        thread = self.service.conversations('admin', self.id(self.a), self.id(self.b))
        self.assertEqual([(l['speaker'], l['text']) for l in thread['lines']],
                         [(self.id(self.a), 'hello B'), (self.id(self.b), 'hello A')])
        self.assertEqual(thread['names'][self.id(self.b)], 'B')
        alone = self.service.conversations('admin', self.id(self.c))
        self.assertEqual([(p['id'], p['said']) for p in alone['partners']], [('nobody', 1)])
        self.assertEqual(self.service.conversations('admin', self.id(self.c), 'nobody')['lines'][0]['text'],
                         'anyone there?')

    def test_only_researchers_read_conversations(self):
        with self.assertRaises(Unauthorized):
            self.service.conversations(self.a['token'], self.id(self.a))
        with self.assertRaises(Exception):
            self.service.conversations('admin', 'no-such-person')

    def test_the_log_catches_up_and_reports_no_change(self):
        first = self.service.conversations('admin', self.id(self.a))
        self.assertEqual(first['partners'], [])
        self.assertEqual(self.service.conversations('admin', self.id(self.a), version=first['version']),
                         {'unchanged': True, 'version': first['version']})
        self.say(self.b, 'are you there?')
        later = self.service.conversations('admin', self.id(self.a), version=first['version'])
        self.assertEqual([(p['id'], p['heard']) for p in later['partners']], [(self.id(self.b), 1)])
        self.assertNotEqual(later['version'], first['version'])

    def test_reading_conversations_never_holds_the_write_lock(self):
        self.say(self.a, 'hello B')
        with self.service.store.transaction():               # a tick in progress elsewhere
            listing = self.service.conversations('admin', self.id(self.b))
        self.assertEqual(listing['partners'][0]['id'], self.id(self.a))
