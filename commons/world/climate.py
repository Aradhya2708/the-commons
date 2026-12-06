"""Temperature: day and night, the season, plus the warmth of huts and fires at a spot.

Fires burn one unit of fuel per tick and do not spread. A burning fire also
lights its surroundings at night (senses/perception.py).
"""
from . import seasons
from .terrain import distance


def update_weather(state):
    rules = state['config']['survival']
    day = state['config']['time']['ticks_per_day']
    night = state['tick'] % day >= day // 2
    base = rules['night_temperature'] if night else rules['day_temperature']
    state['weather'] = {'night': night, 'temperature': base + seasons.effect(state, 'temperature', 0)}
    season = seasons.current(state)
    if season:
        state['weather']['season'] = season['name']


def lit(state, spot):
    """Is this cell lit by a burning fire (config perception.darkness.fire_light_radius)?"""
    reach = state['config']['perception'].get('darkness', {}).get('fire_light_radius', 0)
    return any(f['fuel'] > 0 and distance(spot, f) <= reach for f in state['fires'].values())


def temperature_at(state, spot):
    """Ambient temperature plus completed shelter on this cell plus nearby burning fires."""
    rules = state['config']['survival']
    warmth = state['weather']['temperature']
    for s in state['structures'].values():
        if s['complete'] and distance(spot, s) == 0:
            warmth += state['config']['buildings'][s['kind']]['warmth']
    for fire in state['fires'].values():
        if fire['fuel'] > 0 and distance(spot, fire) <= rules['fire_radius']:
            warmth += rules['fire_warmth']
    return warmth


def burn_fires(state):
    for fire in state['fires'].values():
        fire['fuel'] = max(0, fire['fuel'] - 1)
