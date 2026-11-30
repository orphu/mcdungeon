import sys
import inspect

import materials
import loottable
import items
import shop
from utils import *
import blockprops as bp
import perlin
from pymclevel import nbt


def _skull_material(skull_type):
    '''Floor-standing head block for a 1.12 SkullType number.'''
    return {0: materials.MobHead,               # Skeleton
            1: materials.WitherSkeletonSkull,
            2: materials.ZombieHead,
            3: materials.PlayerHead,
            4: materials.CreeperHead,
            5: materials.DragonHead}[skull_type]


# Lower and upper halves of two block tall plants.
_PLANT_LOWER = {'half': 'lower'}
_PLANT_UPPER = {'half': 'upper'}


# Wool and carpet blocks indexed by their 1.12 colour data value.
_WOOL_BY_COLOUR = (
    materials.Wool, materials.OrangeWool, materials.MagentaWool,
    materials.LightBlueWool, materials.YellowWool, materials.LightGreenWool,
    materials.PinkWool, materials.GrayWool, materials.LightGrayWool,
    materials.CyanWool, materials.PurpleWool, materials.BlueWool,
    materials.BrownWool, materials.DarkGreenWool, materials.RedWool,
    materials.BlackWool)
_CARPET_BY_COLOUR = (
    materials.WhiteCarpet, materials.OrangeCarpet, materials.MagentaCarpet,
    materials.LightBlueCarpet, materials.YellowCarpet,
    materials.LightGreenCarpet, materials.PinkCarpet, materials.GrayCarpet,
    materials.LightGrayCarpet, materials.CyanCarpet, materials.PurpleCarpet,
    materials.BlueCarpet, materials.BrownCarpet, materials.DarkGreenCarpet,
    materials.RedCarpet, materials.BlackCarpet)


class Blank(object):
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
            self.parent.parent.setblock(p, materials.Air)
        # Walls
        for p in iterate_four_walls(wstart,
                                    wstart.trans(5, 0, 5),
                                    self.height):
            self.parent.parent.setblock(p, materials._wall)
        # Lower level openings
        # W side
        for p in iterate_cube(wstart.trans(1, 0, 0), wstart.trans(4, -3, 0)):
            self.parent.parent.setblock(p, materials.Air)
        # E side
        for p in iterate_cube(wstart.trans(1, 0, 5), wstart.trans(4, -3, 5)):
            self.parent.parent.setblock(p, materials.Air)
        # N side
        for p in iterate_cube(wstart.trans(0, 0, 1), wstart.trans(0, -3, 4)):
            self.parent.parent.setblock(p, materials.Air)
        # S side
        for p in iterate_cube(wstart.trans(5, 0, 1), wstart.trans(5, -3, 4)):
            self.parent.parent.setblock(p, materials.Air)
        # Draw the staircase
        mat = materials.StoneSlab
        for p in iterate_spiral(Vec(0, 0, 0),
                                Vec(4, 0, 4),
                                self.height * 2 + 2):
            self.parent.parent.setblock(start.trans(p.x,
                                                    floor(float(p.y) / 2.0),
                                                    p.z),
                                        mat,
                                        bp.slab('top') if p.y % 2 else None)


