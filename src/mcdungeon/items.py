"""The items MCDungeon can put in loot, shops and item frames.

An item is either a game item, by its id ('minecraft:iron_sword'), with the
game's stack size, or a special item by name:

* tables/items.txt -- game items with a special flag (Fortune Cookie, Written
  Book...), named in the file.
* tables/potions.txt, magic_items.txt, dye_colors.txt -- potions, enchanted items
  and dyed leather armour, built on a game item.
* tables/items/*.snbt -- complete items, as file_<file name>.

``byName`` finds either kind. Special names never hold a colon, so they
cannot be mistaken for ids.
"""

import os
import re
import sys

from mcworld import game
from mcdungeon import HOME
from mcdungeon import snbtfiles
from mcdungeon.snbtfiles import tagsfromfile
from mcdungeon.utils import TABLES

_items = {}


class ItemInfo (object):
    '''An item MCDungeon can put in loot.

    name       the item id for a game item, or the special item's name
    id         item id, e.g. 'minecraft:iron_sword'
    maxstack   the largest stack: the game's for the item, or 1 for a magic
               item
    ench       [(enchantment id, level), ...] always applied (magic items)
    p_effect   potion: either a potion id ('minecraft:strength') or a list of
               custom effects [(effect id, amplifier, duration), ...]
    flag       special handling: DYED, ENCH_BOOK, FORTUNE, PAINT, CRAFTING_RECIPE,
               WRITTEN, DUNGEON_FLAG, HIDE_EFFECTS, HIDE_PARTICLES, HIDE_ALL
    file       SNBT file holding the complete item
    '''

    def __init__(self, name, id, maxstack=64, ench=(), p_effect='',
                 customname='', flag='', flagparam='', lore='', file=''):
        self.name = str(name)
        self.id = id
        self.value = id     # Old name
        self.maxstack = int(maxstack)
        self.ench = list(ench)
        self.p_effect = p_effect
        self.customname = str(customname)
        self.flag = str(flag)
        self.flagparam = flagparam
        self.lore = str(lore)
        self.file = str(file)

    # Intentionally not printing lore
    def __str__(self):
        return 'Item: %s, ID: %s, MaxStack: %d, Ench: %s, PEff: %s, Name: %s, ' \
               'Flag: %s, FP: %s, File: %s' % (
                   self.name, self.id, self.maxstack, self.ench, self.p_effect,
                   self.customname, self.flag, self.flagparam, self.file)


def _find(filename):
    '''Prefer MCDungeon's own files, then the working directory.'''
    temp = os.path.join(HOME, filename)
    if os.path.isfile(temp):
        return temp
    if not os.path.isfile(filename):
        sys.exit('Cannot find %s' % filename)
    return filename


def _lines(filename):
    with open(_find(filename)) as f:
        for line in f.read().split('\n'):
            line = line.strip()
            if line and not line.startswith('#'):
                yield line


def parse_enchantments(text):
    '''"sharpness-5,smite-2" -> [('minecraft:sharpness', 5), ...]'''
    out = []
    for part in text.split(','):
        part = part.strip()
        if not part:
            continue
        name, level = part.rsplit('-', 1)
        out.append((game.check(name, game.ENCHANTMENTS, 'enchantment'), int(level)))
    return out


def _special_name(name):
    name = name.strip().lower()
    if not name or ':' in name:
        raise ValueError('a special item needs a name without a colon: %r' % name)
    return name


def LoadItems(filename=os.path.join(TABLES, 'items.txt')):
    '''Item Name,Item ID,Special Flag'''
    items = 0
    for line in _lines(filename):
        try:
            name, id, flag = [p.strip() for p in line.split(',')]
            name = _special_name(name)
            id = game.check(id, game.ITEMS, 'item')
            _items[name] = ItemInfo(name, id, game.max_stack(id), flag=flag)
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)
    print('Loaded', items, 'special items.')


# <name>:<base item>,<enchantment>-<level>,...[:<lore>[:<lore>...]]. The
# base item and the enchantments may be ids, with a colon in them.
_MAGIC = re.compile(r'''
    (?P<name>[^:]+):
    (?P<base>(?:[a-z0-9_.\-]+:)?[^,:]+),
    (?P<ench>(?:[a-z0-9_.\-]+:)?[a-z0-9_]+-\d+
             (?:\s*,\s*(?:[a-z0-9_.\-]+:)?[a-z0-9_]+-\d+)*)
    (?::(?P<lore>.*))?$''', re.VERBOSE)


def LoadMagicItems(filename=os.path.join(TABLES, 'magic_items.txt')):
    '''<name>:<base item name>,<enchantment>-<level>,...:<lore>:<lore>...'''
    items = 0
    for line in _lines(filename):
        try:
            m = _MAGIC.match(line)
            if m is None:
                raise ValueError('not <name>:<base item>,<enchantment>-<level>,...')
            customname = m.group('name')
            name = 'magic_' + _special_name(customname)
            ench, lore = m.group('ench'), m.group('lore') or ''
            base = byName(m.group('base'))
            if base is None:
                raise ValueError('unknown base item %r' % m.group('base'))
            _items[name] = ItemInfo(
                name,
                base.id,
                maxstack=1,
                ench=parse_enchantments(ench),
                customname=customname,
                flag=base.flag,
                flagparam=base.flagparam,
                p_effect=base.p_effect,
                lore=lore
            )
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)
    print('Loaded', items, 'magic items.')


