"""Seasons, storage and preservation, darkness, farming and herding, contagion, wounds."""
import json
import tempfile
from copy import deepcopy
from pathlib import Path
from commons import goods
from commons.actions.registry import check_config
from commons.app.service import Service
from commons.body import condition, illness, wounds
from commons.rules import RuleError
from commons.senses import perception
from commons.world import climate, ecology, seasons, wildlife
from support import CONFIG_PATH, WorldCase, deterministic_config

DAY = 1024


class Seasons(WorldCase):
    def adjust(self, config):
        config['seasons'] = json.loads(CONFIG_PATH.read_text())['seasons']

    def test_the_year_turns_through_its_seasons(self):
        s = self.raw()
        names = []
        for day in range(12):
            s['tick'] = day * DAY
            names.append(seasons.current(s)['name'])
        self.assertEqual(names, ['spring'] * 3 + ['summer'] * 3 + ['autumn'] * 3 + ['winter'] * 3)
        s['tick'] = 12 * DAY
        self.assertEqual(seasons.current(s)['name'], 'spring')

    def test_winter_is_colder_and_reported_in_the_weather(self):
        s = self.raw()
        s['tick'] = 4 * DAY
        climate.update_weather(s)
        summer = s['weather']['temperature']
        s['tick'] = 10 * DAY
        climate.update_weather(s)
        self.assertEqual(s['weather']['season'], 'winter')
        self.assertEqual(summer - s['weather']['temperature'], 14)

    def test_little_grows_in_winter(self):
        s = self.raw()
        s['config']['seasons'][3]['growth'] = 0.0
        bush = next(d for d in s['deposits'] if d['resource'] == 'berries')
        bush['amount'], bush['growth'] = 6, 0.0
        s['tick'] = 9 * DAY
        for _ in range(2 * DAY // 16):
            s['tick'] += 16
            ecology.regrow(s)
        self.assertEqual(bush['amount'], 6)

    def test_a_world_without_seasons_is_unchanged(self):
        s = self.raw()
        del s['config']['seasons']
        self.assertIsNone(seasons.current(s))
        self.assertEqual(seasons.effect(s, 'growth', 1.0), 1.0)


class StorageAndPreservation(WorldCase):
    def site(self, kind='storehouse', x=0, y=0):
        def add(s):
            s['structures']['store-1'] = {'id': 'store-1', 'x': x, 'y': y, 'kind': kind, 'labor': 6, 'complete': True}
        self.modify(add)

    def test_store_and_retrieve_from_inside(self):
        self.site()
        self.inventory(self.a, meat=4)
        result = self.act(self.a, type='store', resources={'meat': 3})
        self.assertEqual(result['goods'], {'meat': 3})
        self.assertEqual(self.own(self.a)['inventory'], {'meat': 1})
        self.act(self.a, type='retrieve', resources={'meat': 2})
        self.assertEqual(self.state()['structures']['store-1']['goods'], {'meat': 1})
        self.assertEqual(self.own(self.a)['inventory'], {'meat': 3})

    def test_contents_are_seen_only_from_inside(self):
        self.site()
        self.inventory(self.a, wood=2)
        self.act(self.a, type='store', resources={'wood': 2})
        self.assertEqual(self.view(self.a)['structures']['store-1']['goods'], {'wood': 2})
        self.assertNotIn('goods', self.view(self.b)['structures']['store-1'])

    def test_must_stand_on_it_and_it_has_a_capacity(self):
        self.site(x=1, y=1)
        self.inventory(self.a, stone=1)
        with self.assertRaises(RuleError):
            self.start(self.a, type='store', resources={'stone': 1})
        self.modify(lambda s: s['structures']['store-1'].update(x=0, y=0))
        self.inventory(self.a, stone=60)        # 180 weight > 150
        with self.assertRaises(RuleError):
            self.start(self.a, type='store', resources={'stone': 60})

    def test_a_store_slows_spoilage(self):
        s = self.raw()
        s['tick'] = 16
        open_air, stored = {'meat': 1000}, {'meat': 1000}
        goods.spoil(s, open_air, 'a')
        goods.spoil(s, stored, 'b', rate=0.3)
        self.assertLess(1000 - stored['meat'], 1000 - open_air['meat'])

    def test_preserving_needs_a_fire_and_burns_its_fuel(self):
        self.inventory(self.a, meat=4, wood=2)
        with self.assertRaises(RuleError):
            self.start(self.a, type='preserve', resource='meat', amount=4)
        self.act(self.a, type='fire', amount=2)
        fuel = next(iter(self.state()['fires'].values()))['fuel']
        result = self.act(self.a, type='preserve', resource='meat', amount=4)
        self.assertEqual(result['into'], 'dried_meat')
        self.assertEqual(self.own(self.a)['inventory'], {'dried_meat': 4})
        burned = fuel - next(iter(self.state()['fires'].values()))['fuel']
        self.assertGreaterEqual(burned, 4 * 16)

    def test_dried_food_keeps_far_longer(self):
        r = self.config['resources']
        self.assertGreater(r['dried_meat']['shelf_life_days'], 5 * r['meat']['shelf_life_days'])
        self.assertEqual(r['dried_meat']['nutrition'], r['meat']['nutrition'])


class Darkness(WorldCase):
    def setUp(self):
        super().setUp()
        self.put(self.b, x=2, y=0)               # two cells away from A

    def sees_b(self, s):
        return perception.detects(s, s['agents'][self.id(self.a)], s['agents'][self.id(self.b)])

    def test_night_shortens_sight(self):
        s = self.raw()
        s['weather']['night'] = False
        self.assertTrue(self.sees_b(s))
        s['weather']['night'] = True
        self.assertFalse(self.sees_b(s))
        self.assertEqual(perception.dark_radius(s, s['agents'][self.id(self.a)]), 1)
        s['agents'][self.id(self.a)]['skills']['perception'] = 0          # daytime radius 2: 0.4 * 2 rounds to 0
        self.assertEqual(perception.dark_radius(s, s['agents'][self.id(self.a)]), 1)
        s['agents'][self.id(self.b)].update(x=1, y=0)
        self.assertTrue(self.sees_b(s))                                     # neighbours stay visible

    def test_firelight_shows_what_is_near_it(self):
        s = self.raw()
        s['weather']['night'] = True
        s['fires']['3,0'] = {'x': 3, 'y': 0, 'fuel': 100}
        self.assertTrue(self.sees_b(s))
        s['fires']['3,0']['fuel'] = 0
        self.assertFalse(self.sees_b(s))

    def test_the_clock_makes_night(self):
        self.ticks(DAY // 2 + 1)
        self.assertTrue(self.state()['weather']['night'])
        self.assertNotIn(self.face(self.b), self.view(self.a)['agents'])


class Farming(WorldCase):
    def test_plant_berries_on_grass_and_cultivate_them(self):
        self.inventory(self.a, berries=3)
        result = self.act(self.a, type='plant', resource='berries', amount=3)
        self.assertEqual((result['x'], result['y'], result['amount']), (0, 0, 3))
        self.act(self.a, type='cultivate', resource='berries')
        patch = next(d for d in self.state()['deposits'] if (d['x'], d['y'], d['resource']) == (0, 0, 'berries'))
        self.assertGreater(patch['tended_until'], self.state()['tick'])

    def test_trees_are_not_planted_they_grow_back_by_themselves(self):
        self.inventory(self.a, wood=4)
        with self.assertRaises(RuleError):
            self.act(self.a, type='plant', resource='wood', amount=4)
        s = self.raw()
        s['config']['resources']['wood']['growth'] = {'model': 'logistic', 'rate': 0.08, 'spread': 0, 'sprouting': 0.6}
        s['deposits'].append({'x': 5, 'y': 5, 'resource': 'wood', 'amount': 0, 'growth': 0.0})
        stump = s['deposits'][-1]
        for _ in range(6 * DAY // 16):
            s['tick'] += 16
            ecology.regrow(s)
        self.assertGreaterEqual(stump['amount'], 3)           # no neighbour, no planting: it sprouts

    def test_planting_needs_a_suitable_habitat_and_a_plantable_resource(self):
        self.inventory(self.a, stone=2, fiber=2)
        with self.assertRaises(RuleError):
            self.start(self.a, type='plant', resource='stone', amount=2)
        self.modify(lambda s: s['terrain'][0].__setitem__(0, 'rock'))
        with self.assertRaises(RuleError):
            self.start(self.a, type='plant', resource='fiber', amount=2)

    def test_cultivated_patches_grow_faster(self):
        s = self.raw()
        s['deposits'] += [{'x': 0, 'y': 0, 'resource': 'berries', 'amount': 3, 'growth': 0.0},
                          {'x': 1, 'y': 0, 'resource': 'berries', 'amount': 3, 'growth': 0.0,
                           'tended_until': 10 * DAY}]
        wild, tended = s['deposits'][-2:]
        for _ in range(2 * DAY // 16):
            s['tick'] += 16
            ecology.regrow(s)
        self.assertGreater(tended['amount'], wild['amount'])


class Herding(WorldCase):
    def setUp(self):
        super().setUp()
        self.modify(lambda s: s['animals'].update(
            {'animal-x': {'id': 'animal-x', 'species': 'grazer', 'x': 0, 'y': 1}}))

    def test_tame_and_lead(self):
        self.inventory(self.a, berries=3)
        self.act(self.a, type='tame', animal='animal-x')
        animal = self.state()['animals']['animal-x']
        self.assertTrue(animal['tame'])
        self.assertEqual(animal['home'], {'x': 0, 'y': 0})
        self.assertTrue(self.view(self.a)['animals']['animal-x']['tame'])
        self.act(self.a, type='lead', animal='animal-x')
        s = self.raw()
        leader = s['agents'][self.id(self.a)]
        for x in range(1, 7):                    # walk away one cell at a time: it follows
            leader['x'] = x
            s['tick'] = x * 4
            wildlife._roam(s)
        self.assertLessEqual(wildlife.distance(s['animals']['animal-x'], leader), 1)
        leader['x'] = 20                         # out of reach: it settles where it is
        s['tick'] += 4
        wildlife._roam(s)
        self.assertNotIn('led_by', s['animals']['animal-x'])
        self.assertLessEqual(wildlife.distance(s['animals']['animal-x'], s['animals']['animal-x']['home']), 2)

    def test_a_tame_animal_stays_near_home(self):
        self.modify(lambda s: s['animals']['animal-x'].update(tame=True, home={'x': 5, 'y': 5}, x=5, y=5))
        s = self.raw()
        for step in range(1, 200):
            s['tick'] = step * 4
            wildlife._roam(s)
            self.assertLessEqual(wildlife.distance(s['animals']['animal-x'], {'x': 5, 'y': 5}), 2)

    def test_aurochs_cannot_be_tamed(self):
        self.modify(lambda s: s['animals']['animal-x'].update(species='aurochs'))
        self.inventory(self.a, berries=3)
        with self.assertRaises(RuleError):
            self.start(self.a, type='tame', animal='animal-x')

    def test_calves_of_tame_animals_are_tame(self):
        s = self.raw()
        s['animals']['animal-x'].update(tame=True, home={'x': 0, 'y': 1})
        s['animals'] = {'animal-x': s['animals']['animal-x']}
        s['config']['wildlife']['grazer']['birth_rate'] = 10_000
        s['tick'] = 4
        wildlife._breed(s)
        calves = [a for a in s['animals'].values() if a['id'] != 'animal-x']
        self.assertTrue(calves and all(c['tame'] for c in calves))


class Contagion(WorldCase):
    def adjust(self, config):
        config['illness'] = deepcopy(json.loads(CONFIG_PATH.read_text())['illness'])
        config['illness']['chance_per_day'] = 0
        config['illness']['contagion']['chance_per_day'] = 1

    def test_fever_spreads_to_neighbours_only(self):
        self.put(self.a, fever_until=10 * DAY)
        self.ticks(16)
        s = self.state()
        self.assertTrue(illness.sick(s, s['agents'][self.id(self.b)]))
        self.assertFalse(illness.sick(s, s['agents'][self.id(self.c)]))
        self.assertTrue(self.view(self.b)['agents'][self.face(self.a)]['feverish'])

    def test_recovery_brings_immunity(self):
        s = self.raw()
        a, b = s['agents'][self.id(self.a)], s['agents'][self.id(self.b)]
        b['fever_until'] = 16
        a['fever_until'] = 10 * DAY
        s['tick'] = 16
        illness.advance(s)
        self.assertNotIn('fever_until', b)
        s['tick'] = 32
        illness.advance(s)
        self.assertNotIn('fever_until', b)

    def test_tending_shortens_a_fever(self):
        self.put(self.b, fever_until=DAY)
        self.act(self.a, type='tend', target=self.face(self.b))
        self.assertLess(self.state()['agents'][self.id(self.b)]['fever_until'], DAY - DAY // 4)


class Wounds(WorldCase):
    def test_a_strike_leaves_a_visible_wound_that_bleeds(self):
        self.act(self.a, type='strike', target=self.face(self.b))
        b = self.state()['agents'][self.id(self.b)]
        self.assertAlmostEqual(b['wound'], 20, delta=0.5)
        self.assertTrue(self.view(self.a)['agents'][self.face(self.b)]['wounded'])
        s = self.raw()
        s['agents'][self.id(self.b)]['health'] = 50
        wounds.advance(s)
        self.assertLess(s['agents'][self.id(self.b)]['health'], 50)

    def test_light_wounds_close_and_bad_ones_fester(self):
        s = self.raw()
        b = s['agents'][self.id(self.b)]
        b['wound'] = 20
        for _ in range(DAY):
            wounds.advance(s)
        self.assertLess(b['wound'], 20)
        b['wound'], b['health'] = 60, 100
        for _ in range(DAY):
            wounds.advance(s)
        self.assertGreater(b['wound'], 60)

    def test_tending_dresses_a_wound(self):
        self.put(self.b, wound=60)
        self.inventory(self.a, fiber=1)
        result = self.act(self.a, type='tend', target=self.face(self.b))
        self.assertAlmostEqual(result['wound'], 45, delta=0.5)
        self.assertEqual(self.own(self.a)['inventory'], {})
        s = self.raw()
        b = s['agents'][self.id(self.b)]
        b['health'] = 50
        wounds.advance(s)
        self.assertEqual(b['health'], 50)          # a dressed wound does not bleed
        self.assertLess(b['wound'], 45)

    def test_wounds_limit_physical_skill(self):
        s = self.raw()
        b = s['agents'][self.id(self.b)]
        b['wound'] = 50
        self.assertAlmostEqual(condition.factors(s, b, 'gathering')['wound'], 0.7)

    def test_nothing_to_tend(self):
        self.inventory(self.a, fiber=1)
        with self.assertRaises(RuleError):
            self.start(self.a, type='tend', target=self.face(self.b))


class OlderWorlds(WorldCase):
    """A config written before these mechanics existed keeps working unchanged."""

    def test_old_config_loads_and_lacks_the_new_actions(self):
        config = deterministic_config()
        for section in ('seasons', 'preservation', 'farming', 'herding', 'illness', 'wounds'):
            config.pop(section, None)
        del config['perception']['darkness']
        for action in ('store', 'retrieve', 'preserve', 'plant', 'cultivate', 'tame', 'lead', 'tend'):
            del config['action_rules'][action]
        check_config(config)
        with tempfile.TemporaryDirectory() as folder:
            service = Service(Path(folder) / 'old.sqlite3', config, 'admin')
            who = service.register('admin', {'name': 'Old', 'x': 0, 'y': 0})
            with self.assertRaises(RuleError):
                service.command(who['token'], {'type': 'store', 'resources': {'wood': 1}})
            for _ in range(DAY):
                service.advance_tick()
            state = service.read('admin', researcher=True)
            self.assertNotIn('season', state['weather'])
            service.store.close() if hasattr(service.store, 'close') else None
