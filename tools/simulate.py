"""Balance simulation: scripted bots living in the real engine, in memory.

The bots stand in for players' brains. They are deliberately simple and they
CHEAT on knowledge: they read the true world state rather than their own senses,
so the results show what the physics allows, not what perception-limited
brains would manage.

    python tools/simulate.py --days 30 --scenario baseline --out results.json
    python tools/simulate.py --compare          # all scenarios, summary table

Scenarios
    baseline    6 couples; restrained harvesting (leave half of each patch)
    greedy      same, but bots strip every patch they touch
    loners      no couples; nobody seeks a partner (no births: does the group just age?)
    crowded     20 agents, restrained (is the map's carrying capacity enough?)
    prepared    baseline, but bots prepare for winter: they dry surplus food at
                fires in summer and autumn, keep a fire burning all winter, and
                dress their own wounds (does foresight pay?)
    steward     prepared, and also sparing with wood: they warm themselves at a
                fire nearby instead of lighting their own (does sharing fires
                stretch the wood through the winters?)
"""
import argparse
import json
import sys
import time
from collections import Counter, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commons import genesis, tick  # noqa: E402
from commons.actions import scheduler  # noqa: E402
from commons.body import age, appearance, carrying, lifecycle  # noqa: E402
from commons.config import load_config  # noqa: E402
from commons.rules import RuleError  # noqa: E402
from commons.state import occupied, task_of  # noqa: E402
from commons.world.terrain import distance, walkable  # noqa: E402

FRESH = ('berries', 'fish', 'meat')
FOOD = FRESH + ('dried_berries', 'dried_fish', 'dried_meat')      # fresh first: it rots
SPAWNS = [(8, 12), (9, 12), (10, 13), (11, 13), (6, 14), (7, 14), (12, 7), (12, 8), (20, 10), (21, 10),
          (22, 11), (23, 11), (5, 5), (6, 6), (24, 8), (25, 9), (14, 4), (15, 4), (18, 18), (19, 18)]

SCENARIOS = {
    'baseline': {'agents': 12, 'couples': True, 'restraint': True},
    'greedy':   {'agents': 12, 'couples': True, 'restraint': False},
    'loners':   {'agents': 12, 'couples': False, 'restraint': True},
    'crowded':  {'agents': 20, 'couples': True, 'restraint': True},
    'prepared': {'agents': 12, 'couples': True, 'restraint': True, 'prepare': True},
    'steward':  {'agents': 12, 'couples': True, 'restraint': True, 'prepare': True, 'steward': True},
}


# ---- world setup ----------------------------------------------------------------

def make_world(config, scenario, seed_key):
    state = genesis.new_world(config)
    state['random_key'] = seed_key                 # reproducible runs
    couples = []
    for i in range(scenario['agents']):
        x, y = SPAWNS[i]
        identity = f'bot-{i}'
        body = appearance.admitted(state, identity, {'sex': 'female' if i % 2 == 0 else 'male', 'age': 20 + i % 10})
        lifecycle.make_agent(state, identity, body, x, y, name=identity)
        if scenario['couples'] and i % 2 == 1:
            couples.append((f'bot-{i - 1}', identity))
    return state, couples


# ---- movement -------------------------------------------------------------------

def step_towards(state, a, goal_cells):
    """First step of a shortest walk to any goal cell, or None (breadth-first search)."""
    goals = set(goal_cells)
    start = (a['x'], a['y'])
    if start in goals or not goals:
        return None
    seen, queue = {start: None}, deque([start])
    while queue:
        cell = queue.popleft()
        if cell in goals:
            while seen[cell] != start:
                cell = seen[cell]
            return cell[0] - start[0], cell[1] - start[1]
        for nx, ny in ((cell[0] + 1, cell[1]), (cell[0] - 1, cell[1]), (cell[0], cell[1] + 1), (cell[0], cell[1] - 1)):
            if (nx, ny) not in seen and walkable(state, nx, ny) and not occupied(state, nx, ny):
                seen[(nx, ny)] = cell
                queue.append((nx, ny))
    return None


