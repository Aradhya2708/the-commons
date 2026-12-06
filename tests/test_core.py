"""Time, actions, senses, identity, skills, persistence and the HTTP boundary."""
import copy
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from commons import chance
from commons.app.clock import SimulationClock
from commons.app.server import handler_for
from commons.app.service import Service
from commons.body import needs, skills
from commons.config import load_config
from commons.rules import RuleError
from commons.senses import perception
from commons.world import climate, terrain
from support import CONFIG_PATH, WorldCase


class TimeAndActions(WorldCase):
    def test_exclusive_spawn_and_move(self):
        before = self.state()
        with self.assertRaises(RuleError): self.admit('Duplicate', 0, 0)
        with self.assertRaises(RuleError): self.act(self.a, type='move', dx=1, dy=0)
        self.assertEqual(before, self.state())
        with self.assertRaises(RuleError): self.admit('Swimmer', 16, 12)
        self.act(self.a, type='move', dx=0, dy=1)
        self.assertEqual(self.own(self.a)['y'], 1)

    def test_concurrent_moves_cannot_share_destination(self):
        self.put(self.b, x=2, y=0)
        def move(item):
            who, dx = item
            try:
                self.service.command(who['token'], {'type': 'move', 'dx': dx, 'dy': 0}); return True
            except RuleError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(move, [(self.a, 1), (self.b, -1)])), [True, True])
        self.service.advance_tick()
        positions = [(a['x'], a['y']) for a in self.state()['agents'].values()]
        self.assertEqual(len(positions), len(set(positions)))
        statuses = [e['data']['status'] for e in self.events() if e['type'] == 'action.completed']
        self.assertEqual(sorted(statuses), ['interrupted', 'succeeded'])

    def test_multi_tick_action_has_no_early_effect_and_blocks_others(self):
        self.put(self.a, x=8, y=12)
        task = self.start(self.a, type='gather', resource='wood', amount=2)
        self.assertEqual(task['finishes_tick'], 3)
        for command in ({'type': 'say', 'text': 'overlap'}, {'type': 'move', 'dx': 0, 'dy': 1}):
            with self.assertRaises(RuleError): self.service.command(self.a['token'], command)
        self.ticks(2)
        self.assertEqual(self.own(self.a)['inventory'], {})
        self.ticks(1)
        self.assertEqual(self.own(self.a)['inventory']['wood'], 2)
        self.assertIsNone(self.own(self.a)['busy'])
        self.start(self.a, type='say', text='now free')

    def test_concurrent_requests_cannot_bypass_one_action_limit(self):
        def begin(_):
            try:
                self.service.command(self.a['token'], {'type': 'say', 'text': 'one'}); return True
            except RuleError:
                return False
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(begin, range(4))), 1)

    def test_no_builtin_negotiation_swap_or_remote_messages(self):
        for kind in ('offer', 'resolve', 'message', 'exchange'):
            with self.assertRaises(RuleError): self.act(self.a, type=kind, text='hello')

    def test_failed_attempt_consumes_time_and_trains_without_resources(self):
        self.put(self.a, x=8, y=12)
        before = self.own(self.a)['skills']['gathering']
        self.start(self.a, type='gather', resource='wood', amount=4)
        with patch('commons.body.skills.check', return_value={'skill': 'gathering', 'probability': .5, 'success': False}):
            self.ticks(3)
        self.assertEqual(self.own(self.a)['inventory'], {})
        self.assertGreater(self.own(self.a)['skills']['gathering'], before)
        last = [e for e in self.events(self.a) if e['type'] == 'action.completed'][-1]
        self.assertEqual(last['data']['status'], 'failed')

    def test_invalid_request_cannot_farm_skills(self):
        before = self.own(self.a)
        with self.assertRaises(RuleError): self.start(self.a, type='hunt', animal='missing')
        self.assertEqual(self.own(self.a), before)

    def test_same_tick_completions_resolve_in_random_not_submission_order(self):
        orders = set()
        self.tearDown()                        # each trial below builds its own fresh world
        for trial in range(12):
            self.setUp()
            self.put(self.b, x=2, y=0)
            self.start(self.a, type='move', dx=1, dy=0)
            self.start(self.b, type='move', dx=-1, dy=0)
            self.ticks(1)
            winner = next(e['actor'] for e in self.events() if e['type'] == 'action.completed' and e['data']['status'] == 'succeeded')
            orders.add(winner == self.id(self.a))
            self.tearDown()
        self.setUp()
        self.assertEqual(orders, {True, False})

    def test_children_cannot_do_adult_work(self):
        kid = self.admit('Kid', 5, 5, age=6)
        with self.assertRaises(RuleError): self.start(kid, type='hunt', animal='animal-1')
        with self.assertRaises(RuleError): self.start(kid, type='intimacy', partner=self.face(self.a))


