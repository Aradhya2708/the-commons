"""Bodily needs changing every tick, and health in response.

All rates in config are per simulated day and applied a tick at a time.

    food, water   fall steadily, in proportion to body size (an infant needs about a
                  fifth of an adult's: condition.growth); faster while pregnant
                  (pregnancy_need_multiplier)
    warmth        falls below comfort temperature, recovers at or above it
                  (temperature from climate.py; a carried infant also gets body heat)
    energy        falls while awake, recovers while asleep
    health        each of food, water, warmth at zero costs damage_per_day;
                  otherwise it heals. Zero health is death.

Energy never kills directly: tiredness limits capability (condition.py). Only
food, water and warmth are lethal.

There is deliberately no need for company, intimacy or parenthood. Whether an
agent values those is up to its player's brain, not the body.
"""
from ..events import Event
from ..state import asleep, living
from ..world.climate import temperature_at
from . import condition, lifecycle

CARRIED_BODY_HEAT = 8           # degrees a carried infant gains from the carrier
LETHAL_NEEDS = {'food': 'starvation', 'water': 'thirst', 'warmth': 'cold'}


def advance(state):
    day = state['config']['time']['ticks_per_day']
    rules = state['config']['survival']
    events = []
    alive = living(state)
    for a in alive:
        multiplier = condition.growth(state, a)                      # smaller bodies need less
        if a.get('pregnancy'):
            multiplier *= state['config']['life']['pregnancy_need_multiplier']
        for need in ('food', 'water'):
            a[need] = max(0, a[need] - multiplier * rules[need + '_decay_per_day'] / day)
        _warmth(state, a, day)
        _energy(state, a, day)
        lacking = [need for need in LETHAL_NEEDS if a[need] == 0]
        delta = -len(lacking) * rules['damage_per_day'] if lacking else rules['healing_per_day']
        a['health'] = max(0, min(100, a['health'] + delta / day))
        events.append(Event('survival', a['id'], {key: a[key] for key in
                            ('food', 'water', 'warmth', 'energy', 'health', 'alive')} | {'agent': a['id']}, [a['id']]))
        if a['health'] == 0:
            events.append(lifecycle.die(state, a, LETHAL_NEEDS[lacking[0]] if lacking else 'exhaustion'))
    return events


def _warmth(state, a, day):
    rules = state['config']['survival']
    carrier = state['agents'].get(a.get('carried_by'))
    temperature = temperature_at(state, a) + (CARRIED_BODY_HEAT if carrier and carrier['alive'] else 0)
    comfort = rules['comfort_temperature']
    if temperature >= comfort:
        change = rules['warmth_recovery_per_day']
    else:
        change = -rules['cold_decay_per_day'] * min(1, (comfort - temperature) / comfort)
    a['warmth'] = max(0, min(100, a['warmth'] + change / day))


def _energy(state, a, day):
    rules = state['config']['energy']
    change = rules['sleep_recovery_per_day'] if asleep(state, a) else -rules['decay_per_day']
    a['energy'] = max(0, min(100, a['energy'] + change / day))

