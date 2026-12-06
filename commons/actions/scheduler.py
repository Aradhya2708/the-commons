"""Timed actions: starting them, and resolving them when they finish.

- An agent holds at most one action and may start at most one per tick.
- A duration-D action started in tick T finishes at the boundary into T+D. Its
  effects happen only then, and only if it succeeds.
- Actions finishing at the same boundary resolve in a random order that is fixed
  for that tick, so a faster network connection gives no advantage.
- Joint actions (intimacy, group hunts) are resolved by whichever participant
  finishes first. It writes the shared result into its partners' tasks as
  `settled`, and they then complete with that result.

Outcomes: succeeded / failed (attempt made, no effect, practice gained) /
interrupted (conditions changed; time lost, nothing learned).
"""
from copy import deepcopy
from uuid import uuid4
from .. import chance
from ..body import age, skills, tools
from ..events import Event
from ..rules import Failed, RuleError
from ..senses.perception import witnesses
from ..state import agent as agent_by_id
from .base import Attempt
from .registry import ACTIONS


def _trial_copy(state):
    # Actions read the map and rules but never modify them. Copy only mutable
    # simulation state while preserving the same transaction and rollback rules.
    return deepcopy(state, {id(state[key]): state[key] for key in ('config', 'terrain')})


def submit(state, identity, command):
    kind = command.get('type')
    if kind not in ACTIONS or kind not in state['config']['action_rules']:
        raise RuleError('Unknown physical action')
    rule = state['config']['action_rules'][kind]
    actor = agent_by_id(state, identity)
    _available(state, actor)
    if age.years(state, actor) < rule.get('minimum_age', 0):
        raise RuleError(f'Too young: {kind} needs age {rule["minimum_age"]}')
    task = {'id': uuid4().hex, 'actor': identity, 'participants': [identity], 'command': deepcopy(command),
            'started_tick': state['tick']}
    # Dry run on a discarded copy: validates with the real rules, reserves nothing,
    # consumes no randomness that matters, and cannot train skills.
    trial = _trial_copy(state)
    ACTIONS[kind].perform(Attempt(trial, trial['agents'][identity], command, task, validating=True))
    spec = ACTIONS[kind]
    duration = spec.duration(command, rule) if spec.duration else rule['duration']
    if skill := rule.get('skill'):
        duration = tools.duration(state, actor, skill, duration)
    task['finishes_tick'] = state['tick'] + duration
    state['tasks'][task['id']] = task
    actor['busy'] = task['id']
    actor['last_action_tick'] = state['tick']
    return deepcopy(task)


def finish_due(state):
    due = [t for t in state['tasks'].values() if t['finishes_tick'] <= state['tick']]
    due.sort(key=lambda t: chance.sample(state, 'order', state['tick'], t['id']))
    events = []
    for task in due:
        if task['id'] in state['tasks']:          # another action may have ended it (e.g. woken)
            events.extend(_finish(state, state['tasks'][task['id']]))
    return events


def _available(state, actor):
    if not actor['alive']:
        raise RuleError('This agent is dead')
    if actor['busy'] is not None:
        raise RuleError('Agent is already performing an action')
    if actor['last_action_tick'] == state['tick']:
        raise RuleError('At most one action may start per tick')


def _finish(state, task):
    actor_id, kind = task['actor'], task['command']['type']
    skill = state['config']['action_rules'][kind].get('skill')
    outcome = {'action_id': task['id'], 'type': kind, 'started_tick': task['started_tick'],
               'finished_tick': state['tick']}
    audience = list(task['participants'])
    events = []
    practice = None                                  # None, True (success) or False (failure)
    actor = state['agents'][actor_id]
    if not actor['alive']:
        outcome.update(status='interrupted', reason='The actor died before completion')
    elif task.get('settled'):
        outcome.update(status='succeeded', result=task['settled'])
        practice = True if skill else None
    else:
        seen_by = witnesses(state, {'x': actor['x'], 'y': actor['y']})
        gap = skills.teacher_gap(state, actor, skill) if skill else 0
        candidate = _trial_copy(state)
        try:
            result = ACTIONS[kind].perform(Attempt(candidate, candidate['agents'][actor_id], task['command'],
                                                   candidate['tasks'][task['id']], validating=False))
            check = skills.check(state, actor, skill, task['id']) if skill else {'success': True}
            if check['success']:
                state.clear()
                state.update(candidate)
                outcome.update(status='succeeded', result=result.data)
                audience = list(dict.fromkeys((result.audience if result.audience is not None else seen_by)
                                              + task['participants'] + result.notify))
            else:
                outcome.update(status='failed', reason='Skill check failed; no physical effects')
            practice = check['success'] if skill else None
        except Failed as failure:
            outcome.update(status='failed', reason=str(failure))
            practice = False if skill else None
        except RuleError as error:
            outcome.update(status='interrupted', reason=str(error))
        if practice is not None:
            events.append(_practice(state, actor_id, skill, practice, task['id'], gap))
    if practice is not None and task.get('settled'):
        events.append(_practice(state, actor_id, skill, True, task['id'], 0))
    for identity in task['participants']:
        if identity in state['agents'] and state['agents'][identity]['busy'] == task['id']:
            state['agents'][identity]['busy'] = None
    state['tasks'].pop(task['id'], None)
    events.append(Event('action.completed', actor_id, outcome, audience))
    return events


def _practice(state, actor_id, skill, success, attempt, gap):
    actor = state['agents'][actor_id]
    learned = skills.learn(state, actor, skill, success, gap)
    broken = tools.wear(state, actor, skill, attempt)
    data = {'skill': skill, 'success': success, 'action_id': attempt, **learned}
    if broken:
        data['broken_tool'] = broken
    return Event('skill.practice', actor_id, data, [actor_id])
