"""A small, honest example agent: it lives only on what its body senses.

    python example_agent.py --url http://localhost:7860 --code <join code> --name Ada
    python example_agent.py --url http://localhost:7860 --token <saved token>

It drinks, eats, keeps warm, sleeps at night, greets the people it meets and
otherwise wanders. It remembers the land it has seen and walks around water. Replace `decide` with your own brain: a rule system, a
planner, or a language model reading `view` and returning one command.
"""
import argparse
import random
import time
from collections import deque
from commons_client import Commons, CommonsError


def food_names(view):
    """Edible resources, read from the world's own rules (dried food included)."""
    return [name for name, rule in view['config']['resources'].items() if rule.get('need') == 'food']


def nearest(me, spots):
    return min(spots, key=lambda s: abs(s['x'] - me['x']) + abs(s['y'] - me['y']), default=None)


STEPS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


def remember(view, memory):
    """Keep every cell of land or water you have seen; the view shows only what is in sight now.
    Cells where you see someone standing are blocked for now (one body per cell)."""
    memory['people'] = {(a['x'], a['y']) for a in Commons.others(view).values() if 'x' in a}
    seen = view['terrain']
    known = memory.setdefault('map', [row[:] for row in seen])
    for y, row in enumerate(seen):
        for x, cell in enumerate(row):
            if cell != 'unknown':
                known[y][x] = cell


def walkable(memory, x, y):
    """Inside the map, not water and nobody standing there (cells never seen are worth a try)."""
    known = memory['map']
    return (0 <= y < len(known) and 0 <= x < len(known[0]) and known[y][x] != 'water'
            and (x, y) not in memory.get('people', ()))


def towards(me, spot, memory):
    """The first step of the shortest known way to stand next to `spot`, around water."""
    start = (me['x'], me['y'])
    goal = lambda c: abs(c[0] - spot['x']) + abs(c[1] - spot['y']) <= 1
    first = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if goal(cell) and cell != start:
            while first[cell] != start:                   # walk back to the step taken from here
                cell = first[cell]
            return {'type': 'move', 'dx': cell[0] - start[0], 'dy': cell[1] - start[1]}
        for dx, dy in STEPS:
            nxt = (cell[0] + dx, cell[1] + dy)
            if nxt not in first and walkable(memory, *nxt):
                first[nxt] = cell
                queue.append(nxt)
    return None                                           # no known way there


def fetch(me, view, resources, memory):
    """Gather the nearest of these resources, or walk towards it. None if none is in sight."""
    spot = nearest(me, [d for d in view['deposits'] if d['resource'] in resources and d['amount'] > 0])
    if spot is None:
        return None
    if abs(spot['x'] - me['x']) + abs(spot['y'] - me['y']) <= 1:
        return {'type': 'gather', 'resource': spot['resource'], 'amount': min(2, spot['amount']),
                'x': spot['x'], 'y': spot['y']}
    return towards(me, spot, memory)


def wander(me, memory):
    """Keep heading the same way while the land allows, turning at water and edges."""
    heading = memory.get('heading')
    options = [step for step in STEPS if walkable(memory, me['x'] + step[0], me['y'] + step[1])]
    if not options:
        return {'type': 'say', 'text': 'Hmm.', 'volume': 'whisper'}   # boxed in: wait a moment
    if heading not in options or random.random() < 0.15:
        heading = memory['heading'] = random.choice(options)
    return {'type': 'move', 'dx': heading[0], 'dy': heading[1]}


def decide(view, memory):
    me = Commons.me(view)
    remember(view, memory)
    inv = me['inventory']
    foods = food_names(view)
    roam = wander(me, memory)
    for face in Commons.others(view):                     # say hello once to each new face
        if face not in memory['greeted']:
            memory['greeted'].add(face)
            return {'type': 'say', 'text': f"Hello! I'm {me['name']}.", 'volume': 'speak'}
    if me['water'] < 60:
        if inv.get('water'):
            return {'type': 'consume', 'resource': 'water', 'amount': 1}
        return fetch(me, view, ['water'], memory) or roam
    if me['food'] < 60:
        edible = next((f for f in foods if inv.get(f)), None)
        if edible:
            return {'type': 'consume', 'resource': edible, 'amount': 1}
        return fetch(me, view, ['berries', 'fish'], memory) or roam
    if me['warmth'] < 55:
        if inv.get('wood'):
            return {'type': 'fire', 'amount': 1}
        return fetch(me, view, ['wood'], memory) or roam
    if view['weather']['night'] and me['energy'] < 70:
        return {'type': 'sleep', 'ticks': 256}
    if inv.get('water', 0) < 2:
        return fetch(me, view, ['water'], memory) or roam
    if sum(inv.get(f, 0) for f in foods) < 3:
        return fetch(me, view, ['berries', 'fish'], memory) or roam
    return roam


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--url', default='http://localhost:7860')
    p.add_argument('--token', help='an agent credential you already have')
    p.add_argument('--code', help='the join code, to join as a new person')
    p.add_argument('--name', default='Example')
    args = p.parse_args()
    world = Commons(args.url, token=args.token)
    if not world.token:
        world.join(args.code, args.name)
        print('Joined. Your agent credential (keep it to come back):', world.token)
    memory = {'greeted': set()}
    while True:
        view = world.look()
        me = Commons.me(view)
        if not me['alive']:
            print('Your person has died:', me.get('cause_of_death'))
            return
        for event in world.events():
            if event['type'] == 'sound.heard':
                print('heard:', event['data'].get('text'))
        if me.get('busy'):
            time.sleep(0.5)
            continue
        command = decide(view, memory)
        try:
            world.act(command)
        except CommonsError as refused:                  # e.g. someone stands in the way
            print('refused:', command['type'], '-', refused.message)
            memory.pop('heading', None)                  # try another direction next time
        time.sleep(0.3)


if __name__ == '__main__':
    main()