class SensesAndIdentity(WorldCase):
    def test_speech_is_a_hearing_percept_on_the_next_tick_only(self):
        task = self.start(self.a, type='say', text='over here')
        self.assertEqual(self.view(self.b)['heard'], [])
        self.ticks(1)
        self.assertEqual(self.state()['tick'], task['finishes_tick'])
        sound, = self.view(self.b)['heard']
        self.assertEqual((sound['text'], sound['dx'], sound['dy'], sound['distance']), ('over here', -1, 0, 1))
        self.assertEqual(sound['source'], self.face(self.a))
        self.assertEqual(self.view(self.a)['heard'], [])
        self.assertEqual(self.view(self.c)['heard'], [])
        self.assertEqual([e for e in self.events(self.b) if e['type'] == 'action.completed'], [])
        self.ticks(1)
        self.assertEqual(self.view(self.b)['heard'], [])
        self.assertEqual(len([e for e in self.events(self.b) if e['type'] == 'sound.heard']), 1)

    def test_volume_sets_range_and_shouting_tires(self):
        self.put(self.c, x=6, y=0)
        self.act(self.a, type='say', text='psst', volume='whisper')
        self.act(self.a, type='say', text='hey', volume='speak')
        energy = self.own(self.a)['energy']
        self.act(self.a, type='say', text='HEY', volume='shout')
        heard_c = [e['data']['text'] for e in self.events(self.c) if e['type'] == 'sound.heard']
        heard_b = [e['data']['text'] for e in self.events(self.b) if e['type'] == 'sound.heard']
        self.assertEqual(heard_c, ['HEY'])
        self.assertEqual(heard_b, ['psst', 'hey', 'HEY'])
        self.assertLess(self.own(self.a)['energy'], energy - 1.5)
        with self.assertRaises(RuleError): self.start(self.a, type='say', text='x', volume='sing')

    def test_unseen_speaker_is_an_anonymous_voice(self):
        real = perception.detects
        def deaf_to_sight(state, viewer, target, medium='vision', reach=None):
            return medium == 'hearing' or (viewer['x'], viewer['y']) == (target['x'], target['y'])
        with patch('commons.senses.perception.detects', side_effect=deaf_to_sight):
            self.start(self.a, type='say', text='who goes there')
            self.ticks(1)
            sound, = self.view(self.b)['heard']
        self.assertIsNone(sound['source'])
        event, = [e for e in self.events(self.b) if e['type'] == 'sound.heard']
        self.assertIsNone(event['actor'])

    def test_others_are_perceived_as_bodies_not_identities(self):
        self.inventory(self.a, wood=1)
        self.act(self.a, type='write', text='mark')
        self.act(self.a, type='say', text='hi')
        self.act(self.a, type='move', dx=0, dy=1)
        view, events = self.view(self.b), self.events(self.b)
        dump = json.dumps([view, events])
        self.assertNotIn(self.id(self.a), dump)
        self.assertNotIn('"A"', dump)
        seen = view['agents'][self.face(self.a)]
        self.assertEqual(set(seen), {'face', 'x', 'y', 'alive', 'sex', 'age', 'build', 'height_cm',
                                     'asleep', 'carried_by', 'pregnant', 'wounded', 'feverish'})
        self.assertEqual(view['agents'][self.id(self.b)]['name'], 'B')
        self.assertNotIn('author', next(iter(view['writings'].values())))
        self.assertTrue(any(e['actor'] == self.face(self.a) for e in events))

    def test_distant_agents_and_terrain_are_unknown(self):
        view = self.view(self.a)
        self.assertNotIn(self.face(self.c), view['agents'])
        self.assertEqual(view['terrain'][21][31], 'unknown')
        self.assertNotIn('inventory', view['agents'][self.face(self.b)])

    def test_perception_is_stable_within_tick_and_hidden_state_stays_hidden(self):
        self.modify(lambda s: s['config']['skills']['perception'].update(minimum_success=.5, maximum_success=.9))
        first = self.view(self.a)
        for _ in range(5): self.assertEqual(first, self.view(self.a))
        for secret in ('random_key',):
            self.assertNotIn(secret, first)
        self.assertNotIn('seed', first['config'])
        self.assertEqual(self.service.read()['agents'], {})

    def test_perception_skill_controls_range_and_detection(self):
        s = self.state(); a = s['agents'][self.id(self.a)]
        s['config']['skills']['perception'].update(minimum_success=.2, maximum_success=.9)
        s['config']['perception']['clear_radius'] = 1
        a['skills']['perception'] = 0
        self.assertEqual(perception.radius(s, a), 2)
        with patch('commons.chance.sample', return_value=.5):
            self.assertTrue(perception.detects(s, a, {'x': 1, 'y': 0}))      # up close: always
            self.assertFalse(perception.detects(s, a, {'x': 2, 'y': 0}))
            a['skills']['perception'] = 100
            self.assertEqual(perception.radius(s, a), 8)
            self.assertTrue(perception.detects(s, a, {'x': 1, 'y': 0}))
            self.assertTrue(perception.detects(s, a, {'x': 2, 'y': 0}))
            self.assertFalse(perception.detects(s, a, {'x': 9, 'y': 0}))

    def test_everything_within_two_tiles_is_always_seen(self):
        s = self.state(); a = s['agents'][self.id(self.a)]
        s['config']['skills']['perception'].update(minimum_success=.05, maximum_success=.1)
        a['skills']['perception'] = 0
        with patch('commons.chance.sample', return_value=.99):
            for x, y in ((1, 0), (2, 0), (1, 1), (0, 2)):
                self.assertTrue(perception.detects(s, a, {'x': a['x'] + x, 'y': a['y'] + y}))
            a['skills']['perception'] = 100
            self.assertFalse(perception.detects(s, a, {'x': a['x'] + 3, 'y': a['y']}))

    def test_body_is_validated_reproducible_and_ages(self):
        ada = self.admit('Ada', 5, 5, sex='female', age=30, height_cm=170, build='lean')['agent']
        self.assertEqual((ada['sex'], ada['build'], ada['height_cm']), ('female', 'lean', 170))
        self.assertNotEqual(ada['face'], ada['id'])
        for bad in ({'sex': 'robot'}, {'build': 'giant'}, {'age': -1}, {'height_cm': 400}):
            with self.assertRaises(RuleError): self.admit('X', 5, 6, **bad)
        self.modify(lambda s: s.update(tick=s['tick'] + 1024 * 12))
        self.assertEqual(int(self.state()['agents'][ada['id']]['age']), 31)

    def test_transfer_targets_a_face_and_requires_proximity(self):
        self.inventory(self.a, wood=3)
        with self.assertRaises(RuleError): self.act(self.a, type='transfer', to=self.face(self.c), resources={'wood': 1})
        result = self.act(self.a, type='transfer', to=self.face(self.b), resources={'wood': 2})
        self.assertEqual(result['to'], self.face(self.b))
        self.assertEqual(self.own(self.b)['inventory']['wood'], 2)
        received = [e for e in self.events(self.b) if e['type'] == 'action.completed']
        self.assertEqual(received[-1]['actor'], self.face(self.a))


