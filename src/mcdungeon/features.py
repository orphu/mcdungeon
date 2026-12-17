import sys
import copy
import inspect

from mcdungeon import materials
from mcdungeon import loottable
from mcdungeon import items
from mcdungeon import shop
from mcdungeon.utils import *
from mcdungeon import blockprops as bp
from mcdungeon import perlin
from mcdungeon import mctags
from mcworld import game


# Shop room colour schemes by villager profession
_SHOP_SCHEMES = {
    'farmer': 'farmer', 'fisherman': 'farmer', 'shepherd': 'farmer', 'fletcher': 'farmer',
    'librarian': 'librarian', 'cartographer': 'librarian',
    'cleric': 'priest',
    'armorer': 'blacksmith', 'weaponsmith': 'blacksmith', 'toolsmith': 'blacksmith',
    'butcher': 'butcher', 'leatherworker': 'butcher',
}


def _gear_word(item_name):
    '''The last word of the named item's English name in the game, in
    lower case: 'sword' for minecraft:iron_sword.'''
    return game.item_name(items.byName(item_name).id).split()[-1].lower()


def _armour_slot(item_name):
    '''The armour slot ('head', 'chest', 'legs', 'feet') the named item is
    worn in, from its item id, or None.'''
    item_id = items.byName(item_name).id
    for suffix, slot in (('_helmet', 'head'), ('_chestplate', 'chest'),
                         ('_leggings', 'legs'), ('_boots', 'feet')):
        if item_id.endswith(suffix):
            return slot
    return None


# Lower and upper halves of two block tall plants.
_PLANT_LOWER = {'half': 'lower'}
_PLANT_UPPER = {'half': 'upper'}


class Blank(object):
    """An empty room with no feature added.

    Also used internally for rooms that must stay clear, such as the room
    above a stairwell and the treasure room."""
    _name = 'blank'
    _is_stairwell = False
    _is_secret = False

    def __init__(self, parent):
        self.parent = parent

    def placed(self):
        pass

    def render(self):
        pass


class Entrance(Blank):
    """The spiral staircase in the dungeon's entrance room.

    A walled shaft with openings on all four sides and a spiral of stone
    slabs climbing towards the surface. Placed automatically in the entrance
    room on the top level; it is not picked from the config."""
    _name = 'entrance'

    def placed(self):
        # Default height of the doors into the entrance.
        self.height = self.parent.parent.room_height
        self.high_height = self.parent.parent.room_height
        self.low_height = self.parent.parent.room_height
        # Height of the tower above entry.
        self.u = self.parent.parent.room_height * 2
        self.inwater = False

    def render(self):
        start = self.parent.loc.trans(6, self.parent.parent.room_height - 3, 6)
        wstart = start.trans(-1, 0, -1)
        # Clear air space
        for p in iterate_cube(wstart,
                              wstart.trans(5, -self.height, 5)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(wstart,
                                    wstart.trans(5, 0, 5),
                                    self.height):
            self.parent.parent.setblock(p, materials._wall)
        # Lower level openings
        # W side
        for p in iterate_cube(wstart.trans(1, 0, 0), wstart.trans(4, -3, 0)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # E side
        for p in iterate_cube(wstart.trans(1, 0, 5), wstart.trans(4, -3, 5)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # N side
        for p in iterate_cube(wstart.trans(0, 0, 1), wstart.trans(0, -3, 4)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # S side
        for p in iterate_cube(wstart.trans(5, 0, 1), wstart.trans(5, -3, 4)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Draw the staircase
        mat = materials.get('minecraft:smooth_stone_slab')
        for p in iterate_spiral(Vec(0, 0, 0),
                                Vec(4, 0, 4),
                                self.height * 2 + 2):
            self.parent.parent.setblock(start.trans(p.x,
                                                    floor(float(p.y) / 2.0),
                                                    p.z),
                                        mat,
                                        bp.slab('top') if p.y % 2 else None)


class Stairwell(Blank):
    """A straight staircase up to the level above.

    Six steps of cobblestone, oak or stone brick stairs, each resting on a
    matching block (mossy cobblestone, oak logs or stone brick)."""
    _name = 'stairwell'
    _is_stairwell = True

    def clearSubfloor(self):
        sb = self.parent.parent.setblock
        gb = self.parent.parent.getblock
        for x in iterate_cube(
            self.parent.loc.trans(0, -1, 0),
            self.parent.loc+Vec(15, -1, 15)
        ):
            sb(x, materials._floor)

    def render(self):
        self.clearSubfloor()
        if (sum_points_inside_flat_poly(*self.parent.canvas) > 0):
            start = self.parent.loc.trans(
                5,
                self.parent.parent.room_height -
                3,
                5)
            # Clear a stairwell
            for x in iterate_cube(start.trans(0, 0, 1), start.trans(5, -5, 4)):
                self.parent.parent.setblock(x, materials.get('minecraft:air'))
            mat = random.choice([
                (materials.get('minecraft:cobblestone_stairs[facing=east]'), materials.meta_mossycobble),
                (materials.get('minecraft:oak_stairs[facing=east]'), materials.get('minecraft:oak_log')),
                (materials.get('minecraft:stone_brick_stairs[facing=east]'), materials.meta_stonedungeon)
            ])
            # Draw the steps
            for x in range(6):
                for p in iterate_cube(start.trans(x, -x, 1),
                                      start.trans(x, -x, 4)):
                    self.parent.parent.setblock(p,
                                                mat[0])
                    self.parent.parent.setblock(p.trans(0, 1, 0),
                                                mat[1])


class TripleStairs(Stairwell):
    """A stone brick staircase in three flights up to the level above.

    A central flight between two side flights, lit by wall torches, with a
    matching pair of decorations at the top: cauldrons of water, torches,
    flower pots with dead bushes, or stone slabs."""
    _name = 'triplestairs'
    _is_stairwell = True

    def render(self):
        self.clearSubfloor()
        # create a shortcut to the set block fN
        sb = self.parent.parent.setblock
        dungeon = self.parent.parent

        center = self.parent.canvasCenter()

        start = self.parent.loc.trans(5, self.parent.parent.room_height - 2, 5)
        start = start.trans(0, -6, 0)

        # add a random deco object at the top
        decos = ((materials.get('minecraft:water_cauldron'), {'level': '2'}),
                 (materials.get('minecraft:torch'), None),
                 (materials.get('minecraft:flower_pot'), None),
                 (materials.get('minecraft:smooth_stone_slab[type=double]'), None),
                 (materials.get('minecraft:air'), None))

        deco = random.choice(decos)

        sb(start.trans(1, -1, 1), deco[0], deco[1])
        sb(start.trans(4, -1, 1), deco[0], deco[1])
        # Add entity data if flower pot was chosen
        if deco[0] == materials.get('minecraft:flower_pot'):
            dungeon.addflowerpot(start.trans(1, -1, 1), plant="minecraft:dead_bush")
            dungeon.addflowerpot(start.trans(4, -1, 1), plant="minecraft:dead_bush")

        # using the following materials...
        mats = [
            (materials.get('minecraft:air'), None),  # 0
            (materials.get('minecraft:stone_bricks'), None),  # 1
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.SOUTH, True)),  # 2 upside down ascending south
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.EAST)),  # 3 ascending east
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.WEST)),  # 4 ascending west
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.NORTH)),  # 5 ascending north
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.NORTH, True)),  # 6 upside down ascending north
            (materials.get('minecraft:wall_torch'), {'facing': bp.SOUTH})  # 7
        ]

        #...create the stairs
        template = [
            [[0, 3, 1, 1, 4, 0],
             [0, 1, 5, 5, 1, 0],
             [0, 7, 0, 0, 7, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [2, 2, 2, 2, 2, 2]],

            [[1, 1, 1, 1, 1, 1],
             [5, 6, 1, 1, 6, 5],
             [0, 0, 5, 5, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0]],

            [[1, 1, 1, 1, 1, 1],
             [1, 0, 1, 1, 0, 1],
             [5, 0, 1, 1, 0, 5],
             [0, 0, 5, 5, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0]],

            [[1, 1, 1, 1, 1, 1],
             [1, 0, 1, 1, 0, 1],
             [1, 0, 1, 1, 0, 1],
             [5, 0, 1, 1, 0, 5],
             [0, 0, 5, 5, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0]],

            [[1, 1, 1, 1, 1, 1],
             [1, 5, 1, 1, 5, 1],
             [1, 0, 1, 1, 0, 1],
             [1, 0, 1, 1, 0, 1],
             [5, 0, 1, 1, 0, 5],
             [0, 0, 5, 5, 0, 0],
             [0, 0, 0, 0, 0, 0]],

            [[1, 1, 1, 1, 1, 1],
             [1, 1, 1, 1, 1, 1],
             [1, 0, 1, 1, 0, 1],
             [1, 0, 1, 1, 0, 1],
             [1, 0, 1, 1, 0, 1],
             [5, 0, 1, 1, 0, 5],
             [0, 0, 5, 5, 0, 0]]
        ]
        # place the stuff
        for y in range(6):
            for x in range(6):
                for z in range(7):
                    sb(start.trans(x, y, z),
                        mats[template[y][z][x]][0],
                        mats[template[y][z][x]][1])


class TowerWithLadder(Stairwell):
    """A stone brick tower with a ladder up to the level above.

    The ladder runs up the inside of an open stone brick frame, with iron
    bars on one side."""
    _name = 'towerwithladder'
    _is_stairwell = True

    def render(self):
        self.clearSubfloor()
        # create a shortcut to the set block fN
        sb = self.parent.parent.setblock

        center = self.parent.canvasCenter()

        start = self.parent.loc.trans(5, self.parent.parent.room_height - 2, 5)
        start = start.trans(0, -6, 0)

        mats = [
            (materials.get('minecraft:air'), None),  # 0
            (materials.get('minecraft:stone_bricks'), None),  # 1
            (materials.get('minecraft:ladder'), {'facing': bp.SOUTH}),  # 2 facing south
            (materials.get('minecraft:ladder'), {'facing': bp.NORTH}),  # 3 facing north
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.SOUTH, True)),  # 4 upside down ascending south
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.NORTH, True)),  # 5 upside down ascending north
            (materials.get('minecraft:iron_bars'), None)  # 6
        ]

        template = [
            [0, 1, 1, 1, 1, 0],
            [1, 0, 2, 2, 0, 1],
            [0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 0],
            [1, 0, 0, 0, 0, 1],
            [0, 1, 6, 6, 1, 0]]

        top = [
            [0, 1, 1, 1, 1, 0],
            [1, 0, 2, 2, 0, 1],
            [5, 0, 0, 0, 0, 5],
            [4, 0, 0, 0, 0, 4],
            [1, 0, 0, 0, 0, 1],
            [0, 1, 1, 1, 1, 0]]

        # place the stuff
        for y in range(2):
            for x in range(6):
                for z in range(6):
                    sb(start.trans(x, y * 6 - 1, z),
                       mats[template[z][x]][0],
                       mats[template[z][x]][1])
                    sb(start.trans(x, y * 6 - 2, z),
                       mats[template[z][x]][0],
                       mats[template[z][x]][1])
                    sb(start.trans(x, y * 6 - 3, z),
                       mats[top[z][x]][0],
                       mats[top[z][x]][1])

        # finish ladder
        for x in iterate_cube(start.trans(2, 0, 1), start.trans(3, 2, 1)):
            sb(x, materials.get('minecraft:ladder'), {'facing': bp.SOUTH})


class Scaffolding(Stairwell):
    """A wooden scaffold up to the level above.

    Oak fence posts hold up landings of oak slabs joined by flights of oak
    stairs that zigzag up to the next floor."""
    _name = 'scaffolding'
    _is_stairwell = True

    def render(self):
        self.clearSubfloor()
        # create a shortcut to the set block fN
        sb = self.parent.parent.setblock

        start = self.parent.loc.trans(5, self.parent.parent.room_height - 2, 5)
        start = start.trans(0, -7, 0)

        mats = [
            (materials.get('minecraft:air'), None),  # 0
            (materials.get('minecraft:oak_fence'), None),  # 1
            (materials.get('minecraft:oak_slab'), None),  # 2
            (materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.EAST)),  # 3 Acending East
            (materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.NORTH))  # 4 Ascending North
        ]

        template = [
            [[0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 1],
             [1, 0, 0, 0, 0, 1],
             [1, 0, 0, 0, 0, 1],
             [1, 1, 1, 1, 1, 1]],

            [[0, 0, 0, 0, 2, 2],
                [0, 0, 0, 0, 2, 2],
                [0, 0, 0, 0, 0, 1],
                [1, 0, 0, 0, 0, 1],
                [1, 0, 0, 0, 0, 1],
                [1, 1, 1, 1, 1, 1]],

            [[0, 0, 0, 3, 1, 1],
                [0, 0, 0, 3, 1, 1],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 1, 0, 0, 1]],

            [[2, 2, 3, 1, 1, 1],
                [2, 2, 3, 1, 1, 1],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 1, 0, 0, 1]],

            [[1, 1, 1, 0, 0, 0],
                [1, 1, 1, 0, 0, 0],
                [4, 4, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 1, 0, 0, 1]],

            [[1, 1, 1, 0, 0, 0],
                [1, 1, 1, 0, 0, 0],
                [1, 1, 0, 0, 0, 0],
                [4, 4, 0, 0, 0, 0],
                [0, 0, 0, 0, 0, 0],
                [0, 0, 1, 0, 0, 1]],

            [[1, 1, 1, 0, 0, 0],
                [1, 1, 1, 0, 0, 0],
                [1, 1, 0, 0, 0, 0],
                [1, 1, 0, 0, 0, 0],
                [4, 4, 0, 0, 0, 0],
                [0, 0, 1, 0, 0, 1]],
        ]

        # place the stuff
        for y in range(7):
            for x in range(6):
                for z in range(6):
                    sb(start.trans(x, y, z),
                       mats[template[y][z][x]][0],
                       mats[template[y][z][x]][1])


class Chasm(Blank):
    """A rift that cuts diagonally across the whole room.

    The floor is opened up into a jagged trench a few blocks deep. Needs a
    room at least 4 blocks wide and long."""
    _name = 'chasm'
    material = materials.get('minecraft:air')
    depth = 2

    def render(self):
        if (self.parent.canvasWidth() < 4 or
                self.parent.canvasLength() < 4):
            return
        # We'll render across the whole block, since that will look cool
        y = self.parent.canvasHeight()
        flip = random.randint(0, 1)
        for x in range(2, self.parent.parent.room_size * self.parent.size.x - 2):
            if (flip == 1):
                for p in iterate_cube(self.parent.loc +
                                      Vec(self.parent.parent.room_size * self.parent.size.x - x - 1,
                                          y,
                                          x + random.randint(-1, 0)),
                                      self.parent.loc +
                                      Vec(self.parent.parent.room_size * self.parent.size.x - x - 1,
                                          y + self.depth,
                                          x + random.randint(1, 2))
                                      ):
                    self.parent.parent.setblock(p, self.material)
            else:
                for p in iterate_cube(self.parent.loc +
                                      Vec(x,
                                          y,
                                          x + random.randint(-1, 0)),
                                      self.parent.loc +
                                      Vec(x,
                                          y + self.depth,
                                          x + random.randint(1, 2))
                                      ):
                    self.parent.parent.setblock(p, self.material)


