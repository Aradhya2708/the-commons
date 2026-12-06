"""Exercise the new rules through the usual world and action interfaces."""
from unittest.mock import patch

from commons.body import skills
from commons.config import load_config
from commons.rules import RuleError
from support import CONFIG_PATH, WorldCase


class Frontier(WorldCase):
    def adjust(self, config):
        frontier = load_config(CONFIG_PATH.with_name('frontier.json'))
        for section in ('resources', 'tools', 'illness', 'wildlife'):
            config[section] = frontier[section]

    def test_tool_recipe_requires_skill_and_reduces_action_time(self):
        self.inventory(self.a, stone_axe=1, fiber=2)
        with self.assertRaisesRegex(RuleError, 'requires crafting skill 24'):
            self.start(self.a, type='craft', tool='hafted_axe')
        self.modify(lambda s: s['agents'][self.id(self.a)]['skills'].update(crafting=24))
        self.act(self.a, type='craft', tool='hafted_axe')
        self.assertEqual(self.own(self.a)['inventory'], {'hafted_axe': 1})
        self.modify(lambda s: s['deposits'].append(
            {'resource': 'berries', 'x': 0, 'y': 0, 'amount': 4, 'growth': 0}))
        task = self.start(self.a, type='gather', resource='berries', amount=1, x=0, y=0)
        self.assertEqual(task['finishes_tick'] - task['started_tick'], 2)
        state = self.raw()
        actor = state['agents'][self.id(self.a)]
        state['config']['skills']['gathering'].update(minimum_success=0.5, maximum_success=0.9)
        with_tool = skills.probability(state, actor, 'gathering')
        actor['inventory'].clear()
        self.assertGreater(with_tool, skills.probability(state, actor, 'gathering'))

    def test_fever_is_private_reduces_capability_and_clears(self):
        self.put(self.a, warmth=0)
        self.modify(lambda s: s['config']['illness'].update(interval=1, duration_days=0.01, chance_per_day=1))
        self.ticks(1)
        self.assertTrue(self.service.player_view(self.a['token'])[1]['agents'][0]['fever'])
        self.assertNotIn('fever_until', self.view(self.b)['agents'][self.face(self.a)])
        state = self.raw()
        actor = state['agents'][self.id(self.a)]
        self.assertLess(skills.probability(state, actor, 'building'), 1)
        self.ticks(actor['fever_until'] - state['tick'])
        self.assertNotIn('fever_until', self.own(self.a))
        self.assertIn('illness.recovered', {e['type'] for e in self.events(self.a)})

    def test_wolf_respects_fire_then_attacks_when_it_goes_out(self):
        def prepare(state):
            state['config']['time']['wildlife_interval'] = 1
            state['animals'] = {'wolf': {'id': 'wolf', 'species': 'wolf', 'x': 0, 'y': 1}}
            state['fires']['fire'] = {'x': 0, 'y': 0, 'fuel': 1}
        self.modify(prepare)
        with patch('commons.world.wildlife.random.Random.choices', side_effect=lambda cells, **kw: cells[:1]):
            self.ticks(3)
        attacks = [e for e in self.events(self.a) if e['type'] == 'predator.attack']
        self.assertEqual([e['tick'] for e in attacks], [2])
        self.assertLess(self.own(self.a)['health'], 90)
