"""Game registries for the target Minecraft version.

Generated from the server jar by tools/gen_game_data.py into
mcworld/data/game.json: items, enchantments, potions, effects, entity types,
villager professions and types, painting variants, banner patterns and
recipes. Ids are namespaced; ``qualify`` adds 'minecraft:' when missing.
"""

import json
import os

from .version import DATA_VERSION, GAME_VERSION

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'game.json')
with open(_DATA) as _f:
    _GAME = json.load(_f)
assert (_GAME['game_version'], _GAME['data_version']) == (GAME_VERSION, DATA_VERSION), \
    'mcworld/data/game.json is for %s, but mcworld targets %s' % (_GAME['game_version'], GAME_VERSION)

ITEMS = _GAME['items']
ENCHANTMENTS = _GAME['enchantments']
MINING_TOOLS = frozenset(_GAME['mining_tools'])
POTIONS = frozenset(_GAME['potions'])
EFFECTS = frozenset(_GAME['effects'])
ENTITY_TYPES = frozenset(_GAME['entity_types'])
VILLAGER_PROFESSIONS = frozenset(_GAME['villager_professions'])
VILLAGER_TYPES = frozenset(_GAME['villager_types'])
PAINTING_VARIANTS = _GAME['painting_variants']   # id -> [width, height]
BANNER_PATTERNS = frozenset(_GAME['banner_patterns'])
RECIPES = frozenset(_GAME['recipes'])


def qualify(name):
    """'stone' -> 'minecraft:stone'; namespaced names are unchanged."""
    name = name.strip().lower()
    return name if ':' in name else 'minecraft:' + name


def is_item(item_id):
    return qualify(item_id) in ITEMS


def max_stack(item_id):
    return ITEMS[qualify(item_id)]['stack']


def enchantability(item_id):
    """The item's enchantability, or 0 if an enchanting table cannot
    enchant it."""
    return ITEMS.get(qualify(item_id), {}).get('enchantable', 0)


def durability(item_id):
    """Maximum damage the item can take, or 0 if it has no durability."""
    return ITEMS.get(qualify(item_id), {}).get('durability', 0)


class UnknownName(ValueError):
    pass


def check(name, registry, what):
    """Qualify ``name`` and make sure it is in ``registry``."""
    q = qualify(name)
    if q not in registry:
        raise UnknownName('Unknown %s %r (Minecraft %s)' % (what, name, GAME_VERSION))
    return q