def around(state, spots):
    """Walkable cells on or next to any of the spots."""
    cells = set()
    for x, y in spots:
        for c in ((x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if walkable(state, *c):
                cells.add(c)
    return cells


# ---- the bot brain --------------------------------------------------------------

def harvestable(state, deposit, restraint):
    cap = state['config']['resources'][deposit['resource']]['capacity']
    spare = deposit['amount'] - (cap // 2 if restraint else 0)
    return max(0, min(4, spare))


def gather_or_walk(state, a, resources, restraint):
    room = carrying.room(state, a)
    resources = [r for r in resources if state['config']['resources'][r]['weight'] <= room]   # hands full: skip
    best = None
    for d in state['deposits']:
        if d['resource'] in resources and harvestable(state, d, restraint) > 0:
            dist = distance(a, d)
            if best is None or dist < best[0]:
                best = (dist, d)
    if best is None:
        return None
    d = best[1]
    if best[0] <= 1:
        fits = int(room // state['config']['resources'][d['resource']]['weight'])
        return {'type': 'gather', 'resource': d['resource'], 'amount': min(fits, harvestable(state, d, restraint)),
                'x': d['x'], 'y': d['y']}
    nearby = [x for x in state['deposits'] if x['resource'] in resources and harvestable(state, x, restraint) > 0
              and distance(a, x) <= best[0] + 6]
    move = step_towards(state, a, around(state, [(x['x'], x['y']) for x in nearby]))
    return {'type': 'move', 'dx': move[0], 'dy': move[1]} if move else None


def hunt_or_walk(state, a):
    grazers = [g for g in state['animals'].values() if g['species'] == 'grazer']
    if not grazers:
        return None
    g = min(grazers, key=lambda g: distance(a, g))
    if distance(a, g) <= 1:
        return {'type': 'hunt', 'animal': g['id']}
    if distance(a, g) > 10:
        return None
    move = step_towards(state, a, around(state, [(g['x'], g['y'])]))
    return {'type': 'move', 'dx': move[0], 'dy': move[1]} if move else None


def my_infant(state, a):
    return next((c for c in state['agents'].values() if c['alive'] and c.get('mother') == a['id']
                 and age.is_infant(state, c)), None)


def decide(state, a, scenario, partner):
    """One decision for an idle adult or child bot."""
    inv = a['inventory']
    years = age.years(state, a)
    day_tick = state['tick'] % state['config']['time']['ticks_per_day']
    edible = next((r for r in FOOD if inv.get(r)), None)

    if age.is_infant(state, a):
        return {'type': 'consume', 'resource': edible, 'amount': 1} if edible and a['food'] < 70 else None

    # family duties come first for mothers
    baby = my_infant(state, a)
    if baby:
        if baby.get('carried_by') is None and distance(a, baby) <= 1:
            return {'type': 'carry', 'child': baby['face']}
        if min(baby['food'], baby['water']) < 70 and (a.get('lactating_until') or 0) >= state['tick'] and distance(a, baby) <= 1:
            return {'type': 'nurse', 'child': baby['face']}

    if a['water'] < 55:
        if inv.get('water'):
            return {'type': 'consume', 'resource': 'water', 'amount': 1}
        return gather_or_walk(state, a, ('water',), False)
    if a['food'] < 55:
        if edible:
            return {'type': 'consume', 'resource': edible, 'amount': 1}
        return gather_or_walk(state, a, ('berries', 'fish'), scenario['restraint']) or (years >= 12 and hunt_or_walk(state, a)) or None
    evening = day_tick >= 480
    season = state['weather'].get('season')
    prepare = scenario.get('prepare')
    fire_near = [f for f in state['fires'].values() if distance(a, f) <= state['config']['survival']['fire_radius']]
    warm_here = any(f['fuel'] > 64 for f in fire_near)
    if prepare and a.get('wound', 0) >= 30 and inv.get('fiber') and 'tend' in state['config']['action_rules']:
        return {'type': 'tend'}
    if prepare and 'preserve' in state['config']['action_rules'] and season in ('summer', 'autumn'):
        fresh = max(FRESH, key=lambda r: inv.get(r, 0))
        batch = min(inv.get(fresh, 0), state['config']['preservation']['maximum_batch'])
        if batch >= 2 and any(f['fuel'] >= batch * state['config']['preservation']['fuel_per_unit'] for f in fire_near):
            return {'type': 'preserve', 'resource': fresh, 'amount': batch}
        if batch >= 2 and not fire_near and inv.get('wood', 0) >= 2:
            return {'type': 'fire', 'amount': 2}
    if scenario.get('steward') and (evening or season == 'winter') and not warm_here:
        shared = [f for f in state['fires'].values() if f['fuel'] > 64 and 1 < distance(a, f) <= 5]
        if shared:
            f = min(shared, key=lambda f: distance(a, f))
            move = step_towards(state, a, around(state, [(f['x'], f['y'])]))
            if move:
                return {'type': 'move', 'dx': move[0], 'dy': move[1]}
    if (evening or (prepare and season == 'winter')) and not warm_here:
        if inv.get('wood', 0) >= 2:
            return {'type': 'fire', 'amount': 2}               # 256 ticks of fire
        return gather_or_walk(state, a, ('wood',), scenario['restraint'])
    if evening and a['energy'] < 80:
        if a['water'] < 80 and inv.get('water'):
            return {'type': 'consume', 'resource': 'water', 'amount': 1}
        if a['food'] < 80 and edible:
            return {'type': 'consume', 'resource': edible, 'amount': 1}
        return {'type': 'sleep', 'ticks': max(8, min(256, 1024 - day_tick))}
    if partner and partner['alive'] and distance(a, partner) > 3:          # couples choose to stay close
        move = step_towards(state, a, around(state, [(partner['x'], partner['y'])]))
        if move:
            return {'type': 'move', 'dx': move[0], 'dy': move[1]}
    stock_target = 14 if prepare and season in ('summer', 'autumn') else 4
    if sum(inv.get(r, 0) for r in FOOD) < stock_target:
        return gather_or_walk(state, a, ('berries', 'fish'), scenario['restraint']) or (years >= 12 and hunt_or_walk(state, a)) or None
    if inv.get('water', 0) < 3:
        return gather_or_walk(state, a, ('water',), False)
    if inv.get('wood', 0) < (6 if prepare and season in ('autumn', 'winter') else 3):
        return gather_or_walk(state, a, ('wood',), scenario['restraint'])
    if prepare and inv.get('fiber', 0) < 2:
        return gather_or_walk(state, a, ('fiber',), scenario['restraint'])
    return None


def coordinate_couples(state, couples, stats, last_together):
    """Bot couples value intimacy (a choice of these bots' brains, not of the engine):
    together, idle, and not in the last day, they choose it at the same time."""
    for her_id, his_id in couples:
        her, him = state['agents'][her_id], state['agents'][his_id]
        if not (her['alive'] and him['alive']) or her['busy'] or him['busy'] or distance(her, him) > 1:
            continue
        if her['last_action_tick'] == state['tick'] or him['last_action_tick'] == state['tick']:
            continue
        recent = state['tick'] - last_together.get(her_id, -10**9) < state['config']['time']['ticks_per_day']
        if not recent and not my_infant(state, her):
            last_together[her_id] = state['tick']
            try:
                scheduler.submit(state, her_id, {'type': 'intimacy', 'partner': him['face']})
                scheduler.submit(state, his_id, {'type': 'intimacy', 'partner': her['face']})
                stats['intimacy_started'] += 1
            except RuleError:
                pass


# ---- the run --------------------------------------------------------------------

def run(name, days, config, seed_key='simulation-seed'):
    scenario = SCENARIOS[name]
    state, couples = make_world(config, scenario, seed_key)
    partners = {}
    for her, him in couples:
        partners[her], partners[him] = him, her
    initial = Counter()
    for d in state['deposits']:
        initial[d['resource']] += d['amount']
    stats = Counter()
    deaths, daily, last_together = Counter(), [], {}
    ticks_per_day = config['time']['ticks_per_day']
    started = time.time()
    for _ in range(days * ticks_per_day):
        coordinate_couples(state, couples, stats, last_together)
        for a in list(state['agents'].values()):
            if not a['alive'] or a['busy'] or a['last_action_tick'] == state['tick']:
                continue
            if not a['controlled'] and a.get('mother'):
                a['controlled'] = True                 # the mother's player claims the newborn
                stats['claimed'] += 1
            command = decide(state, a, scenario, state['agents'].get(partners.get(a['id'])))
            if command:
                try:
                    scheduler.submit(state, a['id'], command)
                except RuleError as error:
                    stats['rejected'] += 1
                    stats[f"rejected {command['type']}: {error}"] += 1
        for event in tick.advance(state):
            if event.kind == 'death':
                deaths[event.data['cause']] += 1
            elif event.kind == 'birth':
                stats['births'] += 1
            elif event.kind == 'action.completed':
                stats[event.data['status']] += 1
                if event.data['type'] == 'intimacy' and event.data['status'] == 'succeeded':
                    stats['intimacy_done'] += 1
        if state['tick'] % ticks_per_day == 0:
            daily.append(snapshot(state, initial))
            d = daily[-1]
            print(f"[{name}] day {d['day']}/{days}: {d['alive']} alive ({d['children']} children), "
                  f"{round(time.time() - started)}s elapsed", file=sys.stderr, flush=True)
    return {'scenario': name, 'days': days, 'seconds': round(time.time() - started, 1),
            'stats': dict(stats), 'deaths': dict(deaths), 'daily': daily}


def snapshot(state, initial):
    alive = [a for a in state['agents'].values() if a['alive']]
    adults = [a for a in alive if age.is_adult(state, a)]
    stock = Counter()
    for d in state['deposits']:
        stock[d['resource']] += d['amount']
    mean = lambda key, group: round(sum(a[key] for a in group) / len(group), 1) if group else None
    return {
        'day': state['tick'] // state['config']['time']['ticks_per_day'],
        'season': state['weather'].get('season'),
        'dried': sum(a['inventory'].get(r, 0) for a in alive for r in FOOD if r.startswith('dried')),
        'alive': len(alive), 'adults': len(adults), 'children': len(alive) - len(adults),
        'pregnant': sum(1 for a in alive if a.get('pregnancy')),
        'food': mean('food', alive), 'water': mean('water', alive), 'warmth': mean('warmth', alive),
        'energy': mean('energy', alive), 'health': mean('health', alive),
        'gathering_skill': round(sum(a['skills']['gathering'] for a in adults) / len(adults), 1) if adults else None,
        'stock_share': {r: round(stock[r] / initial[r], 2) for r in ('berries', 'fish', 'wood', 'fiber') if initial[r]},
        'animals': dict(Counter(an['species'] for an in state['animals'].values())),
    }


def table(results):
    lines = []
    for r in results:
        last = r['daily'][-1]
        lines.append(f"\n== {r['scenario']} ({r['days']} days, {r['seconds']}s) ==")
        lines.append(f"births {r['stats'].get('births', 0)}  deaths {r['deaths'] or 0}  "
                     f"intimacy {r['stats'].get('intimacy_done', 0)}  failed {r['stats'].get('failed', 0)}  "
                     f"interrupted {r['stats'].get('interrupted', 0)}  rejected {r['stats'].get('rejected', 0)}")
        lines.append('day season alive kids preg  food water warm energy health skill dried  berries fish wood fiber  animals')
        for d in r['daily']:
            s = d['stock_share']
            lines.append(f"{d['day']:>3} {str(d.get('season') or '-'):>6} {d['alive']:>5} {d['children']:>4} {d['pregnant']:>4} "
                         f"{d['food']!s:>5} {d['water']!s:>5} {d['warmth']!s:>4} {d['energy']!s:>6} "
                         f"{d['health']!s:>6} {d['gathering_skill']!s:>5} {d.get('dried', 0)!s:>5}  {s.get('berries')!s:>7} {s.get('fish')!s:>4} "
                         f"{s.get('wood')!s:>4} {s.get('fiber')!s:>5}  {d['animals']}")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--days', type=int, default=30)
    parser.add_argument('--scenario', choices=sorted(SCENARIOS), default='baseline')
    parser.add_argument('--compare', action='store_true', help='run every scenario')
    parser.add_argument('--config', default=str(ROOT / 'config' / 'world.json'))
    parser.add_argument('--out', help='write full results as JSON here')
    args = parser.parse_args()
    config = load_config(args.config)
    names = sorted(SCENARIOS) if args.compare else [args.scenario]
    results = [run(name, args.days, config) for name in names]
    print(table(results), flush=True)
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=1))


if __name__ == '__main__':
    main()
