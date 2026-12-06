"""Application boundary: credentials, transactions, and everything clients do.

    players (agents)   join with a code, act, claim newborns, read and watch their own senses
    researchers        admit agents, read and watch everything, replay, run the clock,
                       open or close admission, and intervene as god (god.py)

All physics lives below this layer. Every tick also yields a render frame
(frames.py): the true one goes to researcher viewers and, unless recording is
off, is stored for replay; each agent someone is watching as a player also gets
its own view. Frames are output only; nothing reads them back into the world.

Things that happen between ticks (admissions, claims, god's interventions) are
stored as events at once and also shown in the next frame.
"""
import hashlib
import random
import secrets
import threading
from uuid import uuid4
from .. import genesis, god, tick
from ..actions import scheduler
from ..actions.registry import check_config
from ..body import appearance, lifecycle
from ..events import Event
from ..rules import RuleError
from ..senses import observation
from ..state import VERSION, body, occupied
from ..world.terrain import distance, walkable
from . import conversations, frames
from .broadcast import Broadcast
from .storage import Store


class Unauthorized(Exception):
    pass


class Service:
    MAX_FRAMES_PER_READ = 1024

    def __init__(self, path, config, admin_token, record_frames=True):
        if not admin_token:
            raise ValueError("An administrator token is required")
        check_config(config)
        self.admin_token = admin_token
        self.record_frames = record_frames
        self.broadcast = Broadcast()
        self.between_ticks = []                   # events since the last tick, for the next frame
        self.between_lock = threading.Lock()
        self.clock = None
        self.clock_config_lock = threading.Lock()
        self.store = Store(path)
        self.speech = conversations.SpeechLog(self.store)
        with self.store.transaction() as db:
            state = self.store.read(db)
            if state is None:
                state = genesis.new_world(config)
                self.store.save(db, state)
                self.store.emit(db, state, "world.created", None, {"rules_version": VERSION})
                if record_frames:
                    self.store.record_frame(db, state['tick'], frames.pack(frames.render(state)))
            elif state.get('version') != VERSION:
                raise ValueError('This world uses older rules; select a new database')
            elif state["config"] != config:
                raise ValueError("Configuration differs from persisted world; use a new database for a new experiment")

    # ---- credentials ---------------------------------------------------------------

    def admin(self, token):
        if not secrets.compare_digest(token or "", self.admin_token):
            raise Unauthorized("Administrator credential required")

    def is_admin(self, token):
        return secrets.compare_digest(token or "", self.admin_token)

    def identity(self, db, token):
        digest = hashlib.sha256((token or "").encode()).hexdigest()
        row = db.execute("SELECT agent FROM credentials WHERE digest=?", (digest,)).fetchone()
        if not row:
            raise Unauthorized("Agent credential required")
        return row["agent"]

    def _issue(self, db, identity):
        credential = secrets.token_urlsafe(32)
        db.execute("INSERT INTO credentials VALUES (?,?)", (hashlib.sha256(credential.encode()).hexdigest(), identity))
        return credential

    # ---- admission and claiming -----------------------------------------------------

    def register(self, token, data):
        self.admin(token)
        name = _name(data)
        with self.store.transaction() as db:
            state = self.store.read(db)
            x, y = data.get("x", 0), data.get("y", 0)
            if type(x) is not int or type(y) is not int or not walkable(state, x, y) or occupied(state, x, y):
                raise RuleError('Initial position must be unoccupied land')
            return self._admit(db, state, name, x, y, data, _skills(state, data.get('skills', {})))

    def _admit(self, db, state, name, x, y, body_data, levels):
        identity = uuid4().hex
        lifecycle.make_agent(state, identity, appearance.admitted(state, identity, body_data), x, y,
                             name=name, skills=levels)
        credential = self._issue(db, identity)
        self._record(db, state, [Event("agent.joined", identity, {"name": name, "x": x, "y": y}, [identity])])
        self.store.save(db, state)
        return {"agent": observation.observe(state, identity)['agents'][identity], "token": credential}

    # Open admission lets others play: anyone with the code may join as a new adult at
    # a random free spot, with default skills. Only a hash of the code is kept.

    def set_admission(self, token, data):
        self.admin(token)
        code = data.get('code')
        if code is not None and (not isinstance(code, str) or not 6 <= len(code) <= 128):
            raise RuleError('A join code must be 6-128 characters (or null to close admission)')
        with self.store.transaction() as db:
            self.store.set_setting(db, 'join_code', code and hashlib.sha256(code.encode()).hexdigest())
        return {'open': code is not None}

    def admission(self, token):
        self.admin(token)
        with self.store.transaction() as db:
            return {'open': self.store.setting(db, 'join_code') is not None}

    def join(self, data):
        name = _name(data)
        code = data.get('code')
        with self.store.transaction() as db:
            digest = self.store.setting(db, 'join_code')
            offered = hashlib.sha256(code.encode()).hexdigest() if isinstance(code, str) else ''
            if digest is None or not secrets.compare_digest(offered, digest):
                raise Unauthorized('Admission is closed or the join code is wrong')
            state = self.store.read(db)
            body_data = {k: data[k] for k in ('sex', 'age', 'height_cm', 'build') if data.get(k) not in (None, '')}
            if type(body_data.get('age', 18)) in (int, float) and body_data.get('age', 18) < 18:
                raise RuleError('Players join as adults (18 or older)')
            free = [(x, y) for y, row in enumerate(state['terrain']) for x, _ in enumerate(row)
                    if walkable(state, x, y) and not occupied(state, x, y)]
            if not free:
                raise RuleError('There is no free land left')
            x, y = random.SystemRandom().choice(free)    # placement is not physics: no world randomness
            return self._admit(db, state, name, x, y, body_data, _skills(state, {}))

    def claim(self, token, data):
        """Take control of an unclaimed child. An agent must be carrying it or next to it;
        a researcher may claim any. Returns the child's credential once."""
        name = _name(data)
        with self.store.transaction() as db:
            state = self.store.read(db)
            child = body(state, data.get('child'))
            if not self.is_admin(token):
                claimant = state['agents'][self.identity(db, token)]
                if not claimant['alive'] or (child.get('carried_by') != claimant['id'] and distance(claimant, child) > 1):
                    raise RuleError('You must be carrying the child or next to it')
            if child['controlled'] or not child['alive']:
                raise RuleError('That child cannot be claimed')
            child.update(controlled=True, name=name)
            credential = self._issue(db, child['id'])
            self._record(db, state, [Event("agent.claimed", child['id'], {"name": name}, [child['id']])])
            self.store.save(db, state)
            return {"agent": observation.observe(state, child['id'])['agents'][child['id']], "token": credential}

    # ---- acting and time ------------------------------------------------------------

    def command(self, token, data):
        with self.store.transaction() as db:
            identity = self.identity(db, token)
            state = self.store.read(db)
            result = scheduler.submit(state, identity, data)
            self.store.emit(db, state, 'action.started', identity, result, [identity])
            self.store.save(db, state)
            return {"tick": state["tick"], "result": result}

    def advance_tick(self):
        """One tick boundary, driven by SimulationClock in the server."""
        with self.store.transaction() as db:
            state = self.store.read(db)
            events = tick.advance(state)
            for event in events:
                self.store.emit(db, state, event.kind, event.actor, event.data, event.audience)
            with self.between_lock:
                shown, self.between_ticks = self.between_ticks + events, []
            frame = frames.render(state, shown)
            views = {identity: frames.view(state, identity, shown) for identity in self.broadcast.watched()
                     if identity in state['agents']}
            if self.record_frames:
                self.store.record_frame(db, state['tick'], frames.pack(frame))
            self.store.save(db, state)
        self.broadcast.publish(frame, views)      # only after the tick is committed
        return {"tick": frame['t']}

    def _record(self, db, state, events):
        """Store events that happen between ticks, and queue them for the next frame."""
        events = [tick.add_witnesses(state, e) for e in events]
        for e in events:
            self.store.emit(db, state, e.kind, e.actor, e.data, e.audience)
        with self.between_lock:
            self.between_ticks.extend(events)

    def step(self, token):
        """Advance one tick by hand while the clock is paused."""
        self.admin(token)
        if self.clock and not self.clock.paused:
            raise RuleError('Pause the clock before stepping')
        return self.advance_tick()

    # ---- god ------------------------------------------------------------------------

    def intervene(self, token, data):
        self.admin(token)
        with self.store.transaction() as db:
            state = self.store.read(db)
            events = god.intervene(state, data)
            self._record(db, state, events)
            self.store.save(db, state)
            return {'tick': state['tick'], 'done': events[0].data}

    def clock_settings(self):
        with self.store.transaction() as db:
            return self.store.read(db)['clock']

    def configure_clock(self, token, data):
        self.admin(token)
        changes = {k: data[k] for k in ('tick_seconds', 'paused') if k in data}
        seconds = changes.get('tick_seconds', 1)
        if not changes or type(seconds) not in (int, float) or not 0.05 <= seconds <= 3600:
            raise RuleError('Set tick_seconds (0.05 to 3600) and/or paused (true or false)')
        if type(changes.get('paused', False)) is not bool:
            raise RuleError('paused must be true or false')
        with self.clock_config_lock:
            with self.store.transaction() as db:
                state = self.store.read(db)
                state['clock'].update(changes)
                self.store.emit(db, state, 'clock.configured', None, changes)
                self.store.save(db, state)
                result = dict(state['clock'])
            if self.clock and 'tick_seconds' in changes:
                self.clock.set_interval(changes['tick_seconds'])
            if self.clock and 'paused' in changes:
                self.clock.set_paused(changes['paused'])
        return result

    # ---- reading --------------------------------------------------------------------

    def read(self, token=None, after=None, researcher=False):
        with self.store.transaction() as db:
            if researcher:
                self.admin(token)
                identity = None
            else:
                identity = self.identity(db, token) if token else None
            state = self.store.read(db)
            if after is not None:
                return {"events": observation.history(db, after, identity, researcher, state)}
            result = observation.observe(state, identity, researcher)
            if self.clock:
                result['clock'].update(self.clock.status())
            else:
                result['clock'].update(running=False, next_tick_in_seconds=None, error=None)
            return result


    # ---- watching and replay (researcher only: frames show the true world) ----------

    def world_map(self, token):
        self.admin(token)
        with self.store.transaction() as db:
            return frames.map_of(self.store.read(db))

    def player_view(self, token):
        """(identity, the agent's current view) for an agent credential."""
        with self.store.transaction() as db:
            identity = self.identity(db, token)
            return identity, frames.view(self.store.read(db), identity)

    def current_frame(self, token):
        self.admin(token)
        with self.store.transaction() as db:
            return frames.render(self.store.read(db))

    def recorded_frames(self, token, start=0, count=256):
        self.admin(token)
        if type(start) is not int or start < 0 or type(count) is not int or not 1 <= count <= self.MAX_FRAMES_PER_READ:
            raise RuleError(f'from must be >= 0 and count between 1 and {self.MAX_FRAMES_PER_READ}')
        with self.store.transaction() as db:
            first, last = self.store.frame_range(db)
            blobs = self.store.frames(db, start, count)
        return {'first': first, 'last': last, 'recording': self.record_frames,
                'frames': [frames.unpack(b) for b in blobs]}

    # ---- conversations (researcher only: true speakers and listeners) ----------------

    def conversations(self, token, agent, partner=None, until=None, version=None):
        """Without `partner`: everyone `agent` has spoken with, most recent first.
        With `partner` (an id, or 'nobody'): every line between the two.
        Pass the `version` of the last answer to get {'unchanged': true} if nothing is new.
        Read from memory (conversations.SpeechLog): never takes the world's write lock."""
        self.admin(token)
        log = self.speech
        log.refresh()
        if not log.knows(agent) or not (partner in (None, conversations.NOBODY) or log.knows(partner)):
            raise RuleError('No such person')
        if version is not None and version == log.version(agent, until):
            return {'unchanged': True, 'version': version}
        return log.summary(agent, until) if partner is None else log.thread(agent, partner, until)


def _name(data):
    name = data.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise RuleError("Name must contain 1–80 characters")
    return name.strip()


def _skills(state, overrides):
    levels = {name: rule['initial'] for name, rule in state['config']['skills'].items()}
    if not isinstance(overrides, dict):
        raise RuleError('Skills must be a mapping of skill names to levels')
    for name, level in overrides.items():
        cap = state['config']['skills'].get(name, {}).get('maximum_level', 100)
        if name not in levels or type(level) not in (int, float) or not 0 <= level <= cap:
            raise RuleError(f'Skill levels must be finite numbers from 0 to the skill maximum ({cap})')
        levels[name] = level
    return levels
