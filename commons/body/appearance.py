"""What a body looks like, and how it is first made (by admission or by birth).

Identity is not physics. An agent's internal `id` and player-chosen `name` reach
only its own controller and researchers. Everyone else perceives a body:

    face       stable opaque identifier (random, unrelated to the internal id)
    sex        female | male
    age        whole years (from born_tick)
    build      slight | lean | average | sturdy | heavy
    height_cm  grows through childhood towards adult_height_cm
    plus what can be seen at a glance: asleep, carried, visibly pregnant,
    wounded, feverish, dead.

Children inherit height and build from their parents with variation. Faces are
not inherited. Recognising a face, or a family resemblance, is the observer's job.

An agent record holds, besides its body: id, name, x, y, alive, inventory, skills,
needs (food, water, warmth, energy, health), busy, last_action_tick,
controlled, mother, father, pregnancy, lactating_until, carried_by,
died_tick, cause_of_death, remains_until, and when present wound, tended_until,
fever_until, immune_until.
"""
import secrets
from .. import chance
from ..rules import RuleError
from ..state import asleep
from . import age

SEXES = ('female', 'male')
BUILDS = ('slight', 'lean', 'average', 'sturdy', 'heavy')
AGE_RANGE = (0, 120)
HEIGHT_RANGE = (50, 250)
NEWBORN_HEIGHT_SHARE = 0.3       # a newborn is 30% of its eventual adult height
INHERITED_HEIGHT_SPREAD = 8      # cm either side of the parents' average
BUILD_MUTATION = 0.2             # chance a child's build is not either parent's


def _new_face(state):
    taken = {a.get('face') for a in state['agents'].values()} | set(state['agents'])
    while True:
        face = secrets.token_hex(16)
        if face not in taken:
            return face


def admitted(state, identity, data):
    """A body for an agent admitted by a researcher. Unspecified traits are drawn
    reproducibly. `height_cm` is the adult height."""
    def draw(field, low, high):
        return low + (high - low) * chance.sample(state, 'body', identity, field)

    sex = data.get('sex') or chance.pick(state, SEXES, 'body', identity, 'sex')
    if sex not in SEXES:
        raise RuleError(f'Sex must be one of {", ".join(SEXES)}')
    build = data.get('build') or chance.pick(state, BUILDS, 'body', identity, 'build')
    if build not in BUILDS:
        raise RuleError(f'Build must be one of {", ".join(BUILDS)}')
    years = data.get('age', round(draw('age', 18, 45), 2))
    if type(years) not in (int, float) or not AGE_RANGE[0] <= years <= AGE_RANGE[1]:
        raise RuleError(f'Age must be a number of years from {AGE_RANGE[0]} to {AGE_RANGE[1]}')
    height = data.get('height_cm', round(draw('height', 150, 195)))
    if type(height) not in (int, float) or not HEIGHT_RANGE[0] <= height <= HEIGHT_RANGE[1]:
        raise RuleError(f'Height must be from {HEIGHT_RANGE[0]} to {HEIGHT_RANGE[1]} cm')
    return {'face': _new_face(state), 'sex': sex, 'build': build, 'adult_height_cm': height,
            'born_tick': state['tick'] - round(years * age.ticks_per_year(state['config']))}


def born(state, identity, mother, father):
    """A newborn's body, inheriting from both parents."""
    spread = (chance.sample(state, 'body', identity, 'height') * 2 - 1) * INHERITED_HEIGHT_SPREAD
    height = round((mother['adult_height_cm'] + father['adult_height_cm']) / 2 + spread)
    if chance.roll(state, BUILD_MUTATION, 'body', identity, 'mutation'):
        build = chance.pick(state, BUILDS, 'body', identity, 'build')
    else:
        build = chance.pick(state, (mother['build'], father['build']), 'body', identity, 'build')
    return {'face': _new_face(state), 'sex': chance.pick(state, SEXES, 'body', identity, 'sex'),
            'build': build, 'adult_height_cm': height, 'born_tick': state['tick']}


def height(state, agent):
    grown = min(1.0, age.years(state, agent) / state['config']['life']['adult_age'])
    return round(agent['adult_height_cm'] * (NEWBORN_HEIGHT_SHARE + (1 - NEWBORN_HEIGHT_SHARE) * grown))


def visibly_pregnant(state, agent):
    p = agent.get('pregnancy')
    if not p:
        return False
    visible_after = state['config']['life']['pregnancy_visible_after_days'] * state['config']['time']['ticks_per_day']
    return state['tick'] - p['started_tick'] >= visible_after


def appearance(state, agent):
    """Everything another agent perceives when it sees this body (ids, not faces;
    the observation layer turns any other agent's id into a face)."""
    return {'face': agent['face'], 'x': agent['x'], 'y': agent['y'], 'alive': agent['alive'],
            'sex': agent['sex'], 'age': int(age.years(state, agent)), 'build': agent['build'],
            'height_cm': height(state, agent), 'asleep': agent['alive'] and asleep(state, agent),
            'carried_by': agent.get('carried_by'), 'pregnant': visibly_pregnant(state, agent),
            'wounded': bool(agent.get('wound')) and agent['alive'],
            'feverish': agent['alive'] and state['tick'] < agent.get('fever_until', 0)}
