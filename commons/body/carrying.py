"""How much a body can carry.

capacity = carrying.capacity * growth (children carry less) + basket bonuses
           - carrying.infant_weight while carrying an infant
Load is the total weight of the inventory (config resources.<name>.weight).
"""
from .. import goods
from ..rules import RuleError
from . import condition, tools


def capacity(state, agent):
    rule = state['config']['carrying']
    total = rule['capacity'] * condition.growth(state, agent) + tools.carrying_bonus(state, agent)
    if any(other.get('carried_by') == agent['id'] for other in state['agents'].values()):
        total -= rule['infant_weight']
    return max(0.0, total)


def load(state, agent):
    return goods.weight(state['config'], agent['inventory'])


def room(state, agent):
    return capacity(state, agent) - load(state, agent)


def receive(state, agent, items):
    """Put goods in an agent's hands, refusing if it would be too heavy."""
    if goods.weight(state['config'], items) > room(state, agent) + 1e-9:
        raise RuleError('Too heavy to carry')
    goods.credit(agent['inventory'], items)


def split_to_fit(state, agent, items):
    """(what fits, what does not) when goods arrive that the agent did not pick by weight,
    such as a share of a hunt. The remainder is left on the ground by the caller."""
    kept, left = {}, {}
    space = room(state, agent)
    for resource, amount in items.items():
        unit = state['config']['resources'][resource]['weight']
        fit = amount if unit == 0 else max(0, min(amount, int((space + 1e-9) // unit)))
        if fit:
            kept[resource] = fit
            space -= fit * unit
        if amount - fit:
            left[resource] = amount - fit
    return kept, left
