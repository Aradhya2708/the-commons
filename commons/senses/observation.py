"""What each reader of the world may see.

Three audiences:
- researcher: everything, as stored (plus derived age and height).
- agent:      only what its senses picked up this tick, its own private state,
              and other agents as bodies (appearance.py), never their ids or names.
- anonymous:  the clock and the rules, nothing of the world.

Identity masking: in anything an agent reads (snapshot or events), every other
agent's internal id is replaced by that agent's face. This is done in one place
(`mask`) so that no rule module can leak an identity by accident.
"""
import json
from copy import deepcopy
from ..body import age, appearance, carrying, lifecycle
from ..world.terrain import distance
from . import perception

SENSED_COLLECTIONS = ('animals', 'structures', 'fires', 'writings', 'piles')
PUBLIC_WORLD = ('version', 'tick', 'clock', 'weather')
SELF_FIELDS = ('id', 'name', 'face', 'sex', 'build', 'x', 'y', 'food', 'water', 'warmth',
               'energy', 'health', 'inventory', 'skills', 'busy', 'last_action_tick', 'alive',
               'carried_by', 'lactating_until', 'fever_until', 'cause_of_death', 'died_tick',
               'remains_until', 'wound', 'tended_until', 'immune_until')
VISIBLE_FIELDS = {
    'animals': ('id', 'species', 'x', 'y', 'tame', 'led_by'),
    'structures': ('id', 'kind', 'x', 'y', 'complete', 'labor'),     # + goods, from inside only
    'fires': ('x', 'y', 'fuel'),
    'piles': ('x', 'y', 'goods'),
    'writings': ('id', 'x', 'y', 'tick', 'author'),
}
EVENT_FIELDS = {
    'world.tick': ('tick',),
    'survival': ('agent', 'food', 'water', 'warmth', 'energy', 'health', 'alive'),
    'action.started': ('id', 'actor', 'participants', 'command', 'started_tick', 'finishes_tick'),
    'action.completed': ('action_id', 'type', 'started_tick', 'finished_tick', 'status', 'reason', 'result'),
    'skill.practice': ('skill', 'after', 'before', 'success', 'action_id', 'health_factor',
                       'learning_factor', 'teaching', 'broken_tool'),
    'sound.heard': ('id', 'kind', 'volume', 'tick', 'text', 'dx', 'dy', 'distance', 'source'),
    'predator.attack': ('animal', 'species', 'damage', 'wound'),
    'wound.healed': (),
    'illness.started': ('illness',),
    'illness.recovered': ('illness',),
    'pregnancy.noticed': ('due_in_days',),
    'birth': ('child', 'x', 'y'),
    'child.walking': ('x', 'y'),
    'death': ('cause', 'x', 'y'),
    'agent.joined': ('name', 'x', 'y'),
    'agent.claimed': ('name',),
    'clock.configured': ('tick_seconds', 'paused'),
}
RESULT_FIELDS = {
    'move': ('x', 'y'),
    'gather': ('x', 'y', 'resource', 'amount'),
    'hunt': ('animal', 'species', 'hunters', 'resources', 'injured'),
    'craft': ('tool',),
    'build': ('id', 'x', 'y', 'kind', 'labor', 'complete'),
    'work': ('id', 'x', 'y', 'kind', 'labor', 'complete'),
    'upgrade': ('id', 'x', 'y', 'kind', 'labor', 'complete'),
    'fire': ('x', 'y', 'fuel'),
    'consume': ('resource', 'amount', 'food', 'water'),
    'sleep': ('energy',),
    'look': ('x', 'y'),
    'transfer': ('to', 'resources'),
    'drop': ('resources',),
    'pick_up': ('x', 'y', 'resources'),
    'take': ('target', 'resources'),
    'strike': ('target', 'damage', 'wound', 'woke', 'pregnancy_lost', 'killed'),
    'say': ('text', 'volume', 'x', 'y'),
    'write': ('id', 'text', 'author', 'x', 'y', 'tick'),
    'read': ('id', 'text', 'x', 'y', 'tick'),
    'intimacy': ('partner',),
    'carry': ('child',),
    'put_down': ('child', 'x', 'y'),
    'nurse': ('child',),
    'store': ('structure', 'resources', 'goods'),
    'retrieve': ('structure', 'resources', 'goods'),
    'preserve': ('resource', 'amount', 'into'),
    'plant': ('x', 'y', 'resource', 'amount'),
    'cultivate': ('x', 'y', 'resource', 'tended_until'),
    'tame': ('animal', 'species', 'x', 'y'),
    'lead': ('animal', 'species', 'following'),
    'tend': ('target', 'wound', 'fever_shortened'),
}


def fields(record, keys):
    return {key: record[key] for key in keys if key in record}