class Skills(WorldCase):
    def test_learning_has_diminishing_returns_and_a_ceiling(self):
        s = self.state(); a = s['agents'][self.id(self.a)]
        s['config']['skills']['hunting'].update(minimum_success=.2, maximum_success=.95, maximum_level=80)
        first = skills.learn(s, a, 'hunting', True)
        for _ in range(2000): skills.learn(s, a, 'hunting', True)
        self.assertLessEqual(a['skills']['hunting'], 80)
        self.assertGreater(a['skills']['hunting'], 79)
        self.assertLess(skills.probability(s, a, 'hunting'), 1)
        last = skills.learn(s, a, 'hunting', True)
        self.assertLess(last['after'] - last['before'], first['after'] - first['before'])

    def test_learning_is_proportional_to_health(self):
        s = self.state(); a = s['agents'][self.id(self.a)]
        gain = lambda: (lambda r: r['after'] - r['before'])(skills.learn(s, a, 'hunting', True))
        a['skills']['hunting'] = 20; full = gain()
        a['skills']['hunting'] = 20; a['health'] = 50
        self.assertAlmostEqual(gain(), full / 2)
        a['skills']['hunting'] = 20; a['health'] = 0
        self.assertEqual(gain(), 0)

    def test_config_refuses_certainty_and_impossible_ceilings(self):
        config = load_config(CONFIG_PATH)
        config['skills']['hunting'].update(maximum_success=1)
        path = Path(self.temp.name) / 'certain.json'; path.write_text(json.dumps(config))
        with self.assertRaises(ValueError): load_config(path)
        config['skills']['hunting'].update(maximum_success=.9, maximum_level=10)
        path.write_text(json.dumps(config))
        with self.assertRaises(ValueError): load_config(path)

    def test_admission_cannot_exceed_skill_ceiling(self):
        self.modify(lambda s: s['config']['skills']['hunting'].update(maximum_level=60))
        with self.assertRaises(RuleError): self.admit('Prodigy', 5, 5, skills={'hunting': 70})


