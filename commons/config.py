"""Load the physical constants of a world and refuse anything inconsistent.

A world's config is fixed for its whole life (it is stored with the world), so
every mistake caught here is a broken experiment avoided. Each section of
config/world.json has one validator below, in the same order as the file.
"""
import json
import math
from pathlib import Path

TERRAINS = ('forest', 'water', 'meadow', 'rock', 'grass')
REQUIRED_RESOURCES = ('water', 'fish', 'berries', 'wood', 'fiber', 'stone', 'meat', 'hide')
GROWTH_MODELS = ('none', 'constant', 'logistic')
REQUIRED_SKILLS = ('perception', 'gathering', 'hunting', 'building', 'crafting', 'combat')
ADULT_ONLY_ACTIONS = ('intimacy',)
YOUNGEST_ADULT = 18


def load_config(path):
    config = json.loads(Path(path).read_text(encoding='utf-8'))
    validate(config)
    return config


def validate(c):
    _world(c)
    _time(c['time'])
    _seasons(c)
    _patches(c)
    _resources(c['resources'])
    _wildlife(c)
    _tools(c)
    _illness(c.get('illness'))
    _wounds(c)
    _buildings(c)
    _keeping(c)
    _survival(c['survival'])
    _numbers(c['energy'], 'energy', ('decay_per_day', 'sleep_recovery_per_day', 'shout_cost', 'intimacy_cost'), 0, 10_000)
    _number(c['energy']['capability_at_zero'], 'energy.capability_at_zero', 0, 1)
    _life(c['life'])
    _numbers(c['conflict'], 'conflict', ('resistance', 'miscarriage_chance'), 0, 1)
    _integer(c['conflict']['strike_damage'], 'conflict.strike_damage', 1)
    _number(c['teaching']['bonus'], 'teaching.bonus', 0, 100)
    for volume in ('whisper', 'speak', 'shout'):
        _integer(c['speech'][volume], 'speech.' + volume, 1)
    _perception(c['perception'])
    _skills(c['skills'])
    _action_rules(c)
    _optional_actions(c)
    return c


# ---- helpers -----------------------------------------------------------------

def _integer(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f'{name} must be an integer >= {minimum}')


def _number(value, name, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name} must be a finite number between {low} and {high}')


def _numbers(section, prefix, keys, low, high):
    for key in keys:
        _number(section.get(key), f'{prefix}.{key}', low, high)


def _bundle(value, resources, name):
    if not isinstance(value, dict) or not value:
        raise ValueError(f'{name} must be a nonempty resource bundle')
    for resource, amount in value.items():
        if resource not in resources:
            raise ValueError(f'{name} names unknown resource {resource}')
        _integer(amount, f'{name}.{resource}', 1)


# ---- sections ----------------------------------------------------------------

def _world(c):
    for key in ('width', 'height', 'exchange_radius', 'gather_limit'):
        _integer(c.get(key), key, 1)
    _integer(c.get('seed'), 'seed')
    _bundle(c['writing_materials'], c['resources'], 'writing_materials')


def _time(t):
    _integer(t.get('ticks_per_day'), 'ticks_per_day', 2)
    _integer(t.get('days_per_year'), 'days_per_year', 1)
    for key in ('resource_interval', 'wildlife_interval'):
        _integer(t.get(key), key, 1)
    _number(t.get('tick_seconds'), 'tick_seconds', .05, 3600)


def _seasons(c):
    seasons = c.get('seasons')
    if seasons is None:
        return
    if not isinstance(seasons, list) or not seasons:
        raise ValueError('seasons must be a nonempty list')
    for season in seasons:
        if not isinstance(season.get('name'), str):
            raise ValueError('Each season needs a name')
        _integer(season.get('days'), f"seasons.{season['name']}.days", 1)
        if type(season.get('temperature', 0)) is not int:
            raise ValueError(f"seasons.{season['name']}.temperature must be an integer")
        for key in ('growth', 'breeding'):
            _number(season.get(key, 1), f"seasons.{season['name']}.{key}", 0, 10)
    if sum(season['days'] for season in seasons) != c['time']['days_per_year']:
        raise ValueError('The days of the seasons must add up to time.days_per_year')


