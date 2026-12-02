'''Builders for Minecraft 26.3 NBT: items, text, entities, block entities.

The layouts here follow what Minecraft 26.3 itself writes, as read back
from worlds the game saved. Names are checked against the game's registries
(mcworld.game).
'''

import random

from mcworld import game, nbt

Byte, Short, Int, Long = nbt.Byte, nbt.Short, nbt.Int, nbt.Long
Float, Double, String = nbt.Float, nbt.Double, nbt.String
Compound, List, IntArray = nbt.Compound, nbt.List, nbt.IntArray

# Dye colours in the order of Minecraft 1.12's dye (banner) colour numbers,
# which MCDungeon's flag designs and colour schemes still use.
DYE_COLOURS = ('black', 'red', 'green', 'brown', 'blue', 'purple', 'cyan', 'light_gray',
               'gray', 'pink', 'lime', 'yellow', 'light_blue', 'magenta', 'orange', 'white')

# 1.12 banner pattern codes -> 26.3 pattern ids (from the game's upgrade).
BANNER_PATTERNS = {
    'b': 'base', 'bl': 'square_bottom_left', 'br': 'square_bottom_right',
    'tl': 'square_top_left', 'tr': 'square_top_right', 'bs': 'stripe_bottom',
    'ts': 'stripe_top', 'ls': 'stripe_left', 'rs': 'stripe_right', 'cs': 'stripe_center',
    'ms': 'stripe_middle', 'drs': 'stripe_downright', 'dls': 'stripe_downleft',
    'ss': 'small_stripes', 'cr': 'cross', 'sc': 'straight_cross', 'ld': 'diagonal_left',
    'rd': 'diagonal_up_right', 'lud': 'diagonal_up_left', 'rud': 'diagonal_right',
    'mc': 'circle', 'mr': 'rhombus', 'vh': 'half_vertical', 'hh': 'half_horizontal',
    'vhr': 'half_vertical_right', 'hhb': 'half_horizontal_bottom', 'bo': 'border',
    'cbo': 'curly_border', 'gra': 'gradient', 'gru': 'gradient_up', 'bri': 'bricks',
    'sku': 'skull', 'cre': 'creeper', 'flo': 'flower', 'moj': 'mojang',
    'bt': 'triangle_bottom', 'tt': 'triangle_top', 'bts': 'triangles_bottom',
    'tts': 'triangles_top',
}

def dye_colour(c):
    '''A dye colour name from a name or a 1.12 dye number.'''
    if isinstance(c, str):
        if c not in DYE_COLOURS:
            raise ValueError('Unknown dye colour %r' % c)
        return c
    return DYE_COLOURS[int(c) % 16]


# --- text components ---

def text(value):
    '''A text component as stored in 26.3 NBT. Plain strings stay strings;
    dicts and lists in the JSON text component shape become compounds and
    lists.'''
    if isinstance(value, str):
        return String(value)
    if isinstance(value, dict):
        out = Compound()
        for k, v in value.items():
            if k in ('extra', 'with'):
                out[k] = List([_text_part(x) for x in v], subtype=Compound)
            elif isinstance(v, bool):
                out[k] = Byte(1 if v else 0)
            elif isinstance(v, int):
                out[k] = Int(v)
            elif isinstance(v, (dict, list)):
                out[k] = text(v)
            else:
                out[k] = String(str(v))
        return out
    if isinstance(value, list):
        return List([_text_part(x) for x in value], subtype=Compound)
    raise TypeError('Not a text component: %r' % (value,))


def _text_part(v):
    # Lists of text components hold compounds; plain strings are wrapped.
    t = text(v)
    return t if isinstance(t, Compound) else Compound({'text': t})


def text_list(values):
    '''A list of text components (lore lines, sign messages): plain strings
    if every entry is a plain string, otherwise all compounds.'''
    parts = [text(v) for v in values]
    if all(isinstance(p, String) for p in parts):
        return List(parts, subtype=String)
    return List([p if isinstance(p, Compound) else Compound({'text': p}) for p in parts],
                subtype=Compound)


# --- items ---

def item(item_id, count=1, components=None, slot=None):
    '''An item stack. ``components`` maps component names (with or without
    the minecraft: prefix) to tags.'''
    tag = Compound({'id': String(game.check(item_id, game.ITEMS, 'item')), 'count': Int(count)})
    if components:
        tag['components'] = Compound({game.qualify(k): v for k, v in components.items()})
    if slot is not None:
        tag['Slot'] = Byte(slot)
    return tag


def components(tag):
    '''The components compound of an item, created if missing.'''
    return tag.setdefault('components', Compound())


def enchantments(levels):
    '''{'sharpness': 3, ...} -> an enchantments component.'''
    return Compound({game.check(k, game.ENCHANTMENTS, 'enchantment'): Int(v)
                     for k, v in levels.items()})


def effect(effect_id, amplifier=0, duration=600, show_particles=True):
    '''A status effect, as in potion_contents.custom_effects and a mob's
    active_effects.'''
    e = Compound({'id': String(game.check(effect_id, game.EFFECTS, 'effect')),
                  'amplifier': Byte(amplifier), 'duration': Int(duration)})
    if not show_particles:
        # Keep the effect icon visible even when the particles are hidden.
        e['show_particles'] = Byte(0)
        e['show_icon'] = Byte(1)
    return e


