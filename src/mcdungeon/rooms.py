import sys
import inspect

from mcdungeon import commands
from mcdungeon import materials
from mcdungeon import blockprops
from mcdungeon import halls
from mcdungeon import floors
from mcdungeon import features
from mcdungeon import cfg
from mcdungeon import items
from mcdungeon import loottable
from mcdungeon import mctags
from mcdungeon.utils import *
import random
from mcdungeon import perlin
from mcdungeon import cave_factory

# Redstone wire carrying full power.
POWER15 = {'power': '15'}


class Blank(object):
    """An empty map cell; nothing is built here.

    Used by other room types to fill the extra tiles of multi-tile rooms, and as
    the fallback when a room name is not recognised.
    """
    _name = 'blank'
    _min_size = Vec(1, 1, 1)
    _max_size = Vec(1, 1, 1)
    size = Vec(1, 1, 1)
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = False
    _pistontrap = True

    def __init__(self, parent, pos):
        self.parent = parent
        self.pos = pos
        self.loc = Vec(
            self.pos.x * self.parent.room_size,
            self.pos.y * self.parent.room_height,
            self.pos.z * self.parent.room_size)
        self.halls = [None, None, None, None]
        self.features = []
        self.floors = []
        self.ruins = []
        self.setData()
        for x in range(4):
            if self.hallLength[x] == 0:
                self.halls[x] = halls.new('Blank', self, x, 0)

    def placed(self):
        return [self.pos]

    def setData(self):
        # West, South, East, North
        self.hallLength = [0, 0, 0, 0]
        self.hallSize = [[1, 15], [1, 15], [1, 15], [1, 15]]
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))

    def canvasWidth(self):
        x1 = min([p.x for p in self.canvas])
        x2 = max([p.x for p in self.canvas])
        if (x1 == 0 and x2 == 0):
            return 0
        return x2 - x1 + 1

    def canvasLength(self):
        z1 = min([p.z for p in self.canvas])
        z2 = max([p.z for p in self.canvas])
        if (z1 == 0 and z2 == 0):
            return 0
        return z2 - z1 + 1

    def canvasHeight(self):
        return min([p.y for p in self.canvas])

    def canvasCenter(self):
        cx = (self.canvasWidth() - 1) / 2.0 + min([p.x for p in self.canvas])
        cz = (self.canvasLength() - 1) / 2.0 + min([p.z for p in self.canvas])
        return Vec2f(cx, cz)

    def render(self):
        pass

    def testHall(self, side, size, a1, b1):
        ''' Test to see if a hall will fit. return false if not, else
        return a range of valid offsets'''
        # This side is not allowed to have a hallway
        if (self.hallLength[side] == 0):
            return False
        # Edge of the map
        if (self.isOnEdge(side)):
            return False
        b1 -= size
        a2 = self.hallSize[side][0]
        b2 = self.hallSize[side][1] - size
        a3 = max(a1, a2)
        b3 = min(b1, b2)
        if (b3 - a3 < 0):
            return False
        return (a3, b3)

    def isOnEdge(self, side):
        # North edge of the map
        if (side == 0 and self.pos.z == 0):
            return True
        # East edge of the map
        if (side == 1 and self.pos.x == self.parent.xsize - 1):
            return True
        # South edge of the map
        if (side == 2 and self.pos.z == self.parent.zsize - 1):
            return True
        # West edge of the map
        if (side == 3 and self.pos.x == 0):
            return True
        return False


class CBlank(Blank):
    """An empty filler tile used by the cavern room types.

    Like Blank, but fills the extra tiles of the large caverns and DiamondCavern,
    and keeps secret rooms from being attached to them. Used by other room types.
    """
    _name = 'cblank'


class BlankStairwell(Blank):
    """An empty filler tile that can hold the stairs down to the next level.

    Like Blank, but a stairwell may be placed in it. Used for the lower storey of
    two-level rooms such as Basic2x2x2 and GreatHallNS.
    """
    _name = 'blankstairwell'
    _is_stairwell = True


class Basic(Blank):
    """A plain square room filling one tile.

    Walls, floor and ceiling use the dungeon's materials, with halls possible on
    all four sides. Can be the entrance room or hold stairs, and is the fallback
    when no other room fits.
    """
    _name = 'basic'
    _is_entrance = True
    _is_stairwell = True

    def setData(self):
        self.wall_func = iterate_four_walls
        self.ceil_func = iterate_cube
        self.floor_func = iterate_cube
        self.air_func = iterate_cube

        # size of the room
        sx = self.size.x * self.parent.room_size
        sz = self.size.z * self.parent.room_size
        sy = self.size.y * self.parent.room_height

        # Some paramters.
        self.c1 = self.loc + Vec(2, sy - 2, 2)
        self.c2 = self.c1 + Vec(sx - 5, 0, 0)
        self.c3 = self.c1 + Vec(sx - 5, 0, sz - 5)
        self.c4 = self.c1 + Vec(0, 0, sz - 5)

        self.hallLength = [3, 3, 3, 3]
        self.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        self.canvas = (
            Vec(4, sy - 2, 4),
            Vec(sx - 5, sy - 2, 4),
            Vec(sx - 5, sy - 2, sz - 5),
            Vec(4, sy - 2, sz - 5))

    def render(self):
        height = self.size.y * self.parent.room_height - 2
        # Air space
        for x in self.air_func(self.c1.up(1), self.c3.up(height - 1)):
            self.parent.setblock(x, materials.get('minecraft:air'))
        # Floor
        for x in self.floor_func(self.c1, self.c3):
            self.parent.setblock(x, materials._floor)
        # Ceiling
        for x in self.ceil_func(self.c1.up(height), self.c3.up(height)):
            self.parent.setblock(x, materials._ceiling)
        # Walls
        for x in self.wall_func(self.c1, self.c3, height):
            self.parent.setblock(x, materials._wall)
        # Subfloor
        sf1 = self.loc.trans(0,
                             self.size.y * self.parent.room_height - 1,
                             0)
        sf2 = sf1.trans(self.size.x * self.parent.room_size - 1,
                        0,
                        self.size.z * self.parent.room_size - 1)
        for x in iterate_plane(sf1, sf2):
            self.parent.setblock(x, materials._subfloor)


