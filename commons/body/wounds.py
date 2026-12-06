"""Wounds: injuries that outlast the blow that caused them.

Config `wounds` (optional; without it, damage is only lost health). An agent's
`wound` is a severity from 0 (absent) to 100:

    caused by     strikes and predator bites (`per_damage` severity per point of
                  damage), and the occasional injury on a dangerous hunt
                  (wildlife.<species>.danger, actions/labor.py)
    bleeding      an untended wound costs `bleeding_per_day * wound / 100` health per day
    healing       a wound closes by `healing_per_day`; while tended (until
                  `tended_until`) by `tended_healing_per_day`, and it does not bleed
    festering     an untended wound at `festers_above` or worse grows instead of
                  closing: a bad wound does not heal on its own
    capability    physical skills are multiplied by
                  1 - (1 - capability_at_worst) * wound / 100   (condition.py)

Tending is an action anyone can choose to do for anyone (actions/care.py); the
body only says what it does. Others can see that a body is wounded.
"""
from ..events import Event
from ..state import living
from . import lifecycle


def rules(state):
    return state['config'].get('wounds')


def inflict(state, agent, damage):
    """Add the wound that `damage` health points of injury cause. Returns the new severity."""
    rule = rules(state)
    if not rule or not agent['alive']:
        return agent.get('wound', 0)
    agent['wound'] = min(100, agent.get('wound', 0) + damage * rule['per_damage'])
    return agent['wound']


def tended(state, agent):
    return state['tick'] < agent.get('tended_until', 0)


def capability(state, agent):
    rule = rules(state)
    if not rule or not agent.get('wound'):
        return 1.0
    return 1 - (1 - rule['capability_at_worst']) * agent['wound'] / 100


def advance(state):
    rule = rules(state)
    if not rule:
        return []
    day = state['config']['time']['ticks_per_day']
    events = []
    for a in living(state):
        wound = a.get('wound', 0)
        if not wound:
            continue
        if tended(state, a):
            wound -= rule['tended_healing_per_day'] / day
        else:
            a['health'] = max(0, a['health'] - rule['bleeding_per_day'] * wound / 100 / day)
            wound += (1 if wound >= rule['festers_above'] else -1) * rule['healing_per_day'] / day
        if wound <= 0:
            a.pop('wound', None)
            events.append(Event('wound.healed', a['id'], {}, [a['id']]))
        else:
            a['wound'] = min(100, wound)
        if a['health'] == 0:
            events.append(lifecycle.die(state, a, 'wounds'))
    return events
