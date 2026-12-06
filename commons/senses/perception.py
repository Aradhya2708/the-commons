"""Seeing and hearing: probabilistic, skill-based, and stable within a tick.

Vision radius = minimum_radius + (maximum_radius - minimum_radius) * perception / 100.
Up close, perception is perfect: an awake agent always notices everything within
`clear_radius` (default 2) cells, its own cell included. Further out, within
range, a cell is noticed with chance
    perception success chance * (1 - distance_penalty * (distance - clear) / (range - clear))
Hearing works the same way within the range of the speaker's volume
(speech.whisper / speak / shout).

Darkness (config perception.darkness, optional): at night, vision reaches only
`night_vision` of its daytime radius (never less than the adjacent cells), except that a cell lit by a burning fire
(within `fire_light_radius` of it) can be seen from the full daytime radius.
Hearing is unaffected. So by night a fire shows you, and what happens away from
fires goes largely unseen.

Sleepers see nothing beyond their own cell and hear at `sleeping_hearing` of
the usual chance. A missed detection means no information, never a false report.
Each roll is fixed for (viewer, sense, cell, tick), so re-reading never rerolls.
"""
from .. import chance
from ..body import skills
from ..state import asleep
from ..world.climate import lit
from ..world.terrain import distance


def radius(state, viewer):
    """How far this agent can see by day (and at most, by night, into lit cells)."""
    rule = state['config']['perception']
    return int(rule['minimum_radius'] + (rule['maximum_radius'] - rule['minimum_radius'])
               * viewer['skills']['perception'] / 100)


def dark_radius(state, viewer):
    """How far this agent can see into unlit cells now (equal to radius() by day)."""
    darkness = state['config']['perception'].get('darkness')
    full = radius(state, viewer)
    if not darkness or not state['weather'].get('night'):
        return full
    return max(1, int(full * darkness['night_vision']))      # by night you still see your neighbours


def detects(state, viewer, target, medium='vision', reach=None):
    """Does `viewer` perceive the cell of `target` ({x, y}) this tick?"""
    if not viewer['alive']:
        return False
    d = distance(viewer, target)
    if d == 0:
        return True
    sleeping = asleep(state, viewer)
    if medium == 'vision':
        if sleeping:
            return False
        limit = radius(state, viewer)
        if d > dark_radius(state, viewer) and not lit(state, target):
            return False
    else:
        limit = reach if reach is not None else state['config']['speech']['speak']
    if d > limit:
        return False
    clear = state['config']['perception'].get('clear_radius', 2)
    if d <= clear and not sleeping:
        return True
    p = skills.probability(state, viewer, 'perception')
    p *= 1 - state['config']['perception']['distance_penalty'] * max(0, d - clear) / max(1, limit - clear)
    if medium == 'hearing' and sleeping:
        p *= state['config']['perception']['sleeping_hearing']
    return chance.roll(state, p, 'sense', medium, state['tick'], viewer['id'], target['x'], target['y'])


def witnesses(state, spot):
    """Internal ids of everyone who sees this cell now."""
    return [a['id'] for a in state['agents'].values() if detects(state, a, spot)]
