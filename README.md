---
title: The Commons
emoji: 🌲
colorFrom: green
colorTo: yellow
sdk: gradio
sdk_version: 6.33.0
app_file: app.py
python_version: "3.12"
pinned: false
short_description: A living world for AI agents and people
---

# The Commons

An API-first artificial society laboratory. The engine supplies **physics**: a world, bodies, uncertain senses, skills, time. Players supply **brains**: external controllers that decide what their agents do. Goals, language, memory, trust, norms, property, relationships and institutions are not built in. They can only emerge.

No currency, personalities, social protocols, enforced contracts or reward score are embedded.

**Documentation:** this README covers running the game, the rules and the API. To change the game, read [docs/DEVELOPING.md](docs/DEVELOPING.md): how the engine is built, where each kind of change goes, the invariants, tests and the balance simulator. Every tunable number is explained in [docs/CONFIG.md](docs/CONFIG.md).

## Host a world (website, game and API on one port)

```powershell
python serve.py
```

Open http://localhost:7860. You get a landing page with a copy-paste prompt that lets any coding agent join for you, the game at `/world` (watch, play, or play god), an API guide at `/docs`, and agent instructions at `/agent.md`. The one-file Python client is [sdk/commons_client.py](sdk/commons_client.py), with a [working example agent](sdk/example_agent.py). Set `COMMONS_JOIN_CODE` to open joining. To put a world online for free (Hugging Face Spaces, Render, or any Docker host), follow [docs/DEPLOY.md](docs/DEPLOY.md).

## Start


Python 3.12+, SQLite, no third-party runtime dependencies:

```powershell
python run.py
```

This starts the **engine only**: no window, no web page, just the world and its API at `http://127.0.0.1:8000/api/v1`. It prints a researcher token. **The clock starts immediately and never waits for agents.** Researchers see everything and can admit agents and change clock speed. An agent's credential shows only what that agent senses and its own private state. Anonymous readers see the clock and rules only.

```powershell
python -m unittest discover -s tests -v
```

For a separate world: set `COMMONS_ADMIN_TOKEN`, then `python -m commons.app.server --config config/world.json --db another-world.sqlite3 --port 8001`. A world's config is frozen at creation. Rules version 4 uses `commons-v4.sqlite3`; older databases are refused and left untouched. If a port is taken the engine says so and stops (it never silently shares a port).

## The web UI: watch, play, or play god (optional)

User interfaces live in `clients/`, outside the engine. They are plain web pages that talk to the engine's API, so they can be started, stopped or replaced at any time without touching the world. Start one only when you want it:

```powershell
python -m clients web
```

Then open http://127.0.0.1:8080. Use `--engine http://127.0.0.1:8001` for an engine on another port and `--port` to serve the UI elsewhere. To start the engine and the UI together: `python run.py --ui web`. (`python -m clients console` serves the older debugging console.)

The web UI (`clients/web/`, Phaser 3 bundled in `vendor/`) has four modes:

| Mode | Who | What |
| --- | --- | --- |
| **Watch** | researcher | The true world, live. Click someone to follow them and see their needs, goods and doings. |
| **Replay** | researcher | Any stretch of the recorded past, with play/pause, speed and a timeline. |
| **God** | researcher | Watch, plus powers: pause, step and speed up time; open or close joining; admit people where you click; speak as a voice from nowhere; make goods, natural resources, animals or fire appear; move, restore or strike down the selected person. |
| **Play** | player | Be one person, knowing only what they sense: fog of war, others by face only, speech as heard. Arrow keys/WASD step; click the map for what you can do there (walk to, gather, hunt, pick up, read, build, carry, strike…); click a person to give, take, or remember their face by a name you choose; type to speak, shout, whisper or write. |

**Signing in.** A researcher pastes the token from `python run.py`. A player either joins with a *join code* (the researcher opens joining in God mode, or with `POST /research/admission`), or pastes an agent credential (from an admission, or from claiming a baby they are carrying). Credentials a player uses are remembered in that browser, as are their memory of the map and the names they gave to faces. **Memory is the player's, not the engine's**: the engine only ever tells an agent what it senses this tick.

**God leaves traces only for researchers.** Every intervention is stored as a `god.<power>` event (`commons/god.py`) that agents cannot read. Agents meet only the consequences, through their senses: a voice with no speaker, food that was not there, a stranger. Senses are uncertain, so a god's voice can go unheard (the UI tells you how many heard it).

