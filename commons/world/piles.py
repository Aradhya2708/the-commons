"""Goods lying on the ground.

Anything can be dropped on your own cell and picked up from your cell or an
adjacent one. The dead leave everything they carried where they fell. A pile is
visible to anyone who sees its cell, contents included; there is no hiding yet.
Piles carry no owner: whose they are is for the agents to settle.
"""
from .. import goods


def key(x, y):
    return f'{x},{y}'


def at(state, x, y):
    return state['piles'].get(key(x, y))


def add(state, x, y, items):
    pile = state['piles'].setdefault(key(x, y), {'x': x, 'y': y, 'goods': {}})
    goods.credit(pile['goods'], items)
    return pile


def remove(state, x, y, items):
    pile = at(state, x, y)
    goods.debit(pile['goods'] if pile else {}, items)
    if not pile['goods']:
        del state['piles'][key(x, y)]