def _patches(c):
    for p in c['patches']:
        if p['terrain'] not in TERRAINS:
            raise ValueError(f'Unknown habitat {p["terrain"]}')
        for key in ('x', 'y', 'rx', 'ry'):
            _integer(p.get(key), key, 1 if key in ('rx', 'ry') else 0)
        if p['x'] >= c['width'] or p['y'] >= c['height']:
            raise ValueError('Habitat center is outside world')


def _resources(resources):
    for name in REQUIRED_RESOURCES:
        if name not in resources:
            raise ValueError(f'Missing physical resource: {name}')
    for name, r in resources.items():
        _integer(r.get('capacity'), name + '.capacity')
        _number(r.get('weight'), name + '.weight', 0, 1000)
        growth = r.get('growth', {})
        if growth.get('model') not in GROWTH_MODELS:
            raise ValueError(f'{name}.growth.model must be one of {GROWTH_MODELS}')
        if growth['model'] == 'constant':
            _integer(growth.get('amount'), name + '.growth.amount', 1)
        if growth['model'] == 'logistic':
            _number(growth.get('rate'), name + '.growth.rate', 0, 10)
            _number(growth.get('spread', 0), name + '.growth.spread', 0, 10_000)
            _number(growth.get('sprouting', 0), name + '.growth.sprouting', 0, 10_000)
        if 'need' in r:
            if r['need'] not in ('food', 'water'):
                raise ValueError('Invalid nutritional need')
            _integer(r.get('nutrition'), name + '.nutrition', 1)
        if 'shelf_life_days' in r:
            _number(r['shelf_life_days'], name + '.shelf_life_days', 0.01, 10_000)
        if 'preserves_into' in r and r['preserves_into'] not in resources:
            raise ValueError(f'{name}.preserves_into names unknown resource')
        if 'planting' in r:
            habitats = r['planting'].get('habitats')
            if not habitats or any(h not in TERRAINS or h == 'water' for h in habitats):
                raise ValueError(f'{name}.planting.habitats must list land terrains')
            if r['growth']['model'] != 'logistic':
                raise ValueError(f'{name} can be planted only if it grows (logistic growth)')


def _wildlife(c):
    for species, s in c['wildlife'].items():
        _integer(s.get('count'), species + '.count')
        _integer(s.get('carrying_capacity'), species + '.carrying_capacity', 1)
        _number(s.get('birth_rate'), species + '.birth_rate', 0, 10_000)
        _integer(s.get('hunters_required'), species + '.hunters_required', 1)
        _bundle(s['yield'], c['resources'], species + '.yield')
        if not s.get('habitat') or any(h not in TERRAINS or h == 'water' for h in s['habitat']):
            raise ValueError(f'{species}.habitat must list land terrains')
        if 'taming' in s:
            _bundle(s['taming'].get('food'), c['resources'], species + '.taming.food')
        if 'danger' in s:
            _number(s['danger'].get('chance'), species + '.danger.chance', 0, 1)
            _number(s['danger'].get('damage'), species + '.danger.damage', 0, 100)
        if 'predator' in s:
            predator = s['predator']
            _integer(predator.get('range'), species + '.predator.range', 1)
            _integer(predator.get('cooldown'), species + '.predator.cooldown', 1)
            _number(predator.get('damage'), species + '.predator.damage', 1, 100)


