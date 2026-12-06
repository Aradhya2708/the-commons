"""Outcomes every rule module can produce, and small argument checks.

There are exactly three ways an attempt can end badly, and they are deliberately
distinct, because they cost the agent different things:

- RuleError: physics does not allow this right now. At submission it is rejected
  with no cost. At completion it means conditions changed (the prey moved, the
  partner left) and the action is *interrupted*: time is lost, nothing is learned.
- Failed: the attempt was possible and was made, but did not succeed (a missed
  swing, a resisted grab). Time is spent, the skill is practised, no effects occur.
- A failed skill check is the scheduler's version of Failed.
"""


class RuleError(Exception):
    """The physical world does not permit this action now."""


class Failed(Exception):
    """A real attempt that did not succeed. Time is spent and practice is gained."""


def positive_int(value, field='amount'):
    if type(value) is not int or value <= 0:
        raise RuleError(f'{field} must be a positive integer')
    return value
