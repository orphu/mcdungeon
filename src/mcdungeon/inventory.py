import os
import sys
import random
import textwrap

from mcdungeon import HOME
from mcdungeon import cfg
from mcdungeon import mapstore
from mcdungeon import loottable
from mcdungeon import items
from mcdungeon import mctags
from mcdungeon.mctags import Byte, Compound, Int, List, String
from mcdungeon.utils import topheavy_random, converttoordinal, random_line_from_file
from mcdungeon.snbtfiles import tagsfromfile
from mcworld import game

# Components that HIDE_EFFECTS / HIDE_ALL hide from the tooltip, when present.
_HIDEABLE = ('minecraft:enchantments', 'minecraft:stored_enchantments',
             'minecraft:potion_contents', 'minecraft:attribute_modifiers',
             'minecraft:unbreakable', 'minecraft:fireworks', 'minecraft:firework_explosion',
             'minecraft:dyed_color', 'minecraft:banner_patterns')


class new:

    def __init__(self, mapstore):
        self.mapstore = mapstore
        self.flag = {'base': 'white', 'patterns': []}

        # Make a list of all the txt files in the books directory
        if os.path.isdir(os.path.join(HOME, cfg.dir_books)):
            self.book_path = os.path.join(HOME, cfg.dir_books)
        elif os.path.isdir(cfg.dir_books):
            self.book_path = cfg.dir_books
        else:
            self.book_path = ''
        self.booklist = []
        if self.book_path != '':
            for file in os.listdir(self.book_path):
                if (str(file.lower()).endswith(".txt") and
                        file.lower() != "readme.txt"):
                    self.booklist.append(file)

        self.valid_characters = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ!\"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~ "

        # Make a list of all paintings
        if os.path.isdir(os.path.join(HOME, cfg.dir_paintings)):
            self.paint_path = os.path.join(HOME, cfg.dir_paintings)
        elif os.path.isdir(cfg.dir_paintings):
            self.paint_path = cfg.dir_paintings
        else:
            self.paint_path = ''
        # Make a list of all the pairs of dat and txt files in the paintings
        # directory
        self.paintlist = []
        if self.paint_path != '':
            for file in os.listdir(self.paint_path):
                if str(file.lower()).endswith(".dat"):
                    if os.path.isfile(os.path.join(self.paint_path, file[:-3] + 'txt')):
                        self.paintlist.append(file[:-4])

    def loadrandbooktext(self):
        # No books? Give a book and quill instead
        if len(self.booklist) == 0:
            return mctags.item('writable_book')
        # Open the book's text file
        bookfile = open(os.path.join(self.book_path, random.choice(self.booklist)))
        bookdata = bookfile.read().splitlines()
        bookfile.close()
        # Prevent unusual characters from being used with filter
        author = ''.join(x for x in bookdata.pop(0) if x in self.valid_characters)
        title = ''.join(x for x in bookdata.pop(0) if x in self.valid_characters)
        # Slice the pages at 50 and the page text at 256 to match minecraft
        # limits
        pages = [''.join(x for x in p if x in self.valid_characters)[:256]
                 for p in bookdata[:50]]
        # Give the book an edition
        ed = topheavy_random(0, 9)
        return mctags.item('written_book', components={
            'written_book_content': mctags.written_book(title, author, pages,
                                                        generation=min(ed, 2)),
            'lore': mctags.text_list([converttoordinal(ed + 1) + ' Edition']),
        })

    def loadrandpainting(self):
        # No paintings? Give a blank map
        if len(self.paintlist) == 0:
            return mctags.item('map')
        return self.mapstore.add_painting(random.choice(self.paintlist))

    # Takes item name string (and optional enchants), outputs NBT compound
    # Convenience function for frames etc.
    def buildFrameItemTag(self, i, ench=(), customname=''):
        item = items.byName(i)
        thisloot = loottable.Loot.of(item, 1, None,
                                     enchantments=list(ench) or None,
                                     customname=customname or None)
        return self.buildItemTag(thisloot)

    # Takes loot object, outputs NBT compound
    def buildItemTag(self, i):
        # An item file holds the complete item; just set the slot and count.
        if i.file != '':
            item_tag = tagsfromfile(i.file)
            item_tag['count'] = Int(i.count)
            if i.slot is not None:
                item_tag['Slot'] = Byte(i.slot)
            return item_tag

        # Some flags replace the item entirely.
        if i.flag == 'WRITTEN':
            return self._finish(self.loadrandbooktext(), i)
        if i.flag == 'PAINT':
            return self._finish(self.loadrandpainting(), i)

        item_id = i.id
        comps = {}
        customname = i.customname

        # Enchantments
        if len(i.enchantments) > 0:
            key = 'stored_enchantments' if i.flag == 'ENCH_BOOK' else 'enchantments'
            comps[key] = mctags.enchantments(dict(i.enchantments))

        # Potions: a game potion, or a list of custom effects
        if i.p_effect:
            if isinstance(i.p_effect, str):
                comps['potion_contents'] = Compound({'potion': String(i.p_effect)})
                # Basic potions keep the game's name
                customname = ''
            else:
                hide_particles = i.flag in ('HIDE_PARTICLES', 'HIDE_ALL')
                contents = Compound({'custom_effects': List(
                    [mctags.effect(e, amp, dur, show_particles=not hide_particles)
                     for e, amp, dur in i.p_effect], subtype=Compound)})
                # If we have a flagparam, use it for the potion's colour
                if i.flagparam != '':
                    contents['custom_color'] = Int(int(i.flagparam))
                comps['potion_contents'] = contents

        # Naming
        if customname:
            comps['custom_name'] = mctags.text(customname)

        # Lore Text
        if i.flag == 'FORTUNE':
            comps['custom_name'] = mctags.text('Fortune Cookie')
            fortune = random_line_from_file(cfg.file_fortunes, "...in bed")
            comps['lore'] = mctags.text_list(
                textwrap.wrap(self.ConvertEscapeChars(fortune), 30)[:10])
        elif i.lore != '':
            comps['lore'] = mctags.text_list(
                [self.ConvertEscapeChars(l[:50]) for l in i.lore.split(':')[:10]])

        # Flag: Dyed item
        if i.flag == 'DYED':
            if i.flagparam == '':
                comps['dyed_color'] = Int(random.randint(0, 16777215))
            else:
                comps['dyed_color'] = Int(int(i.flagparam))
        # Flag: Paint banner or shield with dungeon flag design
        elif i.flag == 'DUNGEON_FLAG':
            base = mctags.dye_colour(self.flag['base'])
            comps['banner_patterns'] = mctags.banner_patterns(self.flag['patterns'])
            if item_id.endswith('_banner'):
                # A banner's base colour is the banner itself.
                item_id = 'minecraft:%s_banner' % base
            else:
                comps['base_color'] = String(base)
        # Flag: A specific map
        elif i.flag.startswith('MAP_ID:'):
            comps['map_id'] = Int(int(i.flag[7:]))
        # Flag: A random crafting recipe from the game
        elif i.flag == 'CRAFTING_RECIPE':
            comps['recipes'] = List([String(random.choice(game.CRAFTING_RECIPES))])

        # Flag for hiding additional text
        if i.flag in ('HIDE_EFFECTS', 'HIDE_ALL'):
            hidden = [c for c in _HIDEABLE if c.split(':', 1)[1] in comps]
            if hidden:
                comps['tooltip_display'] = Compound({
                    'hidden_components': List([String(c) for c in hidden], subtype=String)})

        return self._finish(mctags.item(item_id, components=comps), i)

    def _finish(self, item_tag, i):
        # Set the slot and count
        item_tag['count'] = Int(i.count)
        if i.slot is not None:
            item_tag['Slot'] = Byte(i.slot)
        return item_tag

    # Convert escape characters in a string. The following are available:
    # \n - Line Return
    # \s - Section Sign (used for formatting in minecraft)
    # \\ - Backslash
    def ConvertEscapeChars(self, input):
        out = input.replace('\\\\', '<[BACKSLASH]>')
        out = out.replace('\\n', '\n')
        out = out.replace('\\s', "§")
        out = out.replace('<[BACKSLASH]>', '\\')
        return out

    def SetDungeonFlag(self, flag):
        self.flag = flag
