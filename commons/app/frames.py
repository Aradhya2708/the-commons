"""Render frames: what a viewer needs to draw one tick, nothing more.

A frame is the world's true state (the researcher's view) reduced to positions,
looks and doings, plus that tick's notable happenings. Frames are the only thing
the engine hands to a UI: a viewer draws them, a replay plays stored ones back.
Frames never feed back into the physics; turning them off changes nothing.

    map(state)          the static part (terrain grid, size, time units), sent once
    render(state, evs)  one tick's frame of the true world (researchers, replay)
    view(state, id, evs)  the same shape, but only what one agent perceives (players)
    pack / unpack       compressed bytes for storage

A player's view is built from senses/observation.py, so it can never show more
than the agent's own senses do: cells it cannot see are 'unknown', other agents
appear by face (never id or name) with only what their bodies show, and speech
arrives as heard. The UI may remember what it has seen; the engine does not.

Shapes are kept short because one frame is stored per tick:
    animals    [id, species, x, y]        plus a trailing 1 when tame
    deposits   [x, y, resource, amount]   plus a trailing 1 while cultivated
    fires      [x, y, fuel]
    structures [id, kind, x, y, complete]
    piles      [x, y, {goods}]
    writings   [x, y, id]
"""
import json
import zlib
from ..body import age, appearance
from ..senses import observation
from ..state import asleep
from ..world import seasons

NEEDS = ('food', 'water', 'warmth', 'energy', 'health')     # whichever of these the body has
QUIET_EVENTS = ('survival', 'world.tick', 'skill.practice', 'sound.heard')


def map_of(state):
    c = state['config']
    return {'width': c['width'], 'height': c['height'], 'terrain': state['terrain'],
            'ticks_per_day': c['time']['ticks_per_day'], 'days_per_year': c['time']['days_per_year'],
            'tick_seconds': state['clock']['tick_seconds']}


def render(state, events=()):
    return {
        't': state['tick'],
        'night': state['weather']['night'],
        'temperature': state['weather']['temperature'],
        'season': _season(state),
        'agents': [_agent(state, a) for a in state['agents'].values() if _shown(state, a)],
        'animals': [_animal(a) for a in state['animals'].values()],
        'deposits': [_deposit(state, d) for d in state['deposits'] if d['amount'] >= 1],
        'fires': [[f['x'], f['y'], f['fuel']] for f in state['fires'].values()],
        'structures': [[s['id'], s['kind'], s['x'], s['y'], s['complete']] for s in state['structures'].values()],
        'piles': [[p['x'], p['y'], p['goods']] for p in state['piles'].values()],
        'writings': [[w['x'], w['y'], w['id']] for w in state['writings'].values()],
        'speech': [{'source': s['source'], 'x': s['x'], 'y': s['y'], 'text': s['text'], 'volume': s['volume']}
                   for s in state.get('sounds', [])],
        'events': [{'kind': e.kind, 'actor': e.actor, 'data': e.data} for e in events if e.kind not in QUIET_EVENTS],
    }


def view(state, identity, events=()):
    """One agent's frame: only what it perceives this tick, with identities masked."""
    seen = observation.observe(state, identity)
    me = state['agents'][identity]
    mapping = observation.faces(state, identity)
    agents = []
    for handle, body in seen['agents'].items():
        if handle == identity:
            entry = _agent(state, me)
            entry.update(skills=body['skills'], carrying=body['carrying'], pregnancy=body['pregnancy'])
            entry['pregnant'] = bool(body['pregnancy'])
        else:
            true = next(a for a in state['agents'].values() if a['face'] == handle)
            entry = {'id': handle, 'name': None, 'face': handle, 'x': body['x'], 'y': body['y'], 'sex': body['sex'],
                     'age': body['age'], 'stage': age.stage(state, true), 'build': body['build'],
                     'height_cm': body['height_cm'], 'alive': body['alive'], 'carried_by': body['carried_by'],
                     'pregnant': body['pregnant'], 'asleep': body['asleep'], 'action': None,
                     'wounded': body.get('wounded', False), 'feverish': body.get('feverish', False)}
        agents.append(entry)
    return observation.mask({
        't': state['tick'], 'me': identity,
        'night': seen['weather']['night'], 'temperature': seen['weather']['temperature'],
        'season': _season(state),
        'visible': seen['terrain'],
        'agents': agents,
        'animals': [_animal(a) for a in seen['animals'].values()],
        'deposits': [_deposit(state, d) for d in seen['deposits'] if d['amount'] >= 1],
        'fires': [[f['x'], f['y'], f['fuel']] for f in seen['fires'].values()],
        'structures': [[k['id'], k['kind'], k['x'], k['y'], k['complete']] for k in seen['structures'].values()],
        'piles': [[p['x'], p['y'], p['goods']] for p in seen['piles'].values()],
        'writings': [[w['x'], w['y'], w['id']] for w in seen['writings'].values()],
        'speech': [{'source': h['source'], 'x': me['x'] + h['dx'], 'y': me['y'] + h['dy'], 'text': h['text'],
                    'volume': h['volume']} for h in seen['heard']],
        'tasks': [{'type': t['command'].get('type'), 'command': t['command'], 'started_tick': t['started_tick'],
                   'finishes_tick': t['finishes_tick']} for t in seen['tasks'].values() if t['actor'] == identity],
        'events': [{'kind': item['type'], 'actor': item['actor'], 'data': item['data']}
                   for e in events if e.kind not in QUIET_EVENTS and e.kind != 'action.started'
                   if (item := observation.agent_event(
                       {'type': e.kind, 'actor': e.actor, 'data': e.data}, e.audience, identity, mapping))],
    }, mapping)


def _season(state):
    season = seasons.current(state)
    return season['name'] if season else None


def _animal(a):
    row = [a['id'], a['species'], a['x'], a['y']]
    return row + [1] if a.get('tame') else row


def _deposit(state, d):
    row = [d['x'], d['y'], d['resource'], round(d['amount'])]
    return row + [1] if state['tick'] < d.get('tended_until', 0) else row


def _shown(state, a):
    return a['alive'] or state['tick'] < a.get('remains_until', 0)


def _agent(state, a):
    task = state['tasks'].get(a['busy']) if a.get('busy') else None
    stage = 'infant' if age.is_infant(state, a) else 'adult' if age.is_adult(state, a) else 'child'
    return {'id': a['id'], 'name': a['name'], 'face': a['face'], 'x': a['x'], 'y': a['y'],
            'sex': a['sex'], 'age': round(age.years(state, a), 1), 'stage': stage,
            'build': a['build'], 'height_cm': appearance.height(state, a),
            'alive': a['alive'], 'carried_by': a.get('carried_by'),
            'pregnant': bool(a.get('pregnancy')), 'asleep': a['alive'] and asleep(state, a),
            'fever': a['alive'] and state['tick'] < a.get('fever_until', 0),
            'feverish': a['alive'] and state['tick'] < a.get('fever_until', 0),
            'wounded': a['alive'] and bool(a.get('wound')),
            'action': task['command'].get('type') if task else None,
            'needs': {n: round(a[n]) for n in NEEDS if n in a}, 'inventory': a['inventory']}


def pack(frame):
    return zlib.compress(json.dumps(frame, separators=(',', ':')).encode(), 6)


def unpack(blob):
    return json.loads(zlib.decompress(blob))
