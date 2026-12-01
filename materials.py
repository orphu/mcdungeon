import configparser
from copy import copy
import os
import platform
import random
import re
import sys

import perlin
from mcworld.blocks import AIR, BlockState
from mcworld.blocks import state as mcstate

BLACK = '\033[0;30m'
DGREY = '\033[1;30m'
RED = '\033[0;31m'
BRED = '\033[1;31m'
GREEN = '\033[0;32m'
BGREEN = '\033[1;32m'
YELLOW = '\033[0;33m'
BYELLOW = '\033[1;33m'
BLUE = '\033[0;34m'
BBLUE = '\033[1;34m'
PURPLE = '\033[0;35m'
BPURPLE = '\033[1;35m'
CYAN = '\033[0;36m'
BCYAN = '\033[1;36m'
GREY = '\033[0;37m'
WHITE = '\033[1;37m'
ENDC = '\033[0m'

NOBLOCK = '%s`%s' % (DGREY, ENDC)

# The terminal colours as HTML colours, for map cells with no tile image.
HTML_COLORS = {
    'BLACK': '#000000', 'DGREY': '#555555', 'RED': '#aa0000', 'BRED': '#ff5555',
    'GREEN': '#00aa00', 'BGREEN': '#55ff55', 'YELLOW': '#aa5500', 'BYELLOW': '#ffff55',
    'BLUE': '#0000aa', 'BBLUE': '#5555ff', 'PURPLE': '#aa00aa', 'BPURPLE': '#ff55ff',
    'CYAN': '#00aaaa', 'BCYAN': '#55ffff', 'GREY': '#aaaaaa', 'WHITE': '#ffffff',
}

# Windows terminal can't handle ANSI color.
if (platform.system() == 'Windows'):
    NOBLOCK = '`'


def materialByName(name):
    '''Return the Material with the given name (case-insensitive), or None.'''
    return _by_name.get(name.lower())


def materialByState(state):
    '''Return a Material for a block state (a BlockState or state id): the
    material with exactly that state if there is one, otherwise the first
    material for the same block. None if MCDungeon has no material for it.'''
    if not isinstance(state, BlockState):
        state = mcstate(int(state))
    return _by_state.get(state) or _by_block.get(state.name)


# Material class
class Material(object):
    '''A named block state, plus how MCDungeon treats it.'''
    _meta = False
    name = ''
    state = AIR
    item = None
    stack = 64
    heightmap = False
    attach_vines = True
    c = ' '
    char = ' '
    color = WHITE
    color_name = 'WHITE'

    def __init__(self,
                 name='Air',
                 state=AIR,
                 item=None,
                 stack=64,
                 heightmap=False,
                 attach_vines=True,
                 c=' ',
                 color='WHITE'):
        self.name = name.lower()
        self.state = state if isinstance(state, BlockState) else BlockState.parse(state)
        self.item = item
        self.stack = stack
        self.heightmap = heightmap
        self.attach_vines = attach_vines
        self.c = c
        self.char = c
        color = color.upper()
        if color in HTML_COLORS:
            self.color = globals()[color]
        else:
            print('WARNING: Invalid color in materials.cfg "{0}"'.format(color))
            color = 'WHITE'
            self.color = WHITE
        self.color_name = color

        # Windows terminal can't handle ANSI color.
        if (platform.system() == 'Windows'):
            self.c = '%s' % (self.c)
        else:
            self.c = '%s%s%s' % (self.color, self.c, ENDC)

    @property
    def block(self):
        '''The block id, e.g. "minecraft:oak_stairs".'''
        return self.state.name

    def with_props(self, props=None):
        '''This material's state with some properties changed.'''
        if not props:
            return self.state
        return state_with(self.state, props)

    def __str__(self):
        return 'name: ' + str(self.name) + \
               '\nstate: ' + str(self.state) + \
               '\nitem: ' + str(self.item) + \
               '\nstack size: ' + str(self.stack) + \
               '\nmap character: ' + str(self.c) + \
               '\nused in heightmap: ' + str(self.heightmap) + \
               '\ncan attach to vines: ' + str(self.attach_vines)


_state_cache = {}


def state_with(state, props):
    '''``state`` with the properties in ``props`` changed (cached).'''
    key = (state, tuple(sorted(props.items())))
    out = _state_cache.get(key)
    if out is None:
        out = state.with_properties(**props)
        _state_cache[key] = out
    return out


