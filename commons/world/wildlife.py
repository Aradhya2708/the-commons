"""Animals: where they start, how they wander, and how herds grow back.

Each species (config `wildlife`) breeds logistically: each animal has a
`birth_rate * (1 - population / carrying_capacity)` chance per day of a calf on a
free neighbouring cell (rolled every wildlife interval). A species hunted to zero is gone for good.

The birth rate is multiplied by the season's `breeding` (seasons.py).

Some species need several hunters at once (`hunters_required`); see actions/labor.py.
Predators close in on exposed people and strike from an adjacent tile, wounding
them (body/wounds.py). Fires and completed shelters protect targets. Each strike
starts a cooldown.

Tame animals (actions/husbandry.py) stay within `herding.home_range` of their
`home` instead of wandering freely. One being led (`led_by`) follows its leader
while the leader stays within `herding.follow_range`; otherwise it settles where
it stands, which becomes its new home. Calves of a tame mother are born tame.
Tameness is a fact about the animal, not ownership: anyone may lead it away.
"""
import random
from .terrain import distance, neighbours, terrain, walkable
from . import seasons
from .. import chance
from ..body import lifecycle, wounds
from ..events import Event
from ..state import asleep, living, occupied

PREFERRED_HABITAT_WEIGHT = 3


def populate(state, rng):
    """Initial herds, placed with the map's seeded generator."""
    animals = {}
    for species, rule in state['config']['wildlife'].items():
        homes = [(x, y) for y, row in enumerate(state['terrain']) for x, cell in enumerate(row)
                 if cell in rule['habitat'] and (x, y) not in {(a['x'], a['y']) for a in animals.values()}]
        rng.shuffle(homes)
        for x, y in homes[:rule['count']]:
            _add(state, animals, species, x, y)
    return animals


def advance(state):
    if state['tick'] % state['config']['time']['wildlife_interval'] != 0:
        return []
    events = _roam(state)
    _breed(state)
    return events


def _add(state, animals, species, x, y):
    state['next_animal'] = state.get('next_animal', 0) + 1
    identity = f'animal-{state["next_animal"]}'
    animals[identity] = {'id': identity, 'species': species, 'x': x, 'y': y}
    return animals[identity]


def _free(state, x, y, taken):
    return walkable(state, x, y) and not occupied(state, x, y) and (x, y) not in taken


def _roam(state):
    rng = random.Random(f"{state['config']['seed']}:{state['tick']}")
    taken = {(a['x'], a['y']) for a in state['animals'].values()}
    events = []
    for animal in state['animals'].values():
        origin = (animal['x'], animal['y'])
        taken.remove(origin)
        rule = state['config']['wildlife'][animal['species']]
        habitat = rule['habitat']
        candidates = [origin] + [c for c in neighbours(*origin) if _free(state, *c, taken)]
        if animal.get('tame'):
            animal['x'], animal['y'] = _herd_step(state, animal, candidates, rng)
            taken.add((animal['x'], animal['y']))
            continue
        weights = [PREFERRED_HABITAT_WEIGHT if terrain(state, x, y) in habitat else 1 for x, y in candidates]
        target = _prey(state, animal, rule['predator']) if 'predator' in rule else None
        destination = rng.choices(candidates, weights=weights)[0]
        if target:
            if distance(animal, target) > 1:
                destination = min(candidates, key=lambda c: abs(c[0] - target['x']) + abs(c[1] - target['y']))
            else:
                destination = origin
        animal['x'], animal['y'] = destination
        if target and distance(animal, target) <= 1:
            events.extend(_attack(state, animal, target, rule['predator']))
        taken.add((animal['x'], animal['y']))
    return events


def _herd_step(state, animal, candidates, rng):
    rule = state['config'].get('herding', {})
    leader = state['agents'].get(animal.get('led_by'))
    if leader and leader['alive'] and distance(animal, leader) <= rule.get('follow_range', 3):
        return min(candidates, key=lambda c: abs(c[0] - leader['x']) + abs(c[1] - leader['y']))
    if 'led_by' in animal:                       # the leader went too far, or died: it settles here
        del animal['led_by']
        animal['home'] = {'x': animal['x'], 'y': animal['y']}
    home = animal.get('home', {'x': animal['x'], 'y': animal['y']})
    near = [c for c in candidates if abs(c[0] - home['x']) + abs(c[1] - home['y']) <= rule.get('home_range', 2)]
    return rng.choice(near or [candidates[0]])


def _prey(state, animal, rule):
    if state['tick'] < animal.get('ready_to_attack', 0):
        return None
    return min((a for a in living(state) if not a.get('carried_by')
                and distance(animal, a) <= rule['range'] and not _protected(state, a)),
               key=lambda a: distance(animal, a), default=None)


def _protected(state, agent):
    return (any(s['complete'] and distance(s, agent) == 0 for s in state['structures'].values())
            or any(f['fuel'] > 0 and distance(f, agent) <= state['config']['survival']['fire_radius']
                   for f in state['fires'].values()))


def _attack(state, animal, target, rule):
    animal['ready_to_attack'] = state['tick'] + rule['cooldown']
    if asleep(state, target):
        del state['tasks'][target['busy']]
        target['busy'] = None
    target['health'] = max(0, target['health'] - rule['damage'])
    wound = wounds.inflict(state, target, rule['damage'])
    events = [Event('predator.attack', target['id'],
                    {'animal': animal['id'], 'species': animal['species'], 'damage': rule['damage'], 'wound': wound},
                    [target['id']], seen_at={'x': target['x'], 'y': target['y']})]
    if target['health'] == 0:
        events.append(lifecycle.die(state, target, 'predator'))
    return events


def _breed(state):
    population = {}
    for animal in state['animals'].values():
        population[animal['species']] = population.get(animal['species'], 0) + 1
    taken = {(a['x'], a['y']) for a in state['animals'].values()}
    step = state['config']['time']['wildlife_interval'] / state['config']['time']['ticks_per_day']
    step *= seasons.effect(state, 'breeding', 1.0)
    for animal in list(state['animals'].values()):
        rule = state['config']['wildlife'][animal['species']]
        n = population[animal['species']]
        p = rule['birth_rate'] * max(0.0, 1 - n / rule['carrying_capacity']) * step
        if not chance.roll(state, p, 'birth', state['tick'], animal['id']):
            continue
        spots = [c for c in neighbours(animal['x'], animal['y']) if _free(state, *c, taken)]
        if spots:
            x, y = chance.pick(state, spots, 'calf-spot', state['tick'], animal['id'])
            calf = _add(state, state['animals'], animal['species'], x, y)
            if animal.get('tame'):
                calf.update(tame=True, home=dict(animal.get('home', {'x': x, 'y': y})))
            taken.add((x, y))
            population[animal['species']] = n + 1
