"""Warmth that agents make: fires, huts, and upgrades.

Fires burn for `ticks_per_wood` per wood and warm everyone within `fire_radius`.
Huts are built on grass or meadow: a successful start consumes the whole recipe
and supplies the first unit of labor; anyone on or next to the site may add more.
A completed hut warms whoever stands on it. Nothing here creates ownership.
"""
from uuid import uuid4
from .. import goods
from ..rules import RuleError, positive_int
from ..world.terrain import distance, terrain
from .base import Action, Result


def fire(at):
    amount = positive_int(at.command.get('amount'))
    goods.debit(at.actor['inventory'], {'wood': amount})
    key = f"{at.actor['x']},{at.actor['y']}"
    flame = at.state['fires'].setdefault(key, {'x': at.actor['x'], 'y': at.actor['y'], 'fuel': 0})
    flame['fuel'] += amount * at.config['survival']['ticks_per_wood']
    return Result(dict(flame))


def build(at):
    recipe = at.config['buildings'].get(at.command.get('building'))
    if not recipe:
        raise RuleError('Unknown building')
    if any(distance(at.actor, s) == 0 for s in at.state['structures'].values()):
        raise RuleError('A structure already occupies this cell')
    if terrain(at.state, at.actor['x'], at.actor['y']) not in ('grass', 'meadow'):
        raise RuleError('Build on open grass or meadow')
    goods.debit(at.actor['inventory'], recipe['materials'])
    site = {'id': uuid4().hex, 'x': at.actor['x'], 'y': at.actor['y'], 'kind': at.command['building'],
            'labor': 1, 'complete': recipe['labor'] <= 1}
    at.state['structures'][site['id']] = site
    return Result(dict(site))


def _site(at):
    site = at.state['structures'].get(at.command.get('structure'))
    if not site or distance(at.actor, site) > 1:
        raise RuleError('Structure must be on your cell or adjacent')
    return site


def work(at):
    site = _site(at)
    if site['complete']:
        raise RuleError('Construction is already complete')
    site['labor'] += 1
    site['complete'] = site['labor'] >= at.config['buildings'][site['kind']]['labor']
    return Result(dict(site))


def upgrade(at):
    site = _site(at)
    recipe = at.config['buildings'].get(at.command.get('building'))
    if not site['complete'] or not recipe or recipe.get('upgrades_from') != site['kind']:
        raise RuleError('Invalid upgrade for this completed structure')
    goods.debit(at.actor['inventory'], recipe['materials'])
    site.update(kind=at.command['building'], labor=1, complete=recipe['labor'] <= 1)
    return Result(dict(site))


ACTIONS = [Action('fire', fire), Action('build', build), Action('work', work), Action('upgrade', upgrade)]
