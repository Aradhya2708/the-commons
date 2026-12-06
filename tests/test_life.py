"""Intimacy, conception, pregnancy, birth, claiming a child, care, ageing."""
from commons import tick
from commons.actions import scheduler
from commons.body import appearance, condition, lifecycle, needs
from commons.rules import RuleError
from support import WorldCase


def days(state, n):
    """Run the world in memory for n days, keeping everyone fed, watered and warm."""
    for _ in range(round(n * state['config']['time']['ticks_per_day'])):
        tick.advance(state)
        for agent in state['agents'].values():
            if agent['alive']:
                agent.update(food=100, water=100, warmth=100)


class Intimacy(WorldCase):
    def adjust(self, config):
        config['life']['conception_chance'] = 1.0

    def together(self):
        self.start(self.a, type='intimacy', partner=self.face(self.b))
        self.start(self.b, type='intimacy', partner=self.face(self.a))
        self.ticks(6)

    def test_needs_both_to_choose_it(self):
        task = self.start(self.a, type='intimacy', partner=self.face(self.b))
        self.ticks(6)
        self.assertEqual(self.completed(self.a, task['id'])['status'], 'interrupted')
        self.assertIsNone(self.state()['agents'][self.id(self.a)]['pregnancy'])

    def test_mutual_intimacy_only_costs_energy_and_is_private(self):
        before = {w['agent']['id']: self.own(w) for w in (self.a, self.b)}
        self.together()
        for who in (self.a, self.b):
            after = self.own(who)
            self.assertLess(after['energy'], before[self.id(who)]['energy'] - 2.5)
            self.assertEqual(after['skills'], before[self.id(who)]['skills'])
            self.assertNotIn('bonding', after)                     # no payoff need exists
        self.assertFalse([e for e in self.events(self.c) if e['type'] == 'action.completed'])

    def test_conception_is_secret_until_noticed_and_the_father_is_never_told(self):
        self.together()
        mother = self.state()['agents'][self.id(self.a)]
        self.assertIsNotNone(mother['pregnancy'])
        self.assertIsNone(self.own(self.a)['pregnancy'])          # she does not know yet
        s = self.raw()
        days(s, 1.6)
        self.assertTrue(s['agents'][self.id(self.a)]['pregnancy']['noticed'])
        self.commit(s)
        self.assertIsNotNone(self.own(self.a)['pregnancy'])
        self.assertNotIn('father', self.own(self.a)['pregnancy'])
        self.assertFalse([e for e in self.events(self.b) if 'pregnan' in e['type']])
        self.assertFalse(self.view(self.b)['agents'][self.face(self.a)]['pregnant'])   # not showing yet

    def test_no_conception_outside_fertile_ages_or_between_same_sex(self):
        s = self.state()
        older = dict(s['agents'][self.id(self.a)], born_tick=s['tick'] - 50 * 12 * 1024)
        self.assertFalse(lifecycle.conceive(s, older, s['agents'][self.id(self.b)], 'x'))
        self.assertFalse(lifecycle.conceive(s, s['agents'][self.id(self.b)], s['agents'][self.id(self.b)], 'y'))


