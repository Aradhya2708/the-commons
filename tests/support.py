"""Shared fixture: a small deterministic world with three agents.

Physical regression tests force skill checks to succeed and senses to be
reliable, and switch off background randomness (wandering animals, death of old
age, condition penalties, fever) and seasons. Tests that study a probabilistic rule switch it back on
or patch the roll.
"""
import tempfile
import unittest
from pathlib import Path
from commons.app.service import Service
from commons.config import load_config

CONFIG_PATH = Path(__file__).resolve().parents[1] / 'config' / 'world.json'


def deterministic_config():
    config = load_config(CONFIG_PATH)
    for rule in config['skills'].values():
        rule['minimum_success'] = rule['maximum_success'] = 1
    config['perception']['distance_penalty'] = 0
    config['time']['wildlife_interval'] = 10_000
    config['life']['mortality_per_year_at_birth'] = 0
    config['energy']['capability_at_zero'] = 1
    config['conflict']['resistance'] = 0
    config.pop('seasons', None)       # every day alike, unless a test brings seasons back
    config.pop('illness', None)       # nobody falls ill by chance
    return config


class WorldCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'world.sqlite3'
        self.config = deterministic_config()
        self.adjust(self.config)
        self.service = Service(self.path, self.config, 'admin')
        self.a = self.admit('A', 0, 0, sex='female', age=25)
        self.b = self.admit('B', 1, 0, sex='male', age=25)
        self.c = self.admit('C', 31, 21)

    def adjust(self, config):
        """Override in a test class to change the config before the world exists."""

    def tearDown(self):
        self.temp.cleanup()

    # ---- helpers -------------------------------------------------------------------

    def admit(self, name, x, y, **body):
        return self.service.register('admin', {'name': name, 'x': x, 'y': y, **body})

    def id(self, who):
        return who['agent']['id']

    def face(self, who):
        return who['agent']['face']

    def act(self, who, expect='succeeded', **command):
        """Start an action, run the clock until it finishes, return its result."""
        task = self.service.command(who['token'], command)['result']
        while self.state()['tick'] < task['finishes_tick']:
            self.service.advance_tick()
        done = self.completed(who, task['id'])
        self.assertEqual(done['status'], expect, done.get('reason'))
        return done.get('result')

    def completed(self, who, action_id):
        return [e['data'] for e in self.events(who)
                if e['type'] == 'action.completed' and e['data']['action_id'] == action_id][-1]

    def start(self, who, **command):
        return self.service.command(who['token'], command)['result']

    def ticks(self, n):
        for _ in range(n):
            self.service.advance_tick()

    def events(self, who=None):
        if who is None:
            return self.service.read('admin', after=0, researcher=True)['events']
        return self.service.read(who['token'], after=0)['events']

    def state(self):
        return self.service.read('admin', researcher=True)

    def view(self, who):
        return self.service.read(who['token'])

    def own(self, who):
        return self.view(who)['agents'][self.id(who)]

    def raw(self):
        """The stored world dict itself, for driving the engine in memory (fast)."""
        with self.service.store.transaction() as db:
            return self.service.store.read(db)

    def commit(self, state, events=()):
        """Store a world driven in memory, together with the events it produced."""
        with self.service.store.transaction() as db:
            for e in events:
                self.service.store.emit(db, state, e.kind, e.actor, e.data, e.audience)
            self.service.store.save(db, state)

    def modify(self, callback):
        """Set up conditions directly (not a researcher-facing API)."""
        with self.service.store.transaction() as db:
            state = self.service.store.read(db)
            callback(state)
            self.service.store.save(db, state)

    def put(self, who, **fields):
        self.modify(lambda s: s['agents'][self.id(who)].update(fields))

    def inventory(self, who, **resources):
        self.modify(lambda s: s['agents'][self.id(who)]['inventory'].update(resources))