class Survival(WorldCase):
    def test_needs_decay_consumption_and_death(self):
        self.inventory(self.a, water=1)
        self.ticks(1)
        self.assertAlmostEqual(self.own(self.a)['water'], 100 - 96 / 1024)
        self.act(self.a, type='consume', resource='water', amount=1)
        self.put(self.a, food=0, water=0, warmth=0, health=.01)
        self.ticks(1)
        self.assertFalse(self.state()['agents'][self.id(self.a)]['alive'])
        with self.assertRaises(RuleError): self.start(self.a, type='say', text='after death')

    def test_huts_reduce_cold_and_better_huts_prevent_it(self):
        for kind, expected in ((None, 50 - 160 / 1024), ('hut', 50 - 40 / 1024), ('insulated_hut', 50 + 128 / 1024)):
            s = copy.deepcopy(self.state()); s['tick'] = 512
            climate.update_weather(s)
            s['agents'][self.id(self.a)]['warmth'] = 50
            if kind: s['structures']['s'] = {'id': 's', 'x': 0, 'y': 0, 'kind': kind, 'complete': True, 'labor': 8}
            needs.advance(s)
            self.assertAlmostEqual(s['agents'][self.id(self.a)]['warmth'], expected)

    def test_fire_has_finite_fuel(self):
        self.inventory(self.a, wood=1)
        self.assertEqual(self.act(self.a, type='fire', amount=1)['fuel'], 128)
        self.modify(lambda s: s.update(tick=511))
        self.put(self.a, warmth=50)
        self.ticks(1)
        self.assertAlmostEqual(self.own(self.a)['warmth'], 50 + 128 / 1024)
        self.assertEqual(self.state()['fires']['0,0']['fuel'], 126)

    def test_construction_consumes_materials_and_shared_labor(self):
        with self.assertRaises(RuleError): self.act(self.a, type='build', building='hut')
        self.inventory(self.a, wood=8, fiber=4)
        hut = self.act(self.a, type='build', building='hut')
        self.assertFalse(hut['complete'])
        for _ in range(3): hut = self.act(self.b, type='work', structure=hut['id'])
        self.assertTrue(hut['complete'])
        with self.assertRaises(RuleError): self.act(self.c, type='work', structure=hut['id'])
        self.inventory(self.a, wood=12, fiber=8, stone=6, hide=2)
        upgrade = self.act(self.a, type='upgrade', structure=hut['id'], building='insulated_hut')
        self.assertEqual(upgrade['labor'], 1)

    def test_shore_gathering_and_limits(self):
        self.put(self.a, x=16, y=6)
        self.act(self.a, type='gather', resource='water', amount=4, x=16, y=7)
        self.assertEqual(self.own(self.a)['inventory']['water'], 4)
        with self.assertRaises(RuleError): self.act(self.a, type='gather', resource='water', amount=5, x=16, y=7)
        with self.assertRaises(RuleError): self.act(self.a, type='gather', resource='water', amount=1, x=16, y=8)