class Pregnancy(WorldCase):
    def adjust(self, config):
        config['life']['conception_chance'] = 1.0

    def pregnant_world(self):
        s = self.raw()
        lifecycle.conceive(s, s['agents'][self.id(self.a)], s['agents'][self.id(self.b)], 'test')
        return s

    def test_pregnancy_toils_needs_capability_and_shows(self):
        s = self.pregnant_world()
        mother, father = s['agents'][self.id(self.a)], s['agents'][self.id(self.b)]
        mother['food'] = father['food'] = 100
        for _ in range(100):
            needs.advance(s)
        self.assertLess(mother['food'], father['food'] - 1)       # eats for two
        s['tick'] += 5 * 1024
        self.assertLess(condition.capability(s, mother, 'gathering'), 0.9)
        self.assertTrue(appearance.visibly_pregnant(s, mother))

    def test_birth_costs_health_and_gives_an_uncontrolled_carried_newborn(self):
        s = self.pregnant_world()
        days(s, 9.05)
        mother = s['agents'][self.id(self.a)]
        child = next(a for a in s['agents'].values() if a.get('mother') == mother['id'])
        self.assertEqual(child['carried_by'], mother['id'])
        self.assertFalse(child['controlled'])
        self.assertEqual((child['x'], child['y']), (mother['x'], mother['y']))
        self.assertEqual(child['father'], self.id(self.b))
        self.assertGreater(mother['lactating_until'], s['tick'])

    def test_birth_can_kill_a_weak_mother(self):
        s = self.pregnant_world()
        s['agents'][self.id(self.a)]['pregnancy']['due_tick'] = s['tick'] + 1
        s['agents'][self.id(self.a)]['health'] = 10
        events = tick.advance(s)
        self.assertFalse(s['agents'][self.id(self.a)]['alive'])
        self.assertEqual(s['agents'][self.id(self.a)]['cause_of_death'], 'childbirth')
        self.assertTrue(any(e.kind == 'birth' for e in events))

    def test_child_outgrows_carrying_and_can_walk(self):
        s = self.pregnant_world()
        mother = s['agents'][self.id(self.a)]
        s['tick'] = mother['pregnancy']['due_tick']
        birth = next(e for e in lifecycle.advance(s) if e.kind == 'birth')
        child = s['agents'][birth.data['child']]
        s['tick'] += 2 * s['config']['time']['days_per_year'] * s['config']['time']['ticks_per_day']
        events = lifecycle.advance(s)
        self.assertIsNone(child['carried_by'])
        self.assertNotEqual((child['x'], child['y']), (mother['x'], mother['y']))
        self.assertTrue(any(e.kind == 'child.walking' and e.actor == child['id'] for e in events))
        scheduler.submit(s, child['id'], {'type': 'move', 'dx': 1, 'dy': 0})

    def test_a_strike_can_end_a_pregnancy(self):
        self.modify(lambda s: s['config']['conflict'].update(miscarriage_chance=1.0))
        s = self.pregnant_world()
        self.commit(s)
        result = self.act(self.b, type='strike', target=self.face(self.a))
        self.assertTrue(result['pregnancy_lost'])
        self.assertIsNone(self.state()['agents'][self.id(self.a)]['pregnancy'])


