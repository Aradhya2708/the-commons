"""Keeping things for later: storing goods in buildings, and preserving food.

Storage. A completed building whose kind has `storage` (a weight capacity in
config buildings) holds goods. You store and retrieve only while standing on its
cell, and only one body fits on a cell, so whoever stands or sleeps in a store
physically keeps others out of it. Goods in a building spoil at the building's
`spoilage` rate (1 = as fast as in the open). Nothing records whose goods they
are: anyone who gets in can take them out. What is inside is seen only from the
building's own cell (senses/observation.py).

Preservation. Next to a burning fire (within `survival.fire_radius`), perishable
food whose resource names `preserves_into` can be dried or smoked into that
longer-keeping good, one for one. It burns `preservation.fuel_per_unit` ticks of
the fire's fuel per unit, at most `preservation.maximum_batch` units per action.
"""
from .. import goods
from ..body import carrying
from ..rules import RuleError, positive_int
from ..world.terrain import distance
from .base import Action, Result


def _store_here(at):
    site = next((s for s in at.state['structures'].values() if distance(at.actor, s) == 0), None)
    if not site or not site['complete']:
        raise RuleError('Stand on a completed building to use its store')
    capacity = at.config['buildings'][site['kind']].get('storage', 0)
    if not capacity:
        raise RuleError('This building has no room for storing goods')
    site.setdefault('goods', {})
    return site, capacity


def store(at):
    items = goods.bundle(at.state, at.command.get('resources'))
    site, capacity = _store_here(at)
    if goods.weight(at.config, site['goods']) + goods.weight(at.config, items) > capacity + 1e-9:
        raise RuleError('The store has no room for that')
    goods.debit(at.actor['inventory'], items)
    goods.credit(site['goods'], items)
    return Result({'structure': site['id'], 'resources': items, 'goods': dict(site['goods'])})


def retrieve(at):
    items = goods.bundle(at.state, at.command.get('resources'))
    site, _ = _store_here(at)
    goods.debit(site['goods'], items)
    carrying.receive(at.state, at.actor, items)
    return Result({'structure': site['id'], 'resources': items, 'goods': dict(site['goods'])})


def preserve(at):
    resource = at.command.get('resource')
    into = at.config['resources'].get(resource, {}).get('preserves_into')
    if not into:
        raise RuleError('That cannot be preserved')
    rule = at.config['preservation']
    amount = positive_int(at.command.get('amount'))
    if amount > rule['maximum_batch']:
        raise RuleError(f'At most {rule["maximum_batch"]} at a time')
    reach = at.config['survival']['fire_radius']
    fuel = amount * rule['fuel_per_unit']
    fire = next((f for f in at.state['fires'].values()
                 if distance(at.actor, f) <= reach and f['fuel'] >= fuel), None)
    if not fire:
        raise RuleError('Preserving needs a fire nearby with enough fuel left')
    goods.debit(at.actor['inventory'], {resource: amount})
    carrying.receive(at.state, at.actor, {into: amount})
    fire['fuel'] -= fuel
    return Result({'resource': resource, 'amount': amount, 'into': into})


ACTIONS = [Action('store', store), Action('retrieve', retrieve), Action('preserve', preserve)]
