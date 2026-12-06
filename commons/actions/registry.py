"""Every action that exists, gathered from the action modules.

To add an action: write `perform(attempt) -> Result` in the module for its kind
of activity, list it in that module's ACTIONS, and add its timing to
config action_rules. Nothing else needs changing.

Actions in OPTIONAL belong to mechanics a world may leave out (storage,
farming, herding, care). A world whose action_rules omit one simply does not
have that action, so worlds made before it existed keep working unchanged.
"""
from . import care, conflict, crafting, family, husbandry, labor, movement, shelter, sharing, speech, storage, upkeep

MODULES = (movement, labor, crafting, shelter, sharing, conflict, speech, family, upkeep,
           storage, husbandry, care)
ACTIONS = {action.name: action for module in MODULES for action in module.ACTIONS}
OPTIONAL = {action.name for module in (storage, husbandry, care) for action in module.ACTIONS}


def check_config(config):
    """The config's action_rules must describe every core action, and only actions that exist."""
    configured, existing = set(config['action_rules']), set(ACTIONS)
    missing, extra = sorted(existing - OPTIONAL - configured), sorted(configured - existing)
    if missing or extra:
        raise ValueError(f'action_rules mismatch; missing: {missing}, unknown: {extra}')
