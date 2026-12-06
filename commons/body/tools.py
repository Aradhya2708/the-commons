"""Tools held in an inventory and what they do.

A tool improves a skill by removing part of the remaining failure chance:
    p' = 1 - (1 - p) * (1 - boost)
so a tool helps a lot when you are bad and never makes success certain.
Only one tool per skill counts. Speed and success bonuses both influence the
choice. Each use risks breaking the selected tool (`break_chance`).
A basket adds carrying capacity just by being carried.
"""
from .. import chance, goods


def best_for(state, agent, skill):
    """(tool name, boost) for the best tool this agent carries for this skill."""
    best = (None, 0.0)
    value = 0.0
    for tool, rule in state['config']['tools'].items():
        boost = rule.get('boosts', {}).get(skill, 0)
        score = boost + rule.get('speed', {}).get(skill, 0)
        if score > value and agent['inventory'].get(tool, 0) > 0:
            best = (tool, boost)
            value = score
    return best


def duration(state, agent, skill, ticks):
    tool, _ = best_for(state, agent, skill)
    if not tool:
        return ticks
    speed = state['config']['tools'][tool].get('speed', {}).get(skill, 0)
    return max(1, ticks - int(ticks * speed))


def boosted(probability, boost):
    return 1 - (1 - probability) * (1 - boost)


def carrying_bonus(state, agent):
    return sum(rule.get('carrying_bonus', 0) for tool, rule in state['config']['tools'].items()
               if agent['inventory'].get(tool, 0) > 0)


def wear(state, agent, skill, attempt):
    """After using a skill, the tool used for it may break. Returns the broken tool or None."""
    tool, _ = best_for(state, agent, skill)
    if tool and chance.roll(state, state['config']['tools'][tool]['break_chance'], 'wear', attempt, agent['id']):
        goods.debit(agent['inventory'], {tool: 1})
        return tool
    return None
