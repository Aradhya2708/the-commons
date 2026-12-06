"""The seasons of the year.

Config `seasons` (optional) is a list of seasons in calendar order, each

    {"name": "winter", "days": 3, "temperature": -10, "growth": 0.0, "breeding": 0.0}

whose `days` add up to `time.days_per_year`. While a season lasts:

    temperature  degrees added to the day and night temperature (climate.py)
    growth       multiplies the regrowth of living resources (ecology.py)
    breeding     multiplies the birth rate of animals (wildlife.py)

A lean season makes the future matter: what is not stored before winter is not
there during it. A world without `seasons` has every day of the year alike.
"""


def current(state):
    """The season of the current tick, or None in a world without seasons."""
    seasons = state['config'].get('seasons')
    if not seasons:
        return None
    time = state['config']['time']
    day = (state['tick'] // time['ticks_per_day']) % time['days_per_year']
    for season in seasons:
        if day < season['days']:
            return season
        day -= season['days']
    return seasons[-1]


def effect(state, key, default):
    """The current season's value for `key` (temperature, growth, breeding)."""
    season = current(state)
    return season.get(key, default) if season else default
