"""Taking from nature: gathering from deposits and hunting animals.

Group hunts: a species with `hunters_required` > 1 can only be brought down by
that many agents hunting the same animal at the same time, each standing next to
it. Nobody coordinates this for them; they have to arrange it themselves. The
first hunter to finish resolves the hunt for everyone. The yield is split evenly
(the finisher keeps any remainder). Whatever a hunter cannot carry is left on
the ground at their feet.

Dangerous game (wildlife.<species>.danger): when the animal is brought down,
each hunter is hurt with chance `danger.chance`, losing `danger.damage` health
and taking the wound that causes (body/wounds.py).
"""
from .. import chance, goods
from ..body import carrying, lifecycle, wounds
from ..rules import RuleError, positive_int
from ..world import piles
from ..world.terrain import distance
from .base import Action, Result, other_tasks


def gather(at):
    amount = positive_int(at.command.get('amount'))
    if amount > at.config['gather_limit']:
        raise RuleError('Gather amount exceeds labor capacity per action')
    resource = at.command.get('resource')
    spot = {'x': at.command.get('x', at.actor['x']), 'y': at.command.get('y', at.actor['y'])}
    if type(spot['x']) is not int or type(spot['y']) is not int or distance(at.actor, spot) > 1:
        raise RuleError('Gather from your cell or an adjacent cell')
    deposit = next((d for d in at.state['deposits']
                    if (d['x'], d['y'], d['resource']) == (spot['x'], spot['y'], resource)), None)
    if not deposit or deposit['amount'] < amount:
        raise RuleError('Insufficient resource at the selected cell')
    deposit['amount'] -= amount
    carrying.receive(at.state, at.actor, {resource: amount})
    return Result({**spot, 'resource': resource, 'amount': amount})


def hunt(at):
    animal = at.state['animals'].get(at.command.get('animal'))
    if not animal or distance(at.actor, animal) > 1:
        raise RuleError('Animal must be on your cell or adjacent')
    species = at.config['wildlife'][animal['species']]
    partners = [t for t in other_tasks(at, 'hunt')
                if t['command'].get('animal') == animal['id'] and not t.get('settled')
                and at.state['agents'][t['actor']]['alive'] and distance(at.state['agents'][t['actor']], animal) <= 1]
    if at.validating:
        return Result({})
    hunters = [at.actor] + [at.state['agents'][t['actor']] for t in partners]
    if len(hunters) < species['hunters_required']:
        raise RuleError(f'A {animal["species"]} needs {species["hunters_required"]} hunters at once')
    del at.state['animals'][animal['id']]
    shares = _split(species['yield'], len(hunters))
    for hunter, share in zip(hunters, shares):
        kept, left = carrying.split_to_fit(at.state, hunter, share)
        goods.credit(hunter['inventory'], kept)
        if left:
            piles.add(at.state, hunter['x'], hunter['y'], left)
    summary = {'animal': animal['id'], 'species': animal['species'], 'hunters': len(hunters),
               'injured': _injuries(at, species.get('danger'), hunters)}
    for task, share in zip(partners, shares[1:]):
        task['settled'] = {**summary, 'resources': share}
    return Result({**summary, 'resources': shares[0]})


def _injuries(at, danger, hunters):
    hurt = []
    for hunter in hunters if danger else []:
        if chance.roll(at.state, danger['chance'], 'hunt-injury', at.task['id'], hunter['id']):
            hunter['health'] = max(0, hunter['health'] - danger['damage'])
            wounds.inflict(at.state, hunter, danger['damage'])
            hurt.append(hunter['id'])
            if hunter['health'] == 0:
                lifecycle.die(at.state, hunter, 'hunting')
    return hurt


def _split(total, n):
    """Even shares; the first share (the finisher's) takes the remainders."""
    shares = [{r: amount // n for r, amount in total.items()} for _ in range(n)]
    for r, amount in total.items():
        shares[0][r] += amount % n
    return [{r: k for r, k in s.items() if k} for s in shares]


ACTIONS = [Action('gather', gather), Action('hunt', hunt)]
