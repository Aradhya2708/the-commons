"""Intimacy, and caring for the young.

Intimacy is mutual by construction. Each adult must start an `intimacy` action
naming the other (by face), and the two actions must overlap in time while they
are next to each other. If the partner has not reciprocated by the time yours
finishes, it is interrupted with no effect. The engine cannot force it.

What it physically does: it takes time, it costs both partners energy, and
between a fertile woman and a fertile man it may start a pregnancy
(body/lifecycle.py), which nobody is told about at the time. It gives no other
benefit. Whether it is worth doing is for each agent's brain to decide.

Care for infants:
    carry     pick up an infant next to you; it moves with you and is kept warm
    put_down  set it down on your cell
    nurse     a lactating mother feeds and hydrates an infant or young child next to
              her or in her arms (milk is an infant's only drink)
Caring has only its physical effects: a carried infant travels with you and
gets your body heat, and a nursed child is fed and watered. The engine gives the
carer nothing in return. Parenthood is worth what an agent's brain makes of it.
"""
from ..body import age
from ..body.lifecycle import conceive
from ..rules import RuleError
from .base import Action, Result, other_tasks


def intimacy(at):
    partner = at.other('partner')
    if not (age.is_adult(at.state, at.actor) and age.is_adult(at.state, partner)):
        raise RuleError('Only adults')
    if at.validating:
        return Result({})
    reciprocal = next((t for t in other_tasks(at, 'intimacy')
                       if t['actor'] == partner['id'] and t['command'].get('partner') in (at.actor['face'], at.actor['id'])
                       and not t.get('settled')), None)
    if not reciprocal:
        raise RuleError('Your partner did not reciprocate')
    for agent in (at.actor, partner):
        agent['energy'] = max(0, agent['energy'] - at.config['energy']['intimacy_cost'])
    female, male = (at.actor, partner) if at.actor['sex'] == 'female' else (partner, at.actor)
    conceive(at.state, female, male, at.task['id'])
    reciprocal['settled'] = {'partner': at.actor['id']}
    return Result({'partner': partner['id']}, audience=[partner['id']])


def _infant(at, key='child'):
    child = at.other(key)
    if not age.is_infant(at.state, child):
        raise RuleError('Only infants can be carried')
    return child


def carry(at):
    child = _infant(at)
    if child.get('carried_by'):
        raise RuleError('Someone is already carrying that infant')
    if any(a.get('carried_by') == at.actor['id'] for a in at.state['agents'].values()):
        raise RuleError('You are already carrying an infant')
    child.update(carried_by=at.actor['id'], x=at.actor['x'], y=at.actor['y'])
    return Result({'child': child['id']}, notify=[child['id']])


def put_down(at):
    child = next((a for a in at.state['agents'].values() if a.get('carried_by') == at.actor['id']), None)
    if not child:
        raise RuleError('You are not carrying anyone')
    if not age.is_infant(at.state, child):
        raise RuleError('This child needs a free adjacent tile to step down')
    child['carried_by'] = None
    return Result({'child': child['id'], 'x': at.actor['x'], 'y': at.actor['y']}, notify=[child['id']])


def nurse(at):
    child = at.other('child', reach=1)
    lactating = at.actor.get('lactating_until') or -1
    if at.actor['sex'] != 'female' or at.state['tick'] > lactating:
        raise RuleError('Only a lactating mother can nurse')
    if age.years(at.state, child) >= at.config['life']['lactation_days'] / at.config['time']['days_per_year']:
        raise RuleError('This child is too old to nurse')
    life = at.config['life']
    child['food'] = min(100, child['food'] + life['nurse_food'])
    child['water'] = min(100, child['water'] + life['nurse_water'])
    at.actor['food'] = max(0, at.actor['food'] - life['nurse_cost'])
    return Result({'child': child['id']}, notify=[child['id']])


ACTIONS = [Action('intimacy', intimacy), Action('carry', carry), Action('put_down', put_down),
           Action('nurse', nurse)]
