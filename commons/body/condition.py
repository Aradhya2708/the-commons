"""How a body's condition limits what it can do and how well it learns.

Capability multiplies an agent's success chance for physical skills. It is the
product of independent factors, each 1.0 when that factor is not limiting:

    age        children ramp up from `child_capability_at_birth` to 1 at adulthood;
               after `prime_until` it declines linearly to `capability_at_80` at 80
    energy     tiredness: 1 when rested, `energy.capability_at_zero` when exhausted
    pregnancy  ramps down to `life.pregnancy_capability` by the end of pregnancy
    illness    fever applies the configured `illness.capability` factor
    wound      falls with the severity of a wound (wounds.py)

Perception is affected only by energy (a tired agent notices less).

Learning is proportional to health (skills.py).
"""
from . import age, wounds

PHYSICAL_SKILLS = ('gathering', 'hunting', 'building', 'crafting', 'combat', 'herding', 'medicine')
OLD_AGE = 80


def factors(state, agent, skill):
    if skill not in PHYSICAL_SKILLS:
        return {'energy': _energy(state, agent)}
    result = {'age': _age(state, agent), 'energy': _energy(state, agent),
              'pregnancy': _pregnancy(state, agent)}
    if state['tick'] < agent.get('fever_until', 0):
        result['illness'] = state['config']['illness']['capability']
    if agent.get('wound'):
        result['wound'] = wounds.capability(state, agent)
    return result


def capability(state, agent, skill):
    result = 1.0
    for value in factors(state, agent, skill).values():
        result *= value
    return result


def learning(state, agent):
    """Multiplier on skill gain: proportional to health."""
    return max(0, min(100, agent['health'])) / 100


def growth(state, agent):
    """0..1 for children (used for carrying strength too); 1 for adults."""
    life = state['config']['life']
    share = min(1.0, age.years(state, agent) / life['adult_age'])
    return life['child_capability_at_birth'] + (1 - life['child_capability_at_birth']) * share


def _age(state, agent):
    life = state['config']['life']
    years = age.years(state, agent)
    if years < life['adult_age']:
        return growth(state, agent)
    if years <= life['prime_until']:
        return 1.0
    decline = min(1.0, (years - life['prime_until']) / max(1, OLD_AGE - life['prime_until']))
    return 1 - (1 - life['capability_at_80']) * decline


def _energy(state, agent):
    floor = state['config']['energy']['capability_at_zero']
    return floor + (1 - floor) * agent.get('energy', 100) / 100


def _pregnancy(state, agent):
    p = agent.get('pregnancy')
    if not p:
        return 1.0
    progress = min(1.0, (state['tick'] - p['started_tick']) / max(1, p['due_tick'] - p['started_tick']))
    return 1 - (1 - state['config']['life']['pregnancy_capability']) * progress