class Stairwell(Blank):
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
                self.parent.parent.setblock(x, materials.Air)
            mat = random.choice([
                (materials.StoneStairs, materials.meta_mossycobble),
                (materials.OakWoodStairs, materials.Wood),
                (materials.StoneBrickStairs, materials.meta_stonedungeon)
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
        decos = ((materials.WaterCauldron, {'level': '2'}),
                 (materials.Torch, None),
                 (materials.FlowerPot, None),
                 (materials.StoneDoubleSlab, None),
                 (materials.Air, None))

        deco = random.choice(decos)

        sb(start.trans(1, -1, 1), deco[0], deco[1])
        sb(start.trans(4, -1, 1), deco[0], deco[1])
        # Add entity data if flower pot was chosen
        if deco[0] == materials.FlowerPot:
            dungeon.addflowerpot(start.trans(1, -1, 1), itemname="dead bush")
            dungeon.addflowerpot(start.trans(4, -1, 1), itemname="dead bush")

        # using the following materials...
        mats = [
            (materials.Air, None),  # 0
            (materials.StoneBrick, None),  # 1
            (materials.StoneBrickStairs, bp.stairs(bp.SOUTH, True)),  # 2 upside down ascending south
            (materials.StoneBrickStairs, bp.stairs(bp.EAST)),  # 3 ascending east
            (materials.StoneBrickStairs, bp.stairs(bp.WEST)),  # 4 ascending west
            (materials.StoneBrickStairs, bp.stairs(bp.NORTH)),  # 5 ascending north
            (materials.StoneBrickStairs, bp.stairs(bp.NORTH, True)),  # 6 upside down ascending north
            (materials.WallTorch, {'facing': bp.SOUTH})  # 7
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
            (materials.Air, None),  # 0
            (materials.StoneBrick, None),  # 1
            (materials.Ladder, {'facing': bp.SOUTH}),  # 2 facing south
            (materials.Ladder, {'facing': bp.NORTH}),  # 3 facing north
            (materials.StoneBrickStairs, bp.stairs(bp.SOUTH, True)),  # 4 upside down ascending south
            (materials.StoneBrickStairs, bp.stairs(bp.NORTH, True)),  # 5 upside down ascending north
            (materials.IronBars, None)  # 6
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
            sb(x, materials.Ladder, {'facing': bp.SOUTH})


class Scaffolding(Stairwell):
    _name = 'scaffolding'
    _is_stairwell = True

    def render(self):
        self.clearSubfloor()
        # create a shortcut to the set block fN
        sb = self.parent.parent.setblock

        start = self.parent.loc.trans(5, self.parent.parent.room_height - 2, 5)
        start = start.trans(0, -7, 0)

        mats = [
            (materials.Air, None),  # 0
            (materials.Fence, None),  # 1
            (materials.OakWoodSlab, None),  # 2
            (materials.OakWoodStairs, bp.stairs(bp.EAST)),  # 3 Acending East
            (materials.OakWoodStairs, bp.stairs(bp.NORTH))  # 4 Ascending North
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
    _name = 'chasm'
    material = materials.Air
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
    _name = 'lavachasm'
    material = materials.Lava
    depth = 0


class River(Chasm):
    _name = 'river'
    material = materials.Water
    depth = 0


class Columns(Blank):
    _name = 'columns'

    mats = (
        materials.Stone,
        materials.Wood,
        materials.Spruce,
        materials.Jungle,
        materials.Acacia,
        materials.DarkOak,
        materials.ChiseledSandstone,
        materials.SmoothSandstone,
        materials.ChiseledRedSandstone,
        materials.SmoothRedSandstone,
        materials.StoneDoubleSlab,
        materials.Obsidian,
        materials.StoneBrick,
        materials.meta_mossycobblewall,
        materials.meta_mossystonebrick,
        materials.meta_stonedungeon,
        materials.IronBars,
        materials.Fence,
        materials.NetherBrick,
        materials.NetherBrickFence,
        materials.Glowstone,
        materials.Prismarine,
        materials.PrismarineBricks,
        materials.DarkPrismarine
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
    _name = 'arcane'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        # Custom block placer. Don't place stuff where things already exist,
        # also check for things we aren't alowed to place stuff on.
        dun = self.parent.parent

        def sb(p, mat):
            if (p in dun.blocks and
                    dun.blocks[p].material == materials.Air and
                    dun.blocks[p.down(1)].material != materials.Farmland and
                    dun.blocks[p.down(1)].material != materials.SoulSand and
                    dun.blocks[p.down(1)].material != materials.Water and
                    dun.blocks[p.down(1)].material != materials.Lava and
                    dun.blocks[p.down(1)].material != materials.CobblestoneSlab and
                    dun.blocks[p.down(1)].material != materials.StillWater):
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
                        sb(q, materials.RedstoneWire)
                        sb(q.trans(1, 0, 0), materials.RedstoneWire)
                        sb(q.trans(0, 0, 1), materials.RedstoneWire)
                        sb(q.trans(1, 0, 1), materials.RedstoneWire)
            return

        if mode == 'conc':
            center = self.parent.canvasCenter()
            c = self.parent.loc + Vec(center.x,
                                      self.parent.canvasHeight() - 1,
                                      center.z)
            sb(c, materials.RedstoneWire)
            for p in iterate_ellipse(c.trans(-2, 0, -2), c.trans(2, 0, 2)):
                sb(p, materials.RedstoneWire)
            for p in iterate_ellipse(c.trans(-4, 0, -4), c.trans(4, 0, 4)):
                sb(p, materials.RedstoneWire)
            return

        center = self.parent.canvasCenter()
        c = self.parent.loc + Vec(center.x,
                                  self.parent.canvasHeight() - 1,
                                  center.z)
        for p in iterate_cube(c.n(4), c.s(4)):
            sb(p, materials.RedstoneWire)
        for p in iterate_cube(c.e(4), c.w(4)):
            sb(p, materials.RedstoneWire)
        for p in iterate_four_walls(c.trans(-2, 0, -2), c.trans(2, 0, 2), 0):
            sb(p, materials.RedstoneWire)


class Mushrooms(Blank):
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
                    dun.blocks[p].material == materials.Air and
                    dun.blocks[p.down(1)].material != materials.Farmland and
                    dun.blocks[p.down(1)].material != materials.SoulSand and
                    dun.blocks[p.down(1)].material != materials.Water and
                    dun.blocks[p.down(1)].material != materials.StillWater):
                if mat == '':
                    mat = random.choice([materials.RedMushroom,
                                         materials.BrownMushroom,
                                         materials.Air])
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
                        sb(q, materials.Fence)
                        sb(q.up(1), materials.WoodenPressurePlate)
                    # Seating
                    q = p + Vec(5, 0, 6)
                    o = random.randint(0, 1)
                    while o <= 5:
                        sb(q.e(o), materials.OakWoodStairs, bp.stairs(bp.NORTH))
                        o += random.randint(2, 3)
                    q = p + Vec(5, 0, 9)
                    o = random.randint(0, 1)
                    while o <= 5:
                        sb(q.e(o), materials.OakWoodStairs, bp.stairs(bp.SOUTH))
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
            sb(p.up(1), materials.IronBars)
        for p in iterate_disc(p0, p1):
            sb(p, materials.Netherrack)
            sb(p.up(1), materials.Fire)


class Dais(Blank):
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
                                  materials.Stone,
                                  materials.StoneBrick])
        steps = random.choice([materials.CobblestoneSlab,
                               materials.StoneSlab,
                               materials.StoneBrickSlab])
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
                self.parent.parent.setblock(p, materials.Fence)
                self.parent.parent.setblock(p.up(1), materials.Fence)
                self.parent.parent.setblock(p.up(2), materials.Torch)
        for p in pfunc(p0, p1):
            self.parent.parent.setblock(p.up(1), platform)
        for p in sfunc(p0, p1, 0):
            if self.parent.parent.blocks[p.up(2)].material != materials.Fence:
                self.parent.parent.setblock(p.up(1), steps)


class SecretRoom(Blank):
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
            sb(q, materials.Air)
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
            [materials.Air, None],                  # 0 (ignore these)
            [materials.Air, None],                  # 1
            [materials._wall, None],                # 2
            [materials.Stone, None],                # 3
            [materials._wall, None],                # 4
            [materials.RedstoneWire, None],         # 5
            [materials.StickyPiston, piston(bp.SOUTH)],         # 6 - toggle piston
            [materials.RedstoneWallTorch, rtorch(bp.WEST)],     # 7
            [materials._ceiling, None],             # 8
            [materials.StickyPiston, piston(bp.WEST)],          # 9 - pusher piston
            [materials.RedstoneRepeaterOff, repeater(bp.EAST, 1)],  # 10 - piston repeater
            [materials.RedstoneRepeaterOff, repeater(bp.EAST, 2)],  # 11 - toggle repeater
            [materials.Glowstone, None],            # 12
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
        while (p + dl) not in blocks or blocks[p + dl].material != materials.Air:
            sb(p.up(1), materials.Air, hide=True)
            sb(p, materials.RedstoneWire, hide=True)
            sb(p.down(1), materials.Stone, blank=True)
            p = p + dl
        sb(p, materials._wall, lock=True)
        sb(p + dl, materials.StoneButton,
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
                sb(q, materials.Air, lock=True)
                sb(q - dl, materials.Air, lock=True)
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
    _name = 'secretstudy'

    def renderSecretPost(self):
        sb = self.parent.parent.setblock
        dungeon = self.parent.parent
        blocks = dungeon.blocks

        # Bookshelves
        for p in iterate_four_walls(Vec(1, -1, 1), Vec(8, -1, 8), 2):
            if (p.x not in (3, 6) and
                    p.z not in (3, 6)):
                sb(self.c1 + p, materials.Bookshelf)
            else:
                sb(self.c1 + p, materials.Air)

        # Framed study stuff
        loot = weighted_choice((("clock", 4),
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
            sb(self.c1 + p, materials.Fence)
            sb(self.c1 + p.up(1), materials.Torch)

        # Desk
        mats = [
            (materials.Air, None),          # 0
            (materials.OakWoodStairs, bp.stairs(bp.NORTH, True)),  # 1
            (materials.Chest, None),        # 2
            (materials.CraftingTable, None),  # 3
            (materials.WallSign, None),     # 4
            (materials.OakWoodStairs, None),  # 5
            (materials.OakWoodStairs, bp.stairs(bp.SOUTH, True)),  # 6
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
            sb(self.c1.trans(4, -2, 4), materials.Cake,
               {'bites': str(random.randrange(0, 6))})
        elif (random.random() < 0.4):
            flowers = ("poppy", "blue orchid", "allium", "azure bluet",
                       "red tulip", "orange tulip", "white tulip", "pink tulip",
                       "oxeye daisy", "dandelion", "fern", "cactus")
            sb(self.c1.trans(4, -2, 4), materials.FlowerPot)
            dungeon.addflowerpot(self.c1.trans(4, -2, 4),
                                 itemname=random.choice(flowers))
        else:
            sb(self.c1.trans(4, -2, 4), materials.Torch)

        # A chest in a study should have writing supplies :)
        # item, probability, max stack amount
        writing_items = [(items.byName('written book'), 1, 1),
                         (items.byName('knowledge book'), 0.66, 1),
                         (items.byName('written book'), 0.33, 1),
                         (items.byName('book'), 0.7, 5),
                         (items.byName('paper'), 0.8, 10),
                         (items.byName('ink sac'), 0.9, 5),
                         (items.byName('feather'), 0.9, 10),
                         (items.byName('leather'), 0.4, 5),
                         (items.byName('apple'), 0.2, 1)]
        # Generate desk loot and place chest
        deskloot = []
        for s in writing_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                deskloot.append(
                    loottable.Loot(
                        len(deskloot),
                        amount,
                        s[0].value,
                        s[0].data,
                        '',
                        flag=s[0].flag))
        dungeon.addchest(self.c1.trans(4, -1, 6), loot=deskloot)

        dungeon.cobwebs(self.c1.up(4), self.c3)

        # Hide the room from maps.
        self.hideRoom()

class SecretAlchemyLab(SecretRoom):
    _name = 'secretalchemylab'

    def renderSecretPost(self):
        sb = self.parent.parent.setblock
        blocks = self.parent.parent.blocks

        # Bookshelves
        for p in iterate_four_walls(Vec(1, -1, 1), Vec(8, -1, 8), 2):
            if (p.x not in (3, 6) and
                    p.z not in (3, 6)):
                sb(self.c1 + p, materials.Bookshelf)
            else:
                sb(self.c1 + p, materials.Air)

        # Lighting
        for p in (Vec(2, -1, 2), Vec(2, -1, 7),
                  Vec(7, -1, 2), Vec(7, -1, 7)):
            sb(self.c1 + p, materials.Fence)
            sb(self.c1 + p.up(1), materials.Torch)

        # Desk
        mats = [
            (materials.Air, None),          # 0
            (materials.OakWoodStairs, bp.stairs(bp.NORTH, True)),  # 1
            (materials.Chest, None),        # 2
            (materials.CraftingTable, None),  # 3
            (materials.WallSign, None),     # 4
            (materials.OakWoodStairs, None),  # 5
            (materials.OakWoodStairs, bp.stairs(bp.SOUTH, True)),  # 6
            (materials.OakWoodSlab, bp.slab('top'))    # 7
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
        sb(self.c1.trans(4, -2, 5), materials.Torch)

        # Wither skulls are rare
        SkullType = weighted_choice(((0, 30), (1, 1)))
        SkullRot = random.randint(0, 15)
        sb(self.c1.trans(4, -2, 3), _skull_material(SkullType),
           {'rotation': str(SkullRot)})
        root_tag = nbt.TAG_Compound()
        root_tag['id'] = nbt.TAG_String('Skull')
        root_tag['x'] = nbt.TAG_Int(self.c1.trans(4, -2, 3).x)
        root_tag['y'] = nbt.TAG_Int(self.c1.trans(4, -2, 3).y)
        root_tag['z'] = nbt.TAG_Int(self.c1.trans(4, -2, 3).z)
        root_tag['SkullType'] = nbt.TAG_Byte(SkullType)
        root_tag['Rot'] = nbt.TAG_Byte(SkullRot)
        self.parent.parent.tile_ents[self.c1.trans(4, -2, 3)] = root_tag
        #
        sb(self.c1.trans(4, -2, 4), materials.BrewingStand)
        root_tag = nbt.TAG_Compound()
        root_tag['id'] = nbt.TAG_String('brewing_stand')
        root_tag['x'] = nbt.TAG_Int(self.c1.trans(4, -2, 4).x)
        root_tag['y'] = nbt.TAG_Int(self.c1.trans(4, -2, 4).y)
        root_tag['z'] = nbt.TAG_Int(self.c1.trans(4, -2, 4).z)
        self.parent.parent.tile_ents[self.c1.trans(4, -2, 4)] = root_tag

        # A chest in an alchemy lab should have brewing supplies :)
        # item, probability, max stack amount
        writing_items = [(items.byName('glass bottle'), 1, 5),
                         (items.byName('book'), 0.7, 5),
                         (items.byName('paper'), 0.8, 10),
                         (items.byName('nether wart'), 0.3, 5),
                         (items.byName('glowstone dust'), 0.3, 5),
                         (items.byName('redstone dust'), 0.3, 5),
                         (items.byName('fermented spider eye'), 0.3, 5),
                         (items.byName('magma cream'), 0.1, 2),
                         (items.byName('sugar'), 0.2, 5),
                         (items.byName('glistering melon'), 0.2, 2),
                         (items.byName('spider eye'), 0.2, 5),
                         (items.byName('ghast tear'), 0.2, 2),
                         (items.byName('blaze powder'), 0.2, 1),
                         (items.byName('gunpowder'), 0.4, 3),
                         (items.byName('golden carrot'), 0.2, 1)]
        # Generate desk loot and place chest
        deskloot = []
        for s in writing_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                deskloot.append(
                    loottable.Loot(
                        len(deskloot),
                        amount,
                        s[0].value,
                        s[0].data,
                        '',
                        flag=s[0].flag))
        self.parent.parent.addchest(self.c1.trans(4, -1, 6), loot=deskloot)

        self.parent.parent.cobwebs(self.c1.up(4), self.c3)

        # Hide the room from maps.
        self.hideRoom()

class SecretSepulchure(SecretRoom):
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
        bone = items.byName('bone')
        for slot in range(11, 15, 1):
            loota.append(loottable.Loot(slot, 1, bone.value, bone.data, ''))
            lootb.append(loottable.Loot(slot, 1, bone.value, bone.data, ''))
        for slot in range(18, 27, 1):
            loota.append(loottable.Loot(slot, 1, bone.value, bone.data, ''))
        for slot in range(0, 9, 1):
            lootb.append(loottable.Loot(slot, 1, bone.value, bone.data, ''))

        # Random stuff to be buried with. Like Crypt, but not as good.
        lootc = [(items.byName('iron ingot'), 5),
                 (items.byName('written book'), 10),
                 (items.byName('knowledge book'), 10),
                 (items.byName('bow'), 10),
                 (items.byName('diamond'), 5),
                 (items.byName('gold ingot'), 5),
                 (items.byName('bowl'), 10),
                 (items.byName('feather'), 10),
                 (items.byName('golden apple'), 5),
                 (items.byName('arrow'), 10),
                 (items.byName('clock'), 10),
                 (items.byName('compass'), 10),
                 (items.byName('gold nugget'), 10),
                 (items.byName('ghast tear'), 1),
                 (items.byName('bottle o\' enchanting'), 10),
                 (items.byName('glass bottle'), 10)]

        # Chance of random head
        loothead = [(items.byName('bone'), 100),
                    (items.byName('skeleton skull'), 10),
                    (items.byName('wither skeleton skull'), 1),
                    (items.byName('zombie head'), 1),
                    (items.byName('head'), 1),
                    (items.byName('creeper head'), 1)]

        i = weighted_choice(lootc)
        loota[7].id = i.value
        loota[7].damage = i.data
        loota[7].flag = i.flag
        i = weighted_choice(loothead)
        loota[4].id = i.value
        loota[4].damage = i.data

        i = weighted_choice(lootc)
        lootb[7].id = i.value
        lootb[7].damage = i.data
        # Swap the contents if East or South
        if self.direction in (0, 1):
            loota, lootb = lootb, loota

        # Sarcophagus
        mats = (
            (materials.Air, None),
            (materials.Sandstone, None),
            (materials.SandstoneSlab, None),
            (materials.StoneBrickStairs, bp.stairs(st_d[1])),
            (materials.Chest, {'facing': chest}),
            (materials.StoneBrick, None),
            (materials.StoneBrickSlab, None),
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
            (materials.Air, None),
            (materials.Torch, None),
            (materials.SmoothSandstone, None),
            (materials.SandstoneStairs, bp.stairs(st_d[2])),
            (materials.SandstoneStairs, bp.stairs(st_d[3])),
            (materials.SandstoneStairs, bp.stairs(st_d[2], True)),
            (materials.SandstoneStairs, bp.stairs(st_d[3], True)),
            (materials.SandstoneSlab, None),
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
        loot = weighted_choice((("emerald", 10),
                                ("diamond", 1)))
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

        # materials by profession id
        if (s.profession == 0):   # Farmer
            upperslab = materials.UpperOakWoodSlab
            pillers = materials.Wood
            floor = materials.BirchWoodPlanks
            banner_cols = [15,1]
        elif (s.profession == 1): # Librarian
            upperslab = materials.UpperDarkOakWoodSlab
            pillers = materials.DarkOak
            floor = materials.JungleWoodPlanks
            banner_cols = [15,4]
        elif (s.profession == 2): # Priest
            upperslab = materials.UpperAcaciaWoodSlab
            pillers = materials.AcaciaWoodPlanks
            floor = materials.NetherBrick
            banner_cols = [0,14]
        elif (s.profession == 3): # Blacksmith
            upperslab = materials.UpperStoneSlab
            pillers = materials.ChiseledStoneBrick
            floor = materials.PolishedGranite
            banner_cols = [15,2]
        elif (s.profession == 4): # Butcher
            upperslab = materials.UpperQuartzSlab
            pillers = materials.PillarQuartzBlock
            floor = materials.PolishedDiorite
            banner_cols = [15,0]
        else:                     # Nitwit (5 and future)
            upperslab = materials.UpperSandstoneSlab
            pillers = materials.ChiseledSandstone
            floor = materials.Clay
            banner_cols = [11,14]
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
            sb(b[0], materials.WallBanner, {'facing': b[1]})
            dungeon.addtileentity(get_tile_entity_tags(
                                    eid='Banner',
                                    Pos=b[0],
                                    Base=banner_cols[0],
                                    Patterns=[[banner_cols[1],'ss'],
                                              [banner_cols[0],'bts']]))
        # Dungeon's Banners
        banner_pos = [[bl.up(3)+(rt*8)+(fw*1),orient['D']],
                      [bl.up(3)+(rt*1)+(fw*8),orient['L']]]
        for b in banner_pos:
            sb(b[0], materials.WallBanner, {'facing': b[1]})
            dungeon.adddungeonbanner(b[0])

        # Desks
        for q in iterate_cube(bl.up(1)+rt+(fw*6), bl.up(1)+rt+(fw*8)):
            sb(q, upperslab)
        for q in iterate_cube(bl.up(1)+(rt*6)+fw, bl.up(1)+(rt*8)+fw):
            sb(q, upperslab)
        # Ender chest
        p = bl.up(2)+rt+(fw*7)
        sb(p, materials.EnderChest, {'facing': orient['U']})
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
        sb(bl.up(1)+(rt*1)+(fw*1), materials.Furnace, {'facing': orient['U']})
        sb(bl.up(1)+(rt*1)+(fw*2), materials.CraftingTable)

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
        flowers = ("poppy", "blue orchid", "allium", "azure bluet",
                       "red tulip", "orange tulip", "white tulip", "pink tulip",
                       "oxeye daisy", "dandelion", "fern", "cactus")
        sb(bl.up(2)+(rt*2)+(fw*5), materials.FlowerPot)
        dungeon.addflowerpot(bl.up(2)+(rt*2)+(fw*5),
                             itemname=random.choice(flowers))

        # lights
        redstonepos = ([1,0],[7,0],[0,7],[9,8],[5,5])
        lamppos =     ([1,1],[7,1],[1,7],[8,8],[6,5],[5,6])
        for p in redstonepos:
            sb(bl.up(4)+(rt*p[0])+(fw*p[1]), materials.RedstoneTorchOn)
        for p in lamppos:
            sb(bl.up(4)+(rt*p[0])+(fw*p[1]), materials.RedstoneLampOn)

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
        sb(spos, materials.WallSign, {'facing': orient['U']})
        dungeon.addsign(spos,signtext[0],signtext[1],signtext[2],signtext[3])
        spos = bl.up(3)+(rt*3)+(fw*6)
        sb(spos, materials.WallSign, {'facing': orient['R']})
        dungeon.addsign(spos,signtext[0],signtext[1],signtext[2],signtext[3])

        # Create the shopkeeper
        pos = bl.up(1) +(rt*3)+(fw*3)
        tags = get_entity_mob_tags('villager',
                                   Pos=pos,
                                   Profession=s.profession,
                                   CustomName=shopkeeper_name)
        # Setting the CareerLevel to a value higher than Career will
        # prevent new trades from being added, according to the wiki
        tags['Career'] = nbt.TAG_Int(1)
        tags['CareerLevel'] = nbt.TAG_Int(100)
        tags['Offers'] = nbt.TAG_Compound()
        tags['Offers']['Recipes'] = nbt.TAG_List()
        for trade in s.trades:
            rec = nbt.TAG_Compound()
            rec['rewardExp'] = nbt.TAG_Byte(0)
            # If the trade is limited, we utilise the upper Int limit
            # to prevent the maxUses from increasing
            if (trade.limited):
                rec['maxUses'] = nbt.TAG_Int(2147483647)
                rec['uses'] = nbt.TAG_Int(2147483647-trade.max_uses)
            else:
                rec['maxUses'] = nbt.TAG_Int(trade.max_uses)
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
        page = encodeJSONtext(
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
        note = nbt.TAG_Compound()
        note['id'] = nbt.TAG_String(items.byName("written book").id)
        note['Damage'] = nbt.TAG_Short(0)
        note['Count'] = nbt.TAG_Byte(1)
        note['tag'] = nbt.TAG_Compound()
        note['tag']['title'] = nbt.TAG_String("Shop Flyer")
        note['tag']['author'] = nbt.TAG_String(shopkeeper_name)
        note['tag']['pages'] = nbt.TAG_List()
        note['tag']['pages'].append(nbt.TAG_String(page))
        # 1-3 flyers
        for _ in range(0,random.randint(1,3)):
            dungeon.addplaceditem(note, max_lev=max_lev)

        # Hide the room from maps.
        self.hideRoom()


class SecretArmory(SecretRoom):
    _name = 'secretarmory'

    def renderSecretPost(self):
        dungeon = self.parent.parent
        sb = dungeon.setblock
        blocks = dungeon.blocks

        # Different ceiling
        for q in iterate_cube(self.c1.up(4), self.c3.up(4)):
            sb(q, materials.StoneBrickSlab, bp.slab('top'), hide=True)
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
            sb(self.c1 + p, materials.Torch)

        # Thing in the middle
        for p in iterate_cube(Vec(4, -1, 4), Vec(5, -1, 5)):
            sb(self.c1 + p, materials.meta_mossycobblewall)
            sb(self.c1 + p.up(3), materials.ChiseledQuartz, hide=True)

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
            ("random leather helmet", 32),
            ("random leather chestplate", 32),
            ("random leather leggings", 32),
            ("random leather boots", 32),
            ("chainmail helmet", 16),
            ("chainmail chestplate", 16),
            ("chainmail leggings", 16),
            ("chainmail boots", 16),
            ("iron helmet", 8),
            ("iron chestplate", 8),
            ("iron leggings", 8),
            ("iron boots", 8),
            ("iron horse armor", 8),
            ("gold helmet", 4),
            ("gold chestplate", 4),
            ("gold leggings", 4),
            ("gold boots", 4),
            ("gold horse armor", 4),
            ("diamond helmet", 2),
            ("diamond chestplate", 2),
            ("diamond leggings", 2),
            ("diamond boots", 2),
            ("diamond horse armor", 2),
            ("bow", 32),
            ("dungeon shield", 32),
            ("iron sword", 16),
            ("iron axe", 16),
            ("gold sword", 8),
            ("gold axe", 8),
            ("diamond sword", 4),
            ("diamond axe", 4),
            ("fishing rod", 16),
            ("carrot on a stick", 16),
            ("shears", 16),
            ("name tag", 16),
            ("elytra", 1)
        )

        for p in alcoves:
            item = weighted_choice(gear)

            if 'sword' in item:
                ItemRotation = random.randint(0, 3)
            elif 'axe' in item:
                ItemRotation = random.choice((0, 3))
            else:
                ItemRotation = 0

            # Spice things up with some synonyms
            if 'sword' in item:
                item_name = random.choice(('sword', 'blade', 'claymore',
                                           'cutlass', 'sabre', 'scimitar'))
            elif 'pickaxe' in item:
                item_name = random.choice(('pickaxe', 'pickax', 'pick'))
            elif 'axe' in item:
                item_name = random.choice(('ax', 'axe', 'hatchet'))
            elif 'shears' in item:
                item_name = random.choice(('shears', 'clippers', 'scissors'))
            elif 'fishing rod' in item:
                item_name = random.choice(
                    ('fishing rod', 'fishing pole', 'rod'))
            elif 'chestplate' in item:
                item_name = random.choice(('chestplate', 'tunic', 'vest',
                                           'mail', 'plate'))
            elif 'helmet' in item:
                item_name = random.choice(
                    ('helmet', 'hat', 'helm', 'headgear'))
            elif 'boots' in item:
                item_name = random.choice(('boots', 'shoes'))
            elif "name tag" in item:
                item_name = random.choice(('name tag', 'tag', 'dog tags'))
            elif "horse armor" in item:
                item_name = random.choice(('horse armor', 'barding'))
            elif "shield" in item:
                item_name = random.choice(('shield', 'buckler'))
            elif "elytra" in item:
                item_name = random.choice(('elytra', 'wings', 'glider'))
            else:
                item_name = item.split()[-1]

            # Owner's name
            name = dungeon.namegen.genname()
            # The plaque
            sb(self.c1 + p[0], materials.WallSign, {'facing': p[1]})
            sb(self.c1 + p[0].up(1), materials.Air)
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
            if (item == 'name tag'):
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
            words = words.format(name=name, item=item.split()[-1])
            note = nbt.TAG_Compound()
            note['id'] = nbt.TAG_String(items.byName("written book").id)
            note['Damage'] = nbt.TAG_Short(0)
            note['Count'] = nbt.TAG_Byte(1)
            note['tag'] = nbt.TAG_Compound()
            note['tag']['title'] = nbt.TAG_String("A torn page")
            note['tag']['author'] = nbt.TAG_String("Unknown")
            note['tag']['pages'] = nbt.TAG_List()
            note['tag']['pages'].append(nbt.TAG_String(encodeJSONtext(words)))
            max_lev = (self.c1.y // dungeon.room_height) + 1
            dungeon.addplaceditem(note, max_lev=max_lev)

            # helmet
            while True:
                helmet = weighted_choice(gear)
                if 'helmet' in helmet:
                    break
            helmet_tags = nbt.TAG_Compound()
            helmet_tags['id'] = nbt.TAG_String(items.byName(helmet).id)
            # chest
            while True:
                chest = weighted_choice(gear)
                if 'chestplate' in chest:
                    break
            chest_tags = nbt.TAG_Compound()
            chest_tags['id'] = nbt.TAG_String(items.byName(chest).id)
            # leggings
            while True:
                leggings = weighted_choice(gear)
                if 'leggings' in leggings:
                    break
            leggings_tags = nbt.TAG_Compound()
            leggings_tags['id'] = nbt.TAG_String(items.byName(leggings).id)
            # boots
            while True:
                boots = weighted_choice(gear)
                if 'boots' in boots:
                    break
            boots_tags = nbt.TAG_Compound()
            boots_tags['id'] = nbt.TAG_String(items.byName(boots).id)

            tags = get_entity_mob_tags(
                random.choice(
                    ("skeleton","wither_skeleton")
                ),
                Pos=self.c1 + pos,
                CanPickUpLoot=1,
                PersistenceRequired=1,
                CustomName=name
            )
            tags['ArmorItems'][0] = boots_tags
            tags['ArmorItems'][1] = leggings_tags
            tags['ArmorItems'][2] = chest_tags
            tags['ArmorItems'][3] = helmet_tags

            tags['HandDropChances'][0].value = 1.0
            tags['HandDropChances'][1].value = 1.0

            tags['ArmorDropChances'][0].value = 0.0
            tags['ArmorDropChances'][1].value = 0.0
            tags['ArmorDropChances'][2].value = 0.0
            tags['ArmorDropChances'][3].value = 0.0
            dungeon.addentity(tags)
        else:
            pos = Vec(5, -2, 5)
            item = weighted_choice(gear)

        # Centerpiece
        if name.endswith("s"):
            displayname = item.split()[-1].capitalize() + ' of ' + name
        else:
            displayname = name + "'s " + item.split()[-1]

        xplevel = (int(self.c1.y // dungeon.room_height) + 1) * 5
        tags = get_entity_item_tags("item",
                                    Pos=self.c1 + pos.up(1),
                                    Age=-32768,
                                    ItemInfo=items.byName(item))
        tags['Item']['tag'] = nbt.TAG_Compound()
        tags['Item']['tag']['display'] = nbt.TAG_Compound()
        tags['Item']['tag']['display']['Name'] = nbt.TAG_String(displayname)
        if 'leather' in item and 'horse' not in item:
            tags['Item']['tag']['display']['color'] = nbt.TAG_Int(
                random.randrange(16777215))
        tags['Item']['tag']['ench'] = loottable.enchant_tags(item,
                                                             xplevel)
        dungeon.addentity(tags)

        # Hide the room from maps.
        self.hideRoom()


class SecretEnchantingLibrary(SecretRoom):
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
            # 1.12 had (4, 1, 3) here; 1 is not a chest facing. Follow the
            # rotation the other three hall directions use.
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
            sb(q, materials.Air)
        for q in iterate_cube(self.c1.up(4), self.c3.up(4)):
            sb(q, materials.StoneBrickSlab, bp.slab('top'), hide=True)
        for q in iterate_cube(self.c1, self.c3):
            sb(q, materials.ChiseledStoneBrick)
        for q in iterate_four_walls(self.c1, self.c3, self.parent.parent.room_height - 2):
            sb(q, materials.meta_mossystonebrick)

        # Fancy carpet
        mats = [
            materials.BlackWool,
            materials.GrayWool,
            materials.LightGrayWool,
            materials.OrangeWool,
        ]
        # Random stripe color (skip white, grays, and black)
        mats[3] = _WOOL_BY_COLOUR[random.randint(1, 6) +
                                  random.randint(0, 1) * 8]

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
                    sb(p.up(1), materials.CobblestoneWall)
                    sb(p.up(2), materials.CobblestoneWall)
                    sb(p.up(3), materials.CobblestoneWall)
                    sb(p.up(4), materials.meta_mossystonebrick)

        # Lighting
        for p in (Vec(1, -4, 1), Vec(1, -4, 9),
                  Vec(9, -4, 1), Vec(9, -4, 9),
                  Vec(5, -4, 5)):
            sb(self.c1 + p, materials.RedstoneLampOn, hide=True)
            sb(self.c1 + p.up(1), materials.BlockOfRedstone, hide=True)

        # The book cases
        levs = int(self.c1.y // dungeon.room_height) + 1
        spots = [
            Vec(5, 2, 3), Vec(5, 1, 3),
            Vec(3, 2, 6), Vec(3, 1, 6),
            Vec(4, 2, 3), Vec(4, 1, 3),
            Vec(3, 2, 4), Vec(3, 1, 4),
            Vec(3, 2, 5), Vec(3, 1, 5)
        ]
        mat = materials.Bookshelf
        while len(spots) > 0:
            if levs < 1:
                mat = materials.OakWoodPlanks
            levs -= 1
            s = spots.pop()
            p = (bl + rt * s.x + fw * s.z).up(s.y)
            sb(p, mat)
            p = (bl + rt * 10 - rt * s.x + fw * s.z).up(s.y)
            sb(p, mat)

        # Enchanting table
        p = self.c1 + Vec(5, -1, 5)
        sb(p, materials.EnchantmentTable)
        tags = nbt.TAG_Compound()
        tags['id'] = nbt.TAG_String('enchanting_table')
        tags['x'] = nbt.TAG_Int(p.x)
        tags['y'] = nbt.TAG_Int(p.y)
        tags['z'] = nbt.TAG_Int(p.z)
        dungeon.tile_ents[p] = tags

        # Loot chests
        p = (bl + rt * 1 + fw * 5).up(1)
        sb(p, materials.Chest, {'facing': chests[0]})
        tags = nbt.TAG_Compound()
        dungeon.addchest(p)
        p = (bl + rt * 9 + fw * 5).up(1)
        sb(p, materials.Chest, {'facing': chests[2]})
        tags = nbt.TAG_Compound()
        dungeon.addchest(p)

        # Ender chest
        p = (bl + rt * 5 + fw * 1).up(1)
        sb(p, materials.EnderChest, {'facing': chests[1]})
        tags = nbt.TAG_Compound()
        tags['id'] = nbt.TAG_String('ender_chest')
        tags['x'] = nbt.TAG_Int(p.x)
        tags['y'] = nbt.TAG_Int(p.y)
        tags['z'] = nbt.TAG_Int(p.z)
        dungeon.tile_ents[p] = tags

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
    _name = 'forge'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        dungeon = self.parent.parent
        sb = dungeon.setblock

        # Note: Anvil block damage values are different from when they are
        # in the player's inventory
        mats = [
            (materials.Air, None),             # 0
            (materials.Furnace, None),         # 1
            (materials.StoneDoubleSlab, None),      # 2
            (materials.Water, None),           # 3
            (materials.BrickBlock, None),      # 4
            (materials.StoneSlab, None),       # 5
            (materials.Lava, None),            # 6
            (materials.Chest, None),           # 7
            (materials.CraftingTable, None),   # 8
            (materials.Anvil, None),           # 9
            (materials.AnvilSlightlyDmg, {'facing': bp.SOUTH}),  # 10
            (materials.AnvilVeryDmg, {'facing': bp.SOUTH}),    # 11
            (materials.Cauldron, None),        # 12
            (materials.WaterCauldron, {'level': '1'}),  # 13
            (materials.WaterCauldron, {'level': '2'}),  # 14
            (materials.WaterCauldron, {'level': '3'}),  # 15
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
        supply_items = [(items.byName('charcoal'), .8, 10),
                        (items.byName('coal'), .8, 10),
                        (items.byName('iron ore'), .3, 5),
                        (items.byName('gold ore'), .1, 1),
                        (items.byName('iron sword'), .3, 1)]
        # Generate loot and place chest
        supplyloot = []
        for s in supply_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                supplyloot.append(
                    loottable.Loot(
                        len(supplyloot),
                        amount,
                        s[0].value,
                        s[0].data,
                        '',
                        flag=s[0].flag))

        for x in range(4):
            for z in range(6):
                p = o.trans(x, 0, z)
                sb(p,
                   mats[template[x][z]][0],
                   mats[template[x][z]][1])
                if mats[template[x][z]][0] == materials.Chest:
                    dungeon.addchest(p, loot=supplyloot)

        sb(o.trans(0, 0, 3), materials.StoneStairs, bp.stairs(bp.EAST))
        sb(o.trans(0, 0, 4), materials.StoneStairs, bp.stairs(bp.EAST))
        sb(o.trans(3, 0, 3), materials.StoneStairs, bp.stairs(bp.WEST))
        sb(o.trans(3, 0, 4), materials.StoneStairs, bp.stairs(bp.WEST))
        sb(o.trans(1, 0, 5), materials.StoneStairs, bp.stairs(bp.NORTH))
        sb(o.trans(2, 0, 5), materials.StoneStairs, bp.stairs(bp.NORTH))

        # Tall rooms won't have a flume
        if self.parent.canvasHeight() > 4:
            return

        sb(o.trans(0, -2, 3), materials.StoneStairs, bp.stairs(bp.EAST))
        sb(o.trans(0, -2, 4), materials.StoneStairs, bp.stairs(bp.EAST))
        sb(o.trans(3, -2, 3), materials.StoneStairs, bp.stairs(bp.WEST))
        sb(o.trans(3, -2, 4), materials.StoneStairs, bp.stairs(bp.WEST))
        sb(o.trans(1, -2, 5), materials.StoneStairs, bp.stairs(bp.NORTH))
        sb(o.trans(2, -2, 5), materials.StoneStairs, bp.stairs(bp.NORTH))
        sb(o.trans(1, -2, 2), materials.StoneStairs, bp.stairs(bp.SOUTH))
        sb(o.trans(2, -2, 2), materials.StoneStairs, bp.stairs(bp.SOUTH))


class Pool(Blank):
    _name = 'pool'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return
        mat = random.choice((
            materials.StoneSlab,
            materials.CobblestoneSlab,
            materials.SandstoneSlab,
            materials.StoneBrickSlab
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
            self.parent.parent.setblock(p, materials.Water)
        for p in iterate_ellipse(p0, p1):
            self.parent.parent.setblock(p, materials._floor)
            self.parent.parent.setblock(p.up(1), mat)


class CircleOfSkulls(Blank):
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
            (0, 50), # Skeleton
            (2, 10), # Zombie
            (3, 5),  # Custom
            (4, 1),  # Creeper
            (1, 1),  # Wither Skeleton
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
            if (dun.blocks[p].material == materials.Air or
                dun.blocks[p].material == materials.Water or
                dun.blocks[p].material ==  materials.Lava or
                dun.blocks[p].material == materials.StillWater):
                    dun.setblock(p, materials._floor)

        for p in iterate_ellipse(p0, p1):
            if((p.x + p.z) % 2 == 0):
                ensurefloor(p)
                dun.setblock(p.up(1), materials.Fence)
                # Abort if there is no skull here
                if (random.randint(0, 100) < 33):
                    continue
                SkullType = weighted_choice(skulls)
                if SkullType == 3:
                    SkullOwner = random.choice(custom_skulls)
                else:
                    SkullOwner = None
                SkullRot = random.randint(0, 15)
                dun.setblock(p.up(2), _skull_material(SkullType),
                             {'rotation': str(SkullRot)})
                root_tag = get_tile_entity_tags(eid="skull",
                                                SkullType=SkullType,
                                                ExtraType=SkullOwner,
                                                Rot=SkullRot,
                                                Pos=(p.x, p.y - 2, p.z))
                dun.tile_ents[p.up(2)] = root_tag

            elif(random.randint(0, 100) < 33):
                ensurefloor(p)
                dun.setblock(p.up(1), materials.Torch)


class Cell(Blank):
    _name = 'cell'

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        sb = self.parent.parent.setblock

        mats = [
            (materials.Air, None),  # 0
            (materials._wall, None),  # 1
            (materials.IronBars, None)  # 2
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
            (materials.Fern, None),
            (materials.TallGrass, None),
            (materials.DeadBush, None),
            (materials.RedMushroom, None),
            (materials.BrownMushroom, None),
            (materials.NetherWart, None)
        ]

        for loc in locs:
            # choose a random crop. there's a 33% change it'll be a dead bush
            # i mean good lord, it's in an UNDERGROUND ABANDONED dungeon (:
            if(random.randint(0, 100) < 34):
                crop = (materials.DeadBush, None)
            else:
                crop = random.choice(crops)

            # choose an appropriate soil
            soil = (materials.Dirt, None)
            if(crop[0] == materials.NetherWart):
                soil = (materials.SoulSand, None)

            # torches if it needs it to survive
            needsLight = 0
            if(crop[0] == materials.Fern or crop[0] == materials.DeadBush
                    or crop[0] == materials.TallGrass):
                needsLight = 1

            for x in range(6):
                for z in range(6):
                    p = loc.trans(x, 0, z)
                    if(random.randint(0, 100) < 40):
                        sb(p, crop[0], crop[1])

                    sb(p.down(1), soil[0], soil[1])

                    if(x == 0 or x == 5 or z == 0 or z == 5):
                        sb(p, materials.Fence)

            if(needsLight == 1):
                sb(loc.trans(0, -1, 5), materials.Torch)
                sb(loc.trans(5, -1, 5), materials.Torch)
                sb(loc.trans(5, -1, 0), materials.Torch)
                sb(loc.trans(0, -1, 0), materials.Torch)

            # Add some gates
            sb(loc.trans(2, 0, 0), materials.FenceGate)
            sb(loc.trans(2, 0, 5), materials.FenceGate)


class WildGrowth(Farm):
    _name = 'wildgrowth'

    grassPercentage = 15
    # format: mat, block props, top block props (tall flowers only)
    flowers = [
        ((materials.Air, None), 80),
        ((materials.Poppy, None), 4),
        ((materials.BlueOrchid, None), 4),
        ((materials.Allium, None), 4),
        ((materials.AzureBluet, None), 4),
        ((materials.RedTulip, None), 1),
        ((materials.OrangeTulip, None), 1),
        ((materials.WhiteTulip, None), 1),
        ((materials.PinkTulip, None), 1),
        ((materials.OxeyeDaisy, None), 4),
        ((materials.Dandelion, None), 4),
        ((materials.Lilac, _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.RoseBush, _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.Peony, _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.Fern, None), 40),
        ((materials.DeadBush, None), 40),
        ((materials.TallGrass, None), 40),
        # In 1.12 these two entries were (DoubleTallGrass, 3) and
        # (DoubleFern, 2), whose data values actually placed a large fern
        # and tall grass respectively.
        ((materials.DoubleFern, _PLANT_LOWER, _PLANT_UPPER), 40),
        ((materials.DoubleTallGrass, _PLANT_LOWER, _PLANT_UPPER), 40)
        # (materials.Sunflower, _PLANT_LOWER, _PLANT_UPPER), #Doesn't look right underground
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
                            sb(p.down(1), materials.Grass)
                        else:
                            sb(p.down(1), materials.CoarseDirt)    # No grass dirt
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
    _name = 'wildgarden'

    grassPercentage = 45
    # format: mat, block props, top block props (tall flowers only)
    flowers = [
        ((materials.Air, None), 20),
        ((materials.Poppy, None), 4),
        ((materials.BlueOrchid, None), 4),
        ((materials.Allium, None), 4),
        ((materials.AzureBluet, None), 4),
        ((materials.RedTulip, None), 1),
        ((materials.OrangeTulip, None), 1),
        ((materials.WhiteTulip, None), 1),
        ((materials.PinkTulip, None), 1),
        ((materials.OxeyeDaisy, None), 4),
        ((materials.Dandelion, None), 4),
        ((materials.Lilac, _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.RoseBush, _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.Peony, _PLANT_LOWER, _PLANT_UPPER), 4),
        ((materials.Fern, None), 2),
        ((materials.TallGrass, None), 2),
        # In 1.12 these two entries were (DoubleTallGrass, 3) and
        # (DoubleFern, 2), whose data values actually placed a large fern
        # and tall grass respectively.
        ((materials.DoubleFern, _PLANT_LOWER, _PLANT_UPPER), 2),
        ((materials.DoubleTallGrass, _PLANT_LOWER, _PLANT_UPPER), 2)
        # (materials.Sunflower, _PLANT_LOWER, _PLANT_UPPER), #Doesn't look right underground
    ]


class Chapel(Blank):
    _name = 'chapel'

    decos = ((materials.WaterCauldron, {'level': '2'}),
             (materials.BlockOfRedstone, None),
             (materials.Banner, {'rotation': '4'}),
             (materials.Chest, {'facing': bp.EAST}))

    def render(self):
        if (self.parent.canvasWidth() < 8 or self.parent.canvasLength() < 8):
            return

        # Choose a carpet color (a 1.12 colour number indexing
        # _WOOL_BY_COLOUR / _CARPET_BY_COLOUR)
        # (Exclude some of the gaudier colours, e.g. pinks)
        carpetColor = random.choice([0, 1, 3, 7, 8, 9, 10, 11, 12, 13, 14, 15])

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
                    sb(p.down(1), _WOOL_BY_COLOUR[carpetColor])
                    sb(p, _CARPET_BY_COLOUR[carpetColor])
                elif(x % 2 == 0):
                    sb(p,
                       materials.OakWoodStairs, bp.stairs(bp.WEST))

        # carpet continues in front of pews
        for x in range(self.parent.canvasWidth() // 2 - E_margin,
                        self.parent.canvasWidth() // 2 - E_margin + 3, 1):
            for z in range(carpet_pos, carpet_pos + 2, 1):
                p = o.trans(x, 0, z)
                sb(p.down(1), _WOOL_BY_COLOUR[carpetColor])
                sb(p, _CARPET_BY_COLOUR[carpetColor])

        #altar and deco
        deco = random.choice(self.decos)

        mats = [
            (materials.Air, None),  # 0
            deco,  # 1
            (materials.StoneBrickStairs, bp.stairs(bp.SOUTH, True)),  # 2
            (materials.StoneBrickStairs, bp.stairs(bp.NORTH, True))  # 3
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
            if (mats[template[z]][0] == materials.Banner):
                self.parent.parent.adddungeonbanner(p)
            # Special case for chests
            elif (mats[template[z]][0] == materials.Chest):
                self.parent.parent.addchest(p, loot=None)


class ConstructionArea(Blank):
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
                        sb(p, materials.Fence)
                    elif (gb(p) == materials.Torch):
                        sb(p, materials.Air)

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
                sb(p + loc, materials.CraftingTable)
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
                sb(p + loc, materials.Chest)
                sb(p.down(1) + loc, materials._floor)

                # item, probability, max stack amount
                supply_items = [(items.byName('wooden pickaxe'), 1, 1),
                                (items.byName('stone pickaxe'), .5, 1),
                                (items.byName('iron pickaxe'), .1, 1),
                                (items.byName('diamond pickaxe'), .02, 1),
                                (items.byName('wooden axe'), .8, 1),
                                (items.byName('stone axe'), .3, 1),
                                (items.byName('iron axe'), .1, 1),
                                (items.byName('diamond axe'), .02, 1),
                                (items.byName('wooden shovel'), .8, 1),
                                (items.byName('stone shovel'), .3, 1),
                                (items.byName('iron shovel'), .1, 1),
                                (items.byName('diamond shovel'), .02, 1),
                                (items.byName('oak wood planks'), .5, 10),
                                (items.byName('oak wood slab'), .5, 10),
                                (items.byName('fence'), .5, 10),
                                (items.byName('clock'), .1, 1),
                                (items.byName('compass'), .1, 1),
                                (items.byName('stone brick'), 1, 10)]
                # Generate loot and place chest
                supplyloot = []
                for s in supply_items:
                    if (random.random() < s[1]):
                        amount = random.randint(1, min(s[2], s[0].maxstack))
                        supplyloot.append(
                            loottable.Loot(
                                len(supplyloot),
                                amount,
                                s[0].value,
                                s[0].data,
                                '',
                                flag=s[0].flag))
                self.parent.parent.addchest(p + loc, loot=supplyloot)

        # Rarely, a damaged anvil
        if random.random() < .1:
            p = random.choice(list(canvas))
            canvas.remove(p)
            sb(p + loc, materials.AnvilVeryDmg, {'facing': bp.SOUTH})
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
            sb(p + loc, materials.Wood, props)
            sb(p.down(1) + loc, materials._floor)
            sb(p + d + loc, materials.Wood, props)
            sb(p.down(1) + d + loc, materials._floor)
            sb(p + d * 2 + loc, materials.Wood, props)
            sb(p.down(1) + d * 2 + loc, materials._floor)
            # maybe stack them
            if (random.random() < .5):
                p += Vec(0, -1, 0)
                sb(p + loc, materials.Wood, props)
                sb(p + d + loc, materials.Wood, props)
                sb(p + d * 2 + loc, materials.Wood, props)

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
            sb(p + loc, materials.Fence)
            sb(p + d[0] + loc, materials.Fence)
            sb(p + d[1] + loc, materials.Fence)
            sb(p + d[2] + loc, materials.Fence)
            p += Vec(0, -1, 0)
            sb(p + loc, materials.Fence)
            sb(p + d[0] + loc, materials.Fence)
            sb(p + d[1] + loc, materials.Fence)
            sb(p + d[2] + loc, materials.Fence)
            p += Vec(0, -1, 0)
            sb(p + loc, materials.OakWoodSlab)
            sb(p + d[0] + loc, materials.OakWoodSlab)
            sb(p + d[1] + loc, materials.OakWoodSlab)
            sb(p + d[2] + loc, materials.OakWoodSlab)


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
