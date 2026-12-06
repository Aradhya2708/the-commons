"""Making nature produce more: planting, cultivating, taming and leading animals.

Farming (config `farming` and resources.<name>.planting):
- plant      put seed goods (a resource with `planting`) into the ground on your
             own cell, if its habitat is listed in `planting.habitats`. They become
             (or add to) a deposit there, which then regrows like a wild one.
- cultivate  work a living deposit on your cell or an adjacent one: it grows
             `farming.tended_growth` times faster for `farming.tended_days` (ecology.py).

Herding (config `herding` and wildlife.<species>.taming):
- tame       feed an adjacent wild animal of a tameable species the food named in
             `taming.food`; on success it is tame and makes its home where you stand.
- lead       an adjacent tame animal follows you (wildlife.py); with "stop": true
             it stops and makes its home where it is.

None of this creates ownership. A planted patch is a deposit like any other and a
tame animal follows whoever leads it. Who may harvest or lead them is for the
agents to settle among themselves.
"""
from .. import goods
from ..rules import RuleError, positive_int
from ..world.terrain import distance, terrain
from .base import Action, Result


def plant(at):
    resource = at.command.get('resource')
    rule = at.config['resources'].get(resource, {})
    planting = rule.get('planting')
    if not planting:
        raise RuleError('That cannot be planted')
    habitat = terrain(at.state, at.actor['x'], at.actor['y'])
    if habitat not in planting['habitats']:
        raise RuleError(f'{resource} does not grow on {habitat}')
    amount = positive_int(at.command.get('amount'))
    goods.debit(at.actor['inventory'], {resource: amount})
    here = (at.actor['x'], at.actor['y'], resource)
    deposit = next((d for d in at.state['deposits'] if (d['x'], d['y'], d['resource']) == here), None)
    if deposit is None:
        deposit = {'x': at.actor['x'], 'y': at.actor['y'], 'resource': resource, 'amount': 0, 'growth': 0.0}
        at.state['deposits'].append(deposit)
    deposit['amount'] = min(rule['capacity'], deposit['amount'] + amount)
    return Result({'x': deposit['x'], 'y': deposit['y'], 'resource': resource, 'amount': deposit['amount']})


def cultivate(at):
    resource = at.command.get('resource')
    spot = {'x': at.command.get('x', at.actor['x']), 'y': at.command.get('y', at.actor['y'])}
    if type(spot['x']) is not int or type(spot['y']) is not int or distance(at.actor, spot) > 1:
        raise RuleError('Cultivate your cell or an adjacent cell')
    deposit = next((d for d in at.state['deposits']
                    if (d['x'], d['y'], d['resource']) == (spot['x'], spot['y'], resource)), None)
    if not deposit or at.config['resources'][resource]['growth']['model'] != 'logistic':
        raise RuleError('Nothing living of that kind grows there')
    rule = at.config['farming']
    until = at.state['tick'] + round(rule['tended_days'] * at.config['time']['ticks_per_day'])
    deposit['tended_until'] = max(deposit.get('tended_until', 0), until)
    return Result({**spot, 'resource': resource, 'tended_until': deposit['tended_until']})


def _animal(at):
    animal = at.state['animals'].get(at.command.get('animal'))
    if not animal or distance(at.actor, animal) > 1:
        raise RuleError('Animal must be on your cell or adjacent')
    return animal


def tame(at):
    animal = _animal(at)
    if animal.get('tame'):
        raise RuleError('That animal is already tame')
    taming = at.config['wildlife'][animal['species']].get('taming')
    if not taming:
        raise RuleError(f'A {animal["species"]} cannot be tamed')
    goods.debit(at.actor['inventory'], taming['food'])
    animal.update(tame=True, home={'x': at.actor['x'], 'y': at.actor['y']})
    return Result({'animal': animal['id'], 'species': animal['species'], 'x': at.actor['x'], 'y': at.actor['y']})


def lead(at):
    animal = _animal(at)
    if not animal.get('tame'):
        raise RuleError('Only a tame animal can be led')
    if at.command.get('stop'):
        animal.pop('led_by', None)
        animal['home'] = {'x': animal['x'], 'y': animal['y']}
    else:
        animal['led_by'] = at.actor['id']
    return Result({'animal': animal['id'], 'species': animal['species'], 'following': not at.command.get('stop')})


ACTIONS = [Action('plant', plant), Action('cultivate', cultivate), Action('tame', tame), Action('lead', lead)]
