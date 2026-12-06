"""Who said what to whom: people's past conversations, rebuilt from the event history.

Speech leaves no trace in the world (a sound is gone the next tick), but the event
history keeps both halves of it: the speaker's `action.completed` (type say, with
the words) and one `sound.heard` per listener, committed in the same tick. Joining
the two on (tick, words) gives every utterance with its true speaker and listeners.

This is for viewers only (researchers, and the public feed through serve.py).
Agents never read it: what an agent remembers of a conversation is up to its brain.

SpeechLog keeps that join in memory and catches up lazily, when a viewer asks,
reading only events newer than the last one it saw (a range on the primary key).
It never takes the write lock, so it cannot delay a tick, and the tick does no
extra work for it.

    log.summary(agent)           one entry per person `agent` spoke with
    log.thread(agent, partner)   every line between the two, oldest first

`partner` may be NOBODY: words `agent` said that no one heard. `until` hides
anything after that tick (the public feed is delayed).
"""
import json
import threading
from collections import defaultdict
from contextlib import closing
from .storage import Store

NOBODY = 'nobody'
MAX_LINES = 500           # a thread returns at most this many of its newest lines
PEOPLE_EVENTS = ('agent.joined', 'agent.claimed', 'birth')     # someone new, or a new name


class SpeechLog:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.seq = 0                          # the last event read
        self.tick = 0                         # the newest tick in the history
        self.lines = defaultdict(list)        # agent -> utterances they spoke or heard, oldest first
        self.unheard = {}                     # (tick, words) -> utterances still collecting listeners
        self.people = {}                      # agent -> {'name', 'face'}
        self.people_stale = True
        self.generation = 0                   # bumps whenever a name may have changed

    # ---- catching up --------------------------------------------------------------

    def refresh(self):
        """Read events added since the last call. Safe to call often: with nothing new
        it is one indexed query."""
        with self.lock, closing(self.store.connect()) as db:
            newest = db.execute("SELECT seq, tick FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            if newest and newest['seq'] > self.seq:
                rows = db.execute(
                    "SELECT tick, kind, actor, audience, data FROM events WHERE seq > ? AND seq <= ?"
                    " AND (kind IN ('sound.heard', 'agent.joined', 'agent.claimed', 'birth')"
                    "      OR (kind = 'action.completed' AND json_extract(data, '$.type') = 'say'"
                    "          AND json_extract(data, '$.status') = 'succeeded'))"
                    " ORDER BY seq", (self.seq, newest['seq']))
                for row in rows:
                    self._read(row)
                self.seq, self.tick = newest['seq'], newest['tick']
            if self.people_stale:
                state = Store.read(db)
                self.people = {a['id']: {'name': a['name'], 'face': a['face']} for a in state['agents'].values()}
                self.people_stale = False
                self.generation += 1
            self.unheard = {key: lines for key, lines in self.unheard.items() if key[0] >= self.tick - 1}

    def _read(self, row):
        kind = row['kind']
        if kind in PEOPLE_EVENTS:
            self.people_stale = True
            return
        data = json.loads(row['data'])
        if kind == 'action.completed':
            result = data.get('result') or {}
            line = {'tick': row['tick'], 'speaker': row['actor'], 'text': result.get('text', ''),
                    'volume': result.get('volume', 'speak'), 'heard_by': []}
            self.unheard.setdefault((line['tick'], line['text']), []).append(line)
            self.lines[line['speaker']].append(line)
            return
        lines = self.unheard.get((data.get('tick', row['tick']), data.get('text')))
        if not lines or data.get('kind', 'speech') != 'speech':
            return                                        # a god's voice
        seen = next((i for i, p in self.people.items() if p['face'] == data.get('source')), None)
        for listener in json.loads(row['audience'] or '[]'):
            line = _origin(lines, listener, seen)
            if line:
                line['heard_by'].append(listener)
                self.lines[listener].append(line)

    # ---- reading ------------------------------------------------------------------

    def faces(self):
        with self.lock:
            return {i: p['face'] for i, p in self.people.items()}

    def knows(self, agent):
        with self.lock:
            return agent in self.people

    def version(self, agent, until=None):
        """Changes whenever what `agent`'s conversations show could have changed."""
        with self.lock:
            return f'{self.generation}.{len(self._involving(agent, until))}'

    def summary(self, agent, until=None):
        with self.lock:
            lines = self._involving(agent, until)
            partners = {}
            for line in lines:
                for other in _partners(line, agent):
                    entry = partners.setdefault(other, {'id': other, 'lines': 0, 'said': 0, 'heard': 0,
                                                        'first_tick': line['tick']})
                    entry['lines'] += 1
                    entry['said' if line['speaker'] == agent else 'heard'] += 1
                    entry['last_tick'] = line['tick']
                    entry['last'] = {'speaker': line['speaker'], 'text': line['text']}
            for entry in partners.values():
                entry['name'] = self._name(entry['id'])
            ranked = sorted(partners.values(), key=lambda e: (e['id'] == NOBODY, -e['last_tick']))
            return {'agent': agent, 'name': self._name(agent), 'lines': len(lines), 'partners': ranked,
                    'version': f'{self.generation}.{len(lines)}'}

    def thread(self, agent, partner, until=None):
        with self.lock:
            involving = self._involving(agent, until)
            lines = [line for line in involving if partner in _partners(line, agent)]
            shown = lines[-MAX_LINES:]
            ids = {agent, partner} | {i for line in shown for i in line['heard_by']}
            return {'agent': agent, 'with': partner, 'total': len(lines),
                    'names': {i: self._name(i) for i in ids if i in self.people},
                    'lines': [dict(line, heard_by=list(line['heard_by'])) for line in shown],
                    'version': f'{self.generation}.{len(involving)}'}

    def _involving(self, agent, until):
        lines = self.lines.get(agent, [])
        if until is None or not lines or lines[-1]['tick'] <= until:
            return lines
        end = len(lines)
        while end and lines[end - 1]['tick'] > until:       # the delay hides only the newest few
            end -= 1
        return lines[:end]

    def _name(self, agent):
        return self.people.get(agent, {}).get('name')


def _origin(lines, listener, seen_speaker):
    """Which utterance a heard sound came from. Two people saying the same words in
    the same tick are told apart by the face the listener saw, if any."""
    candidates = [l for l in lines if l['speaker'] != listener and listener not in l['heard_by']]
    if seen_speaker:
        candidates = [l for l in candidates if l['speaker'] == seen_speaker] or candidates
    return candidates[0] if candidates else None


def _partners(line, agent):
    if line['speaker'] == agent:
        return line['heard_by'] or [NOBODY]
    return [line['speaker']]
