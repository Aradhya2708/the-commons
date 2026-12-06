"""The shape every action module follows.

An action is a function `perform(attempt) -> Result`, registered with an `Action`.
It runs twice:

1. At submission, on a throwaway copy of the world (`attempt.validating` is True),
   to reject impossible requests immediately and for free.
2. At completion, on a candidate copy. If it returns normally and the skill check
   (if any) passes, the copy becomes the world. If it raises RuleError the action
   was interrupted; if it raises Failed, the attempt was made and failed.

So `perform` simply checks conditions with RuleError and then mutates
`attempt.state`. It never needs to undo anything.

Timing (duration), the skill used, and the minimum age come from
config action_rules, not from code.
"""
from dataclasses import dataclass, field
from typing import Callable, Optional
from ..rules import RuleError
from ..state import body
from ..world.terrain import distance


@dataclass
class Attempt:
    state: dict
    actor: dict
    command: dict
    task: dict
    validating: bool

    @property
    def config(self):
        return self.state['config']

    def other(self, key, reach=1, alive=True):
        """The agent named (by face) in command[key], checked to be within reach."""
        handle = self.command.get(key)
        if not isinstance(handle, str):
            raise RuleError(f'Name the other agent by face in "{key}"')
        try:
            target = body(self.state, handle)
        except RuleError:
            raise RuleError('That person is unavailable here') from None
        if target['id'] == self.actor['id']:
            raise RuleError('Choose another agent')
        if (alive and not target['alive']) or distance(self.actor, target) > reach:
            raise RuleError('That person is unavailable here')
        return target


@dataclass
class Result:
    data: dict
    audience: Optional[list] = None     # None: everyone who saw the actor at the start
    notify: list = field(default_factory=list)   # always told as well (e.g. a victim)


@dataclass(frozen=True)
class Action:
    name: str
    perform: Callable[[Attempt], Result]
    # Optional: choose the duration from the command (e.g. how long to sleep).
    duration: Optional[Callable[[dict, dict], int]] = None


def other_tasks(attempt, kind):
    """Active tasks of `kind` belonging to agents other than the actor."""
    return [t for t in attempt.state['tasks'].values()
            if t['actor'] != attempt.actor['id'] and t['command'].get('type') == kind]