class LavaChasm(Chasm):
    """Like Chasm, but the rift is a shallow channel of lava in the floor."""
    _name = 'lavachasm'
    material = materials.get('minecraft:lava')
    depth = 0


class River(Chasm):
    """Like Chasm, but the rift is a shallow channel of water in the floor."""
    _name = 'river'
    material = materials.get('minecraft:water')
    depth = 0


class Columns(Blank):
    """Rows of pillars from floor to ceiling.

    Pillars stand in a symmetrical pattern around the centre of the room,
    all made of one randomly chosen material: stone, logs, sandstone,
    obsidian, stone brick, iron bars, fences, nether brick, glowstone or
    prismarine. Needs a room at least 6 blocks wide and long."""
    _name = 'columns'

    mats = (
        materials.get('minecraft:stone'),
        materials.get('minecraft:oak_log'),
        materials.get('minecraft:spruce_log'),
        materials.get('minecraft:jungle_log'),
        materials.get('minecraft:acacia_log'),
        materials.get('minecraft:dark_oak_log'),
        materials.get('minecraft:chiseled_sandstone'),
        materials.get('minecraft:cut_sandstone'),
        materials.get('minecraft:chiseled_red_sandstone'),
        materials.get('minecraft:cut_red_sandstone'),
        materials.get('minecraft:smooth_stone_slab[type=double]'),
        materials.get('minecraft:obsidian'),
        materials.get('minecraft:stone_bricks'),
        materials.meta_mossycobblewall,
        materials.meta_mossystonebrick,
        materials.meta_stonedungeon,
        materials.get('minecraft:iron_bars'),
        materials.get('minecraft:oak_fence'),
        materials.get('minecraft:nether_bricks'),
        materials.get('minecraft:nether_brick_fence'),
        materials.get('minecraft:glowstone'),
        materials.get('minecraft:prismarine'),
        materials.get('minecraft:prismarine_bricks'),
        materials.get('minecraft:dark_prismarine')
    )

    def render(self):
        limit = int(min(self.parent.canvasWidth(), self.parent.canvasLength()))
        if (limit < 6):
            return
        c = self.parent.canvasCenter()
        height = self.parent.canvasHeight() - 1
        start = random.randint(0, limit // 2 - 1)
        stop = limit // 2
        step = random.randint(2, 3)
        mat = random.choice(self.mats)
        for x in range(start, stop, step):
            for p in iterate_cube(Vec(c.x - x, 1, c.z - x),
                                  Vec(c.x - x, height, c.z - x)):
                self.parent.parent.setblock(self.parent.loc + p, mat)
            for p in iterate_cube(Vec(c.x + x + 1, 1, c.z - x),
                                  Vec(c.x + x + 1, height, c.z - x)):
                self.parent.parent.setblock(self.parent.loc + p, mat)
            for p in iterate_cube(Vec(c.x - x, 1, c.z + x + 1),
                                  Vec(c.x - x, height, c.z + x + 1)):
                self.parent.parent.setblock(self.parent.loc + p, mat)
            for p in iterate_cube(Vec(c.x + x + 1, 1, c.z + x + 1),
                                  Vec(c.x + x + 1, height, c.z + x + 1)):
                self.parent.parent.setblock(self.parent.loc + p, mat)


class Arcane(Blank):
    """Mysterious redstone dust patterns drawn on the floor.

    One of three designs: a cross inside a square, concentric circles, or a
    scattered grid of small squares. Needs a room at least 8 blocks wide and
    long."""
    _name = 'arcane'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        # Custom block placer. Don't place stuff where things already exist,
        # also check for things we aren't alowed to place stuff on.
        dun = self.parent.parent

        def sb(p, mat):
            if (p in dun.blocks and
                    dun.blocks[p].material == materials.get('minecraft:air') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:farmland') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:soul_sand') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:water') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:lava') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:cobblestone_slab')):
                dun.setblock(p, mat)
        mode = random.choice(['one', 'boxes', 'conc'])

        if mode == 'boxes':
            center = self.parent.canvasCenter()
            o = self.parent.loc + Vec(center.x,
                                      self.parent.canvasHeight() - 1,
                                      center.z)
            o = o + Vec(-self.parent.canvasWidth() // 2,
                        0,
                        -self.parent.canvasLength() // 2)
            for x in range(self.parent.canvasWidth() // 3 + 1):
                for z in range(self.parent.canvasLength() // 3 + 1):
                    if random.random() < 0.5:
                        q = Vec(o.x + x * 3, o.y, o.z + z * 3)
                        sb(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
                        sb(q.trans(1, 0, 0), materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
                        sb(q.trans(0, 0, 1), materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
                        sb(q.trans(1, 0, 1), materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
            return

        if mode == 'conc':
            center = self.parent.canvasCenter()
            c = self.parent.loc + Vec(center.x,
                                      self.parent.canvasHeight() - 1,
                                      center.z)
            sb(c, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
            for p in iterate_ellipse(c.trans(-2, 0, -2), c.trans(2, 0, 2)):
                sb(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
            for p in iterate_ellipse(c.trans(-4, 0, -4), c.trans(4, 0, 4)):
                sb(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
            return

        center = self.parent.canvasCenter()
        c = self.parent.loc + Vec(center.x,
                                  self.parent.canvasHeight() - 1,
                                  center.z)
        for p in iterate_cube(c.n(4), c.s(4)):
            sb(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
        for p in iterate_cube(c.e(4), c.w(4)):
            sb(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))
        for p in iterate_four_walls(c.trans(-2, 0, -2), c.trans(2, 0, 2), 0):
            sb(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'))


class Mushrooms(Blank):
    """Red and brown mushrooms growing on the floor.

    Either scattered clumps across the room or a fairy ring around the
    centre."""
    _name = 'mushrooms'

    def render(self):
        if (self.parent.canvasWidth() < 2 or self.parent.canvasLength() < 2):
            return

        # Custom block placer. Don't place stuff where things already exist,
        # also check for things we aren't alowed to place stuff on.
        # Picks red or brown mushrooms randomly if no material is supplied.
        dun = self.parent.parent

        def sb(p, mat=''):
            if (p in dun.blocks and
                    dun.blocks[p].material == materials.get('minecraft:air') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:farmland') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:soul_sand') and
                    dun.blocks[p.down(1)].material != materials.get('minecraft:water')):
                if mat == '':
                    mat = random.choice([materials.get('minecraft:red_mushroom'),
                                         materials.get('minecraft:brown_mushroom'),
                                         materials.get('minecraft:air')])
                dun.setblock(p, mat)

        mode = random.choice(['perlin', 'fairyring'])
        if mode == 'perlin':
            pn = perlin.SimplexNoise(256)
            r = random.randint(1, 1000)
            for p in iterate_points_inside_flat_poly(*self.parent.canvas):
                if (pn.noise3(p.x / 4.0, r / 4.0, p.z / 4.0) > .8):
                    q = p + self.parent.loc
                    sb(q.trans(1, -1, 0))
                    sb(q.trans(-1, -1, 0))
                    sb(q.trans(0, -1, -1))
                    sb(q.trans(0, -1, 1))
            return

        if mode == 'fairyring':
            center = self.parent.canvasCenter()
            c = self.parent.loc + Vec(center.x,
                                      self.parent.canvasHeight() - 1,
                                      center.z)
            radius = random.randint(2, 5)
            for p in iterate_ellipse(c.trans(-radius, 0, -radius),
                                     c.trans(radius, 0, radius)):
                sb(p)
            return


class MessHall(Blank):
    """Dining tables with seats.

    Each section of the room gets a table of fences topped with pressure
    plates, with oak stairs for seats. Rooms bigger than one section also
    get a fire pit of burning netherrack behind iron bars in the middle.
    Needs a room at least 8 blocks wide and long."""
    _name = 'messhall'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return
        sb = self.parent.parent.setblock
        # Draw tables. cram several in the room if it is large enough.
        for x in range(self.parent.size.x):
            for z in range(self.parent.size.z):
                rp = self.parent.pos + Vec(x, 0, z)
                if (self.parent.parent.rooms[rp].features[0]._is_stairwell is False and
                        self.parent.parent.rooms[rp].features[0]._name != 'blank'):
                    p = self.parent.loc + Vec(
                        x * self.parent.parent.room_size,
                        self.parent.canvasHeight() - 1,
                        z * self.parent.parent.room_size)
                    for q in iterate_cube(p + Vec(5, 0, 7), p + Vec(10, 0, 8)):
                        sb(q, materials.get('minecraft:oak_fence'))
                        sb(q.up(1), materials.get('minecraft:oak_pressure_plate'))
                    # Seating
                    q = p + Vec(5, 0, 6)
                    o = random.randint(0, 1)
                    while o <= 5:
                        sb(q.e(o), materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.NORTH))
                        o += random.randint(2, 3)
                    q = p + Vec(5, 0, 9)
                    o = random.randint(0, 1)
                    while o <= 5:
                        sb(q.e(o), materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.SOUTH))
                        o += random.randint(2, 3)

        # If the room is 1x1, stop here.
        if (self.parent.size.x < 2 and self.parent.size.z < 2):
            return
        # Draw a fire pit in the middle
        center = self.parent.canvasCenter()
        size = 2
        p0 = Vec(center.x - size // 2 + 1,
                 self.parent.canvasHeight(),
                 center.z - size // 2 + 1) + self.parent.loc
        p1 = p0.trans(size - 1, 0, size - 1)
        for p in iterate_disc(p0 + Vec(-2, 0, -2), p1 + Vec(2, 0, 2)):
            sb(p, materials._floor)
            sb(p.up(1), materials.get('minecraft:iron_bars'))
        for p in iterate_disc(p0, p1):
            sb(p, materials.get('minecraft:netherrack'))
            sb(p.up(1), materials.get('minecraft:fire'))


class Dais(Blank):
    """A raised platform in the middle of the room.

    A square or round platform of stone, stone brick or mossy stone,
    edged with slab steps, sometimes with a torch on a fence post at each
    corner. Needs a room at least 8 blocks wide and long."""
    _name = 'dais'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return
        center = self.parent.canvasCenter()
        size = random.randint(4,
                              min(self.parent.canvasWidth(),
                                  self.parent.canvasLength()) - 4)
        torches = (random.random() < .5)
        platform = random.choice([materials.meta_mossycobble,
                                  materials.meta_mossystonebrick,
                                  materials.meta_stonedungeon,
                                  materials.get('minecraft:stone'),
                                  materials.get('minecraft:stone_bricks')])
        steps = random.choice([materials.get('minecraft:cobblestone_slab'),
                               materials.get('minecraft:smooth_stone_slab'),
                               materials.get('minecraft:stone_brick_slab')])
        pfunc = iterate_cube
        sfunc = iterate_four_walls
        if (random.random() < .5):
            pfunc = iterate_disc
            sfunc = iterate_tube

        p0 = Vec(center.x - size // 2 + 1,
                 self.parent.canvasHeight(),
                 center.z - size // 2 + 1) + self.parent.loc
        p1 = p0.trans(size - 1, 0, size - 1)

        if torches:
            for p in (Vec(p0.x + 1, p0.y - 1, p0.z + 1), Vec(p1.x - 1, p0.y - 1, p1.z - 1),
                      Vec(p0.x + 1, p0.y - 1, p1.z - 1), Vec(p1.x - 1, p0.y - 1, p0.z + 1)):
                self.parent.parent.setblock(p, materials.get('minecraft:oak_fence'))
                self.parent.parent.setblock(p.up(1), materials.get('minecraft:oak_fence'))
                self.parent.parent.setblock(p.up(2), materials.get('minecraft:torch'))
        for p in pfunc(p0, p1):
            self.parent.parent.setblock(p.up(1), platform)
        for p in sfunc(p0, p1, 0):
            if self.parent.parent.blocks[p.up(2)].material != materials.get('minecraft:oak_fence'):
                self.parent.parent.setblock(p.up(1), steps)


class SecretRoom(Blank):
    """A plain hidden room behind a secret door.

    Secret rooms replace small dead-end rooms with a single hallway. The way
    in is a hidden piston door opened by a stone button, and the room is
    hidden from maps and gets no random chests or spawners. The other
    secret room types build on this one."""
    _name = 'secretroom'
    _is_secret = True

    def placed(self):
        self.parent._pistontrap = False

    def renderSecretPost(self):
        # Hide the room from maps.
        self.hideRoom()

    def hideRoom(self):
        '''Hide all the blocks in this chunk so that they don't show up on
        maps'''
        d = self.parent.parent
        for p in iterate_cube(self.parent.loc,
                              self.parent.loc + Vec(d.room_size - 1,
                                                    d.room_height - 1,
                                                    d.room_size - 1)):
            if p in d.blocks:
                d.blocks[p].blank=True

    def render(self):
        sb = self.parent.parent.setblock

        # Reform the basic room shape.
        for p in iterate_cube(self.parent.loc,
                              self.parent.loc + Vec(self.parent.parent.room_size - 1,
                                                    self.parent.parent.room_height - 2,
                                                    self.parent.parent.room_size - 1)):
            # Remove all blocks.
            sb(p, None)
            # Clear out any doors or extra torches.
            if p in self.parent.parent.doors:
                del(self.parent.parent.doors[p])
            if p in self.parent.parent.torches:
                del(self.parent.parent.torches[p])

        self.c1 = self.parent.loc + Vec(3,
                                        self.parent.parent.room_height - 2,
                                        3)
        self.c3 = self.parent.loc + Vec(self.parent.parent.room_size - 4,
                                        self.parent.parent.room_height - 2,
                                        self.parent.parent.room_size - 4)

        for q in iterate_cube(self.c1.up(1), self.c3.up(3)):
            sb(q, materials.get('minecraft:air'))
        for q in iterate_cube(self.c1.up(4), self.c3.up(4)):
            sb(q, materials._ceiling)
        for q in iterate_cube(self.c1, self.c3):
            sb(q, materials._floor)
        for q in iterate_four_walls(self.c1, self.c3, self.parent.parent.room_height - 2):
            sb(q, materials._wall)

        # Fix the hallway and create the secret door mechansm.
        # Find the direction, room, and connecting room.
        # room = this room
        # d = direction out of this room
        # offset = offset of the hallways
        # oroom = connecting room
        # od = direction out of the connecting room
        # length = legth of the opposite hall

        o = self.parent.loc.trans(2, 0, 2)
        # hall positions to grid direction
        dirs = {3: Vec(-1, 0, 0),
                1: Vec(1, 0, 0),
                2: Vec(0, 0, 1),
                0: Vec(0, 0, -1)}

        room = self.parent
        d = 0
        for x in range(4):
            if room.halls[x]._name != 'blank':
                d = x
        offset = room.halls[d].offset
        oroom = self.parent.parent.rooms[room.pos + dirs[d]]
        od = (d + 2) % 4
        length = oroom.hallLength[od] - 2

        # Save d for any inherited secret rooms.
        self.direction = d

        # Figure our our deltas. There are 8 possibilities based on direction
        # and offset. Offset will basically mirror across width.
        # dw = delta width
        # dl = delta length
        # spos = start pos for the mechanism

        # d = 0 (West)
        if d == 0:
            dw = Vec(1, 0, 0)
            dl = Vec(0, 0, -1)
            spos = o.trans(offset, 0, 0)
        # d = 1 (South)
        elif d == 1:
            dw = Vec(0, 0, 1)
            dl = Vec(1, 0, 0)
            spos = o.trans(11, 0, offset)
        # d = 2 (East)
        elif d == 2:
            dw = Vec(1, 0, 0)
            dl = Vec(0, 0, 1)
            spos = o.trans(offset, 0, 11)
        # d = 3 (North)
        else:
            dw = Vec(0, 0, 1)
            dl = Vec(-1, 0, 0)
            spos = o.trans(0, 0, offset)
        if offset >= 7:
            dw = dw * -1
            if (d == 0 or d == 2):
                spos = spos.trans(-2, 0, 0)
            elif (d == 1 or d == 3):
                spos = spos.trans(0, 0, -2)

        # Position the start block for the mechanism
        spos = spos + dl * length - dw * 2

        if self.parent.parent.args.debug:
            print()
            print('room:', room.pos)
            print('dir:', d)
            print('offset:', offset)
            print('dl:', dl)
            print('dw:', dw)
            print()

        # Block state helpers for the mechanism parts.
        def piston(facing):
            return {'facing': facing}

        def rtorch(facing):
            return {'facing': facing, 'lit': 'true'}

        def repeater(facing, delay):
            return {'facing': facing, 'delay': str(delay)}

        mats = [
            [materials.get('minecraft:air'), None],                  # 0 (ignore these)
            [materials.get('minecraft:air'), None],                  # 1
            [materials._wall, None],                # 2
            [materials.get('minecraft:stone'), None],                # 3
            [materials._wall, None],                # 4
            [materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), None],         # 5
            [materials.get('minecraft:sticky_piston[facing=down]'), piston(bp.SOUTH)],         # 6 - toggle piston
            [materials.get('minecraft:redstone_wall_torch'), rtorch(bp.WEST)],     # 7
            [materials._ceiling, None],             # 8
            [materials.get('minecraft:sticky_piston[facing=down]'), piston(bp.WEST)],          # 9 - pusher piston
            [materials.get('minecraft:repeater[facing=south]'), repeater(bp.EAST, 1)],  # 10 - piston repeater
            [materials.get('minecraft:repeater[facing=south]'), repeater(bp.EAST, 2)],  # 11 - toggle repeater
            [materials.get('minecraft:glowstone'), None],            # 12
            [materials._secret_door, None],         # 13
            [materials._floor, None],               # 14
            [materials._subfloor, None]             # 15
        ]

        template = [
            [[8, 8, 8, 8, 8],
             [8, 8, 8, 12, 8],
             [8, 8, 8, 8, 8],
             [8, 8, 8, 8, 8],
             [8, 8, 8, 8, 8],
             [8, 8, 8, 8, 8]],
            [[2, 4, 4, 4, 4],
             [1, 1, 1, 1, 4],
             [2, 4, 4, 4, 4],
             [2, 1, 1, 1, 4],
             [2, 1, 1, 1, 4],
             [2, 1, 1, 1, 4]],
            [[2, 4, 4, 4, 4],
             [1, 7, 1, 1, 13],
             [2, 4, 6, 1, 4],
             [2, 11, 9, 9, 4],
             [2, 5, 10, 10, 4],
             [2, 5, 5, 5, 4]],
            [[2, 4, 4, 4, 4],
             [1, 1, 1, 1, 13],
             [2, 4, 6, 1, 4],
             [2, 3, 9, 9, 4],
             [2, 3, 3, 3, 4],
             [2, 3, 3, 3, 4]],
            [[14, 14, 14, 14, 14],
             [14, 14, 14, 14, 14],
             [14, 14, 14, 14, 14],
             [14, 14, 14, 14, 14],
             [14, 14, 14, 14, 14],
             [14, 14, 14, 14, 14]],
            [[15, 15, 15, 15, 15],
             [15, 15, 15, 15, 15],
             [15, 15, 15, 15, 15],
             [15, 15, 15, 15, 15],
             [15, 15, 15, 15, 15],
             [15, 15, 15, 15, 15]],
        ]
        bfacing = bp.SOUTH

        # Orientation adjustments for directions. There are 8, but the
        # defaults are for East, low offset.

        # West
        if d == 0:
            bfacing = bp.NORTH
            if offset >= 7:
                mats[6][1] = piston(bp.NORTH)
                mats[7][1] = rtorch(bp.EAST)
                mats[9][1] = piston(bp.EAST)
                mats[10][1] = repeater(bp.WEST, 1)
                mats[11][1] = repeater(bp.WEST, 2)
            else:
                mats[6][1] = piston(bp.NORTH)

        # South
        if d == 1:
            bfacing = bp.EAST
            if offset >= 7:
                mats[6][1] = piston(bp.EAST)
                mats[7][1] = rtorch(bp.SOUTH)
                mats[9][1] = piston(bp.SOUTH)
                mats[10][1] = repeater(bp.NORTH, 1)
                mats[11][1] = repeater(bp.NORTH, 2)
            else:
                mats[6][1] = piston(bp.EAST)
                mats[7][1] = rtorch(bp.NORTH)
                mats[9][1] = piston(bp.NORTH)
                mats[10][1] = repeater(bp.SOUTH, 1)
                mats[11][1] = repeater(bp.SOUTH, 2)

        # East, flipped
        if (d == 2 and offset >= 7):
            # flip the pusher piston
            mats[7][1] = rtorch(bp.EAST)
            mats[9][1] = piston(bp.EAST)
            mats[10][1] = repeater(bp.WEST, 1)
            mats[11][1] = repeater(bp.WEST, 2)

        # North
        if d == 3:
            bfacing = bp.WEST
            if offset >= 7:
                mats[6][1] = piston(bp.WEST)
                mats[7][1] = rtorch(bp.SOUTH)
                mats[9][1] = piston(bp.SOUTH)
                mats[10][1] = repeater(bp.NORTH, 1)
                mats[11][1] = repeater(bp.NORTH, 2)
            else:
                mats[6][1] = piston(bp.WEST)
                mats[7][1] = rtorch(bp.NORTH)
                mats[9][1] = piston(bp.NORTH)
                mats[10][1] = repeater(bp.SOUTH, 1)
                mats[11][1] = repeater(bp.SOUTH, 2)

        # Draw the mechanism
        for y in range(6):
            for w in range(6):
                for l in range(5):
                    p = spos + dl * l + dw * w + Vec(0, 1, 0) * y
                    sb(p,
                       mats[template[y][w][l]][0],
                       mats[template[y][w][l]][1],
                       blank=(l != 4)
                      )

        # The button.
        p = spos + dl * 3 + dw * 5 + Vec(0, 1, 0) * 2
        blocks = self.parent.parent.blocks
        while (p + dl) not in blocks or blocks[p + dl].material != materials.get('minecraft:air'):
            sb(p.up(1), materials.get('minecraft:air'), hide=True)
            sb(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), hide=True)
            sb(p.down(1), materials.get('minecraft:stone'), blank=True)
            p = p + dl
        sb(p, materials._wall, lock=True)
        sb(p + dl, materials.get('minecraft:stone_button[face=ceiling]'),
           {'face': 'wall', 'facing': bfacing})

        # Extend the hallway into the room.
        o = spos + dw
        p = o - dl * (length + 1) + Vec(0, 4, 0)
        for q in iterate_cube(o, p):
            sb(q - dw, materials._wall, lock=True)
            if q.y == o.y:
                sb(q, materials._ceiling)
            elif q.y == p.y:
                sb(q, materials._floor)
            else:
                sb(q, materials.get('minecraft:air'), lock=True)
                sb(q - dl, materials.get('minecraft:air'), lock=True)
            sb(q + dw, materials._wall, lock=True)

        # Clear out any additional doors or extra torches in the hall.
        for q in iterate_cube(o + dw * 2 + dl * 5, p - dw - dl):
            if q in self.parent.parent.doors:
                del(self.parent.parent.doors[q])
            if q in self.parent.parent.torches:
                del(self.parent.parent.torches[q])

        # Kill the canvas to prevent spawners and chests from appearing
        self.parent.canvas = (
            Vec(0, 0, 0),
            Vec(0, 0, 0),
            Vec(0, 0, 0))

        # Call the room post-renderer.
        self.renderSecretPost()


class SecretStudy(SecretRoom):
    """A hidden study with bookshelves and a desk.

    The desk has a crafting table, a cake, flower pot or torch, and a chest
    of writing supplies: written books, books, paper, ink sacs and
    feathers. An item frame holds a clock, a book or a painting."""
    _name = 'secretstudy'

    def renderSecretPost(self):
        sb = self.parent.parent.setblock
        dungeon = self.parent.parent
        blocks = dungeon.blocks

        # Bookshelves
        for p in iterate_four_walls(Vec(1, -1, 1), Vec(8, -1, 8), 2):
            if (p.x not in (3, 6) and
                    p.z not in (3, 6)):
                sb(self.c1 + p, materials.get('minecraft:bookshelf'))
            else:
                sb(self.c1 + p, materials.get('minecraft:air'))

        # Framed study stuff
        loot = weighted_choice((("minecraft:clock", 4),
                                ("written book", 1),
                                ("custom painting", 1)))
        sb(self.c1 + Vec(2, -3, 1), materials._wall)
        dungeon.addentity(
            get_entity_other_tags("item_frame",
                                  Pos=self.c1 + Vec(2, -3, 1),
                                  Facing="S",
                                  ItemTags=dungeon.inventory.buildFrameItemTag(loot)
                                  )
        )

        # Lighting
        for p in (Vec(2, -1, 2), Vec(2, -1, 7),
                  Vec(7, -1, 2), Vec(7, -1, 7)):
            sb(self.c1 + p, materials.get('minecraft:oak_fence'))
            sb(self.c1 + p.up(1), materials.get('minecraft:torch'))

        # Desk
        mats = [
            (materials.get('minecraft:air'), None),          # 0
            (materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.NORTH, True)),  # 1
            (materials.get('minecraft:chest'), None),        # 2
            (materials.get('minecraft:crafting_table'), None),  # 3
            (materials.get('minecraft:oak_wall_sign'), None),     # 4
            (materials.get('minecraft:oak_stairs[facing=east]'), None),  # 5
            (materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.SOUTH, True)),  # 6
        ]
        template = [
            [3, 1, 6, 2],
            [0, 4, 5, 4]
        ]
        oo = self.c1.trans(4, -1, 3)
        for x in range(2):
            for z in range(4):
                p = oo.trans(x, 0, z)
                sb(p,
                   mats[template[x][z]][0],
                   mats[template[x][z]][1])
        dungeon.blocks[self.c1 + Vec(5, -1, 4)].props = {'facing': bp.NORTH}
        dungeon.blocks[self.c1 + Vec(5, -1, 5)].props = None
        dungeon.blocks[self.c1 + Vec(5, -1, 6)].props = {'facing': bp.SOUTH}

        if (random.random() < 0.1):
            sb(self.c1.trans(4, -2, 4), materials.get('minecraft:cake'),
               {'bites': str(random.randrange(0, 6))})
        elif (random.random() < 0.4):
            flowers = ("minecraft:poppy", "minecraft:blue_orchid", "minecraft:allium", "minecraft:azure_bluet",
                       "minecraft:red_tulip", "minecraft:orange_tulip", "minecraft:white_tulip", "minecraft:pink_tulip",
                       "minecraft:oxeye_daisy", "minecraft:dandelion", "minecraft:fern", "minecraft:cactus")
            sb(self.c1.trans(4, -2, 4), materials.get('minecraft:flower_pot'))
            dungeon.addflowerpot(self.c1.trans(4, -2, 4),
                                 plant=random.choice(flowers))
        else:
            sb(self.c1.trans(4, -2, 4), materials.get('minecraft:torch'))

        # A chest in a study should have writing supplies :)
        # item, probability, max stack amount
        writing_items = [(items.byName('written book'), 1, 1),
                         (items.byName('knowledge book'), 0.66, 1),
                         (items.byName('written book'), 0.33, 1),
                         (items.byName('minecraft:book'), 0.7, 5),
                         (items.byName('minecraft:paper'), 0.8, 10),
                         (items.byName('minecraft:ink_sac'), 0.9, 5),
                         (items.byName('minecraft:feather'), 0.9, 10),
                         (items.byName('minecraft:leather'), 0.4, 5),
                         (items.byName('minecraft:apple'), 0.2, 1)]
        # Generate desk loot and place chest
        deskloot = []
        for s in writing_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                deskloot.append(
                    loottable.Loot.of(
                        s[0], count=amount, slot=len(deskloot),
                        enchantments=[]))
        dungeon.addchest(self.c1.trans(4, -1, 6), loot=deskloot)

        dungeon.cobwebs(self.c1.up(4), self.c3)

        # Hide the room from maps.
        self.hideRoom()

class SecretAlchemyLab(SecretRoom):
    """A hidden alchemy lab with bookshelves and a desk.

    The desk holds a brewing stand, a skull (rarely a wither skeleton skull)
    and a chest of brewing supplies such as glass bottles, nether wart,
    glowstone, redstone, blaze powder and ghast tears."""
    _name = 'secretalchemylab'

    def renderSecretPost(self):
        sb = self.parent.parent.setblock
        blocks = self.parent.parent.blocks

        # Bookshelves
        for p in iterate_four_walls(Vec(1, -1, 1), Vec(8, -1, 8), 2):
            if (p.x not in (3, 6) and
                    p.z not in (3, 6)):
                sb(self.c1 + p, materials.get('minecraft:bookshelf'))
            else:
                sb(self.c1 + p, materials.get('minecraft:air'))

        # Lighting
        for p in (Vec(2, -1, 2), Vec(2, -1, 7),
                  Vec(7, -1, 2), Vec(7, -1, 7)):
            sb(self.c1 + p, materials.get('minecraft:oak_fence'))
            sb(self.c1 + p.up(1), materials.get('minecraft:torch'))

        # Desk
        mats = [
            (materials.get('minecraft:air'), None),          # 0
            (materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.NORTH, True)),  # 1
            (materials.get('minecraft:chest'), None),        # 2
            (materials.get('minecraft:crafting_table'), None),  # 3
            (materials.get('minecraft:oak_wall_sign'), None),     # 4
            (materials.get('minecraft:oak_stairs[facing=east]'), None),  # 5
            (materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.SOUTH, True)),  # 6
            (materials.get('minecraft:oak_slab'), bp.slab('top'))    # 7
        ]
        template = [
            [1, 7, 6, 2],
            [4, 5, 4, 0]
        ]
        oo = self.c1.trans(4, -1, 3)
        for x in range(2):
            for z in range(4):
                p = oo.trans(x, 0, z)
                sb(p,
                   mats[template[x][z]][0],
                   mats[template[x][z]][1])
        self.parent.parent.blocks[self.c1 + Vec(5, -1, 3)].props = {'facing': bp.NORTH}
        self.parent.parent.blocks[self.c1 + Vec(5, -1, 4)].props = None
        self.parent.parent.blocks[self.c1 + Vec(5, -1, 5)].props = {'facing': bp.SOUTH}
        sb(self.c1.trans(4, -2, 5), materials.get('minecraft:torch'))

        # Wither skulls are rare
        skull = weighted_choice(((materials.get('minecraft:skeleton_skull'), 30),
                                 (materials.get('minecraft:wither_skeleton_skull'), 1)))
        SkullRot = random.randint(0, 15)
        sb(self.c1.trans(4, -2, 3), skull, {'rotation': str(SkullRot)})
        p = self.c1.trans(4, -2, 3)
        self.parent.parent.tile_ents[p] = get_tile_entity_tags('skull', Pos=p)
        #
        sb(self.c1.trans(4, -2, 4), materials.get('minecraft:brewing_stand'))
        p = self.c1.trans(4, -2, 4)
        self.parent.parent.tile_ents[p] = get_tile_entity_tags('brewing_stand', Pos=p)

        # A chest in an alchemy lab should have brewing supplies :)
        # item, probability, max stack amount
        writing_items = [(items.byName('minecraft:glass_bottle'), 1, 5),
                         (items.byName('minecraft:book'), 0.7, 5),
                         (items.byName('minecraft:paper'), 0.8, 10),
                         (items.byName('minecraft:nether_wart'), 0.3, 5),
                         (items.byName('minecraft:glowstone_dust'), 0.3, 5),
                         (items.byName('minecraft:redstone'), 0.3, 5),
                         (items.byName('minecraft:fermented_spider_eye'), 0.3, 5),
                         (items.byName('minecraft:magma_cream'), 0.1, 2),
                         (items.byName('minecraft:sugar'), 0.2, 5),
                         (items.byName('minecraft:glistering_melon_slice'), 0.2, 2),
                         (items.byName('minecraft:spider_eye'), 0.2, 5),
                         (items.byName('minecraft:ghast_tear'), 0.2, 2),
                         (items.byName('minecraft:blaze_powder'), 0.2, 1),
                         (items.byName('minecraft:gunpowder'), 0.4, 3),
                         (items.byName('minecraft:golden_carrot'), 0.2, 1)]
        # Generate desk loot and place chest
        deskloot = []
        for s in writing_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                deskloot.append(
                    loottable.Loot.of(
                        s[0], count=amount, slot=len(deskloot),
                        enchantments=[]))
        self.parent.parent.addchest(self.c1.trans(4, -1, 6), loot=deskloot)

        self.parent.parent.cobwebs(self.c1.up(4), self.c3)

        # Hide the room from maps.
        self.hideRoom()

class SecretSepulchure(SecretRoom):
    """A hidden tomb with a sandstone sarcophagus.

    The sarcophagus holds two chests of bones and a few grave goods, one
    labelled with the name of whoever lies there. Sandstone snake statues line the walls
    with emeralds (rarely diamonds) for eyes in item frames. Vines and
    cobwebs hang from the ceiling."""
    _name = 'secretsepulchure'

    def renderSecretPost(self):
        sb = self.parent.parent.setblock
        blocks = self.parent.parent.blocks
        dungeon = self.parent.parent

        # We also a frame of reference for the back left corner
        # (bl) and vectors for crossing the room (rt) and (fw) so we can draw
        # everything relative to the hallway orientation.
        # Hall on North side
        if self.direction == 0:
            bl = self.c3
            rt = Vec(-1, 0, 0)
            fw = Vec(0, 0, -1)
            st_d = (bp.WEST, bp.EAST, bp.NORTH, bp.SOUTH)
            chest = bp.NORTH
            gems = ('W', 'E')
        # Hall on East side
        if self.direction == 1:
            bl = Vec(self.c1.x, self.c1.y, self.c3.z)
            rt = Vec(0, 0, -1)
            fw = Vec(1, 0, 0)
            st_d = (bp.NORTH, bp.SOUTH, bp.EAST, bp.WEST)
            chest = bp.EAST
            gems = ('N', 'S')
        # Hall on South side
        if self.direction == 2:
            bl = self.c1
            rt = Vec(1, 0, 0)
            fw = Vec(0, 0, 1)
            st_d = (bp.EAST, bp.WEST, bp.SOUTH, bp.NORTH)
            chest = bp.SOUTH
            gems = ('E', 'W')
        # Hall on West Side
        if self.direction == 3:
            bl = Vec(self.c3.x, self.c1.y, self.c1.z)
            rt = Vec(0, 0, 1)
            fw = Vec(-1, 0, 0)
            st_d = (bp.SOUTH, bp.NORTH, bp.WEST, bp.EAST)
            chest = bp.WEST
            gems = ('S', 'N')

        # Different walls
        for q in iterate_four_walls(self.c1, self.c3, self.parent.parent.room_height - 2):
            sb(q, materials.meta_mossystonebrick)

        # Loot for the sarcophagus.
        loota = []
        lootb = []
        bone = items.byName('minecraft:bone')
        for slot in range(11, 15, 1):
            loota.append(loottable.Loot(slot, 1, bone.id))
            lootb.append(loottable.Loot(slot, 1, bone.id))
        for slot in range(18, 27, 1):
            loota.append(loottable.Loot(slot, 1, bone.id))
        for slot in range(0, 9, 1):
            lootb.append(loottable.Loot(slot, 1, bone.id))

        # Random stuff to be buried with. Like Crypt, but not as good.
        lootc = [(items.byName('minecraft:iron_ingot'), 5),
                 (items.byName('written book'), 10),
                 (items.byName('knowledge book'), 10),
                 (items.byName('minecraft:bow'), 10),
                 (items.byName('minecraft:diamond'), 5),
                 (items.byName('minecraft:gold_ingot'), 5),
                 (items.byName('minecraft:bowl'), 10),
                 (items.byName('minecraft:feather'), 10),
                 (items.byName('minecraft:golden_apple'), 5),
                 (items.byName('minecraft:arrow'), 10),
                 (items.byName('minecraft:clock'), 10),
                 (items.byName('minecraft:compass'), 10),
                 (items.byName('minecraft:gold_nugget'), 10),
                 (items.byName('minecraft:ghast_tear'), 1),
                 (items.byName('minecraft:experience_bottle'), 10),
                 (items.byName('minecraft:glass_bottle'), 10)]

        # Chance of random head
        loothead = [(items.byName('minecraft:bone'), 100),
                    (items.byName('minecraft:skeleton_skull'), 10),
                    (items.byName('minecraft:wither_skeleton_skull'), 1),
                    (items.byName('minecraft:zombie_head'), 1),
                    (items.byName('minecraft:player_head'), 1),
                    (items.byName('minecraft:creeper_head'), 1)]

        i = weighted_choice(lootc)
        loota[7].id = i.id
        loota[7].flag = i.flag
        i = weighted_choice(loothead)
        loota[4].id = i.id

        i = weighted_choice(lootc)
        lootb[7].id = i.id
        lootb[7].flag = i.flag
        # Swap the contents if East or South
        if self.direction in (0, 1):
            loota, lootb = lootb, loota

        # Sarcophagus
        mats = (
            (materials.get('minecraft:air'), None),
            (materials.get('minecraft:sandstone'), None),
            (materials.get('minecraft:sandstone_slab'), None),
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(st_d[1])),
            (materials.get('minecraft:chest'), {'facing': chest}),
            (materials.get('minecraft:stone_bricks'), None),
            (materials.get('minecraft:stone_brick_slab'), None),
        )
        template = ((
            (2, 1, 1, 2),
            (1, 4, 4, 1),
            (2, 1, 1, 2)
        ), (
            (0, 0, 0, 0),
            (3, 6, 6, 5),
            (0, 0, 0, 0)
        )
        )
        tomb_name = 'Here lies ' + self.parent.parent.namegen.genname()
        for y in range(2):
            for x in range(4):
                for z in range(3):
                    p = bl + rt * (x + 3) + fw * (z + 2) + \
                        Vec(0, -1, 0) * (y + 1)
                    sb(p,
                       mats[template[y][z][x]][0],
                       mats[template[y][z][x]][1])
                    if template[y][z][x] == 4:
                        if x == 1:
                            dungeon.addchest(p, loot=loota, name=tomb_name)
                        else:
                            dungeon.addchest(p, loot=lootb)

        # Snaaaaaake! It's a snaaaaaaaake!
        mats = (
            (materials.get('minecraft:air'), None),
            (materials.get('minecraft:torch'), None),
            (materials.get('minecraft:cut_sandstone'), None),
            (materials.get('minecraft:sandstone_stairs[facing=east]'), bp.stairs(st_d[2])),
            (materials.get('minecraft:sandstone_stairs[facing=east]'), bp.stairs(st_d[3])),
            (materials.get('minecraft:sandstone_stairs[facing=east]'), bp.stairs(st_d[2], True)),
            (materials.get('minecraft:sandstone_stairs[facing=east]'), bp.stairs(st_d[3], True)),
            (materials.get('minecraft:sandstone_slab'), None),
        )
        template = (
            (1, 0, 6, 5, 2),
            (6, 0, 5, 0, 0),
            (4, 7, 3, 0, 0),
        )
        for y in range(3):
            for z in range(5):
                p = bl + rt + fw * (z + 1) + Vec(0, 1, 0) * (-3 + y)
                sb(p,
                   mats[template[y][z]][0],
                   mats[template[y][z]][1])
                sb(p + rt * 7,
                   mats[template[y][z]][0],
                   mats[template[y][z]][1])

        # Lootable gems for eyes
        loot = weighted_choice((("minecraft:emerald", 10),
                                ("minecraft:diamond", 1)))
        for p in (Vec(1, -3, 5), Vec(8, -3, 5)):
            q = bl + rt * p.x + fw * p.z + Vec(0, 1, 0) * p.y
            if p.x <= 5:
                d = gems[0]
            else:
                d = gems[1]
            tags = get_entity_other_tags("item_frame",
                                         ItemTags=self.parent.parent.inventory.buildFrameItemTag(loot),
                                         Pos=q,
                                         Facing=d)
            dungeon.addentity(tags)

        # Vines
        for p in iterate_cube(self.c1.up(4), self.c3):
            if random.randint(1, 100) <= 20:
                self.parent.parent.vines(p, grow=True)

        # Cobwebs
        self.parent.parent.cobwebs(self.c1.up(4), self.c3)

        # Hide the room from maps.
        self.hideRoom()

class SecretShop(SecretRoom):
    """A hidden shop run by a villager shopkeeper.

    The shopkeeper is a named master villager with a fixed set of trades.
    The room has a counter, an ender chest, a free sample in an item frame,
    and banners and decor to match the shopkeeper's trade. Shop flyers
    pointing to the shop are left elsewhere in the dungeon."""
    _name = 'secretshop'

    def renderSecretPost(self):
        dungeon = self.parent.parent
        sb = dungeon.setblock
        blocks = dungeon.blocks
        s = shop.rollShop()
        shopkeeper_name = dungeon.namegen.genname()
        name_post = "'" if shopkeeper_name.endswith("s") else "'s"

        # We also a frame of reference for the back left corner
        # (bl) and vectors for crossing the room (rt) and (fw) so we can draw
        # everything relative to the hallway orientation.
        # Hall on North side
        if self.direction == 0:
            bl = self.c3
            rt = Vec(-1, 0, 0)
            fw = Vec(0, 0, -1)
            orient = {'L': bp.SOUTH, 'R': bp.NORTH, 'U': bp.WEST, 'D': bp.EAST}
            frame_or = 'N'
        # Hall on East side
        if self.direction == 1:
            bl = Vec(self.c1.x, self.c1.y, self.c3.z)
            rt = Vec(0, 0, -1)
            fw = Vec(1, 0, 0)
            orient = {'L': bp.WEST, 'R': bp.EAST, 'U': bp.NORTH, 'D': bp.SOUTH}
            frame_or = 'E'
        # Hall on South side
        if self.direction == 2:
            bl = self.c1
            rt = Vec(1, 0, 0)
            fw = Vec(0, 0, 1)
            orient = {'L': bp.NORTH, 'R': bp.SOUTH, 'U': bp.EAST, 'D': bp.WEST}
            frame_or = 'S'
        # Hall on West Side
        if self.direction == 3:
            bl = Vec(self.c3.x, self.c1.y, self.c1.z)
            rt = Vec(0, 0, 1)
            fw = Vec(-1, 0, 0)
            orient = {'L': bp.EAST, 'R': bp.WEST, 'U': bp.SOUTH, 'D': bp.NORTH}
            frame_or = 'W'

        # Materials by profession: each scheme serves a group of related
        # professions.
        scheme = _SHOP_SCHEMES.get(s.profession.split(':', 1)[-1])
        if scheme == 'farmer':
            upperslab = materials.get('minecraft:oak_slab[type=top]')
            pillers = materials.get('minecraft:oak_log')
            floor = materials.get('minecraft:birch_planks')
            banner_cols = ['white', 'red']
        elif scheme == 'librarian':
            upperslab = materials.get('minecraft:dark_oak_slab[type=top]')
            pillers = materials.get('minecraft:dark_oak_log')
            floor = materials.get('minecraft:jungle_planks')
            banner_cols = ['white', 'blue']
        elif scheme == 'priest':
            upperslab = materials.get('minecraft:acacia_slab[type=top]')
            pillers = materials.get('minecraft:acacia_planks')
            floor = materials.get('minecraft:nether_bricks')
            banner_cols = ['black', 'orange']
        elif scheme == 'blacksmith':
            upperslab = materials.get('minecraft:smooth_stone_slab[type=top]')
            pillers = materials.get('minecraft:chiseled_stone_bricks')
            floor = materials.get('minecraft:polished_granite')
            banner_cols = ['white', 'green']
        elif scheme == 'butcher':
            upperslab = materials.get('minecraft:quartz_slab[type=top]')
            pillers = materials.get('minecraft:quartz_pillar')
            floor = materials.get('minecraft:polished_diorite')
            banner_cols = ['white', 'black']
        else:                     # Nitwit, mason and any others
            upperslab = materials.get('minecraft:sandstone_slab[type=top]')
            pillers = materials.get('minecraft:chiseled_sandstone')
            floor = materials.get('minecraft:clay')
            banner_cols = ['yellow', 'orange']
            # Special case: Replace the walls, just for this type
            for q in iterate_four_walls(self.c1, self.c3, self.parent.parent.room_height - 2):
                sb(q, materials.meta_decoratedsandstone)

        # Floor
        for q in iterate_cube(self.c1, self.c3):
            sb(q, floor)

        # Ceiling
        for q in iterate_cube(self.c1.up(4), self.c3.up(4)):
            sb(q, floor)

        # Pillers
        pillers_loc = [bl+(rt*5)+(fw*5),bl+rt+(fw*5),bl+(rt*5)+fw]
        for p in pillers_loc:
            for i in range(1,4):
                sb(p.up(i), pillers)

        # Shop's Banners
        banner_pos = [[bl.up(3)+(rt*6)+(fw*5),orient['U']],
                      [bl.up(3)+(rt*6)+(fw*1),orient['U']],
                      [bl.up(3)+(rt*5)+(fw*6),orient['R']],
                      [bl.up(3)+(rt*1)+(fw*6),orient['R']]]
        for b in banner_pos:
            sb(b[0], materials.get('minecraft:white_wall_banner'), {'facing': b[1]})
            dungeon.addbanner(b[0], banner_cols[0],
                              [(banner_cols[1], 'small_stripes'),
                               (banner_cols[0], 'triangles_bottom')])
        # Dungeon's Banners
        banner_pos = [[bl.up(3)+(rt*8)+(fw*1),orient['D']],
                      [bl.up(3)+(rt*1)+(fw*8),orient['L']]]
        for b in banner_pos:
            sb(b[0], materials.get('minecraft:white_wall_banner'), {'facing': b[1]})
            dungeon.adddungeonbanner(b[0])

        # Desks
        for q in iterate_cube(bl.up(1)+rt+(fw*6), bl.up(1)+rt+(fw*8)):
            sb(q, upperslab)
        for q in iterate_cube(bl.up(1)+(rt*6)+fw, bl.up(1)+(rt*8)+fw):
            sb(q, upperslab)
        # Ender chest
        p = bl.up(2)+rt+(fw*7)
        sb(p, materials.get('minecraft:ender_chest'), {'facing': orient['U']})
        dungeon.addtileentity(get_tile_entity_tags(
                                    eid='ender_chest',
                                    Pos=p))

        # Free sample!
        p = bl.up(3)+(rt*7)
        dungeon.addentity(
            get_entity_other_tags("item_frame",
                                  Pos=p,
                                  Facing=frame_or,
                                  ItemTags=dungeon.inventory.buildFrameItemTag(s.free_sample.lower())
                                  )
        )

        # Workshop blocks
        sb(bl.up(1)+(rt*1)+(fw*1), materials.get('minecraft:furnace'), {'facing': orient['U']})
        sb(bl.up(1)+(rt*1)+(fw*2), materials.get('minecraft:crafting_table'))

        # Top of booth
        for q in iterate_cube(bl.up(3)+(rt*5)+(fw*4), bl.up(3)+(rt*5)+(fw*2)):
            sb(q, upperslab)
        for q in iterate_cube(bl.up(3)+(rt*4)+(fw*5), bl.up(3)+(rt*2)+(fw*5)):
            sb(q, upperslab)
        # Bottom of booth
        for q in iterate_cube(bl.up(1)+(rt*5)+(fw*4), bl.up(1)+(rt*5)+(fw*2)):
            sb(q, upperslab)
        for q in iterate_cube(bl.up(1)+(rt*4)+(fw*5), bl.up(1)+(rt*2)+(fw*5)):
            sb(q, upperslab)

        # Desk plant
        flowers = ("minecraft:poppy", "minecraft:blue_orchid", "minecraft:allium", "minecraft:azure_bluet",
                       "minecraft:red_tulip", "minecraft:orange_tulip", "minecraft:white_tulip", "minecraft:pink_tulip",
                       "minecraft:oxeye_daisy", "minecraft:dandelion", "minecraft:fern", "minecraft:cactus")
        sb(bl.up(2)+(rt*2)+(fw*5), materials.get('minecraft:flower_pot'))
        dungeon.addflowerpot(bl.up(2)+(rt*2)+(fw*5),
                             plant=random.choice(flowers))

        # lights
        redstonepos = ([1,0],[7,0],[0,7],[9,8],[5,5])
        lamppos =     ([1,1],[7,1],[1,7],[8,8],[6,5],[5,6])
        for p in redstonepos:
            sb(bl.up(4)+(rt*p[0])+(fw*p[1]), materials.get('minecraft:redstone_torch'))
        for p in lamppos:
            sb(bl.up(4)+(rt*p[0])+(fw*p[1]), materials.get('minecraft:redstone_lamp[lit=true]'))

        shopname = s.name.replace("{{name's}}", shopkeeper_name+name_post)
        shopname = shopname.replace("{{name}}", shopkeeper_name)
        signtext = shopname.split(' ')
        if (len(signtext) == 0):
            signtext = ['','','Shop','']
        elif (len(signtext) == 1):
            signtext = ['','',signtext[0],'']
        elif (len(signtext) == 2):
            signtext = ['',signtext[0],signtext[1],'']
        elif (len(signtext) == 3):
            signtext = ['',signtext[0],signtext[1],signtext[2]]

        spos = bl.up(3)+(rt*6)+(fw*3)
        sb(spos, materials.get('minecraft:oak_wall_sign'), {'facing': orient['U']})
        dungeon.addsign(spos,signtext[0],signtext[1],signtext[2],signtext[3])
        spos = bl.up(3)+(rt*3)+(fw*6)
        sb(spos, materials.get('minecraft:oak_wall_sign'), {'facing': orient['R']})
        dungeon.addsign(spos,signtext[0],signtext[1],signtext[2],signtext[3])

        # Create the shopkeeper
        pos = bl.up(1) +(rt*3)+(fw*3)
        tags = get_entity_mob_tags('villager',
                                   Pos=pos,
                                   Profession=s.profession,
                                   CustomName=shopkeeper_name)
        # A master (level 5) villager gains no new trades.
        tags['VillagerData']['level'] = mctags.Int(5)
        tags['Offers'] = mctags.Compound()
        tags['Offers']['Recipes'] = mctags.List(subtype=mctags.Compound)
        for trade in s.trades:
            rec = mctags.Compound()
            rec['rewardExp'] = mctags.Byte(0)
            # If the trade is limited, we utilise the upper Int limit
            # to prevent the maxUses from increasing
            if (trade.limited):
                rec['maxUses'] = mctags.Int(2147483647)
                rec['uses'] = mctags.Int(2147483647-trade.max_uses)
            else:
                rec['maxUses'] = mctags.Int(trade.max_uses)
            rec['buy'] = dungeon.inventory.buildItemTag(trade.inputLoot)
            rec['sell'] = dungeon.inventory.buildItemTag(trade.outputLoot)
            if trade.input2 != None:
                rec['buyB'] = dungeon.inventory.buildItemTag(trade.input2Loot)
            tags['Offers']['Recipes'].append(rec)
        dungeon.addentity(tags)

        # Flyer
        max_lev = (self.c1.y // dungeon.room_height) + 1
        headline = random.choice([
            "Grand Opening",
            "Sale! Sale! Sale!",
            "Our prices are crazy!",
            "Don't miss out...",
            "Fantastic deals today!",
            "The world famous...",
            "Always Open!",
            "Goods bought and sold.",
        ])
        page = (
            {
                "text": headline,
                "bold": True,
                "extra": [
                    {
                        "text": "\n\n" + shopname + "\n\nFind me on the " +
                        converttoordinal(max_lev) + " level!\n\n" + s.promotext,
                        "bold": False
                    }
                ]
            }
        )
        note = mctags.item(items.byName("written book").id, components={
            'written_book_content': mctags.written_book(
                "Shop Flyer", shopkeeper_name, [page])})
        # 1-3 flyers
        for _ in range(0,random.randint(1,3)):
            # Each flyer is its own item (chests set its Slot).
            dungeon.addplaceditem(copy.deepcopy(note), max_lev=max_lev)

        # Hide the room from maps.
        self.hideRoom()


class SecretArmory(SecretRoom):
    """A hidden armory with named gear on display.

    Each wall alcove holds a weapon, armour piece or tool in an item frame,
    with a sign naming its former owner. A named, often enchanted,
    centrepiece item lies in the room, usually guarded by a named skeleton
    or wither skeleton in armour, with a torn page about it left elsewhere
    in the dungeon."""
    _name = 'secretarmory'

    def renderSecretPost(self):
        dungeon = self.parent.parent
        sb = dungeon.setblock
        blocks = dungeon.blocks

        # Different ceiling
        for q in iterate_cube(self.c1.up(4), self.c3.up(4)):
            sb(q, materials.get('minecraft:stone_brick_slab'), bp.slab('top'), hide=True)
        # Differnt floor
        for q in iterate_cube(self.c1, self.c3):
            sb(q, materials.meta_mossystonebrick)
        # Different walls
        for q in iterate_four_walls(self.c1, self.c3, self.parent.parent.room_height - 2):
            sb(q, materials.meta_mossystonebrick)

        # Fancy wall coverings
        for p in iterate_four_walls(Vec(1, -1, 1), Vec(8, -1, 8), 3):
            sb(self.c1 + p, materials.meta_mossycobblewall)
        for p in iterate_four_walls(Vec(1, -4, 1), Vec(8, -4, 8), 0):
            sb(self.c1 + p, materials.meta_mossystonebrick)

        # Lighting
        for p in (Vec(1, -2, 1), Vec(1, -2, 8),
                  Vec(8, -2, 1), Vec(8, -2, 8)):
            sb(self.c1 + p, materials.get('minecraft:torch'))

        # Thing in the middle
        for p in iterate_cube(Vec(4, -1, 4), Vec(5, -1, 5)):
            sb(self.c1 + p, materials.meta_mossycobblewall)
            sb(self.c1 + p.up(3), materials.get('minecraft:chiseled_quartz_block'), hide=True)

        # Armory alcoves. We want to leave out the ones on the wall with the
        # hallway. Each entry here stores:
        # (sign location), sign direction, (frame location), 'frame direction'
        alcoves = []
        # North Side
        if self.direction != 0:
            alcoves.append([Vec(3, -1, 1), bp.SOUTH, Vec(3, -2, 0), 'S'])
            alcoves.append([Vec(6, -1, 1), bp.SOUTH, Vec(6, -2, 0), 'S'])
        # East Side
        if self.direction != 1:
            alcoves.append([Vec(8, -1, 3), bp.WEST, Vec(9, -2, 3), 'W'])
            alcoves.append([Vec(8, -1, 6), bp.WEST, Vec(9, -2, 6), 'W'])
        # South Side
        if self.direction != 2:
            alcoves.append([Vec(3, -1, 8), bp.NORTH, Vec(3, -2, 9), 'N'])
            alcoves.append([Vec(6, -1, 8), bp.NORTH, Vec(6, -2, 9), 'N'])
        # West Side
        if self.direction != 3:
            alcoves.append([Vec(1, -1, 3), bp.EAST, Vec(0, -2, 3), 'E'])
            alcoves.append([Vec(1, -1, 6), bp.EAST, Vec(0, -2, 6), 'E'])

        # Now, add a random item to each frame.
        gear = (
            ("random leather cap", 32),
            ("random leather tunic", 32),
            ("random leather pants", 32),
            ("random leather boots", 32),
            ("minecraft:chainmail_helmet", 16),
            ("minecraft:chainmail_chestplate", 16),
            ("minecraft:chainmail_leggings", 16),
            ("minecraft:chainmail_boots", 16),
            ("minecraft:iron_helmet", 8),
            ("minecraft:iron_chestplate", 8),
            ("minecraft:iron_leggings", 8),
            ("minecraft:iron_boots", 8),
            ("minecraft:iron_horse_armor", 8),
            ("minecraft:golden_helmet", 4),
            ("minecraft:golden_chestplate", 4),
            ("minecraft:golden_leggings", 4),
            ("minecraft:golden_boots", 4),
            ("minecraft:golden_horse_armor", 4),
            ("minecraft:diamond_helmet", 2),
            ("minecraft:diamond_chestplate", 2),
            ("minecraft:diamond_leggings", 2),
            ("minecraft:diamond_boots", 2),
            ("minecraft:diamond_horse_armor", 2),
            ("minecraft:bow", 32),
            ("dungeon shield", 32),
            ("minecraft:iron_sword", 16),
            ("minecraft:iron_axe", 16),
            ("minecraft:golden_sword", 8),
            ("minecraft:golden_axe", 8),
            ("minecraft:diamond_sword", 4),
            ("minecraft:diamond_axe", 4),
            ("minecraft:fishing_rod", 16),
            ("minecraft:carrot_on_a_stick", 16),
            ("minecraft:shears", 16),
            ("minecraft:name_tag", 16),
            ("minecraft:elytra", 1)
        )

        for p in alcoves:
            item = weighted_choice(gear)
            item_id = items.byName(item).id

            if 'sword' in item_id:
                ItemRotation = random.randint(0, 3)
            elif 'axe' in item_id:
                ItemRotation = random.choice((0, 3))
            else:
                ItemRotation = 0

            # Spice things up with some synonyms
            if 'sword' in item_id:
                item_name = random.choice(('sword', 'blade', 'claymore',
                                           'cutlass', 'sabre', 'scimitar'))
            elif 'pickaxe' in item_id:
                item_name = random.choice(('pickaxe', 'pickax', 'pick'))
            elif 'axe' in item_id:
                item_name = random.choice(('ax', 'axe', 'hatchet'))
            elif 'shears' in item_id:
                item_name = random.choice(('shears', 'clippers', 'scissors'))
            elif 'fishing_rod' in item_id:
                item_name = random.choice(
                    ('fishing rod', 'fishing pole', 'rod'))
            elif _armour_slot(item) == 'chest':
                item_name = random.choice(('chestplate', 'tunic', 'vest',
                                           'mail', 'plate'))
            elif _armour_slot(item) == 'head':
                item_name = random.choice(
                    ('helmet', 'hat', 'helm', 'headgear'))
            elif _armour_slot(item) == 'feet':
                item_name = random.choice(('boots', 'shoes'))
            elif "name_tag" in item_id:
                item_name = random.choice(('name tag', 'tag', 'dog tags'))
            elif "horse_armor" in item_id:
                item_name = random.choice(('horse armor', 'barding'))
            elif "shield" in item_id:
                item_name = random.choice(('shield', 'buckler'))
            elif "elytra" in item_id:
                item_name = random.choice(('elytra', 'wings', 'glider'))
            else:
                item_name = _gear_word(item)

            # Owner's name
            name = dungeon.namegen.genname()
            # The plaque
            sb(self.c1 + p[0], materials.get('minecraft:oak_wall_sign'), {'facing': p[1]})
            sb(self.c1 + p[0].up(1), materials.get('minecraft:air'))
            if name.endswith("s"):
                dungeon.addsign(self.c1 + p[0],
                                '',
                                item_name.capitalize(),
                                'of ' + name,
                                ''
                                )
            else:
                dungeon.addsign(self.c1 + p[0],
                                '',
                                name + "'s",
                                item_name,
                                ''
                                )
            # Name the item
            # Special case, tags should just have the name
            if item_id == 'minecraft:name_tag':
                displayname = name
            elif name.endswith("s"):
                displayname = item_name.capitalize() + ' of ' + name
            else:
                displayname = name + "'s " + item_name
            # Build the frame tags
            tags = get_entity_other_tags("item_frame",
                                         Pos=self.c1 + p[2],
                                         Facing=p[3],
                                         ItemRotation=ItemRotation,
                                         ItemTags=self.parent.parent.inventory.buildFrameItemTag(item,customname=displayname))
            # Place the item frame.
            dungeon.addentity(tags)

        name = dungeon.namegen.genname()

        # DEATH KNIGHT! RRRRRAGH!
        if random.random() < .80:
            pos = Vec(3, -2, 3)
            # Always get a weapon
            while True:
                item = weighted_choice(gear)
                if ('bow' in item or
                        'sword' in item or
                        'axe' in item):
                    break
            # Place some lore
            words = random.choice([
                "...some say the corpse of {name} still wanders these halls "
                "clutching his enchanted {item} in his moldering hands...",
                "...Beware! For {name} cheats death to this day...",
                "...I can feel the presence of the {item}... So close. It "
                "calls my name! {name}! {name}!",
                "...They shall never hold the {item}. I will carry it with "
                "me, even in death! -{name}",
                "...My guide, {name}, seems strangely calm in this horrible "
                "place. As if he has been here before..."
            ])
            words = words.format(name=name, item=_gear_word(item))
            note = mctags.item(items.byName("written book").id, components={
                'written_book_content': mctags.written_book(
                    "A torn page", "Unknown", [words])})
            max_lev = (self.c1.y // dungeon.room_height) + 1
            dungeon.addplaceditem(note, max_lev=max_lev)

            # helmet
            while True:
                helmet = weighted_choice(gear)
                if _armour_slot(helmet) == 'head':
                    break
            helmet_tags = mctags.item(items.byName(helmet).id)
            # chest
            while True:
                chest = weighted_choice(gear)
                if _armour_slot(chest) == 'chest':
                    break
            chest_tags = mctags.item(items.byName(chest).id)
            # leggings
            while True:
                leggings = weighted_choice(gear)
                if _armour_slot(leggings) == 'legs':
                    break
            leggings_tags = mctags.item(items.byName(leggings).id)
            # boots
            while True:
                boots = weighted_choice(gear)
                if _armour_slot(boots) == 'feet':
                    break
            boots_tags = mctags.item(items.byName(boots).id)

            tags = get_entity_mob_tags(
                random.choice(
                    ("skeleton","wither_skeleton")
                ),
                Pos=self.c1 + pos,
                CanPickUpLoot=1,
                PersistenceRequired=1,
                CustomName=name
            )
            mctags.set_equipment(
                tags,
                {'feet': boots_tags, 'legs': leggings_tags, 'chest': chest_tags,
                 'head': helmet_tags},
                {'mainhand': 1.0, 'offhand': 1.0,
                 'feet': 0.0, 'legs': 0.0, 'chest': 0.0, 'head': 0.0})
            dungeon.addentity(tags)
        else:
            pos = Vec(5, -2, 5)
            item = weighted_choice(gear)

        # Centerpiece
        if name.endswith("s"):
            displayname = _gear_word(item).capitalize() + ' of ' + name
        else:
            displayname = name + "'s " + _gear_word(item)

        xplevel = (int(self.c1.y // dungeon.room_height) + 1) * 5
        tags = get_entity_item_tags("item",
                                    Pos=self.c1 + pos.up(1),
                                    Age=-32768,
                                    ItemInfo=items.byName(item))
        comps = mctags.components(tags['Item'])
        comps['minecraft:custom_name'] = mctags.text(displayname)
        if 'leather' in item and 'horse' not in item:
            comps['minecraft:dyed_color'] = mctags.Int(
                random.randrange(16777215))
        ench = loottable.enchant_tags(item, xplevel)
        if len(ench) > 0:
            comps['minecraft:enchantments'] = ench
        dungeon.addentity(tags)

        # Hide the room from maps.
        self.hideRoom()


class SecretEnchantingLibrary(SecretRoom):
    """A hidden library with an enchanting table.

    The table sits on a patterned wool floor among bookshelves; there are
    more bookshelves on deeper levels. Two loot chests, an ender chest and
    a named witch are inside."""
    _name = 'secretenchantinglibrary'

    def renderSecretPost(self):
        dungeon = self.parent.parent
        sb = dungeon.setblock
        blocks = dungeon.blocks

        # We need to expand the room one block so we can center the enchanting
        # table. We'll do this one block "back" and one block "right" of the
        # entrance. We also need a frame of reference for the back left corner
        # (bl) and vectors for crossing the room (rt) and (fw) so we can draw
        # everything relative to the hallway orientation.
        # Hall on North side
        if self.direction == 0:
            self.c1 = self.c1.w(1)
            self.c3 = self.c3.s(1)
            bl = self.c3
            rt = Vec(-1, 0, 0)
            fw = Vec(0, 0, -1)
            chests = (bp.WEST, bp.NORTH, bp.EAST)
        # Hall on East side
        if self.direction == 1:
            self.c1 = self.c1.n(1)
            self.c1 = self.c1.w(1)
            bl = Vec(self.c1.x, self.c1.y, self.c3.z)
            rt = Vec(0, 0, -1)
            fw = Vec(1, 0, 0)
            # The same rotation as the other three hall directions.
            chests = (bp.NORTH, bp.EAST, bp.SOUTH)
        # Hall on South side
        if self.direction == 2:
            self.c1 = self.c1.n(1)
            self.c3 = self.c3.e(1)
            bl = self.c1
            rt = Vec(1, 0, 0)
            fw = Vec(0, 0, 1)
            chests = (bp.EAST, bp.SOUTH, bp.WEST)
        # Hall on West Side
        if self.direction == 3:
            self.c3 = self.c3.e(1)
            self.c3 = self.c3.s(1)
            bl = Vec(self.c3.x, self.c1.y, self.c1.z)
            rt = Vec(0, 0, 1)
            fw = Vec(-1, 0, 0)
            chests = (bp.SOUTH, bp.WEST, bp.NORTH)

        # Reform the room (again)
        for q in iterate_cube(self.c1.up(1), self.c3.up(3)):
            sb(q, materials.get('minecraft:air'))
        for q in iterate_cube(self.c1.up(4), self.c3.up(4)):
            sb(q, materials.get('minecraft:stone_brick_slab'), bp.slab('top'), hide=True)
        for q in iterate_cube(self.c1, self.c3):
            sb(q, materials.get('minecraft:chiseled_stone_bricks'))
        for q in iterate_four_walls(self.c1, self.c3, self.parent.parent.room_height - 2):
            sb(q, materials.meta_mossystonebrick)

        # Fancy carpet
        mats = [
            materials.get('minecraft:black_wool'),
            materials.get('minecraft:gray_wool'),
            materials.get('minecraft:light_gray_wool'),
            materials.get('minecraft:orange_wool'),
        ]
        # Random stripe color (skip white, grays, and black)
        hue = random.randint(0, 5)
        stripes = (('orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink'),
                   ('cyan', 'purple', 'blue', 'brown', 'green', 'red'))
        mats[3] = materials.coloured(materials.get('minecraft:white_wool'), stripes[random.randint(0, 1)][hue])

        template = (
            (1, 3, 3, 1, 3, 1, 3, 3, 1),
            (3, 3, 2, 0, 2, 0, 2, 3, 3),
            (3, 2, 0, 2, 0, 2, 0, 2, 3),
            (1, 0, 2, 0, 2, 0, 2, 0, 1),
            (3, 2, 0, 2, 0, 2, 0, 2, 3),
            (1, 0, 2, 0, 2, 0, 2, 0, 1),
            (3, 2, 0, 2, 0, 2, 0, 2, 3),
            (3, 3, 2, 0, 2, 0, 2, 3, 3),
            (1, 3, 3, 3, 3, 3, 3, 3, 1)
        )
        for x in range(9):
            for z in range(9):
                if template[z][x] != 1:
                    p = bl + rt * (x + 1) + fw * (z + 1)
                    sb(p, mats[template[z][x]])
                # Columns
                else:
                    p = bl + rt * (x + 1) + fw * (z + 1)
                    sb(p.up(1), materials.get('minecraft:cobblestone_wall[up=false]'))
                    sb(p.up(2), materials.get('minecraft:cobblestone_wall[up=false]'))
                    sb(p.up(3), materials.get('minecraft:cobblestone_wall[up=false]'))
                    sb(p.up(4), materials.meta_mossystonebrick)

        # Lighting
        for p in (Vec(1, -4, 1), Vec(1, -4, 9),
                  Vec(9, -4, 1), Vec(9, -4, 9),
                  Vec(5, -4, 5)):
            sb(self.c1 + p, materials.get('minecraft:redstone_lamp[lit=true]'), hide=True)
            sb(self.c1 + p.up(1), materials.get('minecraft:redstone_block'), hide=True)

        # The book cases
        levs = int(self.c1.y // dungeon.room_height) + 1
        spots = [
            Vec(5, 2, 3), Vec(5, 1, 3),
            Vec(3, 2, 6), Vec(3, 1, 6),
            Vec(4, 2, 3), Vec(4, 1, 3),
            Vec(3, 2, 4), Vec(3, 1, 4),
            Vec(3, 2, 5), Vec(3, 1, 5)
        ]
        mat = materials.get('minecraft:bookshelf')
        while len(spots) > 0:
            if levs < 1:
                mat = materials.get('minecraft:oak_planks')
            levs -= 1
            s = spots.pop()
            p = (bl + rt * s.x + fw * s.z).up(s.y)
            sb(p, mat)
            p = (bl + rt * 10 - rt * s.x + fw * s.z).up(s.y)
            sb(p, mat)

        # Enchanting table
        p = self.c1 + Vec(5, -1, 5)
        sb(p, materials.get('minecraft:enchanting_table'))
        dungeon.tile_ents[p] = get_tile_entity_tags('enchanting_table', Pos=p)

        # Loot chests
        p = (bl + rt * 1 + fw * 5).up(1)
        sb(p, materials.get('minecraft:chest'), {'facing': chests[0]})
        dungeon.addchest(p)
        p = (bl + rt * 9 + fw * 5).up(1)
        sb(p, materials.get('minecraft:chest'), {'facing': chests[2]})
        dungeon.addchest(p)

        # Ender chest
        p = (bl + rt * 5 + fw * 1).up(1)
        sb(p, materials.get('minecraft:ender_chest'), {'facing': chests[1]})
        dungeon.tile_ents[p] = get_tile_entity_tags('ender_chest', Pos=p)

        # She's a witch!
        tags = get_entity_mob_tags("witch",
                                   Pos=self.c1 + Vec(5, -2, 5) + fw * 2,
                                   PersistenceRequired=1,
                                   CustomName=self.parent.parent.namegen.genname(),
                                   CanPickUpLoot=1
                                   )
        dungeon.addentity(tags)

        # Hide the room from maps.
        self.hideRoom()


class Forge(Blank):
    """A blacksmith's forge.

    Furnaces, a lava pit and a water trough, a crafting table, an anvil,
    cauldron or furnace, and a chest of coal, charcoal, ore and sometimes an
    iron sword. Rooms with low ceilings also get a stone hood above it.
    Needs a room at least 8 blocks wide and long."""
    _name = 'forge'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        dungeon = self.parent.parent
        sb = dungeon.setblock

        # Note: Anvil block damage values are different from when they are
        # in the player's inventory
        mats = [
            (materials.get('minecraft:air'), None),             # 0
            (materials.get('minecraft:furnace'), None),         # 1
            (materials.get('minecraft:smooth_stone_slab[type=double]'), None),      # 2
            (materials.get('minecraft:water'), None),           # 3
            (materials.get('minecraft:bricks'), None),      # 4
            (materials.get('minecraft:smooth_stone_slab'), None),       # 5
            (materials.get('minecraft:lava'), None),            # 6
            (materials.get('minecraft:chest'), None),           # 7
            (materials.get('minecraft:crafting_table'), None),   # 8
            (materials.get('minecraft:anvil[facing=south]'), None),           # 9
            (materials.get('minecraft:chipped_anvil'), {'facing': bp.SOUTH}),  # 10
            (materials.get('minecraft:damaged_anvil'), {'facing': bp.SOUTH}),    # 11
            (materials.get('minecraft:cauldron'), None),        # 12
            (materials.get('minecraft:water_cauldron'), {'level': '1'}),  # 13
            (materials.get('minecraft:water_cauldron'), {'level': '2'}),  # 14
            (materials.get('minecraft:water_cauldron'), {'level': '3'}),  # 15
        ]

        template = [
            [0, 2, 5, 2, 2, 7],
            [2, 3, 4, 6, 6, 2],
            [2, 3, 4, 6, 6, 2],
            [1, 2, 5, 2, 2, 8]
        ]

        # random anvil (or other...)
        anvil_options = ((9, 1),  # New anvil
                         (10, 15),  # Slightly Damged
                         (11, 30),  # Very Damaged
                         (12, 30),  # Empty cauldron
                         (13, 30),  # 1/3 cauldron
                         (14, 30),  # 2/3 cauldron
                         (15, 30),  # Full cauldron
                         (1, 50))  # Furnace!
        template[0][0] = weighted_choice(anvil_options)

        center = self.parent.canvasCenter()
        o = self.parent.loc.trans(center.x - 1,
                                  self.parent.canvasHeight() - 1,
                                  center.z - 2)

        # item, probability, max stack amount
        supply_items = [(items.byName('minecraft:charcoal'), .8, 10),
                        (items.byName('minecraft:coal'), .8, 10),
                        (items.byName('minecraft:iron_ore'), .3, 5),
                        (items.byName('minecraft:gold_ore'), .1, 1),
                        (items.byName('minecraft:iron_sword'), .3, 1)]
        # Generate loot and place chest
        supplyloot = []
        for s in supply_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                supplyloot.append(
                    loottable.Loot.of(
                        s[0], count=amount, slot=len(supplyloot),
                        enchantments=[]))

        for x in range(4):
            for z in range(6):
                p = o.trans(x, 0, z)
                sb(p,
                   mats[template[x][z]][0],
                   mats[template[x][z]][1])
                if mats[template[x][z]][0] == materials.get('minecraft:chest'):
                    dungeon.addchest(p, loot=supplyloot)

        sb(o.trans(0, 0, 3), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.EAST))
        sb(o.trans(0, 0, 4), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.EAST))
        sb(o.trans(3, 0, 3), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.WEST))
        sb(o.trans(3, 0, 4), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.WEST))
        sb(o.trans(1, 0, 5), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.NORTH))
        sb(o.trans(2, 0, 5), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.NORTH))

        # Tall rooms won't have a flume
        if self.parent.canvasHeight() > 4:
            return

        sb(o.trans(0, -2, 3), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.EAST))
        sb(o.trans(0, -2, 4), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.EAST))
        sb(o.trans(3, -2, 3), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.WEST))
        sb(o.trans(3, -2, 4), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.WEST))
        sb(o.trans(1, -2, 5), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.NORTH))
        sb(o.trans(2, -2, 5), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.NORTH))
        sb(o.trans(1, -2, 2), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.SOUTH))
        sb(o.trans(2, -2, 2), materials.get('minecraft:cobblestone_stairs[facing=east]'), bp.stairs(bp.SOUTH))


