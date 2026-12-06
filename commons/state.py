"""Lookups on the world state that every layer needs.

The world state is one plain JSON-serialisable dict (persisted whole after every
transaction). Its top-level keys:

    tick, config, random_key, clock, weather
    terrain   grid of habitat names
    deposits  list of {x, y, resource, amount, growth}
    animals   {id: {id, species, x, y}}
    agents    {id: agent}            see body/appearance.py for an agent's fields
    tasks     {id: task}             actions in progress, see actions/scheduler.py
    structures, writings, fires, piles   things built, written, lit or dropped
    sounds    utterances of the current tick only

New worlds are made by genesis.py.
"""
from .rules import RuleError
from .body.age import is_infant

VERSION = 4


def agent(state, identity):
    """An agent by internal id. Internal ids come from credentials, never from other agents."""
    if identity not in state['agents']:
        raise RuleError('Unknown agent')
    return state['agents'][identity]


def body(state, handle):
    """An agent pointed at by another agent. Agents only ever perceive faces; an
    internal id is also accepted (a controller naming its own agent, or researchers)."""
    found = state['agents'].get(handle) or next(
        (a for a in state['agents'].values() if a.get('face') == handle), None)
    if not found:
        raise RuleError('Unknown agent')
    return found


def living(state):
    return [a for a in state['agents'].values() if a['alive']]


def takes_up_tile(state, a):
    """One body per tile, except infants, who are small enough to share."""
    return a['alive'] and not a.get('carried_by') and not is_infant(state, a)


def occupied(state, x, y):
    return any(takes_up_tile(state, a) and (a['x'], a['y']) == (x, y) for a in state['agents'].values())


def task_of(state, a):
    """The action an agent is busy with, or None."""
    return state['tasks'].get(a['busy']) if a.get('busy') else None


def asleep(state, a):
    task = task_of(state, a)
    return bool(task and task['command'].get('type') == 'sleep')