def _tools(c):
    for tool, t in c['tools'].items():
        if tool not in c['resources']:
            raise ValueError(f'Tool {tool} must also be listed as a resource (it is carried like one)')
        _bundle(t['materials'], c['resources'], tool + '.materials')
        for skill, boost in t.get('boosts', {}).items():
            if skill not in c['skills']:
                raise ValueError(f'{tool} boosts unknown skill {skill}')
            _number(boost, f'{tool}.boosts.{skill}', 0, 0.99)
        _number(t.get('carrying_bonus', 0), tool + '.carrying_bonus', 0, 1000)
        _number(t.get('break_chance'), tool + '.break_chance', 0, 1)
        for field, maximum in (('speed', 0.99), ('minimum_skills', 100)):
            for skill, amount in t.get(field, {}).items():
                if skill not in c['skills']:
                    raise ValueError(f'{tool} references unknown skill {skill}')
                _number(amount, f'{tool}.{field}.{skill}', 0, maximum)
    checked = set()

    def visit(tool, path):
        if tool in path:
            raise ValueError(f'Cyclic tool recipe at {tool}')
        if tool in checked:
            return
        for material in c['tools'][tool]['materials']:
            if material in c['tools']:
                visit(material, path | {tool})
        checked.add(tool)

    for tool in c['tools']:
        visit(tool, set())


def _illness(rule):
    if rule is None:
        return
    _integer(rule.get('interval'), 'illness.interval', 1)
    _number(rule.get('duration_days'), 'illness.duration_days', 0.01, 100)
    _number(rule.get('chance_per_day'), 'illness.chance_per_day', 0, 1)
    _number(rule.get('capability'), 'illness.capability', 0.01, 1)
    _number(rule.get('warmth_threshold'), 'illness.warmth_threshold', 0, 100)
    for key, high in (('immunity_days', 10_000), ('damage_per_day', 10_000), ('tending_shortens_days', 100)):
        _number(rule.get(key, 0), 'illness.' + key, 0, high)
    if 'contagion' in rule:
        _integer(rule['contagion'].get('radius'), 'illness.contagion.radius', 0)
        _number(rule['contagion'].get('chance_per_day'), 'illness.contagion.chance_per_day', 0, 1)


def _wounds(c):
    rule = c.get('wounds')
    if rule is None:
        return
    _numbers(rule, 'wounds', ('per_damage',), 0, 10)
    _numbers(rule, 'wounds', ('bleeding_per_day', 'healing_per_day', 'tended_healing_per_day'), 0, 10_000)
    _numbers(rule, 'wounds', ('festers_above', 'tend_amount'), 0, 100)
    _numbers(rule, 'wounds', ('capability_at_worst', 'self_tending'), 0, 1)
    _numbers(rule, 'wounds', ('tend_days',), 0.01, 100)
    _bundle(rule['tend_materials'], c['resources'], 'wounds.tend_materials')


def _keeping(c):
    for name, r in c['buildings'].items():
        _number(r.get('storage', 0), name + '.storage', 0, 100_000)
        _number(r.get('spoilage', 1), name + '.spoilage', 0, 1)
    if 'preservation' in c:
        _integer(c['preservation'].get('fuel_per_unit'), 'preservation.fuel_per_unit', 0)
        _integer(c['preservation'].get('maximum_batch'), 'preservation.maximum_batch', 1)
    if 'farming' in c:
        _number(c['farming'].get('tended_growth'), 'farming.tended_growth', 1, 100)
        _number(c['farming'].get('tended_days'), 'farming.tended_days', 0.01, 100)
    if 'herding' in c:
        _integer(c['herding'].get('home_range'), 'herding.home_range', 0)
        _integer(c['herding'].get('follow_range'), 'herding.follow_range', 1)


def _buildings(c):
    _number(c['carrying']['capacity'], 'carrying.capacity', 1, 10_000)
    _number(c['carrying']['infant_weight'], 'carrying.infant_weight', 0, 10_000)
    for name, r in c['buildings'].items():
        _bundle(r['materials'], c['resources'], name + '.materials')
        _integer(r.get('labor'), name + '.labor', 1)
        _integer(r.get('warmth'), name + '.warmth')
        if 'upgrades_from' in r and r['upgrades_from'] not in c['buildings']:
            raise ValueError('Unknown upgrade source')


def _survival(s):
    for key in ('food_decay_per_day', 'water_decay_per_day', 'cold_decay_per_day', 'warmth_recovery_per_day',
                'damage_per_day', 'healing_per_day', 'comfort_temperature', 'fire_radius', 'fire_warmth',
                'ticks_per_wood'):
        _integer(s.get(key), key, 1)
    for key in ('day_temperature', 'night_temperature'):
        if type(s.get(key)) is not int:
            raise ValueError('Temperature must be an integer')


