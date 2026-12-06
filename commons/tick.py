"""One tick of the world: the order in which physics happens.

Read this file to know what the engine does each tick. Every step is one call
into the module that owns it.
"""
from . import goods
from .actions import scheduler
from .body import illness, lifecycle, needs, wounds
from .events import Event
from .senses import observation, perception
from .world import climate, ecology, wildlife


def advance(state):
    """Move the world from tick T to T+1 and return everything that happened."""
    state['tick'] += 1
    state['sounds'] = [s for s in state.get('sounds', [])   # last tick's sounds have faded;
                       if s['tick'] >= state['tick']]       # a voice sent for this tick (god.py) has not

    events = []
    events += scheduler.finish_due(state)        # actions finishing now take effect (may make sounds)
    climate.update_weather(state)                # day or night, and the season
    ecology.regrow(state)                        # plants, fish, water renew (stock, season, tending)
    events += wildlife.advance(state)            # animals roam (tame ones stay or follow), hunt, breed
    events += needs.advance(state)               # hunger, thirst, cold, tiredness, health
    events += wounds.advance(state)              # wounds bleed, close or fester
    events += illness.advance(state)             # fever: caught from cold or from the sick
    events += lifecycle.advance(state)           # pregnancies, births, deaths of old age
    climate.burn_fires(state)
    _spoil(state)                                # perishables rot in hands, on the ground, in stores
    events += _hearing(state)                    # who heard what this tick
    events.append(Event('world.tick', None, {'tick': state['tick']}))
    return [add_witnesses(state, e) for e in events]


def _spoil(state):
    if state['tick'] % state['config']['time']['resource_interval'] != 0:
        return
    for a in state['agents'].values():
        goods.spoil(state, a['inventory'], a['id'])
    for key, pile in list(state['piles'].items()):
        goods.spoil(state, pile['goods'], key)
        if not pile['goods']:
            del state['piles'][key]
    for site in state['structures'].values():
        if site.get('goods'):
            rule = state['config']['buildings'][site['kind']]
            goods.spoil(state, site['goods'], site['id'], rule.get('spoilage', 1.0) if site['complete'] else 1.0)


def _hearing(state):
    return [Event('sound.heard', None, observation.heard(state, sound, listener), [listener])
            for sound in state['sounds'] for listener in sound['listeners']]


def add_witnesses(state, event):
    if event.seen_at is None:
        return event
    audience = list(dict.fromkeys((event.audience or []) + perception.witnesses(state, event.seen_at)))
    return event._replace(audience=audience, seen_at=None)
