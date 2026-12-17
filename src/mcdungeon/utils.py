import code
import pickle
import json
import math
import os
import random
import re
import sys
import time
import uuid
import yaml

import numpy

from mcdungeon import find
from mcdungeon.materials import heightmap_solids
import mcworld
import mcworld.compat
from mcdungeon import mctags
from mcworld import game

# MCDungeon's own data tables (items, potions, shops, names...).
TABLES = 'tables'

# Bumped to 9 for Python 3 (older caches hold Python 2 pickles) and to 10
# for Minecraft 26.3 (chunks are classified by biome name). Older caches are
# rebuilt.
cache_version = '10'
dv_version = 922


_saves_dir_override = None


_warned_content = set()


def warn_newer_content(world):
    '''Warn about content written into the world that its Minecraft version
    does not have yet (see mcworld.World.newer_content). Each thing is
    reported once.'''
    found = {k: v for k, v in world.newer_content().items() if k not in _warned_content}
    if not found:
        return
    _warned_content.update(found)
    by_version = {}
    for what, version in found.items():
        by_version.setdefault(version, []).append(what)
    print('WARNING: This world was saved by Minecraft %s, but MCDungeon is adding '
          'content from newer versions. It may not work in Minecraft %s:'
          % (world.game_version, world.game_version))
    order = [name for name, _ in mcworld.compat.VERSIONS]
    for version in sorted(by_version, key=lambda v: order.index(v) if v in order else len(order)):
        print('    Minecraft %s: %s' % (version, ', '.join(sorted(by_version[version]))))


def saves_dir():
    '''The Minecraft saves folder for this platform (or the one set with
    set_saves_dir).'''
    if _saves_dir_override:
        return _saves_dir_override
    if sys.platform == 'win32':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, '.minecraft', 'saves')
    if sys.platform == 'darwin':
        return os.path.expanduser('~/Library/Application Support/minecraft/saves')
    return os.path.expanduser('~/.minecraft/saves')


def set_saves_dir(path):
    global _saves_dir_override
    _saves_dir_override = path


def floor(n):
    return int(n)


def ceil(n):
    if int(n) == n:
        return int(n)
    return int(n) + 1


def clamp(n, a, b):
    rmin = min(a, b)
    rmax = max(a, b)
    if(n < rmin):
        return rmin
    if(n > rmax):
        return rmax
    return n


class Vec(object):

    def __init__(self, x, y, z):
        self.x = int(x)
        self.y = int(y)
        self.z = int(z)

    @classmethod
    def from_string(cls, string):
        string = string.replace('(', '')
        string = string.replace(')', '')
        try:
            (x, y, z) = [int(x) for x in string.split(",")]
        except ValueError:
            x = 0
            y = 0
            z = 0
        return cls(x, y, z)

    def __add__(self, b):
        if isinstance(b, Vec):
            return Vec(self.x + b.x, self.y + b.y, self.z + b.z)
        else:
            return Vec(self.x + b, self.y + b, self.z + b)

    def __sub__(self, b):
        if isinstance(b, Vec):
            return Vec(self.x - b.x, self.y - b.y, self.z - b.z)
        else:
            return Vec(self.x - b, self.y - b, self.z - b)

    def __mul__(self, b):
        return Vec(self.x * b, self.y * b, self.z * b)

    def __str__(self):
        return "(%d,%d,%d)" % (self.x, self.y, self.z)

    def __repr__(self):
        return self.__str__()

    def __eq__(self, b):
        if not isinstance(b, Vec):
            return False
        return self.x == b.x and self.y == b.y and self.z == b.z

    def __ne__(self, b):
        if not isinstance(b, Vec):
            return True
        return self.x != b.x or self.y != b.y or self.z != b.z

    def __hash__(self):
        return self.x + (self.y << 4) + (self.z << 8)

    def e(self, x):
        return Vec(self.x + x, self.y, self.z)

    def w(self, x):
        return Vec(self.x - x, self.y, self.z)

    def up(self, y):
        return Vec(self.x, self.y - y, self.z)

    def down(self, y):
        return Vec(self.x, self.y + y, self.z)

    def n(self, z):
        return Vec(self.x, self.y, self.z - z)

    def s(self, z):
        return Vec(self.x, self.y, self.z + z)

    def mag2d(self):
        return math.sqrt(self.x * self.x + self.z * self.z)

    def d(self, d):
        if (d == 0):
            return Vec(0, 0, -1)
        if (d == 1):
            return Vec(1, 0, 0)
        if (d == 2):
            return Vec(0, 0, 1)
        if (d == 3):
            return Vec(-1, 0, 0)

    def rotate(self, r):
        # rotate around xz plane
        while r < 0:
            r += 4
        if r == 0:
            return self
        elif r == 1:
            return Vec(-self.z, self.y, self.x)
        elif r == 2:
            return Vec(-self.x, self.y, -self.z)
        elif r == 3:
            return Vec(self.z, self.y, -self.x)

    def ccw(self):
        return self.rotate(-1)

    def cw(self):
        return self.rotate(1)

    def trans(self, x, y, z):
        return Vec(self.x + x, self.y + y, self.z + z)


# As of 1.9 pre 4:
#   North = -Z
#   South = +Z
#   East = +X
#   West = -X
NORTH = Vec(0, 0, -1)
SOUTH = Vec(0, 0, 1)
EAST = Vec(1, 0, 0)
WEST = Vec(-1, 0, 0)
UP = Vec(0, 1, 0)
DOWN = Vec(0, -1, 0)


