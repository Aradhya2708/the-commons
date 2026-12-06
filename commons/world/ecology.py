"""Plants, fish and water renewing themselves: the commons in "The Commons".

Each resource follows one growth model (config resources.<name>.growth):

- none:      never renews (stone).
- constant:  `amount` per day returns regardless of use (rain-fed water).
- logistic:  growth per day = rate * stock * (1 - stock / capacity).
             A healthy patch regrows fast; a nearly stripped patch barely recovers;
             an empty patch stays empty unless a full neighbour reseeds it
             (chance `spread` per day).
             With `sprouting` (units per day), roots, stumps and buried seeds
             also send up new growth: `sprouting * (1 - stock / capacity)` per
             day, so a stripped patch comes back by itself, slowly (wood: a
             cut-over grove grows back in about two years).

Over-harvesting therefore costs the future, and restraint pays only if others
also restrain.

Living (logistic) growth and reseeding are multiplied by the season's `growth`
(seasons.py), and a patch someone has tended grows `farming.tended_growth`
times faster until its `tended_until` tick (actions/husbandry.py).

Like every rate in the config, these are per simulated day, applied in steps of
`time.resource_interval` ticks. Fractional growth accumulates in each deposit's
`growth` field, so slow rates still produce whole units eventually.
"""
from .. import chance
from . import seasons


def regrow(state):
    if state['tick'] % state['config']['time']['resource_interval'] != 0:
        return
    rules = state['config']['resources']
    step = state['config']['time']['resource_interval'] / state['config']['time']['ticks_per_day']
    season = seasons.effect(state, 'growth', 1.0)
    tended = state['config'].get('farming', {}).get('tended_growth', 1.0)
    stock = {(d['x'], d['y'], d['resource']): d for d in state['deposits']}
    for d in state['deposits']:
        rule = rules[d['resource']]
        growth = rule['growth']
        if growth['model'] == 'constant':
            _grow(d, growth['amount'] * step, rule['capacity'])
        elif growth['model'] == 'logistic':
            sprouting = growth.get('sprouting', 0) * season * (1 - d['amount'] / rule['capacity']) * step
            if d['amount'] == 0:
                _reseed(state, d, stock, growth.get('spread', 0) * step * season, rule['capacity'])
                if d['amount'] == 0:
                    _grow(d, sprouting, rule['capacity'])
                continue
            rate = growth['rate'] * season * (tended if state['tick'] < d.get('tended_until', 0) else 1.0)
            _grow(d, rate * d['amount'] * (1 - d['amount'] / rule['capacity']) * step + sprouting, rule['capacity'])


def _grow(deposit, amount, capacity):
    """Add fractional growth; whole units appear once enough has accumulated."""
    deposit['growth'] = deposit.get('growth', 0.0) + amount
    whole = int(deposit['growth'])
    deposit['amount'] = min(capacity, deposit['amount'] + whole)
    deposit['growth'] -= whole


def _reseed(state, deposit, stock, spread, capacity):
    for x, y in ((deposit['x'] + 1, deposit['y']), (deposit['x'] - 1, deposit['y']),
                 (deposit['x'], deposit['y'] + 1), (deposit['x'], deposit['y'] - 1)):
        neighbour = stock.get((x, y, deposit['resource']))
        if neighbour and neighbour['amount'] >= capacity / 2:
            if chance.roll(state, spread, 'reseed', state['tick'], deposit['x'], deposit['y'], deposit['resource']):
                deposit['amount'] = 1
            return
