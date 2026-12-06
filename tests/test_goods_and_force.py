"""Goods on the ground, the dead, carrying limits, spoilage, taking and striking."""
from unittest.mock import patch
from commons import goods, tick
from commons.rules import RuleError
from support import WorldCase


class Ground(WorldCase):
    def test_drop_and_pick_up_from_adjacent_cell(self):
        self.inventory(self.a, wood=3)
        self.act(self.a, type='drop', resources={'wood': 2})
        self.assertEqual(self.view(self.b)['piles']['0,0']['goods'], {'wood': 2})
        self.act(self.b, type='pick_up', x=0, y=0, resources={'wood': 2})
        self.assertEqual(self.own(self.b)['inventory'], {'wood': 2})
        self.assertNotIn('0,0', self.state()['piles'])
        with self.assertRaises(RuleError): self.act(self.b, type='pick_up', x=0, y=0, resources={'wood': 1})

    def test_the_dead_leave_their_goods_and_visible_remains(self):
        self.inventory(self.a, wood=2, berries=3)
        self.put(self.a, food=0, water=0, warmth=0, health=.01)
        self.ticks(1)
        self.assertEqual(self.state()['piles']['0,0']['goods'], {'wood': 2, 'berries': 3})
        seen = self.view(self.b)['agents'][self.face(self.a)]
        self.assertFalse(seen['alive'])
        deaths = [e for e in self.events(self.b) if e['type'] == 'death']
        self.assertEqual(deaths[0]['actor'], self.face(self.a))
        self.modify(lambda s: s.update(tick=s['tick'] + 3 * 1024 + 1))
        self.assertNotIn(self.face(self.a), self.view(self.b)['agents'])


class Carrying(WorldCase):
    def test_weight_limits_what_can_be_carried_and_baskets_help(self):
        self.inventory(self.a, stone=10)                    # 30 of 30 capacity
        self.put(self.a, x=8, y=12)
        with self.assertRaises(RuleError): self.act(self.a, type='gather', resource='wood', amount=1)
        self.assertEqual(self.own(self.a)['carrying'], {'load': 30, 'capacity': 30})
        self.inventory(self.a, basket=1)
        self.act(self.a, type='gather', resource='wood', amount=4)
        self.assertEqual(self.own(self.a)['inventory']['wood'], 4)

    def test_children_carry_less(self):
        kid = self.admit('Kid', 5, 5, age=9)
        self.assertLess(self.own(kid)['carrying']['capacity'], 30 * 0.7)

    def test_hunt_share_that_does_not_fit_is_left_on_the_ground(self):
        animal = next(a for a in self.state()['animals'].values() if a['species'] == 'grazer')
        self.put(self.a, x=animal['x'], y=animal['y'])
        self.inventory(self.a, stone=9)                     # 3 of capacity left
        self.act(self.a, type='hunt', animal=animal['id'])
        pile = self.state()['piles'][f"{animal['x']},{animal['y']}"]['goods']
        carried = self.own(self.a)['inventory']
        self.assertEqual(carried.get('meat', 0) + pile.get('meat', 0), 4)
        self.assertEqual(carried.get('hide', 0) + pile.get('hide', 0), 2)
        self.assertLessEqual(self.own(self.a)['carrying']['load'], 30)


class Spoilage(WorldCase):
    def test_perishables_rot_in_hands_and_on_the_ground_but_wood_does_not(self):
        self.inventory(self.a, meat=20, wood=5)
        self.inventory(self.b, berries=10)
        self.act(self.b, type='drop', resources={'berries': 10})
        s = self.raw()
        for _ in range(1024):                                  # one day, in memory
            tick.advance(s)
            for agent in s['agents'].values():
                agent.update(food=100, water=100, warmth=100)  # keep everyone alive meanwhile
        inventory = s['agents'][self.id(self.a)]['inventory']
        self.assertLess(inventory.get('meat', 0), 18)          # ~28% of meat rots per day
        self.assertEqual(inventory['wood'], 5)
        self.assertLess(s['piles'].get('1,0', {'goods': {}})['goods'].get('berries', 0), 10)

    def test_spoilage_rate_matches_shelf_life(self):
        s = self.state()
        container = {'meat': 1000}
        for step in range(64):                               # one day of resource intervals
            s['tick'] += 16
            goods.spoil(s, container, 'test')
        self.assertAlmostEqual(container['meat'], 1000 * (1 - 1 / (3 * 64)) ** 64, delta=40)


class Force(WorldCase):
    def test_take_moves_goods_and_the_victim_knows_who(self):
        self.inventory(self.b, berries=3)
        result = self.act(self.a, type='take', target=self.face(self.b), resources={'berries': 2})
        self.assertEqual(result['resources'], {'berries': 2})
        self.assertEqual(self.own(self.a)['inventory'], {'berries': 2})
        notice = [e for e in self.events(self.b) if e['type'] == 'action.completed' and e['data']['type'] == 'take']
        self.assertEqual(notice[-1]['actor'], self.face(self.a))

    def test_resistance_can_foil_a_grab_and_sleepers_cannot_resist(self):
        self.modify(lambda s: s['config']['conflict'].update(resistance=1.0))
        self.inventory(self.b, berries=3)
        self.act(self.a, expect='failed', type='take', target=self.face(self.b), resources={'berries': 1})
        self.assertEqual(self.own(self.b)['inventory'], {'berries': 3})
        self.start(self.b, type='sleep', ticks=64)
        self.act(self.a, type='take', target=self.face(self.b), resources={'berries': 1})

    def test_strike_injures_wakes_and_can_kill(self):
        self.start(self.b, type='sleep', ticks=64)
        result = self.act(self.a, type='strike', target=self.face(self.b))
        self.assertTrue(result['woke'])
        self.assertIsNone(self.own(self.b)['busy'])
        self.assertAlmostEqual(self.own(self.b)['health'], 80, delta=0.5)
        self.put(self.b, health=10)
        self.assertTrue(self.act(self.a, type='strike', target=self.face(self.b))['killed'])
        self.assertEqual(self.state()['agents'][self.id(self.b)]['cause_of_death'], 'violence')

    def test_infants_cannot_be_targeted(self):
        baby = self.admit('Baby', 0, 1, age=0.5)
        with self.assertRaises(RuleError): self.start(self.a, type='strike', target=self.face(baby))
