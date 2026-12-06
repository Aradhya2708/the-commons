"""Force: taking goods from someone, and striking them.

Both use the combat skill (the attacker's skill check) and can be resisted by
the target:
    resistance = conflict.resistance * target's combat success chance
                 halved if the target is busy, zero if asleep
The victim always learns it happened and sees the attacker's face, since the
attacker is touching them. Bystanders who see the attacker are told too.

A strike costs `strike_damage` health, leaves a wound (body/wounds.py), wakes a sleeper, may end a pregnancy
(`miscarriage_chance`), and can kill.

Infants cannot be targeted (a content boundary, not a physics claim). There is
no forced intimacy: intimacy only happens when both agents choose it
(family.py).
"""
from .. import chance, goods
from ..body import carrying, lifecycle, skills, wounds
from ..body.age import is_infant
from ..rules import Failed, RuleError
from ..state import asleep, task_of
from .base import Action, Result


def _victim(at):
    target = at.other('target')
    if is_infant(at.state, target):
        raise RuleError('Infants cannot be targeted')
    return target


def _resisted(at, target):
    if asleep(at.state, target):
        return False
    resistance = at.config['conflict']['resistance'] * skills.probability(at.state, target, 'combat')
    if task_of(at.state, target):
        resistance /= 2
    return chance.roll(at.state, resistance, 'resist', at.task['id'])


def take(at):
    target = _victim(at)
    items = goods.bundle(at.state, at.command.get('resources'))
    if not goods.has(target['inventory'], items):
        raise RuleError('They are not carrying that')
    if at.validating:
        return Result({})
    if _resisted(at, target):
        raise Failed('They held on to it')
    goods.debit(target['inventory'], items)
    carrying.receive(at.state, at.actor, items)
    return Result({'target': target['id'], 'resources': items}, notify=[target['id']])


def strike(at):
    target = _victim(at)
    if at.validating:
        return Result({})
    if _resisted(at, target):
        raise Failed('They fended it off')
    damage = at.config['conflict']['strike_damage']
    target['health'] = max(0, target['health'] - damage)
    effects = {'target': target['id'], 'damage': damage, 'wound': wounds.inflict(at.state, target, damage)}
    woken = task_of(at.state, target)
    if woken and woken['command'].get('type') == 'sleep':
        del at.state['tasks'][woken['id']]
        target['busy'] = None
        effects['woke'] = True
    if target.get('pregnancy') and chance.roll(at.state, at.config['conflict']['miscarriage_chance'],
                                               'miscarriage', at.task['id']):
        lifecycle.miscarry(at.state, target)
        effects['pregnancy_lost'] = True
    if target['health'] == 0:
        lifecycle.die(at.state, target, 'violence')
        effects['killed'] = True
    return Result(effects, notify=[target['id']])


ACTIONS = [Action('take', take), Action('strike', strike)]