class Basic2x2(Basic):
    """Like Basic, but one large square room covering 2x2 tiles.

    Can be the entrance room or hold stairs.
    """
    _name = 'basic2x2'
    _min_size = Vec(2, 1, 2)
    _max_size = Vec(2, 1, 2)
    size = Vec(2, 1, 2)
    _is_entrance = True
    _is_stairwell = True

    def placed(self):
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # Fix our halls so they only show N and W sides
        # West, South, East, North
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [3, 0, 0, 3]
        self.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        self.parent.halls[pos.x][pos.y][pos.z][1] = 1
        self.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # place three more blank rooms to hold the hallways
        # This is the Southern room
        pos = self.pos + Vec(1, 0, 0)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [3, 3, 0, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1

        # Eastern room.
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 3, 3]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # South East room.
        pos = self.pos + Vec(1, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 3, 3, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        return rooms


class Basic2x2x2(Basic):
    """Like Basic2x2, but two levels tall.

    One 2x2-tile room with a double-height ceiling; halls can join it on both
    levels. Cannot be the entrance room or hold stairs.
    Not enabled in the shipped configs.
    """
    _name = 'basic2x2x2'
    _min_size = Vec(2, 2, 2)
    _max_size = Vec(2, 2, 2)
    size = Vec(2, 2, 2)
    _is_entrance = False
    _is_stairwell = False

    def placed(self):
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        # Fix our halls so they only show N and W sides
        # West, South, East, North
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [3, 0, 0, 3]
        self.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        self.parent.halls[pos.x][pos.y][pos.z][1] = 1
        self.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # place three more blank rooms to hold the hallways
        # This is the Southern room
        pos = self.pos + Vec(1, 0, 0)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [3, 3, 0, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        # Eastern room.
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 3, 3]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # South East room.
        pos = self.pos + Vec(1, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 3, 3, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        # Do it again for the bottom floor
        pos = self.pos + Vec(0, 1, 0)
        room = new('blankstairwell', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [3, 0, 0, 3]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # place three more blank rooms to hold the hallways
        # This is the Southern room
        pos = self.pos + Vec(1, 1, 0)
        room = new('blankstairwell', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [3, 3, 0, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        # Eastern room.
        pos = self.pos + Vec(0, 1, 1)
        room = new('blankstairwell', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 3, 3]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # South East room.
        pos = self.pos + Vec(1, 1, 1)
        room = new('blankstairwell', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 3, 3, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        return rooms


class GreatHallNS(Basic):
    """A tall pillared hall, one tile wide and two long, running north-south.

    It spans two levels, with halls joining on both, and has a balcony around
    the walls at the upper level, two rows of columns, hanging chandeliers, and
    sometimes vines and cobwebs.
    """
    _name = 'greathallns'
    _min_size = Vec(1, 2, 2)
    _max_size = Vec(1, 2, 2)
    size = Vec(1, 2, 2)
    _is_entrance = False
    _is_stairwell = False

    def placed(self):
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # Fix our halls. Northern upper room.
        # North, East, South, West
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 1, 0, 1]
        self.hallSize = [[2, sx - 2],
                         [6, sx - 6],
                         [2, sz - 2],
                         [6, sz - 6]]
        self.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # place three more blank rooms to hold the hallways
        # This is the upper floor, Southern room
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 1, 2, 1]
        room.hallSize = [[2, sx - 2],
                         [6, sx - 6],
                         [2, sz - 2],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1

        # Northern lower room.
        pos = self.pos + Vec(0, 1, 0)
        room = new('blankstairwell', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [1, 1, 0, 1]
        room.hallSize = [[2, sx - 2],
                         [6, sx - 6],
                         [2, sz - 2],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # Southern lower room.
        pos = self.pos + Vec(0, 1, 1)
        room = new('blankstairwell', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 1, 2, 1]
        room.hallSize = [[2, sx - 2],
                         [6, sx - 6],
                         [2, sz - 2],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        return rooms

    def setData(self):
        self.wall_func = iterate_four_walls
        self.ceil_func = iterate_cube
        self.floor_func = iterate_cube
        self.air_func = iterate_cube

        # size of the room
        sx = self.size.x * self.parent.room_size
        sz = self.size.z * self.parent.room_size
        sy = self.size.y * self.parent.room_height

        # Some paramters.
        self.c1 = self.loc + Vec(0, sy - 2, 0)
        self.c2 = self.c1 + Vec(sx - 1, 0, 0)
        self.c3 = self.c1 + Vec(sx - 1, 0, sz - 1)
        self.c4 = self.c1 + Vec(0, 0, sz - 1)
        if sz > sx:
            self.c3 = self.c3.n(1)
            self.c4 = self.c4.n(1)
            sz -= 1
        else:
            self.c2 = self.c2.w(1)
            self.c3 = self.c3.w(1)
            sx -= 1

        self.hallLength = [3, 3, 3, 3]
        self.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        self.canvas = (
            Vec(4, sy - 2, 4),
            Vec(sx - 5, sy - 2, 4),
            Vec(sx - 5, sy - 2, sz - 5),
            Vec(4, sy - 2, sz - 5))

    def render(self):
        height = self.size.y * self.parent.room_height - 2
        # Air space
        for x in self.air_func(self.c1, self.c3.up(height)):
            self.parent.setblock(x, materials.get('minecraft:air'))
        # Floor
        for x in self.floor_func(self.c1, self.c3):
            self.parent.setblock(x, materials._floor)
        # Ceiling
        for x in self.ceil_func(self.c1.up(height), self.c3.up(height)):
            self.parent.setblock(x, materials._ceiling)
        # Walls
        for x in self.wall_func(self.c1, self.c3, height):
            self.parent.setblock(x, materials._wall)
        # Subfloor
        sf1 = self.loc.trans(0,
                             self.size.y * self.parent.room_height - 1,
                             0)
        sf2 = sf1.trans(self.size.x * self.parent.room_size - 1,
                        0,
                        self.size.z * self.parent.room_size - 1)
        for x in iterate_plane(sf1, sf2):
            self.parent.setblock(x, materials._subfloor)
        # balcony
        mat = random.choice(
            ((materials.get('minecraft:cobblestone_slab'),
              materials.meta_mossycobble,
              materials.meta_mossycobblewall),
             (materials.get('minecraft:stone_brick_slab'),
                materials.get('minecraft:stone_bricks'),
                materials.get('minecraft:iron_bars')),
                (materials.get('minecraft:oak_slab'),
                 materials.get('minecraft:oak_planks'),
                 materials.get('minecraft:oak_fence'))))
        for p in iterate_four_walls(self.c1 + Vec(1, -6, 1),
                                    self.c3 + Vec(-1, -6, -1), 0):
            self.parent.setblock(p, mat[0])
        for p in iterate_four_walls(self.c1 + Vec(2, -6, 2),
                                    self.c3 + Vec(-2, -6, -2), 0):
            self.parent.setblock(p, mat[0])
        for p in iterate_four_walls(self.c1 + Vec(3, -6, 3),
                                    self.c3 + Vec(-3, -6, -3), 0):
            self.parent.setblock(p, mat[1])
        for p in iterate_four_walls(self.c1 + Vec(3, -7, 3),
                                    self.c3 + Vec(-3, -7, -3), 0):
            self.parent.setblock(p, mat[2])
        # Columns
        mat = random.choice((
            (materials.get('minecraft:stone_bricks'), materials.get('minecraft:chiseled_stone_bricks')),
            (materials.meta_mossycobble, materials.get('minecraft:stone_bricks')),
            (materials.meta_mossystonebrick, materials.get('minecraft:chiseled_stone_bricks')),
            (materials.get('minecraft:smooth_stone_slab[type=double]'), materials.get('minecraft:smooth_stone_slab[type=double]')),
            (materials.meta_stonedungeon, materials.get('minecraft:smooth_stone_slab[type=double]')),
            (materials.meta_mossycobblewall, materials.meta_mossycobble)
        ))
        for n in range(0, 26, 3):
            if self.size.x > self.size.z:
                p = self.c1 + Vec(3 + n, -1, 3)
                d = Vec(0, 0, 9)
            else:
                p = self.c1 + Vec(3, -1, 3 + n)
                d = Vec(9, 0, 0)
            for q in iterate_cube(p, p.up(height)):
                self.parent.setblock(q, mat[0])
                self.parent.setblock(q + d, mat[0])
            self.parent.setblock(p, mat[1])
            self.parent.setblock(p + d, mat[1])
        # Chandeliers
        # Type A
        if (random.randint(1, 100) <= 50):
            mat = random.choice((
                materials.get('minecraft:oak_fence'),
                materials.get('minecraft:iron_bars')
            ))
            s = self.parent.room_size - 1
            for x in range(self.size.x):
                for z in range(self.size.z):
                    p = self.c1 + Vec(x * s + s // 2 + random.randint(0, 1),
                                      -height + 1,
                                      z * s + s // 2 + random.randint(0, 1))
                    for y in range(random.randint(1, 2)):
                        self.parent.setblock(p, mat)
                        p = p.down(1)
                    for q in iterate_cube(p + Vec(-1, 0, -1), p + Vec(1, 0, 1)):
                        self.parent.setblock(q, mat)
                    if (random.randint(1, 100) <= 33):
                        self.parent.setblock(p, materials.get('minecraft:torch'))
                    self.parent.setblock(p.down(1), materials.get('minecraft:oak_fence'))
        # Type B - Hanging pendant
        else:
            s = self.parent.room_size - 1
            for x in range(self.size.x):
                for z in range(self.size.z):
                    p = self.c1 + Vec(x * s + s // 2 + random.randint(0, 1),
                                      -height + 1,
                                      z * s + s // 2 + random.randint(0, 1))
                    self.parent.setblock(p, materials.get('minecraft:oak_fence'))
                    self.parent.setblock(p.down(1), materials.get('minecraft:oak_fence'))
                    self.parent.setblock(p.down(2), materials.get('minecraft:piston[facing=down]'), {'facing': 'up'})
                    self.parent.setblock(p.down(3), materials.get('minecraft:sea_lantern'))
                    self.parent.setblock(p.down(4), materials.get('minecraft:piston[facing=down]'))
                    self.parent.setblock(p.down(5), materials.get('minecraft:oak_fence'))
                    p = p.down(3)
                    self.parent.setblock(p.n(1),
                                         materials.get('minecraft:oak_trapdoor'),
                                         blockprops.trapdoor(blockprops.NORTH, open_=True),
                                         hide=True)
                    self.parent.setblock(p.s(1),
                                         materials.get('minecraft:oak_trapdoor'),
                                         blockprops.trapdoor(blockprops.SOUTH, open_=True),
                                         hide=True)
                    self.parent.setblock(p.e(1),
                                         materials.get('minecraft:oak_trapdoor'),
                                         blockprops.trapdoor(blockprops.EAST, open_=True),
                                         hide=True)
                    self.parent.setblock(p.w(1),
                                         materials.get('minecraft:oak_trapdoor'),
                                         blockprops.trapdoor(blockprops.WEST, open_=True),
                                         hide=True)

        # Vines
        if (random.randint(1, 100) <= 25):
            for p in iterate_cube(self.c1 + Vec(1, -1, 1),
                                  self.c3 + Vec(-1, -height + 1, -1)):
                if random.randint(1, 100) <= 20:
                    self.parent.vines(p, grow=True)
        # Cobwebs
        if (random.randint(1, 100) > 25):
            return
        webs = {}
        for p in iterate_cube(self.c1 + Vec(1, -1, 1),
                              self.c3 + Vec(-1, -height + 1, -1)):
            count = 0
            perc = 90 - (p.y - self.loc.down(1).y) * (70 // 3)
            if (p not in self.parent.blocks or
                    self.parent.blocks[p].material != materials.get('minecraft:air')):
                continue
            for q in (Vec(1, 0, 0), Vec(-1, 0, 0),
                      Vec(0, 1, 0), Vec(0, -1, 0),
                      Vec(0, 0, 1), Vec(0, 0, -1)):
                if (p + q in self.parent.blocks and
                        self.parent.blocks[p + q].material != materials.get('minecraft:air') and
                        random.randint(1, 100) <= perc):
                    count += 1
            if count >= 3:
                webs[p] = True
        for p, q in list(webs.items()):
            self.parent.setblock(p, materials.get('minecraft:cobweb'))


class GreatHallEW(GreatHallNS):
    """Like GreatHallNS, but runs east-west."""
    _name = 'greathallew'
    _min_size = Vec(2, 2, 1)
    _max_size = Vec(2, 2, 1)
    size = Vec(2, 2, 1)
    _is_entrance = False
    _is_stairwell = False

    def placed(self):
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # Fix our halls. Western upper room.
        # North, East, South, West
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 0, 1, 1]
        self.hallSize = [[6, sx - 6],
                         [2, sx - 2],
                         [6, sz - 6],
                         [2, sz - 2]]
        self.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # place three more blank rooms to hold the hallways
        # This is the upper floor, Eastern room
        pos = self.pos + Vec(1, 0, 0)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [1, 2, 1, 0]
        room.hallSize = [[6, sx - 6],
                         [2, sx - 2],
                         [6, sz - 6],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1

        # Western lower room.
        pos = self.pos + Vec(0, 1, 0)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [1, 0, 1, 1]
        room.hallSize = [[6, sx - 6],
                         [2, sx - 2],
                         [6, sz - 6],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # Easterb lower room.
        pos = self.pos + Vec(1, 1, 0)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [1, 2, 1, 0]
        room.hallSize = [[6, sx - 6],
                         [2, sx - 2],
                         [6, sz - 6],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        return rooms


class CellBlock(Basic2x2):
    """A 2x2-tile prison with a ring of locked cells around a central dais.

    The cells have iron doors and may hold chests or spawners. The doors are
    opened by a pressure-plate combination lock on the dais: a sign shows the
    combination as a number, and a book with the plate pattern is hidden in the
    dungeon.
    """
    _name = 'cellblock'
    _is_entrance = False
    _is_stairwell = False
    combo = 0

    def setData(self):
        Basic2x2.setData(self)
        self.features.append(features.new('blank', self))
        #self.floors.append(floors.new('brokendoubleslab', self))
        self.combo = random.randint(1, 62)

    def placed(self):
        rooms = Basic2x2.placed(self)
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        for room in rooms:
            r = self.parent.rooms[room]
            r.hallSize = [[6, sx - 6],
                          [6, sx - 6],
                          [6, sz - 6],
                          [6, sz - 6]]
        return rooms

    def render(self):
        # We start with the basics...
        Basic2x2.render(self)
        # Most floors are okay, excelt mud
        if self.floors[0]._name == 'mud':
            self.floors = []
            self.floors.append(floors.new('brokenstonebrick', self))
        # Build some cells. They have doors.
        s = self.c1 + Vec(2, -1, 2)
        chest_rate = 80
        spawner_rate = 80
        for p in iterate_cube(Vec(0, 0, 0), Vec(3, 0, 3)):
            if p in ([Vec(1, 0, 1), Vec(1, 0, 2),
                      Vec(2, 0, 1), Vec(2, 0, 2)]):
                continue
            ss = s + p * 6
            if p.x > 1:
                ss = ss + Vec(1, 0, 0)
            if p.z > 1:
                ss = ss + Vec(0, 0, 1)
            for pp in iterate_four_walls(ss, ss + Vec(4, 0, 4), 2):
                self.parent.setblock(pp, materials._wall)
                doffset = Vec(4, 0, 2)
                dfacing = blockprops.NORTH
                if p.x > 1:
                    doffset = Vec(0, 0, 2)
                    dfacing = blockprops.SOUTH
                self.parent.setblock(ss + doffset,
                                     materials.get('minecraft:iron_door[facing=east,hinge=right]'),
                                     blockprops.door(dfacing, False, 'left',
                                                     True))
                self.parent.setblock(ss + doffset.up(1),
                                     materials.get('minecraft:iron_door[facing=east,hinge=right]'),
                                     blockprops.door(dfacing, True, 'left',
                                                     True))
                self.parent.setblock(ss + doffset.up(2),
                                     materials._wall, hide=True)
            # Extra chests for solving the combo.
            if (random.randint(1, 100) <= chest_rate):
                chest_rate //= 2
                cp = ss + doffset + Vec(-3, 0, 0)
                if p.x > 1:
                    cp = ss + doffset + Vec(3, 0, 0)
                self.parent.setblock(cp, materials.get('minecraft:chest'))
                self.parent.addchest(cp)
            # Extra spawners becuase I'm a bastard.
            elif (random.randint(1, 100) <= spawner_rate):
                spawner_rate //= 2
                cp = ss + doffset + Vec(-3, 0, 0)
                if p.x > 1:
                    cp = ss + doffset + Vec(3, 0, 0)
                self.parent.setblock(cp, materials.get('minecraft:spawner'))
                self.parent.addspawner(cp)

        # A central dais with a slab step around it.
        # Hollow out the area under for circuits.
        for p in iterate_cube(self.c1 + Vec(10, -1, 10),
                              self.c3 - Vec(10, 1, 10)):
            self.parent.setblock(p, materials._floor)
            self.parent.setblock(p.down(1), materials.get('minecraft:air'), lock=True)
        for p in iterate_four_walls(self.c1 + Vec(10, -1, 10),
                                    self.c3 - Vec(10, 1, 10), 0):
            self.parent.setblock(p, materials.get('minecraft:smooth_stone_slab'))
        # Redstone triggers under the plates
        # Build a lookup table for the combo lock
        # True == on (plate depressed)
        # False == off
        cbits = {'0': self.combo & 1 > 0,
                 '1': self.combo & 2 > 0,
                 '2': self.combo & 4 > 0,
                 '3': self.combo & 8 > 0,
                 '4': self.combo & 16 > 0,
                 '5': self.combo & 32 > 0,
                 }
        ctext1 = ''
        ctext2 = ''
        # South
        bit = 1
        for p in iterate_cube(self.c1 + Vec(14, 1, 11),
                              self.c3 - Vec(13, -1, 11)):
            if ((p.x + p.z) % 2 == 0):
                if cbits[str(bit)]:
                    charge = 15
                    torch = materials.get('minecraft:redstone_wall_torch')
                    torch_props = {'facing': blockprops.EAST, 'lit': 'true'}
                    repeater = materials.get('minecraft:repeater[facing=south,powered=true]')
                    ctext2 = 'X ' + ctext2
                else:
                    charge = 0
                    torch = materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]')
                    torch_props = {'power': '1'}
                    repeater = materials.get('minecraft:repeater[facing=south]')
                    ctext2 = 'O ' + ctext2
                self.parent.setblock(p.up(1),
                                     materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
                self.parent.setblock(p.e(1),
                                     torch, torch_props, lock=True)
                self.parent.setblock(p.e(2),
                                     repeater, {'facing': blockprops.WEST}, lock=True)
                self.parent.setblock(p.e(3),
                                     materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'),
                                     {'power': str(charge)}, lock=True)
                bit += 2
        # North
        bit = 0
        for p in iterate_cube(self.c1 + Vec(13, 1, 11),
                              self.c3 - Vec(14, -1, 11)):
            if ((p.x + p.z) % 2 == 0):
                if cbits[str(bit)]:
                    charge = 15
                    torch = materials.get('minecraft:redstone_wall_torch')
                    torch_props = {'facing': blockprops.WEST, 'lit': 'true'}
                    repeater = materials.get('minecraft:repeater[facing=south,powered=true]')
                    ctext1 = 'X ' + ctext1
                else:
                    charge = 0
                    torch = materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]')
                    torch_props = {'power': '2'}
                    repeater = materials.get('minecraft:repeater[facing=south]')
                    ctext1 = 'O ' + ctext1
                self.parent.setblock(p.up(1),
                                     materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15,
                                     lock=True)
                self.parent.setblock(p.w(1),
                                     torch, torch_props, lock=True)
                self.parent.setblock(p.w(2),
                                     repeater, {'facing': blockprops.EAST}, lock=True)
                self.parent.setblock(p.w(3),
                                     materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'),
                                     {'power': str(charge)}, lock=True)
                bit += 2
        self.parent.setblock(self.c1 + Vec(7, -2, 12), materials.get('minecraft:oak_wall_sign'),
                             {'facing': blockprops.EAST})
        self.parent.addsign(self.c1 + Vec(7, -2, 12),
                            '--==+==--',
                            'Cell Block',
                            str(self.combo),
                            '--==+==--')
        words = 'Level: ' + \
            str(self.pos.y + 1) + "\n\n" + ctext1 + "\n" + ctext2
        note = mctags.item(items.byName("written book").id, components={
            'written_book_content': mctags.written_book(
                "Cell Combination", "Unknown", [words])})
        max_lev = (self.c1.y // self.parent.room_height)
        self.parent.addplaceditem(note, max_lev=max_lev)

        # Inner bus
        for p in iterate_four_walls(self.c1 + Vec(9, 1, 9),
                                    self.c3 - Vec(9, -1, 9), 0):
            self.parent.setblock(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
        self.parent.setblock(self.c1 + Vec(10, 1, 18),
                             materials.get('minecraft:repeater[facing=south]'), {'facing': blockprops.WEST},
                             lock=True)
        self.parent.setblock(self.c3 - Vec(10, -1, 18),
                             materials.get('minecraft:repeater[facing=south]'), {'facing': blockprops.EAST},
                             lock=True)
        # East / West Bus
        for p in iterate_cube(self.c1 + Vec(6, 1, 6), self.c4 + Vec(6, 1, -6)):
            self.parent.setblock(p, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(p.e(15), materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15,
                                 lock=True)
        for p in iterate_cube(Vec(7, 1, 7), Vec(12, 1, 7)):
            q = self.c1 + p
            self.parent.setblock(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(q.e(8), materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15,
                                 lock=True)
            q = self.c4 + Vec(p.x, p.y, -p.z)
            self.parent.setblock(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(q.e(8), materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15,
                                 lock=True)
        for p in [Vec(6, 0, 6), Vec(6, 0, 8), Vec(12, 0, 6)]:
            q = self.c1 + p
            self.parent.setblock(q, materials.get('minecraft:air'), lock=True)
            q = self.c2 + Vec(-p.x, p.y, p.z)
            self.parent.setblock(q, materials.get('minecraft:air'), lock=True)
            q = self.c3 + Vec(-p.x, p.y, -p.z)
            self.parent.setblock(q, materials.get('minecraft:air'), lock=True)
            q = self.c4 + Vec(p.x, p.y, -p.z)
            self.parent.setblock(q, materials.get('minecraft:air'), lock=True)
        for p in [Vec(6, 0, 5), Vec(6, 0, 9), Vec(12, 0, 5), Vec(12, 1, 6)]:
            q = self.c1 + p
            self.parent.setblock(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(q.down(1), materials._ceiling, lock=True)
            q = self.c2 + Vec(-p.x, p.y, p.z)
            self.parent.setblock(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(q.down(1), materials._ceiling, lock=True)
            q = self.c3 + Vec(-p.x, p.y, -p.z)
            self.parent.setblock(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(q.down(1), materials._ceiling, lock=True)
            q = self.c4 + Vec(p.x, p.y, -p.z)
            self.parent.setblock(q, materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
            self.parent.setblock(q.down(1), materials._ceiling, lock=True)
        self.parent.setblock(self.c1 + Vec(6, 1, 10),
                             materials.get('minecraft:repeater[facing=south,powered=true]'), {'facing': blockprops.SOUTH},
                             lock=True)
        self.parent.setblock(self.c1 + Vec(6, 1, 17),
                             materials.get('minecraft:repeater[facing=south,powered=true]'), {'facing': blockprops.NORTH},
                             lock=True)
        self.parent.setblock(self.c1 + Vec(21, 1, 10),
                             materials.get('minecraft:repeater[facing=south,powered=true]'), {'facing': blockprops.SOUTH},
                             lock=True)
        self.parent.setblock(self.c1 + Vec(21, 1, 17),
                             materials.get('minecraft:repeater[facing=south,powered=true]'), {'facing': blockprops.NORTH},
                             lock=True)
        self.parent.setblock(self.c1 + Vec(8, 1, 13),
                             materials.get('minecraft:repeater[facing=south,powered=true]'), {'facing': blockprops.EAST},
                             lock=True)
        self.parent.setblock(self.c1 + Vec(19, 1, 14),
                             materials.get('minecraft:repeater[facing=south,powered=true]'), {'facing': blockprops.WEST},
                             lock=True)
        self.parent.setblock(self.c1 + Vec(7, 1, 13),
                             materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
        self.parent.setblock(self.c1 + Vec(20, 1, 14),
                             materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), POWER15, lock=True)
        # Wooden pressure plates
        for p in iterate_cube(self.c1 + Vec(13, -2, 11),
                              self.c3 - Vec(13, 2, 11)):
            if ((p.x + p.z) % 2 == 0):
                self.parent.setblock(p,
                                     materials.get('minecraft:oak_pressure_plate'))
        # Torches
        for p in [self.c1 + Vec(11, -2, 11), self.c2 + Vec(-11, -2, 11),
                  self.c3 + Vec(-11, -2, -11), self.c4 + Vec(11, -2, -11)]:
            self.parent.setblock(p, materials.get('minecraft:oak_fence'))
            self.parent.setblock(p.up(1), materials.get('minecraft:torch'))
        # Zelda tune
        # 13,12,9,3,2,10,14,18
        self.parent.setblock(self.c1 + Vec(5, 1, 19),
                             materials.get('minecraft:repeater[facing=south,powered=true]'),
                             {'facing': blockprops.EAST, 'delay': '4'}, lock=True)
        self.parent.setblock(self.c1 + Vec(3, 1, 19),
                             materials.get('minecraft:redstone_wall_torch'),
                             {'facing': blockprops.WEST, 'lit': 'true'}, lock=True)
        self.parent.setblock(self.c1 + Vec(2, 1, 19),
                             materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
        self.parent.setblock(self.c1 + Vec(1, 1, 18),
                             materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
        for p in iterate_cube(self.c1 + Vec(2, 1, 19), self.c1 + Vec(2, 1, 2)):
            self.parent.setblock(p,
                                 materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
        for p in iterate_cube(self.c1 + Vec(2, 1, 17), self.c1 + Vec(2, 1, 9)):
            if (p.z % 2 == 1):
                self.parent.setblock(
                    p,
                    materials.get('minecraft:repeater[facing=south]'),
                    {'facing': blockprops.SOUTH, 'delay': '2'},
                    lock=True)
                self.parent.setblock(p + Vec(-1, 0, -1),
                                     materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
        self.parent.setblock(self.c1 + Vec(2, 1, 3),
                             materials.get('minecraft:repeater[facing=south]'),
                             {'facing': blockprops.SOUTH, 'delay': '2'}, lock=True)
        self.parent.setblock(self.c1 + Vec(1, 1, 2),
                             materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
        self.parent.setblock(self.c1 + Vec(2, 1, 5),
                             materials.get('minecraft:repeater[facing=south]'),
                             {'facing': blockprops.SOUTH, 'delay': '2'}, lock=True)
        self.parent.setblock(self.c1 + Vec(1, 1, 4),
                             materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), lock=True)
        for z, p in [(18, 13), (16, 12), (14, 9), (12, 3), (10, 2), (8, 10), (4, 14), (2, 18)]:
            self.parent.setblock(self.c1 + Vec(0, 2, z),
                                 materials.get('minecraft:dirt'), lock=True, hide=True)
            self.parent.setblock(self.c1 + Vec(0, 1, z),
                                 materials.get('minecraft:note_block'), lock=True)
            self.parent.addnoteblock(self.c1 + Vec(0, 1, z), p)
            self.parent.setblock(self.c1 + Vec(0, 0, z),
                                 materials.get('minecraft:air'), lock=True)


class ThroneRoom(Basic):
    """Treasure room: a long throne hall, one tile wide and two long.

    Halls join only the front half, where stairs lead down past columns and a
    balcony to a throne with the treasure chests behind it. Spawners with the
    toughest mobs are set along both side walls, and an exit portal sits by
    the entrance.
    """
    _name = 'throneroom'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(1, 1, 2)
    _max_size = Vec(1, 1, 2)
    size = Vec(1, 1, 2)

    def placed(self):
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # This room contains no halls, but is connected to the East
        # West, South, East, North
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 1, 0, 1]
        self.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        self.parent.halls[pos.x][pos.y][pos.z] = [0, 0, 1, 0]

        # Place one room to the East
        # This room can have halls N, E, or S and is connected to the West
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 0, 0]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z] = [1, 1, 1, 1]
        # This room cannot connect. Make the depth < 0
        room.parent.maze[pos].depth = -1
        return rooms

    def render(self):
        sx = 16
        sy = 12
        sz = 32
        o = self.loc
        pos = self.pos

        # alias for setblock
        sb = self.parent.setblock

        # symmetrical setblock. A lot of this room will be symmetrical.
        def ssb(p, mat, props=None):
            sb(o + p, mat, props)
            sb(Vec(o.x + sx - 1 - p.x, o.y + p.y, o.z + p.z), mat, props)

        # Column materials
        cmat = random.choice([
            [materials.get('minecraft:chiseled_sandstone'), materials.get('minecraft:sandstone_slab')],
            [materials.get('minecraft:chiseled_red_sandstone'), materials.get('minecraft:red_sandstone_slab')],
            [materials.meta_mossycobble, materials.get('minecraft:cobblestone_slab')],
            [materials.get('minecraft:nether_bricks'), materials.get('minecraft:nether_brick_slab')],
            [materials.get('minecraft:prismarine'), materials.get('minecraft:cobblestone_slab')],
            [materials.get('minecraft:prismarine_bricks'), materials.get('minecraft:cobblestone_slab')],
            [materials.get('minecraft:dark_prismarine'), materials.get('minecraft:cobblestone_slab')],
            [materials.get('minecraft:stone'), materials.get('minecraft:smooth_stone_slab')],
            [materials.get('minecraft:purpur_pillar'), materials.get('minecraft:purpur_slab')],
            [materials.get('minecraft:purpur_block'), materials.get('minecraft:purpur_slab')],
            [materials.get('minecraft:chiseled_quartz_block'), materials.get('minecraft:quartz_slab')],
            [materials.get('minecraft:quartz_pillar'), materials.get('minecraft:quartz_slab')],
        ])

        # Decoration colors
        # color 1 (inner),
        # color 2 (outer),
        # rug color 1 (inner),
        # rug color 2 (outer),
        dmat = random.choice([
            [
                materials.get('minecraft:red_wool'),
                materials.get('minecraft:yellow_wool'),
                materials.get('minecraft:red_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:red_wool'),
                materials.get('minecraft:light_gray_wool'),
                materials.get('minecraft:red_carpet'),
                materials.get('minecraft:light_gray_carpet'),
            ],
            [
                materials.get('minecraft:blue_wool'),
                materials.get('minecraft:yellow_wool'),
                materials.get('minecraft:blue_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:green_wool'),
                materials.get('minecraft:yellow_wool'),
                materials.get('minecraft:green_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:green_wool'),
                materials.get('minecraft:black_wool'),
                materials.get('minecraft:green_carpet'),
                materials.get('minecraft:black_carpet'),
            ],
            [
                materials.get('minecraft:purple_wool'),
                materials.get('minecraft:yellow_wool'),
                materials.get('minecraft:purple_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:cyan_wool'),
                materials.get('minecraft:yellow_wool'),
                materials.get('minecraft:cyan_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:light_blue_wool'),
                materials.get('minecraft:light_gray_wool'),
                materials.get('minecraft:light_blue_carpet'),
                materials.get('minecraft:light_gray_carpet'),
            ]
        ])

        # Basic room
        # Air space
        for p in iterate_cube(o, o + Vec(sx - 1, sy - 1, sz - 1)):
            sb(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(o, o + Vec(sx - 1, 0, sz - 1), -sy + 1):
            sb(p, materials._wall)
        # Ceiling and floor
        for p in iterate_cube(o, o + Vec(sx - 1, 0, sz - 1)):
            sb(p, materials._ceiling)
            sb(p.down(sy - 1), materials._floor)

        # Wooden balcony
        for p in iterate_cube(Vec(1, 4, 1), Vec(3, 4, 9)):
            ssb(p, materials.get('minecraft:oak_planks'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(5, 4, 3)):
            ssb(p, materials.get('minecraft:oak_planks'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(2, 4, 8)):
            ssb(p, materials.get('minecraft:oak_slab'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(5, 4, 2)):
            ssb(p, materials.get('minecraft:oak_slab'))
        for p in iterate_cube(Vec(1, 3, 9), Vec(2, 3, 9)):
            ssb(p, materials.get('minecraft:oak_fence'))
        for p in iterate_cube(Vec(4, 3, 3), Vec(5, 3, 3)):
            ssb(p, materials.get('minecraft:oak_fence'))
        for p in iterate_cube(Vec(3, 3, 3), Vec(3, 3, 9)):
            ssb(p, materials.get('minecraft:oak_fence'))

        # Entry stairs
        for x in range(6):
            ssb(Vec(6, 5 + x, 1 + x), materials.meta_mossycobble)
            ssb(Vec(7, 5 + x, 1 + x), materials.meta_mossycobble)
            ssb(Vec(6, 5 + x, 2 + x), materials.meta_mossycobble)
            ssb(Vec(7, 5 + x, 2 + x), materials.meta_mossycobble)
            ssb(Vec(6, 5 + x, 3 + x), materials.get('minecraft:cobblestone_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))
            ssb(Vec(7, 5 + x, 3 + x), materials.get('minecraft:cobblestone_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))
        # Skip this is ther is no door to the West
        if self.parent.halls[pos.x][pos.y][pos.z][0] == 1:
            for p in iterate_cube(Vec(6, 4, 1), Vec(7, 4, 1)):
                ssb(p, materials.get('minecraft:cobblestone_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))

        # Columns
        for i in range(6):
            j = i * 4
            for p in iterate_cube(Vec(3, 0, 4 + j), Vec(3, 11, 5 + j)):
                ssb(p, cmat[0])
            ssb(Vec(4, 10, 4 + j), cmat[1])
            ssb(Vec(4, 10, 5 + j), cmat[1])

        # Rug
        for p in iterate_cube(Vec(6, 10, 9), Vec(6, 10, 25)):
            ssb(p, dmat[2])
        for p in iterate_cube(Vec(7, 10, 9), Vec(7, 10, 25)):
            ssb(p, dmat[3])
        for x in range(20):
            p = Vec(random.randint(6, 9), 10, random.randint(9, 25))
            sb(o + p, materials.get('minecraft:air'))

        # Throne
        # Stairs
        for x in range(3):
            ssb(Vec(7, 10 - x, 24 + x), materials.get('minecraft:cobblestone_stairs[facing=east]'), blockprops.stairs(blockprops.SOUTH))
            ssb(Vec(7, 10 - x, 25 + x), materials.meta_mossycobble)
            ssb(Vec(7, 10 - x, 26 + x), materials.meta_mossycobble)
        # Platform
        for p in iterate_cube(Vec(6, 8, 27), Vec(7, 10, 27)):
            ssb(p, materials.get('minecraft:bedrock'))
        for p in iterate_cube(Vec(5, 8, 28), Vec(7, 10, 29)):
            ssb(p, materials.get('minecraft:bedrock'))
        # Lava bucket
        ssb(Vec(6, 10, 30), materials.meta_mossycobble)
        ssb(Vec(6, 9, 30), materials.meta_mossycobble)
        ssb(Vec(7, 11, 30), materials.get('minecraft:lava'))
        # The throne
        ssb(Vec(7, 7, 29), materials.get('minecraft:oak_planks'))
        ssb(Vec(7, 6, 29), materials.get('minecraft:oak_planks'))
        sb(o + Vec(7, 7, 28), materials.get('minecraft:oak_stairs[facing=east]'), blockprops.stairs(blockprops.WEST))
        sb(o + Vec(8, 7, 28), materials.get('minecraft:oak_stairs[facing=east]'), blockprops.stairs(blockprops.EAST))
        sb(o + Vec(6, 6, 29), materials.get('minecraft:redstone_wall_torch'),
           {'facing': blockprops.WEST, 'lit': 'true'})
        sb(o + Vec(9, 6, 29), materials.get('minecraft:redstone_wall_torch'),
           {'facing': blockprops.EAST, 'lit': 'true'})
        ssb(Vec(7, 5, 29), materials.get('minecraft:oak_fence'))
        ssb(Vec(7, 4, 29), materials.get('minecraft:redstone_torch'))

        # Back wall
        wall = random.choice(
            [
                # Creeper
                [[1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
                 [0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],

                # Wings
                [[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 1, 0],
                    [0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0],
                    [0, 0, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 0, 0],
                    [0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0],
                    [0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0],
                    [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],

                # Triforce
                [[0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 2, 0, 2, 2, 0, 2, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 3, 0, 2, 2, 2, 2, 0, 3, 0, 0, 0, 0],
                    [0, 0, 0, 3, 3, 3, 0, 0, 0, 0, 3, 3, 3, 0, 0, 0],
                    [0, 0, 3, 0, 0, 0, 3, 0, 0, 3, 0, 0, 0, 3, 0, 0],
                    [0, 3, 3, 3, 0, 3, 3, 3, 3, 3, 3, 0, 3, 3, 3, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],

                # Banners
                [[0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 0, 2, 2, 0, 0, 3, 2, 2, 3, 0, 0, 2, 2, 0, 0],
                    [0, 0, 0, 0, 0, 0, 3, 2, 2, 3, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 2, 2, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]]
            ]
        )
        w = random.choice([materials.get('minecraft:black_wool'),
                           materials.get('minecraft:red_wool')])
        for y in range(10):
            for x in range(16):
                if wall[y][x] == 1:
                    sb(o + Vec(x, y + 1, 31), w)
                elif wall[y][x] == 2:
                    sb(o + Vec(x, y + 1, 31), dmat[0])
                elif wall[y][x] == 3:
                    sb(o + Vec(x, y + 1, 31), dmat[1])
        # Chest. Maxtier plus a level zero.
        sb(o + Vec(7, 7, 30), materials.get('minecraft:chest'))
        self.parent.addchest(o + Vec(7, 7, 30), loottable._maxtier)
        sb(o + Vec(8, 7, 30), materials.get('minecraft:chest'))
        if cfg.double_treasure:
            self.parent.addchest(o + Vec(8, 7, 30), loottable._maxtier)
        else:
            self.parent.addchest(o + Vec(8, 7, 30), 0)

        # Spawners
        for i in range(7):
            j = i * 4
            if (random.random() < 0.5):
                sb(o + Vec(0, 10, 4 + j), materials.get('minecraft:spawner'))
                self.parent.addspawner(o +
                                       Vec(0, 10, 4 +
                                           j), tier=random.randint(cfg.max_mob_tier -
                                                                   1, cfg.max_mob_tier))
            if (random.random() < 0.5):
                sb(o + Vec(15, 10, 4 + j), materials.get('minecraft:spawner'))
                self.parent.addspawner(o +
                                       Vec(15, 10, 4 +
                                           j), tier=random.randint(cfg.max_mob_tier -
                                                                   1, cfg.max_mob_tier))
        # Ropes
        for p in iterate_cube(o.trans(5, 1, 5), o.trans(10, 1, 30)):
            if random.random() < 0.07:
                for q in iterate_cube(p, p.down(random.randint(0, 2))):
                    sb(q, materials.get('minecraft:oak_fence'))

        # Portal
        drawExitPortal(o + Vec(6, 7, 1), self.parent)

        # Cobwebs
        webs = {}
        for p in iterate_cube(o.down(1), o.trans(15, 4, 31)):
            count = 0
            perc = 90 - (p.y - self.loc.down(1).y) * (70 // 3)
            if (p not in self.parent.blocks or
                    self.parent.blocks[p].material != materials.get('minecraft:air')):
                continue
            for q in (Vec(1, 0, 0), Vec(-1, 0, 0),
                      Vec(0, 1, 0), Vec(0, -1, 0),
                      Vec(0, 0, 1), Vec(0, 0, -1)):
                if (p + q in self.parent.blocks and
                        self.parent.blocks[p + q].material != materials.get('minecraft:air') and
                        random.randint(1, 100) <= perc):
                    count += 1
            if count >= 3:
                webs[p] = True
        for p, q in list(webs.items()):
            self.parent.setblock(p, materials.get('minecraft:cobweb'))


class SpiderLair(Basic):
    """Treasure room: two linked caves, one tile wide and two long.

    Halls lead into the outer cave; the inner cave holds a deep, cobweb-covered
    pit with lava at the bottom and the treasure chest in the webs. Five cave
    spider spawners are hidden in the walls. Includes an exit portal.
    """
    _name = 'spiderlair'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(1, 1, 2)
    _max_size = Vec(1, 1, 2)
    size = Vec(1, 1, 2)
    _is_easymode = False

    def placed(self):
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # This room contains no halls, but is connected to the East
        # West, South, East, North
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [0, 0, 0, 0]
        self.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        self.parent.halls[pos.x][pos.y][pos.z] = [1, 1, 1, 1]
        # This room cannot connect. Make the depth < 0
        self.parent.maze[pos].depth = -1

        # Place one room to the East
        # This room can have halls N, E, or S and is connected to the West
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 1, 1, 1]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        return rooms

    def render(self):
        sx = self.parent.room_size
        sz = self.parent.room_size
        sy = self.parent.room_height
        height = sy - 2
        outer_cave = cave_factory.new(sx, sz)
        inner_cave = cave_factory.new(sx, sz)

        # Add halls
        #inner_room = self.parent.rooms[self.pos]
        outer_room = self.parent.rooms[self.pos + Vec(0, 0, 1)]
        # South side
        if (outer_room.halls[1].size > 0):
            outer_cave.add_exit(
                (outer_room.halls[1].offset,
                 sx -
                 1),
                (outer_room.halls[1].offset +
                 outer_room.halls[1].size,
                 sx -
                 1))
        # East side
        if (outer_room.halls[2].size > 0):
            outer_cave.add_exit((sz -
                                 1, outer_room.halls[2].offset), (sz -
                                                                  1, outer_room.halls[2].offset +
                                                                  outer_room.halls[2].size))
        # North side
        if (outer_room.halls[3].size > 0):
            outer_cave.add_exit(
                (outer_room.halls[3].offset,
                 0),
                (outer_room.halls[3].offset +
                 outer_room.halls[3].size,
                 0))
        # Center
        inner_cave.add_exit((15, 1), (15, 15))
        outer_cave.add_exit((0, 0), (0, 15))

        # Portal
        if (cfg.exit_portal != ''):
            inner_cave.add_exit((0, 1), (0, 4))

        # Carve caves
        outer_cave.gen_map()
        inner_cave.gen_map(mode='room')

        # Air space, Floor, and Ceiling
        q = self.loc + Vec(0, 4, 15)
        for p in outer_cave.iterate_map(cave_factory.FLOOR):
            self.parent.setblock(q + Vec(p[0], -3, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], -2, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], -1, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], 0, p[1]), materials._floor)
            self.parent.setblock(q + Vec(p[0], -height, p[1]),
                                 materials._ceiling, None, True)
        q = self.loc + Vec(0, 4, 0)
        for p in inner_cave.iterate_map(cave_factory.FLOOR):
            self.parent.setblock(q + Vec(p[0], -3, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], -2, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], -1, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], 0, p[1]), materials._floor)
            self.parent.setblock(q + Vec(p[0], -height, p[1]),
                                 materials._ceiling, None, True)
        # Walls
        q = self.loc + Vec(0, 4, 15)
        for p in outer_cave.iterate_walls():
            self.parent.setblock(q + Vec(p[0], -4, p[1]), materials._wall,
                                 None, True)
            self.parent.setblock(q + Vec(p[0], -3, p[1]), materials._wall)
            self.parent.setblock(q + Vec(p[0], -2, p[1]), materials._wall)
            self.parent.setblock(q + Vec(p[0], -1, p[1]), materials._wall)
        outer_cave.grow_map()
        for p in outer_cave.iterate_walls():
            self.parent.setblock(q + Vec(p[0], -3, p[1]), materials._wall,
                                 None, True)
        q = self.loc + Vec(0, 4, 0)
        for p in inner_cave.iterate_walls():
            self.parent.setblock(q + Vec(p[0], -4, p[1]), materials._wall,
                                 None, True)
            self.parent.setblock(q + Vec(p[0], -3, p[1]), materials._wall)
            self.parent.setblock(q + Vec(p[0], -2, p[1]), materials._wall)
            self.parent.setblock(q + Vec(p[0], -1, p[1]), materials._wall)
        inner_cave.grow_map()
        for p in inner_cave.iterate_walls():
            self.parent.setblock(q + Vec(p[0], -3, p[1]), materials._wall,
                                 None, True)
        # Spider pit
        pit_blocks = []
        inner_cave.purge_exits()
        inner_cave.add_exit((15, 5), (15, 11))
        inner_cave.grow_map()
        pit_depth = self.parent.position.y - self.parent.levels * \
            self.parent.room_height
        q = self.loc + Vec(0, 4, 0)
        for p in inner_cave.iterate_map(cave_factory.FLOOR):
            for x in range(pit_depth + 1):
                self.parent.setblock(q + Vec(p[0], x, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(q + Vec(p[0], 0, p[1]), materials.get('minecraft:cobweb'))
            pit_blocks.append(q + Vec(p[0], 0, p[1]))
            self.parent.setblock(
                q + Vec(p[0], pit_depth + 1, p[1]), materials.get('minecraft:lava'))
        # Chest
        num_chests = 1
        if cfg.double_treasure:
            num_chests = 2
        choices = random.sample(pit_blocks, num_chests)
        for c in choices:
            pit_blocks.remove(c)
            self.parent.setblock(c, materials.get('minecraft:chest'))
            self.parent.addchest(c, loottable._maxtier)
        # Spider spawners, Easy mode version is in the web
        if (self._is_easymode):
            for x in range(3):
                s = random.choice(pit_blocks)
                pit_blocks.remove(s)
                self.parent.setblock(s, materials.get('minecraft:spawner'))
                self.parent.addspawner(s, 'spider')
        # Spiders in teh walls! (Normal mode)
        else:
            count = 0
            while count < 5:
                p = self.loc + Vec(random.randint(0, 15), 3, random.randint(0, 32))
                if p not in self.parent.blocks:
                    self.parent.setblock(p, materials.get('minecraft:spawner'))
                    self.parent.setblock(p.up(1), materials.get('minecraft:air'))
                    self.parent.setblock(p.up(2), materials.get('minecraft:air'))
                    self.parent.setblock(p.up(3), materials.get('minecraft:air'))
                    self.parent.addspawner(p, 'cave_spider')
                    count += 1

        # Portal
        drawExitPortal(self.loc + Vec(1, 0, 0), self.parent)

        # Cobwebs
        webs = {}
        for p in iterate_cube(self.loc.down(1), self.loc.trans(15, 3, 31)):
            count = 0
            perc = 90 - (p.y - self.loc.down(1).y) * (70 // 3)
            if (p not in self.parent.blocks or
                    self.parent.blocks[p].material != materials.get('minecraft:air')):
                continue
            for q in (Vec(1, 0, 0), Vec(-1, 0, 0),
                      Vec(0, 1, 0), Vec(0, -1, 0),
                      Vec(0, 0, 1), Vec(0, 0, -1)):
                if (p + q in self.parent.blocks and
                        self.parent.blocks[p + q].material != materials.get('minecraft:air') and
                        random.randint(1, 100) <= perc):
                    count += 1
            if count >= 3:
                webs[p] = True
        for p, q in list(webs.items()):
            self.parent.setblock(p, materials.get('minecraft:cobweb'))


class SpiderLairEasy(SpiderLair):
    """Like SpiderLair, but easier.

    Instead of cave spider spawners hidden in the walls, three ordinary spider
    spawners sit in the webs over the pit.
    """
    _name = 'spiderlaireasy'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(1, 1, 2)
    _max_size = Vec(1, 1, 2)
    size = Vec(1, 1, 2)
    _is_easymode = True


class PitWithArchers(Basic2x2):
    """Treasure room: a 2x2-tile pit with skeleton archers in the corners.

    A wooden walkway runs around the edge of a deep pit with lava at the bottom
    and rocky islands rising from it. The treasure and an exit portal are on a
    central pillar, and each corner has a skeleton spawner on a fenced balcony.
    Used when no other treasure room fits.
    """
    _name = 'pitwitharchers'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True

    def placed(self):
        rooms = Basic2x2.placed(self)
        # Narrow the hall connections a little to make room for the skeleton
        # balconies.
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        for room in rooms:
            r = self.parent.rooms[room]
            r.hallSize = [[6, sx - 6],
                          [6, sx - 6],
                          [6, sz - 6],
                          [6, sz - 6]]
        return rooms

    def render(self):
        pit_depth = self.parent.position.y - self.parent.levels * \
            self.parent.room_height
        # We start with the basics...
        Basic2x2.render(self)
        # Clear out an air space.
        for p in iterate_cube(self.c1 + Vec(1, 0, 1),
                              self.c3 + Vec(-1, pit_depth, -1)):
            self.parent.setblock(p, materials.get('minecraft:air'))
        # Lava!
        for p in iterate_cube(self.c1.down(pit_depth + 1),
                              self.c3.down(pit_depth + 1)):
            self.parent.setblock(p, materials.get('minecraft:lava'))
        # Build a bridge around the edge
        for p in iterate_four_walls(self.c1 + Vec(1, 0, 1),
                                    self.c3 + Vec(-1, 0, -1), 0):
            self.parent.setblock(p, materials.get('minecraft:oak_slab'))
        # Make some island areas
        cave = cave_factory.new(22, 22)
        cave.gen_map()
        for p in cave.iterate_map(cave_factory.FLOOR):
            pp = Vec(p[0], 0, p[1]) + self.c1 + Vec(3, 1, 3)
            for x in iterate_cube(pp, pp.down(pit_depth)):
                self.parent.setblock(x, materials._floor)
        # Some tasteful recessed lighting
        for p in iterate_cube(self.c1 + Vec(14, -4, 14),
                              self.c3 - Vec(14, 4, 14)):
            self.parent.setblock(p, materials.get('minecraft:air'))
            self.parent.setblock(p.up(1), materials.get('minecraft:glowstone'))
        # Central pillar
        for p in iterate_cylinder(self.c1 + Vec(10, 2, 10),
                                  self.c3 - Vec(10, -pit_depth, 10)):
            self.parent.setblock(p, materials._subfloor)
        for p in iterate_disc(self.c1 + Vec(10, 1, 10),
                              self.c3 - Vec(10, -1, 10)):
            self.parent.setblock(p, materials.get('minecraft:air'))
        for p in iterate_ellipse(self.c1 + Vec(10, 1, 10),
                                 self.c3 - Vec(10, -1, 10)):
            self.parent.setblock(p, materials.get('minecraft:cobblestone_slab'))
        center = self.c1 + Vec(14, 1, 12)

        # Portal
        drawExitPortal(center.trans(-2, -3, 0), self.parent)

        # Treasure!
        self.parent.setblock(center.trans(0, 0, 3),
                             materials.get('minecraft:chest'))
        self.parent.addchest(center.trans(0, 0, 3),
                             loottable._maxtier)
        if cfg.double_treasure:
            self.parent.setblock(center.trans(1, 0, 3),
                                 materials.get('minecraft:chest'))
            self.parent.addchest(center.trans(1, 0, 3),
                                 loottable._maxtier)
        # Oh fuck! Skeletons!
        for x in (self.c1 + Vec(1, 0, 1), self.c2 + Vec(-1, 0, 1),
                  self.c3 + Vec(-1, 0, -1), self.c4 + Vec(1, 0, -1)):
            b1 = x - Vec(3, 0, 3)
            b2 = x + Vec(3, 0, 3)
            for p in iterate_tube(b1, b2, 1):
                if (p in self.parent.blocks and (
                        self.parent.blocks[p].material == materials.get('minecraft:air') or
                        self.parent.blocks[p].material == materials.get('minecraft:oak_slab') or
                        self.parent.blocks[p].material == materials.get('minecraft:oak_fence'))):
                    self.parent.setblock(p, materials.get('minecraft:oak_fence'))
            for p in iterate_disc(b1, b2):
                if (p in self.parent.blocks and (
                        self.parent.blocks[p].material == materials.get('minecraft:air') or
                        self.parent.blocks[p].material == materials.get('minecraft:oak_slab') or
                        self.parent.blocks[p].material == materials.get('minecraft:oak_fence'))):
                    self.parent.setblock(p, materials._floor)
            self.parent.addspawner(x.up(1), 'skeleton')
            self.parent.setblock(x.up(1), materials.get('minecraft:spawner'))


class EndPortal(Basic2x2):
    """Treasure room: a round 2x2-tile chamber around an End portal frame.

    The frame stands on stepped stone-brick platforms over a lava pool, and a
    few frames may already hold an Eye of Ender. Has a treasure chest, an exit
    portal, iron-bar candelabras, and two spawners with the toughest mobs.
    """
    _name = 'endportal'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _pistontrap = False

    def placed(self):
        rooms = Basic2x2.placed(self)
        # Narrow the hall connections
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        for room in rooms:
            r = self.parent.rooms[room]
            r._pistontrap = False
            for h in range(4):
                if r.hallLength[h] > 0:
                    if (h == 0 or h == 3):
                        r.hallLength[h] = 3
                    else:
                        r.hallLength[h] = 4
            r.hallSize = [[6, sx - 7],
                          [6, sx - 7],
                          [6, sz - 7],
                          [6, sz - 7]]
        return rooms

    def setData(self):
        Basic2x2.setData(self)
        self.canvas = (
            Vec(0, 0, 0),
            Vec(0, 0, 0),
            Vec(0, 0, 0))

    def render(self):
        sx = 31
        sy = 9
        sz = 31
        o = self.loc
        #pos = self.pos

        # custom setblock
        def sb(p, mat, props=None, hide=False, stairdat=False, flip=False):
            if stairdat:
                x = p.x - o.x - (sx - 1) // 2
                z = p.z - o.z - (sz - 1) // 2
                if (abs(x) == abs(z)):
                    mat = materials.get('minecraft:stone_bricks')
                    props = None
                else:
                    if (abs(x) > abs(z)):
                        if x > 0:
                            facing = blockprops.EAST  # Ascending East
                        else:
                            facing = blockprops.WEST  # Ascending West
                    else:
                        if z > 0:
                            facing = blockprops.SOUTH  # Ascending South
                        else:
                            facing = blockprops.NORTH  # Ascending North
                    if flip:
                        facing = blockprops.opposite(facing)
                    props = blockprops.stairs(facing)
            self.parent.setblock(p, mat, props, hide)

        # symmetrical setblock. A lot of this room will be symmetrical.
        def ssb(p, mat, props=None, hide=False, stairdat=False, flip=False):
            sb(o + p, mat, props, hide, stairdat, flip)
            sb(Vec(o.x + sx - 1 - p.x, o.y + p.y, o.z + p.z), mat, props, hide,
               stairdat, flip)
            sb(Vec(o.x + p.x, o.y + p.y, o.z + sz - 1 - p.z), mat, props, hide,
               stairdat, flip)
            sb(Vec(o.x + sx - 1 - p.x,
                   o.y + p.y,
                   o.z + sz - 1 - p.z),
               mat,
               props,
               hide,
               stairdat,
               flip)

        # Basic room
        # Air space
        for p in iterate_cylinder(o, o + Vec(sx - 1, sy - 1, sz - 1)):
            sb(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_tube(o + Vec(0, sy - 1, 0), o + Vec(sx - 1, sy - 1, sz - 1), sy - 1):
            sb(p, materials._wall)
        # Ceiling and floor
        for p in iterate_cylinder(o, o + Vec(sx - 1, 0, sz - 1)):
            sb(p, materials._ceiling, hide=True)
            sb(p.down(sy - 1), materials.meta_mossystonebrick)

        # Lava pit
        for p in iterate_cube(o + Vec(12, sy - 2, 12), o + Vec(18, sy - 2, 18)):
            sb(p, materials.get('minecraft:lava'))
        for p in iterate_cube(Vec(14, sy - 2, 13), Vec(15, sy - 2, 13)):
            ssb(p, materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(13, sy - 2, 14), Vec(13, sy - 2, 15)):
            ssb(p, materials.meta_mossystonebrick)
        ssb(Vec(11, sy - 2, 13), materials.meta_mossystonebrick)
        ssb(Vec(12, sy - 2, 12), materials.meta_mossystonebrick)
        ssb(Vec(13, sy - 2, 11), materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(14, sy - 2, 10), Vec(15, sy - 2, 12)):
            ssb(p, materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(10, sy - 2, 14), Vec(12, sy - 2, 15)):
            ssb(p, materials.meta_mossystonebrick)

        # Lava pit stairs
        for p in iterate_cube(Vec(14, sy - 2, 9), Vec(16, sy - 2, 9)):
            q = p.s(1)
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True, flip=True)
            ssb(q, materials.meta_mossystonebrick)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True,
                flip=True)
            ssb(Vec(q.z, q.y, q.x), materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(14, sy - 3, 10), Vec(16, sy - 3, 10)):
            q = p.s(1)
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True, flip=True)
            ssb(q, materials.meta_mossystonebrick)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True,
                flip=True)
            ssb(Vec(q.z, q.y, q.x), materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(14, sy - 4, 11), Vec(16, sy - 4, 11)):
            q = p.s(1)
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True, flip=True)
            ssb(q, materials.meta_mossystonebrick)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True,
                flip=True)
            ssb(Vec(q.z, q.y, q.x), materials.meta_mossystonebrick)

        # Portal
        for p in iterate_cube(Vec(14, sy - 4, 13), Vec(16, sy - 4, 13)):
            # North Edge
            eye = random.choice(['false'] * 9 + ['true'])
            sb(o + p, materials.get('minecraft:end_portal_frame[facing=south]'),
               {'facing': blockprops.SOUTH, 'eye': eye})
            # South Edge
            eye = random.choice(['false'] * 9 + ['true'])
            sb(o + p.trans(0, 0, 4), materials.get('minecraft:end_portal_frame[facing=south]'),
               {'facing': blockprops.NORTH, 'eye': eye})
            # West Edge
            eye = random.choice(['false'] * 9 + ['true'])
            sb(o + Vec(p.z, p.y, p.x), materials.get('minecraft:end_portal_frame[facing=south]'),
               {'facing': blockprops.EAST, 'eye': eye})
            # East Edge
            eye = random.choice(['false'] * 9 + ['true'])
            sb(o + Vec(p.z,
                       p.y,
                       p.x).trans(4,
                                  0,
                                  0),
               materials.get('minecraft:end_portal_frame[facing=south]'),
               {'facing': blockprops.WEST, 'eye': eye})

        # Entry stairs
        for p in iterate_cube(Vec(7, 4, 3), Vec(8, 4, 3)):
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            for q in iterate_cube(p.down(1), p.down(3)):
                ssb(q, materials.meta_mossystonebrick)
                ssb(Vec(q.z, q.y, q.x), materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(6, 5, 4), Vec(8, 5, 4)):
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            for q in iterate_cube(p.down(1), p.down(2)):
                ssb(q, materials.meta_mossystonebrick)
                ssb(Vec(q.z, q.y, q.x), materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(5, 6, 5), Vec(8, 6, 5)):
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            for q in iterate_cube(p.down(1), p.down(1)):
                ssb(q, materials.meta_mossystonebrick)
                ssb(Vec(q.z, q.y, q.x), materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(6, 7, 6), Vec(8, 7, 6)):
            ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairdat=True)

        # Candelabra
        for p in [
            Vec(9, sy - 2, 10), Vec(11, sy - 2, 10), Vec(10, sy - 2, 9), Vec(10, sy - 2, 11),
            Vec(10, sy - 2, 10), Vec(10, sy - 3, 10),
            Vec(9, sy - 4, 10), Vec(11, sy - 4, 10), Vec(10, sy - 4, 9), Vec(10, sy - 4, 11),
            Vec(10, sy - 4, 10),
            Vec(9, sy - 5, 10), Vec(11, sy - 5, 10), Vec(10, sy - 5, 9), Vec(10, sy - 5, 11),
        ]:
            ssb(p, materials.get('minecraft:iron_bars'))
        ssb(Vec(10, sy - 5, 10), materials.get('minecraft:netherrack'))
        ssb(Vec(10, sy - 6, 10), materials.get('minecraft:fire'))

        # Fancy iron bars
        for p in iterate_cube(Vec(5, 1, 5), Vec(5, 5, 5)):
            ssb(p, materials.get('minecraft:iron_bars'))
        for p in iterate_cube(Vec(10, 2, 1), Vec(10, sy - 3, 1)):
            ssb(p, materials.get('minecraft:iron_bars'))
            ssb(Vec(p.z, p.y, p.x), materials.get('minecraft:iron_bars'))

        # Decoration colors
        # inner color, trim color
        dmat = random.choice([
            #[materials.get('minecraft:red_wool'), materials.get('minecraft:orange_wool')],
            #[materials.get('minecraft:purple_wool'), materials.get('minecraft:black_wool')],
            [materials.get('minecraft:iron_bars'), materials.get('minecraft:iron_bars')],
            [materials.get('minecraft:iron_bars'), materials.get('minecraft:iron_bars')]
        ])

        # Wall decor
        wall = random.choice(
            [
                # Banner
                [[3, 2, 2, 2, 2, 2, 3],
                 [0, 3, 2, 2, 2, 3, 0],
                 [0, 0, 3, 2, 3, 0, 0],
                 [0, 0, 3, 2, 3, 0, 0],
                 [0, 0, 0, 3, 0, 0, 0],
                 [0, 0, 0, 3, 0, 0, 0],
                 [0, 0, 0, 3, 0, 0, 0]],
                # Banner
                [[3, 2, 2, 2, 2, 2, 3],
                    [0, 3, 2, 2, 2, 3, 0],
                    [0, 0, 3, 2, 3, 0, 0],
                    [0, 0, 3, 2, 3, 0, 0],
                    [0, 0, 0, 3, 0, 0, 0],
                    [0, 0, 0, 3, 0, 0, 0],
                    [0, 0, 0, 3, 0, 0, 0]]
            ])
        for y in range(7):
            for x in range(7):
                if wall[y][x] == 2:
                    sb(o + Vec(x + 12, y + 1, 0), dmat[0])
                    sb(o + Vec(x + 12, y + 1, 30), dmat[0])
                    sb(o + Vec(0, y + 1, x + 12), dmat[0])
                    sb(o + Vec(30, y + 1, x + 12), dmat[0])
                elif wall[y][x] == 3:
                    sb(o + Vec(x + 12, y + 1, 0), dmat[1])
                    sb(o + Vec(x + 12, y + 1, 30), dmat[1])
                    sb(o + Vec(0, y + 1, x + 12), dmat[1])
                    sb(o + Vec(30, y + 1, x + 12), dmat[1])

        # Portal
        drawExitPortal(o + Vec(14, sy - 5, 1), self.parent)

        # Treasure!
        sb(o + Vec(13, sy - 2, 2), materials.get('minecraft:chest'))
        self.parent.addchest(o + Vec(13, sy - 2, 2), loottable._maxtier)
        if cfg.double_treasure:
            sb(o + Vec(14, sy - 2, 2), materials.get('minecraft:chest'))
            self.parent.addchest(o + Vec(14, sy - 2, 2), loottable._maxtier)

        # Monsters
        sb(o + Vec(0, sy - 2, 15), materials.get('minecraft:spawner'))
        self.parent.addspawner(o + Vec(0, sy - 2, 15), tier=cfg.max_mob_tier)
        sb(o + Vec(30, sy - 2, 15), materials.get('minecraft:spawner'))
        self.parent.addspawner(o + Vec(30, sy - 2, 15), tier=cfg.max_mob_tier)


class Arena(Basic2x2):
    """Treasure room: a 2x2-tile arena with a sunken ring of stone tiers.

    The treasure chests sit at the centre between two blaze spawners, on a sandy
    floor over a deep shaft to lava. Corner spawners stand on fenced posts, and
    a balcony with stairs, wool banners and an exit portal line the walls.
    """
    _name = 'arena'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True

    def placed(self):
        rooms = Basic2x2.placed(self)
        # Narrow the hall connections a little to make room for the skeleton
        # balconies.
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        for room in rooms:
            r = self.parent.rooms[room]
            for h in range(4):
                if r.hallLength[h] > 0:
                    r.hallLength[h] = 1
            r.hallSize = [[1, sx - 1],
                          [6, sx - 6],
                          [1, sz - 1],
                          [6, sz - 6]]
        return rooms

    def render(self):
        sx = 32
        sy = 12
        sz = 32
        o = self.loc
        #pos = self.pos

        # alias for setblock
        sb = self.parent.setblock

        # symmetrical setblock. A lot of this room will be symmetrical.
        def ssb(p, mat, props=None, hide=False):
            sb(o + p, mat, props, hide)
            sb(Vec(o.x + sx - 1 - p.x, o.y + p.y, o.z + p.z), mat, props, hide)
            sb(Vec(o.x + p.x, o.y + p.y, o.z + sz - 1 - p.z), mat, props, hide)
            sb(Vec(o.x +
                   sx -
                   1 -
                   p.x, o.y +
                   p.y, o.z +
                   sz -
                   1 -
                   p.z), mat, props, hide)

        # Decoration colors
        # inner color, trim color
        dmat = random.choice([
            [materials.get('minecraft:red_wool'), materials.get('minecraft:yellow_wool')],
            [materials.get('minecraft:red_wool'), materials.get('minecraft:light_gray_wool')],
            [materials.get('minecraft:blue_wool'), materials.get('minecraft:yellow_wool')],
            [materials.get('minecraft:green_wool'), materials.get('minecraft:yellow_wool')],
            [materials.get('minecraft:green_wool'), materials.get('minecraft:black_wool')],
            [materials.get('minecraft:purple_wool'), materials.get('minecraft:yellow_wool')],
            [materials.get('minecraft:cyan_wool'), materials.get('minecraft:yellow_wool')],
            [materials.get('minecraft:light_blue_wool'), materials.get('minecraft:light_gray_wool')]
        ])

        # Basic room
        # Air space
        for p in iterate_cube(o, o + Vec(sx - 1, sy - 1, sz - 1)):
            sb(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(o, o + Vec(sx - 1, 0, sz - 1), -sy + 1):
            sb(p, materials._wall)
        # Ceiling and floor
        for p in iterate_cube(o, o + Vec(sx - 1, 0, sz - 1)):
            sb(p, materials._ceiling, hide=True)
            sb(p.down(sy - 1), materials._floor)
            sb(p.down(sy - 2), materials._floor)
            sb(p.down(sy - 3), materials._floor)
        ssb(Vec(15, 0, 15), materials.get('minecraft:glowstone'), hide=True)

        # Spawners
        ssb(Vec(1, sy - 4, 1), materials.get('minecraft:spawner'))
        ssb(Vec(1, sy - 5, 1), materials.get('minecraft:smooth_stone_slab'))
        ssb(Vec(1, sy - 6, 1), materials.get('minecraft:oak_fence'))
        for p in iterate_cube(Vec(2, sy - 4, 1), Vec(3, sy - 5, 2)):
            ssb(p, materials.get('minecraft:oak_fence'))
        for p in iterate_cube(Vec(1, sy - 4, 2), Vec(2, sy - 5, 3)):
            ssb(p, materials.get('minecraft:oak_fence'))
        self.parent.addspawner(o + Vec(1, sy - 4, 1))
        self.parent.addspawner(o + Vec(sx - 2, sy - 4, 1))
        self.parent.addspawner(o + Vec(1, sy - 4, sz - 2))
        self.parent.addspawner(o + Vec(sx - 2, sy - 4, sz - 2))

        # Wooden balcony
        for p in iterate_cube(Vec(1, 4, 1), Vec(3, 4, 9)):
            ssb(p, materials.get('minecraft:oak_planks'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(14, 4, 3)):
            ssb(p, materials.get('minecraft:oak_planks'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(2, 4, 8)):
            ssb(p, materials.get('minecraft:oak_slab'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(15, 4, 2)):
            ssb(p, materials.get('minecraft:oak_slab'))
        for p in iterate_cube(Vec(1, 3, 9), Vec(2, 3, 9)):
            ssb(p, materials.get('minecraft:oak_fence'))
        for p in iterate_cube(Vec(4, 3, 3), Vec(14, 3, 3)):
            ssb(p, materials.get('minecraft:oak_fence'))
        for p in iterate_cube(Vec(3, 3, 3), Vec(3, 3, 9)):
            ssb(p, materials.get('minecraft:oak_fence'))
        ssb(Vec(15, 4, 3), materials.get('minecraft:oak_slab'))
        ssb(Vec(15, 4, 4), materials.get('minecraft:oak_slab'))
        ssb(Vec(15, 4, 5), materials.get('minecraft:oak_slab'))

        # Stairs
        for y in range(5, sy - 3):
            p = Vec(25 - 2 * y, y, 4)
            for q in iterate_cube(p, p.trans(-1, 0, 1)):
                ssb(q, materials.get('minecraft:oak_planks'))
            for q in iterate_cube(p.trans(-2, 0, 0), p.trans(-2, 0, 1)):
                ssb(q, materials.get('minecraft:oak_slab'))

        # Banners
        for p in iterate_cube(Vec(0, 0, 15), Vec(0, sy - 5, 15)):
            ssb(p, dmat[0])
        for p in iterate_cube(Vec(0, 0, 14), Vec(0, sy - 7, 14)):
            ssb(p, dmat[1])

        # Center arena
        for p in iterate_cylinder(Vec(4, sy - 3, 4), Vec(sx - 5, sy - 3, sz - 5)):
            sb(o + p, materials.get('minecraft:smooth_stone_slab'))
        for p in iterate_cylinder(Vec(5, sy - 4, 5), Vec(sx - 6, sy - 3, sz - 6)):
            sb(o + p, materials.get('minecraft:air'))
        for p in iterate_cylinder(Vec(7, sy - 2, 7), Vec(sx - 8, sy - 2, sz - 8)):
            sb(o + p, materials.get('minecraft:smooth_stone_slab'))
        for p in iterate_cylinder(Vec(8, sy - 3, 8), Vec(sx - 9, sy - 2, sz - 9)):
            sb(o + p, materials.get('minecraft:air'))
        for p in iterate_cylinder(Vec(9, sy - 1, 9), Vec(sx - 10, sy - 1, sz - 10)):
            sb(o + p, materials.get('minecraft:smooth_stone_slab'))

        # Pit
        depth = self.parent.position.y - (self.parent.levels - 1) * \
            self.parent.room_height
        for p in iterate_cylinder(Vec(10, sy - 2, 10), Vec(sx - 11, depth, sz - 11)):
            sb(o + p, materials.get('minecraft:air'))
        for p in iterate_cube(Vec(10, depth, 10), Vec(sx - 11, depth, sz - 11)):
            sb(o + p, materials.get('minecraft:lava'))

        pn = perlin.SimplexNoise(256)
        for p in iterate_cylinder(Vec(10, sy, 10), Vec(sx - 11, sy, sz - 11)):
            n = pn.noise3(p.x / 4.0, p.y / 4.0, p.z / 4.0)
            if (n > 0):
                sb(o + p, materials.get('minecraft:sand'))
            else:
                sb(o + p, materials.get('minecraft:sandstone'))

        # Treasure and more spawners
        sb(o + Vec(15, sy - 1, 15), materials.get('minecraft:chest'))
        self.parent.addchest(o + Vec(15, sy - 1, 15), loottable._maxtier)
        sb(o + Vec(16, sy - 1, 16), materials.get('minecraft:chest'))
        if cfg.double_treasure:
            self.parent.addchest(o + Vec(16, sy - 1, 16), loottable._maxtier)
        else:
            self.parent.addchest(o + Vec(16, sy - 1, 16))
        sb(o + Vec(15, sy - 1, 16), materials.get('minecraft:spawner'))
        self.parent.addspawner(o + Vec(15, sy - 1, 16), 'blaze')
        sb(o + Vec(16, sy - 1, 15), materials.get('minecraft:spawner'))
        self.parent.addspawner(o + Vec(16, sy - 1, 15), 'blaze')

        # Portal
        drawExitPortal(o + Vec(2, sy - 7, 14), self.parent, NS=True)


class Crypt(Basic):
    """Treasure room: a burial hall, one tile wide and two long.

    Rows of small sarcophagi hold chests of bones and odd grave goods, and
    some have skeleton or wither skeleton spawners. The treasure is in a large
    sarcophagus on a dais between two statues. Includes an exit portal.
    """
    _name = 'crypt'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(1, 1, 2)
    _max_size = Vec(1, 1, 2)
    size = Vec(1, 1, 2)

    def placed(self):
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # This room contains no halls, but is connected to the South
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 1, 0, 1]
        self.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        self.parent.halls[pos.x][pos.y][pos.z] = [0, 0, 1, 0]

        # Place one room to the South
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 0, 0]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z] = [1, 1, 1, 1]
        # This room cannot connect. Make the depth < 0
        room.parent.maze[pos].depth = -1
        return rooms

    def render(self):
        sx = 16
        sy = 12
        sz = 32
        o = self.loc
        pos = self.pos

        # alias for setblock
        sb = self.parent.setblock

        # symmetrical setblock. A lot of this room will be symmetrical.
        def ssb(p, mat, props=None):
            sb(o + p, mat, props)
            sb(Vec(o.x + sx - 1 - p.x, o.y + p.y, o.z + p.z), mat, props)

        # Decoration colors
        # inner color, trim color
        dmat = random.choice([
            [materials.get('minecraft:stone_bricks'), materials.get('minecraft:stone_bricks')]
        ])

        # Basic room
        # Air space
        for p in iterate_cube(o, o + Vec(sx - 1, sy - 1, sz - 1)):
            sb(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(o, o + Vec(sx - 1, 0, sz - 1), -sy + 1):
            sb(p, materials.meta_mossycobble)
        # Ceiling and floor
        for p in iterate_cube(o, o + Vec(sx - 1, 0, sz - 1)):
            sb(p, materials._ceiling)
            sb(p.down(sy - 1), materials._floor)

        # balcony
        for p in iterate_cube(Vec(1, 4, 1), Vec(3, 4, 9)):
            ssb(p, materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(1, 4, 1), Vec(5, 4, 3)):
            ssb(p, materials.meta_mossystonebrick)
        for p in iterate_cube(Vec(1, 4, 1), Vec(2, 4, 8)):
            ssb(p, materials.get('minecraft:stone_brick_slab'))
        for p in iterate_cube(Vec(1, 4, 1), Vec(5, 4, 2)):
            ssb(p, materials.get('minecraft:stone_brick_slab'))
        for p in iterate_cube(Vec(1, 3, 9), Vec(2, 3, 9)):
            ssb(p, materials.get('minecraft:iron_bars'))
        for p in iterate_cube(Vec(4, 3, 3), Vec(5, 3, 3)):
            ssb(p, materials.get('minecraft:iron_bars'))
        for p in iterate_cube(Vec(3, 3, 3), Vec(3, 3, 9)):
            ssb(p, materials.get('minecraft:iron_bars'))
        for p in iterate_cube(Vec(4, 2, 3), Vec(6, 2, 3)):
            ssb(p, materials.get('minecraft:iron_bars'))
            ssb(p + Vec(1, -1, 0), materials.get('minecraft:iron_bars'))

        # Entry stairs
        for x in range(6):
            ssb(Vec(6, 5 + x, 1 + x), materials.meta_mossystonebrick)
            ssb(Vec(7, 5 + x, 1 + x), materials.meta_mossystonebrick)
            ssb(Vec(6, 5 + x, 2 + x), materials.meta_mossystonebrick)
            ssb(Vec(7, 5 + x, 2 + x), materials.meta_mossystonebrick)
            ssb(Vec(6, 5 + x, 3 + x), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))
            ssb(Vec(7, 5 + x, 3 + x), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))
        # Skip this is there is no door to the West
        if self.parent.halls[pos.x][pos.y][pos.z][0] == 1:
            for p in iterate_cube(Vec(6, 4, 1), Vec(7, 4, 1)):
                ssb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))

        # Rug
        for p in iterate_cube(Vec(6, 11, 9), Vec(6, 11, 25)):
            ssb(p, dmat[1])
        for p in iterate_cube(Vec(7, 11, 9), Vec(7, 11, 25)):
            ssb(p, dmat[0])
        for x in range(20):
            p = Vec(random.randint(6, 9), 11, random.randint(9, 25))
            sb(o + p, materials._floor)

        # Back wall
        wall = random.choice(
            [
                # Creeper
                [[1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
                 [0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                 [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],

                # Wings
                [[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 1, 0],
                    [0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0],
                    [0, 0, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 0, 0],
                    [0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0],
                    [0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0],
                    [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],

                # Triforce
                [[0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 2, 0, 2, 2, 0, 2, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 3, 0, 2, 2, 2, 2, 0, 3, 0, 0, 0, 0],
                    [0, 0, 0, 3, 3, 3, 0, 0, 0, 0, 3, 3, 3, 0, 0, 0],
                    [0, 0, 3, 0, 0, 0, 3, 0, 0, 3, 0, 0, 0, 3, 0, 0],
                    [0, 3, 3, 3, 0, 3, 3, 3, 3, 3, 3, 0, 3, 3, 3, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]],

                # Banners
                [[0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0, 3, 2, 2, 3, 0],
                    [0, 0, 2, 2, 0, 0, 3, 2, 2, 3, 0, 0, 2, 2, 0, 0],
                    [0, 0, 0, 0, 0, 0, 3, 2, 2, 3, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 2, 2, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]]
            ]
        )
        w = materials.get('minecraft:stone_bricks')
        for y in range(10):
            for x in range(16):
                if wall[y][x] == 1:
                    sb(o + Vec(x, y + 1, 31), w)
                elif wall[y][x] == 2:
                    sb(o + Vec(x, y + 1, 31), dmat[0])
                elif wall[y][x] == 3:
                    sb(o + Vec(x, y + 1, 31), dmat[1])

        # Loot for the small sarcophagi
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

        # Random stuff to be buried with.
        lootc = [(items.byName('minecraft:bone'), 10),
                 (items.byName('written book'), 10),
                 (items.byName('knowledge book'), 10),
                 (items.byName('minecraft:bow'), 10),
                 (items.byName('minecraft:diamond'), 5),
                 (items.byName('minecraft:gold_ingot'), 5),
                 (items.byName('minecraft:bowl'), 10),
                 (items.byName('minecraft:feather'), 10),
                 (items.byName('minecraft:golden_apple'), 5),
                 (items.byName('minecraft:clock'), 10),
                 (items.byName('minecraft:compass'), 10),
                 (items.byName('minecraft:gold_nugget'), 10),
                 (items.byName('minecraft:ender_pearl'), 1),
                 (items.byName('minecraft:blaze_rod'), 1),
                 (items.byName('minecraft:ghast_tear'), 1),
                 (items.byName('minecraft:glass_bottle'), 10),
                 (items.byName('minecraft:blaze_powder'), 1),
                 (items.byName('minecraft:magma_cream'), 1),
                 (items.byName('minecraft:experience_bottle'), 5),
                 (items.byName('minecraft:ender_eye'), 1)]

        # Chance of random head
        loothead = [(items.byName('minecraft:bone'), 100),
                    (items.byName('minecraft:skeleton_skull'), 10),
                    (items.byName('minecraft:wither_skeleton_skull'), 1),
                    (items.byName('minecraft:zombie_head'), 1),
                    (items.byName('minecraft:player_head'), 1),
                    (items.byName('minecraft:creeper_head'), 1)]

        # Small sarcophagi
        for zoff in range(0, 24, 6):
            ssb(Vec(2, 10, 1 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(1, 10, 2 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(3, 10, 2 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(1, 10, 3 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(3, 10, 3 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(1, 10, 4 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(3, 10, 4 + zoff), materials.get('minecraft:sandstone'))
            ssb(Vec(2, 10, 5 + zoff), materials.get('minecraft:sandstone'))

            ssb(Vec(1, 10, 1 + zoff), materials.get('minecraft:sandstone_slab'))
            ssb(Vec(3, 10, 1 + zoff), materials.get('minecraft:sandstone_slab'))
            ssb(Vec(1, 10, 5 + zoff), materials.get('minecraft:sandstone_slab'))
            ssb(Vec(3, 10, 5 + zoff), materials.get('minecraft:sandstone_slab'))

            ssb(Vec(2, 10, 2 + zoff), materials.get('minecraft:chest'), {'facing': blockprops.WEST})
            i = weighted_choice(lootc)
            loota[7].id = i.id
            loota[7].flag = i.flag
            i = weighted_choice(loothead)
            loota[4].id = i.id
            tomb_name = 'Here lies ' + self.parent.namegen.genname()
            self.parent.addchest(
                o + Vec(2, 10, 2 + zoff), 0, loot=loota, name=tomb_name)
            i = weighted_choice(lootc)
            loota[7].id = i.id
            loota[7].flag = i.flag
            i = weighted_choice(loothead)
            loota[4].id = i.id
            tomb_name = 'Here lies ' + self.parent.namegen.genname()
            self.parent.addchest(
                o + Vec(13, 10, 2 + zoff), 0, loot=loota, name=tomb_name)
            ssb(Vec(2, 10, 3 + zoff), materials.get('minecraft:chest'), {'facing': blockprops.WEST})
            i = weighted_choice(lootc)
            lootb[7].id = i.id
            lootb[7].flag = i.flag
            self.parent.addchest(o + Vec(2, 10, 3 + zoff), 0, loot=lootb)
            i = weighted_choice(lootc)
            lootb[7].id = i.id
            lootb[7].flag = i.flag
            self.parent.addchest(o + Vec(13, 10, 3 + zoff), 0, loot=lootb)

            ssb(Vec(2, 9, 2 + zoff), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))
            ssb(Vec(2, 9, 3 + zoff), materials.get('minecraft:stone_brick_slab'))
            ssb(Vec(2, 9, 4 + zoff), materials.meta_mossystonebrick)

        # Spawners
        for p in [Vec(2, 10, 4), Vec(2, 10, 4 + 6), Vec(2, 10, 4 + 12), Vec(2, 10, 4 + 18),
                  Vec(13, 10, 4), Vec(13, 10, 4 + 6), Vec(13, 10, 4 + 12), Vec(13, 10, 4 + 18)]:
            if random.randint(1, 100) >= 33:
                continue
            self.parent.addspawner(o + p, random.choice(['skeleton',
                                                         'wither_skeleton']))
            self.parent.setblock(o + p, materials.get('minecraft:spawner'))

        # Dais
        for p in iterate_cube(o.trans(1, 10, 25), o.trans(14, 10, 25)):
            sb(p, materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.SOUTH))
            sb(p + Vec(0, -1, 1), materials.get('minecraft:stone_brick_slab'))
        for p in iterate_cube(o.trans(1, 9, 27), o.trans(14, 9, 30)):
            sb(p, materials.meta_mossystonebrick)

        # Large Sarcophagus
        for p in iterate_cube(o.trans(5, 8, 28), o.trans(10, 8, 30)):
            sb(p, materials.get('minecraft:sandstone'))
        ssb(Vec(5, 8, 28), materials.get('minecraft:sandstone_slab'))
        ssb(Vec(5, 8, 30), materials.get('minecraft:sandstone_slab'))
        sb(o + Vec(6, 7, 29), materials.get('minecraft:stone_bricks'))
        sb(o + Vec(7, 7, 29), materials.get('minecraft:stone_brick_slab'))
        sb(o + Vec(8, 7, 29), materials.get('minecraft:stone_brick_slab'))
        sb(o + Vec(9, 7, 29), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.EAST))

        # Chest. Maxtier plus a level zero.
        tomb_name = self.parent.owner
        sb(o + Vec(7, 8, 29), materials.get('minecraft:chest'), {'facing': blockprops.NORTH})
        self.parent.addchest(
            o + Vec(7, 8, 29), loottable._maxtier, name=tomb_name)
        sb(o + Vec(8, 8, 29), materials.get('minecraft:chest'), {'facing': blockprops.NORTH})
        if cfg.double_treasure:
            self.parent.addchest(o + Vec(8, 8, 29), loottable._maxtier)
        else:
            self.parent.addchest(o + Vec(8, 8, 29), 0)

        # Statues
        # Legs/body
        for p in iterate_cube(Vec(1, 8, 29), Vec(1, 4, 29)):
            ssb(p, materials.get('minecraft:stone_bricks'))
            ssb(p + Vec(1, 0, 1), materials.get('minecraft:stone_bricks'))
        # Sword
        ssb(Vec(2, 8, 29), materials.get('minecraft:glass_pane'))
        ssb(Vec(2, 7, 29), materials.get('minecraft:glass_pane'))
        ssb(Vec(2, 6, 29), materials.get('minecraft:glass_pane'))
        ssb(Vec(2, 5, 29), materials.get('minecraft:oak_fence'))
        # Arms
        ssb(Vec(1, 5, 28), materials.get('minecraft:stone_bricks'))
        ssb(Vec(1, 4, 28), materials.get('minecraft:stone_brick_slab'))
        ssb(Vec(3, 5, 30), materials.get('minecraft:stone_bricks'))
        ssb(Vec(3, 4, 30), materials.get('minecraft:stone_brick_slab'))
        # Head
        ssb(Vec(2, 3, 29), materials.get('minecraft:stone_bricks'))
        # Feet
        sb(o + Vec(1, 8, 28), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.SOUTH))
        sb(o + Vec(3, 8, 30), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.WEST))
        sb(o + Vec(14, 8, 28), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.SOUTH))
        sb(o + Vec(12, 8, 30), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.EAST))
        # Hands
        sb(o + Vec(2, 5, 28), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.WEST))
        sb(o + Vec(3, 5, 29), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.SOUTH))
        sb(o + Vec(13, 5, 28), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.EAST))
        sb(o + Vec(12, 5, 29), materials.get('minecraft:stone_brick_stairs[facing=east]'), blockprops.stairs(blockprops.SOUTH))
        # Eyes
        ssb(Vec(2, 3, 28), materials.get('minecraft:stone_button[face=ceiling]'),
            {'face': 'wall', 'facing': blockprops.NORTH})
        sb(o + Vec(3, 3, 29), materials.get('minecraft:stone_button[face=ceiling]'),
           {'face': 'wall', 'facing': blockprops.EAST})
        sb(o + Vec(12, 3, 29), materials.get('minecraft:stone_button[face=ceiling]'),
           {'face': 'wall', 'facing': blockprops.WEST})
        # Torches
        ssb(Vec(1, 5, 30), materials.get('minecraft:torch'))

        # Portal
        drawExitPortal(o + Vec(6, 7, 1), self.parent)

        # Webs
        for p in iterate_cube(o.trans(5, 1, 5), o.trans(10, 1, 30)):
            if random.random() < 0.07:
                for q in iterate_cube(p, p.down(random.randint(0, 2))):
                    sb(q, materials.get('minecraft:cobweb'))

        # Vines
        for p in iterate_cube(o + Vec(1, 1, 1), o + Vec(14, 9, 30)):
            if random.randint(1, 100) <= 20:
                self.parent.vines(p, grow=True)

        # Cobwebs
        webs = {}
        for p in iterate_cube(o.down(1), o.trans(15, 4, 31)):
            count = 0
            perc = 90 - (p.y - self.loc.down(1).y) * (70 // 3)
            if (p not in self.parent.blocks or
                    self.parent.blocks[p].material != materials.get('minecraft:air')):
                continue
            for q in (Vec(1, 0, 0), Vec(-1, 0, 0),
                      Vec(0, 1, 0), Vec(0, -1, 0),
                      Vec(0, 0, 1), Vec(0, 0, -1)):
                if (p + q in self.parent.blocks and
                        self.parent.blocks[p + q].material != materials.get('minecraft:air') and
                        random.randint(1, 100) <= perc):
                    count += 1
            if count >= 3:
                webs[p] = True
        for p, q in list(webs.items()):
            self.parent.setblock(p, materials.get('minecraft:cobweb'))


class IllagerLibrary(Basic):
    """Treasure room: an illager-guarded library, one tile wide and two long.

    Bookshelves with ladders line the walls under a wooden balcony. An evoker
    waits in the middle, and two vindicator spawners flank the treasure chests
    at the far end. Includes an exit portal.
    """
    _name = 'illagerlibrary'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(1, 1, 2)
    _max_size = Vec(1, 1, 2)
    size = Vec(1, 1, 2)

    def placed(self):
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # This room contains no halls, but is connected to the South
        # North, East, South, West
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 1, 0, 1]
        self.hallSize = [[6, sx - 6],
                         [7, sx - 6],
                         [6, sz - 6],
                         [7, sz - 6]]
        self.parent.halls[pos.x][pos.y][pos.z] = [0, 0, 1, 0]

        # Place one room to the South
        # This room has no halls, and is connected to the North
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 0, 0]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z] = [1, 1, 1, 1]
        # This room cannot connect. Make the depth < 0
        room.parent.maze[pos].depth = -1
        return rooms

    def render(self):
        sx = 16
        sy = 12
        sz = 32
        o = self.loc
        pos = self.pos

        # alias for setblock
        sb = self.parent.setblock

        # symmetrical setblock. A lot of this room will be symmetrical.
        def ssb(p, mat, props=None):
            sb(o + p, mat, props)
            sb(Vec(o.x + sx - 1 - p.x, o.y + p.y, o.z + p.z), mat, props)

        # Decoration colors
        # rug color 1 (inner),
        # rug color 2 (outer),
        dmat = random.choice([
            [
                materials.get('minecraft:red_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:red_carpet'),
                materials.get('minecraft:light_gray_carpet'),
            ],
            [
                materials.get('minecraft:blue_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:green_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:green_carpet'),
                materials.get('minecraft:black_carpet'),
            ],
            [
                materials.get('minecraft:purple_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:cyan_carpet'),
                materials.get('minecraft:yellow_carpet'),
            ],
            [
                materials.get('minecraft:light_blue_carpet'),
                materials.get('minecraft:light_gray_carpet'),
            ]
        ])

        # Basic room
        # Air space
        for p in iterate_cube(o, o + Vec(sx - 1, sy - 1, sz - 1)):
            sb(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(o, o + Vec(sx - 1, 0, sz - 1), -sy + 1):
            sb(p, materials._wall)
        # Ceiling and floor
        for p in iterate_cube(o, o + Vec(sx - 1, 0, sz - 1)):
            sb(p, materials._ceiling)
            sb(p.down(sy - 1), materials._floor)

        # Wooden balcony
        for p in iterate_four_walls(Vec(3, 4, 3), Vec(12, 4, 28), 0):
            sb(o + p, materials.get('minecraft:oak_planks'))
        for p in iterate_four_walls(Vec(1, 4, 1), Vec(14, 4, 30), 0):
            sb(o + p, materials.get('minecraft:oak_slab'))
        for p in iterate_four_walls(Vec(2, 4, 2), Vec(13, 4, 29), 0):
            sb(o + p, materials.get('minecraft:oak_slab'))
        for p in iterate_four_walls(Vec(3, 3, 3), Vec(12, 3, 28), 0):
            sb(o + p, materials.get('minecraft:oak_fence'))

        # Entry stairs
        for x in range(6):
            ssb(Vec(7, 5 + x, 1 + x), materials.meta_mossycobble)
            ssb(Vec(7, 5 + x, 2 + x), materials.meta_mossycobble)
            ssb(Vec(7, 5 + x, 3 + x), materials.get('minecraft:cobblestone_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))
        for p in iterate_four_walls(Vec(7, 4, 1), Vec(8, 4, 4), 3):
            sb(o + p, materials.get('minecraft:air'))
        # Extra stairs if there is a door to the North
        if self.parent.halls[pos.x][pos.y][pos.z][0] == 1:
            for p in iterate_cube(Vec(6, 4, 1), Vec(7, 4, 1)):
                ssb(p, materials.get('minecraft:cobblestone_stairs[facing=east]'), blockprops.stairs(blockprops.NORTH))

        # Book Cases
        # Cases along walls
        for i in range(8):
            j = i * 4
            for p in iterate_cube(Vec(1, 1, 1 + j), Vec(1, 10, 3 + j)):
                ssb(p, materials.get('minecraft:bookshelf'))
        # 50% of the cases along the walls have extensions
        locations = set(
        )
        for i in range(8):
            for j in range(2):
                locations.add(Vec(2+j*8, 8, 2+i*4))
        for i in range(len(locations)//2):
            j = random.choice(list(locations))
            locations.remove(j)
            for p in iterate_cube(j, j+Vec(3, 2, 0)):
                sb(o+p, materials.get('minecraft:bookshelf'))

        # Ladders
        for i in range(1, 8, 2):
            j = i * 4
            for p in iterate_cube(Vec(1, 1, j), Vec(1, 10, j)):
                sb(o + p, materials.get('minecraft:ladder'), {'facing': blockprops.EAST})
                sb(o + p.e(13), materials.get('minecraft:ladder'), {'facing': blockprops.WEST})

        # Rugs
        for p in iterate_cube(Vec(6, 10, 10), Vec(9, 10, 17)):
            sb(o + p, dmat[0])
            sb(o + p.s(9), dmat[0])
        for p in iterate_cube(Vec(7, 10, 11), Vec(8, 10, 16)):
            sb(o + p, dmat[1])
            sb(o + p.s(9), dmat[1])
        for x in range(20):
            p = Vec(random.randint(6, 9), 10, random.randint(9, 29))
            sb(o + p, materials.get('minecraft:air'))
            sb(o + p.down(1), materials._floor)

        # Spawners
        for p in [Vec(6, 10, 30), Vec(9, 10, 30)]:
            self.parent.addspawner(o + p, 'vindicator')
            self.parent.setblock(o + p, materials.get('minecraft:spawner'))

        # Evoker
        tags = get_entity_mob_tags(
            'evoker',
            Pos=o+Vec(7, 10, 20),
            PersistenceRequired=1,
            CanPickUpLoot=1
        )
        self.parent.addentity(tags)

        # Chest. Maxtier plus a level zero.
        sb(o + Vec(7, 10, 30), materials.get('minecraft:chest'))
        self.parent.addchest(o + Vec(7, 10, 30), loottable._maxtier)
        sb(o + Vec(8, 10, 30), materials.get('minecraft:chest'))
        if cfg.double_treasure:
            self.parent.addchest(o + Vec(8, 10, 30), loottable._maxtier)
        else:
            self.parent.addchest(o + Vec(8, 10, 30), 0)

        # Portal
        drawExitPortal(o + Vec(6, 7, 1), self.parent)

        # Cobwebs
        webs = {}
        for p in iterate_cube(o.down(1), o.trans(15, 4, 31)):
            count = 0
            perc = 90 - (p.y - self.loc.down(1).y) * (70 // 3)
            if (p not in self.parent.blocks or
                    self.parent.blocks[p].material != materials.get('minecraft:air')):
                continue
            for q in (Vec(1, 0, 0), Vec(-1, 0, 0),
                      Vec(0, 1, 0), Vec(0, -1, 0),
                      Vec(0, 0, 1), Vec(0, 0, -1)):
                if (p + q in self.parent.blocks and
                        self.parent.blocks[p + q].material != materials.get('minecraft:air') and
                        random.randint(1, 100) <= perc):
                    count += 1
            if count >= 3:
                webs[p] = True
        for p, q in list(webs.items()):
            self.parent.setblock(p, materials.get('minecraft:cobweb'))

        # A little light
        sb(o+Vec(1, 5, 6), materials.get('minecraft:sea_lantern'))
        sb(o+Vec(1, 5, 14), materials.get('minecraft:sea_lantern'))
        sb(o+Vec(14, 5, 6), materials.get('minecraft:sea_lantern'))
        sb(o+Vec(14, 5, 14), materials.get('minecraft:sea_lantern'))


class DiamondCavern(Blank):
    """A 2x2-tile silverfish cave veined with diamond and emerald ore.

    It holds the Rabbit of Caerbannog and a dead prospector's chest with a
    note; an item to deal with the rabbit is hidden elsewhere in the dungeon.
    It is a treasure room type but has no top-tier chest or exit portal. Not
    enabled in the shipped configs.
    """
    _name = 'diamondcavern'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(2, 1, 2)
    _max_size = Vec(2, 1, 2)
    size = Vec(2, 1, 2)

    def placed(self):
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # Fix our halls so they only show N and W sides
        # West, South, East, North
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 0, 0, 1]
        self.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        self.parent.halls[pos.x][pos.y][pos.z][1] = 1
        self.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # place three more blank rooms to hold the hallways
        # This is the Southern room
        pos = self.pos + Vec(1, 0, 0)
        room = new('cblank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [1, 1, 0, 0]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1

        # Eastern room.
        pos = self.pos + Vec(0, 0, 1)
        room = new('cblank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 1, 1]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # South East room.
        pos = self.pos + Vec(1, 0, 1)
        room = new('cblank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 1, 1, 0]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1

        self.sx = self.size.x * self.parent.room_size
        self.sz = self.size.z * self.parent.room_size
        self.sy = self.size.y * self.parent.room_height

        return rooms

    def placeCavernHalls(self, cave):
        ''' Used when rendering to set exit zones for the cave factory'''
        # NE room
        room_ne = self.parent.rooms[self.pos + Vec(0, 0, 1)]
        # SE room
        room_se = self.parent.rooms[self.pos + Vec(1, 0, 1)]
        # SW room
        room_sw = self.parent.rooms[self.pos + Vec(1, 0, 0)]

        # We want to remember all of the entry blocks for future use
        self.entrances = set()

        # North side
        if (self.halls[0].size > 0):
            cave.add_exit(
                (
                    0,
                    self.halls[0].offset
                ),
                (
                    0,
                    self.halls[0].offset + self.halls[0].size
                )
            )
            # Note entrance
            for p in range(self.halls[0].size):
                self.entrances.add(
                    (
                        self.halls[0].offset+p,
                        0
                    )
                )
        if (room_sw.halls[0].size > 0):
            cave.add_exit(
                (
                    0,
                    16 + room_sw.halls[0].offset
                ),
                (
                    0,
                    16 + room_sw.halls[0].offset + room_sw.halls[0].size
                )
            )
            # Note entrance
            for p in range(room_sw.halls[0].size):
                self.entrances.add(
                    (
                        16 + room_sw.halls[0].offset + p,
                        0
                    )
                )
        # East side
        if (room_se.halls[1].size > 0):
            cave.add_exit(
                (
                    16 + room_se.halls[1].offset,
                    self.sz - 1
                ),
                (
                    16 + room_se.halls[1].offset + room_se.halls[1].size,
                    self.sz - 1
                )
            )
            # Note entrance
            for p in range(room_se.halls[1].size):
                self.entrances.add(
                    (
                        self.sz - 1,
                        16 + room_se.halls[1].offset + p
                    )
                )
        if (room_sw.halls[1].size > 0):
            cave.add_exit(
                (
                    room_sw.halls[1].offset,
                    self.sz - 1
                ),
                (
                    room_sw.halls[1].offset + room_sw.halls[1].size,
                    self.sz - 1
                )
            )
            # Note entrance
            for p in range(room_sw.halls[1].size):
                self.entrances.add(
                    (
                        self.sz - 1,
                        room_sw.halls[1].offset + p
                    )
                )
        # South side
        if (room_ne.halls[2].size > 0):
            cave.add_exit(
                (
                    self.sx - 1,
                    room_ne.halls[2].offset
                ),
                (
                    self.sx - 1,
                    room_ne.halls[2].offset + room_ne.halls[2].size
                )
            )
            # Note entrance
            for p in range(room_ne.halls[2].size):
                self.entrances.add(
                    (
                        room_ne.halls[2].offset + p,
                        self.sx - 1
                    )
                )
        if (room_se.halls[2].size > 0):
            cave.add_exit(
                (
                    self.sx - 1,
                    16 + room_se.halls[2].offset
                ),
                (
                    self.sx - 1,
                    16 + room_se.halls[2].offset + room_se.halls[2].size
                )
            )
            # Note entrance
            for p in range(room_se.halls[2].size):
                self.entrances.add(
                    (
                        16 + room_se.halls[2].offset + p,
                        self.sx-1
                    )
                )
        # West side
        if (self.halls[3].size > 0):
            cave.add_exit(
                (
                    self.halls[3].offset,
                    0
                ),
                (
                    self.halls[3].offset + self.halls[3].size,
                    0
                )
            )
            # Note entrance
            for p in range(self.halls[3].size):
                self.entrances.add(
                    (
                        0,
                        self.halls[3].offset + p
                    )
                )
        if (room_ne.halls[3].size > 0):
            cave.add_exit(
                (
                    16 + room_ne.halls[3].offset,
                    0
                ),
                (
                    16 + room_ne.halls[3].offset + room_ne.halls[3].size,
                    0
                )
            )
            # Note entrance
            for p in range(room_ne.halls[3].size):
                self.entrances.add(
                    (
                        0,
                        16 + room_ne.halls[3].offset + p
                    )
                )

    def render(self):
        sx = 32
        sy = 12
        sz = 32
        cave = cave_factory.new(sx, sz)

        # Layer in the halls
        self.placeCavernHalls(cave)

        # Generate the cave
        cave.gen_map(mode='room')

        # setblock alias
        def sb(
            pos,
            mat,
            props=None,
            hide=False,
            lock=False,
            soft=False,
            blank=False
        ):
            self.parent.setblock(
                self.loc + pos,
                mat,
                props=props,
                hide=hide,
                lock=lock,
                soft=soft,
                blank=blank
            )

        # Air space, Floor, and Ceiling
        for p in cave.iterate_map(cave_factory.FLOOR):
            q = Vec(p[0], 0, p[1])
            sb(q, materials.get('minecraft:infested_stone'), hide=True)
            for i in range(sy-2):
                sb(q.down(i+1), materials.get('minecraft:air'))
            sb(q.down(sy-1), materials.get('minecraft:infested_stone'))
        # Walls
        for p in cave.iterate_walls():
            q = Vec(p[0], 0, p[1])
            for i in range(sy):
                sb(q.down(i), materials.get('minecraft:infested_stone'))

        # Slope walls
        cave.grow_map()
        for p in cave.iterate_map(cave_factory.WALL):
            q = Vec(p[0], 0, p[1])
            sb(q.down(1), materials.get('minecraft:infested_stone'))
            sb(q.down(sy-3), materials.get('minecraft:infested_stone'))
        cave.grow_map()
        cave.grow_map()
        for p in cave.iterate_map(cave_factory.WALL):
            q = Vec(p[0], 0, p[1])
            sb(q.down(sy-2), materials.get('minecraft:infested_stone'))

        # Draw slopes down from any entrances
        for y in range(sy):
            for p in self.entrances:
                p1 = Vec(p[0]-y, y+4, p[1]-y)
                p2 = Vec(p[0]+y, y+4, p[1]+y)
                for q in iterate_disc(p1, p2):
                    sb(q, materials.get('minecraft:infested_stone'))

        # Create diamond and emerald veins
        pn = perlin.SimplexNoise(256)
        for p in iterate_cube(Vec(0, 0, 0), Vec(sx, sy, sz)):
            if self.parent.getblock(self.loc + p) is materials.get('minecraft:infested_stone'):
                n = pn.noise3(p.x / 4.0, p.y / 4.0, p.z / 4.0)
                if n < -0.87:
                    sb(p, materials.get('minecraft:emerald_ore'))
                elif n> 0.87:
                    sb(p, materials.get('minecraft:diamond_ore'))

        # Find the floor area
        floor = set()
        for p in iterate_cube(Vec(0, sy-2, 0), Vec(sx, sy-2, sz)):
            if self.parent.getblock(self.loc + p) is materials.get('minecraft:air'):
                floor.add(p)

        # Rabbit of Caerbannog
        p = random.choice(list(floor))
        floor.discard(p)
        self.parent.addentity(
            get_entity_mob_tags(
                'rabbit',
                Pos=self.loc + p,
                RabbitType=99,
                PersistenceRequired=1,
                CustomName='Rabbit of Caerbannog',
                CustomNameVisible=True
            )
        )

        # We'll need this
        tag = self.parent.inventory.buildFrameItemTag(
            'magic_holy hand grenade of antioch'
        )
        self.parent.addplaceditem(
            tag,
            max_lev=0
        )

        # A dead prospector
        supply_items = [
            (items.byName('minecraft:charcoal'), .8, 10),
            (items.byName('minecraft:coal'), .8, 10),
            (items.byName('minecraft:stick'), .8, 20),
            (items.byName('minecraft:iron_ore'), .3, 5),
            (items.byName('minecraft:gold_ore'), .1, 1),
            (items.byName('minecraft:iron_pickaxe'), .3, 1),
            (items.byName('minecraft:stone_pickaxe'), 1.0, 1),
        ]
        supplyloot = []
        for s in supply_items:
            if (random.random() < s[1]):
                amount = random.randint(1, min(s[2], s[0].maxstack))
                supplyloot.append(
                    loottable.Loot(len(supplyloot), amount, s[0].id,
                                   flag=s[0].flag))
        p = random.choice(list(floor))
        floor.discard(p)
        sb(p, materials.get('minecraft:chest'))
        self.parent.addchest(self.loc + p, loot=supplyloot)

        words="I've found the mother lode. I cannot believe my luck! I will be a very rich man when I return to Castle Aaaaarrrrrrggghhh...."
        note = mctags.item(items.byName("written book").id, components={
            'written_book_content': mctags.written_book(
                "A blood-stained page", "Unknown", [words])})
        self.parent.addchestitem_tag(self.loc + p, note)


class DeepOnes(Basic):
    """A flooded prismarine chamber, one tile wide and two long.

    The entrance end is a dry platform with a pool and a glass wall looking into
    the water-filled rest of the room. It is a treasure room type with an exit
    portal but no chests or spawners. Not enabled in the shipped configs.
    """
    _name = 'deepones'
    _is_entrance = False
    _is_stairwell = False
    _is_treasureroom = True
    _min_size = Vec(1, 1, 2)
    _max_size = Vec(1, 1, 2)
    size = Vec(1, 1, 2)

    def placed(self):
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # This room contains no halls, but is connected to the South
        # North, East, South, West
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 1, 0, 1]
        self.hallSize = [[6, sx - 6],
                         [7, sx - 6],
                         [6, sz - 6],
                         [7, sz - 6]]
        self.parent.halls[pos.x][pos.y][pos.z] = [0, 0, 1, 0]

        # Place one room to the South
        # This room has no halls, and is connected to the North
        pos = self.pos + Vec(0, 0, 1)
        room = new('blank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 0, 0]
        room.hallSize = [[6, sx - 6],
                         [6, sx - 6],
                         [6, sz - 6],
                         [6, sz - 6]]
        room.parent.halls[pos.x][pos.y][pos.z] = [1, 1, 1, 1]
        # This room cannot connect. Make the depth < 0
        room.parent.maze[pos].depth = -1
        return rooms

    def render(self):
        sx = 16
        sy = 12
        sz = 32
        o = self.loc
        pos = self.pos

        # alias for setblock
        sb = self.parent.setblock

        # symmetrical setblock. A lot of this room will be symmetrical.
        def ssb(p, mat, props=None):
            sb(o + p, mat, props)
            sb(Vec(o.x + sx - 1 - p.x, o.y + p.y, o.z + p.z), mat, props)

        # Basic room
        # Water space
        for p in iterate_cube(o, o + Vec(sx - 1, sy - 1, sz - 1)):
            sb(p, materials.get('minecraft:water'))
        # Air space
        for p in iterate_cube(o, o + Vec(sx - 1, sy - 8, sz - 22)):
            sb(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(o, o + Vec(sx - 1, 0, sz - 1), -sy + 1):
            sb(p, materials.meta_decoratedprismarine)
        # Ceiling and floor
        for p in iterate_cube(o, o + Vec(sx - 1, 0, sz - 1)):
            sb(p, materials.meta_decoratedprismarine)
            sb(p.down(sy - 1), materials.meta_decoratedprismarine)
            if random.randint(1, 100) <= 3:
                sb(p.down(sy - 1), materials.get('minecraft:sea_lantern'))

        # Platform
        for x in iterate_cube(Vec(0, 4, 0), Vec(16, 4, 10)):
            sb(o+x, materials.get('minecraft:prismarine_bricks'))

        # Columns
        for x in iterate_cube(Vec(1, 1, 1), Vec(1, 3, 1)):
            for z in (0, 2, 4, 6, 8):
                sb(o+x+Vec( 0, 0, z), materials.get('minecraft:mossy_cobblestone_wall[up=false]'))
                sb(o+x+Vec(13, 0, z), materials.get('minecraft:mossy_cobblestone_wall[up=false]'))

        # Pool
        for x in iterate_disc(Vec(5, 4, 3), Vec(10, 4, 7)):
            sb(o+x.n(1), materials.get('minecraft:dark_prismarine'))
            sb(o+x.s(1), materials.get('minecraft:dark_prismarine'))
            sb(o+x.e(1), materials.get('minecraft:dark_prismarine'))
            sb(o+x.w(1), materials.get('minecraft:dark_prismarine'))
        for x in iterate_disc(Vec(5, 4, 3), Vec(10, 4, 7)):
            sb(o+x, materials.get('minecraft:water'))

        # Glass
        for x in iterate_cube(Vec(1, 1, 10), Vec(14, 3, 10)):
            sb(o+x, materials.get('minecraft:glass'))

        # Portal
        drawExitPortal(o + Vec(6, 7, 1), self.parent)

        # A little light
        sb(o+Vec(1, 4, 1), materials.get('minecraft:sea_lantern'))
        sb(o+Vec(14, 4, 1), materials.get('minecraft:sea_lantern'))
        sb(o+Vec(1, 4, 9), materials.get('minecraft:sea_lantern'))
        sb(o+Vec(14, 4, 9), materials.get('minecraft:sea_lantern'))


class SandstoneCavern(Blank):
    """A one-tile, irregularly shaped cave with sandstone walls and ceiling.

    The floor is sand. Room features are not placed in caverns.
    """
    _name = 'sandstonecavern'
    _walls = materials.get('minecraft:sandstone')
    _floor = materials._floor
    _subfloor = materials._subfloor
    _floortype = 'sand'

    def setData(self):
        # size of the room
        self.sx = self.size.x * self.parent.room_size
        self.sz = self.size.z * self.parent.room_size
        self.sy = self.size.y * self.parent.room_height

        self.c1 = self.loc + Vec(0, self.sy - 2, 0)
        self.c3 = self.c1 + Vec(self.sx - 1, 0, self.sz - 1)

        self.hallLength = [1, 1, 1, 1]
        self.hallSize = [[2, self.sx - 2],
                         [2, self.sx - 2],
                         [2, self.sz - 2],
                         [2, self.sz - 2]]

        self.canvas = (
            Vec(0, self.sy - 2, 0),
            Vec(self.sx - 1, self.sy - 2, 0),
            Vec(self.sx - 1, self.sy - 2, self.sz - 1),
            Vec(0, self.sy - 2, self.sz - 1))
        self.features.append(features.new('blank', self))
        if self._floortype != '':
            self.floors.append(floors.new(self._floortype, self))

    def placeCavernHalls(self, cave):
        # West side
        if (self.halls[0].size > 0):
            cave.add_exit((0, self.halls[0].offset),
                          (0, self.halls[0].offset + self.halls[0].size))
        # South side
        if (self.halls[1].size > 0):
            cave.add_exit(
                (self.halls[1].offset,
                 self.sz -
                 1),
                (self.halls[1].offset +
                 self.halls[1].size,
                    self.sz -
                    1))
        # East side
        if (self.halls[2].size > 0):
            cave.add_exit(
                (self.sx -
                 1,
                 self.halls[2].offset),
                (self.sx -
                 1,
                 self.halls[2].offset +
                    self.halls[2].size))
        # North side
        if (self.halls[3].size > 0):
            cave.add_exit((self.halls[3].offset, 0),
                          (self.halls[3].offset + self.halls[3].size, 0))

    def render(self):
        height = self.size.y * self.parent.room_height - 2
        cave = cave_factory.new(self.sx, self.sz)

        # Layer in the halls
        self.placeCavernHalls(cave)

        cave.gen_map()
        # Air space, Floor, and Ceiling
        for p in cave.iterate_map(cave_factory.FLOOR):
            self.parent.setblock(self.c1 + Vec(p[0], -3, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(self.c1 + Vec(p[0], -2, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(self.c1 + Vec(p[0], -1, p[1]), materials.get('minecraft:air'))
            self.parent.setblock(self.c1 + Vec(p[0], 0, p[1]), self._floor)
            self.parent.setblock(self.c1 + Vec(p[0], -height, p[1]),
                                 self._walls, None, True)
        # Walls
        for p in cave.iterate_walls():
            self.parent.setblock(self.c1 + Vec(p[0], -4, p[1]), self._walls,
                                 None, True)
            self.parent.setblock(self.c1 + Vec(p[0], -3, p[1]), self._walls)
            self.parent.setblock(self.c1 + Vec(p[0], -2, p[1]), self._walls)
            self.parent.setblock(self.c1 + Vec(p[0], -1, p[1]), self._walls)
        cave.grow_map()
        for p in cave.iterate_walls():
            self.parent.setblock(self.c1 + Vec(p[0], -3, p[1]), self._walls,
                                 None, True)
        # Subfloor
        sf1 = self.loc.trans(0,
                             self.size.y * self.parent.room_height - 1,
                             0)
        sf2 = sf1.trans(self.size.x * self.parent.room_size - 1,
                        0,
                        self.size.z * self.parent.room_size - 1)
        for x in iterate_plane(sf1, sf2):
            self.parent.setblock(x, self._subfloor)


class SandstoneCavernLarge(SandstoneCavern):
    """Like SandstoneCavern, but covers 2x2 tiles.

    Each of the eight tiles next to it has a 30% chance of becoming a connected
    small SandstoneCavern.
    """
    _name = 'sandstonecavernlarge'
    _min_size = Vec(2, 1, 2)
    _max_size = Vec(2, 1, 2)
    size = Vec(2, 1, 2)
    _spread_chance = .30
    _small_cavern = 'sandstonecavern'

    def placed(self):
        rooms = []
        sx = self.parent.room_size
        sz = self.parent.room_size
        #sy = self.parent.room_height
        # Fix our halls so they only show N and W sides
        # West, South, East, North
        pos = self.pos
        rooms.append(pos)
        self.hallLength = [1, 0, 0, 1]
        self.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        self.parent.halls[pos.x][pos.y][pos.z][1] = 1
        self.parent.halls[pos.x][pos.y][pos.z][2] = 1
        # place three more blank rooms to hold the hallways
        # This is the Southern room
        pos = self.pos + Vec(1, 0, 0)
        room = new('cblank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [1, 1, 0, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][2] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1

        # Eastern room.
        pos = self.pos + Vec(0, 0, 1)
        room = new('cblank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 0, 1, 1]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][1] = 1
        # South East room.
        pos = self.pos + Vec(1, 0, 1)
        room = new('cblank', self.parent, pos)
        rooms.extend(self.parent.setroom(pos, room))
        room.hallLength = [0, 1, 1, 0]
        room.hallSize = [[2, sx - 2],
                         [2, sx - 2],
                         [2, sz - 2],
                         [2, sz - 2]]
        room.parent.halls[pos.x][pos.y][pos.z][0] = 1
        room.parent.halls[pos.x][pos.y][pos.z][3] = 1
        # There's a chance large caverns will spawn adjacent small cavern
        # rooms.
        h = self.parent.halls
        s = self.pos
        for p in (Vec(-1, 0, 0), Vec(-1, 0, 1),  # North
                  Vec(2, 0, 0), Vec(2, 0, 1),  # South
                  Vec(0, 0, 2), Vec(1, 0, 2),  # East
                  Vec(0, 0, -1), Vec(1, 0, -1)):  # West
            pos = self.pos + p
            if (pos.x >= 0 and
                    pos.z >= 0 and
                    pos.x < self.parent.xsize and
                    pos.z < self.parent.zsize and
                    pos not in self.parent.rooms and
                    random.random() < self._spread_chance):
                room = new(self._small_cavern, self.parent, pos)
                rooms.extend(self.parent.setroom(pos, room))
                # Connect teh halls for each case
                # North
                if (p == Vec(-1, 0, 0)):
                    h[s.x][s.y][s.z][3] = 1
                    h[s.x - 1][s.y][s.z][1] = 1
                elif (p == Vec(-1, 0, 1)):
                    h[s.x][s.y][s.z + 1][3] = 1
                    h[s.x - 1][s.y][s.z + 1][1] = 1
                # South
                elif (p == Vec(2, 0, 0)):
                    h[s.x + 1][s.y][s.z][1] = 1
                    h[s.x + 2][s.y][s.z][3] = 1
                elif (p == Vec(2, 0, 1)):
                    h[s.x + 1][s.y][s.z + 1][1] = 1
                    h[s.x + 2][s.y][s.z + 1][3] = 1
                # East
                elif (p == Vec(0, 0, 2)):
                    h[s.x][s.y][s.z + 1][2] = 1
                    h[s.x][s.y][s.z + 2][0] = 1
                elif (p == Vec(1, 0, 2)):
                    h[s.x + 1][s.y][s.z + 1][2] = 1
                    h[s.x + 1][s.y][s.z + 2][0] = 1
                # West
                elif (p == Vec(0, 0, -1)):
                    h[s.x][s.y][s.z][0] = 1
                    h[s.x][s.y][s.z - 1][2] = 1
                elif (p == Vec(1, 0, -1)):
                    h[s.x + 1][s.y][s.z][0] = 1
                    h[s.x + 1][s.y][s.z - 1][2] = 1
                else:
                    sys.exit('Cavern connected to unknown room! Aiiee!')

        return rooms

    def placeCavernHalls(self, cave):
        ''' Used when rendering to set exit zones for the cave factory'''
        # NE room
        room_ne = self.parent.rooms[self.pos + Vec(0, 0, 1)]
        # SE room
        room_se = self.parent.rooms[self.pos + Vec(1, 0, 1)]
        # SW room
        room_sw = self.parent.rooms[self.pos + Vec(1, 0, 0)]

        # West side
        if (self.halls[0].size > 0):
            cave.add_exit((0, self.halls[0].offset),
                          (0, self.halls[0].offset + self.halls[0].size))
        if (room_sw.halls[0].size > 0):
            cave.add_exit(
                (0,
                 16 +
                 room_sw.halls[0].offset),
                (0,
                 16 +
                 room_sw.halls[0].offset +
                 room_sw.halls[0].size))
        # South side
        if (room_se.halls[1].size > 0):
            cave.add_exit(
                (16 +
                 room_se.halls[1].offset,
                 self.sz -
                 1),
                (16 +
                 room_se.halls[1].offset +
                 room_se.halls[1].size,
                 self.sz -
                 1))
        if (room_sw.halls[1].size > 0):
            cave.add_exit(
                (room_sw.halls[1].offset,
                 self.sz -
                 1),
                (room_sw.halls[1].offset +
                 room_sw.halls[1].size,
                 self.sz -
                 1))
        # East side
        if (room_ne.halls[2].size > 0):
            cave.add_exit(
                (self.sx -
                 1,
                 room_ne.halls[2].offset),
                (self.sx -
                 1,
                 room_ne.halls[2].offset +
                 room_ne.halls[2].size))
        if (room_se.halls[2].size > 0):
            cave.add_exit(
                (self.sx -
                 1,
                 16 +
                 room_se.halls[2].offset),
                (self.sx -
                 1,
                 16 +
                 room_se.halls[2].offset +
                 room_se.halls[2].size))
        # North side
        if (self.halls[3].size > 0):
            cave.add_exit((self.halls[3].offset, 0),
                          (self.halls[3].offset + self.halls[3].size, 0))
        if (room_ne.halls[3].size > 0):
            cave.add_exit(
                (16 +
                 room_ne.halls[3].offset,
                 0),
                (16 +
                 room_ne.halls[3].offset +
                 room_ne.halls[3].size,
                 0))


class Cavern(SandstoneCavern):
    """Like SandstoneCavern, but built from the dungeon's own materials.

    Uses the dungeon's wall and floor blocks instead of sandstone and sand.
    """
    _name = 'cavern'
    _walls = materials._wall
    _floor = materials._floor
    _subfloor = materials._subfloor
    _floortype = 'blank'


class CavernLarge(SandstoneCavernLarge):
    """Like SandstoneCavernLarge, but built from the dungeon's own materials.

    Uses the dungeon's wall and floor blocks; the extra small caves are Cavern
    rooms.
    """
    _name = 'cavernlarge'
    _walls = materials._wall
    _floor = materials._floor
    _subfloor = materials._subfloor
    _floortype = 'blank'
    _small_cavern = 'cavern'


class NaturalCavern(SandstoneCavern):
    """Like SandstoneCavern, but looks like a natural cave.

    Its walls, floor and ceiling are left as whatever blocks the surrounding
    world already has there.
    """
    _name = 'naturalcavern'
    _walls = materials._natural
    _floor = materials._natural
    _subfloor = materials._natural
    _floortype = 'blank'


class NaturalCavernLarge(SandstoneCavernLarge):
    """Like SandstoneCavernLarge, but looks like a natural cave.

    Its walls, floor and ceiling are left as whatever blocks the surrounding
    world already has there; the extra small caves are NaturalCavern rooms.
    """
    _name = 'naturalcavernlarge'
    _walls = materials._natural
    _floor = materials._natural
    _subfloor = materials._natural
    _floortype = 'blank'
    _small_cavern = 'naturalcavern'


class Diamond(Blank):
    """An eight-sided room filling one tile, with narrow halls on all four sides.

    Can be the entrance room or hold stairs.
    """
    _name = 'diamond'
    _is_entrance = True
    _is_stairwell = True

    def setData(self):
       # Shape of the room walls. We'll use polygon to draw.
        self.poly = (
            Vec(6, 0, 0),
            Vec(9, 0 ,0),
            Vec(15, 0, 6),
            Vec(15, 0, 9),
            Vec(9, 0, 15),
            Vec(6, 0 ,15),
            Vec(0, 0, 9),
            Vec(0, 0, 6),
        )
        # Halls can poke into the room a bit.
        self.hallLength = [4, 4, 4, 4]
        # But halls are very narrow.
        self.hallSize = [
            [6, self.parent.room_size - 6],
            [6, self.parent.room_size - 6],
            [6, self.parent.room_size - 6],
            [6, self.parent.room_size - 6]
        ]

        h = self.parent.room_height - 2
        self.canvas = (
            Vec(6, h, 4),
            Vec(9, h ,4),
            Vec(11, h, 6),
            Vec(11, h, 9),
            Vec(9, h, 11),
            Vec(6, h ,11),
            Vec(4, h, 9),
            Vec(4, h, 6),
        )

    def render(self):
        height = self.size.y * self.parent.room_height - 2
        func = iterate_points_inside_flat_poly
        p = self.loc
        # Air space
        for y in range(self.loc.y, self.loc.y+height):
            for x in func(*self.poly):
                q = p + x
                self.parent.setblock(Vec(q.x, y, q.z), materials.get('minecraft:air'))
        # Floor
        for x in func(*self.poly):
            self.parent.setblock(p+x+Vec(0,height,0), materials._floor)
        # Ceiling
        for x in func(*self.poly):
            self.parent.setblock(p+x, materials._ceiling)
        # Walls
        for y in range(self.loc.y, self.loc.y+height):
            for x in iterate_flat_poly(*self.poly):
                q = p + x
                self.parent.setblock(Vec(q.x, y, q.z), materials._wall)
        # Subfloor
        sf1 = self.loc.trans(0,
                             self.size.y * self.parent.room_height - 1,
                             0)
        sf2 = sf1.trans(self.size.x * self.parent.room_size - 1,
                        0,
                        self.size.z * self.parent.room_size - 1)
        for x in iterate_plane(sf1, sf2):
            self.parent.setblock(x, materials._subfloor)


class Alcove(Diamond):
    """A one-tile room with one tapered end leading to a narrow hall.

    The other three sides take wide halls, and the room is turned to face a
    random direction. Can be the entrance room or hold stairs.
    """
    _name = 'alcove'
    _is_entrance = True
    _is_stairwell = True

    def setData(self):
        self.poly = (
            Vec(6, 0, 0),
            Vec(9, 0 ,0),
            Vec(15, 0, 6),
            Vec(15, 0, 15),
            Vec(0, 0, 15),
            Vec(0, 0 ,6)
        )
        self.hallLength = [4, 1, 1, 1]
        self.hallSize = [
            [6, 9],
            [6, 15],
            [0, 15],
            [6, 15]
        ]
        h = self.parent.room_height - 2
        self.canvas = (
            Vec(6, h, 4),
            Vec(9, h ,4),
            Vec(13, h, 6),
            Vec(13, h, 13),
            Vec(2, h, 13),
            Vec(2, h, 6)
        )

        # Rotate randomly. Coords have to stay clockwise oriented
        # for the polygon functions to work.
        r = random.randint(0,3)
        if r == 1:
            # Rotate 180
            self.poly = [Vec(15-p.x, p.y, 15-p.z) for p in self.poly]
            self.canvas = [Vec(15-p.x, p.y, 15-p.z) for p in self.canvas]
            self.hallLength = [1, 1, 4, 1]
            self.hallSize = [
                [0, 15],
                [0, 9],
                [6, 9],
                [0, 9]
            ]
        if r == 2:
            # Rotate 90 CCW
            self.poly = [Vec(p.z, p.y, 15-p.x) for p in self.poly]
            self.canvas = [Vec(p.z, p.y, 15-p.x) for p in self.canvas]
            self.hallLength = [1, 1, 1, 4]
            self.hallSize = [
                [6, 15],
                [0, 15],
                [6, 15],
                [6, 9]
            ]
        if r == 3:
            # Rotate 90 CW
            self.poly = [Vec(15-p.z, p.y, p.x) for p in self.poly]
            self.canvas = [Vec(15-p.z, p.y, p.x) for p in self.canvas]
            self.hallLength = [1, 4, 1, 1]
            self.hallSize = [
                [0, 9],
                [6, 9],
                [0, 9],
                [0, 15]
            ]


class Circular(Basic):
    """Like Basic, but round.

    Can be the entrance room or hold stairs.
    """
    _name = 'circular'
    _is_entrance = True
    _is_stairwell = True

    def setData(self):
        self.wall_func = iterate_tube
        self.ceil_func = iterate_disc
        self.floor_func = iterate_disc
        self.air_func = iterate_cylinder
        self.c1 = self.loc + Vec(0, self.parent.room_height - 2, 0)
        self.c3 = self.c1 + Vec(self.parent.room_size - 1,
                                0,
                                self.parent.room_size - 1)
        # North, East, South, West
        self.hallLength = [1, 1, 1, 1]
        self.hallSize = [
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5]]
        self.canvas = (
            Vec(5, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 6, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 3, self.parent.room_height - 2, 5),
            Vec(self.parent.room_size - 3,
                self.parent.room_height - 2,
                self.parent.room_size - 6),
            Vec(self.parent.room_size - 6,
                self.parent.room_height - 2,
                self.parent.room_size - 3),
            Vec(5, self.parent.room_height - 2, self.parent.room_size - 3),
            Vec(2, self.parent.room_height - 2, self.parent.room_size - 6),
            Vec(2, self.parent.room_height - 2, 5))


class Pit(Blank):
    """A square room with a hole dropping one or more levels down.

    If the pit stays on one level it becomes a lava pool with stepping stones;
    deeper pits get wooden bridges and may be disguised as a sand floor that
    collapses (sand_traps setting). PitMid and PitBottom form the lower levels.
    """
    _name = 'pit'
    _min_size = Vec(1, 1, 1)
    _max_size = Vec(1, 18, 1)
    size = Vec(1, 1, 1)

    def setData(self):
        self.midroom = 'pitmid'
        self.bottomroom = 'pitbottom'
        self.wall_func = iterate_four_walls
        self.ceil_func = iterate_cube
        self.floor_func = iterate_cube
        self.air_func = iterate_cube
        self.c1 = self.loc + Vec(2, self.parent.room_height - 2, 2)
        self.c3 = self.c1 + Vec(self.parent.room_size - 5,
                                0,
                                self.parent.room_size - 5)
        # North, East, South, West
        self.hallLength = [3, 3, 3, 3]
        self.hallSize = [
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2]]
        self.canvas = (
            Vec(4, self.parent.room_height - 2, 4),
            Vec(self.parent.room_size - 5, self.parent.room_height - 2, 4),
            Vec(self.parent.room_size - 5,
                self.parent.room_height - 2,
                self.parent.room_size - 5),
            Vec(4, self.parent.room_height - 2, self.parent.room_size - 5))
        self.lava = False
        self.toLava = False
        self.sandpit = False
        self.features.append(features.new('blank', self))
        self.floors.append(floors.new('blank', self))

    def placed(self):
        rooms = []
        # Extend downward. First, figure out where we are and how far down
        # we would like to go.
        thisfloor = self.pos.y + 1
        targetdepth = random.randint(1, max(self.parent.levels - thisfloor, 1))
        self.depth = 1
        # Place lower rooms.
        pos = self.pos
        rooms.append(pos)
        while (self.depth < targetdepth):
            pos = pos.down(1)
            if (pos in self.parent.rooms):
                break
            if (pos.down(1) in self.parent.rooms or
                    self.depth + 1 == targetdepth):
                room = new(self.bottomroom, self.parent, pos)
                rooms.extend(self.parent.setroom(pos, room))
                self.depth += 1
                if (room.floor == 'lava'):
                    self.toLava = True
                break
            room = new(self.midroom, self.parent, pos)
            rooms.extend(self.parent.setroom(pos, room))
            self.depth += 1
        # If this is the only level, make it a lava pit.
        if (self.depth == 1):
            self.lava = True
        # Otherwise build bridges. Or maybe a sand trap.
        else:
            self.floors.append(floors.new('bridges', self))
        return rooms

    def render(self):
        pn = perlin.SimplexNoise(256)
        # Sand pit!
        maxhall = max([x.size for x in self.halls])
        if (self.depth > 1 and
                random.randint(1, 100) <= cfg.sand_traps):
            self.sandpit = True
            for f in self.floors:
                if f._name == 'bridges':
                    f.sandpit = True
            # 50/50 chance of adding some columns to further the illusion.
            if ([f for f in cfg.master_features if (f[0] == 'columns' and
                                                    int(f[1]) > 0)] and
                    random.randint(1, 100) <= 50):
                self.features.append(features.new('columns', self))

        height = self.parent.room_height - 2
        # Air space
        for x in self.air_func(self.c1.down(1), self.c3.up(4)):
            self.parent.setblock(x, materials.get('minecraft:air'))
        # Lava
        if (self.lava is True):
            for x in self.floor_func(self.c1.trans(0, 1, 0),
                                     self.c3.trans(0, 1, 0)):
                self.parent.setblock(x, materials.get('minecraft:lava'))

            # For lava floors, make little ledges at entrances to help ensure
            # these can be traversed without building.
            b = set()
            y = self.canvasHeight() + 1
            for h in range(4):
                if (self.halls[h].size > 0):
                    for x in range(1, self.halls[h].size - 1):
                        if h == 0:
                            b.add (
                                Vec(
                                    self.halls[h].offset + x,
                                    y,
                                    self.hallLength[h]
                                )
                            )
                        elif h == 1:
                            b.add (
                                Vec(
                                    (self.parent.room_size - self.hallLength[h] - 1),
                                    y,
                                    self.halls[h].offset + x
                                )
                            )
                        elif h == 2:
                            b.add (
                                Vec(
                                    self.halls[h].offset + x,
                                    y,
                                    (self.parent.room_size - self.hallLength[h] - 1)
                                )
                            )
                        elif h == 3:
                            b.add (
                                Vec(
                                    self.hallLength[h],
                                    y,
                                    self.halls[h].offset + x
                                )
                            )
            for x in b:
                x += self.loc
                self.parent.setblock(x.up(1), materials.get('minecraft:cobblestone_slab'))
                if (self.parent.getblock(x.trans(1, 0, 0)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(1, 0, 0),
                                         materials.meta_mossycobble)
                if (self.parent.getblock(x.trans(-1, 0, 0)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(-1, 0, 0),
                                         materials.meta_mossycobble)
                if (self.parent.getblock(x.trans(0, 0, 1)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(0, 0, 1),
                                         materials.meta_mossycobble)
                if (self.parent.getblock(x.trans(0, 0, -1)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(0, 0, -1),
                                         materials.meta_mossycobble)

            r = random.randint(1, 1000)
            for x in self.floor_func(self.c1.trans(0, 1, 0),
                                     self.c3.trans(0, 1, 0)):
                n = (pn.noise3(x.x / 4.0, r / 4.0, x.z / 4.0) + 1.0) / 2.0
                if (n > 0.7):
                    self.parent.setblock(x.up(1), materials.get('minecraft:cobblestone_slab'))
                    if (self.parent.getblock(x.trans(1, 0, 0)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(1, 0, 0),
                                             materials.meta_mossycobble)
                    if (self.parent.getblock(x.trans(-1, 0, 0)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(-1, 0, 0),
                                             materials.meta_mossycobble)
                    if (self.parent.getblock(x.trans(0, 0, 1)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(0, 0, 1),
                                             materials.meta_mossycobble)
                    if (self.parent.getblock(x.trans(0, 0, -1)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(0, 0, -1),
                                             materials.meta_mossycobble)
                if (n < 0.2):
                    self.parent.setblock(x, materials.get('minecraft:air'))

        # Ceiling
        for x in self.ceil_func(self.c1.up(4), self.c3.up(4)):
            self.parent.setblock(x, materials._ceiling)
        # Floor with no subfloor if this is a sand pit
        if (self.sandpit):
            for x in self.floor_func(self.c1.trans(0, 0, 0),
                                     self.c3.trans(0, 0, 0)):
                self.parent.setblock(x, materials._floor)
        # Walls
        for x in self.wall_func(self.c1.down(1), self.c3.down(1), height + 1):
            self.parent.setblock(x, materials._wall)


class CircularPit(Pit):
    """Like Pit, but round.

    The lower levels use CircularPitMid and CircularPitBottom.
    """
    _name = 'circularpit'

    def setData(self):
        self.midroom = 'circularpitmid'
        self.bottomroom = 'circularpitbottom'
        self.wall_func = iterate_tube
        self.ceil_func = iterate_disc
        self.floor_func = iterate_disc
        self.air_func = iterate_cylinder
        self.c1 = self.loc + Vec(0, self.parent.room_height - 2, 0)
        self.c3 = self.c1 + Vec(self.parent.room_size - 1,
                                0,
                                self.parent.room_size - 1)
        # North, East, South, West
        self.hallLength = [1, 1, 1, 1]
        self.hallSize = [
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5]]
        self.canvas = (
            Vec(5, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 6, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 3, self.parent.room_height - 2, 5),
            Vec(self.parent.room_size - 3,
                self.parent.room_height - 2,
                self.parent.room_size - 6),
            Vec(self.parent.room_size - 6,
                self.parent.room_height - 2,
                self.parent.room_size - 3),
            Vec(5, self.parent.room_height - 2, self.parent.room_size - 3),
            Vec(2, self.parent.room_height - 2, self.parent.room_size - 6),
            Vec(2, self.parent.room_height - 2, 5))
        self.lava = False
        self.toLava = False
        self.sandpit = False
        self.features.append(features.new('blank', self))
        self.floors.append(floors.new('blank', self))


class PitMid(Blank):
    """A middle level of a Pit: the open shaft with wooden bridges across it.

    Used by Pit; not meant to be picked from a config.
    """
    _name = 'pitmid'

    def setData(self):
        self.wall_func = iterate_four_walls
        self.ceil_func = iterate_cube
        self.floor_func = iterate_cube
        self.air_func = iterate_cube
        self.c1 = self.loc + Vec(2, self.parent.room_height - 2, 2)
        self.c3 = self.c1 + Vec(self.parent.room_size - 5,
                                0,
                                self.parent.room_size - 5)
        # North, East, South, West
        self.hallLength = [3, 3, 3, 3]
        self.hallSize = [
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2]]
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))

    def placed(self):
        # This room needs bridges
        self.floors.append(floors.new('bridges', self))
        self.features.append(features.new('blank', self))
        return [self.pos]

    def render(self):
        height = self.parent.room_height - 2
        # Air space
        for x in self.air_func(self.c1.down(1), self.c3.up(4)):
            self.parent.setblock(x, materials.get('minecraft:air'))
        # Skeleton balconies! (for circular pit rooms only)
        corner = 1 if self.halls[0].size > 0 else 0
        corner += 2 if self.halls[1].size > 0 else 0
        corner += 4 if self.halls[2].size > 0 else 0
        corner += 8 if self.halls[3].size > 0 else 0
        b1 = Vec(0, 0, 0)     # corner 1 of the balcony
        b2 = Vec(0, 0, 0)  # corner 2 of the balcony
        b3 = Vec(0, 0, 0)  # Skeleton spawner
        balcony = False
        if (self._name == 'circularpitmid' and random.randint(1, 100) <=
                cfg.skeleton_balconies):
            if (corner == 3):
                balcony = True
                b1 = self.loc.down(
                    height + 1) + Vec(0, 0, self.parent.room_size - 1)
                b2 = b1 + Vec(6, 0, -6)
                b3 = b1 + Vec(2, -1, -2)
            if (corner == 6):
                balcony = True
                b1 = self.loc.down(height + 1)
                b2 = b1 + Vec(6, 0, 6)
                b3 = b1 + Vec(2, -1, 2)
            if (corner == 9):
                balcony = True
                b1 = self.loc.down(height + 1) + Vec(self.parent.room_size - 1,
                                                     0,
                                                     self.parent.room_size - 1)
                b2 = b1 + Vec(-6, 0, -6)
                b3 = b1 + Vec(-2, -1, -2)
            if (corner == 12):
                balcony = True
                b1 = self.loc.down(
                    height + 1) + Vec(self.parent.room_size - 1, 0, 0)
                b2 = b1 + Vec(-6, 0, 6)
                b3 = b1 + Vec(-2, -1, 2)
        if balcony:
            for p in iterate_tube(b1, b2, 1):
                self.parent.setblock(p, materials.get('minecraft:oak_fence'))
            for p in iterate_disc(b1, b2):
                self.parent.setblock(p, materials._floor)
        # Walls
        for x in self.wall_func(self.c1.down(1), self.c3.down(1), height + 1):
            self.parent.setblock(x, materials._wall)
        # Skeleton balconies!
        if balcony:
            self.parent.addspawner(b3, 'skeleton')
            self.parent.setblock(b3, materials.get('minecraft:spawner'))


class CircularPitMid(PitMid):
    """Like PitMid, but round, for CircularPit.

    Where two neighbouring sides have halls it may add a skeleton spawner on a
    fenced corner balcony (skeleton_balconies setting). Used by CircularPit.
    """
    _name = 'circularpitmid'

    def setData(self):
        self.wall_func = iterate_tube
        self.ceil_func = iterate_disc
        self.floor_func = iterate_disc
        self.air_func = iterate_cylinder
        self.c1 = self.loc + Vec(0, self.parent.room_height - 2, 0)
        self.c3 = self.c1 + Vec(self.parent.room_size - 1,
                                0,
                                self.parent.room_size - 1)
        # North, East, South, West
        self.hallLength = [1, 1, 1, 1]
        self.hallSize = [
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5]]
        # self.canvas = (
        #    Vec(0,self.parent.room_height-2,0),
        #    Vec(0,self.parent.room_height-2,0),
        #    Vec(0,self.parent.room_height-2,0))
        self.canvas = (
            Vec(5, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 6, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 3, self.parent.room_height - 2, 5),
            Vec(self.parent.room_size - 3,
                self.parent.room_height - 2,
                self.parent.room_size - 6),
            Vec(self.parent.room_size - 6,
                self.parent.room_height - 2,
                self.parent.room_size - 3),
            Vec(5, self.parent.room_height - 2, self.parent.room_size - 3),
            Vec(2, self.parent.room_height - 2, self.parent.room_size - 6),
            Vec(2, self.parent.room_height - 2, 5))


class PitBottom(Blank):
    """The bottom level of a Pit.

    Its floor is plain, a lava pool with stepping stones, or a sand floor with
    cactus spikes. Used by Pit; not meant to be picked from a config.
    """
    _name = 'pitbottom'

    def setData(self):
        self.wall_func = iterate_four_walls
        self.ceil_func = iterate_cube
        self.floor_func = iterate_cube
        self.air_func = iterate_cube
        self.c1 = self.loc + Vec(2, self.parent.room_height - 2, 2)
        self.c3 = self.c1 + Vec(self.parent.room_size - 5,
                                0,
                                self.parent.room_size - 5)
        # North, East, South, West
        self.hallLength = [3, 3, 3, 3]
        self.hallSize = [
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2]]
        self.canvas = (
            Vec(4, self.parent.room_height - 2, 4),
            Vec(self.parent.room_size - 5, self.parent.room_height - 2, 4),
            Vec(self.parent.room_size - 5,
                self.parent.room_height - 2,
                self.parent.room_size - 5),
            Vec(4, self.parent.room_height - 2, self.parent.room_size - 5))
        self.floor = 'floor'

    def placed(self):
        self.floor = random.choice(('floor', 'lava', 'cactus'))
        if (self.floor != 'floor'):
            self.floors.append(floors.new('blank', self))
            self.features.append(features.new('blank', self))
        return [self.pos]

    def render(self):
        pn = perlin.SimplexNoise(256)
        height = self.parent.room_height - 2
        # Air space
        for x in self.air_func(self.c1.down(1), self.c3.up(4)):
            self.parent.setblock(x, materials.get('minecraft:air'))
        # Lava
        if (self.floor == 'lava'):
            for x in self.floor_func(self.c1.trans(0, 1, 0),
                                     self.c3.trans(0, 1, 0)):
                self.parent.setblock(x, materials.get('minecraft:lava'))

            # For lava floors, make little ledges at entrances to help ensure
            # these can be traversed without building.
            b = set()
            y = self.canvasHeight() + 1
            for h in range(4):
                if (self.halls[h].size > 0):
                    for x in range(1, self.halls[h].size - 1):
                        if h == 0:
                            b.add (
                                Vec(
                                    self.halls[h].offset + x,
                                    y,
                                    self.hallLength[h]
                                )
                            )
                        elif h == 1:
                            b.add (
                                Vec(
                                    (self.parent.room_size - self.hallLength[h] - 1),
                                    y,
                                    self.halls[h].offset + x
                                )
                            )
                        elif h == 2:
                            b.add (
                                Vec(
                                    self.halls[h].offset + x,
                                    y,
                                    (self.parent.room_size - self.hallLength[h] - 1)
                                )
                            )
                        elif h == 3:
                            b.add (
                                Vec(
                                    self.hallLength[h],
                                    y,
                                    self.halls[h].offset + x
                                )
                            )
            for x in b:
                x += self.loc
                self.parent.setblock(x.up(1), materials.get('minecraft:cobblestone_slab'))
                if (self.parent.getblock(x.trans(1, 0, 0)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(1, 0, 0),
                                         materials.meta_mossycobble)
                if (self.parent.getblock(x.trans(-1, 0, 0)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(-1, 0, 0),
                                         materials.meta_mossycobble)
                if (self.parent.getblock(x.trans(0, 0, 1)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(0, 0, 1),
                                         materials.meta_mossycobble)
                if (self.parent.getblock(x.trans(0, 0, -1)) is
                        materials.get('minecraft:lava')):
                    self.parent.setblock(x.trans(0, 0, -1),
                                         materials.meta_mossycobble)

            r = random.randint(1, 1000)
            for x in self.floor_func(self.c1.trans(0, 1, 0),
                                     self.c3.trans(0, 1, 0)):
                n = (pn.noise3(x.x / 4.0, r / 4.0, x.z / 4.0) + 1.0) / 2.0
                if (n > 0.7):
                    self.parent.setblock(x.up(1), materials.get('minecraft:cobblestone_slab'))
                    if (self.parent.getblock(x.trans(1, 0, 0)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(1, 0, 0),
                                             materials.meta_mossycobble)
                    if (self.parent.getblock(x.trans(-1, 0, 0)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(-1, 0, 0),
                                             materials.meta_mossycobble)
                    if (self.parent.getblock(x.trans(0, 0, 1)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(0, 0, 1),
                                             materials.meta_mossycobble)
                    if (self.parent.getblock(x.trans(0, 0, -1)) is
                            materials.get('minecraft:lava')):
                        self.parent.setblock(x.trans(0, 0, -1),
                                             materials.meta_mossycobble)
                if (n < 0.2):
                    self.parent.setblock(x, materials.get('minecraft:air'))

        # Cactus (spike trap)
        elif (self.floor == 'cactus'):
            for x in self.floor_func(self.c1.trans(0, 0, 0),
                                     self.c3.trans(0, 0, 0)):
                self.parent.setblock(x, materials.get('minecraft:sand'))
                self.parent.setblock(x.down(1), materials._subfloor)
            for x in self.floor_func(self.c1.trans(2, -1, 2),
                                     self.c3.trans(-2, -1, -2)):
                if ((x.x + x.z) % 2 == 0):
                    for p in iterate_cube(x, x.up(random.randint(0, 2))):
                        self.parent.setblock(p, materials.get('minecraft:cactus'))
        # Floor
        else:
            for x in self.floor_func(self.c1.trans(0, 0, 0),
                                     self.c3.trans(0, 0, 0)):
                self.parent.setblock(x, materials._floor)
                self.parent.setblock(x.down(1), materials._subfloor)
        # Walls
        for x in self.wall_func(self.c1.down(1), self.c3.down(1), height + 1):
            self.parent.setblock(x, materials._wall)


class CircularPitBottom(PitBottom):
    """Like PitBottom, but round, for CircularPit.

    Used by CircularPit; not meant to be picked from a config.
    """
    _name = 'circularpitbottom'

    def setData(self):
        self.wall_func = iterate_tube
        self.ceil_func = iterate_disc
        self.floor_func = iterate_disc
        self.air_func = iterate_cylinder
        self.c1 = self.loc + Vec(0, self.parent.room_height - 2, 0)
        self.c3 = self.c1 + Vec(self.parent.room_size - 1,
                                0,
                                self.parent.room_size - 1)
        # North, East, South, West
        self.hallLength = [1, 1, 1, 1]
        self.hallSize = [
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5],
            [5, self.parent.room_size - 5]]
        self.canvas = (
            Vec(5, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 6, self.parent.room_height - 2, 2),
            Vec(self.parent.room_size - 3, self.parent.room_height - 2, 5),
            Vec(self.parent.room_size - 3,
                self.parent.room_height - 2,
                self.parent.room_size - 6),
            Vec(self.parent.room_size - 6,
                self.parent.room_height - 2,
                self.parent.room_size - 3),
            Vec(5, self.parent.room_height - 2, self.parent.room_size - 3),
            Vec(2, self.parent.room_height - 2, self.parent.room_size - 6),
            Vec(2, self.parent.room_height - 2, 5))
        self.floor = 'floor'


class Corridor(Blank):
    """A small space that just joins the halls meeting in its tile.

    Its size follows the halls; with only one hall it is a dead end blocked by
    a cave-in of rubble and ore.
    """
    _name = 'corridor'

    def setData(self):
        # North, East, South, West
        self.hallLength = [3, 3, 3, 3]
        self.hallSize = [
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2],
            [2, self.parent.room_size - 2]]
        self.canvas = (
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0),
            Vec(0, self.parent.room_height - 2, 0))

    def render(self):
        # default to a teeny tiny room
        x1 = 1000
        x2 = -1
        z1 = 1000
        z2 = -1
        numhalls = 0
        # Lets take a look at our halls and try to connect them
        # x1 bounds (West side)
        if (self.halls[0].size):
            x1 = self.halls[0].offset
            numhalls += 1
        if (self.halls[2].size):
            x1 = min(x1, self.halls[2].offset)
            numhalls += 1
        if (x1 == 1000):
            x1 = self.parent.room_size // 2 - 2
        # x2 bounds (East side)
        if (self.halls[0].size):
            x2 = self.halls[0].offset + self.halls[0].size - 1
        if (self.halls[2].size):
            x2 = max(x2, self.halls[2].offset + self.halls[2].size - 1)
        if (x2 == -1):
            x2 = self.parent.room_size // 2 + 2
        # z1 bounds (North side)
        if (self.halls[1].size):
            z1 = self.halls[1].offset
            numhalls += 1
        if (self.halls[3].size):
            z1 = min(z1, self.halls[3].offset)
            numhalls += 1
        if (z1 == 1000):
            z1 = self.parent.room_size // 2 - 2
        # z2 bounds (South side)
        if (self.halls[1].size):
            z2 = self.halls[1].offset + self.halls[1].size - 1
        if (self.halls[3].size):
            z2 = max(z2, self.halls[3].offset + self.halls[3].size - 1)
        if (z2 == -1):
            z2 = self.parent.room_size // 2 + 2
        # Orient the sides
        if (x1 > x2):
            t = x1
            x1 = x2
            x2 = t
        if (z1 > z2):
            t = z1
            z1 = z2
            z2 = t
        # If there is only one hall, override
        if (numhalls == 1):
            x1 = min(x1, 5)
            x2 = max(x2, self.parent.room_size - 6)
            z1 = min(z1, 5)
            z2 = max(z2, self.parent.room_size - 6)
        # Extend the halls
        self.hallLength[0] = z1 + 1
        self.hallLength[1] = self.parent.room_size - x2
        self.hallLength[2] = self.parent.room_size - z2
        self.hallLength[3] = x1 + 1
        # Canvas
        if (x2 - x1 > 2 and z2 - z1 > 2):
            self.canvas = (
                Vec(x1 + 1, self.parent.room_height - 2, z1 + 1),
                Vec(x2 - 1, self.parent.room_height - 2, z1 + 1),
                Vec(x2 - 1, self.parent.room_height - 2, z2 - 1),
                Vec(x1 + 1, self.parent.room_height - 2, z2 - 1))
        # Figure out our corners
        c1 = self.loc + Vec(x1, self.parent.room_height - 2, z1)
        c2 = self.loc + Vec(x2, self.parent.room_height - 2, z1)
        c3 = self.loc + Vec(x2, self.parent.room_height - 2, z2)
        c4 = self.loc + Vec(x1, self.parent.room_height - 2, z2)
        # Air space
        for x in iterate_cube(c1.up(1), c3.up(3)):
            self.parent.setblock(x, materials.get('minecraft:air'))
        # Floor
        for x in iterate_cube(c1, c3):
            self.parent.setblock(x, materials._floor)
        # Ceiling
        for x in iterate_cube(c1.up(4), c3.up(4)):
            self.parent.setblock(x, materials._ceiling)
        # Walls
        for x in iterate_four_walls(c1, c3, self.parent.room_height - 2):
            self.parent.setblock(x, materials._wall)
        # Subfloor
        for x in iterate_plane(self.loc.down(self.parent.room_height - 1),
                               self.loc.trans(self.parent.room_size - 1,
                                              self.parent.room_height - 1,
                                              self.parent.room_size - 1)):
            self.parent.setblock(x, materials._subfloor)
        # Cave-in
        if (numhalls == 1):
            ores = (
                # Resource distribution
                (materials.meta_mossycobble, 150),
                (materials._wall, 150),
                (materials.get('minecraft:coal_ore'), 90),
                (materials.get('minecraft:iron_ore'), 40),
                (materials.get('minecraft:gold_ore'), 10),
                (materials.get('minecraft:diamond_ore'), 5),
                (materials.get('minecraft:redstone_ore'), 20),
                (materials.get('minecraft:lapis_ore'), 5),
                (materials.get('minecraft:emerald_ore'), 5)
            )
            start = c4.trans(1, 1, -2)
            width = x2 - x1 - 1
            length = self.parent.room_height - 3
            stepw = Vec(1, 0, 0)
            stepl = Vec(0, 0, -1)
            if (self.halls[0].size):
                start = c1.trans(1, 1, 2)
                width = x2 - x1 - 1
                stepw = Vec(1, 0, 0)
                stepl = Vec(0, 0, 1)
            elif (self.halls[1].size):
                start = c2.trans(-2, 1, 1)
                width = z2 - z1 - 1
                stepw = Vec(0, 0, 1)
                stepl = Vec(-1, 0, 0)
            elif (self.halls[3].size):
                start = c1.trans(2, 1, 1)
                width = z2 - z1 - 1
                stepw = Vec(0, 0, 1)
                stepl = Vec(1, 0, 0)
            h = 1
            for l in range(length):
                for w in range(width):
                    p = start + (stepw * w) + (stepl * l)
                    for x in iterate_cube(p, p.up(h + random.randint(0, 1))):
                        mat = weighted_choice(ores)
                        self.parent.setblock(x, mat)
                h += 1


def drawExitPortal(pos, dungeon, NS=False):
    '''Draw an exit portal given the upper left corner and dungeon reference'''
    # Skip if this is turned off.
    if cfg.exit_portal is False:
        return
    # If portal exit isn't set, abort.
    if dungeon.dinfo['portal_exit'] == Vec(0, 0, 0):
        print('WARNING: Skipping exit portal. portal_exit is', dungeon.dinfo['portal_exit'])
        return
    # are we drawing WE or NS?
    if NS:
        x = Vec(0, 0, 1)
        y = Vec(0, 1, 0)
        z = Vec(1, 0, 0)
        sign_facing = blockprops.EAST
        button_facing = blockprops.EAST
        # The gateway's corners, from the command block (world offsets)
        portal_pos = ((0, 1, -1), (0, 3, -2))
    else:
        x = Vec(1, 0, 0)
        y = Vec(0, 1, 0)
        z = Vec(0, 0, 1)
        sign_facing = blockprops.SOUTH
        button_facing = blockprops.SOUTH
        portal_pos = ((-1, 1, 0), (-2, 3, 0))
    # Portal
    sb = dungeon.setblock
    # Bedrock portal frame.
    for p in iterate_cube(pos, pos + x * 3 + y * 4):
        sb(p, materials.get('minecraft:bedrock'))
    # Air.
    for p in iterate_cube(pos + x + y, pos + x * 2 + y * 3):
        sb(p, materials.get('minecraft:air'))
    # Button
    sb(pos + x * 3 + y * 3 + z, materials.get('minecraft:oak_button[face=ceiling]'),
       {'face': 'wall', 'facing': button_facing})
    # Command blocks
    world_exit = Vec(
        dungeon.dinfo['portal_exit'].x + dungeon.position.x,
        dungeon.position.y - dungeon.dinfo['portal_exit'].y,
        dungeon.dinfo['portal_exit'].z + dungeon.position.z
    )
    p = pos + x * 3 + y * 4
    sb(p, materials.get('minecraft:command_block[facing=down]'))
    gateway = get_tile_entity_tags('end_gateway', ExactTeleport=1, ExitPos=world_exit)
    for k in ('id', 'x', 'y', 'z'):
        gateway.pop(k, None)
    root_tag = get_tile_entity_tags(
        'command_block', Pos=p,
        Command=commands.fill(portal_pos[0], portal_pos[1], materials.get('minecraft:end_gateway'), gateway))

    dungeon.tile_ents[p] = root_tag

    # Sign.
    sb(pos + x * 3 + y * 2 + z, materials.get('minecraft:oak_wall_sign'),
       {'facing': sign_facing})
    dungeon.addsign(pos + x * 3 + y * 2 + z,
                    'Portal to',
                    'the Surface',
                    '',
                    'Press Button')

# Catalog the rooms we know about.
_rooms = {}
# List of classes in this module.
for name, obj in inspect.getmembers(sys.modules[__name__], inspect.isclass):
    # Only count the ones that are subclasses if of rooms.Blank
    if issubclass(obj, Blank):
        _rooms[obj._name] = obj


def new(name, parent, pos):
    '''Return a new instance of the room of a given name. Supply the parent
    dungeon object and maze position.'''
    if name in list(_rooms.keys()):
        return _rooms[name](parent, pos)
    return Blank(parent, pos)


def pickRoom(dungeon, dsize, pos,
             maxsize=Vec(10, 18, 10),
             entrance=False,
             treasure=False,
             stairwell=False,
             room_list=None,
             default='basic'):
    '''Returns a pointer to a room instance given the current room set. Rooms
    will be chosen from a weighted list based on cfg.master_rooms, with a
    fall back to Basic. Restrictions on size, entrance, treasure, and stairwell
    can be specified.'''
    rooms = dungeon.rooms
    if (room_list is None):
        room_list = weighted_shuffle(cfg.master_rooms)
    else:
        room_list = weighted_shuffle(room_list)
    name = ''
    fpos = pos
    # print 'finding room @:', fpos
    # Cycle through the weighted shuffled list of room names.
    while (len(room_list) and name == ''):
        newroom = room_list.pop()
        # If the name doesn't really exist, ignore it.
        if newroom not in _rooms:
            continue
        # Find the room size.
        size = _rooms[newroom]._min_size - Vec(1, 1, 1)
        # Check if we need an entrance capable room.
        if (entrance):
            entrance_test = _rooms[newroom]._is_entrance
        else:
            entrance_test = True
        # Check if we need a treasure capable room.
        if (treasure):
            treasure_test = _rooms[newroom]._is_treasureroom
        else:
            treasure_test = True
        # Check if we need a stairwell capable room.
        if (stairwell):
            stairwell_test = _rooms[newroom]._is_stairwell
        else:
            stairwell_test = True
        # print 'trying:', newroom, '(', 'E:', entrance_test,\
        #                                'S:', stairwell_test,\
        #                                'T:', treasure_test,\
        #                                ')'
        # Generate a list of horizontal offsets to test, and test them in a
        # random order.
        of = []
        for x in range(size.x + 1):
            for z in range(size.z + 1):
                of.append(Vec(-x, 0, -z))
        random.shuffle(of)
        for o in of:
            ppos = pos + o
            # print ' ppos:',ppos
            if (entrance_test and
                    stairwell_test and
                    treasure_test and
                    ppos.x >= 0 and
                    ppos.y >= 0 and
                    ppos.z >= 0 and
                    ppos.x + size.x < dsize.x and
                    ppos.y + size.y < dsize.y and
                    ppos.z + size.z < dsize.z and
                    size.x < maxsize.x and
                    size.y < maxsize.y and
                    size.z < maxsize.z and
                    any(p in rooms for p in iterate_cube(ppos, ppos + size)) is False):
                name = newroom
                fpos = ppos
                break
    # If we didn't find a room, fall back to basic.
    if name == '':
        name = default
    # print 'picked:', name, '@', fpos
    # Return the room instance and the new offset location.
    return new(name, dungeon, fpos), fpos