class Children(WorldCase):
    def adjust(self, config):
        config['life']['conception_chance'] = 1.0

    def newborn(self):
        """A just-born child of A and B, carried by A, committed to the world."""
        s = self.raw()
        lifecycle.conceive(s, s['agents'][self.id(self.a)], s['agents'][self.id(self.b)], 'test')
        s['agents'][self.id(self.a)]['pregnancy']['due_tick'] = s['tick'] + 1
        events = tick.advance(s)
        self.commit(s, events)
        return next(a for a in s['agents'].values() if a.get('mother') == self.id(self.a)), events

    def test_mother_sees_birth_and_learns_the_face_only(self):
        child, events = self.newborn()
        birth = next(e for e in self.events(self.a) if e['type'] == 'birth')
        self.assertEqual(birth['data']['child'], child['face'])
        self.assertNotIn(child['id'], str(self.events(self.a)))

    def test_whoever_holds_the_child_can_claim_it_once(self):
        child, _ = self.newborn()
        with self.assertRaises(RuleError): self.service.claim(self.c['token'], {'child': child['face'], 'name': 'X'})
        claimed = self.service.claim(self.a['token'], {'child': child['face'], 'name': 'Kit'})
        self.assertEqual(claimed['agent']['name'], 'Kit')
        with self.assertRaises(RuleError): self.service.claim(self.b['token'], {'child': child['face'], 'name': 'Y'})
        kid = {'agent': {'id': child['id'], 'face': child['face']}, 'token': claimed['token']}
        self.act(kid, type='say', text='waaah')                    # infants can cry
        with self.assertRaises(RuleError): self.start(kid, type='move', dx=1, dy=0)

    def test_carrying_moves_the_infant_and_nursing_feeds_it(self):
        child, _ = self.newborn()
        self.act(self.a, type='move', dx=0, dy=1)
        self.assertEqual((self.state()['agents'][child['id']]['x'], self.state()['agents'][child['id']]['y']), (0, 1))
        self.modify(lambda s: s['agents'][child['id']].update(food=20))
        mother_food = self.own(self.a)['food']
        self.act(self.a, type='nurse', child=child['face'])
        kid = self.state()['agents'][child['id']]
        self.assertGreater(kid['food'], 45)
        self.assertLess(self.own(self.a)['food'], mother_food - 9)   # milk costs the mother
        with self.assertRaises(RuleError): self.act(self.b, type='nurse', child=child['face'])

    def test_infants_need_less_and_milk_is_their_drink(self):
        child, _ = self.newborn()
        s = self.raw()
        kid, mother = s['agents'][child['id']], s['agents'][self.id(self.a)]
        kid['water'] = mother['water'] = 100
        for _ in range(512):
            needs.advance(s)
        self.assertAlmostEqual(100 - kid['water'], (100 - mother['water']) * 0.2, delta=0.5)
        self.modify(lambda st: st['agents'][child['id']].update(water=30))
        self.act(self.a, type='nurse', child=child['face'])
        self.assertGreater(self.state()['agents'][child['id']]['water'], 69)

    def test_breastfeeding_suppresses_fertility(self):
        s = self.raw()
        mother, father = s['agents'][self.id(self.a)], s['agents'][self.id(self.b)]
        mother['lactating_until'] = s['tick'] + 1000
        s['config']['life']['lactation_fertility'] = 0.0
        self.assertFalse(lifecycle.conceive(s, mother, father, 'while-nursing'))
        mother['lactating_until'] = s['tick'] - 1
        self.assertTrue(lifecycle.conceive(s, mother, father, 'after-weaning'))

    def test_infants_share_a_tile_and_can_be_handed_over(self):
        child, _ = self.newborn()
        self.act(self.a, type='put_down')
        self.act(self.b, type='carry', child=child['face'])
        self.assertEqual(self.state()['agents'][child['id']]['carried_by'], self.id(self.b))
        self.assertEqual(self.own(self.b)['carrying']['capacity'], 30 - 8)

    def test_child_inherits_from_parents_and_grows(self):
        child, _ = self.newborn()
        parents = [self.state()['agents'][self.id(w)]['adult_height_cm'] for w in (self.a, self.b)]
        self.assertLessEqual(abs(child['adult_height_cm'] - sum(parents) / 2), 8)
        self.assertNotIn(child['face'], (self.face(self.a), self.face(self.b)))
        young = self.state()['agents'][child['id']]['height_cm']
        self.modify(lambda s: s.update(tick=s['tick'] + 10 * 12 * 1024))
        self.assertGreater(self.state()['agents'][child['id']]['height_cm'], young + 40)


class Ageing(WorldCase):
    def test_capability_rises_through_childhood_and_falls_in_old_age(self):
        s = self.state()
        a = s['agents'][self.id(self.a)]
        at = lambda years: (a.update(born_tick=s['tick'] - round(years * 12 * 1024)), condition.capability(s, a, 'hunting'))[1]
        self.assertLess(at(5), at(12))
        self.assertEqual(at(30), 1.0)
        self.assertLess(at(70), 0.75)

    def test_old_age_eventually_kills(self):
        s = self.raw()
        s['config']['life']['mortality_per_year_at_birth'] = 0.002
        a = s['agents'][self.id(self.c)]
        a['born_tick'] = s['tick'] - 110 * 12 * 1024
        days(s, 6)
        self.assertFalse(a['alive'])
        self.assertEqual(a['cause_of_death'], 'old age')



class NoBuiltInValues(WorldCase):
    def test_company_care_and_intimacy_have_no_hidden_payoff(self):
        s = self.state()
        a = s['agents'][self.id(self.a)]
        self.assertNotIn('bonding', a)
        self.assertNotIn('bonding', s['config'])
        self.assertEqual(condition.learning(s, a), 1.0)            # learning depends on health only
        self.assertEqual(set(condition.factors(s, a, 'gathering')), {'age', 'energy', 'pregnancy'})
