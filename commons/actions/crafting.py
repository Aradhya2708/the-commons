"""Making tools from materials (recipes in config `tools`; effects in body/tools.py).

A successful craft turns the recipe into one tool. A failed craft (skill check)
wastes the time but not the materials.
"""
from .. import goods
from ..body import carrying
from ..rules import RuleError
from .base import Action, Result


def craft(at):
    tool = at.command.get('tool')
    recipe = at.config['tools'].get(tool)
    if not recipe:
        raise RuleError('Unknown tool')
    for skill, level in recipe.get('minimum_skills', {}).items():
        if at.actor['skills'][skill] < level:
            raise RuleError(f'{tool} requires {skill} skill {level:g}')
    goods.debit(at.actor['inventory'], recipe['materials'])
    carrying.receive(at.state, at.actor, {tool: 1})
    return Result({'tool': tool})


ACTIONS = [Action('craft', craft)]
