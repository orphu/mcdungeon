import inspect
import os
import sys

import materials
from mcworld import game
import snbtfiles
from snbtfiles import tagsfromfile

_items = {}


class ItemInfo (object):
    '''An item MCDungeon can put in loot.

    id         26.3 item id, e.g. 'minecraft:iron_sword'
    ench       [(enchantment id, level), ...] always applied (magic items)
    p_effect   potion: either a potion id ('minecraft:strength') or a list of
               custom effects [(effect id, amplifier, duration), ...]
    flag       special handling: DYED, ENCH_BOOK, FORTUNE, PAINT, RECIPE,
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
    '''Prefer files next to the program, then the working directory.'''
    temp = os.path.join(sys.path[0], filename)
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


def LoadItems(filename='items.txt'):
    '''Item Name,Item ID,Maximum Stack Size[,Special Flag]'''
    items = 0
    for line in _lines(filename):
        try:
            parts = line.split(',')
            if len(parts) == 4:
                name, id, maxstack, flag = parts
            else:
                name, id, maxstack = parts
                flag = ''
            name = name.lower()
            id = game.check(id, game.ITEMS, 'item')
            _items[name] = ItemInfo(name, id, maxstack, flag=flag)
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)

    # Now import items from materials
    for material, obj in inspect.getmembers(materials):
        if (
            isinstance(obj, materials.Material) and
            obj.item is not None and
            obj.name not in _items
        ):
            _items[obj.name] = ItemInfo(obj.name, obj.item, obj.stack)
            items += 1
    print('Loaded', items, 'items.')


def LoadMagicItems(filename='magic_items.txt'):
    '''<name>:<base item name>,<enchantment>-<level>,...:<lore>:<lore>...'''
    items = 0
    for line in _lines(filename):
        try:
            if line.count(':') == 1:
                name, stuff = line.split(':')
                lore = ''
            else:
                name, stuff, lore = line.split(':', 2)
            item, ench = stuff.split(',', 1)
            customname = name
            name = 'magic_%s' % (name.lower())
            base = _items[item.lower()]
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


def LoadPotions(filename='potions.txt'):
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
            for prefix, base, stack, suffix in (('', 'water bottle', 1, ''),
                                                ('', 'tipped arrow', 64, ' Arrow'),
                                                ('splash ', 'splash water bottle', 1, ''),
                                                ('lingering ', 'lingering water bottle', 1, '')):
                key = prefix + name + (' arrow' if suffix else '')
                label = shown and (resetprefix + prefix.title() + customname + suffix)
                _items[key] = ItemInfo(key, _items[base].id, maxstack=stack,
                                       p_effect=p_effect, flag=flag, flagparam=flagparam,
                                       customname=label)
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)
    print('Loaded', items, 'custom potions.')


def LoadDyedArmour(filename='dye_colors.txt'):
    '''<colour name>:<hex colour>'''
    # leather armour types
    arms = ['leather helmet',
            'leather chestplate',
            'leather leggings',
            'leather boots']
    items = 0
    for line in _lines(filename):
        try:
            colorname, colorval = line.split(':')
            for arm in arms:
                name = '%s %s' % (colorname.lower(), _items[arm].name)
                _items[name] = ItemInfo(name, _items[arm].id, maxstack=1,
                                        flag='DYED', flagparam=int(colorval, 16))
            items += 1
        except Exception as e:
            print("Error reading line:", e)
            print("Line: ", line)
    print('Loaded', items, 'dye colors.')


def LoadItemFiles(dirname='items'):
    '''Every .snbt file in dirname, as file_<name>.'''
    # Test which path to use. If the path can't be found
    # just don't load any items.
    if os.path.isdir(os.path.join(sys.path[0], dirname)):
        item_path = os.path.join(sys.path[0], dirname)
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


def byName(name):
    try:
        return _items[name]
    except:
        print('Unknown item:', name)
        return None

LoadItems()
LoadItemFiles()