def observe(state, identity=None, researcher=False):
    sounds = state.get('sounds', [])
    if researcher:
        result = deepcopy(state)
        result.setdefault('sounds', [])
        for a in result['agents'].values():
            a['age'] = age.years(state, a)
            a['height_cm'] = appearance.height(state, a)
        return result
    # Filter first. mask() copies the visible containers before returning them.
    result = fields(state, PUBLIC_WORLD)
    result['config'] = {k: v for k, v in state['config'].items() if k not in ('patches', 'seed')}
    if identity is None:
        return deepcopy(_anonymous(state, result))
    viewer = state['agents'][identity]
    for collection in SENSED_COLLECTIONS:
        result[collection] = {k: fields(v, VISIBLE_FIELDS[collection]) for k, v in state[collection].items()
                              if perception.detects(state, viewer, v)}
    for site in state['structures'].values():
        if site['id'] in result['structures'] and site.get('goods') is not None and distance(viewer, site) == 0:
            result['structures'][site['id']]['goods'] = dict(site['goods'])
    result['deposits'] = [fields(d, ('x', 'y', 'resource', 'amount', 'tended_until')) for d in state['deposits']
                          if perception.detects(state, viewer, d)]
    radius = perception.radius(state, viewer)
    grid = state['terrain']
    result['terrain'] = [['unknown'] * len(row) for row in grid]
    cx, cy = viewer['x'], viewer['y']
    for y in range(max(0, cy - radius), min(len(grid), cy + radius + 1)):
        reach = radius - abs(y - cy)
        for x in range(max(0, cx - reach), min(len(grid[y]), cx + reach + 1)):
            if perception.detects(state, viewer, {'x': x, 'y': y}):
                result['terrain'][y][x] = grid[y][x]
    result['agents'] = _bodies_seen(state, viewer)
    for note in result['writings'].values():
        if note.get('author') != identity:
            note.pop('author', None)        # a writing does not say who carved it
    result['tasks'] = {k: fields(v, EVENT_FIELDS['action.started']) for k, v in state['tasks'].items()
                       if identity in v['participants']}
    result['heard'] = [heard(state, s, identity) for s in sounds if identity in s['listeners']]
    result['perception'] = {'radius': radius, 'dark_radius': perception.dark_radius(state, viewer)}
    return mask(result, faces(state, identity))


def _anonymous(state, result):
    for collection in SENSED_COLLECTIONS + ('agents',):
        result[collection] = {}
    result['deposits'] = []
    result['tasks'] = {}
    result['heard'] = []
    result['terrain'] = [['unknown'] * state['config']['width'] for _ in range(state['config']['height'])]
    return result


def _self(state, a):
    me = fields(a, SELF_FIELDS)
    p = a.get('pregnancy')
    me['pregnancy'] = {'due_tick': p['due_tick'], 'started_tick': p['started_tick']} if p and p['noticed'] else None
    me['age'] = age.years(state, a)
    me['height_cm'] = appearance.height(state, a)
    me['carrying'] = {'load': carrying.load(state, a), 'capacity': carrying.capacity(state, a)}
    return me


def _bodies_seen(state, viewer):
    seen = {}
    for a in state['agents'].values():
        if a['id'] == viewer['id']:
            seen[a['id']] = _self(state, a)
        elif lifecycle.remains_visible(state, a) and perception.detects(state, viewer, a):
            seen[a['id']] = appearance.appearance(state, a)   # keyed by id until mask() swaps in the face
    return seen


def heard(state, sound, identity):
    """What one listener perceives of a sound: words and direction. The speaker is
    given as a face only if the listener also sees the speaker's cell this tick."""
    listener = state['agents'][identity]
    source = state['agents'].get(sound['source'])
    seen = source is not None and perception.detects(state, listener, sound)
    return {'id': sound['id'], 'kind': sound['kind'], 'volume': sound['volume'], 'tick': sound['tick'],
            'text': sound['text'], 'dx': sound['x'] - listener['x'], 'dy': sound['y'] - listener['y'],
            'distance': distance(listener, sound), 'source': source['face'] if seen else None}


# ---- identity masking ------------------------------------------------------------

def faces(state, identity=None):
    return {a['id']: a['face'] for a in state['agents'].values() if a['id'] != identity}


def mask(value, mapping):
    """Replace every other agent's internal id with its face, wherever it appears."""
    if isinstance(value, dict):
        return {mapping.get(k, k): mask(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v, mapping) for v in value]
    if isinstance(value, str):
        return mapping.get(value, value)
    return value


def agent_event(event, audience, identity, mapping):
    """Project the same event for API subscribers, browser views and local trials."""
    kind = event['type']
    if kind not in EVENT_FIELDS or (audience is not None and identity not in audience):
        return None
    data = fields(event['data'], EVENT_FIELDS[kind])
    if kind == 'action.completed' and 'result' in data:
        data['result'] = fields(data['result'], RESULT_FIELDS.get(data['type'], ()))
        if data['type'] == 'consume' and event['actor'] != identity:
            data['result'].pop('food', None)
            data['result'].pop('water', None)
    return mask(fields(event, ('type', 'actor', 'tick', 'seq')) | {'data': data}, mapping)


def history(db, after=0, identity=None, researcher=False, state=None):
    """Events after a sequence number that this reader may see, at most 200."""
    rows = db.execute("SELECT * FROM events WHERE seq > ? ORDER BY seq", (after,))
    mapping = {} if researcher or state is None else faces(state, identity)
    result = []
    for row in rows:
        audience = json.loads(row["audience"]) if row["audience"] else None
        raw = {"seq": row["seq"], "tick": row["tick"], "type": row["kind"],
               "actor": row["actor"], "data": json.loads(row["data"])}
        record = raw if researcher else agent_event(raw, audience, identity, mapping)
        if record is not None:
            result.append(record)
            if len(result) == 200:
                break
    return result