class Vec2f(object):

    def __init__(self, x, z):
        self.x = float(x)
        self.z = float(z)

    @staticmethod
    def fromVec(vec):
        return Vec2f(vec.x, vec.z)

    def rotate(self, r):
        while r < 0:
            r += 4
        if r == 0:
            return self
        elif r == 1:
            return Vec2f(-self.z, self.x)
        elif r == 2:
            return Vec2f(-self.x, -self.z)
        elif r == 3:
            return Vec2f(self.z, -self.x)

    def det(self, b):
        return self.x * b.z - self.z * b.x

    def mag(self):
        return math.sqrt(self.x * self.x + self.z * self.z)

    def unit(self):
        mag = math.sqrt(self.x * self.x + self.z * self.z)
        return Vec2f(self.x / mag, self.z / mag)

    def __str__(self):
        return "(%f,%f)" % (self.x, self.z)

    def __add__(self, b):
        if isinstance(b, Vec2f):
            return Vec2f(self.x + b.x, self.z + b.z)
        else:
            return Vec2f(self.x + b, self.z + b)

    def __sub__(self, b):
        if isinstance(b, Vec2f):
            return Vec2f(self.x - b.x, self.z - b.z)
        else:
            return Vec2f(self.x - b, self.z - b)

    def __mul__(self, b):
        return Vec2f(self.x * b, self.z * b)


class Box(object):

    def __init__(self, loc, w, h, d):
        self.loc = loc
        self.w = w
        self.h = h
        self.d = d

    def x2(self):
        return self.loc.x + self.w

    def y2(self):
        return self.loc.y + self.h

    def z2(self):
        return self.loc.z + self.d

    def containsPoint(self, p):
        x = p.x - self.loc.x
        y = p.y - self.loc.y
        z = p.z - self.loc.z
        return (
            (x >= 0) and
            (x < self.w) and
            (y >= 0) and
            (y < self.h) and
            (z >= 0) and
            (z < self.d)
        )

    def intersects(self, b):
        if ((self.loc.x > b.x2()) or (self.x2() <= b.loc.x)):
            return False
        if ((self.loc.y > b.y2()) or (self.y2() <= b.loc.y)):
            return False
        if ((self.loc.z > b.z2()) or (self.z2() <= b.loc.z)):
            return False
        return True

    def __str__(self):
        return '(%d, %d, %d) w: %d, h: %d, d: %d' % (
            self.loc.x, self.loc.y, self.loc.z,
            self.w, self.h, self.d)

    def area(loc1, loc2):
        return abs((loc1.x - loc2.x) * (loc1.z - loc2.z))


def iterate_plane(loc1, loc2):
    '''Every point of the box with corners loc1 and loc2, both included.

    The same as iterate_cube with two points. Make one of the sizes zero
    (the same x, y or z in both corners) for a flat plane: a floor, a
    ceiling or a wall.'''
    for x in range(min(loc1.x, loc2.x), max(loc1.x, loc2.x) + 1):
        for y in range(min(loc1.y, loc2.y), max(loc1.y, loc2.y) + 1):
            for z in range(min(loc1.z, loc2.z), max(loc1.z, loc2.z) + 1):
                yield Vec(x, y, z)


def iterate_cube(*points):
    '''Every point of the smallest box holding all the points, edges included.

    Give two opposite corners, in any order, for a solid block of points.
    More points work too: the box grows to hold them all.'''
    for x in range(min([p.x for p in points]),
                    max([p.x for p in points]) + 1):
        for y in range(min([p.y for p in points]),
                        max([p.y for p in points]) + 1):
            for z in range(min([p.z for p in points]),
                            max([p.z for p in points]) + 1):
                yield Vec(x, y, z)


def iterate_hollow_cube(near, far):
    '''The points on the six faces of the box with corners near and far.

    Only the shell: the points inside aren't given. Points on the edges and
    corners come more than once.'''
    for b in iterate_cube(near, Vec(near.x, far.y, far.z)):
        yield b
    for b in iterate_cube(near, Vec(far.x, near.y, far.z)):
        yield b
    for b in iterate_cube(near, Vec(far.x, far.y, near.z)):
        yield b
    for b in iterate_cube(Vec(near.x, near.y, far.z), far):
        yield b
    for b in iterate_cube(Vec(near.x, far.y, near.z), far):
        yield b
    for b in iterate_cube(Vec(far.x, near.y, near.z), far):
        yield b


def iterate_four_walls(corner1, corner3, height):
    '''The points of four walls around a rectangle, like a room's walls.

    corner1 and corner3 are opposite corners of the rectangle, at the
    bottom of the walls: give them the same y. The walls go up from there,
    height + 1 blocks tall. No floor or ceiling. The corner columns come
    more than once.'''
    corner2 = Vec(corner3.x, corner1.y, corner1.z)
    corner4 = Vec(corner1.x, corner1.y, corner3.z)
    for b in iterate_cube(corner1, corner2, corner1.up(height)):
        yield b
    for b in iterate_cube(corner2, corner3, corner2.up(height)):
        yield b
    for b in iterate_cube(corner3, corner4, corner3.up(height)):
        yield b
    for b in iterate_cube(corner4, corner1, corner4.up(height)):
        yield b


def iterate_flat_poly(*poly_points):
    '''The outline of a flat convex polygon.

    The polygon's corners are the points given, as Vec or Vec2f, in order
    clockwise as seen from above (east, then south, then west...): in the
    other order, nothing comes out. It's drawn at the smallest y of the
    corners, the highest. Gives the points inside the polygon that are next
    to a point outside it.'''
    min_x = floor(min([p.x for p in poly_points]))
    max_x = ceil(max([p.x for p in poly_points]))
    min_z = floor(min([p.z for p in poly_points]))
    max_z = ceil(max([p.z for p in poly_points]))
    min_y = floor(min([p.y for p in poly_points]))
    num_points = len(poly_points)

    def point_inside(p):
        if isinstance(p, Vec2f):
            p = Vec(p.x, 0, p.z)
        for i in range(num_points):
            a = poly_points[i]
            b = poly_points[(i + 1) % num_points]

            if isinstance(a, Vec2f):
                a = Vec(a.x, 0, a.z)
            if isinstance(b, Vec2f):
                b = Vec(b.x, 0, b.z)

            b_to_a = Vec2f.fromVec(b - a)
            p_to_a = Vec2f.fromVec(p - a)

            det = b_to_a.det(p_to_a)
            if det < 0:
                return False
        return True

    for x in range(min_x, max_x + 1):
        for z in range(min_z, max_z + 1):
            p = Vec(x, min_y, z)
            if (
                point_inside(p) and
                (
                    not point_inside(p.n(1)) or
                    not point_inside(p.s(1)) or
                    not point_inside(p.e(1)) or
                    not point_inside(p.w(1))
                )
            ):
                yield p


