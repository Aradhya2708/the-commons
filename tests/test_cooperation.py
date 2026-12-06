"""Group hunts, tools and crafting, learning from someone better, and sleep."""
from commons.body import condition, skills, tools
from commons.rules import RuleError
from commons.senses import perception
from support import WorldCase


class GroupHunt(WorldCase):
    def aurochs_between_a_and_b(self):
        animal = next(a for a in self.state()['animals'].values() if a['species'] == 'aurochs')
        x, y = animal['x'], animal['y']
        self.put(self.a, x=x, y=y)
        spot = next((nx, ny) for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                    if self.state()['terrain'][ny][nx] != 'water')
        self.put(self.b, x=spot[0], y=spot[1])
        return animal

    def test_one_hunter_cannot_bring_down_an_aurochs(self):
        animal = self.aurochs_between_a_and_b()
        self.act(self.a, expect='interrupted', type='hunt', animal=animal['id'])
        self.assertIn(animal['id'], self.state()['animals'])

    def test_two_hunters_together_share_the_yield(self):
        animal = self.aurochs_between_a_and_b()
        self.start(self.a, type='hunt', animal=animal['id'])
        self.start(self.b, type='hunt', animal=animal['id'])
        self.ticks(6)
        self.assertNotIn(animal['id'], self.state()['animals'])
        meat = [self.own(w)['inventory'].get('meat', 0) for w in (self.a, self.b)]
        piles = sum(p['goods'].get('meat', 0) for p in self.state()['piles'].values())
        self.assertEqual(sum(meat) + piles, 16)
        self.assertTrue(all(m > 0 for m in meat))
        statuses = [e['data']['status'] for e in self.events() if e['type'] == 'action.completed']
        self.assertEqual(statuses, ['succeeded', 'succeeded'])


class Tools(WorldCase):
    def test_crafting_consumes_materials_and_makes_a_tool(self):
        self.inventory(self.a, wood=2, stone=1)
        self.act(self.a, type='craft', tool='spear')
        self.assertEqual(self.own(self.a)['inventory'], {'spear': 1})
        with self.assertRaises(RuleError): self.act(self.a, type='craft', tool='spear')
        with self.assertRaises(RuleError): self.act(self.a, type='craft', tool='laser')

    def test_a_tool_cuts_failure_without_making_success_certain(self):
        s = self.state()
        s['config']['skills']['hunting'].update(minimum_success=.2, maximum_success=.95)
        a = s['agents'][self.id(self.a)]
        bare = skills.probability(s, a, 'hunting')
        a['inventory']['spear'] = 1
        armed = skills.probability(s, a, 'hunting')
        self.assertAlmostEqual(1 - armed, (1 - bare) * (1 - 0.35))
        self.assertLess(armed, 1)

    def test_tools_can_break_with_use(self):
        s = self.state()
        s['config']['tools']['spear']['break_chance'] = 1.0
        a = s['agents'][self.id(self.a)]
        a['inventory']['spear'] = 1
        self.assertEqual(tools.wear(s, a, 'hunting', 'attempt'), 'spear')
        self.assertNotIn('spear', a['inventory'])


class Teaching(WorldCase):
    def test_practising_beside_a_skilled_worker_learns_faster(self):
        self.put(self.a, x=8, y=12)
        self.put(self.b, x=8, y=13)
        self.modify(lambda s: s['agents'][self.id(self.b)]['skills'].update(gathering=90))
        s = self.state()
        a = s['agents'][self.id(self.a)]
        self.assertEqual(skills.teacher_gap(s, a, 'gathering'), 0)       # B is idle: nothing to watch
        self.start(self.b, type='gather', resource='wood', amount=1, x=8, y=12)
        s = self.state()
        a = s['agents'][self.id(self.a)]
        self.assertEqual(skills.teacher_gap(s, a, 'gathering'), 70)
        taught = skills.learn(s, dict(a, skills=dict(a['skills'])), 'gathering', True, 70)
        alone = skills.learn(s, dict(a, skills=dict(a['skills'])), 'gathering', True, 0)
        self.assertAlmostEqual((taught['after'] - taught['before']) / (alone['after'] - alone['before']), 2.4)


class Sleep(WorldCase):
    def test_sleep_restores_energy_and_blinds(self):
        self.put(self.a, energy=20)
        self.start(self.a, type='sleep', ticks=256)
        s = self.state()
        self.assertFalse(perception.detects(s, s['agents'][self.id(self.a)], {'x': 1, 'y': 0}))
        self.assertTrue(self.view(self.b)['agents'][self.face(self.a)]['asleep'])
        self.ticks(256)
        self.assertAlmostEqual(self.own(self.a)['energy'], 100, delta=0.5)   # 20 + 384/4, capped at 100
        self.assertIsNone(self.own(self.a)['busy'])

    def test_sleep_length_is_bounded(self):
        for ticks in (2, 5000, 'long'):
            with self.assertRaises(RuleError): self.start(self.a, type='sleep', ticks=ticks)

    def test_exhaustion_lowers_capability(self):
        self.modify(lambda s: s['config']['energy'].update(capability_at_zero=0.5))
        s = self.state()
        a = s['agents'][self.id(self.a)]
        a['energy'] = 0
        self.assertAlmostEqual(condition.capability(s, a, 'gathering'), 0.5)
