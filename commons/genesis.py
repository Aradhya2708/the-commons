"""Creating a new world from a config."""
import secrets
from copy import deepcopy
from .state import VERSION
from .world import terrain, wildlife


def new_world(config):
    grid, deposits, rng = terrain.generate(config)
    state = {
        'version': VERSION, 'tick': 0, 'config': deepcopy(config),
        'random_key': secrets.token_hex(32),
        'clock': {'tick_seconds': config['time']['tick_seconds']},
        'weather': {'night': False, 'temperature': config['survival']['day_temperature']},
        'terrain': grid, 'deposits': deposits, 'animals': {}, 'next_animal': 0,
        'agents': {}, 'tasks': {}, 'structures': {}, 'writings': {}, 'fires': {}, 'piles': {}, 'sounds': [],
    }
    state['animals'] = wildlife.populate(state, rng)
    return state