def iterate_points_inside_flat_poly(*poly_points):
    '''Every point inside a flat convex polygon, its outline included.

    The corners are given as for iterate_flat_poly.'''
    min_x = floor(min([p.x for p in poly_points]))
    max_x = ceil(max([p.x for p in poly_points]))
    min_z = floor(min([p.z for p in poly_points]))
    max_z = ceil(max([p.z for p in poly_points]))
    min_y = floor(min([p.y for p in poly_points]))
    num_points = len(poly_points)

    def point_inside(p):
        if isinstance(p, Vec2f):
            p = Vec(p.x, 0, p.z)
        for i in range(num_points):
            a = poly_points[i]
            b = poly_points[(i + 1) % num_points]

            if isinstance(a, Vec2f):
                a = Vec(a.x, 0, a.z)
            if isinstance(b, Vec2f):
                b = Vec(b.x, 0, b.z)

            b_to_a = Vec2f.fromVec(b - a)
            p_to_a = Vec2f.fromVec(p - a)

            det = b_to_a.det(p_to_a)
            if det < 0:
                return False
        return True

    for x in range(min_x, max_x + 1):
        for z in range(min_z, max_z + 1):
            p = Vec(x, min_y, z)
            if point_inside(p):
                yield p


def sum_points_inside_flat_poly(*poly_points):
    '''The number of points inside a flat convex polygon (see iterate_points_inside_flat_poly).'''
    return sum(1 for p in iterate_points_inside_flat_poly(*poly_points))


def random_point_inside_flat_poly(*poly_points):
    '''A random point inside a flat convex polygon (see iterate_points_inside_flat_poly).'''
    points = {}
    for p in iterate_points_inside_flat_poly(*poly_points):
        points[p] = True
    return random.choice(list(points.keys()))


def iterate_points_surrounding_box(box):
    '''The points of the shell one block outside a Box, touching it on every side.'''
    near = box.loc.trans(-1, -1, -1)
    far = box.loc.trans(box.w + 1, box.h + 1, box.d + 1)
    return iterate_hollow_cube(near, far)


def iterate_spiral(p1, p2, height):
    '''A spiral staircase's steps: one point per block of height, going up.

    Starts at p1 and goes clockwise round the edge of the rectangle from p1
    towards p2 (the far corner, with larger x and z, which is just outside
    it), one block up with each step, for height steps. Used for the
    entrance stairs.'''
    p = p1
    box = Box(p1.trans(0, -height, 0), p2.x - p1.x, height, p2.z - p1.z)
    step = Vec(1, -1, 0)
    for y in range(int(height)):
        yield p
        if (box.containsPoint(p + step) is False):
            if (step == Vec(1, -1, 0)):
                step = Vec(0, -1, 1)
            elif (step == Vec(0, -1, 1)):
                step = Vec(-1, -1, 0)
            elif (step == Vec(-1, -1, 0)):
                step = Vec(0, -1, -1)
            else:
                step = Vec(1, -1, 0)
        p += step


def weighted_choice(items):
    """items is a list of tuples in the form (item, weight)"""
    weight_total = sum((int(item[1]) for item in items))
    n = random.uniform(0, weight_total)
    for item, weight in items:
        if n < int(weight):
            break
        n = n - int(weight)
    return item


def weighted_shuffle(master_list):
    """items is a list of tuples in the form (item, weight).
    We return a new list with higher probability choices
    listed toward the end. This let's us pop() item off the
    stack."""
    # Work on a copy so we don't destroy the original
    results = []
    items = []
    # remove any prob 0 items... we don't want to get stuck
    for item, weight in master_list:
        if int(weight) >= 1:
            items.append([item, int(weight)])
    # Return the items in a weighted random order
    while (len(items) > 0):
        weight_total = sum((item[1] for item in items))
        n = random.uniform(0, weight_total)
        for item, weight in items:
            if n < weight:
                break
            n = n - weight
        results.insert(0, item)
        items.remove([item, weight])
    return results


def random_line_from_file(filepath, default=''):
    """ Looks for text file at filepath and returns a random
    line from it."""
    path = find(filepath)
    if not os.path.isfile(path):
        return default  # File not found

    # Retrieve a random line from a file, reading through the file once
    # Prevents us from having to load the whole file in to memory
    file_handle = open(path)
    lineNum = 0
    output = default
    while True:
        aLine = file_handle.readline()
        if not aLine:
            break
        if aLine[0] == '#' or aLine == '':
            continue
        lineNum = lineNum + 1
        # How likely is it that this is the last line of the file?
        if random.uniform(0, lineNum) < 1:
            output = aLine.rstrip()
    file_handle.close()
    return output


# Generate a number between min and max. Weighted towards higher numbers.
# (Beta distribution.)
def topheavy_random(min, max):
    d = max - min + 1
    return int(math.floor(math.sqrt(random.randrange(d * d))) + min)


def str2Vec(string):
    m = re.search(r'(-{0,1}\d+)[\s,]*(-{0,1}\d+)[\s,]*(-{0,1}\d+)', string)
    return Vec(m.group(1), m.group(2), m.group(3))


def iterate_tube(e0, e1, height):
    '''The walls of an upright tube with an elliptical cross-section.

    e0 and e1 are opposite corners of the rectangle the ellipse fits in, at
    the tube's bottom. The tube goes up from there: height + 1 rings of
    iterate_ellipse. Hollow, with no ends.'''
    for y in range(height + 1):
        for p in iterate_ellipse(e0.up(y), e1.up(y)):
            yield p


