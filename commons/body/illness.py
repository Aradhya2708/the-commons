"""A fictional fever: caught from the cold, and passed between people.

Config `illness` (optional; without it nobody falls ill). Rolled every `interval` ticks:

    exposure     an agent whose warmth is below `warmth_threshold` catches it with
                 chance `chance_per_day`; a warm place prevents new cases
    contagion    (optional `contagion`) each sick agent passes it to each other
                 living agent within `contagion.radius` cells with chance
                 `contagion.chance_per_day`. Crowding, nursing and caring for the
                 sick all carry this risk.
    course       a fever lasts `duration_days`, multiplies physical capability by
                 `capability` (condition.py) and costs `damage_per_day` health
                 (default 0). Tending the sick (actions/care.py) shortens it.
    immunity     after recovering, an agent cannot catch it again for `immunity_days`
                 (default 0).

Others can see that a body is feverish (appearance.py).
"""
from .. import chance
from ..events import Event
from ..state import living
from ..world.terrain import distance
from . import lifecycle


def sick(state, agent):
    return state['tick'] < agent.get('fever_until', 0)


def advance(state):
    rule = state['config'].get('illness')
    if not rule:
        return []
    events = _damage(state, rule)
    if state['tick'] % rule['interval']:
        return events
    now = state['tick']
    day = state['config']['time']['ticks_per_day']
    per_interval = lambda per_day: 1 - (1 - per_day) ** (rule['interval'] / day)
    exposure = per_interval(rule['chance_per_day'])
    contagion = rule.get('contagion')
    spread = per_interval(contagion['chance_per_day']) if contagion else 0
    alive = living(state)
    carriers = [a for a in alive if sick(state, a)]
    for agent in alive:
        if agent.get('fever_until') is not None:
            if now >= agent['fever_until']:
                del agent['fever_until']
                agent['immune_until'] = now + round(rule.get('immunity_days', 0) * day)
                events.append(Event('illness.recovered', agent['id'], {'illness': 'fever'}, [agent['id']]))
            continue
        if now < agent.get('immune_until', 0):
            continue
        caught = agent['warmth'] < rule['warmth_threshold'] and chance.roll(state, exposure, 'fever', now, agent['id'])
        if not caught and contagion:
            caught = any(distance(agent, c) <= contagion['radius']
                         and chance.roll(state, spread, 'contagion', now, c['id'], agent['id']) for c in carriers)
        if caught:
            agent['fever_until'] = now + max(1, round(rule['duration_days'] * day))
            events.append(Event('illness.started', agent['id'], {'illness': 'fever'}, [agent['id']]))
    return events


def _damage(state, rule):
    damage = rule.get('damage_per_day', 0)
    if not damage:
        return []
    events = []
    for agent in living(state):
        if sick(state, agent):
            agent['health'] = max(0, agent['health'] - damage / state['config']['time']['ticks_per_day'])
            if agent['health'] == 0:
                events.append(lifecycle.die(state, agent, 'fever'))
    return events