class Persistence(WorldCase):
    def test_restart_preserves_state_history_pending_work_and_clock(self):
        self.service.configure_clock('admin', {'tick_seconds': 12})
        self.act(self.a, type='say', text='test')
        task = self.start(self.a, type='look')
        restored = Service(self.path, self.config, 'admin')
        self.assertEqual(self.state(), restored.read('admin', researcher=True))
        self.assertEqual(self.events(self.a), restored.read(self.a['token'], after=0)['events'])
        self.assertEqual(restored.clock_settings()['tick_seconds'], 12)
        restored.advance_tick(); restored.advance_tick()
        self.assertNotIn(task['id'], restored.read('admin', researcher=True)['tasks'])

    def test_world_refuses_changed_config(self):
        changed = copy.deepcopy(self.config); changed['gather_limit'] = 9
        with self.assertRaises(ValueError): Service(self.path, changed, 'admin')

    def test_http_boundary(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(self.service))
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with patch.dict(os.environ, {'SSLKEYLOGFILE': ''}):
                with urlopen(base + '/api/v1/world') as response: self.assertEqual(response.status, 200)
                for asset in ('', 'console.js', 'index.html'):          # the engine serves no UI
                    with self.assertRaises(HTTPError) as error: urlopen(base + '/' + asset)
                    self.assertEqual(error.exception.code, 404)
                request = Request(base + '/api/v1/clock', data=b'{"tick_seconds":10}', method='POST')
                with self.assertRaises(HTTPError) as error: urlopen(request)
                self.assertEqual(error.exception.code, 401)
                request.add_header('Authorization', 'Bearer admin')
                with urlopen(request) as response: self.assertEqual(json.load(response)['tick_seconds'], 10)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(base + '/api/v1/exchanges', data=b'{}', method='POST'))
                self.assertEqual(error.exception.code, 404)
        finally:
            server.shutdown(); server.server_close(); thread.join()

    def test_realtime_clock_advances_without_decisions(self):
        self.service.configure_clock('admin', {'tick_seconds': .05})
        reached = threading.Event()
        advance = self.service.advance_tick
        def observed():
            result = advance()
            if result['tick'] >= 3: reached.set()
            return result
        self.service.advance_tick = observed
        clock = SimulationClock(self.service); clock.start()
        try:
            self.assertTrue(reached.wait(5))
        finally:
            clock.stop()