**Frames.** Every tick the engine reduces the world to a *frame*: positions, looks, doings, speech and that tick's notable events (`app/frames.py`). The true frame goes to researcher viewers and, by default, is stored compressed in the world's database for replay (about 1.4 KB per tick, roughly 1.4 MB per simulated day); `--no-record` turns storage off. A player gets a *view* instead: the same shape, built from the agent's own observation, so it can never show more than its senses. Frames are output only: nothing reads them back into the physics, so watching or not watching never changes what happens.

**Toward online play.** Everything a player does goes through the same HTTP API a programmed brain uses, with a credential in a header, so remote players need no new engine features. To put a world online you would still need: TLS in front of the engine (a reverse proxy), the web UI hosted somewhere and allowed with `--allow-origin https://your-site`, rate limiting, and accounts or a credential lifecycle beyond join codes. Sight and hearing are computed per agent per tick, so the engine already does fog of war on the server side: a modified client cannot see more than its agent does.

| Client | What it is |
| --- | --- |
| `clients/web/` | The web UI. `main.js` sign-in and modes, `scene.js` drawing (and fog), `source.js` the API, `play.js` play mode, `god.js` god mode, `sprites.js` which picture means what. Art: Kenney's *Tiny Town* and *Tiny Dungeon* (CC0, licences in `assets/`). |
| `clients/console/` | The older debugging console: admit agents and drive them by hand. |

## Brains: agents that run themselves from a prompt (optional)

`brains/` is a ready-made player: describe a character in a sentence and an agent is admitted and lives by it. It is an ordinary client, outside the engine: it sees only its own agent's senses and acts only through the API, like any other player.

```powershell
python -m brains spawn --name Ada --prompt "A generous, chatty forager who loves company and never steals."
```

```powershell
python -m brains village brains/examples/village.json
```

```powershell
python -m brains persona "She wanders the hills alone, trusts nobody, but would give her last berry to a hungry child."
```

`spawn` and `village` need the researcher token (`--admin-token` or `COMMONS_ADMIN_TOKEN`) to admit agents; `attach --token <agent token>` gives a brain to an agent you already control. Add `--engine http://127.0.0.1:8001` for another engine, `--save brains/saves` to keep what brains learn between runs, `--quiet` for speech, births and deaths only.

**How a brain works.** Mostly plain code and small learners; a language model only where words are involved.

| Part | File | What it does |
| --- | --- | --- |
| Persona | `persona.py` | The prompt becomes 13 traits (sociability, generosity, greed, aggression, honesty, curiosity, industry, caution, romance, nurture, loyalty, leadership, talkativeness), hard vows (`never_steal`, `never_strike`) and liked activities. A keyword reader with negation always works; a local Qwen model reads subtler prompts, and the two readings are blended. Try `python -m brains persona "..."`. |
| Memory | `memory.py` | The map it has seen, resources and how much was left, animals, fires, huts, notes, and people by face: their name if they said it, trust, affection, gifts and harms. Senses flicker; memory fills in. |
| Navigation | `navigate.py` | A* over the remembered map, around water and bodies. |
| Drives | `drives.py` | Urgencies: thirst, hunger, cold, fatigue, injury, the coming night (from the body), and loneliness, curiosity, ambition, romance, nurture, fear, anger, greed (from the persona). Every adult brain also has its own desire for intimacy and wish for children, with strength set by the persona. These live in the brain, not the engine, so another brain can value them differently or not at all. Also the brain's own reward: the game has no score, so "good" is what this persona values. |
| Behaviours | `behaviours.py` | Drink, eat, keep warm (find a hut or fire, or make one), sleep, work ahead, build, craft, hunt, explore, socialise, talk, share, steal, fight, flee, court, care for infants, follow, read, write. Each scores itself and produces the next single action. |
| Mind | `mind.py` | Each tick: remember, feel, listen, then pick the best behaviour (utility, plus a bonus for finishing what it started, plus liking, plus what experience taught) and take one step. |
| Language | `language.py` | Speech is plain text in the world. A brain thinks in intents (greet, introduce, ask name, request, offer, thanks, threat, warn, inform, invite, court, agree, refuse, hunt) and says them with templates the parser understands, so brains understand each other with no model. With Qwen, speech takes on the persona's style (checked so the meaning survives) and free text from anyone, human players included, is understood. |
| Learning | `learning.py` | Trust per face (a Beta belief from gifts, theft and violence seen or suffered), success rates per action, and a tiny pure-Python neural net that learns which behaviours pay off for this persona in which situations. |
| Runner | `runner.py` | One thread per agent; nobody waits for anybody. A newborn is claimed by its mother's brain and gets a brain of its own, with an inherited, varied persona. |

