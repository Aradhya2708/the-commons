"""Bundles of goods and the containers that hold them.

A container is a plain {resource: count} dict: an agent's inventory or a pile on
the ground. Tools are goods too (an axe can be given, dropped, or taken).

Perishable goods (resources with `shelf_life_days`) rot wherever they are: each
unit has the same chance per interval of spoiling, so a stock loses on average
`interval / shelf_life` of itself each interval. Hoarding fresh food therefore
has a cost. Preserving it (dried goods keep far longer, actions/storage.py) and
keeping it in a store whose building has `spoilage` below 1 lower that cost.
"""
from . import chance
from .rules import RuleError, positive_int


def bundle(state, value):
    """Validate a requested bundle such as {"wood": 2, "fiber": 1}."""
    if not isinstance(value, dict) or not value:
        raise RuleError('A nonempty resource bundle is required')
    for resource, amount in value.items():
        if resource not in state['config']['resources']:
            raise RuleError(f'Unknown resource {resource}')
        positive_int(amount)
    return value


def has(container, goods):
    return all(container.get(r, 0) >= n for r, n in goods.items())


def debit(container, goods):
    if not has(container, goods):
        raise RuleError('Insufficient resources')
    for r, n in goods.items():
        container[r] -= n
        if container[r] == 0:
            del container[r]


def credit(container, goods):
    for r, n in goods.items():
        container[r] = container.get(r, 0) + n


def weight(config, goods):
    return sum(config['resources'][r]['weight'] * n for r, n in goods.items())


def spoil(state, container, key, rate=1.0):
    """Rot perishables in one container. `key` names the container for reproducible rolls;
    `rate` multiplies the chance of spoiling (a cool, dry store keeps food longer)."""
    interval = state['config']['time']['resource_interval']
    day = state['config']['time']['ticks_per_day']
    lost = {}
    for resource, amount in list(container.items()):
        shelf = state['config']['resources'][resource].get('shelf_life_days')
        if not shelf or amount <= 0:
            continue
        rotten = min(amount, chance.count(state, rate * amount * interval / (shelf * day), 'spoil', state['tick'], key, resource))
        if rotten:
            debit(container, {resource: rotten})
            lost[resource] = rotten
    return lost
