"""Interventions from outside the world: what a researcher can do as "god".

The physics never calls this module. A researcher calls it through the app
(app/service.py intervene), and every intervention is recorded as a `god.<power>`
event that agents cannot read. Agents only ever notice the consequences, through
their senses, the same way they notice anything else: a voice with no body, food
where there was none, a stranger who was not there before.

Powers (each takes the command dict; `intervene` returns the events it caused):
    speak    {x, y, text, volume}    a voice from nowhere, heard next tick by whoever is in earshot
    pile     {x, y, resources}       goods appear on the ground
    deposit  {x, y, resource, amount}  nature: more fish, berries, wood... at a cell (up to capacity)
    animal   {x, y, species}         an animal appears
    cull     {animal}                an animal vanishes
    fire     {x, y, fuel}            a fire burning for `fuel` ticks
    give     {agent, resources}      goods appear in an agent's hands (ignores carrying limits)
    move     {agent, x, y}           an agent is somewhere else
    restore  {agent, needs}          set needs, e.g. {"food": 100, "health": 100}
    smite    {agent}                 an agent dies

`agent` may be an internal id or a face.
"""
from uuid import uuid4
from . import goods
from .body import lifecycle
from .events import Event
from .rules import RuleError, positive_int
from .senses import perception
from .state import body, occupied, takes_up_tile
from .world import piles
from .world.terrain import walkable

NEEDS = ('food', 'water', 'warmth', 'energy', 'health')


def intervene(state, command):
    """Apply one power. Returns [the god.<power> record, plus any physical events it caused]."""
    power = command.get('power')
    if power not in POWERS:
        raise RuleError(f'Unknown power; choose from {", ".join(POWERS)}')
    data, caused = POWERS[power](state, command), []
    if isinstance(data, tuple):
        data, caused = data
    return [Event('god.' + power, None, data, [])] + list(caused)   # audience []: no agent is told


# ---- places -----------------------------------------------------------------------

def _cell(state, command, land=True):
    x, y = command.get('x'), command.get('y')
    c = state['config']
    if type(x) is not int or type(y) is not int or not (0 <= x < c['width'] and 0 <= y < c['height']):
        raise RuleError('Choose a cell inside the world')
    if land and not walkable(state, x, y):
        raise RuleError('Choose a land cell')
    return x, y


def speak(state, command):
    x, y = _cell(state, command, land=False)
    text = command.get('text')
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 500:
        raise RuleError('Say 1–500 characters')
    volume = command.get('volume', 'speak')
    if volume not in state['config']['speech']:
        raise RuleError('Volume must be whisper, speak or shout')
    spot = {'x': x, 'y': y}
    reach = state['config']['speech'][volume]
    listeners = [a['id'] for a in state['agents'].values()
                 if perception.detects(state, a, spot, 'hearing', reach)]
    # Stamped for the coming tick so that tick's hearing step delivers it (tick.py).
    state.setdefault('sounds', []).append({
        'id': uuid4().hex, 'kind': 'voice', 'volume': volume, 'tick': state['tick'] + 1,
        'x': x, 'y': y, 'source': None, 'text': text.strip(), 'listeners': listeners})
    return {'x': x, 'y': y, 'text': text.strip(), 'volume': volume, 'listeners': len(listeners)}


def pile(state, command):
    x, y = _cell(state, command)
    items = goods.bundle(state, command.get('resources'))
    piles.add(state, x, y, items)
    return {'x': x, 'y': y, 'resources': items}


def deposit(state, command):
    x, y = _cell(state, command, land=False)
    resource, amount = command.get('resource'), positive_int(command.get('amount'))
    rule = state['config']['resources'].get(resource)
    if not rule or (rule['growth']['model'] == 'none' and resource != 'stone'):
        raise RuleError('Only natural resources can be placed as deposits')
    found = next((d for d in state['deposits'] if (d['x'], d['y'], d['resource']) == (x, y, resource)), None)
    if not found:
        found = {'x': x, 'y': y, 'resource': resource, 'amount': 0, 'growth': 0.0}
        state['deposits'].append(found)
    found['amount'] = min(rule['capacity'], found['amount'] + amount)
    return {'x': x, 'y': y, 'resource': resource, 'amount': found['amount']}


def animal(state, command):
    x, y = _cell(state, command)
    species = command.get('species')
    if species not in state['config']['wildlife']:
        raise RuleError('Unknown species')
    state['next_animal'] = state.get('next_animal', 0) + 1
    identity = f'animal-{state["next_animal"]}'
    state['animals'][identity] = {'id': identity, 'species': species, 'x': x, 'y': y}
    return {'animal': identity, 'species': species, 'x': x, 'y': y}


def cull(state, command):
    gone = state['animals'].pop(command.get('animal'), None)
    if not gone:
        raise RuleError('Unknown animal')
    return {'animal': gone['id'], 'species': gone['species'], 'x': gone['x'], 'y': gone['y']}


def fire(state, command):
    x, y = _cell(state, command)
    fuel = positive_int(command.get('fuel', 256))
    flame = state['fires'].setdefault(f'{x},{y}', {'x': x, 'y': y, 'fuel': 0})
    flame['fuel'] += fuel
    return dict(flame)


# ---- agents -----------------------------------------------------------------------

def _agent(state, command):
    a = body(state, command.get('agent'))
    if not a['alive']:
        raise RuleError('That agent is dead')
    return a


def give(state, command):
    a = _agent(state, command)
    items = goods.bundle(state, command.get('resources'))
    goods.credit(a['inventory'], items)
    return {'agent': a['id'], 'resources': items}


def move(state, command):
    a = _agent(state, command)
    x, y = _cell(state, command)
    if takes_up_tile(state, a) and occupied(state, x, y) and (a['x'], a['y']) != (x, y):
        raise RuleError('Another agent occupies that cell')
    a.update(x=x, y=y, carried_by=None)
    for other in state['agents'].values():
        if other.get('carried_by') == a['id']:
            other.update(x=x, y=y)
    return {'agent': a['id'], 'x': x, 'y': y}


def restore(state, command):
    a = _agent(state, command)
    values = command.get('needs')
    if not isinstance(values, dict) or not values:
        raise RuleError('Give needs as {"food": 100, ...}')
    for need, value in values.items():
        if need not in NEEDS or need not in a or type(value) not in (int, float) or not 0 < value <= 100:
            raise RuleError(f'Needs are {", ".join(NEEDS)}, each set above 0 and at most 100')
        a[need] = value
    return {'agent': a['id'], 'needs': values}


def smite(state, command):
    a = _agent(state, command)
    death = lifecycle.die(state, a, 'struck down')        # witnesses see a death, not its cause
    return {'agent': a['id'], 'x': a['x'], 'y': a['y']}, [death]


POWERS = {'speak': speak, 'pile': pile, 'deposit': deposit, 'animal': animal, 'cull': cull, 'fire': fire,
          'give': give, 'move': move, 'restore': restore, 'smite': smite}