def iterate_cylinder(*points):
    '''Every point of a solid upright cylinder with an elliptical cross-section.

    The cylinder fills the box holding all the points: give two opposite
    corners. Each layer is a filled iterate_disc. Some points come more than
    once.'''
    xmin = min([p.x for p in points])
    xmax = max([p.x for p in points])
    ymin = min([p.y for p in points])
    ymax = max([p.y for p in points])
    zmin = min([p.z for p in points])
    zmax = max([p.z for p in points])
    e0 = Vec(xmin, ymax, zmin)
    e1 = Vec(xmax, ymax, zmax)
    height = ymax - ymin
    for y in range(0, height + 1):
        for p in iterate_disc(e0.up(y), e1.up(y)):
            yield p


def iterate_disc(e0, e1):
    '''Every point of a flat filled ellipse.

    e0 and e1 are opposite corners of the rectangle it fits in; it's at the
    smaller y of the two. Some points come more than once.'''
    for (p0, p1) in zip(*[iter(iterate_ellipse(e0, e1))] * 2):
        # A little wasteful. We get a few points more than once,
        # but oh well.
        for x in range(p0.x, p1.x + 1):
            yield Vec(x, p0.y, p0.z)


def iterate_ellipse(p0, p1):
    '''The outline of a flat ellipse.

    p0 and p1 are opposite corners of the rectangle the ellipse fits in;
    it's drawn at the smaller y of the two. Small ellipses come out as
    circles. Some points come more than once.'''
    # Based on Bresenham's. This is ported from C and probably horribly
    # inefficient here in python, but we are dealing with tiny spaces, so it
    # probably won't matter much.
    z = min(p0.y, p1.y)
    x0 = p0.x
    x1 = p1.x
    y0 = p0.z
    y1 = p1.z

    a = abs(x1 - x0)
    b = abs(y1 - y0)
    b1 = b & 1
    dx = 4 * (1 - a) * b * b
    # 3.8 instead of 4 here makes the small circles look a little nicer.
    dy = 3.8 * (b1 + 1) * a * a
    err = dx + dy + b1 * a * a
    e2 = 0

    if (x0 > x1):
        x0 = x1
        x1 += a
    if (y0 > y1):
        y0 = y1
    y0 += (b + 1) // 2
    y1 = y0 - b1
    a *= 8 * a
    b1 = 8 * b * b

    while True:
        yield Vec(x0, z, y0)
        yield Vec(x1, z, y0)
        yield Vec(x0, z, y1)
        yield Vec(x1, z, y1)
        e2 = 2 * err
        if (e2 >= dx):
            x0 += 1
            x1 -= 1
            dx += b1
            err += dx
        if (e2 <= dy):
            y0 += 1
            y1 -= 1
            dy += a
            err += dy
        if (x0 > x1):
            break
        # flat ellipses a=1
        # Bug here... not sure what is going on, but
        # this is only needed for ellipese with a
        # horizontal radius of 1
        # while (y0 - y1 < b):
        #    y0 += 1
        #    yield Vec(x0-1, z, y0)
        #    y1 -= 1
        #    yield Vec(x0-1, z, y1)


def drange(start, stop, step):
    r = start
    while r < stop:
        yield r
        r += step


def dumpEnts(world, EntId="minecraft:item_frame"):
    '''Debugging aid: print every entity and block entity with this id.'''
    for i, cPos in enumerate(world.chunk_positions()):
        chunk = world.read_chunk(*cPos)
        for Entity in world.entities(*cPos):
            if Entity.get("id") == EntId:
                print("===========================================")
                print("---", Entity["id"])
                print(Entity)
        for Entity in chunk.block_entities():
            if Entity.get("id") == EntId:
                print("===========================================")
                print("---", Entity["id"])
                print(Entity)
                x, y, z = int(Entity['x']), int(Entity['y']), int(Entity['z'])
                print(Vec(x, y, z))
                print('Block:', chunk.get_block(x & 15, y, z & 15))

        if i % 100 == 0:
            print("Chunk {0}...".format(i))


def spin(c=''):
    spinner = ['O o o', 'O O o', 'o O O', 'o o O', 'o O O', 'O O o']
    if (c == ''):
        c = spinner[random.randint(0, len(spinner) - 1)]
    sys.stdout.write("\r" + str(c) + "   \r")
    sys.stdout.flush()


def _ground_depths(chunk):
    '''Lowest and highest natural ground level (absolute y) in a chunk,
    looking down through foliage from the surface.'''
    blocks = chunk.blocks
    surface = chunk.heightmap('WORLD_SURFACE')
    min_depth = chunk.max_y + 1
    max_depth = chunk.min_y
    for x in range(16):
        for z in range(16):
            y = int(surface[z, x]) - 1
            while (y > chunk.min_y and
                   int(blocks[y - chunk.min_y, z, x]) not in heightmap_solids):
                y = y - 1
            min_depth = min(y, min_depth)
            max_depth = max(y, max_depth)
    return min_depth, max_depth


def findChunkDepth(p, world):
    '''Lowest natural ground level in chunk p (the world's bottom if the
    chunk is missing or not fully generated).'''
    try:
        chunk = world.read_chunk(p.x, p.z)
    except Exception:
        return world.min_y
    if not chunk.is_full:
        return world.min_y
    return _ground_depths(chunk)[0]


def findChunkDepths(p, world):
    '''(lowest, highest) natural ground level in chunk p.'''
    try:
        chunk = world.read_chunk(p.x, p.z)
    except Exception:
        return (world.min_y, world.min_y)
    if not chunk.is_full:
        return (world.min_y, world.min_y)
    return _ground_depths(chunk)


def enum(*sequential, **named):
    '''Defines an object that can be used as an enum. Example:
        > Numbers = enum('ZERO', 'ONE', 'TWO')
        > Numbers.ZERO
        0
        > Numbers.ONE
        1'''
    enums = dict(list(zip(sequential, list(range(len(sequential))))), **named)
    return type('Enum', (), enums)