def parse_potion(fields):
    '''Potion fields after the name: either a potion id, or one or more
    <effect>-<amplifier>-<duration> groups.'''
    if len(fields) == 1 and '-' not in fields[0]:
        return game.check(fields[0], game.POTIONS, 'potion')
    effects = []
    for f in fields:
        effect, amp, dur = f.rsplit('-', 2)
        effects.append((game.check(effect, game.EFFECTS, 'effect'), int(amp), int(dur)))
    return effects


def LoadPotions(filename=os.path.join(TABLES, 'potions.txt')):
    '''<name>,<effect>-<amplifier>-<duration>,...[,flag][,colour] or
    <name>,<potion id>[,flag]'''
    hexdigits = "abcdefABCDEF0123456789"
    items = 0
    for line in _lines(filename):
        try:
            s = line.split(',')
            name = s.pop(0)
            # Append section sign and r to name to reset style
            resetprefix = "§r"
            customname = name
            name = (name.lower())
            # Look for optional hex color and store in flagparam
            flagparam = ''
            if len(s[-1]) == 6 and all(c in hexdigits for c in s[-1]):
                flagparam = int(s.pop(), 16)
            # Look for optional flag
            flag = ''
            if s[-1] in ('HIDE_EFFECTS', 'HIDE_PARTICLES', 'HIDE_ALL'):
                flag = s.pop()
            p_effect = parse_potion(s)
            # Basic potions have their game name; custom ones get ours.
            shown = '' if isinstance(p_effect, str) else resetprefix + customname
            for prefix, base, suffix in (('', 'minecraft:potion', ''),
                                         ('', 'minecraft:tipped_arrow', ' Arrow'),
                                         ('splash ', 'minecraft:splash_potion', ''),
                                         ('lingering ', 'minecraft:lingering_potion', '')):
                key = _special_name(prefix + name + (' arrow' if suffix else ''))
                label = shown and (resetprefix + prefix.title() + customname + suffix)
                _items[key] = ItemInfo(key, base, maxstack=game.max_stack(base),
                                       p_effect=p_effect, flag=flag, flagparam=flagparam,
                                       customname=label)
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)
    print('Loaded', items, 'custom potions.')


def LoadDyedArmour(filename=os.path.join(TABLES, 'dye_colors.txt')):
    '''<colour name>:<hex colour>'''
    # leather armour, named as in the game
    arms = [('leather cap', 'minecraft:leather_helmet'),
            ('leather tunic', 'minecraft:leather_chestplate'),
            ('leather pants', 'minecraft:leather_leggings'),
            ('leather boots', 'minecraft:leather_boots')]
    items = 0
    for line in _lines(filename):
        try:
            colorname, colorval = line.split(':')
            for arm, arm_id in arms:
                name = _special_name('%s %s' % (colorname, arm))
                _items[name] = ItemInfo(name, arm_id, maxstack=game.max_stack(arm_id),
                                        flag='DYED', flagparam=int(colorval, 16))
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)
    print('Loaded', items, 'dye colors.')


def LoadItemFiles(dirname=os.path.join(TABLES, 'items')):
    '''Every .snbt file in dirname, as file_<name>.'''
    # Test which path to use. If the path can't be found
    # just don't load any items.
    if os.path.isdir(os.path.join(HOME, dirname)):
        item_path = os.path.join(HOME, dirname)
    elif os.path.isdir(dirname):
        item_path = dirname
    else:
        print('Could not find the items folder!')
        return
    items_count = 0
    for item in sorted(os.listdir(item_path)):
        stem, ext = os.path.splitext(item)
        if ext != snbtfiles.EXTENSION:
            continue
        # SomeItem.snbt would be referenced in loot as file_someitem
        name = 'file_' + stem.lower()
        full_path = os.path.join(item_path, item)
        # Load the file and do some basic validation
        try:
            item_nbt = tagsfromfile(full_path)
            item_id = game.check(str(item_nbt['id']), game.ITEMS, 'item')
        except Exception as e:
            print('%s is an invalid item (%s)! Skipping.' % (item, e))
            continue
        _items[name] = ItemInfo(name, item_id, maxstack=game.max_stack(item_id),
                                file=full_path)
        items_count += 1
    print('Loaded', items_count, 'items from item files.')


_game_items = {}


def byName(name):
    '''The ItemInfo for a game item id ('minecraft:torch') or a special
    item's name ('fortune cookie'), or None.'''
    name = name.strip().lower()
    item = _items.get(name) or _game_items.get(name)
    if item is None and ':' in name and name in game.ITEMS:
        item = _game_items[name] = ItemInfo(name, name, game.max_stack(name))
    if item is None:
        print('Unknown item:', name)
    return item

LoadItems()
LoadItemFiles()
