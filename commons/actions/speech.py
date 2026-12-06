"""Speaking aloud and writing on wood. Words carry no built-in meaning.

Speech: `volume` is whisper, speak (default) or shout, with ranges from config
`speech`. Shouting costs energy. An utterance becomes a sound at the boundary
when it completes; who hears it is decided then (perception.py), and it is gone
the next tick. Listeners get a hearing percept (senses/observation.py: heard).
The speaker is never told who heard.

Writing costs wood and leaves a permanent writing on the cell. Anyone next to
it can read it (one action). It does not record who wrote it.
"""
from uuid import uuid4
from .. import goods
from ..rules import RuleError
from ..senses import perception
from ..world.terrain import distance
from .base import Action, Result

MAX_TEXT = 4000


def _text(at):
    text = at.command.get('text')
    if not isinstance(text, str) or not 1 <= len(text) <= MAX_TEXT:
        raise RuleError(f'Text must contain 1–{MAX_TEXT} characters')
    return text


def say(at):
    text = _text(at)
    volume = at.command.get('volume', 'speak')
    if volume not in at.config['speech']:
        raise RuleError('Volume must be whisper, speak or shout')
    if volume == 'shout':
        at.actor['energy'] = max(0, at.actor['energy'] - at.config['energy']['shout_cost'])
    reach = at.config['speech'][volume]
    listeners = [b['id'] for b in at.state['agents'].values()
                 if b['id'] != at.actor['id'] and perception.detects(at.state, b, at.actor, 'hearing', reach)]
    at.state.setdefault('sounds', []).append({
        'id': uuid4().hex, 'kind': 'speech', 'volume': volume, 'tick': at.state['tick'],
        'x': at.actor['x'], 'y': at.actor['y'], 'source': at.actor['id'], 'text': text, 'listeners': listeners})
    return Result({'text': text, 'volume': volume, 'x': at.actor['x'], 'y': at.actor['y']}, audience=[])


def write(at):
    text = _text(at)
    goods.debit(at.actor['inventory'], at.config['writing_materials'])
    note = {'id': uuid4().hex, 'x': at.actor['x'], 'y': at.actor['y'], 'text': text,
            'author': at.actor['id'], 'tick': at.state['tick']}
    at.state['writings'][note['id']] = note
    return Result(dict(note), audience=[])


def read(at):
    note = at.state['writings'].get(at.command.get('writing'))
    if not note or distance(at.actor, note) > 1:
        raise RuleError('Writing must be on your cell or adjacent')
    return Result({k: v for k, v in note.items() if k != 'author'}, audience=[])


ACTIONS = [Action('say', say), Action('write', write), Action('read', read)]
