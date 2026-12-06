# Config reference

Every number in [`config/world.json`](../config/world.json), in the order of the file. Validation is in [`commons/config.py`](../commons/config.py), one function per section.

- **All rates are per simulated day** unless the name says otherwise.
- **The config is frozen per world.** After editing, start a fresh database (see [DEVELOPING.md](DEVELOPING.md#tune-a-number)).
- Needs and health run 0–100. Probabilities run 0–1.

## World

| Key | Value | Meaning |
| --- | --- | --- |
| `width`, `height` | 32, 22 | map size in cells |
| `seed` | 42 | map generation seed (terrain, deposits, initial herds). Agents never see it. |
| `exchange_radius` | 1 | how far a `transfer` (give) can reach, in steps |
| `gather_limit` | 4 | most units one `gather` can take |
| `writing_materials` | `{"wood": 1}` | what a `write` consumes |
| `patches` | list | habitat ellipses `{terrain, x, y, rx, ry}`; later ones paint over earlier ones; terrain is `forest`, `water`, `meadow`, `rock` or `grass` |

## `time`

| Key | Value | Meaning |
| --- | --- | --- |
| `ticks_per_day` | 1024 | the first half is day, the second half night |
| `days_per_year` | 12 | sets how fast bodies age; also the scale of pregnancy, childhood and lifespan |
| `tick_seconds` | 5 | real seconds per tick at startup (researchers can change it live) |
| `resource_interval` | 16 | ticks between regrowth and spoilage steps |
| `wildlife_interval` | 4 | ticks between animal moves and breeding rolls |

At the defaults a day is about 85 real minutes and a year about 17 real hours.

## `resources`

One entry per kind of good. Tools must also be listed here (they are carried like goods).

| Key | Meaning |
| --- | --- |
| `capacity` | most units one deposit cell holds (0 for goods that never occur naturally) |
| `weight` | per unit, against carrying capacity |
| `growth.model` | `none` (never renews), `constant` (`amount` per day, regardless of use), or `logistic` |
| `growth.rate` | logistic: growth per day = `rate × stock × (1 − stock / capacity)` |
| `growth.spread` | logistic: daily chance an empty cell is reseeded by a neighbour at least half full |
| `growth.sprouting` | logistic, optional: units per day that regrow from roots and seeds, times `1 - stock/capacity`, even on a stripped cell (wood: 0.6, so a cut-over grove comes back in about two years) |
| `need`, `nutrition` | edible goods: which need (`food` or `water`) and how much one unit restores |
| `shelf_life_days` | perishable goods: average lifetime. Each interval, `interval / shelf_life` of the stock rots, in hands or on the ground. |

Where resources occur naturally is set in `HABITAT_RESOURCES` in `commons/world/terrain.py` (water: water and fish; forest: wood and berries on 45% of cells; meadow: fiber; rock: stone).

## `wildlife`

One entry per species.

| Key | Meaning |
| --- | --- |
| `count` | starting herd |
| `carrying_capacity` | population the map supports |
| `birth_rate` | calves per animal per day at low density, times `(1 − population / capacity)` |
| `yield` | goods from one kill, split among the hunters |
| `hunters_required` | hunters who must be hunting the same animal at the same time |
| `habitat` | preferred land terrains (animals wander there more) |

## `tools`

| Key | Meaning |
| --- | --- |
| `materials` | what one `craft` consumes |
| `boosts` | per skill: share of the remaining failure chance removed, `p' = 1 − (1 − p)(1 − boost)`. Only the best tool for a skill counts. |
| `carrying_bonus` | extra carrying capacity while carried |
| `break_chance` | chance per use that the tool breaks |

## `carrying`

| Key | Value | Meaning |
| --- | --- | --- |
| `capacity` | 30 | adult carrying weight; children carry in proportion to their growth |
| `infant_weight` | 8 | capacity lost while carrying an infant |

## `buildings`

| Key | Meaning |
| --- | --- |
| `materials` | consumed by a successful `build` (or `upgrade`) |
| `labor` | successful work units to complete (the start supplies the first) |
| `warmth` | degrees added for whoever stands on the completed building |
| `upgrades_from` | which building it can replace via `upgrade` |

## `survival`

| Key | Value | Meaning |
| --- | --- | --- |
| `food_decay_per_day`, `water_decay_per_day` | 64, 96 | for an adult; scaled by body size and pregnancy |
| `cold_decay_per_day` | 160 | warmth lost at 0°, less when closer to comfort |
| `warmth_recovery_per_day` | 128 | warmth regained at or above comfort |
| `damage_per_day` | 160 | health lost per need (food, water, warmth) at zero |
| `healing_per_day` | 32 | health regained when no need is at zero |
| `day_temperature`, `night_temperature` | 18, 0 | ambient degrees |
| `comfort_temperature` | 16 | below this, warmth falls |
| `fire_radius`, `fire_warmth` | 1, 18 | a burning fire adds warmth within this many steps |
| `ticks_per_wood` | 128 | fire burn time per wood |

## `energy`

| Key | Value | Meaning |
| --- | --- | --- |
| `decay_per_day` | 96 | lost while awake |
| `sleep_recovery_per_day` | 384 | regained while asleep |
| `capability_at_zero` | 0.5 | physical capability when exhausted (1 at full energy) |
| `shout_cost`, `intimacy_cost` | 2, 3 | energy spent per shout, per intimacy |

## `life`

| Key | Value | Meaning |
| --- | --- | --- |
| `infant_until` | 2 | years; infants can't walk and share tiles |
| `adult_age` | 18 | years; full growth. Must be at least 18 (intimacy is adult-only). |
| `fertility` | female 18–45, male 18–70 | fertile age windows in years |
| `conception_chance` | 0.2 | per intimacy, scaled by her health |
| `lactation_fertility` | 0.05 | multiplier on that chance while she is nursing |
| `pregnancy_days` | 9 | length of pregnancy |
| `pregnancy_noticed_after_days` | 1.5 | when she privately learns of it |
| `pregnancy_visible_after_days` | 4.5 | when others can see it |
| `pregnancy_need_multiplier` | 1.3 | food and water needs while pregnant |
| `pregnancy_capability` | 0.75 | physical capability at term (falls linearly from 1) |
| `birth_health_cost` | 30 | health a birth costs the mother (fatal if it reaches zero) |
| `lactation_days` | 24 | how long after a birth she can nurse; also the oldest age a child can be nursed |
| `nurse_food`, `nurse_water`, `nurse_cost` | 30, 40, 10 | what one nursing gives the child, and costs the mother in food |
| `child_capability_at_birth` | 0.2 | newborn capability, carrying strength **and food/water needs**, as a share of an adult's; rises linearly to 1 at `adult_age` |
| `prime_until` | 40 | capability declines after this age |
| `capability_at_80` | 0.5 | capability at 80 |
| `mortality_per_year_at_birth` | 0.001 | baseline yearly death hazard (about 1.3% a year at 30, 7.6% at 50, 43% at 70) |
| `mortality_doubling_years` | 8 | the hazard doubles every this many years |
| `remains_days` | 3 | how long the dead stay visible |

## `conflict`

| Key | Value | Meaning |
| --- | --- | --- |
| `resistance` | 0.5 | target resists with chance `resistance × its combat success`, halved if busy, zero if asleep |
| `strike_damage` | 20 | health a successful strike costs |
| `miscarriage_chance` | 0.3 | chance a strike ends a pregnancy |

## `teaching`, `speech`, `perception`

| Key | Value | Meaning |
| --- | --- | --- |
| `teaching.bonus` | 2.0 | learning × `1 + bonus × (teacher's level − yours) / 100` when practising beside someone more skilled doing the same work |
| `speech.whisper`, `speak`, `shout` | 1, 3, 7 | hearing range in steps |
| `perception.minimum_radius`, `maximum_radius` | 2, 8 | vision range at perception 0 and 100 |
| `perception.clear_radius` | 2 (optional) | everything this close is always seen and heard by an awake agent |
| `perception.distance_penalty` | 0.4 | beyond the clear radius, detection chance falls by up to this share at the edge of range |
| `perception.sleeping_hearing` | 0.5 | hearing chance multiplier while asleep (sleepers see nothing) |

## `skills`

One entry per skill (`perception`, `gathering`, `hunting`, `building`, `crafting`, `combat` are required).

| Key | Meaning |
| --- | --- |
| `initial` | level for newly admitted adults (newborns start at 0) |
| `minimum_success`, `maximum_success` | success chance at level 0 and level 100. `maximum_success` must be below 1. |
| `maximum_level` | optional ceiling (default 100) |
| `success_learning`, `failure_learning` | gain per attempt: `rate × (1 − level / ceiling) × health/100 × teaching` |

## `action_rules`

One row per action. It must list every core action the code defines. The actions of optional mechanics (`store`, `retrieve`, `preserve`, `plant`, `cultivate`, `tame`, `lead`, `tend`) may be left out, and then the world doesn't have them. `preserve` needs `preservation`, `cultivate` needs `farming`, and `tend` needs `wounds` or `illness`.

| Key | Meaning |
| --- | --- |
| `duration` | ticks from start to effect |
| `skill` | optional: the skill checked at completion (and practised) |
| `minimum_age` | optional: years |
| `minimum_duration`, `maximum_duration` | `sleep` only: the range for its `ticks` argument |
## Frontier additions

`config/frontier.json` is a standalone profile for a new world. The optional
`illness` block sets the exposure check interval in ticks, `warmth_threshold`
on the body's warmth scale, the probability per continuously exposed day,
fever duration in simulated days, and the multiplier on physical capability
while ill.

A wildlife species with a `predator` block searches for unprotected people
within Manhattan `range`. An adjacent strike deals `damage` health and starts
a `cooldown` measured in ticks. A burning fire within its normal radius or a
completed shelter on the person's tile protects them.

Tool recipes may require `minimum_skills` and may consume earlier tools as
materials. The engine selects one carried tool per skill by the sum of its
probability boost and speed bonus. A `speed` of 0.34 removes the whole number
of ticks in 34 percent of the base duration, with a minimum duration of one
tick. Timing is decided when the action starts. Success and wear use the tool
available when the action resolves.

## Optional mechanics

You can leave out any of the sections below; the engine then behaves as if that mechanic did not exist.

### `seasons`

A list in calendar order. The `days` must add up to `time.days_per_year`.

| Key | Default world | Meaning |
| --- | --- | --- |
| `name` | spring, summer, autumn, winter | shown as `weather.season` |
| `days` | 3 each | length in days |
| `temperature` | 0, +4, -3, -10 | degrees added to day and night temperature |
| `growth` | 1.2, 1.0, 0.6, 0.1 | multiplies logistic regrowth and reseeding |
| `breeding` | 1.5, 1.0, 0.5, 0 | multiplies animal birth rate |

### Storage: `buildings.<kind>.storage`, `.spoilage`

| Key | Default world | Meaning |
| --- | --- | --- |
| `storage` | hut 20, insulated hut 30, storehouse 150 | weight of goods it holds (0: none) |
| `spoilage` | 0.7, 0.6, 0.3 | multiplies the spoiling of goods inside (1 = like outdoors) |

Goods are stored and retrieved only from the building's own cell, and only someone standing there sees what's inside. One body fits on a cell, so whoever occupies a store physically guards it. The `storehouse` (wood 10, stone 6, fiber 4, labor 6) gives no warmth.

### `preservation` and `resources.<r>.preserves_into`

| Key | Default | Meaning |
| --- | --- | --- |
| `preserves_into` | meat -> dried_meat, fish -> dried_fish, berries -> dried_berries | the longer-keeping good, one for one |
| `fuel_per_unit` | 16 | ticks of fire fuel burned per unit (a wood gives 128) |
| `maximum_batch` | 6 | units per `preserve` action |

The dried goods have the same nutrition, keep for 25-30 days instead of 2-3, and weigh less.

### `perception.darkness`

| Key | Default | Meaning |
| --- | --- | --- |
| `night_vision` | 0.4 | share of daytime sight radius that reaches unlit cells at night |
| `fire_light_radius` | 2 | cells around a burning fire visible from the full radius |

### `farming` and `resources.<r>.planting`

| Key | Default | Meaning |
| --- | --- | --- |
| `planting.habitats` | berries: forest, meadow, grass; fiber: meadow, grass (wood is not planted; it grows back by itself) | where seed goods can be planted |
| `tended_growth` | 2.5 | growth multiplier on a cultivated patch |
| `tended_days` | 2 | how long one `cultivate` lasts |

### `herding` and `wildlife.<s>.taming`, `.danger`

| Key | Default | Meaning |
| --- | --- | --- |
| `taming.food` | grazer: 3 berries | fed to tame it; species without `taming` cannot be tamed |
| `home_range` | 2 | how far a tame animal wanders from its home |
| `follow_range` | 3 | a led animal follows while its leader is this close, else it settles |
| `danger.chance`, `danger.damage` | aurochs: 0.25, 20 | chance each hunter is hurt when the animal is brought down, and the health lost (plus the wound) |

### `illness` (now in the default world)

`interval`, `chance_per_day`, `warmth_threshold`, `duration_days` and `capability` work as described under Frontier additions. New:

| Key | Default | Meaning |
| --- | --- | --- |
| `damage_per_day` | 8 | health lost per day of fever |
| `immunity_days` | 6 | no reinfection for this long after recovery |
| `tending_shortens_days` | 0.5 | days one `tend` takes off a fever |
| `contagion.radius`, `.chance_per_day` | 1, 0.4 | each sick agent infects each person this close with this chance per day |

### `wounds`

| Key | Default | Meaning |
| --- | --- | --- |
| `per_damage` | 1 | wound severity per point of damage from strikes, bites and hunting injuries |
| `bleeding_per_day` | 60 | health lost per day at severity 100 while untended (scales with severity) |
| `healing_per_day` | 10 | severity lost per day untended |
| `festers_above` | 50 | at or above this, an untended wound grows instead of healing |
| `tended_healing_per_day` | 30 | severity lost per day while tended (no bleeding) |
| `tend_amount` | 15 | severity removed at once by a `tend` |
| `tend_days` | 2 | how long a dressing lasts |
| `self_tending` | 0.5 | share of the effect when tending yourself |
| `tend_materials` | fiber 1 | used up per `tend` on a wound |
| `capability_at_worst` | 0.4 | physical capability at severity 100 |

The new skills `herding` and `medicine` are configured like the others.
