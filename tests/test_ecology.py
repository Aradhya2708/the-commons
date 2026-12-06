"""Stock-dependent regrowth, reseeding, and wildlife that roams, breeds and can be wiped out."""
from commons.world import ecology, terrain, wildlife
from support import WorldCase


def regrow_days(state, n):
    """Advance only the ecology clock by n days."""
    step = state['config']['time']['resource_interval']
    for _ in range(round(n * state['config']['time']['ticks_per_day'] / step)):
        state['tick'] += step
        ecology.regrow(state)


class Regrowth(WorldCase):
    def berry(self, s):
        return next(d for d in s['deposits'] if d['resource'] == 'berries')

    def test_logistic_growth_rewards_restraint(self):
        s = self.state()
        bush = self.berry(s)
        s['config']['resources']['berries']['growth']['rate'] = 0.4
        bush['amount'], bush['growth'] = 6, 0.0   # half full: 0.4 * 6 * (1 - 6/12) = 1.2 a day
        regrow_days(s, 2)
        healthy_gain = bush['amount'] - 6
        bush['amount'], bush['growth'] = 1, 0.0   # stripped: 0.4 * 1 * 11/12 = 0.37 a day
        regrow_days(s, 2)
        stripped_gain = bush['amount'] - 1
        self.assertEqual((healthy_gain, stripped_gain), (2, 0))

    def test_stripped_patch_stays_empty_without_a_full_neighbour(self):
        s = self.state()
        for d in s['deposits']:
            if d['resource'] == 'fiber':
                d['amount'] = 0
        regrow_days(s, 30)
        self.assertTrue(all(d['amount'] == 0 for d in s['deposits'] if d['resource'] == 'fiber'))

    def test_empty_patch_can_be_reseeded_by_full_neighbour(self):
        s = self.state()
        s['config']['resources']['fiber']['growth']['spread'] = 64.0   # certain within one interval
        fiber = [d for d in s['deposits'] if d['resource'] == 'fiber']
        cells = {(d['x'], d['y']) for d in fiber}
        target = next(d for d in fiber if any(c in cells for c in terrain.neighbours(d['x'], d['y'])))
        target['amount'] = 0
        regrow_days(s, 1 / 64)
        self.assertEqual(target['amount'], 1)

    def test_stone_never_returns_and_water_is_rain_fed(self):
        s = self.state()
        stone = next(d for d in s['deposits'] if d['resource'] == 'stone')
        water = next(d for d in s['deposits'] if d['resource'] == 'water')
        stone['amount'], water['amount'] = 0, 0
        regrow_days(s, 0.5)
        self.assertEqual((stone['amount'], water['amount']), (0, 50))


class Wildlife(WorldCase):
    def test_herds_start_in_habitat_and_roam_on_land(self):
        s = self.state()
        species = [a['species'] for a in s['animals'].values()]
        self.assertEqual((species.count('grazer'), species.count('aurochs')), (8, 3))
        before = s['animals']
        self.modify(lambda st: st.update(tick=9999))
        self.ticks(1)
        after = self.state()['animals']
        self.assertNotEqual(before, after)
        for animal in after.values():
            self.assertTrue(terrain.walkable(self.state(), animal['x'], animal['y']))

    def test_herds_breed_towards_carrying_capacity_and_extinction_is_final(self):
        s = self.state()
        s['config']['wildlife']['grazer']['birth_rate'] = 1024.0     # near-certain each tick
        s['config']['time']['wildlife_interval'] = 1
        for _ in range(40):
            s['tick'] += 1
            wildlife.advance(s)
        grazers = [a for a in s['animals'].values() if a['species'] == 'grazer']
        self.assertGreater(len(grazers), 8)
        self.assertLessEqual(len(grazers), 16)
        s['animals'] = {k: a for k, a in s['animals'].items() if a['species'] != 'grazer'}
        for _ in range(40):
            s['tick'] += 1
            wildlife.advance(s)
        self.assertFalse(any(a['species'] == 'grazer' for a in s['animals'].values()))


class Hunting(WorldCase):
    def grazer(self):
        return next(a for a in self.state()['animals'].values() if a['species'] == 'grazer')

    def test_single_hunter_takes_a_grazer(self):
        animal = self.grazer()
        self.put(self.a, x=animal['x'], y=animal['y'])
        result = self.act(self.a, type='hunt', animal=animal['id'])
        self.assertEqual(result['resources'], {'meat': 4, 'hide': 2})
        with self.assertRaises(Exception): self.act(self.a, type='hunt', animal=animal['id'])

    def test_interrupted_hunt_has_no_loot_or_learning(self):
        animal = self.grazer()
        self.put(self.a, x=animal['x'], y=animal['y'])
        self.start(self.a, type='hunt', animal=animal['id'])
        self.modify(lambda s: s['animals'][animal['id']].update(x=31, y=0))
        before = self.own(self.a)['skills']['hunting']
        self.ticks(6)
        self.assertEqual(self.own(self.a)['inventory'], {})
        self.assertEqual(self.own(self.a)['skills']['hunting'], before)
