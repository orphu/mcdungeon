"""Game registries for the recommended Minecraft version (see mcworld.version).

Generated from the server jar by tools/gen_game_data.py into
mcworld/data/game.json: items (with their English names), enchantments,
potions, effects, entity types, villager professions and types, painting
variants, banner patterns, recipes with their types, and biomes with their
tags. Ids are namespaced; ``qualify`` adds 'minecraft:' when missing.
"""

import json
import os

from .version import RECOMMENDED_GAME_VERSION

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'game.json')
with open(_DATA) as _f:
    _GAME = json.load(_f)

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
RECIPES = _GAME['recipes']          # id -> type
# Recipe types made at a crafting table that a recipe book shows, so a
# knowledge book can teach them.
CRAFTING_RECIPE_TYPES = frozenset((
    'minecraft:crafting_shaped', 'minecraft:crafting_shapeless',
    'minecraft:crafting_transmute', 'minecraft:crafting_dye'))
CRAFTING_RECIPES = tuple(sorted(r for r, t in RECIPES.items() if t in CRAFTING_RECIPE_TYPES))
BIOMES = _GAME['biomes']            # id -> {temperature, precipitation}
BIOME_TAGS = {t: frozenset(b) for t, b in _GAME['biome_tags'].items()}


def qualify(name):
    """'stone' -> 'minecraft:stone'; namespaced names are unchanged."""
    name = name.strip().lower()
    return name if ':' in name else 'minecraft:' + name


def item_name(item_id):
    """The item's English name in the game, e.g. 'Golden Sword'."""
    return ITEMS[qualify(item_id)].get('name')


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
        raise UnknownName('Unknown %s %r (Minecraft %s)' % (what, name, RECOMMENDED_GAME_VERSION))
    return q


def biomes(spec):
    """The biomes named by ``spec``: a comma-separated string or a list of
    biome names ('desert') and biome tags ('#is_ocean'). Names may leave out
    'minecraft:'. Raises UnknownName for anything the game does not have."""
    if isinstance(spec, str):
        spec = spec.split(',')
    out = set()
    for ref in spec:
        ref = ref.strip()
        if not ref:
            continue
        if ref.startswith('#'):
            tag = qualify(ref[1:])
            if tag not in BIOME_TAGS:
                raise UnknownName('Unknown biome tag %r (Minecraft %s)' % (ref, RECOMMENDED_GAME_VERSION))
            out |= BIOME_TAGS[tag]
        else:
            out.add(check(ref, BIOMES, 'biome'))
    return frozenset(out)


def is_snowy(biome):
    """True if snow falls in ``biome`` (at its base temperature)."""
    b = BIOMES.get(qualify(biome)) if biome else None
    return bool(b and b['precipitation'] and b['temperature'] < 0.15)