def loadDungeonCache(cache_path):
    '''Load the dungeon cache given a path'''
    global cache_version
    dungeonCache = {}
    mtime = 0
    # Try some basic versioning.
    if not os.path.exists(
        os.path.join(cache_path, 'dungeon_scan_version_' + cache_version)
    ):
        print('Dungeon cache missing, or is an old version. Resetting...')
        return dungeonCache, mtime

    # Try to load the cache
    if os.path.exists(os.path.join(cache_path, 'dungeon_scan_cache')):
        try:
            FILE = open(os.path.join(cache_path, 'dungeon_scan_cache'), 'rb')
            dungeonCache = pickle.load(FILE)
            FILE.close()
        except Exception as e:
            print(e)
            sys.exit('Failed to read the dungeon_scan_cache file. '
                     ' Check permissions and try again.')

    # Try to read the cache mtime
    if os.path.exists(os.path.join(cache_path, 'dungeon_scan_mtime')):
        try:
            FILE = open(os.path.join(cache_path, 'dungeon_scan_mtime'), 'rb')
            mtime = pickle.load(FILE)
            FILE.close()
        except Exception as e:
            print(e)
            sys.exit('Failed to read the dungeon_scan_mtime file. '
                     ' Check permissions and try again.')
    return dungeonCache, mtime


def loadTHuntCache(cache_path):
    '''Load the treasure hunt cache given a path'''
    global cache_version
    tHuntCache = {}
    mtime = 0
    # Try some basic versioning.
    if not os.path.exists(os.path.join(cache_path,
                                       'thunt_scan_version_' + cache_version)):
        print('Treasure Hunt cache missing, or is an old version. Resetting...')
        return tHuntCache, mtime

    # Try to load the cache
    if os.path.exists(os.path.join(cache_path, 'thunt_scan_cache')):
        try:
            FILE = open(os.path.join(cache_path, 'thunt_scan_cache'), 'rb')
            tHuntCache = pickle.load(FILE)
            FILE.close()
        except Exception as e:
            print(e)
            sys.exit('Failed to read the thunt_scan_cache file. '
                     ' Check permissions and try again.')

    # Try to read the cache mtime
    if os.path.exists(os.path.join(cache_path, 'thunt_scan_mtime')):
        try:
            FILE = open(os.path.join(cache_path, 'thunt_scan_mtime'), 'rb')
            mtime = pickle.load(FILE)
            FILE.close()
        except Exception as e:
            print(e)
            sys.exit('Failed to read the thunt_scan_mtime file. '
                     ' Check permissions and try again.')
    return tHuntCache, mtime


def saveDungeonCache(cache_path, dungeonCache):
    ''' save the dungeon cache given a path and array'''
    global cache_version
    try:
        FILE = open(os.path.join(cache_path, 'dungeon_scan_cache'), 'wb')
        pickle.dump(dungeonCache, FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write dungeon_scan_cache. '
                 ' Check permissions and try again.')
    mtime = int(time.time())
    try:
        FILE = open(os.path.join(cache_path, 'dungeon_scan_mtime'), 'wb')
        pickle.dump(mtime, FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write dungeon_scan_mtime.'
                 'Check permissions and try again.')
    try:
        for f in os.listdir(cache_path):
            if re.search('dungeon_scan_version_.*', f):
                os.remove(os.path.join(cache_path, f))
        FILE = open(
            os.path.join(
                cache_path,
                'dungeon_scan_version_' +
                cache_version),
            'wb')
        pickle.dump('SSsssss....BOOM', FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write dungeon_scan_version.'
                 'Check permissions and try again.')

    try:
        FILE = open(
            os.path.join(
                cache_path,
                'dungeon_scan_cache.yaml'
            ),
            'w')
        decodedCache = [decodeDungeonInfo(d) for d in list(dungeonCache.values())]
        print(yaml.dump(decodedCache, default_flow_style=False), file=FILE)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write dungeon_scan_cache.yaml. '
                 'Check permissions and try again.')


def saveTHuntCache(cache_path, tHuntCache):
    ''' save the treasure hunt cache given a path and array'''
    global cache_version
    try:
        FILE = open(os.path.join(cache_path, 'thunt_scan_cache'), 'wb')
        pickle.dump(tHuntCache, FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write thunt_scan_cache. '
                 ' Check permissions and try again.')
    mtime = int(time.time())
    try:
        FILE = open(os.path.join(cache_path, 'thunt_scan_mtime'), 'wb')
        pickle.dump(mtime, FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write thunt_scan_mtime.'
                 'Check permissions and try again.')
    try:
        for f in os.listdir(cache_path):
            if re.search('thunt_scan_version_.*', f):
                os.remove(os.path.join(cache_path, f))
        FILE = open(
            os.path.join(
                cache_path,
                'thunt_scan_version_' +
                cache_version),
            'wb')
        pickle.dump('SSsssss....BOOM', FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write thunt_scan_version.'
                 'Check permissions and try again.')
    try:
        FILE = open(
            os.path.join(
                cache_path,
                'thunt_scan_cache.yaml'
            ),
            'w')

        decodedCache = [decodeTHuntInfo(h) for h in list(tHuntCache.values())]

        # HACK for getting pyyaml to understand a list of Vecs
        for d in decodedCache:
            d['landmarks'] = str(d['landmarks'])

        print(yaml.dump(decodedCache, default_flow_style=False), file=FILE)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write thunt_scan_cache.yaml. '
                 'Check permissions and try again.')


def loadChunkCache(cache_path):
    '''Load the chunk cache given a path'''
    global cache_version
    # Load the chunk cache
    chunkCache = {}
    chunkMTime = 0

    # Try some basic versioning.
    if not os.path.exists(os.path.join(cache_path,
                                       'chunk_scan_version_' + cache_version)):
        print('Chunk cache missing, or is an old version. Resetting...')
        return chunkCache, chunkMTime

    if os.path.exists(os.path.join(cache_path, 'chunk_scan_cache')):
        try:
            FILE = open(os.path.join(cache_path, 'chunk_scan_cache'), 'rb')
            chunkCache = pickle.load(FILE)
            FILE.close()
        except Exception as e:
            print(e)
            sys.exit('Failed to read the chunk_scan_cache file.'
                     'Check permissions and try again.')
    # Try to read the cache mtime
    if os.path.exists(os.path.join(cache_path, 'chunk_scan_mtime')):
        try:
            FILE = open(os.path.join(cache_path, 'chunk_scan_mtime'), 'rb')
            chunkMTime = pickle.load(FILE)
            FILE.close()
        except Exception as e:
            print(e)
            sys.exit('Failed to read the dungeon_scan_mtime file.'
                     'Check permissions and try again.')
    return chunkCache, chunkMTime


