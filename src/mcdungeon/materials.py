from copy import copy
import platform
import random

from mcdungeon import mctags
from mcdungeon import perlin
from mcworld.blocks import AIR, BlockState, known_block
from mcworld.blocks import state as mcstate
from mcworld.traits import GROUND_BLOCKS, map_style, vine_faces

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


def get(spec):
    '''The Material for a block state: a state string such as
    'minecraft:oak_stairs[facing=east]' (properties left out take the
    block's default values), a BlockState or an interned state id. The same
    state always gives the same Material object. Raises ValueError for a
    block Minecraft does not have.'''
    mat = _materials.get(spec)
    if mat is not None:
        return mat
    if isinstance(spec, BlockState):
        state = spec
    elif isinstance(spec, str):
        state = BlockState.parse(spec)
    else:
        state = mcstate(int(spec))
    if not known_block(state.name):
        raise ValueError('Unknown block %r' % str(state))
    mat = _materials.get(state)
    if mat is None:
        mat = _materials[state] = Material(state)
    _materials[spec] = mat
    return mat


_materials = {}


# Material class
class Material(object):
    '''A block state, plus how MCDungeon draws it on its maps.'''
    _meta = False
    name = ''
    state = AIR
    c = ' '
    char = ' '
    color = WHITE
    color_name = 'WHITE'
    rgb = None

    def __init__(self, state):
        self.state = state
        self.name = str(state)
        c, color, self.rgb = map_style(state)
        self.c = c
        self.char = c
        if color in HTML_COLORS:
            self.color = globals()[color]
        else:
            print('WARNING: Invalid map colour "%s" for %s' % (color, state))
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
        return 'state: ' + str(self.state) + \
               '\nmap character: ' + str(self.c)

    def __repr__(self):
        return 'materials.get(%r)' % str(self.state)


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


# The sixteen dye colours.
COLOURS = mctags.DYE_COLOURS


def coloured(mat, colour):
    '''The material like ``mat`` (a dyed block such as wool, carpet,
    stained glass, terracotta or a banner) in another colour, by colour
    name ('red', 'light_blue', ...).'''
    mctags.dye_colour(colour)
    ns, base = mat.block.split(':', 1)
    for c in sorted(COLOURS, key=len, reverse=True):
        if base.startswith(c + '_'):
            rest = base[len(c) + 1:]
            break
    else:
        raise ValueError('%s is not a dyed block' % mat.block)
    return get(BlockState('%s:%s_%s' % (ns, colour, rest), dict(mat.state.properties)))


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
        self.rgb = mat.rgb


# Blocks that count as natural ground in heightmap calculations. Keyed by
# block, so every state of a listed block counts.
heightmap_solids = BlockNameSet(GROUND_BLOCKS)


def full_face(state, face):
    '''True if ``face`` ('up', 'north', ...) of a block state is full, by
    the game's rule: vines can grow on it, and things can stand on it if
    it is the top. ``state`` is a BlockState or a Material.'''
    if isinstance(state, Material):
        state = state.state
    return face in vine_faces(state)


# Meta materials
class meta_class_mossycobble(MetaMaterial):
    name = 'meta_mossycobble'
    state = get('minecraft:cobblestone').state
    c = get('minecraft:cobblestone').c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
            self._use(get('minecraft:mossy_cobblestone'))
        else:
            self._use(get('minecraft:cobblestone'))


class meta_class_mossycobblewall(MetaMaterial):
    name = 'meta_mossycobblewall'
    state = get('minecraft:cobblestone_wall[up=false]').state
    c = get('minecraft:cobblestone_wall[up=false]').c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
            self._use(get('minecraft:mossy_cobblestone_wall[up=false]'))
        else:
            self._use(get('minecraft:cobblestone_wall[up=false]'))


class meta_class_castlewall(MetaMaterial):
    name = 'meta_castlewall'
    state = get('minecraft:stone').state
    c = get('minecraft:stone').c

    def update(self, x, y, z, maxx, maxy, maxz):
        r = random.randint(1, 100)
        if r < 10:
            self._use(get('minecraft:stone_bricks'))
            return
        elif r < 55:
            self._use(get('minecraft:stone'))
            return
        else:
            self._use(get('minecraft:andesite'))


class meta_class_mossystonebrick(MetaMaterial):
    name = 'meta_mossystonebrick'
    state = get('minecraft:stone_bricks').state
    c = get('minecraft:stone_bricks').c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        if random.randint(1, 100) < 7:
            self._use(get('minecraft:cracked_stone_bricks'))
            return

        if random.randint(0, 100) < 2:
            self._use(get('minecraft:chiseled_stone_bricks'))
            return

        if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
            self._use(get('minecraft:mossy_stone_bricks'))
        else:
            self._use(get('minecraft:stone_bricks'))