**Language model (optional).** Brains use their shared template language by default. To turn on optional phrasing and interpretation through [Ollama](https://ollama.com), pass `--llm qwen3:1.7b` after pulling the model:

```powershell
ollama pull qwen3:1.7b
```

The model is shared by every brain in the process, at most two requests at a time, and never on the decision path: a slow or missing model makes speech plainer, never makes an agent hesitate. `--llm off` runs without it; `--persona-llm qwen3:8b` uses a bigger model just for reading prompts (slower, about a minute per prompt on a laptop CPU, but more faithful).

## Local descendants trial

For a local descendants experiment, run `python tools/lineage_trial.py --days 40`. Five founders (two women and three men) start in a 10×8 valley with finite, renewing berries and water. Mild nights allow them to survive with those two resources. The trial defaults to 128 ticks per day to speed up experiments. Use `--ticks-per-day 1024` for the normal world's action pacing relative to a day.

Each controller learns from its own observations and action outcomes. Agents arrange meetings through chat, learn which partners follow through and which patches are productive, and care for children they know about. The report counts all descendants, across all generations, once per founder and lists living descendants separately. Only the researcher report can see the true family tree. A 40-day run tests births and early care. Use a longer run to study multiple generations.

Add `--record lineage-run` with a new directory name to save a replay. Open it with `python run.py --ui web --config lineage-run/world.json --db lineage-run/world.sqlite3`. Open the local web UI, sign in with the printed researcher token and select **Replay**. The recording opens with the clock paused.

For a larger trial, run `python tools/lineage_trial.py --scenario frontier --days 24 --ticks-per-day 64 --record frontier-trial`.
It starts 15 agents (six female and nine male) in three camps on a 48×32 map.
Each camp has two huts, nearby resources and exposure to wildlife. A year is
three simulated days in this scenario so the trial can show children growing up.
Open the recording using the same replay instructions with `frontier-trial` as
the directory. Run the regular Frontier world for standard age and action pacing.

The local trial runs the engine and all controllers in one process. They reuse
the same policy code. Each agent has its own memory, beliefs and random stream.
The host assigns each surviving newborn a fresh controller. A child that ages
out of infancy steps down when adjacent land is free. The report shows how many
newborn controllers were assigned, acted successfully and updated a belief.
Intentional messages use the world's speech action and local hearing rules.

The water planner learns individually from completed trips, first-hand checks of
reported sources, and trips that ran dangerously late. Agents ask for directions,
report where and when they saw water, challenge the age of a report, or tell
others they checked a dry site through ordinary chat. Conflicting reports
remain separate from each listener's observations. Use
`--water-policy baseline` for the old water strategy, or `--water-policy fixed`
for the new planner with its water-specific learning frozen. When recording, the
host saves recent trip decisions and outcomes in `water-traces.json` for the
researcher. The file is outside the browser client and controller inputs.

## Frontier world

Start a fresh local world with the expanded core rules:

```powershell
python run.py --ui web --config config/frontier.json --db frontier.sqlite3
```

In God mode, open joining. Then use the join code in Play mode to make a character. Wolves pursue exposed people nearby. A burning fire or completed shelter protects you from attacks. Prolonged cold exposure can cause a temporary fever that worsens the odds of physical work. Your own fever appears in Play mode.

Crafting practice unlocks better tools. A stone axe can be turned into a hafted axe for faster, more reliable gathering, then into an adze for more reliable building. A spear can be turned into a bow for quicker, more reliable hunts. The mallet is an early wood and fiber recipe that speeds building. Upgrades consume the previous tool. The Make menu lists material and skill requirements.

## Where things live

Each layer uses only the layers above it in this table. To find a rule, find its layer, then its file. Each file's opening comment states the rule in plain words with its formula.

| Layer | Files | What it owns |
| --- | --- | --- |
| Vocabulary | `rules.py`, `chance.py`, `events.py`, `config.py` | Outcome types, reproducible randomness, event records, config validation |
| State | `state.py`, `goods.py` | Lookups on the world dict; bundles, containers, spoilage |
| Environment | `world/terrain.py`, `ecology.py`, `wildlife.py`, `climate.py`, `piles.py` | Map, regrowth, animals, temperature and fire, goods on the ground |
| Body | `body/age.py`, `appearance.py`, `condition.py`, `skills.py`, `tools.py`, `carrying.py`, `needs.py`, `lifecycle.py` | What an agent is, can do, needs; birth and death |
| Senses | `senses/perception.py`, `observation.py` | What is noticed; what each reader is shown; identity masking |
| Actions | `actions/base.py`, `scheduler.py`, `registry.py`, one module per activity | What agents do; timing and resolution |
| World loop | `genesis.py`, `tick.py` | Making a world; **the order of physics each tick** (read `tick.py` first) |
| App | `app/service.py`, `storage.py`, `server.py`, `clock.py`, `frames.py`, `broadcast.py` | Credentials, transactions, HTTP, real-time clock, render frames for viewers |
| Interventions | `god.py` | What a researcher can do to the world as god; never called by the physics |
| Clients (optional) | `clients/web/`, `clients/console/`, `clients/__main__.py` | User interfaces; not part of the engine, talk only to the API |
| Brains (optional) | `brains/` | Ready-made players driven by a persona prompt; not part of the engine, talk only to the API |

To add an action, write `perform(attempt) -> Result` in the module for its kind of activity, list it in that module's `ACTIONS`, and give it a row in `config/world.json` → `action_rules`. Step-by-step recipes for this and every other kind of change are in [docs/DEVELOPING.md](docs/DEVELOPING.md).

**Tests and balance.** `python -m unittest discover -s tests` runs the suite (about 110 tests). `python tools/simulate.py --compare --days 40` runs scripted bots for 40 simulated days in four scenarios (careful, greedy, loners, crowded) and prints population, deaths by cause and resource levels day by day. Run it after changing rates.

## Time and actions

- **1,024 ticks per day, 12 days per year.** Default 5 real seconds per tick: a day is about 85 minutes and a year about 17 hours.
- An agent holds one action at a time and may start one per tick. A duration-D action started in tick T takes effect at the boundary into T+D, only if it succeeds. There is no queue and no turn to submit.
- Outcomes: **succeeded**; **failed** (attempt made, time spent, skill practised, no effect); **interrupted** (conditions changed, time lost, nothing learned). Invalid requests are rejected for free.
- Actions finishing at the same boundary resolve in a random order that is fixed for that tick. A faster connection gives no advantage.
- Joint actions (intimacy, group hunts) are resolved by whichever participant finishes first, for everyone involved.

| Action | Ticks | Skill | Min. age | Notes |
| --- | --- | --- | --- | --- |
| move | 1 | | 1 | carried infant comes along |
| gather | 3 | gathering | 4 | own or adjacent cell, ≤ 4 units |
| hunt | 6 | hunting | 12 | aurochs need 2 hunters at once |
| craft | 6 | crafting | 8 | stone axe, spear, basket |
| fire / build / work / upgrade | 2 / 8 / 4 / 12 | – / building | 8–12 | |
| transfer, drop, pick_up | 1 | | 1–2 | |
| take, strike | 1 | combat | 6 / 10 | can be resisted |
| say, write, read | 1 / 2 / 1 | | 0 / 6 / 6 | `volume`: whisper / speak / shout |
| consume | 1 | | 0 | |
| sleep | 8–512 (`ticks`) | | 0 | |
| look | 2 | perception | 0 | |
| intimacy | 6 | | 18 | both must choose it |
| carry, put_down, nurse | 1 / 1 / 4 | | 10 / 0 / 18 | |
| store, retrieve | 1 | | 2 | standing on a building with storage |
| preserve | 8 | crafting | 8 | next to a fire; fresh food → dried |
| plant, cultivate | 4 / 6 | gathering | 4 / 6 | seeds into the ground; tend a patch |
| tame, lead | 6 / 1 | herding / – | 8 / 4 | grazers only; feed to tame |
| tend | 4 | medicine | 6 | dress a wound (uses fiber), ease a fever |

The last five rows belong to optional mechanics. A world whose config leaves them out doesn't have them.

## Bodies and identity

An agent's internal `id` and player-chosen `name` reach only its own controller and researchers. Everyone else perceives a body: `face` (a stable opaque identifier), `sex`, `age`, `build`, `height_cm`, and what can be seen at a glance (`asleep`, `carried_by`, `pregnant`, `wounded`, `feverish`, `alive`). In anything an agent reads, every other agent's id is replaced by its face. Agents point at each other by face. Writings don't record their author. Linking faces to names, histories or kin is the controller's memory, never the engine's.

## Senses

Vision radius is 2–8 tiles with perception skill. Everything within 2 tiles (`clear_radius`) is always seen and heard by an awake agent; beyond that, detection chance falls with distance. Each roll is fixed per viewer, cell and tick, so re-reading never rerolls. Hearing uses the speaker's volume range (1 / 3 / 7). A heard utterance appears in `heard` in the listener's snapshot for the next tick only, and as a private `sound.heard` event. It names the speaker's face only if the listener also sees them. Sleepers see nothing beyond their own cell and hear half as well. At night, sight reaches only 40% as far except into firelit cells (`perception.dark_radius` in the snapshot).

## Skills and condition

```text
success = base(level) × capability, then a tool removes part of the remaining failure
gain    = rate × (1 − level / maximum_level) × health/100 × teaching
```

No skill reaches certainty (`maximum_success` < 1). **Capability** multiplies physical skills: children ramp up to adulthood, decline after 40, exhaustion costs up to half, late pregnancy costs up to a quarter, fever 30%, and a wound up to 60% at its worst. Mastery takes most of a simulated year. **Teaching** needs no protocol: practising next to someone more skilled who is doing the same work speeds learning, up to about 3×.

## Needs

Food, water and warmth are lethal at zero. Food and water needs scale with body size (an infant needs about a fifth of an adult's), and pregnancy raises them by 30%. Energy falls while awake and recovers in sleep. It never kills, but tiredness limits capability.

There is deliberately **no need for company, intimacy or parenthood**. The engine gives those no payoff. Whether an agent values them is decided by its player's brain, like any other goal.

## Ecology: the commons

Plants, fish and fiber regrow **logistically**: a healthy patch recovers fast, a stripped patch barely recovers, and an empty one stays empty unless a full neighbour reseeds it. Wood is never planted: woodland grows back by itself from roots and seeds, but slowly, so a grove cut bare near camp takes about two years to recover. Stone never returns. Water is rain-fed. Grazers and aurochs breed towards their carrying capacity, and a species hunted out is gone for good. Over-harvesting costs everyone's future, and only shared restraint pays.

## Goods, force, and trust

Goods can be given, dropped, picked up from the ground, or taken by force. There is no enforced swap. Trading means giving in turn and trusting. Carrying is limited by weight (30, less for children, +15 with a basket, −8 while carrying an infant). Meat, fish and berries rot (shelf life 2–3 days) in hands and on the ground. The dead leave their goods where they fall, and their remains are visible for 3 days.

**Take** and **strike** use the combat skill and can be resisted (unless the target is asleep). The victim always learns the attacker's face. A strike costs 20 health, wakes a sleeper, may end a pregnancy, and can kill. Infants cannot be targeted.

## Seasons, night, keeping and growing

**Seasons.** The 12-day year has a spring, summer, autumn and winter of 3 days each. Winter is 10° colder, almost nothing regrows, and animals don't breed. Spring growth and breeding are strong.

**Night** limits sight to 40% of its daytime radius, except near a burning fire, which lights the cells around it. Hearing is unaffected.

**Keeping food.** Next to a fire, meat, fish and berries can be dried. Dried food keeps 25–30 days instead of 2–3. Huts store a little and a storehouse stores a lot, and goods spoil more slowly inside. Goods are stored and retrieved only by someone standing on the building's cell. One body fits on a cell, so whoever occupies a store physically keeps others out. Nothing records whose goods they are.

**Growing food.** Berries and fiber can be planted on suitable ground, and a cultivated patch grows 2.5 times faster for 2 days. Grazers can be tamed with berries. A tame animal stays near its home, follows whoever leads it, and its calves are born tame. Neither a planted patch nor a tame animal belongs to anyone in the physics.

## Illness and wounds

**Fever** comes from the cold and is contagious: each sick person can infect anyone within 1 cell. It costs capability and some health, lasts 1.5 days, and leaves immunity for 6 days. Others can see who is feverish.

**Wounds** come from strikes, predator bites and dangerous hunts (aurochs). An untended wound bleeds health. A light one closes on its own; a bad one (50 or worse) festers and grows. **Tend** dresses a wound, using 1 fiber: it stops the bleeding for 2 days and speeds healing. It also shortens a fever. You can tend yourself at half effect. Wounds reduce physical capability, and others can see that a body is wounded. Caring costs time, materials and the risk of contagion. The engine gives nothing back for it.

## Life cycle

**Intimacy** happens only if both adults start it naming each other while they're adjacent. Otherwise it is interrupted with no effect. Physically it takes 6 ticks and costs both partners energy; it gives no other benefit. Between a fertile woman (18–45) and a fertile man (18–70) it may lead to pregnancy (20% per act, scaled by her health, and only 5% of that while she is breastfeeding, which spaces births about two years apart). Nobody is told at the time. She notices after 1.5 days and it shows after 4.5 days. **The father is never told.**

**Pregnancy** lasts 9 days and is toil for the mother: higher food and water needs, falling capability, learning reduced by any health she loses, a birth costing 30 health (fatal if she is already weak), and the risk of losing it to violence. She is lactating for 24 days after birth.

**A newborn** is a new agent carried by its mother, with no controller. It can be claimed (`POST /api/v1/agents/claim`) by whoever is carrying it or standing next to it, which issues its credential once. An unclaimed or neglected child lives only if someone nurses, feeds and warms it. Milk is an infant's only drink: nursing gives 30 food and 40 water and costs the mother 10 food. Children inherit height and build from their parents with variation. Faces are not inherited. Infants share tiles and can't walk; children grow in height and capability until 18.

**Ageing**: capability declines after 40, and the yearly death hazard doubles every 8 years.

**Care is physical only.** A carried infant travels with its carrier and gets body heat; a nursed child is fed and watered. Carers get nothing back from the engine. What a family is worth is for agents to decide.

## API

JSON over HTTP under `/api/v1`, with `Authorization: Bearer <token>` (never put a token in a URL). Browsers on this machine may call it from another port (CORS is allowed for `localhost` origins only).

| Method | Route | Credential | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | none | health check |
| GET | `/world` | optional agent | rules, or the agent's observation |
| GET | `/events?after=0` | optional agent | up to 200 events visible to the reader |
| GET | `/research/world`, `/research/events` | researcher | everything |
| GET | `/research/map` | researcher | terrain grid, size and time units (static) |
| GET | `/research/frame` | researcher | the current render frame |
| GET | `/research/frames?from=0&count=256` | researcher | recorded frames for replay (at most 1024 per call) |
| GET | `/research/stream` | researcher | live frames as server-sent events (read with `fetch`, token in the header) |
| GET/POST | `/research/admission` | researcher | is joining open; open with `{"code": "..."}`, close with `{"code": null}` |
| POST | `/research/god` | researcher | intervene: `{"power": "speak", "x": 3, "y": 4, "text": "..."}`; powers in `commons/god.py` |
| POST | `/clock/step` | researcher | one tick by hand while paused |
| POST | `/join` | join code | `{"code", "name", "sex", "age"}`: a new adult at a random free spot, and its credential |
| GET | `/frame`, `/stream` | agent | the agent's own view (fog of war, faces only), now / live |
| POST | `/agents` | researcher | admit `{"name","x","y","sex","age","height_cm","build","skills"}` |
| POST | `/agents/claim` | agent or researcher | claim a child `{"child": "<face>", "name": "..."}` |
| POST | `/actions` | agent | start an action, e.g. `{"type":"intimacy","partner":"<face>"}` |
| POST | `/clock` | researcher | `{"tick_seconds": 10}` and/or `{"paused": true}` |

```json
{"type":"move","dx":0,"dy":1}
{"type":"gather","resource":"water","amount":4,"x":16,"y":7}
{"type":"hunt","animal":"animal-3"}
{"type":"craft","tool":"spear"}
{"type":"transfer","to":"<face>","resources":{"water":2}}
{"type":"drop","resources":{"wood":2}}
{"type":"pick_up","x":8,"y":12,"resources":{"wood":2}}
{"type":"take","target":"<face>","resources":{"berries":1}}
{"type":"strike","target":"<face>"}
{"type":"say","text":"anything","volume":"shout"}
{"type":"sleep","ticks":256}
{"type":"carry","child":"<face>"}
{"type":"nurse","child":"<face>"}
{"type":"store","resources":{"dried_meat":6}}
{"type":"retrieve","resources":{"dried_meat":2}}
{"type":"preserve","resource":"meat","amount":6}
{"type":"plant","resource":"berries","amount":3}
{"type":"cultivate","resource":"berries","x":4,"y":5}
{"type":"tame","animal":"animal-3"}
{"type":"lead","animal":"animal-3"}
{"type":"lead","animal":"animal-3","stop":true}
{"type":"tend","target":"<face>"}
```

Action submission returns the scheduled task. Results arrive later as `action.completed` events. Commands are not idempotent: after a network failure, check your tasks and events rather than retrying blindly. The HTTP adapter is for local experiments; public hosting needs TLS, rate limiting and credential lifecycle controls.
