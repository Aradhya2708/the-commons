"""Looking after your own body and attention: eating, sleeping, looking around.

Sleep lasts `ticks` (between minimum_duration and maximum_duration, default
`duration`). While asleep an agent recovers energy, sees nothing beyond its own
cell, hears less, and cannot resist being robbed. A strike wakes it.

Look is a deliberate scan that practises perception.
"""
from .. import goods
from ..rules import RuleError, positive_int
from .base import Action, Result


def consume(at):
    resource = at.command.get('resource')
    amount = positive_int(at.command.get('amount'))
    rule = at.config['resources'].get(resource, {})
    need = rule.get('need')
    if need not in ('food', 'water'):
        raise RuleError('This resource cannot be consumed')
    goods.debit(at.actor['inventory'], {resource: amount})
    at.actor[need] = min(100, at.actor[need] + rule['nutrition'] * amount)
    return Result({'resource': resource, 'amount': amount, need: at.actor[need]})


def sleep_duration(command, rule):
    ticks = command.get('ticks', rule['duration'])
    if type(ticks) is not int or not rule['minimum_duration'] <= ticks <= rule['maximum_duration']:
        raise RuleError(f'Sleep for {rule["minimum_duration"]}–{rule["maximum_duration"]} ticks')
    return ticks


def sleep(at):
    sleep_duration(at.command, at.config['action_rules']['sleep'])
    return Result({'energy': at.actor['energy']}, audience=[])


def look(at):
    return Result({'x': at.actor['x'], 'y': at.actor['y']}, audience=[])


ACTIONS = [Action('consume', consume), Action('sleep', sleep, duration=sleep_duration), Action('look', look)]