class BlockNameSet(object):
    '''A set of block ids that also answers for block states, interned
    state ids (as found in chunk arrays) and Materials.'''

    def __init__(self, names=()):
        self.names = set(names)
        self._sids = {}

    def add(self, name):
        self.names.add(name)
        self._sids.clear()

    def __contains__(self, x):
        if isinstance(x, Material):
            return x.block in self.names
        if isinstance(x, BlockState):
            return x.name in self.names
        if isinstance(x, str):
            return x in self.names
        sid = int(x)
        hit = self._sids.get(sid)
        if hit is None:
            hit = mcstate(sid).name in self.names
            self._sids[sid] = hit
        return hit

    def __iter__(self):
        return iter(self.names)

    def __len__(self):
        return len(self.names)


# Dye colours in the order of Minecraft 1.12's colour numbers (wool, carpet,
# stained glass and terracotta data values), which MCDungeon's colour
# schemes still use.
COLOURS = ('white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink',
           'gray', 'light_gray', 'cyan', 'purple', 'blue', 'brown', 'green', 'red',
           'black')


def coloured(mat, colour):
    '''The material like ``mat`` (a dyed block such as wool, carpet,
    stained glass or terracotta) in another colour. ``colour`` is a colour
    name or a 1.12 colour number.'''
    if not isinstance(colour, str):
        colour = COLOURS[int(colour)]
    ns, base = mat.block.split(':', 1)
    for c in sorted(COLOURS, key=len, reverse=True):
        if base.startswith(c + '_'):
            rest = base[len(c) + 1:]
            break
    else:
        raise ValueError('%s is not a dyed block' % mat.block)
    out = materialByState(BlockState('%s:%s_%s' % (ns, colour, rest), dict(mat.state.properties)))
    if out is None:
        raise ValueError('No %s %s material' % (colour, rest))
    return out


# Block ids that count as empty space.
AIR_BLOCKS = BlockNameSet(['minecraft:air', 'minecraft:cave_air', 'minecraft:void_air'])


def is_air(x):
    '''True for any kind of air (accepts what BlockNameSet accepts).'''
    return x in AIR_BLOCKS


# MetaMaterial class.
class MetaMaterial(Material):
    _meta = True

    def __init__(self):
        return

    def update(self, x, y, z, maxx, maxy, maxz):
        return

    def _use(self, mat):
        '''Look like ``mat`` for the block being placed.'''
        self.state = mat.state
        self.c = mat.c
        self.char = mat.char
        self.color_name = mat.color_name


# Config parser with default values.
parser = configparser.ConfigParser(strict=False, interpolation=None, defaults={
    'item': '',
    'maxstack': '64',
    'heightmap': 'False',
    'attach_vines': 'True',
    'char': ' ',
    'color': 'WHITE'
})

# Find and parse materials.cfg.
temp = os.path.join(sys.path[0], 'materials.cfg')
try:
    fh = open(temp)
    fh.close
    filename = temp
except:
    filename = os.path.join('materials.cfg')

try:
    parser.read_file(open(filename))
except Exception as e:
    print("Failed to read materials config file!")
    sys.exit(e)

# Convert materials.cfg into Materials objects.
# Object names will be the section name with whitespace removed.
# This is a really bad way to do this. I'm a terrible person.
# But is sure is convenient.
num_materials = 0
_by_name = {}
_by_state = {}
_by_block = {}
for material in parser.sections():
    material_id = re.sub(r'\s+', '', material)
    if material_id in globals():
        print('WARNING: Duplicate material:', material)
        continue
    try:
        state = BlockState.parse(parser.get(material, 'state'))
    except Exception as e:
        sys.exit('materials.cfg: [%s] has a bad state: %s' % (material, e))
    item = parser.get(material, 'item').strip()
    if item == '':
        item = state.name
    elif item.lower() == 'none':
        item = None
    obj = Material(
        name=material,
        state=state,
        item=item,
        stack=int(parser.get(material, 'maxstack')),
        heightmap=(parser.get(material, 'heightmap').lower() == 'true'),
        attach_vines=(parser.get(material, 'attach_vines').lower() == 'true'),
        c=parser.get(material, 'char'),
        color=parser.get(material, 'color')
    )
    globals()[material_id] = obj
    _by_name[obj.name] = obj
    _by_state.setdefault(state, obj)
    _by_block.setdefault(state.name, obj)
    num_materials += 1
print('Loaded', num_materials, 'materials.')

# Blocks that count as natural ground in heightmap calculations, and blocks
# vines can attach to. Like the 1.12 sets they are keyed by block, so every
# state of a listed block counts.
heightmap_solids = BlockNameSet()
vine_solids = BlockNameSet()
for obj in _by_name.values():
    if obj.heightmap is True:
        heightmap_solids.add(obj.block)
    if obj.attach_vines is True:
        vine_solids.add(obj.block)


