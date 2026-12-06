"""Walking one orthogonal step. Carried infants travel with their carrier."""
from ..rules import RuleError
from ..state import occupied
from ..world.terrain import walkable
from .base import Action, Result


def move(at):
    dx, dy = at.command.get('dx'), at.command.get('dy')
    if type(dx) is not int or type(dy) is not int or abs(dx) + abs(dy) != 1:
        raise RuleError('Move exactly one orthogonal cell')
    if at.actor.get('carried_by'):
        raise RuleError('You are being carried')
    x, y = at.actor['x'] + dx, at.actor['y'] + dy
    if not walkable(at.state, x, y):
        raise RuleError('Destination is outside land or in water')
    if occupied(at.state, x, y):
        raise RuleError('Another agent occupies this cell')
    at.actor.update(x=x, y=y)
    for other in at.state['agents'].values():
        if other.get('carried_by') == at.actor['id']:
            other.update(x=x, y=y)
    return Result({'x': x, 'y': y})


ACTIONS = [Action('move', move)]