def saveChunkCache(cache_path, chunkCache):
    ''' save the chunk cache given a path and array'''
    global cache_version
    try:
        FILE = open(os.path.join(cache_path, 'chunk_scan_cache'), 'wb')
        pickle.dump(chunkCache, FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write chunk_scan_cache.'
                 'Check permissions and try again.')
    chunkMTime = int(time.time())
    try:
        FILE = open(os.path.join(cache_path, 'chunk_scan_mtime'), 'wb')
        pickle.dump(chunkMTime, FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write chunk_scan_mtime.'
                 'Check permissions and try again.')
    try:
        for f in os.listdir(cache_path):
            if re.search('chunk_scan_version_.*', f):
                os.remove(os.path.join(cache_path, f))
        FILE = open(os.path.join(cache_path,
                                 'chunk_scan_version_' + cache_version), 'wb')
        pickle.dump('SSsssss....BOOM', FILE, -1)
        FILE.close()
    except Exception as e:
        print(e)
        sys.exit('Failed to write dungeon_scan_version.'
                 'Check permissions and try again.')


# --- MCDungeon data libraries ---
#
# Each dungeon and treasure hunt leaves a locked chest holding a written
# book. The book's custom_data component stores what MCDungeon needs to find,
# list, regenerate and delete it later, as JSON. (JSON rather than pickle:
# the data is read back from world files, which must not be able to run
# code.) The book's pages hold a readable summary.

LIBRARY_NAME = 'MCDungeon Data Library'
THUNT_LIBRARY_NAME = 'MCDungeon THunt Data Library'
_DATA_KEY = 'mcdungeon'


def _to_jsonable(v):
    if isinstance(v, Vec):
        return {'__vec__': [v.x, v.y, v.z]}
    if isinstance(v, (list, tuple)):
        return [_to_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _to_jsonable(x) for k, x in v.items()}
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return str(v)


def _from_json(d):
    v = d.get('__vec__')
    if (len(d) == 1 and isinstance(v, list) and len(v) == 3 and
            all(isinstance(c, int) for c in v)):
        return Vec(*v)
    return d


def _library(name, items, lock=None):
    data = json.dumps(_to_jsonable(items), sort_keys=True)
    summary = '%s\n%s\n\nMCDungeon %s' % (
        items.get('full_name', items.get('dungeon_name', 'Dungeon')),
        'Treasure hunt' if name == THUNT_LIBRARY_NAME else
        '%sx%s, %s levels' % (items.get('xsize'), items.get('zsize'), items.get('levels')),
        items.get('version', ''))
    book = mctags.item('written_book', slot=0, components={
        'custom_data': mctags.Compound({_DATA_KEY: mctags.String(data)}),
        'written_book_content': mctags.written_book('MCDungeon Data', 'MCDungeon', [summary]),
    })
    root = mctags.block_entity('chest', (0, 0, 0),
                               CustomName=mctags.String(name),
                               Items=mctags.List([book], subtype=mctags.Compound))
    if lock:
        # Only an item named exactly like this opens the chest.
        root['lock'] = mctags.Compound({'components': mctags.Compound(
            {'minecraft:custom_name': mctags.String(lock)})})
    return root


def encodeDungeonInfo(dungeon, version):
    '''Takes a dungeon object and returns a chest block entity recording
    what MCDungeon needs to know about this dungeon later.'''
    items = dict(dungeon.dinfo)
    items['position'] = dungeon.position
    items['entrance_pos'] = dungeon.entrance_pos
    items['entrance_height'] = int(dungeon.entrance.height)
    items['version'] = version
    items['xsize'] = dungeon.xsize
    items['zsize'] = dungeon.zsize
    items['levels'] = dungeon.levels
    items['timestamp'] = int(time.time())
    return _library(LIBRARY_NAME, items, lock=str(uuid.uuid4()))


def encodeTHuntInfo(thunt, version):
    '''Takes a treasure hunt object and returns a chest block entity
    recording what MCDungeon needs to know about it later.'''
    items = dict(thunt.dinfo)
    items['position'] = thunt.position
    items['version'] = version
    items['steps'] = thunt.steps
    items['timestamp'] = int(time.time())
    items['landmarks'] = [l.pos for l in thunt.landmarks]
    items['min_distance'] = thunt.min_distance
    items['max_distance'] = thunt.max_distance
    return _library(THUNT_LIBRARY_NAME, items)


def _decode_library(lib, name):
    if str(lib.get('CustomName', '')) != name:
        sys.exit('Invalid data library NBT.')
    # Position is always the x,y,z of the chest
    items = {'position': Vec(int(lib['x']), int(lib['y']), int(lib['z']))}
    for book in lib.get('Items', []):
        data = book.get('components', {}).get('minecraft:custom_data', {}).get(_DATA_KEY)
        if data is not None:
            stored = json.loads(str(data), object_hook=_from_json)
            stored.pop('position', None)
            items.update(stored)
    return items


def decodeDungeonInfo(lib):
    '''Takes a data library chest (block entity) and returns a dictionary of
    what was recorded about the dungeon.'''
    return _decode_library(lib, LIBRARY_NAME)


def decodeTHuntInfo(lib):
    '''Takes a data library chest (block entity) and returns a dictionary of
    what was recorded about the treasure hunt.'''
    return _decode_library(lib, THUNT_LIBRARY_NAME)


# --- block entity and entity helpers ---
#
# Positions are dungeon coordinates until the dungeon is written to the
# world.

