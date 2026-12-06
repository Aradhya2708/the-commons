"""How old a body is and which stage of life it is in.

Age is derived from `born_tick`, so it advances with simulated time without any
per-tick bookkeeping. A year is `time.days_per_year` simulated days.
"""


def ticks_per_year(config):
    return config['time']['ticks_per_day'] * config['time']['days_per_year']


def years(state, agent):
    return (state['tick'] - agent['born_tick']) / ticks_per_year(state['config'])


def stage(state, agent):
    """'infant' (cannot walk, does not take up a tile), 'child', or 'adult'."""
    age = years(state, agent)
    life = state['config']['life']
    if age < life['infant_until']:
        return 'infant'
    if age < life['adult_age']:
        return 'child'
    return 'adult'


def is_infant(state, agent):
    return stage(state, agent) == 'infant'


def is_adult(state, agent):
    return stage(state, agent) == 'adult'
