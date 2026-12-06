"""Playing and playing god: a player's own view, joining with a code, the paused
clock, and researcher interventions. None of these may leak what an agent's
senses would not tell it.
"""
import json
import os
import threading
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from commons.app.server import handler_for
from commons.app.service import Unauthorized
from commons.rules import RuleError
from support import WorldCase


class PlayerView(WorldCase):
    def test_sees_only_its_senses_and_never_ids_or_names(self):
        view = self.service.player_view(self.a['token'])[1]
        me = next(a for a in view['agents'] if a['id'] == self.id(self.a))
        self.assertEqual(me['name'], 'A')
        self.assertIn('needs', me)
        handles = {a['id'] for a in view['agents']}
        self.assertIn(self.face(self.b), handles)               # B is next to A: seen, by face
        self.assertNotIn(self.face(self.c), handles)            # C is across the world
        text = json.dumps(view)
        for hidden in (self.id(self.b), self.id(self.c), '"B"', '"C"'):
            self.assertNotIn(hidden, text)
        other = next(a for a in view['agents'] if a['id'] == self.face(self.b))
        self.assertIsNone(other['name'])
        self.assertNotIn('needs', other)
        self.assertIn('unknown', {cell for row in view['visible'] for cell in row})

    def test_speech_arrives_as_heard(self):
        with self.service.broadcast.watch(self.id(self.b)):
            self.act(self.a, type='say', text='over here')        # runs ticks until the words are said
            view = self.service.broadcast.views[self.id(self.b)]
        self.assertEqual([(s['text'], s['source']) for s in view['speech']], [('over here', self.face(self.a))])
        self.assertEqual((view['speech'][0]['x'], view['speech'][0]['y']), (0, 0))

    def test_views_are_published_only_for_watched_agents(self):
        self.service.advance_tick()
        self.assertEqual(self.service.broadcast.views, {})
        with self.service.broadcast.watch(self.id(self.a)):
            self.service.advance_tick()
            self.assertEqual(set(self.service.broadcast.views), {self.id(self.a)})


class Joining(WorldCase):
    def test_closed_until_a_code_is_set(self):
        with self.assertRaises(Unauthorized):
            self.service.join({'name': 'Stranger', 'code': 'anything'})
        self.assertEqual(self.service.set_admission('admin', {'code': 'open-sesame'}), {'open': True})
        with self.assertRaises(Unauthorized):
            self.service.join({'name': 'Stranger', 'code': 'wrong-code'})
        joined = self.service.join({'name': 'Stranger', 'code': 'open-sesame', 'sex': 'female', 'age': 30})
        me = joined['agent']
        self.assertEqual(me['sex'], 'female')
        self.assertTrue(joined['token'])
        self.assertEqual(self.service.player_view(joined['token'])[0], me['id'])
        with self.assertRaises(RuleError):
            self.service.join({'name': 'Kid', 'code': 'open-sesame', 'age': 9})
        self.service.set_admission('admin', {'code': None})
        with self.assertRaises(Unauthorized):
            self.service.join({'name': 'Late', 'code': 'open-sesame'})

    def test_only_researchers_manage_admission(self):
        with self.assertRaises(Unauthorized):
            self.service.set_admission(self.a['token'], {'code': 'mine-now'})

    def test_joining_shows_in_the_next_frame(self):
        self.service.set_admission('admin', {'code': 'open-sesame'})
        self.service.join({'name': 'Stranger', 'code': 'open-sesame'})
        self.service.advance_tick()
        self.assertIn('agent.joined', [e['kind'] for e in self.service.broadcast.frame['events']])


class Clock(WorldCase):
    def test_pause_and_step(self):
        settings = self.service.configure_clock('admin', {'paused': True})
        self.assertTrue(settings['paused'])
        before = self.state()['tick']
        self.service.step('admin')
        self.assertEqual(self.state()['tick'], before + 1)
        with self.assertRaises(Unauthorized):
            self.service.step(self.a['token'])
        with self.assertRaises(RuleError):
            self.service.configure_clock('admin', {'paused': 'yes'})


class God(WorldCase):
    def god(self, **command):
        return self.service.intervene('admin', command)['done']

    def test_a_voice_from_nowhere_is_heard_next_tick_without_a_source(self):
        self.god(power='speak', x=0, y=1, text='I am here', volume='shout')
        self.service.advance_tick()
        heard = [e['data'] for e in self.events(self.a) if e['type'] == 'sound.heard']
        self.assertEqual(heard[-1]['text'], 'I am here')
        self.assertIsNone(heard[-1]['source'])

    def test_interventions_are_recorded_but_hidden_from_agents(self):
        self.god(power='give', agent=self.face(self.a), resources={'berries': 3})
        self.assertEqual(self.own(self.a)['inventory']['berries'], 3)
        self.assertIn('god.give', [e['type'] for e in self.events()])
        self.assertNotIn('god.give', [e['type'] for e in self.events(self.a)])

    def test_world_powers(self):
        self.god(power='pile', x=2, y=0, resources={'wood': 2})
        self.assertEqual(self.state()['piles']['2,0']['goods'], {'wood': 2})
        animal = self.god(power='animal', x=3, y=0, species='grazer')['animal']
        self.assertIn(animal, self.state()['animals'])
        self.god(power='cull', animal=animal)
        self.assertNotIn(animal, self.state()['animals'])
        self.god(power='fire', x=2, y=1, fuel=50)
        self.assertEqual(self.state()['fires']['2,1']['fuel'], 50)
        placed = self.god(power='deposit', x=2, y=2, resource='berries', amount=5)
        self.assertGreaterEqual(placed['amount'], 5)
        with self.assertRaises(RuleError):
            self.god(power='flood')

    def test_agent_powers(self):
        self.god(power='move', agent=self.id(self.c), x=5, y=5)
        self.assertEqual((self.state()['agents'][self.id(self.c)]['x'], self.state()['agents'][self.id(self.c)]['y']), (5, 5))
        with self.assertRaises(RuleError):
            self.god(power='move', agent=self.id(self.c), x=0, y=0)          # A stands there
        self.put(self.a, food=5)
        self.god(power='restore', agent=self.id(self.a), needs={'food': 100})
        self.assertEqual(self.state()['agents'][self.id(self.a)]['food'], 100)
        self.god(power='smite', agent=self.id(self.c))
        self.assertFalse(self.state()['agents'][self.id(self.c)]['alive'])
        self.assertIn('death', [e['type'] for e in self.events()])

    def test_only_researchers_play_god(self):
        with self.assertRaises(Unauthorized):
            self.service.intervene(self.a['token'], {'power': 'smite', 'agent': self.face(self.b)})


class PlayerHttp(WorldCase):
    def test_player_stream_and_join_route(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(self.service, ['https://play.example.org']))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{server.server_port}/api/v1'
        try:
            with patch.dict(os.environ, {'SSLKEYLOGFILE': ''}):
                request = Request(base + '/stream', headers={'Authorization': f'Bearer {self.a["token"]}',
                                                              'Origin': 'https://play.example.org'})
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'https://play.example.org')
                    first = json.loads(response.readline()[6:])
                    response.readline()
                    self.service.advance_tick()
                    second = json.loads(response.readline()[6:])
                self.assertEqual(first['me'], self.id(self.a))
                self.assertEqual(second['t'], first['t'] + 1)
                join = Request(base + '/join', data=b'{"name":"X","code":"nope-nope"}', method='POST')
                with self.assertRaises(HTTPError) as error:
                    urlopen(join)
                self.assertEqual(error.exception.code, 401)
        finally:
            self.service.broadcast.close()
            server.shutdown()
            server.server_close()