def get_tile_entity_tags(eid='chest', Pos=Vec(0, 0, 0), CustomName=None, Lock=None,
                         Patterns=(), Command='', TrackOutput=1, auto=0,
                         powered=0, conditionMet=1, ExactTeleport=0, ExitPos=Vec(0, 0, 0),
                         Profile=None, Text1='', Text2='',
                         Text3='', Text4='', SpawnCount=4, SpawnRange=4, Delay=0,
                         MinSpawnDelay=200, MaxSpawnDelay=800, MaxNearbyEntities=6,
                         RequiredPlayerRange=16, SpawnData=None, **unused):
    '''Returns a block entity compound for MCDungeon's block entities: chests
    and other containers, banners, command blocks, end gateways, skulls,
    signs and mob spawners. ``SpawnData`` is the entity to spawn; a skull's
    ``Profile`` is the player whose head it is; a banner's ``Patterns`` are
    [(dye colour, pattern id), ...] (its base colour is its block).'''
    eid = eid.lower()
    if isinstance(Pos, Vec):
        Pos = (Pos.x, Pos.y, Pos.z)
    T = mctags
    if eid == 'mob_spawner':
        spawn = SpawnData if SpawnData is not None else T.Compound({'id': T.String('minecraft:bat')})
        return T.spawner(Pos, spawn, SpawnCount=SpawnCount, SpawnRange=SpawnRange,
                         Delay=Delay, MinSpawnDelay=MinSpawnDelay, MaxSpawnDelay=MaxSpawnDelay,
                         MaxNearbyEntities=MaxNearbyEntities,
                         RequiredPlayerRange=RequiredPlayerRange)
    if eid == 'sign':
        return T.sign(Pos, [Text1, Text2, Text3, Text4])
    if eid == 'skull':
        root = T.block_entity('skull', Pos)
        if Profile:
            root['profile'] = T.Compound({'name': T.String(Profile)})
        return root
    root = T.block_entity(eid, Pos)
    if CustomName is not None:
        root['CustomName'] = T.text(CustomName)
    if Lock is not None:
        root['lock'] = T.Compound({'components': T.Compound(
            {'minecraft:custom_name': T.String(Lock)})})
    if eid in ('chest', 'trapped_chest', 'barrel', 'furnace', 'dropper', 'hopper',
               'dispenser', 'brewing_stand', 'shulker_box'):
        root['Items'] = T.List(subtype=T.Compound)
    if eid == 'banner':
        root['patterns'] = T.banner_patterns(Patterns)
    if eid == 'command_block':
        root['Command'] = T.String(Command)
        root['TrackOutput'] = T.Byte(TrackOutput)
        root['auto'] = T.Byte(auto)
        root['powered'] = T.Byte(powered)
        root['conditionMet'] = T.Byte(conditionMet)
        root['SuccessCount'] = T.Int(0)
    if eid == 'end_gateway':
        root['Age'] = T.Long(201)
        root['ExactTeleport'] = T.Byte(ExactTeleport)
        root['exit_portal'] = T.IntArray([ExitPos.x, ExitPos.y, ExitPos.z])
    return root


def get_entity_base_tags(eid='chicken', Pos=Vec(0, 0, 0), Rotation=Vec(0, 0, 0),
                         NoGravity=0, Invulnerable=0, CustomName=None,
                         CustomNameVisible=0, Silent=0, Passengers=(), Glowing=0,
                         Tags=(), **unused):
    '''Returns an entity compound with the tags common to all entities.
    Rotation is Vec(pitch, yaw, 0).'''
    if isinstance(Pos, Vec):
        Pos = (Pos.x, Pos.y, Pos.z)
    T = mctags
    root = T.entity(eid, Pos, rotation=(Rotation.y, Rotation.x))
    if CustomName:
        root['CustomName'] = T.text(CustomName)
        if CustomNameVisible:
            root['CustomNameVisible'] = T.Byte(1)
    for key, value in (('NoGravity', NoGravity), ('Invulnerable', Invulnerable),
                       ('Silent', Silent), ('Glowing', Glowing)):
        if value:
            root[key] = T.Byte(1)
    if Passengers:
        root['Passengers'] = T.List(list(Passengers), subtype=T.Compound)
    if Tags:
        root['Tags'] = T.List([T.String(t) for t in Tags], subtype=T.String)
    return root


# Maximum health, for mobs whose health MCDungeon sets.
_MOB_HEALTH = {'chicken': 4, 'bat': 6, 'parrot': 6, 'rabbit': 3, 'villager': 20,
               'witch': 26, 'skeleton': 20, 'wither_skeleton': 20, 'evoker': 24}


def get_entity_mob_tags(eid='chicken', Health=None, CanPickUpLoot=0, NoAI=0,
                        PersistenceRequired=0, Profession=None, RabbitType=None,
                        Variant=None, IsBaby=0, **kwargs):
    '''Returns a mob compound. Supports the mob options MCDungeon uses:
    villager professions (ids such as 'farmer'), rabbit types and parrot
    variants. Equipment is added with mctags.set_equipment.'''
    T = mctags
    root = get_entity_base_tags(eid, **kwargs)
    short = str(root['id']).split(':', 1)[1]
    if Health is None:
        Health = _MOB_HEALTH.get(short)
    if Health is not None:
        root['Health'] = T.Float(Health)
    if CanPickUpLoot:
        root['CanPickUpLoot'] = T.Byte(1)
    if NoAI:
        root['NoAI'] = T.Byte(1)
    if PersistenceRequired:
        root['PersistenceRequired'] = T.Byte(1)
    if IsBaby:
        root['IsBaby'] = T.Byte(1)
    if short == 'villager':
        root['VillagerData'] = T.villager_data(Profession or 'farmer')
    if short == 'rabbit' and RabbitType is not None:
        root['RabbitType'] = T.Int(RabbitType)
    if short == 'parrot':
        root['Variant'] = T.Int(Variant if Variant is not None else random.randint(0, 4))
    return root


def get_entity_item_tags(eid='experience_orb', Value=1, Count=1, ItemInfo=None, Age=0,
                         PickupDelay=0, **kwargs):
    '''Returns a dropped item (eid 'item', with ItemInfo from items) or an
    experience orb (eid 'experience_orb').'''
    T = mctags
    root = get_entity_base_tags(eid, **kwargs)
    root['Age'] = T.Short(Age)
    if str(root['id']) == 'minecraft:experience_orb':
        root['Value'] = T.Short(Value)
        root['Count'] = T.Int(1)
    else:
        root['PickupDelay'] = T.Short(PickupDelay)
        root['Item'] = T.item(ItemInfo.id, Count)
    return root