# Meta materials
class meta_class_mossycobble(MetaMaterial):
    name = 'meta_mossycobble'
    state = Cobblestone.state
    c = Cobblestone.c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
            self._use(MossStone)
        else:
            self._use(Cobblestone)


class meta_class_mossycobblewall(MetaMaterial):
    name = 'meta_mossycobblewall'
    state = CobblestoneWall.state
    c = CobblestoneWall.c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
            self._use(MossStoneWall)
        else:
            self._use(CobblestoneWall)


class meta_class_mossystonebrick(MetaMaterial):
    name = 'meta_mossystonebrick'
    state = StoneBrick.state
    c = StoneBrick.c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        if random.randint(1, 100) < 7:
            self._use(CrackedStoneBrick)
            return

        if random.randint(0, 100) < 2:
            self._use(ChiseledStoneBrick)
            return

        if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
            self._use(MossyStoneBrick)
        else:
            self._use(StoneBrick)


class meta_class_decoratedsandstone(MetaMaterial):
    name = 'meta_decoratedsandstone'
    state = Sandstone.state
    c = Sandstone.c

    def update(self, x, y, z, maxx, maxy, maxz):
        if random.randint(1, 100) < 10:
            self._use(Sandstone)
            return

        if random.randint(1, 100) < 10:
            self._use(SmoothSandstone)
            return

        if y % 5 == 0:
            self._use(ChiseledSandstone)
        else:
            self._use(Sandstone)


class meta_class_decoratedprismarine(MetaMaterial):
    name = 'meta_decoratedsandstone'
    state = Prismarine.state
    c = Prismarine.c

    def update(self, x, y, z, maxx, maxy, maxz):
        offset_x = x + -1
        offset_y = y + 1
        offset_z = z + 1

        if offset_x % 5 == 0 or offset_y % 5 == 0 or offset_z % 5 == 0:
            self._use(PrismarineBricks)
        else:
            self._use(Prismarine)


class meta_class_decoratedredsandstone(MetaMaterial):
    name = 'meta_decoratedredsandstone'
    state = RedSandstone.state
    c = RedSandstone.c

    def update(self, x, y, z, maxx, maxy, maxz):
        if random.randint(1, 100) < 10:
            self._use(RedSandstone)
            return

        if random.randint(1, 100) < 10:
            self._use(SmoothRedSandstone)
            return

        if y % 5 == 0:
            self._use(ChiseledRedSandstone)
        else:
            self._use(RedSandstone)


class meta_class_stonedungeon(MetaMaterial):
    name = 'meta_stonedungeon'
    state = StoneBrick.state
    c = StoneBrick.c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        n = self.pn.noise3(x / 100.0, y / 100.0, z / 100.0)
        n = n + (float(y) / float(maxy)) * 2

        # Random broken stone brick in stone brick and cobble zones.
        if n <= 1.5:
            broken = .1 + (float(y) / float(maxy)) * .5
            if random.randint(1, 100) < broken * 10 + 5:
                self._use(CrackedStoneBrick)
                return

        # Random circle stone in stone brick zones
        if n <= 1.0:
            if random.randint(0, 100) < 2:
                self._use(ChiseledStoneBrick)
                return

        # Deepest areas are mossy cobble
        if (n > 1.5):
            if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
                self._use(MossStone)
            else:
                self._use(Cobblestone)
        # Deep areas are cobble
        elif (n > 1.0):
            self._use(Cobblestone)
        # lower areas as mossy brick
        elif (n > 0.5):
            if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
                self._use(MossyStoneBrick)
            else:
                self._use(StoneBrick)
        # High areas are stone brick
        else:
            self._use(StoneBrick)


meta_mossycobble = meta_class_mossycobble()
meta_mossycobblewall = meta_class_mossycobblewall()
meta_mossystonebrick = meta_class_mossystonebrick()
meta_stonedungeon = meta_class_stonedungeon()
meta_decoratedsandstone = meta_class_decoratedsandstone()
meta_decoratedredsandstone = meta_class_decoratedredsandstone()
meta_decoratedprismarine = meta_class_decoratedprismarine()

_wall = copy(Cobblestone)
_secret_door = copy(Cobblestone)
_ceiling = copy(Cobblestone)
_floor = copy(Stone)
_subfloor = copy(Bedrock)
_sandbar = copy(Sand)
_natural = copy(Air)
