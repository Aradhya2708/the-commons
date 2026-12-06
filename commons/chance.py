"""Reproducible randomness.

Every random outcome is a keyed hash of the world's secret random key and a
description of the event ("which roll is this?"). Consequences:
- Repeating a read never rerolls anything (same key, same answer).
- Restarting the server does not change pending outcomes.
- Agents cannot predict rolls: the key is never shown to them.
"""
import hashlib
import hmac


def sample(state, *parts):
    """A number in [0, 1) that is fixed for this world and these parts."""
    message = '|'.join(map(str, parts)).encode()
    digest = hmac.new(state['random_key'].encode(), message, hashlib.sha256).digest()
    return int.from_bytes(digest[:8], 'big') / 2**64


def roll(state, probability, *parts):
    """True with the given probability, reproducibly."""
    return sample(state, *parts) < probability


def pick(state, options, *parts):
    """One of the options, reproducibly and uniformly."""
    options = list(options)
    return options[min(len(options) - 1, int(sample(state, *parts) * len(options)))]


def count(state, expected, *parts):
    """An integer whose average is `expected` (floor plus a chance of one more)."""
    whole = int(expected)
    return whole + (1 if roll(state, expected - whole, *parts) else 0)