def get_entity_other_tags(eid='end_crystal', Facing='S', ItemTags=None,
                          ItemDropChance=1.0, ItemRotation=0, Variant='kebab',
                          Pos=Vec(0, 0, 0), DisabledSlots=0, Invisible=0,
                          NoBasePlate=0, ShowArms=0, Small=0, Pose=None, Marker=0,
                          **kwargs):
    '''Returns item frames, paintings, armor stands and end crystals.
    Facing is one of 'N', 'S', 'E', 'W'. ItemTags is an item compound.
    Variant is a painting variant id.'''
    T = mctags
    if isinstance(Pos, Vec):
        Pos = (Pos.x, Pos.y, Pos.z)
    root = get_entity_base_tags(eid=eid, Pos=Pos, **kwargs)
    kind = str(root['id']).split(':', 1)[1]
    if kind == 'armor_stand':
        root['DisabledSlots'] = T.Int(DisabledSlots)
        for key, value in (('Invisible', Invisible), ('Marker', Marker),
                           ('NoBasePlate', NoBasePlate), ('ShowArms', ShowArms),
                           ('Small', Small)):
            root[key] = T.Byte(value)
        if Pose is not None:
            root['Pose'] = Pose
    if kind in ('item_frame', 'painting'):
        # Pos names the wall block behind the picture's lowest block, at its
        # lowest x (north and south facing) or z (east and west), in dungeon
        # coordinates (y grows downward). The game positions a hanging
        # entity by block_pos, its anchor block in front of the wall; Pos
        # follows from that once the dungeon is placed (hanging_pos).
        f = Facing
        variant = (game.check(Variant, game.PAINTING_VARIANTS, 'painting variant')
                   if kind == 'painting' else None)
        width, height = _hanging_size(variant)
        x, y, z = (int(math.floor(v)) for v in Pos)
        out = _FACING_VECTORS[f]
        along = _FACING_VECTORS[_COUNTER_CLOCKWISE[f]]
        # An even-sized picture extends half a block past its anchor:
        # toward ``along``, and upward.
        lowest = x if f in ('N', 'S') else z
        anchor_w = lowest + (width - 1) // 2 + (1 if (width % 2 == 0 and along[0] + along[2] < 0) else 0)
        anchor_h = y - (height - 1) // 2
        if f in ('N', 'S'):
            block = (anchor_w, anchor_h, z + out[2])
        else:
            block = (x + out[0], anchor_h, anchor_w)
        root['block_pos'] = T.IntArray(list(block))
        root['Pos'] = T.List([T.Double(v + 0.5) for v in block])
        if kind == 'painting':
            root['facing'] = T.Byte(T.FACING_2D[f])
            root['variant'] = T.String(variant)
        else:
            root['Facing'] = T.Byte(T.FACING_3D[f])
            root['ItemDropChance'] = T.Float(ItemDropChance)
            root['ItemRotation'] = T.Byte(ItemRotation)
            if ItemTags is not None:
                root['Item'] = ItemTags
    return root


# Hanging entity facings as unit vectors, and the direction a picture
# extends from its anchor when it is an even number of blocks wide.
_FACING_VECTORS = {'N': (0, 0, -1), 'S': (0, 0, 1), 'E': (1, 0, 0), 'W': (-1, 0, 0)}
_COUNTER_CLOCKWISE = {'N': 'W', 'W': 'S', 'S': 'E', 'E': 'N'}
_FACING_FROM_2D = {0: 'S', 1: 'W', 2: 'N', 3: 'E'}
_FACING_FROM_3D = {2: 'N', 3: 'S', 4: 'W', 5: 'E'}


def _hanging_size(variant):
    '''(width, height) in blocks of a painting variant; item frames are 1x1.'''
    if variant is None:
        return 1, 1
    return tuple(game.PAINTING_VARIANTS[variant])


def hanging_pos(ent):
    '''Set a painting's or item frame's Pos from its block_pos (in world
    coordinates), the way the game works it out.'''
    kind = str(ent['id'])
    if kind == 'minecraft:painting':
        f = _FACING_FROM_2D[int(ent['facing'])]
        width, height = _hanging_size(str(ent['variant']))
    else:
        f = _FACING_FROM_3D[int(ent['Facing'])]
        width, height = 1, 1
    out = _FACING_VECTORS[f]
    along = _FACING_VECTORS[_COUNTER_CLOCKWISE[f]]
    off_w = 0.5 if width % 2 == 0 else 0.0
    off_h = 0.5 if height % 2 == 0 else 0.0
    pos = [int(v) + 0.5 - o * 0.46875 + a * off_w
           for v, o, a in zip(ent['block_pos'], out, along)]
    pos[1] += off_h
    ent['Pos'] = mctags.List([mctags.Double(v) for v in pos])


def converttoordinal(numb):
    if numb < 20:  # determining suffix for < 20
        if numb == 1:
            suffix = 'st'
        elif numb == 2:
            suffix = 'nd'
        elif numb == 3:
            suffix = 'rd'
        else:
            suffix = 'th'
    else:  # determining suffix for > 20
        tens = str(numb)
        tens = tens[-2]
        unit = str(numb)
        unit = unit[-1]
        if tens == "1":
            suffix = "th"
        else:
            if unit == "1":
                suffix = 'st'
            elif unit == "2":
                suffix = 'nd'
            elif unit == "3":
                suffix = 'rd'
            else:
                suffix = 'th'
    return str(numb) + suffix


def DebugBreakpoint(banner="Debugger started (CTRL-D to quit)"):
    '''Drop to the python console for some debugging'''

    # use exception trick to pick up the current frame
    try:
        raise None
    except:
        frame = sys.exc_info()[2].tb_frame.f_back

    # evaluate commands in current namespace
    namespace = frame.f_globals.copy()
    namespace.update(frame.f_locals)

    print("START DEBUG")
    code.interact(banner=banner, local=namespace)
    print("END DEBUG")
