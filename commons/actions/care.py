"""Tending a body: dressing a wound, nursing someone through a fever.

- tend   {"target": face} for someone on your cell or adjacent, or no target to
         tend yourself (at `wounds.self_tending` of the effect). Uses up
         `wounds.tend_materials` (e.g. fiber for a dressing). A wound is reduced by
         `wounds.tend_amount` and stops bleeding and festering for
         `wounds.tend_days` (body/wounds.py). A fever is shortened by
         `illness.tending_shortens_days` (body/illness.py).

Tending has costs and no built-in reward: the time, the materials, and standing
next to someone who may be contagious. Whether to do it is the agent's choice.
"""
from .. import goods
from ..body import illness
from ..rules import RuleError
from .base import Action, Result


def tend(at):
    target = at.other('target') if 'target' in at.command else at.actor
    wound_rule = at.config.get('wounds')
    fever_rule = at.config.get('illness') or {}
    wounded = bool(target.get('wound')) and wound_rule
    feverish = illness.sick(at.state, target) and fever_rule.get('tending_shortens_days')
    if not wounded and not feverish:
        raise RuleError('There is nothing to tend')
    share = wound_rule.get('self_tending', 0.5) if target is at.actor and wound_rule else 1.0
    day = at.config['time']['ticks_per_day']
    effects = {'target': target['id']}
    if wounded:
        goods.debit(at.actor['inventory'], wound_rule['tend_materials'])
        target['wound'] = max(0, target['wound'] - wound_rule['tend_amount'] * share)
        if not target['wound']:
            target.pop('wound')
        target['tended_until'] = max(target.get('tended_until', 0), at.state['tick'] + round(wound_rule['tend_days'] * day))
        effects['wound'] = target.get('wound', 0)
    if feverish:
        target['fever_until'] = max(at.state['tick'] + 1,
                                    target['fever_until'] - round(fever_rule['tending_shortens_days'] * share * day))
        effects['fever_shortened'] = True
    notify = [] if target is at.actor else [target['id']]
    return Result(effects, notify=notify)


ACTIONS = [Action('tend', tend)]
