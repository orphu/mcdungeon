import random
import math
import sys

from mcdungeon import cfg
from mcdungeon import items
from mcdungeon import mctags
from mcdungeon import utils
from mcworld import game

# Enchantments come from the game's own definitions (mcworld/data/game.json):
# weights, the enchanting cost range for each level, which items each one
# applies to and which ones exclude each other.
ENCHANTMENTS = game.ENCHANTMENTS

# Weapon enchantments, which the extended and zistonian enchant systems also
# allow on other items.
WEAPON_ENCHANTMENTS = ('minecraft:sharpness', 'minecraft:smite',
                       'minecraft:bane_of_arthropods', 'minecraft:knockback',
                       'minecraft:fire_aspect', 'minecraft:looting')

_level_name = {1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V'}

_BOOKS = ('minecraft:book', 'minecraft:enchanted_book')
_ENCHANTABLE_SOMEHOW = set()
for _e in ENCHANTMENTS.values():
    _ENCHANTABLE_SOMEHOW.update(_e['supported'])


def enchantment_name(ench):
    '''"minecraft:bane_of_arthropods" -> "Bane Of Arthropods"'''
    return ench.split(':', 1)[-1].replace('_', ' ').title()


def level_range(ench, level):
    '''(lowest, highest) modified enchanting level that gives ``level``.'''
    info = ENCHANTMENTS[ench]
    lo = info['min_cost'][0] + info['min_cost'][1] * (level - 1)
    hi = info['max_cost'][0] + info['max_cost'][1] * (level - 1)
    return lo, hi


def applies(ench, item_id, system=None):
    '''Can ``ench`` appear on ``item_id`` under the enchant system?

    table       what an enchanting table offers for the item
    table+book  everything an anvil allows, including treasure enchantments
    extended    table+book, and weapon enchantments on mining tools too
    zistonian   extended, and weapon enchantments on items that normally
                cannot be enchanted at all
    anything    any enchantment on any item'''
    system = system or cfg.enchant_system
    info = ENCHANTMENTS[ench]
    if system == 'anything':
        return True
    if item_id in _BOOKS:
        return info['table'] if system == 'table' else True
    if system == 'table':
        return info['table'] and item_id in info.get('primary', info['supported'])
    ok = item_id in info['supported']
    if system in ('extended', 'zistonian') and ench in WEAPON_ENCHANTMENTS:
        ok = ok or item_id in game.MINING_TOOLS
        if system == 'zistonian' and item_id not in _ENCHANTABLE_SOMEHOW:
            ok = True
    return ok


_maxtier = -1
_master_loot = {}


class Loot (object):
    '''One stack of loot. ``enchantments`` is [(enchantment id, level), ...].'''

    def __init__(self, slot, count, id, enchantments=(), p_effect='',
                 customname='', flag='', flagparam='', lore='', file=''):
        self.slot = slot
        self.id = id
        self.value = id
        self.count = count
        self.enchantments = list(enchantments)
        self.p_effect = p_effect
        self.customname = customname
        self.flag = flag
        self.flagparam = flagparam
        self.lore = lore
        self.file = file

    @classmethod
    def of(cls, item, count=1, slot=None, enchantments=None, customname=None):
        '''A stack of an ItemInfo.'''
        return cls(slot, count, item.id,
                   item.ench if enchantments is None else enchantments,
                   item.p_effect,
                   item.customname if customname is None else customname,
                   item.flag, item.flagparam, item.lore, item.file)

    # Intentionally not printing lore
    def __str__(self):
        return 'Slot: %s, ID: %s, Cnt: %d, E: %s, PE: %s, N: %s, F: %s, FP: %s, File: %s' % (
            self.slot, self.id, self.count, self.enchantments, self.p_effect,
            self.customname, self.flag, self.flagparam, self.file)


def Load():
    print('Reading loot tables...')
    global _maxtier

    while (cfg.parser.has_section('tier%d' % (_maxtier + 1))):
        _maxtier += 1
        tiername = 'tier%d' % (_maxtier)
        # print 'Reading loot table for:',tiername
        loots = cfg.parser.items(tiername)
        _master_loot[tiername] = {}
        thistable = _master_loot[tiername]
        num = 0
        for line in loots:
            try:
                chance, minmax, enchant = [x.strip()
                                           for x in line[1].split(',')]
                minimum = minmax.split('-')[0]
                maximum = minmax.split('-')[-1]
            except:
                print('WARNING: Cannot parse loot table entry around line:')
                print('  {}: {} (skipping...)'.format(
                    line[0],
                    line[1]
                ))
                continue

            ilist = []
            for i in line[0].split(','):
                thisitem = items.byName(i.strip())
                if thisitem is None:
                    print('ERROR: Tried to reference loot that does not exist.')
                    sys.exit()
                ilist.append(items.byName(i.strip()))
            thistable[num] = dict([
                ('item', ilist),
                ('chance', int(chance)),
                ('min', int(minimum)),
                ('max', int(maximum)),
                ('ench', enchant)
            ])
            num += 1



def rollLoot(tier, level):
    tiername = 'tier%s' % (tier)
    slot = 0
    for key, loot in list(_master_loot[tiername].items()):
        if (loot['chance'] >= random.randint(1, 100)):
            amount = random.randint(loot['min'], loot['max'])
            item = random.choice(loot['item'])

            enchantments = []
            if item.name.startswith('magic_'):
                ench_level = 0
                enchantments = list(item.ench)
            elif 'level*' in loot['ench']:
                ench_level = int(
                    level * float(loot['ench'].split('level*')[-1]))
                ench_level = max(1, ench_level)
            elif '-' in loot['ench']:
                min_ench = int(loot['ench'].split('-')[0])
                max_ench = int(loot['ench'].split('-')[-1])
                ench_level = random.randint(min_ench, max_ench)
            else:
                try:
                    ench_level = int(loot['ench'])
                except:
                    ench_level = 0

            # Always treat enchantment items as stacks of 1
            if ench_level > 0:
                maxstack = 1
            else:
                maxstack = item.maxstack

            while (amount > 0):
                if (amount > maxstack):
                    thisamount = maxstack
                    amount -= maxstack
                else:
                    thisamount = amount
                    amount = 0
                if (slot < 27):
                    # Roll the enchantments after creating the stack
                    # This way each stack gets different enchantments
                    if ench_level > 0:
                        enchantments = list(enchant(item, ench_level))
                    yield Loot.of(item, thisamount, slot, enchantments)
                    slot += 1


def enchant(item, level, debug=False):
    '''Roll enchantments for an item (an ItemInfo or item name) at an
    enchanting level. Yields (enchantment id, level) pairs.

    Follows the shape of the game's enchanting: the level is modified by the
    item's enchantability, every applicable enchantment whose cost range
    contains the modified level is a candidate at the highest level that
    fits, and enchantments are picked by weight, each pick halving the level
    and making another pick less likely.'''
    if isinstance(item, str):
        item = items.byName(item)
    item_id = item.id

    # Items an enchanting table cannot enchant still get a little.
    enchantability = max(game.enchantability(item_id), 1)

    # Modify the enchantment level
    # Step 1 = level plus random 0 - enchantability plus one
    mlevel = level + random.triangular(0, enchantability) + 1
    # Step 2 = vary by +- 25%
    mlevel = int(mlevel * random.triangular(0.75, 1.25) + .5)

    # Gather a list of possible enchantments and levels
    enchantments = {}
    prob = []
    for ench, info in sorted(ENCHANTMENTS.items()):
        if not applies(ench, item_id):
            continue
        for lvl in range(info['max_level'], 0, -1):
            lo, hi = level_range(ench, lvl)
            if lo <= mlevel <= hi:
                enchantments[ench] = lvl
                prob.append((ench, info['weight']))
                break

    # Item did not result in any enchantments
    if len(enchantments) == 0:
        return

    if debug is True:
        print('Enchanting', item.name)
        print('Enchantability =', enchantability)
        print('Modified level:', '(', level, ') ~=', mlevel)
        for k, v in list(enchantments.items()):
            print('\t', enchantment_name(k), _level_name.get(v, v), '@', ENCHANTMENTS[k]['weight'])

    # Pick some enchantments
    final = {}
    while True:
        # Pick one.
        ench = utils.weighted_choice(prob)
        # Add it.
        final[ench] = enchantments[ench]
        # Remove it, and anything it cannot be combined with, so we don't
        # pick them again.
        excluded = set(ENCHANTMENTS[ench].get('exclusive', ())) | {ench}
        prob = [p for p in prob
                if p[0] not in excluded and ench not in ENCHANTMENTS[p[0]].get('exclusive', ())]
        # Abort if we ran out of enchantments
        if len(prob) == 0:
            break
        # Check for additional enchantments
        mlevel //= 2
        if random.randint(1, 50) > mlevel + 1:
            break

    if debug is True:
        print('Final enchantments')
        for k, v in list(final.items()):
            print('\t', enchantment_name(k), _level_name.get(v, v))

    for k, v in list(final.items()):
        yield (k, v)


def enchant_tags(item, level, debug=False):
    '''An enchantments component for a random roll.'''
    return mctags.enchantments(dict(enchant(item, level, debug)))


def print_enchant(item, level, debug=True):
    for ench, lvl in enchant(item, level, debug):
        if debug is not True:
            print(enchantment_name(ench), _level_name.get(lvl, lvl))
