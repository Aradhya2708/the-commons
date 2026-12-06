"""Skill levels, success chances, and learning by practice.

    base chance   = minimum_success + (maximum_success - minimum_success) * level / 100
    success       = base chance * capability (condition.py), then improved by the best tool
    gain          = learning_rate * (1 - level / maximum_level) * learning factor * teaching

Every skill has a ceiling (`maximum_level`), and `maximum_success` is below 1, so no
one is ever certain to succeed. Learning slows near the ceiling and with poor
health (condition.learning).

Teaching needs no protocol. Practising next to someone more skilled who is doing
the same kind of work right now speeds learning:
    teaching = 1 + teaching.bonus * (their level - your level) / 100
"""
from .. import chance
from ..state import task_of
from ..world.terrain import distance
from . import condition, tools


def ceiling(state, skill):
    return state['config']['skills'][skill].get('maximum_level', 100)


def base(state, agent, skill):
    rule = state['config']['skills'][skill]
    return rule['minimum_success'] + (rule['maximum_success'] - rule['minimum_success']) * agent['skills'][skill] / 100


def probability(state, agent, skill):
    _, boost = tools.best_for(state, agent, skill)
    return tools.boosted(base(state, agent, skill) * condition.capability(state, agent, skill), boost)


def check(state, agent, skill, attempt):
    p = probability(state, agent, skill)
    return {'skill': skill, 'probability': p, 'success': chance.roll(state, p, 'action', attempt, agent['id'], skill)}


def teacher_gap(state, agent, skill):
    """How far ahead the best adjacent agent is who is practising the same skill now."""
    rules = state['config']['action_rules']
    best = 0.0
    for other in state['agents'].values():
        if other['id'] == agent['id'] or not other['alive'] or distance(agent, other) > 1:
            continue
        task = task_of(state, other)
        if task and rules[task['command']['type']].get('skill') == skill:
            best = max(best, other['skills'][skill] - agent['skills'][skill])
    return best


def learn(state, agent, skill, success, gap=0.0):
    rule = state['config']['skills'][skill]
    before = agent['skills'][skill]
    cap = ceiling(state, skill)
    rate = rule['success_learning'] if success else rule['failure_learning']
    factor = condition.learning(state, agent)
    teaching = 1 + state['config']['teaching']['bonus'] * max(0.0, gap) / 100
    after = min(cap, before + rate * max(0.0, 1 - before / cap) * factor * teaching)
    agent['skills'][skill] = after
    return {'skill': skill, 'before': before, 'after': after,
            'health_factor': max(0, min(100, agent['health'])) / 100, 'learning_factor': factor, 'teaching': teaching}
