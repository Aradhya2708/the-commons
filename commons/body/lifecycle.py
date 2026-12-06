"""Being made, conceiving, carrying a pregnancy, giving birth, ageing, dying.

Conception needs two fertile adults of opposite sex choosing intimacy together
(actions/family.py). There is no other way. Chance per act:
    conception_chance * (her health / 100) * (lactation_fertility while she is nursing)
Breastfeeding suppressing fertility spaces children roughly lactation_days apart.

Pregnancy lasts `pregnancy_days`. It is physically costly to the mother:
- food and water needs rise by `pregnancy_need_multiplier` (needs.py),
- physical capability falls towards `pregnancy_capability` (condition.py),
- learning falls with any health she loses (skills learn in proportion to health),
- birth costs `birth_health_cost` health, and can kill a mother already weak,
- a strike can end it (conflict.py).
She privately notices after `pregnancy_noticed_after_days`; others can see it after
`pregnancy_visible_after_days`. The father is told nothing. Paternity is
something agents can only infer.

A newborn is a new agent on its mother's cell, carried by her, with no
controller. Control goes to whoever claims it while carrying or next to it
(app/service.py claim), so a player who takes in a baby gets to raise it.
Until then it cannot act, and it lives only if someone feeds and warms it.

Death by age: yearly hazard = mortality_per_year_at_birth * 2 ** (age / doubling_years).
The dead drop everything they carried, and their remains stay visible for `remains_days`.
"""
from uuid import uuid4
from .. import chance
from ..events import Event
from ..state import occupied
from ..world import piles
from ..world.terrain import neighbours, walkable
from . import age, appearance

NEWBORN_NEEDS = {'food': 80, 'water': 80, 'warmth': 80, 'energy': 100, 'health': 100}


# ---- making agents -------------------------------------------------------------

def make_agent(state, identity, body, x, y, name=None, skills=None, controlled=True, needs=None):
    """The one place an agent record is assembled (admission and birth both use it)."""
    record = {'id': identity, 'name': name, 'x': x, 'y': y, **body,
              'inventory': {}, 'busy': None, 'last_action_tick': -1,
              'skills': skills or {s: rule['initial'] for s, rule in state['config']['skills'].items()},
              'food': 100, 'water': 100, 'warmth': 100, 'energy': 100, 'health': 100,
              'alive': True, 'controlled': controlled, 'mother': None, 'father': None,
              'pregnancy': None, 'lactating_until': None, 'carried_by': None}
    record.update(needs or {})
    state['agents'][identity] = record
    return record


# ---- death --------------------------------------------------------------------

def die(state, agent, cause):
    """Mark an agent dead where it stands. Returns the death event."""
    agent.update(alive=False, died_tick=state['tick'], cause_of_death=cause, carried_by=None,
                 pregnancy=None, remains_until=state['tick'] + round(
                     state['config']['life']['remains_days'] * state['config']['time']['ticks_per_day']))
    if agent['inventory']:
        piles.add(state, agent['x'], agent['y'], agent['inventory'])
        agent['inventory'] = {}
    for other in state['agents'].values():
        if other.get('carried_by') == agent['id']:
            other['carried_by'] = None
    return Event('death', agent['id'], {'cause': cause, 'x': agent['x'], 'y': agent['y']},
                 [agent['id']], seen_at={'x': agent['x'], 'y': agent['y']})


def remains_visible(state, agent):
    return agent['alive'] or state['tick'] < agent.get('remains_until', 0)


# ---- reproduction -------------------------------------------------------------

def fertile(state, agent):
    window = state['config']['life']['fertility'].get(agent['sex'])
    return bool(window) and agent['alive'] and window[0] <= age.years(state, agent) <= window[1]


def conceive(state, female, male, attempt):
    """After intimacy: maybe start a pregnancy. Returns True if it did (nobody is told)."""
    if female['sex'] != 'female' or male['sex'] != 'male' or female.get('pregnancy'):
        return False
    if not (fertile(state, female) and fertile(state, male)):
        return False
    life = state['config']['life']
    p = life['conception_chance'] * max(0, female['health']) / 100
    if (female.get('lactating_until') or -1) >= state['tick']:
        p *= life['lactation_fertility']
    if not chance.roll(state, p, 'conception', attempt):
        return False
    day = state['config']['time']['ticks_per_day']
    female['pregnancy'] = {'started_tick': state['tick'], 'father': male['id'], 'noticed': False,
                           'due_tick': state['tick'] + round(state['config']['life']['pregnancy_days'] * day)}
    return True


def miscarry(state, mother):
    mother['pregnancy'] = None


def _birth(state, mother):
    life = state['config']['life']
    father = state['agents'][mother['pregnancy']['father']]
    identity = uuid4().hex
    child = make_agent(state, identity, appearance.born(state, identity, mother, father),
                       mother['x'], mother['y'], skills={s: 0 for s in state['config']['skills']},
                       controlled=False, needs=NEWBORN_NEEDS)
    child.update(mother=mother['id'], father=father['id'], carried_by=mother['id'])
    mother['pregnancy'] = None
    mother['lactating_until'] = state['tick'] + round(life['lactation_days'] * state['config']['time']['ticks_per_day'])
    mother['health'] = max(0, mother['health'] - life['birth_health_cost'])
    events = [Event('birth', mother['id'], {'child': identity, 'x': mother['x'], 'y': mother['y']},
                    [mother['id']], seen_at={'x': mother['x'], 'y': mother['y']})]
    if mother['health'] == 0:
        events.append(die(state, mother, 'childbirth'))
    return events


# ---- each tick ----------------------------------------------------------------

def advance(state):
    events = []
    day = state['config']['time']['ticks_per_day']
    life = state['config']['life']
    for agent in list(state['agents'].values()):
        if not agent['alive']:
            continue
        if agent.get('carried_by') and not age.is_infant(state, agent):
            events.extend(_step_down(state, agent))
        p = agent.get('pregnancy')
        if p and not p['noticed'] and state['tick'] - p['started_tick'] >= life['pregnancy_noticed_after_days'] * day:
            p['noticed'] = True
            events.append(Event('pregnancy.noticed', agent['id'], {'due_in_days': (p['due_tick'] - state['tick']) / day},
                                [agent['id']]))
        if p and state['tick'] >= p['due_tick']:
            events.extend(_birth(state, agent))
        if agent['alive'] and _dies_of_age(state, agent):
            events.append(die(state, agent, 'old age'))
    return events


def _step_down(state, child):
    """A child who outgrows carrying steps onto free adjacent land."""
    for x, y in neighbours(child['x'], child['y']):
        if walkable(state, x, y) and not occupied(state, x, y):
            carrier = child['carried_by']
            child.update(x=x, y=y, carried_by=None)
            return [Event('child.walking', child['id'], {'x': x, 'y': y}, [child['id'], carrier],
                          seen_at={'x': x, 'y': y})]
    return []


def _dies_of_age(state, agent):
    life = state['config']['life']
    yearly = life['mortality_per_year_at_birth'] * 2 ** (age.years(state, agent) / life['mortality_doubling_years'])
    per_tick = min(1.0, yearly / age.ticks_per_year(state['config']))   # yearly is a rate; it can exceed 1
    return chance.roll(state, per_tick, 'mortality', state['tick'], agent['id'])
