"""Moving goods between hands and the ground, by choice.

There is no enforced swap or contract. To trade, agents give in turn and must
trust each other (or not). A handover is visible to anyone watching.
"""
from .. import goods
from ..body import carrying
from ..rules import RuleError
from ..world import piles
from ..world.terrain import distance
from .base import Action, Result


def transfer(at):
    target = at.other('to', reach=at.config['exchange_radius'])
    items = goods.bundle(at.state, at.command.get('resources'))
    goods.debit(at.actor['inventory'], items)
    carrying.receive(at.state, target, items)
    return Result({'to': target['id'], 'resources': items}, notify=[target['id']])


def drop(at):
    items = goods.bundle(at.state, at.command.get('resources'))
    goods.debit(at.actor['inventory'], items)
    piles.add(at.state, at.actor['x'], at.actor['y'], items)
    return Result({'x': at.actor['x'], 'y': at.actor['y'], 'resources': items})


def pick_up(at):
    spot = {'x': at.command.get('x', at.actor['x']), 'y': at.command.get('y', at.actor['y'])}
    if type(spot['x']) is not int or type(spot['y']) is not int or distance(at.actor, spot) > 1:
        raise RuleError('Pick up from your cell or an adjacent cell')
    items = goods.bundle(at.state, at.command.get('resources'))
    piles.remove(at.state, spot['x'], spot['y'], items)
    carrying.receive(at.state, at.actor, items)
    return Result({**spot, 'resources': items})


ACTIONS = [Action('transfer', transfer), Action('drop', drop), Action('pick_up', pick_up)]