class meta_class_decoratedsandstone(MetaMaterial):
    name = 'meta_decoratedsandstone'
    state = get('minecraft:sandstone').state
    c = get('minecraft:sandstone').c

    def update(self, x, y, z, maxx, maxy, maxz):
        if random.randint(1, 100) < 10:
            self._use(get('minecraft:sandstone'))
            return

        if random.randint(1, 100) < 10:
            self._use(get('minecraft:cut_sandstone'))
            return

        if y % 5 == 0:
            self._use(get('minecraft:chiseled_sandstone'))
        else:
            self._use(get('minecraft:sandstone'))


class meta_class_decoratedprismarine(MetaMaterial):
    name = 'meta_decoratedprismarine'
    state = get('minecraft:prismarine').state
    c = get('minecraft:prismarine').c

    def update(self, x, y, z, maxx, maxy, maxz):
        offset_x = x + -1
        offset_y = y + 1
        offset_z = z + 1

        if offset_x % 5 == 0 or offset_y % 5 == 0 or offset_z % 5 == 0:
            self._use(get('minecraft:prismarine_bricks'))
        else:
            self._use(get('minecraft:prismarine'))


class meta_class_decoratedredsandstone(MetaMaterial):
    name = 'meta_decoratedredsandstone'
    state = get('minecraft:red_sandstone').state
    c = get('minecraft:red_sandstone').c

    def update(self, x, y, z, maxx, maxy, maxz):
        if random.randint(1, 100) < 10:
            self._use(get('minecraft:red_sandstone'))
            return

        if random.randint(1, 100) < 10:
            self._use(get('minecraft:cut_red_sandstone'))
            return

        if y % 5 == 0:
            self._use(get('minecraft:chiseled_red_sandstone'))
        else:
            self._use(get('minecraft:red_sandstone'))


class meta_class_stonedungeon(MetaMaterial):
    name = 'meta_stonedungeon'
    state = get('minecraft:stone_bricks').state
    c = get('minecraft:stone_bricks').c
    pn = perlin.SimplexNoise(256)

    def update(self, x, y, z, maxx, maxy, maxz):
        n = self.pn.noise3(x / 100.0, y / 100.0, z / 100.0)
        n = n + (float(y) / float(maxy)) * 2

        # Random broken stone brick in stone brick and cobble zones.
        if n <= 1.5:
            broken = .1 + (float(y) / float(maxy)) * .5
            if random.randint(1, 100) < broken * 10 + 5:
                self._use(get('minecraft:cracked_stone_bricks'))
                return

        # Random circle stone in stone brick zones
        if n <= 1.0:
            if random.randint(0, 100) < 2:
                self._use(get('minecraft:chiseled_stone_bricks'))
                return

        # Deepest areas are mossy cobble
        if (n > 1.5):
            if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
                self._use(get('minecraft:mossy_cobblestone'))
            else:
                self._use(get('minecraft:cobblestone'))
        # Deep areas are cobble
        elif (n > 1.0):
            self._use(get('minecraft:cobblestone'))
        # lower areas as mossy brick
        elif (n > 0.5):
            if self.pn.noise3(x / 4.0, y / 4.0, z / 4.0) < 0:
                self._use(get('minecraft:mossy_stone_bricks'))
            else:
                self._use(get('minecraft:stone_bricks'))
        # High areas are stone brick
        else:
            self._use(get('minecraft:stone_bricks'))


meta_mossycobble = meta_class_mossycobble()
meta_mossycobblewall = meta_class_mossycobblewall()
meta_castlewall = meta_class_castlewall()
meta_mossystonebrick = meta_class_mossystonebrick()
meta_stonedungeon = meta_class_stonedungeon()
meta_decoratedsandstone = meta_class_decoratedsandstone()
meta_decoratedredsandstone = meta_class_decoratedredsandstone()
meta_decoratedprismarine = meta_class_decoratedprismarine()

_wall = copy(get('minecraft:cobblestone'))
_secret_door = copy(get('minecraft:cobblestone'))
_ceiling = copy(get('minecraft:cobblestone'))
_floor = copy(get('minecraft:stone'))
_subfloor = copy(get('minecraft:bedrock'))
_sandbar = copy(get('minecraft:sand'))
_natural = copy(get('minecraft:air'))