class Pool(Blank):
    """A round pool of water edged with slabs.

    Needs a room at least 8 blocks wide and long."""
    _name = 'pool'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return
        mat = random.choice((
            materials.get('minecraft:smooth_stone_slab'),
            materials.get('minecraft:cobblestone_slab'),
            materials.get('minecraft:sandstone_slab'),
            materials.get('minecraft:stone_brick_slab')
        ))
        center = self.parent.canvasCenter()
        size = random.randint(4,
                              min(self.parent.canvasWidth(),
                                  self.parent.canvasLength()) - 2)
        p0 = Vec(center.x - size // 2 + 1,
                 self.parent.canvasHeight(),
                 center.z - size // 2 + 1) + self.parent.loc
        p1 = p0.trans(size - 1, 0, size - 1)
        for p in iterate_disc(p0, p1):
            self.parent.parent.setblock(p, materials.get('minecraft:water'))
        for p in iterate_ellipse(p0, p1):
            self.parent.parent.setblock(p, materials._floor)
            self.parent.parent.setblock(p.up(1), mat)


class CircleOfSkulls(Blank):
    """A ring of fence posts topped with mob heads.

    Most posts carry a skull or head (mostly skeleton skulls, sometimes
    zombie, player, creeper or wither skeleton heads), with torches between
    them. Needs a room at least 8 blocks wide and long."""
    _name = 'circleofskulls'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        center = self.parent.canvasCenter()
        size = random.randint(6,
                              min(self.parent.canvasWidth(),
                                  self.parent.canvasLength()) - 1)
        p0 = Vec(center.x - size // 2 + 1,
                 self.parent.canvasHeight(),
                 center.z - size // 2 + 1) + self.parent.loc
        p1 = p0.trans(size - 1, 0, size - 1)

        skulls = (
            (materials.get('minecraft:skeleton_skull'), 50),
            (materials.get('minecraft:zombie_head'), 10),
            (materials.get('minecraft:player_head'), 5),
            (materials.get('minecraft:creeper_head'), 1),
            (materials.get('minecraft:wither_skeleton_skull'), 1),
        )
        custom_skulls = [
            None, # Steve
            "MHF_Alex",
            "MHF_Blaze",
            "MHF_CaveSpider",
            "MHF_Cow",
            "MHF_Enderman",
            "MHF_Golem",
            "MHF_Pig",
            "MHF_PigZombie",
            "MHF_Spider",
            "MHF_Villager"
        ]
        dun = self.parent.parent

        def ensurefloor(p):
            if (dun.blocks[p].material == materials.get('minecraft:air') or
                dun.blocks[p].material == materials.get('minecraft:water') or
                dun.blocks[p].material == materials.get('minecraft:lava')):
                    dun.setblock(p, materials._floor)

        for p in iterate_ellipse(p0, p1):
            if((p.x + p.z) % 2 == 0):
                ensurefloor(p)
                dun.setblock(p.up(1), materials.get('minecraft:oak_fence'))
                # Abort if there is no skull here
                if (random.randint(0, 100) < 33):
                    continue
                skull = weighted_choice(skulls)
                if skull is materials.get('minecraft:player_head'):
                    SkullOwner = random.choice(custom_skulls)
                else:
                    SkullOwner = None
                SkullRot = random.randint(0, 15)
                dun.setblock(p.up(2), skull, {'rotation': str(SkullRot)})
                # The head and its rotation are the block; only a player
                # head needs a block entity field (its profile).
                root_tag = get_tile_entity_tags(eid="skull",
                                                Profile=SkullOwner,
                                                Pos=p.up(2))
                dun.tile_ents[p.up(2)] = root_tag

            elif(random.randint(0, 100) < 33):
                ensurefloor(p)
                dun.setblock(p.up(1), materials.get('minecraft:torch'))


class Cell(Blank):
    """Prison cells.

    Each cell is a small roofed enclosure whose sides are open, barred with
    iron bars, or walled. Bigger rooms get several cells. Needs a room at
    least 8 blocks wide and long."""
    _name = 'cell'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        sb = self.parent.parent.setblock

        mats = [
            (materials.get('minecraft:air'), None),  # 0
            (materials._wall, None),  # 1
            (materials.get('minecraft:iron_bars'), None)  # 2
        ]

        center = self.parent.canvasCenter()

        o = self.parent.loc.trans(center.x - 2,
                                  self.parent.canvasHeight() - 1,
                                  center.z - 2)

        locs = [o]

        # If it's a bigroom, add more cells.
        # 2x2 rooms have no conflicts.
        if (self.parent.size.x == 2 and self.parent.size.z == 2):
            locs.extend([o.trans(5, 0, 0), o.trans(-5, 0, 0)])
            locs.extend([o.trans(0, 0, 5), o.trans(0, 0, -5)])

        # 2x1 rooms need to check for stairwells.
        elif (self.parent.size.x == 2):
            if(self.parent.pos + Vec(0, self.parent.size.y, 0) not in
               self.parent.parent.stairwells):
                locs.extend([o.trans(-5, 0, 0)])
            if(self.parent.pos + Vec(1, self.parent.size.y, 0) not in
               self.parent.parent.stairwells):
                locs.extend([o.trans(5, 0, 0)])

        # 1x2 rooms need to check for stairwells.
        elif (self.parent.size.z == 2):
            if(self.parent.pos + Vec(0, self.parent.size.y, 0) not in
               self.parent.parent.stairwells):
                locs.extend([o.trans(0, 0, -5)])
            if(self.parent.pos + Vec(0, self.parent.size.y, 1) not in
               self.parent.parent.stairwells):
                locs.extend([o.trans(0, 0, 5)])

        for loc in locs:
            # each side has a random chance of being a space, wall, or bars
            n = random.choice((0, 0, 2, 2, 2, 2, 1))
            e = random.choice((0, 0, 2, 2, 2, 2, 1))
            s = random.choice((0, 0, 2, 2, 2, 2, 1))
            w = random.choice((0, 0, 2, 2, 2, 2, 1))

            template = [
                [1, 1, n, n, 1, 1],
                [1, 0, 0, 0, 0, 1],
                [w, 0, 0, 0, 0, e],
                [w, 0, 0, 0, 0, e],
                [1, 0, 0, 0, 0, 1],
                [1, 1, s, s, 1, 1]
            ]

            for x in range(6):
                for z in range(6):
                    p = loc.trans(x, 0, z)
                    sb(p,
                       mats[template[x][z]][0],
                       mats[template[x][z]][1])
                    sb(p.up(1),
                       mats[template[x][z]][0],
                       mats[template[x][z]][1])
                    sb(p.up(2),
                       materials._wall)


class Farm(Blank):
    """Fenced underground garden plots.

    Each plot has a fence with gates and holds one crop: dead bushes, ferns,
    grass, mushrooms, or nether wart on soul sand. Bigger rooms get several
    plots. Needs a room at least 8 blocks wide and long."""
    _name = 'farm'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        center = self.parent.canvasCenter()

        o = self.parent.loc.trans(center.x - 2,
                                  self.parent.canvasHeight() - 1,
                                  center.z - 2)

        locs = [o]

        # If it's a bigroom, add more cells.
        stairs = self.parent.parent.stairwells
        p = self.parent.pos
        y = self.parent.size.y - 1
        # 2x2 rooms N,S,E,W are fine, need to check diagonals.
        if (self.parent.size.x == 2 and self.parent.size.z == 2):
            locs.extend([o.trans(0, 0, -5), o.trans(0, 0, 5),
                         o.trans(5, 0, 0), o.trans(-5, 0, 0)])
            # NW
            if(p + Vec(0, y, 0) not in stairs and
               p + Vec(0, y + 1, 0) not in stairs):
                locs.extend([o.trans(-5, 0, -5)])
            # NE
            if(p + Vec(1, y, 0) not in stairs and
               p + Vec(1, y + 1, 0) not in stairs):
                locs.extend([o.trans(5, 0, -5)])
            # SW
            if(p + Vec(0, y, 1) not in stairs and
               p + Vec(0, y + 1, 1) not in stairs):
                locs.extend([o.trans(-5, 0, 5)])
            # SE
            if(p + Vec(1, y, 1) not in stairs and
               p + Vec(1, y + 1, 1) not in stairs):
                locs.extend([o.trans(5, 0, 5)])

        # 2x1 rooms need to check for stairwells.
        elif (self.parent.size.x == 2):
            if(p + Vec(0, y, 0) not in stairs and
               p + Vec(0, y + 1, 0) not in stairs):
                locs.extend([o.trans(-5, 0, 0)])
            if(p + Vec(1, y, 0) not in stairs and
               p + Vec(1, y + 1, 0) not in stairs):
                locs.extend([o.trans(5, 0, 0)])

        # 1x2 rooms need to check for stairwells.
        elif (self.parent.size.z == 2):
            if(p + Vec(0, y, 0) not in stairs and
               p + Vec(0, y + 1, 0) not in stairs):
                locs.extend([o.trans(0, 0, -5)])
            if(p + Vec(0, y, 1) not in stairs and
               p + Vec(0, y + 1, 1) not in stairs):
                locs.extend([o.trans(0, 0, 5)])

        self.plant(locs)

    def plant(self, locs):
        sb = self.parent.parent.setblock

        crops = [
            (materials.get('minecraft:fern'), None),
            (materials.get('minecraft:short_grass'), None),
            (materials.get('minecraft:dead_bush'), None),
            (materials.get('minecraft:red_mushroom'), None),
            (materials.get('minecraft:brown_mushroom'), None),
            (materials.get('minecraft:nether_wart[age=2]'), None)
        ]

        for loc in locs:
            # choose a random crop. there's a 33% change it'll be a dead bush
            # i mean good lord, it's in an UNDERGROUND ABANDONED dungeon (:
            if(random.randint(0, 100) < 34):
                crop = (materials.get('minecraft:dead_bush'), None)
            else:
                crop = random.choice(crops)

            # choose an appropriate soil
            soil = (materials.get('minecraft:dirt'), None)
            if(crop[0] == materials.get('minecraft:nether_wart[age=2]')):
                soil = (materials.get('minecraft:soul_sand'), None)

            # torches if it needs it to survive
            needsLight = 0
            if(crop[0] == materials.get('minecraft:fern') or crop[0] == materials.get('minecraft:dead_bush')
                    or crop[0] == materials.get('minecraft:short_grass')):
                needsLight = 1

            for x in range(6):
                for z in range(6):
                    p = loc.trans(x, 0, z)
                    if(random.randint(0, 100) < 40):
                        sb(p, crop[0], crop[1])

                    sb(p.down(1), soil[0], soil[1])

                    if(x == 0 or x == 5 or z == 0 or z == 5):
                        sb(p, materials.get('minecraft:oak_fence'))

            if(needsLight == 1):
                sb(loc.trans(0, -1, 5), materials.get('minecraft:torch'))
                sb(loc.trans(5, -1, 5), materials.get('minecraft:torch'))
                sb(loc.trans(5, -1, 0), materials.get('minecraft:torch'))
                sb(loc.trans(0, -1, 0), materials.get('minecraft:torch'))

            # Add some gates
            sb(loc.trans(2, 0, 0), materials.get('minecraft:oak_fence_gate[facing=south]'))
            sb(loc.trans(2, 0, 5), materials.get('minecraft:oak_fence_gate[facing=south]'))


class WildGrowth(Farm):
    """Like Farm, but the plots are overgrown and unfenced.

    They are full of grass, ferns, dead bushes and the odd flower. Vines
    grow over the room, and there is often a rabbit, which may be the
    Killer Rabbit (in which case a Holy Hand Grenade is left in the chest on
    the surface)."""
    _name = 'wildgrowth'

    grassPercentage = 15
    # format: mat, block props, top block props (tall flowers only)
    flowers = [
        ((materials.get('minecraft:air'), None), 80),
        ((materials.get('minecraft:poppy'), None), 4),
        ((materials.get('minecraft:blue_orchid'), None), 4),
        ((materials.get('minecraft:allium'), None), 4),
        ((materials.get('minecraft:azure_bluet'), None), 4),
        ((materials.get('minecraft:red_tulip'), None), 1),
        ((materials.get('minecraft:orange_tulip'), None), 1),
        ((materials.get('minecraft:white_tulip'), None), 1),
        ((materials.get('minecraft:pink_tulip'), None), 1),
        ((materials.get('minecraft:oxeye_daisy'), None), 4),
        ((materials.get('minecraft:dandelion'), None), 4),
        ((materials.get('minecraft:lilac'), _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.get('minecraft:rose_bush'), _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.get('minecraft:peony'), _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.get('minecraft:fern'), None), 40),
        ((materials.get('minecraft:dead_bush'), None), 40),
        ((materials.get('minecraft:short_grass'), None), 40),
        ((materials.get('minecraft:large_fern'), _PLANT_LOWER, _PLANT_UPPER), 40),
        ((materials.get('minecraft:tall_grass'), _PLANT_LOWER, _PLANT_UPPER), 40)
        # (materials.get('minecraft:sunflower'), _PLANT_LOWER, _PLANT_UPPER), #Doesn't look right underground
    ]

    def plant(self, locs):
        sb = self.parent.parent.setblock

        for loc in locs:
            for x in range(6):
                for z in range(6):
                    p = loc.trans(x, 0, z)
                    if(random.randint(0, 100) < 45):
                        flower = weighted_choice(self.flowers)
                        sb(p, flower[0], flower[1])
                        if (len(flower) > 2):   # tall flower
                            sb(p.up(1), flower[0], flower[2])
                        # Place dirt/grass only under flowers
                        if(random.randint(0, 100) < self.grassPercentage):
                            sb(p.down(1), materials.get('minecraft:grass_block'))
                        else:
                            sb(p.down(1), materials.get('minecraft:coarse_dirt'))    # No grass dirt
        # Grow some vines
        sx = self.parent.size.x * self.parent.parent.room_size
        sz = self.parent.size.z * self.parent.parent.room_size
        sy = self.parent.size.y * self.parent.parent.room_height

        c1 = self.parent.loc + Vec(0, 0, 0)
        c3 = c1 + Vec(sx - 1, sy - 2, sz - 1)

        for p in iterate_cube(c1,
                              c3):
            if random.randint(1, 100) <= 20:
                self.parent.parent.vines(p, grow=True)

        # Add a rabbit. Possibly killer.
        if random.randint(1,100) < 75:
            dungeon = self.parent.parent
            pos = self.parent.loc + Vec(8,3,8)
            # 50% chance of a killer rabbit.
            rtype = weighted_choice((
                (0,10),
                (1,10),
                (2,10),
                (3,10),
                (4,10),
                (5,10),
                (99,60),
            ))
            # Add the rabbit entity to the room.
            dungeon.addentity(get_entity_mob_tags('rabbit',
                                         Pos=pos,
                                         RabbitType=rtype,
                                         PersistenceRequired=1))
            # If it's a killer rabbit, add a holy hand grenade to the surface
            # chest.
            if rtype == 99:
                tag = dungeon.inventory.buildFrameItemTag('magic_holy hand grenade of antioch')
                dungeon.addplaceditem(tag, max_lev=0)


class WildGarden(WildGrowth):
    """Like WildGrowth, but with many more flowers and grass blocks."""
    _name = 'wildgarden'

    grassPercentage = 45
    # format: mat, block props, top block props (tall flowers only)
    flowers = [
        ((materials.get('minecraft:air'), None), 20),
        ((materials.get('minecraft:poppy'), None), 4),
        ((materials.get('minecraft:blue_orchid'), None), 4),
        ((materials.get('minecraft:allium'), None), 4),
        ((materials.get('minecraft:azure_bluet'), None), 4),
        ((materials.get('minecraft:red_tulip'), None), 1),
        ((materials.get('minecraft:orange_tulip'), None), 1),
        ((materials.get('minecraft:white_tulip'), None), 1),
        ((materials.get('minecraft:pink_tulip'), None), 1),
        ((materials.get('minecraft:oxeye_daisy'), None), 4),
        ((materials.get('minecraft:dandelion'), None), 4),
        ((materials.get('minecraft:lilac'), _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.get('minecraft:rose_bush'), _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.get('minecraft:peony'), _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.get('minecraft:fern'), None), 2),
        ((materials.get('minecraft:short_grass'), None), 2),
        ((materials.get('minecraft:large_fern'), _PLANT_LOWER, _PLANT_UPPER), 2),
        ((materials.get('minecraft:tall_grass'), _PLANT_LOWER, _PLANT_UPPER), 2)
        # (materials.get('minecraft:sunflower'), _PLANT_LOWER, _PLANT_UPPER), #Doesn't look right underground
    ]


class Chapel(Blank):
    """A chapel with rows of pews and an altar.

    Oak stair pews face an altar, with a carpet down the aisle in a random
    colour. The altar is flanked by a pair of cauldrons of water, redstone
    blocks, banners or chests. Needs a room at least 8 blocks wide and
    long."""
    _name = 'chapel'

    decos = ((materials.get('minecraft:water_cauldron'), {'level': '2'}),
             (materials.get('minecraft:redstone_block'), None),
             (materials.get('minecraft:white_banner[rotation=0]'), {'rotation': '4'}),
             (materials.get('minecraft:chest'), {'facing': bp.EAST}))

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        # Choose a carpet color
        # (Exclude some of the gaudier colours, e.g. pinks)
        carpetColor = random.choice(['white', 'orange', 'light_blue', 'gray', 'light_gray',
                                     'cyan', 'purple', 'blue', 'brown', 'green', 'red',
                                     'black'])
        wool = materials.coloured(materials.get('minecraft:white_wool'), carpetColor)
        carpet = materials.coloured(materials.get('minecraft:white_carpet'), carpetColor)

        sb = self.parent.parent.setblock

        center = self.parent.canvasCenter()
        o = self.parent.loc.trans(center.x,
                                  self.parent.canvasHeight() - 1,
                                  center.z + 1)

        # Adjust size for stairs and entrances.
        # If it's a bigroom, add more cells.
        stairs = self.parent.parent.stairwells
        p = self.parent.pos
        y = self.parent.size.y - 1
        N_margin = 1
        S_margin = 1
        E_margin = 3
        W_margin = 1
        carpet_pos = -1
        # 2x1 rooms we may shrink on X
        if (self.parent.size.x == 2 and self.parent.size.z == 1):
            if(p + Vec(0, y, 0) in stairs or
               p + Vec(0, y + 1, 0) in stairs):
                W_margin += 8
            if(p + Vec(1, y, 0) in stairs or
               p + Vec(1, y + 1, 0) in stairs):
                E_margin += 8
        # 1x2 rooms may shrink on Z
        elif (self.parent.size.x == 1 and self.parent.size.z == 2):
            if(p + Vec(0, y, 0) in stairs or
               p + Vec(0, y + 1, 0) in stairs):
                N_margin += 8
                carpet_pos += 4
            if(p + Vec(0, y, 1) in stairs or
               p + Vec(0, y + 1, 1) in stairs):
                S_margin += 8
                carpet_pos -= 4
        # 2x2 rooms may shrink on Z
        elif (self.parent.size.z == 2):
            if(p + Vec(0, y, 0) in stairs or
               p + Vec(0, y + 1, 0) in stairs or
               p + Vec(1, y, 0) in stairs or
               p + Vec(1, y + 1, 0) in stairs):
                N_margin += 8
                carpet_pos += 4
            if(p + Vec(0, y, 1) in stairs or
               p + Vec(0, y + 1, 1) in stairs or
               p + Vec(1, y, 1) in stairs or
               p + Vec(1, y + 1, 1) in stairs):
                S_margin += 8
                carpet_pos -= 4

        # pews
        for x in range(-1 * self.parent.canvasWidth() // 2 + W_margin,
                        self.parent.canvasWidth() // 2 - E_margin, 1):
            for z in range(-1 * self.parent.canvasLength() // 2 + N_margin,
                            self.parent.canvasLength() // 2 - S_margin, 1):
                p = o.trans(x, 0, z)
                if(z == carpet_pos or z == carpet_pos + 1):
                    sb(p.down(1), wool)
                    sb(p, carpet)
                elif(x % 2 == 0):
                    sb(p,
                       materials.get('minecraft:oak_stairs[facing=east]'), bp.stairs(bp.WEST))

        # carpet continues in front of pews
        for x in range(self.parent.canvasWidth() // 2 - E_margin,
                        self.parent.canvasWidth() // 2 - E_margin + 3, 1):
            for z in range(carpet_pos, carpet_pos + 2, 1):
                p = o.trans(x, 0, z)
                sb(p.down(1), wool)
                sb(p, carpet)

        #altar and deco
        deco = random.choice(self.decos)

        mats = [
            (materials.get('minecraft:air'), None),  # 0
            deco,  # 1
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.SOUTH, True)),  # 2
            (materials.get('minecraft:stone_brick_stairs[facing=east]'), bp.stairs(bp.NORTH, True))  # 3
        ]

        template = [1, 0, 2, 3, 0, 1]

        for z in range(6):
            p = o.trans(
                self.parent.canvasWidth() //
                2 -
                1,
                0,
                z +
                carpet_pos -
                2)
            sb(p,
               mats[template[z]][0],
               mats[template[z]][1])
            # Special case for banners
            if (mats[template[z]][0] == materials.get('minecraft:white_banner[rotation=0]')):
                self.parent.parent.adddungeonbanner(p)
            # Special case for chests
            elif (mats[template[z]][0] == materials.get('minecraft:chest')):
                self.parent.parent.addchest(p, loot=None)


class ConstructionArea(Blank):
    """A room still under construction.

    Parts of the walls are replaced with wooden fence "rebar", wall torches
    are removed, and the floor is scattered with crafting tables, piles of
    stone, logs, wooden scaffolds and chests of tools and building
    supplies, with the odd damaged anvil. Needs a room at least 6 blocks
    wide and long."""
    _name = 'constructionarea'

    def render(self):
        if (self.parent.canvasWidth() < 6 or self.parent.canvasLength() < 6):
            return

        sb = self.parent.parent.setblock
        gb = self.parent.parent.getblock
        pn = perlin.SimplexNoise(256)
        loc = self.parent.loc + Vec(0, -1, 0)

        # Replace some wall sections with wooden "rebar"
        for x in range(self.parent.parent.room_size * self.parent.size.x):
            for z in range(self.parent.parent.room_size * self.parent.size.z):
                for y in range(self.parent.parent.room_height * self.parent.size.y - 3):
                    p = self.parent.loc.trans(x, y, z) + Vec(0, 1, 0)
                    if (gb(p) == materials._wall and
                            pn.noise3(p.x / 4.0, (p.y + 1337) / 4.0, p.z / 4.0) < 0):
                        sb(p, materials.get('minecraft:oak_fence'))
                    elif (gb(p) == materials.get('minecraft:torch')):
                        sb(p, materials.get('minecraft:air'))

        # Place some random tools and equipment around the room.
        canvas = set(iterate_points_inside_flat_poly(*self.parent.canvas))
        area = len(canvas)
        y_level = random.choice(list(canvas)).y

        # If it's a big room we may need to mask off areas.
        stairs = self.parent.parent.stairwells
        p = self.parent.pos
        y = self.parent.size.y - 1
        # NW
        if(p + Vec(0, y, 0) in stairs or
           p + Vec(0, y + 1, 0) in stairs):
            canvas = canvas - set(iterate_cube(Vec(0, y_level, 0),
                                               Vec(15, y_level, 15)))
        if(self.parent.size.x == 2):
            if(p + Vec(1, y, 0) in stairs or
               p + Vec(1, y + 1, 0) in stairs):
                canvas = canvas - set(iterate_cube(Vec(16, y_level, 0),
                                                   Vec(32, y_level, 15)))
        if(self.parent.size.z == 2):
            if(p + Vec(0, y, 1) in stairs or
               p + Vec(0, y + 1, 1) in stairs):
                canvas = canvas - set(iterate_cube(Vec(0, y_level, 16),
                                                   Vec(15, y_level, 32)))
        if(self.parent.size.x == 2 and self.parent.size.z == 2):
            if(p + Vec(1, y, 1) in stairs or
               p + Vec(1, y + 1, 1) in stairs):
                canvas = canvas - set(iterate_cube(Vec(16, y_level, 32),
                                                   Vec(16, y_level, 32)))

        # A few crafting tables
        num = int(area // 128) + 1
        if num > 0:
            for x in range(num):
                p = random.choice(list(canvas))
                canvas.remove(p)
                sb(p + loc, materials.get('minecraft:crafting_table'))
                sb(p.down(1) + loc, materials._floor)

        # Some piles of wall blocks
        num = int(area // 128) + 2
        if num > 0:
            for x in range(num):
                p = random.choice(list(canvas))
                canvas.remove(p)
                sb(p + loc, materials._wall)
                sb(p.down(1) + loc, materials._floor)

        # Some supply chests
        num = int(area // 256) + 1
        if num > 0:
            for x in range(num):
                p = random.choice(list(canvas))
                canvas.remove(p)
                sb(p + loc, materials.get('minecraft:chest'))
                sb(p.down(1) + loc, materials._floor)

                # item, probability, max stack amount
                supply_items = [(items.byName('minecraft:wooden_pickaxe'), 1, 1),
                                (items.byName('minecraft:stone_pickaxe'), .5, 1),
                                (items.byName('minecraft:iron_pickaxe'), .1, 1),
                                (items.byName('minecraft:diamond_pickaxe'), .02, 1),
                                (items.byName('minecraft:wooden_axe'), .8, 1),
                                (items.byName('minecraft:stone_axe'), .3, 1),
                                (items.byName('minecraft:iron_axe'), .1, 1),
                                (items.byName('minecraft:diamond_axe'), .02, 1),
                                (items.byName('minecraft:wooden_shovel'), .8, 1),
                                (items.byName('minecraft:stone_shovel'), .3, 1),
                                (items.byName('minecraft:iron_shovel'), .1, 1),
                                (items.byName('minecraft:diamond_shovel'), .02, 1),
                                (items.byName('minecraft:oak_planks'), .5, 10),
                                (items.byName('minecraft:oak_slab'), .5, 10),
                                (items.byName('minecraft:oak_fence'), .5, 10),
                                (items.byName('minecraft:clock'), .1, 1),
                                (items.byName('minecraft:compass'), .1, 1),
                                (items.byName('minecraft:stone_bricks'), 1, 10)]
                # Generate loot and place chest
                supplyloot = []
                for s in supply_items:
                    if (random.random() < s[1]):
                        amount = random.randint(1, min(s[2], s[0].maxstack))
                        supplyloot.append(
                            loottable.Loot.of(
                                s[0], count=amount, slot=len(supplyloot),
                                enchantments=[]))
                self.parent.parent.addchest(p + loc, loot=supplyloot)

        # Rarely, a damaged anvil
        if random.random() < .1:
            p = random.choice(list(canvas))
            canvas.remove(p)
            sb(p + loc, materials.get('minecraft:damaged_anvil'), {'facing': bp.SOUTH})
            sb(p.down(1) + loc, materials._floor)

        # Some random lumber
        num = int(area // 128) + 2
        trys = 0
        while (num > 0 and trys < 100):
            trys += 1
            p = random.choice(list(canvas))
            d = random.choice([Vec(1, 0, 0), Vec(0, 0, 1)])
            # Make sure we have room for this log
            if (p + d not in canvas or
                    p + d * 2 not in canvas):
                continue

            props = {'axis': 'x'}
            if d == Vec(0, 0, 1):
                props = {'axis': 'z'}
            num -= 1
            canvas.remove(p)
            canvas.remove(p + d)
            canvas.remove(p + d * 2)
            sb(p + loc, materials.get('minecraft:oak_log'), props)
            sb(p.down(1) + loc, materials._floor)
            sb(p + d + loc, materials.get('minecraft:oak_log'), props)
            sb(p.down(1) + d + loc, materials._floor)
            sb(p + d * 2 + loc, materials.get('minecraft:oak_log'), props)
            sb(p.down(1) + d * 2 + loc, materials._floor)
            # maybe stack them
            if (random.random() < .5):
                p += Vec(0, -1, 0)
                sb(p + loc, materials.get('minecraft:oak_log'), props)
                sb(p + d + loc, materials.get('minecraft:oak_log'), props)
                sb(p + d * 2 + loc, materials.get('minecraft:oak_log'), props)

        # Scaffolding
        num = int(area // 128) + 1
        trys = 0
        while (num > 0 and trys < 100):
            trys += 1
            p = random.choice(list(canvas))
            d = [Vec(1, 0, 0), Vec(0, 0, 1), Vec(1, 0, 1),
                 Vec(0, 0, -1), Vec(1, 0, -1),
                 Vec(0, 0, 2), Vec(1, 0, 2),
                 Vec(2, 0, 0), Vec(2, 0, 1),
                 Vec(-1, 0, 0), Vec(-1, 0, 1),
                 Vec(0, 0, 0)]
            # Make sure we have room for this scaffold
            # Check that all offsets are a subset of the remaining canvas.
            # The extra offsets are to allow for a one block space near the
            # scaffold so the fence blocks don't try to connect to anything.
            # Plus it just looks better to have some spacing.
            if (set([p + x for x in d]) <= canvas) is False:
                continue

            num -= 1
            canvas.remove(p)
            canvas.remove(p + d[0])
            canvas.remove(p + d[1])
            canvas.remove(p + d[2])
            p += Vec(0, 1, 0)
            sb(p + loc, materials._floor)
            sb(p + d[0] + loc, materials._floor)
            sb(p + d[1] + loc, materials._floor)
            sb(p + d[2] + loc, materials._floor)
            p += Vec(0, -1, 0)
            sb(p + loc, materials.get('minecraft:oak_fence'))
            sb(p + d[0] + loc, materials.get('minecraft:oak_fence'))
            sb(p + d[1] + loc, materials.get('minecraft:oak_fence'))
            sb(p + d[2] + loc, materials.get('minecraft:oak_fence'))
            p += Vec(0, -1, 0)
            sb(p + loc, materials.get('minecraft:oak_fence'))
            sb(p + d[0] + loc, materials.get('minecraft:oak_fence'))
            sb(p + d[1] + loc, materials.get('minecraft:oak_fence'))
            sb(p + d[2] + loc, materials.get('minecraft:oak_fence'))
            p += Vec(0, -1, 0)
            sb(p + loc, materials.get('minecraft:oak_slab'))
            sb(p + d[0] + loc, materials.get('minecraft:oak_slab'))
            sb(p + d[1] + loc, materials.get('minecraft:oak_slab'))
            sb(p + d[2] + loc, materials.get('minecraft:oak_slab'))


# Catalog the features we know about.
_features = {}
# List of classes in this module.
for name, obj in inspect.getmembers(sys.modules[__name__], inspect.isclass):
    # Only count the ones that are subclasses if of features.Blank
    if issubclass(obj, Blank):
        _features[obj._name] = obj


def new(name, parent):
    '''Return a new instance of the feature of a given name. Supply the parent
    dungeon object.'''
    if name in list(_features.keys()):
        return _features[name](parent)
    return Blank(parent)
