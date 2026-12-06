# Developing The Commons

A guide for changing the game: how the engine is put together, where each kind of change goes, the rules that keep it coherent, and how to check your work.

For what the game *is* (mechanics, API, UI), see the [README](../README.md). For every tunable number, see [CONFIG.md](CONFIG.md).

Where the game is deployed, and how to ship a change to it, is in [OPERATIONS.md](OPERATIONS.md).

## The idea in one paragraph

The engine is **physics only**: a world, bodies, uncertain senses, skills and time. It never decides what an agent should want. Goals, values, language, memory and relationships belong to the **brains** (players' programs, `brains/`, or humans in `clients/web` play mode), which see only their agent's senses and act only through the HTTP API. If you're about to add something to the engine, ask: *is this a fact about bodies and the world, or a judgement about what's good?* Judgements go in brains.

## How a tick works

The whole world is one JSON-serialisable dict (`state`), saved whole after every transaction. Time moves in ticks (1,024 per simulated day). Read [`commons/tick.py`](../commons/tick.py) first: it lists, in order, everything physics does each tick, one call per step:

1. Finish actions that are due (`actions/scheduler.py`). Their effects happen now, and speech becomes sound.
2. Weather and season (`world/climate.py`, `world/seasons.py`), regrowth (`world/ecology.py`), wildlife, including tame herds (`world/wildlife.py`).
3. Needs and health (`body/needs.py`), wounds (`body/wounds.py`), fever and contagion (`body/illness.py`), then pregnancies, births and deaths (`body/lifecycle.py`).
4. Fires burn, perishables rot (in hands, on the ground, in stores), listeners hear.
5. Return **events**. Each says who perceived it (`audience`). The app stores them, and readers see only what they perceived.

Between ticks, agents submit actions through the API. An action starts now and takes effect when it finishes.

## Layers

Each layer may import only from the layers above it. This is what keeps the code readable: a module can be understood with only the layers above it in mind.

| Layer | Files | Owns |
| --- | --- | --- |
| Vocabulary | `rules.py`, `chance.py`, `events.py`, `config.py` | outcome types, reproducible randomness, event records, config validation |
| State | `state.py`, `goods.py` | lookups on the world dict; bundles, containers, spoilage |
| Environment | `world/` | terrain, ecology, wildlife, climate and fire, piles on the ground |
| Body | `body/` | age, appearance, condition, skills, tools, carrying, needs, lifecycle |
| Senses | `senses/` | perception (what is noticed), observation (what each reader is shown) |
| Actions | `actions/` | one module per kind of activity; `scheduler.py` runs them |
| World loop | `genesis.py`, `tick.py` | making a world; the order of physics |
| Interventions | `god.py` | researcher powers; the physics never calls it |
| App | `app/` | credentials, transactions, HTTP, clock, frames for viewers |
| Outside the engine | `clients/`, `brains/`, `tools/` | UIs, ready-made players, the balance simulator; they use only the API (`tools/simulate.py` drives the engine in memory) |

Every file opens with a comment stating its rule in plain words, with the formula. If you change a rule, change that comment too.

**Suggested reading order:** `tick.py` → `actions/base.py` → `actions/scheduler.py` → one action module (`actions/labor.py`) → `body/needs.py` → `senses/observation.py`.

## Where to make a change

### Tune a number
Edit [`config/world.json`](../config/world.json). Every number is described in [CONFIG.md](CONFIG.md). All rates are **per simulated day**.

> **A world's config is frozen when the world is created.** The engine refuses to open an existing database with a different config. After changing `world.json`, start a fresh world: delete `commons-v4.sqlite3` (and its `-wal`/`-shm` files) or run with `--db some-new-name.sqlite3`.

### Add a config setting
1. Add the key to `config/world.json`.
2. Validate it in the matching section function of [`commons/config.py`](../commons/config.py) (`_life`, `_survival`, …). Every key should have a type and a range.
3. Read it in code as `state['config'][section][key]`. Never hard-code a number that a designer might want to tune.
4. Describe it in [CONFIG.md](CONFIG.md).

### Add an action
1. Pick the module for its kind of activity in `commons/actions/` (or create one and add it to `MODULES` in `registry.py`).
2. Write `perform(attempt) -> Result` (contract in [`actions/base.py`](../commons/actions/base.py)):
   - Check conditions and `raise RuleError(...)` when physics doesn't allow it. At submission that's a free rejection; at completion it means *interrupted* (time lost, nothing learned).
   - `raise Failed(...)` for a real attempt that didn't work (time spent, skill practised, no effect).
   - Otherwise mutate `attempt.state` directly. `perform` runs on a throwaway copy, so it never needs to undo anything.
   - `attempt.validating` is True during the free check at submission. Skip rolls and checks that only make sense at completion (e.g. "is my partner reciprocating?").
   - Name other agents by face: `attempt.other('target')` resolves and range-checks them.
   - Return `Result(data, audience=None, notify=[...])`. `audience=None` means everyone who saw the actor; `[]` means private to the actor; `notify` adds people who must always know (a victim, a recipient).
3. Add it to the module's `ACTIONS` list.
4. Add a row to `action_rules` in `config/world.json`: `duration` (ticks), optional `skill`, optional `minimum_age`. The service refuses to start if code and config disagree on which actions exist. If the action belongs to an optional mechanic, add its module to `OPTIONAL` in `registry.py`. Old configs then stay valid without it, and a world whose config omits it simply doesn't have it.
5. Write a test (see below) and add it to the README's action table.
6. Optional: expose it in `clients/web/play.js` and `clients/console/`, and teach `brains/behaviours.py` to use it.

### Add a resource, tool, building or animal
- **Resource:** an entry in `resources` (`capacity`, `weight`, `growth`, optional `need`/`nutrition`, optional `shelf_life_days`). To have it occur naturally, map it to a habitat in `HABITAT_RESOURCES` in [`world/terrain.py`](../commons/world/terrain.py).
- **Tool:** an entry in `tools` *and* in `resources` (tools are carried like goods). `boosts` per skill and/or `carrying_bonus`. Effects live in `body/tools.py`.
- **Building:** an entry in `buildings` (`materials`, `labor`, `warmth`, optional `upgrades_from`).
- **Animal species:** an entry in `wildlife` (`count`, `carrying_capacity`, `birth_rate`, `yield`, `hunters_required`, `habitat`). Sprites for the web UI are in `clients/web/sprites.js`.

### Add a skill
Add it to `skills` in the config. If it is physical (affected by age, tiredness and pregnancy), add it to `PHYSICAL_SKILLS` in `body/condition.py`. Use it by naming it as an action's `skill`.

### Add or change a bodily need
`body/needs.py` (how it changes per tick), the defaults in `make_agent` and `NEWBORN_NEEDS` in `body/lifecycle.py`, and `NEEDS` in `app/frames.py` (what viewers show). Remember the rule: a need is a bodily fact. "Agents ought to want company" is not.

### Add a per-tick process
Write it in the module that owns it and add one line to `tick.py` in the right place. The order matters (e.g. needs come after actions, so a meal eaten this tick counts this tick).

### Change what agents perceive
- Visible traits of a body: `appearance()` in `body/appearance.py`.
- What a snapshot contains: `observe()` in `senses/observation.py`.
- Detection chances: `senses/perception.py`.
- Never hand an agent another agent's internal `id` or `name`. Anything an agent reads passes through `mask()`, which swaps ids for faces, so put ids in data freely and let masking do its job.

### Add a god power
A function in `commons/god.py`, registered in `POWERS`. It's recorded as a `god.<power>` event that agents can't read. Expose it in `clients/web/god.js`.

### Change the UI or the brains
They are outside the engine and talk only to the API. `clients/web/` (Phaser) for the UI, and `brains/` for ready-made players (its `__init__.py` explains its layers). A brain can value anything: that's where desire, parenthood, loneliness and so on live (`brains/drives.py`).

## Invariants: keep these true

1. **No values in physics.** The engine has no reward, score or "satisfaction". Bodies have facts: needs that kill, tiredness that weakens, pregnancy that costs. Whether company, intimacy, children or wealth matter is decided by brains.
2. **Randomness only through `chance.py`**, keyed by a description of the event (`chance.roll(state, p, 'resist', task_id)`). Give every distinct roll a distinct key. This keeps outcomes reproducible, unaffected by re-reads, and stable across restarts. (World generation and animal wandering use seeded `random.Random`, and that's fine too.)
3. **Rates are per simulated day**, applied a tick or an interval at a time.
4. **Identity is masked.** Agents see faces, never ids or names of others.
5. **Consent is structural.** Intimacy happens only when both adults start it toward each other. Don't add any path around that. Infants can't be targeted by force.
6. **State stays plain JSON.** No objects, sets or tuples in `state` (it's saved with `json.dumps`).
7. **Actions only mutate `attempt.state`.** The scheduler commits it or throws it away. Never touch the real state from inside `perform`.
8. **The config is the designer's surface.** If a number might be tuned, it belongs in the config, validated.

## Optional mechanics

Seasons, storage and preservation, darkness, farming, herding, contagion and wounds are each switched on by their own config section. Without the section the engine behaves exactly as it did before that mechanic existed:

| Mechanic | Config | Code |
| --- | --- | --- |
| Seasons | `seasons` | `world/seasons.py`, used by `climate`, `ecology`, `wildlife` |
| Storage | `buildings.<kind>.storage`, `.spoilage` | `actions/storage.py` (`store`, `retrieve`), spoilage in `tick._spoil` |
| Preservation | `preservation`, `resources.<r>.preserves_into` | `actions/storage.py` (`preserve`) |
| Darkness | `perception.darkness` | `senses/perception.py` (`dark_radius`), `climate.lit` |
| Farming | `farming`, `resources.<r>.planting` | `actions/husbandry.py` (`plant`, `cultivate`), `ecology.regrow` |
| Herding | `herding`, `wildlife.<s>.taming` | `actions/husbandry.py` (`tame`, `lead`), `wildlife._herd_step` |
| Contagion | `illness.contagion`, `immunity_days` | `body/illness.py` |
| Wounds and care | `wounds`, `wildlife.<s>.danger` | `body/wounds.py`, `actions/care.py` (`tend`) |

Keep it that way when adding a mechanic: read new config with `.get(...)` and a neutral default, and keep `state.VERSION` unchanged unless old saved worlds truly cannot load. Running experiments, such as the brain trials under `*-run/`, keep their own config files, so they are unaffected until they choose a new config.

The test fixture (`tests/support.py`) removes `seasons` and `illness`, so older tests see every day alike and nobody falls ill by chance. `tests/test_mechanics.py` brings them back where it tests them.

## Testing

```powershell
python -m unittest discover -s tests -v
```

About 110 tests, in roughly 70 seconds. One file per area:

| File | Covers |
| --- | --- |
| `test_core.py` | time and actions, senses and identity, skills, survival, persistence, HTTP |
| `test_ecology.py` | regrowth, reseeding, wildlife, hunting |
| `test_goods_and_force.py` | piles, the dead, carrying, spoilage, take and strike |
| `test_life.py` | intimacy, pregnancy, birth, children, ageing; no hidden payoffs |
| `test_cooperation.py` | group hunts, tools, teaching, sleep |
| `test_viewing.py`, `test_play.py` | frames, replay, live stream, player and god modes |
| `test_brains.py` | the ready-made brains |

**Writing a test.** Subclass `WorldCase` from [`tests/support.py`](../tests/support.py). It gives you a small world with agents `self.a` (woman, 25, at 0,0), `self.b` (man, 25, at 1,0) and `self.c` (far away), with skill checks forced to succeed and background randomness off. Useful helpers:

| Helper | Does |
| --- | --- |
| `self.act(who, type=..., ...)` | start an action, run the clock until it finishes, return its result (`expect='failed'` etc.) |
| `self.start(who, ...)`, `self.ticks(n)` | start without waiting; advance time |
| `self.own(who)`, `self.view(who)`, `self.state()` | the agent's own record, its whole observation, the researcher's view |
| `self.put(who, health=10)`, `self.inventory(who, wood=3)`, `self.modify(fn)` | set up conditions directly |
| `self.raw()` then `self.commit(state, events)` | drive the engine in memory for long stretches (fast), then save |
| `adjust(self, config)` (override) | change the config before the world is created |

To test a probabilistic rule, either set its chance to 0 or 1 in the config, or patch the roll: `commons.body.skills.check`, `commons.chance.sample`, or `commons.senses.perception.detects`.

## Balance simulation

[`tools/simulate.py`](../tools/simulate.py) runs scripted bots in the real engine, in memory, for simulated weeks, and prints a daily table: population, births, deaths by cause, needs, skill, how much of each resource is left, animals.

```powershell
python tools/simulate.py --scenario baseline --days 40
```

```powershell
python tools/simulate.py --compare --days 40 --out results.json
```

Scenarios: `baseline` (6 couples, harvest leaving half of each patch), `greedy` (strip everything), `loners` (no couples), `crowded` (20 agents). A 12-agent run takes about 5–10 seconds per simulated day, more as the population grows. Run scenarios in parallel processes if you want them all.

The bots **cheat**: they read the true world, not their own senses. So the results show what the physics allows, not what a perception-limited brain would manage. Run it after any change to rates, needs or the life cycle. The last runs showed:
- greedy harvesting collapses the commons and kills everyone within about 30 days,
- careful harvesting settles at the sustainable yield (resources hold at about half),
- infants survive while nursed,
- skills reach about 87 of 100 in 40 days.

Known open item: background mortality is about 2.7% a year at age 30, which is high.

## Data on disk

- `commons-v4.sqlite3` is the live world: state, credentials, events, and recorded frames (about 1.4 MB per simulated day; `--no-record` turns frames off). Older `commons*.sqlite3` files are worlds from earlier rules versions and are never opened.
- Starting fresh: stop the engine and delete `commons-v4.sqlite3*`, or use `--db`.
- `brains --save brains/saves` keeps what brains learn between runs.