def banner_patterns(patterns):
    '''[(colour, pattern), ...] with 1.12 dye numbers or colour names and
    1.12 pattern codes or pattern ids -> a banner_patterns list.'''
    out = List(subtype=Compound)
    for colour, pattern in patterns:
        pid = BANNER_PATTERNS.get(pattern, pattern)
        out.append(Compound({'pattern': String(game.check(pid, game.BANNER_PATTERNS, 'banner pattern')),
                             'color': String(dye_colour(colour))}))
    return out


def written_book(title, author, pages, generation=0):
    '''A written_book_content component. ``pages`` are text components.'''
    return Compound({
        'title': Compound({'raw': String(title[:32])}),
        'author': String(author),
        'generation': Int(generation),
        'pages': List([Compound({'raw': text(p)}) for p in pages], subtype=Compound),
    })


# --- entities ---

def uuid():
    '''A random UUID as the 4-int array entities use.'''
    return IntArray([random.getrandbits(32) - (1 << 31) for _ in range(4)])


def entity(entity_id, pos, rotation=(0.0, 0.0), **fields):
    '''An entity. ``pos`` is (x, y, z); ``rotation`` is (yaw, pitch).
    Extra keyword fields must already be NBT tags.'''
    tag = Compound({
        'id': String(game.check(entity_id, game.ENTITY_TYPES, 'entity type')),
        'Pos': List([Double(float(pos[0])), Double(float(pos[1])), Double(float(pos[2]))]),
        'Motion': List([Double(0.0), Double(0.0), Double(0.0)]),
        'Rotation': List([Float(float(rotation[0])), Float(float(rotation[1]))]),
        'UUID': uuid(),
    })
    tag.update(fields)
    return tag


def equipment(**slots):
    '''equipment compound: mainhand, offhand, head, chest, legs, feet, body,
    saddle -> item stacks (None entries are skipped).'''
    return Compound({k: v for k, v in slots.items() if v is not None})


def drop_chances(**slots):
    return Compound({k: Float(v) for k, v in slots.items()})


def villager_data(profession, level=1, biome='plains'):
    return Compound({
        'profession': String(game.check(profession, game.VILLAGER_PROFESSIONS, 'villager profession')),
        'level': Int(level),
        'type': String(game.check(biome, game.VILLAGER_TYPES, 'villager type')),
    })


# --- block entities ---

def block_entity(be_id, pos, **fields):
    '''A block entity at absolute or dungeon coordinates ``pos``.'''
    tag = Compound({'id': String(game.qualify(be_id)),
                    'x': Int(pos[0]), 'y': Int(pos[1]), 'z': Int(pos[2])})
    tag.update(fields)
    return tag


def spawner(pos, spawn_entity, SpawnCount=4, SpawnRange=4, Delay=0, MinSpawnDelay=200,
            MaxSpawnDelay=800, MaxNearbyEntities=6, RequiredPlayerRange=16):
    '''A mob spawner. ``spawn_entity`` is the entity compound to spawn (at
    least an id).'''
    return block_entity('mob_spawner', pos,
                        SpawnData=Compound({'entity': spawn_entity}),
                        SpawnCount=Short(SpawnCount), SpawnRange=Short(SpawnRange),
                        Delay=Short(Delay), MinSpawnDelay=Short(MinSpawnDelay),
                        MaxSpawnDelay=Short(MaxSpawnDelay),
                        MaxNearbyEntities=Short(MaxNearbyEntities),
                        RequiredPlayerRange=Short(RequiredPlayerRange))


def sign(pos, lines, glowing=False, colour='black'):
    '''A sign with up to four lines of text on the front.'''
    lines = list(lines)[:4] + [''] * (4 - len(list(lines)[:4]))
    side = Compound({'messages': text_list(lines), 'color': String(colour),
                     'has_glowing_text': Byte(1 if glowing else 0)})
    blank = Compound({'messages': text_list(['', '', '', '']), 'color': String('black'),
                      'has_glowing_text': Byte(0)})
    return block_entity('sign', pos, front_text=side, back_text=blank, is_waxed=Byte(0))


# Facing bytes: a painting's 2D direction, and an item frame's 3D one.
FACING_2D = {'S': 0, 'W': 1, 'N': 2, 'E': 3}
FACING_3D = {'S': 3, 'W': 4, 'N': 2, 'E': 5}


def set_equipment(entity_tag, items=None, chances=None):
    '''Merge {slot: item} and {slot: drop chance} into an entity's
    equipment and drop_chances. Empty slots (None or {}) are skipped.'''
    if items:
        eq = entity_tag.setdefault('equipment', Compound())
        for slot, it in items.items():
            if it:
                eq[slot] = it
    if chances:
        dc = entity_tag.setdefault('drop_chances', Compound())
        for slot, c in chances.items():
            if c is not None:
                dc[slot] = Float(c)