def _life(life):
    _number(life['infant_until'], 'life.infant_until', 0, 100)
    _number(life['adult_age'], 'life.adult_age', YOUNGEST_ADULT, 100)
    for sex, (start, end) in life['fertility'].items():
        if start < YOUNGEST_ADULT or end < start:
            raise ValueError(f'life.fertility.{sex} must start at {YOUNGEST_ADULT} or later')
    _numbers(life, 'life', ('conception_chance', 'lactation_fertility', 'pregnancy_capability', 'child_capability_at_birth',
                            'capability_at_80', 'mortality_per_year_at_birth'), 0, 1)
    _numbers(life, 'life', ('pregnancy_days', 'pregnancy_noticed_after_days', 'pregnancy_visible_after_days',
                            'lactation_days', 'prime_until', 'mortality_doubling_years', 'remains_days'), 0.01, 10_000)
    _numbers(life, 'life', ('pregnancy_need_multiplier',), 1, 10)
    _numbers(life, 'life', ('birth_health_cost', 'nurse_food', 'nurse_water', 'nurse_cost'), 0, 100)


def _perception(p):
    _integer(p.get('minimum_radius'), 'minimum_radius', 1)
    _integer(p.get('maximum_radius'), 'maximum_radius', p['minimum_radius'])
    _number(p.get('distance_penalty'), 'distance_penalty', 0, 1)
    _number(p.get('sleeping_hearing'), 'sleeping_hearing', 0, 1)
    if 'clear_radius' in p:
        _integer(p['clear_radius'], 'clear_radius', 0)
    if 'darkness' in p:
        _number(p['darkness'].get('night_vision'), 'perception.darkness.night_vision', 0, 1)
        _integer(p['darkness'].get('fire_light_radius'), 'perception.darkness.fire_light_radius', 0)


def _skills(skills):
    for skill in REQUIRED_SKILLS:
        if skill not in skills:
            raise ValueError(f'Missing skill {skill}')
    for skill, rule in skills.items():
        _number(rule.get('initial'), skill + '.initial', 0, 100)
        _number(rule.get('minimum_success'), skill + '.minimum_success', 0, 1)
        _number(rule.get('maximum_success'), skill + '.maximum_success', rule['minimum_success'], 1)
        if rule['maximum_success'] >= 1:
            raise ValueError(f'{skill}.maximum_success must be below 1; no skill grants certainty')
        _number(rule.get('maximum_level', 100), skill + '.maximum_level', 1, 100)
        if rule['initial'] > rule.get('maximum_level', 100):
            raise ValueError(f'{skill}.initial exceeds its maximum_level')
        for key in ('success_learning', 'failure_learning'):
            _number(rule.get(key), f'{skill}.{key}', 0, 100)


def _action_rules(c):
    # Which actions exist is decided by commons/actions/registry.py; the service
    # checks that this table matches it. Here we check each entry is well formed.
    for action, rule in c['action_rules'].items():
        _integer(rule.get('duration'), action + '.duration', 1)
        if rule.get('skill') is not None and rule['skill'] not in c['skills']:
            raise ValueError(f'{action} uses unknown skill')
        _number(rule.get('minimum_age', 0), action + '.minimum_age', 0, 120)
    for action in ADULT_ONLY_ACTIONS:
        if c['action_rules'].get(action, {}).get('minimum_age', 0) < YOUNGEST_ADULT:
            raise ValueError(f'{action} is restricted to adults ({YOUNGEST_ADULT}+)')


# Optional mechanics: an action may be listed only if the section it relies on exists.
OPTIONAL_ACTION_NEEDS = {
    'preserve': ('preservation',),
    'cultivate': ('farming',),
    'tend': ('wounds', 'illness'),     # either one gives tending something to do
}


def _optional_actions(c):
    for action, sections in OPTIONAL_ACTION_NEEDS.items():
        if action in c['action_rules'] and not any(section in c for section in sections):
            raise ValueError(f'Action {action} needs config section {" or ".join(sections)}')
