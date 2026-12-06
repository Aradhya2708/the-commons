"""The map: habitat patches, initial resource deposits, and spatial questions.

Distances are Manhattan (orthogonal steps). Water blocks walking.
"""
import random

HABITAT_RESOURCES = {
    'water': ['water', 'fish'],
    'forest': ['wood', 'berries'],
    'meadow': ['fiber'],
    'rock': ['stone'],
    'grass': [],
}
BERRY_DENSITY = 0.45  # share of forest cells that hold berry bushes


def distance(a, b):
    return abs(a['x'] - b['x']) + abs(a['y'] - b['y'])


def terrain(state, x, y):
    if not (0 <= x < state['config']['width'] and 0 <= y < state['config']['height']):
        return None
    return state['terrain'][y][x]


def walkable(state, x, y):
    return terrain(state, x, y) not in (None, 'water')


def neighbours(x, y):
    return [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def generate(config):
    """Terrain grid and full deposits, determined entirely by the config seed."""
    rng = random.Random(config['seed'])
    w, h = config['width'], config['height']
    grid = [['grass'] * w for _ in range(h)]
    for patch in config['patches']:
        for y in range(h):
            for x in range(w):
                if ((x - patch['x']) / patch['rx']) ** 2 + ((y - patch['y']) / patch['ry']) ** 2 <= 1:
                    grid[y][x] = patch['terrain']
    deposits = []
    for y in range(h):
        for x in range(w):
            for resource in HABITAT_RESOURCES[grid[y][x]]:
                if resource == 'berries' and rng.random() > BERRY_DENSITY:
                    continue
                deposits.append({'x': x, 'y': y, 'resource': resource,
                                 'amount': config['resources'][resource]['capacity'], 'growth': 0.0})
    return grid, deposits, rng
