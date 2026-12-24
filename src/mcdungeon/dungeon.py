import collections
import copy
import sys
import os
import operator
from pprint import pprint
import random
from random import *
import logging

from mcdungeon import cfg
from mcdungeon import loottable
from mcdungeon import materials
from mcdungeon import rooms
from mcdungeon import terrain
from mcdungeon import halls
from mcdungeon import hall_traps
from mcdungeon import floors
from mcdungeon import features
from mcdungeon import ruins
from mcdungeon import pmeter
from mcdungeon import namegenerator
from mcdungeon import flaggenerator
from mcdungeon import inventory
from mcdungeon.utils import *
from mcdungeon.disjoint_set import DisjointSet
import numpy
from mcdungeon import blockprops
import mcworld
from mcdungeon import mctags
from mcdungeon import htmlmap
from mcworld import fitting, game
from mcworld.blocks import BlockState, block_entity_type, known_block
from mcdungeon.snbtfiles import tagsfromfile


# Block entities that are chests
_CHESTS = ('minecraft:chest', 'minecraft:trapped_chest')
# Block entities addchestitem_tag can fill: chests, and the shulker boxes
# that stand in for locked treasure hunt chests.
_ITEM_HOLDERS = _CHESTS + ('minecraft:shulker_box',)

# Block entity types that share a format, so one can stand in for another.
_SAME_FORMAT = (frozenset(_CHESTS), frozenset(('minecraft:sign', 'minecraft:hanging_sign')))


def block_entity_fits(be_id, block):
    '''The block entity type to write for a block entity made as ``be_id``
    where the world now has ``block``: the block's own type when it is
    ``be_id`` or shares its format (a chest that became a trapped chest),
    otherwise None.'''
    want = block_entity_type(block)
    if want is None:
        return None
    if want == be_id or any(be_id in f and want in f for f in _SAME_FORMAT):
        return want
    return None

# Blocks that put an entrance in water. Kelp and seagrass hold water
# themselves: a kelp stalk can reach the surface with no water block in it.
_WET = ('minecraft:water', 'minecraft:ice', 'minecraft:packed_ice',
        'minecraft:blue_ice', 'minecraft:bubble_column',
        'minecraft:kelp', 'minecraft:kelp_plant',
        'minecraft:seagrass', 'minecraft:tall_seagrass')

# Biomes where vines grow down into the dungeon's top level
VINE_BIOMES = game.biomes('#is_jungle, swamp, mangrove_swamp')


# Blocks silverfish can hide in, and their infested versions.
_INFESTABLE = {
    'minecraft:stone': 'minecraft:infested_stone',
    'minecraft:cobblestone': 'minecraft:infested_cobblestone',
    'minecraft:stone_bricks': 'minecraft:infested_stone_bricks',
    'minecraft:mossy_stone_bricks': 'minecraft:infested_mossy_stone_bricks',
    'minecraft:cracked_stone_bricks': 'minecraft:infested_cracked_stone_bricks',
    'minecraft:chiseled_stone_bricks': 'minecraft:infested_chiseled_stone_bricks',
    'minecraft:deepslate': 'minecraft:infested_deepslate',
}

class Block(object):

    def __init__(self, loc):
        self.loc = loc
        self.material = None
        # Block state properties applied over the material's state, e.g.
        # {'facing': 'east', 'half': 'top'}. None to use the material as is.
        self.props = None
        # Blank blocks are just drawn blank on the map
        self.blank = False
        # Hidden blocks are "see-though" on the map
        self.hide = False
        # Locked blocks cannot be overwritten later
        self.lock = False
        # Soft blocks are only rendered if the world block is air
        self.soft = False


class MazeCell(object):
    states = enum('BLANK', 'USED', 'CONNECTED', 'RESTRICTED')

    def __init__(self, loc):
        self.loc = loc
        self.depth = 0
        self.state = 0


class Dungeon (object):

    def __init__(self,
                 args,
                 world,
                 chunk_cache,
                 dungeon_cache,
                 good_chunks,
                 mapstore):

        self.world = world
        self.chunk_cache = chunk_cache
        self.dungeon_cache = dungeon_cache
        self.good_chunks = good_chunks
        self.mapstore = mapstore
        self.inventory = inventory.new(mapstore)
        self.pm = pmeter.ProgressMeter()
        self.rooms = {}
        self.halls = []
        self.hall_traps = []
        self.blocks = {}
        self.tile_ents = {}
        self.ents = []
        self.placed_items = []
        self.torches = {}
        self.doors = {}
        self.entrance = None
        self.entrance_pos = Vec(0, 0, 0)
        self.maze = {}
        self.stairwells = []
        self.room_size = 16
        self.room_height = 6
        self.doormaterial = materials.get('minecraft:oak_door[facing=east,hinge=right]')
        self.position = Vec(0, 0, 0)
        self.args = args
        self.dinfo = {}
        self.dinfo['fill_caves'] = cfg.fill_caves
        self.dinfo['portal_exit'] = cfg.portal_exit
        self.dinfo['dungeon_name'] = cfg.dungeon_name

    def generate(self, cache_path, version):
        '''Generate a dungeon'''
        # Pick a starting size.
        self.xsize = randint(cfg.min_x, cfg.max_x)
        self.zsize = randint(cfg.min_z, cfg.max_z)
        self.levels = randint(cfg.min_levels, cfg.max_levels)

        located = False
        result = False
        # Find a location, if we can.
        # Manual location
        if cfg.offset != '':
            print('Dungeon size: {0} x {1} x {2}'.format(self.xsize,
                                                         self.zsize,
                                                         self.levels))

            self.position = str2Vec(cfg.offset)
            self.position.x = self.position.x & ~15
            self.position.z = self.position.z & ~15
            # Bury it if we need to
            located = self.bury(manual=bool(cfg.bury == False))
            if (located == False):
                print('Unable to bury a dungeon of requested depth at', self.position)
                print('Try fewer levels, or a smaller size, or another location.')
                sys.exit(1)
            print("Location set to: ", self.position)
        # Search for a location.
        else:
            print("Searching for a suitable location...")
            while (located is False):
                located = self.findlocation()
                if (located is False):
                    # Scale one step: take one off the largest axis that is
                    # still above its minimum, then search again.
                    adjusted = False
                    while (
                        adjusted is False and
                        (self.xsize > cfg.min_x or
                         self.zsize > cfg.min_z or
                         self.levels > cfg.min_levels)
                    ):
                        # X Z L
                        if (
                            self.xsize >= self.zsize and
                            self.zsize >= self.levels
                        ):
                            if self.xsize > cfg.min_x:
                                self.xsize -= 1
                                adjusted = True
                            elif self.zsize > cfg.min_z:
                                self.zsize -= 1
                                adjusted = True
                            elif self.levels > cfg.min_levels:
                                self.levels -= 1
                                adjusted = True
                        # X L Z
                        elif (
                            self.xsize >= self.levels and
                            self.levels >= self.zsize
                        ):
                            if self.xsize > cfg.min_x:
                                self.xsize -= 1
                                adjusted = True
                            elif self.levels > cfg.min_levels:
                                self.levels -= 1
                                adjusted = True
                            elif self.zsize > cfg.min_z:
                                self.zsize -= 1
                                adjusted = True
                        # Z X L
                        elif (
                            self.zsize >= self.xsize and
                            self.xsize >= self.levels
                        ):
                            if self.zsize > cfg.min_z:
                                self.zsize -= 1
                                adjusted = True
                            elif self.xsize > cfg.min_x:
                                self.xsize -= 1
                                adjusted = True
                            elif self.levels > cfg.min_levels:
                                self.levels -= 1
                                adjusted = True
                        # Z L X
                        elif (
                            self.zsize >= self.levels and
                            self.levels >= self.xsize
                        ):
                            if self.zsize > cfg.min_z:
                                self.zsize -= 1
                                adjusted = True
                            elif self.levels > cfg.min_levels:
                                self.levels -= 1
                                adjusted = True
                            elif self.xsize > cfg.min_x:
                                self.xsize -= 1
                                adjusted = True
                        # L X Z
                        elif (
                            self.levels >= self.xsize and
                            self.xsize >= self.zsize
                        ):
                            if self.levels > cfg.min_levels:
                                self.levels -= 1
                                adjusted = True
                            elif self.xsize > cfg.min_x:
                                self.xsize -= 1
                                adjusted = True
                            elif self.zsize > cfg.min_z:
                                self.zsize -= 1
                                adjusted = True
                        # L Z X
                        elif (
                            self.levels >= self.zsize and
                            self.zsize >= self.xsize
                        ):
                            if self.levels > cfg.min_levels:
                                self.levels -= 1
                                adjusted = True
                            elif self.zsize > cfg.min_z:
                                self.zsize -= 1
                                adjusted = True
                            elif self.xsize > cfg.min_x:
                                self.xsize -= 1
                                adjusted = True

                    if (adjusted is False):
                        print('Unable to place any more dungeons.')
                        break
                else:
                    print('Dungeon size: {0} x {1} x {2}'.format(self.xsize,
                                                                 self.zsize,
                                                                 self.levels))
                    print("Location: ", self.position)
        # Generate!
        if (located is True):
            # We have a final size, so let's initialize some things.
            for x in range(self.xsize):
                for y in range(self.levels):
                    for z in range(self.zsize):
                        self.maze[Vec(x, y, z)] = MazeCell(Vec(x, y, z))
            self.halls = [[[[None, None, None, None] for z in
                            range(self.zsize)] for y in
                           range(self.levels)] for x in
                          range(self.xsize)]

            self.heightmap = numpy.zeros((self.xsize * self.room_size,
                                          self.zsize * self.room_size))

            # Set the seed if requested.
            if (self.args.seed is not None):
                seed(self.args.seed)
                print('Seed:', self.args.seed)

            # Now we know the biome, we can setup a name generator
            self.namegen = namegenerator.namegenerator(self.biome)
            print('Biome:', self.biome)
            print('Theme:', self.namegen.theme)
            self.owner = self.namegen.genroyalname()
            print('Owner:', self.owner)

            # And generate a unique flag
            self.flagdesign = flaggenerator.generateflag()
            self.inventory.SetDungeonFlag(self.flagdesign)

            # Pick a common door material for the dungeon
            self.doormaterial = choice(
                [
                    materials.get('minecraft:oak_door[facing=east,hinge=right]'),
                    materials.get('minecraft:spruce_door[facing=east,hinge=right]'),
                    materials.get('minecraft:birch_door[facing=east,hinge=right]'),
                    materials.get('minecraft:jungle_door[facing=east,hinge=right]'),
                    materials.get('minecraft:dark_oak_door[facing=east,hinge=right]'),
                    materials.get('minecraft:acacia_door[facing=east,hinge=right]'),
                ]
            )

            print("Generating rooms...")
            self.genrooms()
            print("Generating halls...")
            self.genhalls()
            print("Generating floors...")
            self.genfloors()
            print("Generating features...")
            self.genfeatures()
            if self.args.command != 'regenerate':
                print("Generating ruins...")
                self.genruins()
                self.setentrance()
            else:
                self.entrance.height = self.args.entrance_height
            # Name this place
            if self.owner.endswith("s"):
                owners = self.owner + "'"
            else:
                owners = self.owner + "'s"
            self.dungeon_name = self.dinfo['dungeon_name'].format(
                owner=self.owner,
                owners=owners)
            self.dinfo['full_name'] = self.dungeon_name
            print("Dungeon name:", self.dungeon_name)
            print("Finding secret rooms...")
            self.findsecretrooms()
            self.renderruins()
            self.renderrooms()
            self.renderhalls()
            self.renderfloors()
            self.renderfeatures()
            print("Generating hall traps...")
            self.genhalltraps()
            self.renderhalltraps()
            self.processBiomes()
            print("Placing doors...")
            self.placedoors(cfg.doors)
            print("Placing torches...")
            self.placetorches()
            print("Placing chests...")
            self.placechests()
            print("Placing spawners...")
            self.placespawners()

            # Signature
            self.setblock(Vec(0, 0, 0), materials.get('minecraft:chest'), hide=True)
            self.tile_ents[Vec(0, 0, 0)] = encodeDungeonInfo(self,
                                                             version)
            # Add to the dungeon cache.
            key = key = '%s,%s' % (
                self.position.x,
                self.position.z,
            )
            self.dungeon_cache[key] = encodeDungeonInfo(self, version)

            # Generate maps
            if (self.args.write and cfg.maps > 0):
                print("Generating maps...")
                self.generatemaps()
            print("Placing special items...")
            self.placeitems()

            # copy results to the world
            self.applychanges()
            warn_newer_content(self.world)

            # Saving here allows us to pick up where we left off if we stop.
            # Minecraft relights the changed chunks itself when it loads them.
            if (self.args.write is True):
                print("Saving...")
                # Keep the dungeon's command blocks from spamming chat.
                self.world.set_game_rule('command_block_output', False)
                self.world.save()
                saveDungeonCache(cache_path, self.dungeon_cache)
                saveChunkCache(cache_path, self.chunk_cache)
            else:
                print("Skipping save! (--write disabled)")

            if (self.args.html is not None):
                self.outputhtml()

            if (self.args.term is not None):
                self.outputterminal()

            result = True

        return result

    def printmaze(self, y, cursor=None):
        for z in range(self.zsize):
            line = ''
            for x in range(self.xsize):
                p = Vec(x, y, z)
                if p in self.rooms:
                    if self.halls[x][y][z][0] == 1:
                        line += ('\u2554\u2569\u2557')
                    else:
                        line += ('\u2554\u2550\u2557')
                else:
                    line += ('\u2591\u2591\u2591')
            print(line)
            line = ''
            for x in range(self.xsize):
                p = Vec(x, y, z)
                if p in self.rooms:
                    if self.halls[x][y][z][3] == 1:
                        line += ('\u2563')
                    else:
                        line += ('\u2551')
                    if (cursor == p):
                        line += ('X')
                    elif self.maze[p].state == MazeCell.states.CONNECTED:
                        line += (' ')
                    elif self.maze[p].state == MazeCell.states.USED:
                        line += ('U')
                    else:
                        line += ('R')
                    if self.halls[x][y][z][1] == 1:
                        line += ('\u2560')
                    else:
                        line += ('\u2551')
                else:
                    line += ('\u2591\u2591\u2591')
            print(line)
            line = ''
            for x in range(self.xsize):
                p = Vec(x, y, z)
                if p in self.rooms:
                    if self.halls[x][y][z][2] == 1:
                        line += ('\u255a\u2566\u255d')
                    else:
                        line += ('\u255a\u2550\u255d')
                else:
                    line += ('\u2591\u2591\u2591')
            print(line)
            line = ''
        input('continue...')

    def setblock(
            self,
            loc,
            material,
            props=None,
            hide=False,
            lock=False,
            soft=False,
            blank=False):
        '''Put the block material at loc in the dungeon.

        Nothing is written to the world yet: the dungeon keeps its blocks until
        it is saved, and a later setblock at the same place replaces an
        earlier one. material is a Material, from materials.get() (such as
        materials.get('minecraft:oak_stairs[facing=east]')) or one of the meta
        materials (materials.meta_mossycobble). None removes the block from the
        dungeon, leaving the world's block there.

        - props: block state properties to set over the material's own, as a dict: {'facing': 'north'}.
        - hide: leave the block off the dungeon's maps.
        - lock: no later setblock can replace this block, unless it has lock too.
        - soft: only place the block if the world has air there, as for plants or decorations that shouldn't cut into the rock.
        - blank: show the block as empty on the maps.'''
        # If material is None, remove this block
        if material is None:
            if loc in self.blocks:
                del(self.blocks[loc])
            return

        # Build a block if we need to
        if loc not in self.blocks:
            self.blocks[loc] = Block(loc)

        if (loc.x >= 0 and
                loc.z >= 0 and
                loc.x < self.xsize * self.room_size and
                loc.z < self.zsize * self.room_size):
            self.heightmap[loc.x][loc.z] = min(loc.y,
                                               self.heightmap[loc.x][loc.z])

        # If the existing block is locked, abort
        # Unless we are requesting a locked block
        if self.blocks[loc].lock and lock == False:
            return

        # Setup the material
        self.blocks[loc].material = material

        # Block state properties to apply over the material's state
        self.blocks[loc].props = dict(props) if props else None

        # Hide this from the map generator if requested
        self.blocks[loc].hide = hide

        # Lock it
        self.blocks[loc].lock = lock

        # Soft blocks are only drawn when the world block is air
        self.blocks[loc].soft = soft

        # Blank blocks alway show as an empty cell.
        self.blocks[loc].blank = blank

    def delblock(self, loc):
        '''Remove the block at loc from the dungeon, so the world's block stays there.

        The same as setblock(loc, None).'''
        if loc in self.blocks:
            del self.blocks[loc]

    def getblock(self, loc):
        '''The Material placed at loc, or False if the dungeon has no block there.'''
        if loc in self.blocks:
            return self.blocks[loc].material
        return False

    def getstate(self, loc):
        '''The block state placed at loc (with its properties), or None.'''
        b = self.blocks.get(loc)
        if b is None or b.material is None:
            return None
        return b.material.with_props(b.props)

    def isair(self, loc):
        '''True if the dungeon has placed air (of any kind) at loc. False
        where it has placed another block, or none: there the world's own
        block stays, which may be air or not.'''
        b = self.blocks.get(loc)
        return b is not None and b.material is not None and materials.is_air(b.material)

    def findlocation(self):
        positions = {}
        sorted_p = []
        world = self.world
        if self.args.debug:
            print('Filtering for depth...')
        for key, value in self.good_chunks.items():
            # value is the ground's absolute y: the dungeon needs room
            # between it and the world's bottom, which is below y 0.
            if value - self.world.min_y >= (self.levels + 1) * self.room_height:
                positions[key] = value

        if (cfg.maximize_distance and len(self.dungeon_cache) > 0):
            if self.args.debug:
                print('Marking distances...')
            for key in list(positions.keys()):
                d = 2 ^ 64
                chunk = Vec(key[0], 0, key[1])
                for dungeon in self.dungeon_cache:
                    (x, z) = dungeon.split(",")
                    dpos = Vec(int(x) >> 4, 0, int(z) >> 4)
                    d = min(d, (dpos - chunk).mag2d())
                positions[key] = d

            sorted_p = sorted(iter(positions.items()),
                              reverse=True,
                              key=operator.itemgetter(1))
        else:
            sorted_p = list(positions.items())
            random.shuffle(sorted_p)

        if self.args.debug:
            print('Selecting a location...')
        all_chunks = set(positions.keys())
        # Offset is fill caves. Expand the size of the dungeon if fill_caves is
        # set. When recording the position, we'll center the dungeon in this
        # area.
        offset = 0
        if self.dinfo['fill_caves']:
            offset = 10
        for p, d in sorted_p:
            d_chunks = set()
            for x in range(self.xsize + offset):
                for z in range(self.zsize + offset):
                    d_chunks.add((p[0] + x, p[1] + z))
            if d_chunks.issubset(all_chunks):
                if self.args.debug:
                    print('Found: ', p)
                self.position = Vec((p[0] + (offset // 2)) * self.room_size,
                                    0,
                                    (p[1] + (offset // 2)) * self.room_size)
                if self.args.debug:
                    print('Final: ', self.position)
                if self.bury():
                    self.worldmap(world, positions)
                    return True
        if self.args.debug:
            print('No positions')
        return False

    def worldmap(self, world, positions, note=None):
        #rows, columns = os.popen('stty size', 'r').read().split()
        columns = 39
        all_chunks = world.chunk_positions()
        if self.args.spawn is None:
            scx = world.spawn[0] >> 4
            scz = world.spawn[2] >> 4
        else:
            scx = self.args.spawn[0]
            scz = self.args.spawn[1]
        spawn_chunk = Vec(scx, 0, scz)
        if note is not None:
            note_chunk = Vec( note.x >> 4, 0, note.z >> 4 )
        else:
            note_chunk = Vec(0,0,0)
        # Draw a nice little map of the dungeon location
        map_min_x = max(c[0] for c in all_chunks)
        map_max_x = min(c[0] for c in all_chunks)
        map_min_z = max(c[1] for c in all_chunks)
        map_max_z = min(c[1] for c in all_chunks)
        for p in self.good_chunks:
            map_min_x = min(map_min_x, p[0] + 1)
            map_max_x = max(map_max_x, p[0] - 1)
            map_min_z = min(map_min_z, p[1] + 1)
            map_max_z = max(map_max_z, p[1] - 1)

        # Include spawn
        map_min_x = min(map_min_x, spawn_chunk.x)
        map_max_x = max(map_max_x, spawn_chunk.x)
        map_min_z = min(map_min_z, spawn_chunk.z)
        map_max_z = max(map_max_z, spawn_chunk.z)

        if map_max_x - map_min_x + 1 >= int(columns):
            print('Map too wide for terminal:', map_max_x - map_min_x)
            return

        sx = self.position.x // self.room_size
        sz = self.position.z // self.room_size
        if self.args.debug:
            print('spos:', Vec(sx, 0, sz))
        d_box = Box(Vec(sx, 0, sz), self.xsize, world.max_y + 1, self.zsize)

        for z in range(map_min_z - 1, map_max_z + 2):
            for x in range(map_min_x - 1, map_max_x + 2):
                if (Vec(x, 0, z) == spawn_chunk):
                    sys.stdout.write('SS')
                elif (x == 0 and z == 0):
                    sys.stdout.write('00')
                elif (Vec(x, 0, z) == Vec(sx, 0, sz)):
                    sys.stdout.write('XX')
                elif (Vec(x, 0, z) == note_chunk):
                    sys.stdout.write('@@')
                elif (d_box.containsPoint(Vec(x, 64, z))):
                    sys.stdout.write('##')
                elif ((x, z) in list(positions.keys())):
                    sys.stdout.write('++')
                elif ((x, z) in list(self.good_chunks.keys())):
                    sys.stdout.write('--')
                else:
                    sys.stdout.write('``')
            print()

    def bury(self, manual=False):
        if self.args.debug:
            print('Burying dungeon...')
        min_depth = (self.levels + 1) * self.room_height

        d_chunks = set()
        p = (self.position.x // self.room_size,
             self.position.z // self.room_size)
        for x in range(self.xsize):
            for z in range(self.zsize):
                d_chunks.add((p[0] + x, p[1] + z))

        # The dungeon's biome is the most common one at the surface
        biomes = collections.Counter(
            self.world.read_chunk(*chunk).surface_biome() for chunk in sorted(d_chunks))
        self.biome = biomes.most_common(1)[0][0]

        depth = self.world.max_y + 1
        for chunk in d_chunks:
            if (chunk not in self.good_chunks):
                d1 = findChunkDepth(Vec(chunk[0], 0, chunk[1]), self.world)
                self.good_chunks[chunk] = d1
            else:
                d1 = self.good_chunks[chunk]
            d1 -= 2
            if not manual:
                # Too shallow (not enough room above the world's bottom)
                if (d1 - self.world.min_y < min_depth):
                    return False
                # Too high
                elif (d1 > self.world.max_y + 1 - 27):
                    return False

            depth = min(depth, d1)

        if not manual:
            self.position = Vec(self.position.x,
                                depth,
                                self.position.z)
        return True

    def snow(self, pos, limit=16):
        b = self.getblock(pos)
        if (b and b != materials.get('minecraft:air')):
            return

        count = 1
        b = self.getblock(pos.down(count))
        while (count <= limit and (b == False or b == materials.get('minecraft:air'))):
            count += 1
            b = self.getblock(pos.down(count))

        if count > limit:
            return

        if not b:
            soft = True
        else:
            soft = False
        if self.getblock(pos.down(count)) in materials.heightmap_solids:
            self.setblock(pos.down(count - 1), materials.get('minecraft:snow'), soft=soft)
            # print 'snow placed: ',pos.down(count-1), soft

    def vines(self, pos, grow=False):
        b = self.getblock(pos)
        # Something here already
        if (b and b != materials.get('minecraft:air')):
            return

        if not b:
            soft = True
        else:
            soft = False

        # Look around for something to attach to
        props = {'up': 'false'}
        attached = False
        for side, face, neighbour in (('south', 'north', pos.s(1)), ('west', 'east', pos.w(1)),
                                      ('north', 'south', pos.n(1)), ('east', 'west', pos.e(1))):
            # The vine's side clings to the neighbour's facing face.
            state = self.getstate(neighbour)
            solid = state is not None and materials.full_face(state, face)
            props[side] = 'true' if solid else 'false'
            attached = attached or solid
        # Nothing to attach to
        if not attached:
            return
        self.setblock(pos, materials.get('minecraft:vine[up=true]'), props, soft=soft)
        if not grow:
            return
        pos = pos.down(1)
        b = self.getblock(pos)
        while ((b == False or b == materials.get('minecraft:air')) and random.randint(1, 100) < 75):
            if not b:
                soft = True
            else:
                soft = False
            self.setblock(pos, materials.get('minecraft:vine[up=true]'), props, soft=soft)
            pos = pos.down(1)
            b = self.getblock(pos)

    def cobwebs(self, c1, c3):
        '''Grow cobwebs in a volume. They concentrate at the top, and are more
        likely to appear in air blocks bound by multiple solid blocks.'''
        webs = {}
        top = min(c1.y, c3.y)
        for p in iterate_cube(c1, c3):
            if (p not in self.blocks or
                    self.blocks[p].material != materials.get('minecraft:air')):
                continue
            count = 0
            chance = 80 - (p.y - top) * 14
            for q in (Vec(1, 0, 0), Vec(-1, 0, 0),
                      Vec(0, 1, 0), Vec(0, -1, 0),
                      Vec(0, 0, 1), Vec(0, 0, -1)):
                if (p + q in self.blocks and
                        self.blocks[p + q].material != materials.get('minecraft:air') and
                        random.randint(1, 100) <= chance):
                    count += 1
            if count >= 3:
                webs[p] = True
        for p, q in list(webs.items()):
            self.setblock(p, materials.get('minecraft:cobweb'))

    def processBiomes(self):
        '''Add vines and snow according to biomes.'''
        wp = Vec(self.position.x, 0, self.position.z)
        count = self.xsize * 16 * self.zsize * 16
        self.pm.init(count, label='Processing biomes:')
        chunk_biomes = {}
        for p in iterate_cube(Vec(0, 0, 0),
                              Vec(self.xsize * 16 - 1, 0, self.zsize * 16 - 1)):
            self.pm.update_left(count)
            count -= 1
            cx = (p.x + wp.x) // 16
            cz = (p.z + wp.z) // 16
            if (cx, cz) not in chunk_biomes:
                chunk_biomes[(cx, cz)] = self.world.read_chunk(cx, cz).surface_biomes()
            biome = chunk_biomes[(cx, cz)][(p.z + wp.z) % 16, (p.x + wp.x) % 16]
            # Vines
            if biome in VINE_BIOMES:
                h = 0
                try:
                    h = min(self.heightmap[p.x - 1][p.z], h)
                except IndexError:
                    pass
                try:
                    h = min(self.heightmap[p.x + 1][p.z], h)
                except IndexError:
                    pass
                try:
                    h = min(self.heightmap[p.x][p.z - 1], h)
                except IndexError:
                    pass
                try:
                    h = min(self.heightmap[p.x][p.z + 1], h)
                except IndexError:
                    pass
                if h == 0:
                    continue
                for q in iterate_cube(Vec(p.x, h, p.z),
                                      Vec(p.x, 0, p.z)):
                    if random.randint(1, 100) < 20:
                        self.vines(q, grow=True)
            # Snow
            if game.is_snowy(biome):
                h = self.heightmap[p.x][p.z]
                if (h < 0):
                    self.snow(Vec(p.x, h - 1, p.z), limit=abs(h - 1))

        self.pm.set_complete()

    def getspawnertags(self, entity, tier, loc):
        entity = entity.lower()

        # Use spawner tags from config
        if tier == cfg.max_mob_tier:
            SpawnCount = cfg.treasure_SpawnCount
            SpawnMaxNearbyEntities = cfg.treasure_SpawnMaxNearbyEntities
            SpawnMinDelay = cfg.treasure_SpawnMinDelay
            SpawnMaxDelay = cfg.treasure_SpawnMaxDelay
            SpawnRequiredPlayerRange = cfg.treasure_SpawnRequiredPlayerRange
        else:
            SpawnCount = cfg.SpawnCount
            SpawnMaxNearbyEntities = cfg.SpawnMaxNearbyEntities
            SpawnMinDelay = cfg.SpawnMinDelay
            SpawnMaxDelay = cfg.SpawnMaxDelay
            SpawnRequiredPlayerRange = cfg.SpawnRequiredPlayerRange

        # See if we have a custom spawner file match and return it if we do.
        if entity.startswith('file_'):
            entity = entity[5:] # Strip 'file_'
            if entity in list(cfg.custom_spawners.keys()):
                filepath = cfg.custom_spawners[entity]
                root_tag = get_tile_entity_tags(
                    eid='mob_spawner',
                    Pos=loc,
                    SpawnCount=SpawnCount,
                    MinSpawnDelay=SpawnMinDelay,
                    MaxSpawnDelay=SpawnMaxDelay,
                    MaxNearbyEntities=SpawnMaxNearbyEntities,
                    RequiredPlayerRange=SpawnRequiredPlayerRange,
                )
                root_tag = tagsfromfile(filename=filepath, defaults=root_tag)
                return root_tag
            else: # Spawner not in our list!
                entity = 'bat'

        # To bypass a technical limitation, replace '!' with ':'
        if '!' in entity:
            entity = entity.replace('!',':',1)
        else: # Otherwise, we don't have a namespace prefix: a vanilla mob.
            entity = game.qualify(entity)

        spawndata_tag = mctags.Compound({'id': mctags.String(entity)})

        root_tag = get_tile_entity_tags(
            eid='mob_spawner',
            Pos=loc,
            SpawnCount=SpawnCount,
            MinSpawnDelay=SpawnMinDelay,
            MaxSpawnDelay=SpawnMaxDelay,
            MaxNearbyEntities=SpawnMaxNearbyEntities,
            RequiredPlayerRange=SpawnRequiredPlayerRange,
            SpawnData=spawndata_tag
        )
        return root_tag

    def addsign(self, loc, text1, text2, text3, text4):
        '''Write four lines of text on the sign at loc.

        Put a sign block there with setblock first.'''
        self.tile_ents[loc] = mctags.sign((loc.x, loc.y, loc.z), [text1, text2, text3, text4])

    def addspawner(self, loc, entity='', tier=-1):
        '''Set up the monster spawner at loc.

        Put a minecraft:spawner block there with setblock first. entity is the
        mob to spawn: a mob id or one of the custom spawners. Without one, a
        mob is picked from the config's [mobs.N] tiers: tier, or else the tier
        for the spawner's depth.'''
        if (entity == ''):
            level = loc.y // self.room_height
            if (cfg.max_mob_tier == 0 or level < 0):
                tier = 0
            elif tier == -1:
                if (self.levels > 1):
                    tier = (float(level) /
                            float(self.levels - 1) *
                            float(cfg.max_mob_tier - 2)) + 1.5
                    tier = int(min(cfg.max_mob_tier - 1, tier))
                else:
                    tier = cfg.max_mob_tier - 1
            entity = weighted_choice(cfg.master_mobs[tier])
            # print 'Spawner: lev=%d, tier=%d, ent=%s' % (level, tier, entity)
        root_tag = self.getspawnertags(entity, tier, loc)
        self.tile_ents[loc] = root_tag

    def addnoteblock(self, loc, clicks=0):
        '''Tune the note block at loc. The pitch is a block state property
        now (0-24), not block entity data.'''
        if loc in self.blocks and self.blocks[loc].material is not None and \
                self.blocks[loc].material.block == 'minecraft:note_block':
            props = dict(self.blocks[loc].props or {})
            props['note'] = str(clicks % 25)
            self.blocks[loc].props = props
        else:
            self.setblock(loc, materials.get('minecraft:note_block'), {'note': str(clicks % 25)})

    def addlectern(self, loc, book=None, page=1, facing='north'):
        '''Put a book on the lectern at loc, open at page (counting from 1).

        book is an item tag: a written_book, such as
        self.inventory.loadrandbooktext() returns, or a writable_book. The
        default is an empty book and quill. If there is no lectern at loc,
        one is placed, facing ``facing``.'''
        block = self.blocks.get(loc)
        if block is not None and block.material is not None and \
                block.material.block == 'minecraft:lectern':
            props = dict(block.props or {})
            props['has_book'] = 'true'
            block.props = props
        else:
            self.setblock(loc, materials.get('minecraft:lectern'),
                          {'facing': facing, 'has_book': 'true'})
        self.tile_ents[loc] = mctags.lectern((loc.x, loc.y, loc.z), book, page)

    def addchest(self, loc, tier=-1, loot=[], name=None, lock=None, eid='chest'):
        '''Fill the chest (or other container) at loc with loot.

        Put the chest block there with setblock first. Without loot, the items
        are rolled from a loot tier: tier, or else the tier for the chest's
        depth. loot is a list of loot items to use instead; None leaves the
        chest empty. name is the container's name and lock the name an item
        needs to open it. eid is the block entity's id: chest, trapped_chest,
        barrel, dispenser and so on.'''
        level = loc.y // self.room_height
        if (tier < 0):
            if (self.levels > 1):
                tierf = (float(level) /
                         float(self.levels - 1) *
                         float(loottable._maxtier - 2)) + 1.5
                tierf = min(loottable._maxtier - 1, tierf)
            else:
                tierf = loottable._maxtier - 1
            tier = max(1, int(tierf))
        elif tier > loottable._maxtier:
            tier = loottable._maxtier
        if self.args.debug:
            print('Adding chest: level',level+1,'tier',tier)

        root_tag = get_tile_entity_tags(
            eid=eid,
            CustomName=name,
            Lock=lock,
            Pos=loc
        )
        inv_tag = root_tag['Items']
        if loot is None:
            loot = []
        elif len(loot) == 0:
            loot = list(loottable.rollLoot(tier, level + 1))
        for i in loot:
            item_tag = self.inventory.buildItemTag(i)
            inv_tag.append(item_tag)
        self.tile_ents[loc] = root_tag

    def addchestitem_tag(self, loc, item_tag):
        '''Add an item to an existing chest'''
        # No chest here!
        if (
            loc not in self.tile_ents or
            self.tile_ents[loc]['id'] not in _ITEM_HOLDERS
        ):
            return False
        root_tag = self.tile_ents[loc]
        slot = len(root_tag['Items'])
        # Chest is full
        if slot > 26:
            return False
        # Callers may place the same tag more than once; each chest gets its
        # own copy so slots don't clash.
        item_tag = copy.deepcopy(item_tag)
        item_tag['Slot'] = mctags.Byte(slot)
        root_tag['Items'].append(item_tag)
        return True

    def addchesttrap(self, loc, name=None, count=None):
        '''Load the dispenser at loc with a random trap from the config's [chest_traps].

        Put the dispenser block there with setblock first. name and count are
        ignored: the trap and its count always come from the config.'''
        name = weighted_choice(cfg.master_chest_traps)
        count = int(cfg.lookup_chest_traps[name][1])
        self.addtrap(loc, name=name, count=count)

    def addtrap(self, loc, name=None, count=None):
        '''Load the dispenser at loc with count of the item name.

        Put the dispenser block there with setblock first. Without a name, a
        random trap from the config's [chest_traps] is used; without a count,
        the config's count for it.'''
        if name is None:
            name = weighted_choice(cfg.master_chest_traps)
        if count is None:
            count = int(cfg.lookup_chest_traps[name][1])
        # sanity check for count
        if count > 9 * 64:
            print('\nFATAL: Item count for dispenser trap too large! Max number of items is 9x64 = 576! Check config file.')
            print('Item name:', name)
            print('Count:', count)
            sys.exit()
        root_tag = get_tile_entity_tags(eid='dispenser', Pos=loc)
        inv_tag = root_tag['Items']
        # fill slots of dispenser trap
        item = loottable.items.byName(name)
        slot = 0
        while count > 0:
            loot = loottable.Loot.of(item, min(count, 64), slot)
            inv_tag.append(self.inventory.buildItemTag(loot))
            count -= 64
            slot += 1
        self.tile_ents[loc] = root_tag

    def addbanner(self, loc, base, patterns):
        '''Colour the banner block already at loc ``base`` (a dye colour
        name) and give it ``patterns``: [(colour, pattern id), ...].'''
        block = self.blocks[loc]
        block.material = materials.coloured(block.material, base)
        self.addtileentity(get_tile_entity_tags(eid='banner', Pos=loc, Patterns=patterns))

    def adddungeonbanner(self, loc):
        '''Colour the banner block at loc with this dungeon's own flag design.'''
        self.addbanner(loc, self.flagdesign['base'], self.flagdesign['patterns'])

    def addendgateway(self, loc, exitloc):
        '''Make the end gateway block at loc send players to exitloc.

        Put a minecraft:end_gateway block there with setblock first.'''
        root_tag = get_tile_entity_tags(eid="end_gateway",Pos=loc,ExitPos=exitloc,ExactTeleport=1)
        self.addtileentity(root_tag)

    def addflowerpot(self, loc, plant='minecraft:air'):
        '''Put a plant (a block id, e.g. minecraft:poppy) in the flower pot
        at loc. Potted plants are blocks of their own (minecraft:potted_poppy,
        ...); an unpottable plant leaves the pot empty.'''
        pot = materials.get('minecraft:flower_pot')
        if not materials.is_air(plant):
            potted = 'minecraft:potted_' + plant.split(':', 1)[1]
            if known_block(potted):
                pot = materials.get(potted)
            else:
                print('WARNING: %s cannot be potted.' % plant)
        if loc in self.blocks:
            self.blocks[loc].material = pot
            self.blocks[loc].props = None
        else:
            self.setblock(loc, pot)

    def addentity(self, root_tag):
        '''Add an entity (a mob, an item frame and so on), given as its NBT.

        The tags come from utils.get_entity_mob_tags, get_entity_other_tags and
        the like.'''
        self.ents.append(root_tag)

    def addtileentity(self, root_tag):
        '''Add a block entity, given as its NBT, at the x, y and z in its tags.

        For block entities the add functions don't cover. The block itself
        still has to be placed with setblock.'''
        loc = Vec(int(root_tag['x']), int(root_tag['y']), int(root_tag['z']))
        self.tile_ents[loc] = root_tag

    def setroom(self, coord, room):
        if coord not in self.rooms:
            self.rooms[coord] = room
            # print 'setroom:', coord
            return room.placed()
        print('FATAL: Tried to place a room in a filled location!')
        print(coord)
        for p in list(self.rooms.keys()):
            print(p, end=' ')
        print()
        sys.exit()

    def genrooms(self):
        # Generate the maze used for room and hall placement.
        # stairwells contains the lower half of a stairwell.
        self.stairwells = []
        entrance_pos = None
        exit_pos = None
        # The size of our dungeon. Note this is once less in the depth
        # dimension, because for most of the dungeon we don't want multilevel
        # rooms to extend to the last level.
        dsize = Vec(self.xsize, self.levels - 1, self.zsize)
        # Some convenient lookups.
        # dirs holds vectors for moving in a cardinal direction.
        dirs = {'N': Vec(0, 0, -1),
                'E': Vec(1, 0, 0),
                'S': Vec(0, 0, 1),
                'W': Vec(-1, 0, 0)}
        # sides maps a dir to a room side for hall placement.
        sides = {'N': 0,
                 'E': 1,
                 'S': 2,
                 'W': 3}
        # opposite sides for setting the matching hall in the adjacent room.
        osides = {'N': 2,
                  'E': 3,
                  'S': 0,
                  'W': 1}
        # dkeys holds our valid directions.
        dkeys = list(dirs.keys())
        # Our maze state flags
        state = MazeCell.states

        # Start in a random location on level 1, unless the -e
        # options was used.
        if (self.args.entrance is not None):
            x = self.args.entrance[0]
            z = self.args.entrance[1]
        else:
            x = random.randint(0, self.xsize - 1)
            z = random.randint(0, self.zsize - 1)

        # A maximum "depth" value. (depth being distance from the level
        # entrance) No one room can be this deep on a single # level.
        maxdepth = self.xsize * self.zsize * self.levels + 1
        # A disjoint set in which to keep our room sets.
        ds = DisjointSet()
        # Generate a maze for each level.
        for y in range(self.levels):
            # If we are on the last level, allow rooms on this level. Normally
            # we don't allow rooms to extend to the last level to prevent multi
            # level rooms from crossing the treasure chamber.
            if (y == self.levels - 1):
                dsize = dsize.down(1)
            # The level starts here.
            level_start = Vec(x, y, z)
            # The first cell contains an entrance. This is a tower if we are on
            # level 1, otherwise it's a stairwell.
            if (y == 0):
                # Add the entrance cell to the stairwells list.
                self.stairwells.append(Vec(x, y, z))
                # For all levels except the last level, rooms can be as big as
                # they want. For the last level it has to be 1x1x1.
                maxsize = Vec(10, 18, 10)
                if (y == self.levels - 1):
                    maxsize = Vec(1, 1, 1)
                # Pick an entrance capable room, place it, find the room that
                # contains the actual entrance (for multi-tile rooms) and place
                # the entrance feature there. Record the entrance feature for
                # later use.
                entrance_pos = level_start
                room, pos = rooms.pickRoom(self, dsize, level_start,
                                           entrance=True, maxsize=maxsize)
                ps = self.setroom(pos, room)
                eroom = self.rooms[entrance_pos]
                feature = features.new('entrance', eroom)
                eroom.features.append(feature)
                feature.placed()
                self.entrance = feature
                # Mark cell as connected or used.
                # Cells on this level are marked as connected so we can branch
                # off of them as needed. Cells on other levels are marked as
                # used, so they can be connected to later. Each set of cells on
                # other levels is its own set in the disjoint set so we can
                # mange connections to them later.
                roots = {}
                for p in ps:
                    if p.y == y:
                        self.maze[p].state = state.CONNECTED
                        self.maze[p].depth = maxdepth
                    else:
                        root1 = ds.find(p)
                        if p.y in list(roots.keys()):
                            ds.union(root1, roots[p.y])
                        else:
                            roots[p.y] = root1
                        self.maze[p].state = state.USED
                        self.maze[p].depth = maxdepth
                # Pick a random cell as the current cell.
                p = choice(ps)
                x = p.x
                z = p.z
            else:
                # Any other start cell on a lower level is a stairwell
                self.stairwells.append(Vec(x, y, z))
                maxsize = Vec(10, 18, 10)
                if (y == self.levels - 1):
                    maxsize = Vec(1, 1, 1)
                room, pos = rooms.pickRoom(self, dsize, level_start,
                                           stairwell=True, maxsize=maxsize)
                ps = self.setroom(pos, room)
                eroom = self.rooms[level_start]
                feature = features.new(weighted_choice(cfg.master_stairwells),
                                       eroom)

                eroom.features.append(feature)
                feature.placed()
                roots = {}
                for p in ps:
                    if p.y == y:
                        self.maze[p].state = state.CONNECTED
                        self.maze[p].depth = maxdepth
                    else:
                        root1 = ds.find(p)
                        if p.y in list(roots.keys()):
                            ds.union(root1, roots[p.y])
                        else:
                            roots[p.y] = root1
                        self.maze[p].state = state.USED
                        self.maze[p].depth = maxdepth
                p = choice(ps)
                x = p.x
                z = p.z
                # Upstairs. Override the feature of the room above to blank so
                # it can hold the stairwell.
                posup = level_start.up(1)
                room = self.rooms[posup]
                feature = features.new('blank', room)
                room.features.append(feature)
                feature.placed()
            # If we are on the last level, place a treasure room.
            if (y == self.levels - 1):
                # Try to find a location as far away from the level_start as
                # possible.
                pos = Vec(0, y, 0)
                if (level_start.x < self.xsize // 2):
                    pos.x = self.xsize - 1
                if (level_start.z < self.zsize // 2):
                    pos.z = self.zsize - 1
                exit_pos = pos
                # Pick a treasure capable room
                room, pos = rooms.pickRoom(self, dsize, pos, treasure=True,
                                           room_list=cfg.master_treasure,
                                           default='pitwitharchers')
                ps = self.setroom(pos, room)
                feature = features.new('blank', room)
                room.features.append(feature)
                floor = floors.new('blank', room)
                room.floors.append(floor)
                # Place all these cells into a RESTRICTED set for connection
                # later. These have a depth of zero, since we don't want to
                # count them in the depth calculation. This helps keep shortcuts
                # to the treasure room to a minimum.
                root1 = ds.find(pos)
                for p in ps:
                    root2 = ds.find(p)
                    if root1 != root2:
                        ds.union(root1, root2)
                    self.maze[p].state = state.RESTRICTED
                    if self.maze[p].depth >= 0:
                        self.maze[p].depth = 0
            while True:
                # Walk the maze.
                if self.args.debug:
                    self.printmaze(y, cursor=Vec(x, y, z))
                # Shuffle the directions.
                random.shuffle(dkeys)
                # Store the last known cell.
                lx = x
                lz = z
                # Work through all possible directions, looking for a valid
                # one.
                for d in dkeys:
                    # (nx, nz) is the next cell to consider.
                    nx = x + dirs[d].x
                    nz = z + dirs[d].z
                    # Check to see if the next cell is valid. It must
                    # be within the bounds of the level, and not yet connected.
                    if (nx >= 0 and
                        nz >= 0 and
                        nx < self.xsize and
                        nz < self.zsize and
                        (self.maze[Vec(nx, y, nz)].state == state.BLANK or
                         self.maze[Vec(nx, y, nz)].state == state.USED)):
                        # For blank cells, we generate a new room
                        if self.maze[Vec(nx, y, nz)].state == state.BLANK:
                            room, pos = rooms.pickRoom(
                                self, dsize, Vec(
                                    nx, y, nz))
                            ps = self.setroom(pos, room)
                            roots = {}
                            for p in ps:
                                # Set the depth to maxdepth. Later we will calculate
                                # this. Connect the new cells
                                if p.y == y:
                                    self.maze[p].state = state.CONNECTED
                                    self.maze[p].depth = maxdepth
                                else:
                                    root1 = ds.find(p)
                                    if p.y in list(roots.keys()):
                                        ds.union(root1, roots[p.y])
                                    else:
                                        roots[p.y] = root1
                                    self.maze[p].state = state.USED
                                    self.maze[p].depth = maxdepth
                        # For used rooms, we grab the set of rooms and pick a
                        # random one. Reset all the room to connected.
                        else:
                            root = ds.find(Vec(nx, y, nz))
                            sets = ds.split_sets()
                            ps = sets[root]
                            for p in ps:
                                self.maze[p].state = state.CONNECTED
                        # Mark the halls leaving the current cell and the
                        # next cell as connected. We'll set the hall class
                        # later.
                        self.halls[x][y][z][sides[d]] = 1
                        self.halls[nx][y][nz][osides[d]] = 1
                        # Set the current cell.
                        p = choice(ps)
                        x = p.x
                        z = p.z
                        # We found a good cell, no need to look further.
                        break

                # If we're stuck, hunt for a new starting cell. If
                # the above loop found a direction to move then we skip
                # this. Otherwise we start at (0,0) and try to find an
                # disconnected cell that has a connected neighbor we can
                # connect to.
                if (lx == x and lz == z):
                    # print 'Hunting...'
                    for p in iterate_plane(Vec(0, y, 0),
                                           Vec(self.xsize - 1, y, self.zsize - 1)):
                        # Cell was connected, keep looking.
                        if (self.maze[Vec(p.x, y, p.z)].state ==
                                state.CONNECTED
                                or
                                self.maze[Vec(p.x, y, p.z)].state ==
                                state.RESTRICTED):
                            continue
                        # Cell is disconnected. Let's try to connect it to a
                        # neighbor. First, catalog which directions have a
                        # connected neighbor.
                        neighbors = []
                        for d in dkeys:
                            key = Vec(p.x, y, p.z) + dirs[d]
                            if(key in self.maze and
                               self.maze[key].state == state.CONNECTED):
                                neighbors.append(d)
                        # If there are no connected neighbors, keep looking.
                        if (len(neighbors) == 0):
                            continue
                        # We found one! Pick a random connected neighbor cell
                        # and connect the halls. Set our current cell and move
                        # on like nothing is wrong.
                        d = random.choice(neighbors)
                        x = p.x
                        z = p.z
                        ox = x + dirs[d].x
                        oz = z + dirs[d].z
                        # If this is a BLANK cell, generate a new room.
                        if (self.maze[Vec(x, y, z)].state == state.BLANK):
                            room, pos = rooms.pickRoom(
                                self, dsize, Vec(
                                    x, y, z))
                            ps = self.setroom(pos, room)
                            roots = {}
                            for p in ps:
                                if p.y == y:
                                    self.maze[p].state = state.CONNECTED
                                    self.maze[p].depth = maxdepth
                                else:
                                    root1 = ds.find(p)
                                    if p.y in list(roots.keys()):
                                        ds.union(root1, roots[p.y])
                                    else:
                                        roots[p.y] = root1
                                    self.maze[p].state = state.USED
                                    self.maze[p].depth = maxdepth
                        # For used rooms, we grab the set of rooms and pick a
                        # random one. Set all the rooms to connected.
                        else:
                            root = ds.find(Vec(x, y, z))
                            sets = ds.split_sets()
                            ps = sets[root]
                            for p in ps:
                                self.maze[p].state = state.CONNECTED
                        self.halls[x][y][z][sides[d]] = 1
                        self.halls[ox][y][oz][osides[d]] = 1
                        p = choice(ps)
                        x = p.x
                        z = p.z
                        break

                # If the last cell and current cell are still the same (we could
                # not move, and the hunt failed) then we've filled the level.
                # Recalculate the depth tree, find the deepest cell on
                # this level, and use it for the stairwell (starting point)
                # on the next.
                if (lx == x and lz == z):
                    # Sprinkle some extra hallways into the dungeon using the
                    # loops config parameter.
                    for p in iterate_plane(Vec(0, y, 0),
                                           Vec(self.xsize - 1, y, self.zsize - 1)):
                        for d in list(dirs.keys()):
                            nx = p.x + dirs[d].x
                            nz = p.z + dirs[d].z
                            if (nx >= 0 and
                                    nz >= 0 and
                                    nx < self.xsize and
                                    nz < self.zsize):
                                if (self.halls[p.x][y][p.z][sides[d]] != 1 and
                                        self.halls[nx][y][nz][osides[d]] != 1 and
                                        random.randint(1, 100) <= cfg.loops):
                                    self.halls[p.x][y][p.z][sides[d]] = 1
                                    self.halls[nx][y][nz][osides[d]] = 1
                    if self.args.debug:
                        print('Post loops:')
                        self.printmaze(y, cursor=Vec(x, y, z))
                    # Rebuild the depth tree.
                    # The first room on this level has a depth of 1
                    self.maze[level_start].depth = 1
                    recurse = True
                    while (recurse):
                        recurse = False
                        for p in iterate_plane(Vec(0, y, 0),
                                               Vec(self.xsize - 1, y, self.zsize - 1)):
                            if (self.maze[Vec(p.x, y, p.z)].depth == maxdepth):
                                recurse = True
                                depth = maxdepth
                                for d in list(dirs.keys()):
                                    if (self.halls[p.x][y][p.z][sides[d]] == 1):
                                        depth = min(
                                            self.maze[Vec(p.x, y, p.z) + dirs[d]].depth + 1,
                                            self.maze[Vec(p.x, y, p.z)].depth)
                                        self.maze[
                                            Vec(p.x, y, p.z)].depth = depth
                    # Find the deepest cell on this level that can contain a
                    # stairwell.
                    depth = 0
                    for p in iterate_plane(Vec(0, y, 0),
                                           Vec(self.xsize - 1, y, self.zsize - 1)):
                        if (self.maze[Vec(p.x, y, p.z)].depth > depth and
                                self.rooms[Vec(p.x, y, p.z)]._is_stairwell):
                            depth = self.maze[Vec(p.x, y, p.z)].depth
                            x = p.x
                            z = p.z
                    break

        # Connect the treasure room. Find the deepest cell that has a neighbor
        # with a depth of zero and connect it.
        depth = 0
        point = Vec(0, 0, 0)
        opoint = Vec(0, 0, 0)
        dr = 'N'
        for p in iterate_plane(Vec(0, y, 0), Vec(self.xsize - 1, y, self.zsize - 1)):
            if (self.maze[Vec(p.x, y, p.z)].depth > depth):
                for d, v in list(dirs.items()):
                    if (p + v in self.maze and self.maze[p + v].depth == 0):
                        point = p
                        opoint = p + v
                        depth = self.maze[Vec(p.x, y, p.z)].depth
                        dr = d
        self.halls[point.x][y][point.z][sides[dr]] = 1
        self.halls[opoint.x][y][opoint.z][osides[dr]] = 1
        if self.args.debug:
            print('Post treasure:')
            self.printmaze(y, cursor=Vec(x, y, z))

        self.entrance_pos = entrance_pos
        if self.args.debug:
            print('Entrance:', entrance_pos)
            print('Exit:', exit_pos)

    def genhalls(self):
        '''Step through all rooms and generate halls where possible'''
        for y in range(self.levels):
            for x in range(self.xsize):
                for z in range(self.zsize):
                    pos = Vec(x, y, z)
                    if (pos not in self.rooms):
                        continue
                    for d in range(4):
                        if (self.halls[x][y][z][d] == 1 and
                                self.rooms[pos].hallLength[d] > 0):
                            hall_list = weighted_shuffle(cfg.master_halls)
                            hall_list.insert(0, 'Blank')
                            while (len(hall_list)):
                                newhall = hall_list.pop()
                                newsize = halls.sizeByName(newhall)
                                nextpos = pos + pos.d(d)
                                nextd = (d + 2) % 4
                                # Get valid offsets for this room
                                # and the adjoining room.
                                # First test the current room.
                                result1 = self.rooms[pos].testHall(
                                    d,
                                    newsize,
                                    self.rooms[nextpos].hallSize[nextd][0],
                                    self.rooms[nextpos].hallSize[nextd][1])
                                result2 = self.rooms[nextpos].testHall(
                                    nextd,
                                    newsize,
                                    self.rooms[pos].hallSize[d][0],
                                    self.rooms[pos].hallSize[d][1])
                                if (result1 is not False and
                                        result2 is not False):
                                    offset = randint(min(result1[0],
                                                         result2[0]),
                                                     max(result1[1],
                                                         result2[1]))
                                    self.rooms[pos].halls[d] = \
                                        halls.new(newhall, self.rooms[pos], d,
                                                  offset)
                                    self.rooms[nextpos].halls[nextd] = \
                                        halls.new(newhall, self.rooms[nextpos],
                                                  nextd, offset)
                                    hall_list = []
                        else:
                            self.rooms[pos].halls[d] = halls.new(
                                'blank',
                                self.rooms[pos],
                                d,
                                6)

    def genhalltraps(self):
        '''Place hallway traps'''
        # Some lookups
        d = enum('N', 'E', 'S', 'W')
        dv = [
            Vec(0, 0, -1),
            Vec(1, 0, 0),
            Vec(0, 0, 1),
            Vec(-1, 0, 0)
        ]

        # First, lets create a list of E-W and N-S halls.
        # Record hall position (NW corner), width, ;ength, direction.
        halls = []
        for y in range(0, self.levels):
            for z in range(0, self.zsize):
                for x in range(0, self.xsize):
                    p1 = Vec(x, y, z)
                    r1 = self.rooms[p1]
                    # W-E hall
                    if (r1.halls[d.E]._name != 'blank'):
                        r2 = self.rooms[p1 + dv[d.E]]
                        if (
                            r1.features[0]._is_secret is not True and
                            r2.features[0]._is_secret is not True
                        ):
                            offset = r1.halls[d.E].offset
                            size = r1.halls[d.E].size
                            pos = Vec(
                                p1.x * 16,
                                p1.y * 6,
                                p1.z * 16
                            ) + Vec(
                                16 - r1.hallLength[d.E],
                                0,
                                offset
                            )
                            length = r1.hallLength[d.E] + r2.hallLength[d.W]
                            halls.append({
                                'pos': pos,
                                'size': size,
                                'length': length,
                                'direction': d.E,
                            })
                    # N-S hall
                    if (r1.halls[d.S]._name != 'blank'):
                        r2 = self.rooms[p1 + dv[d.S]]
                        if (
                            r1.features[0]._is_secret is not True and
                            r2.features[0]._is_secret is not True
                        ):
                            offset = r1.halls[d.S].offset
                            size = r1.halls[d.S].size
                            pos = Vec(
                                p1.x * 16,
                                p1.y * 6,
                                p1.z * 16
                            ) + Vec(
                                offset,
                                0,
                                16 - r1.hallLength[d.S]
                            )
                            length = r1.hallLength[d.S] + r2.hallLength[d.N]
                            halls.append({
                                'pos': pos,
                                'size': size,
                                'length': length,
                                'direction': d.S,
                            })

        # Assign a hall trap class to each hall.
        for hall in halls:
            # Weighted shuffle the traps, and default to Blank.
            trap_list = weighted_shuffle(cfg.master_hall_traps)
            trap_list.insert(0, 'Blank')

            while (len(trap_list)):
                trapname = trap_list.pop()
                trap = hall_traps.new(
                    trapname,
                    self,
                    hall['pos'],
                    hall['size'],
                    hall['length'],
                    hall['direction']
                )
                if (
                    trap._min_width <= hall['size'] <= trap._max_width and
                    trap._min_length <= hall['length'] <= trap._max_length
                ):
                    self.hall_traps.append(trap)
                    trap_list = []

    def genfloors(self):
        for pos in self.rooms:
            if (len(self.rooms[pos].floors) == 0):
                floor = floors.new(weighted_choice(cfg.master_floors),
                                   self.rooms[pos])
                self.rooms[pos].floors.append(floor)

    def genfeatures(self):
        for pos in self.rooms:
            if (len(self.rooms[pos].features) == 0):
                feature = features.new(weighted_choice(cfg.master_features),
                                       self.rooms[pos])
                self.rooms[pos].features.append(feature)
                feature.placed()

    def genruins(self):
        for pos in self.rooms:
            if (pos.y == 0 and
                    len(self.rooms[pos].ruins) == 0):
                if pos == self.entrance.parent.pos:
                    try:
                        ruin = ruins.new(
                            weighted_choice(
                                cfg.master_entrances[
                                    self.biome]),
                            self.rooms[pos])
                    except KeyError:
                        ruin = ruins.new(
                            weighted_choice(
                                cfg.default_entrances),
                            self.rooms[pos])
                    self.dinfo['dungeon_name'] = ruin.nameDungeon()
                else:
                    ruin = ruins.new(weighted_choice(cfg.master_ruins),
                                     self.rooms[pos])
                self.rooms[pos].ruins.append(ruin)
                ruin.placed(self.world)

    def placetorches(self, level=0):
        '''Place a proportion of the torches where possible'''
        if (self.levels > 1):
            perc = int(float(level) / float(self.levels - 1) *
                       (cfg.torches_bottom - cfg.torches_top) +
                       cfg.torches_top)
        else:
            perc = cfg.torches_top
        count = 0
        maxcount = 0
        for pos, val in list(self.torches.items()):
            if (pos.up(1).y // self.room_height == level):
                maxcount += 1
        maxcount = perc * maxcount // 100
        offset = 3 - cfg.torches_position
        # Torch positions record the torch's facing: it hangs on the wall
        # behind it.
        behind = {
            'east': Vec(-1, 0, 0),
            'west': Vec(1, 0, 0),
            'south': Vec(0, 0, -1),
            'north': Vec(0, 0, 1)
        }
        for pos, facing in list(self.torches.items()):
            attach_pos = pos.down(offset) + behind[facing]
            if (count < maxcount and
                    pos in self.blocks and
                    self.blocks[pos.down(offset)].material == materials.get('minecraft:air') and
                    self.blocks[attach_pos].material == materials._wall and
                    pos.up(1).y // self.room_height == level):
                self.setblock(pos.down(offset), materials.get('minecraft:wall_torch'),
                              {'facing': facing})
                count += 1
        if (level < self.levels - 1):
            self.placetorches(level + 1)

    def placedoors(self, perc):
        '''Place a proportion of the doors where possible'''
        count = 0
        # Doors are populated N->S and W->E
        # This holds the door's facing and starting hinge side for each
        # door direction.
        #           N                  E                 S                 W
        doordat = (('south', 'right'), ('west', 'right'), ('north', 'left'), ('east', 'left'))
        maxcount = perc * len(self.doors) // 100
        for pos, door in list(self.doors.items()):
            if (count < maxcount):
                facing, hinge = doordat[door.direction]
                for dpos in door.doors:
                    if(dpos in self.blocks and self.blocks[dpos].material == materials.get('minecraft:air')):
                        self.setblock(dpos, materials._wall, hide=True)
                        # Dungeon y grows downward: down(1) is the upper
                        # half of the door, down(2) the lower half.
                        self.blocks[dpos.down(1)].material = door.material
                        self.blocks[dpos.down(1)].props = blockprops.door(
                            facing, upper=True, hinge=hinge)
                        self.blocks[dpos.down(2)].material = door.material
                        self.blocks[dpos.down(2)].props = blockprops.door(
                            facing, upper=False, hinge=hinge)
                    hinge = 'left' if hinge == 'right' else 'right'
                count += 1

    def placechests(self, level=0):
        '''Place chests in the dungeon. This is called with no arguments,
        and iterates over itself to fill each level'''
        # First we build a weighted list of rooms. Rooms are more likely to
        # contain a chest if they have fewer halls.
        candidates = []
        chests = ceil(cfg.chests * float(self.xsize * self.zsize) / 10.0)
        for room in self.rooms:
            # Only consider rooms on this level
            if (self.rooms[room].pos.y != level):
                continue
            hcount = 1
            for h in self.rooms[room].halls:
                if (h is not None and h.size == 0):
                    hcount += 1
            # If the canvas is too small, don't bother.
            if (self.rooms[room].canvasWidth() < 2 or
                    self.rooms[room].canvasLength() < 2):
                hcount = 0
            # The weight is exponential. Base 20 seems to work well.
            candidates.append((room, 20 ** hcount - 1))
        # Shuffle potential locations.
        locations = weighted_shuffle(candidates)
        while (len(locations) > 0 and chests > 0):
            spin()
            room = self.rooms[locations.pop()]
            points = []
            # Catalog all valid points in the room that can hold a chest.
            for point in iterate_points_inside_flat_poly(*room.canvas):
                point += room.loc
                if (point not in self.blocks or
                        point.up(1) not in self.blocks or
                        point.up(2) not in self.blocks or
                        point.down(1) not in self.blocks):
                    continue
                if(
                    materials.full_face(self.getstate(point), 'up') and
                    materials.is_air(self.blocks[point.up(1)].material) and
                    materials.is_air(self.blocks[point.up(2)].material)
                ):
                    points.append(point)
                if (
                    materials.full_face(self.getstate(point.down(1)), 'up') and
                    materials.is_air(self.blocks[point].material) and
                    materials.is_air(self.blocks[point.up(1)].material)
                ):
                    points.append(point.down(1))
            # Pick a spot, if one exists.
            if (len(points) > 0):
                point = random.choice(points)
                # Decide if we are a trap
                if randint(1, 100) <= cfg.chest_traps:
                    self.setblock(point.up(1), materials.get('minecraft:trapped_chest'))
                    self.setblock(point, materials.get('minecraft:dispenser[facing=down]'), {'facing': 'up'})
                    self.addchesttrap(point)
                else:
                    self.setblock(point.up(1), materials.get('minecraft:chest'))
                # Add the chest entity either way
                self.addchest(point.up(1))
                chests -= 1
        if (level < self.levels - 1):
            self.placechests(level + 1)

    def placespawners(self, level=0):
        '''Place spawners in the dungeon. This is called with no arguments,
        and iterates over itself to fill each level'''
        # First we build a weighted list of rooms. Rooms are more likely to
        # contain a spawners if they have fewer halls.
        candidates = []
        spawners = ceil(cfg.spawners * float(self.xsize * self.zsize) / 10.0)
        for room in self.rooms:
            # Only consider rooms on this level
            if (self.rooms[room].pos.y != level):
                continue
            hcount = 1
            for h in self.rooms[room].halls:
                if (h is not None and h.size == 0):
                    hcount += 1
            # If the canvas is too small, don't bother.
            if (self.rooms[room].canvasWidth() < 2 or
                    self.rooms[room].canvasLength() < 2):
                hcount = 0
            # The weight is exponential. Base 20 seems to work well.
            candidates.append((room, 20 ** hcount - 1))
        # Shuffle potential locations.
        locations = weighted_shuffle(candidates)
        while (len(locations) > 0 and spawners > 0):
            spin()
            room = self.rooms[locations.pop()]
            points = []
            # Catalog all valid points in the room that can hold a spawner.
            if (cfg.hidden_spawners is False):
                # Spawners inside rooms
                for point in iterate_points_inside_flat_poly(*room.canvas):
                    point += room.loc
                    if (point not in self.blocks or
                            point.up(1) not in self.blocks or
                            point.up(2) not in self.blocks or
                            point.down(1) not in self.blocks):
                        continue
                    if(
                        materials.full_face(self.getstate(point), 'up') and
                        materials.is_air(self.blocks[point.up(1)].material)
                    ):
                        points.append(point)
            else:
                # Hidden spawners, just on the other side of walls.
                y = room.canvasHeight()
                for x in range(self.room_size):
                    for z in range(self.room_size):
                        p = room.loc + Vec(x, y, z)
                        adj = [Vec(1, 0, 0), Vec(0, 0, 1),
                               Vec(-1, 0, 0), Vec(0, 0, -1)]
                        walls = 0
                        for q in adj:
                            if (p + q in self.blocks and
                                    self.getblock(p + q) == materials._wall):
                                walls += 1
                        if (p.up(1) not in self.blocks and
                                walls > 0):
                            points.append(p)

            # Pick a spot, if one exists.
            if (len(points) > 0):
                point = random.choice(points).up(1)
                self.setblock(point, materials.get('minecraft:spawner'))
                self.addspawner(point)
                spawners -= 1
        if (level < self.levels - 1):
            self.placespawners(level + 1)

    def renderhalltraps(self):
        '''Render hallway traps'''
        count = len(self.hall_traps)
        self.pm.init(count, label='Rendering hall_traps:')
        for trap in self.hall_traps:
            self.pm.update_left(count)
            count -= 1
            trap.render()
        self.pm.set_complete()

    def renderrooms(self):
        '''Call render() on all rooms to populate the block buffer'''
        count = len(self.rooms)
        self.pm.init(count, label='Rendering rooms:')
        for pos in self.rooms:
            self.pm.update_left(count)
            count -= 1
            self.rooms[pos].render()
        self.pm.set_complete()

    def renderhalls(self):
        ''' Call render() on all halls'''
        count = len(self.rooms) * 4
        self.pm.init(count, label='Rendering halls:')
        for pos in self.rooms:
            self.pm.update_left(count)
            count -= 4
            for x in range(0, 4):
                if (self.rooms[pos].halls[x]):
                    self.rooms[pos].halls[x].render()
        self.pm.set_complete()

    def renderfloors(self):
        ''' Call render() on all floors'''
        count = len(self.rooms)
        self.pm.init(count, label='Rendering floors:')
        for pos in self.rooms:
            self.pm.update_left(count)
            count -= 1
            for x in self.rooms[pos].floors:
                x.render()
        self.pm.set_complete()

    def renderfeatures(self):
        ''' Call render() on all features'''
        count = len(self.rooms)
        self.pm.init(count, label='Rendering features:')
        for pos in self.rooms:
            self.pm.update_left(count)
            count -= 1
            for x in self.rooms[pos].features:
                x.render()
        self.pm.set_complete()

    def renderruins(self):
        ''' Call render() on all ruins'''
        count = len(self.rooms)
        self.pm.init(count, label='Rendering ruins:')
        for pos in self.rooms:
            self.pm.update_left(count)
            count -= 1
            for x in self.rooms[pos].ruins:
                x.render()
        self.pm.set_complete()

    def outputterminal(self):
        '''Print a slice (or layer) of the dungeon block buffer to the termial.
        We "look-through" any air blocks to blocks underneath'''
        floor = self.args.term
        layer = (floor - 1) * self.room_height
        for z in range(self.zsize * self.room_size):
            for x in range(self.xsize * self.room_size):
                y = layer
                while (y < layer + self.room_height - 1 and
                       Vec(x, y, z) in self.blocks and
                       (self.blocks[Vec(x, y, z)].hide or
                        self.blocks[Vec(x, y, z)].material == materials.get('minecraft:air') or
                        self.blocks[Vec(x, y, z)].material == materials._ceiling)):
                    y += 1
                if (Vec(x, y, z) in self.blocks and
                        self.blocks[Vec(x, y, z)].hide == False):
                    mat = self.blocks[Vec(x, y, z)].material
                    if (mat._meta):
                        mat.update(x, y, z,
                                   self.xsize * self.room_size,
                                   self.levels * self.room_height,
                                   self.zsize * self.room_size)
                    sys.stdout.write(mat.c)
                else:
                    sys.stdout.write(materials.NOBLOCK)
            print()

    def outputhtml(self):
        '''Write the map of the dungeon, all its levels, to an HTML page
        (see htmlmap).'''
        dungeon_name = self.dungeon_name.replace(' ', '_')
        dungeon_name = re.sub(r'[^a-zA-Z0-9_]', "", dungeon_name)
        filename = self.args.html.replace('__DUNGEON__', dungeon_name)
        if not filename.lower().endswith(('.html', '.htm')):
            filename += '.html'
        if os.path.isfile(filename) and not self.args.force:
            sys.exit('File %s exists. Use --force to overwrite.' % filename)
        print('Writing:', filename)
        htmlmap.write(self, filename)

    def findsecretrooms(self):
        # Secret rooms must satisfy the following...
        # 1. The room cannot be an entrance, stairwell, or above a stairwell
        # 2. Must be a 1x1x1 room.
        # 3. Must not be a blank room.
        # 4. Must have exactly one hallway.
        # 5. Must not connect to a corridor.
        # 6. ... That's it.
        #
        # If found, the room will have its feature overridden with SecretRoom
        # the hallway will be reduced to 1 and move away from the edge if
        # required.

        # hall positions to grid direction
        dirs = {3: Vec(-1, 0, 0),
                1: Vec(1, 0, 0),
                2: Vec(0, 0, 1),
                0: Vec(0, 0, -1)}

        # Find them
        for p in self.rooms:
            room = self.rooms[p]
            if room.features[0]._name == 'entrance':
                continue
            if room.features[0]._is_stairwell:
                continue
            if p.y < self.levels - 1:
                droom = self.rooms[p.down(1)]
                if droom.features[0]._is_stairwell:
                    continue
            if room.size != Vec(1, 1, 1):
                continue
            if (room._name == 'blank' or
                        room._name == 'cblank' or
                        room._name == 'blankstairwell' or
                        room._name == 'circularpit' or
                        room._name == 'circularpitmid' or
                        room._name == 'circularpitbottom' or
                        room._name == 'pit' or
                        room._name == 'pitmid' or
                        room._name == 'pitbottom'
                    ):
                continue
            hallsum = 0
            d = 0
            for x in range(4):
                if room.halls[x]._name != 'blank':
                    d = x
                    hallsum += 1
            if hallsum != 1:
                continue
            room2 = self.rooms[p + dirs[d]]
            if (room2._name == 'corridor' or
                        room2._name == 'cblank' or
                        room2._name == 'sandstonecavern' or
                        room2._name == 'sandstonecavernlarge' or
                        room2._name == 'cavern' or
                        room2._name == 'cavernlarge' or
                        room2._name == 'naturalcavern' or
                        room2._name == 'naturalcavernlarge'
                    ):
                continue
            if random.randint(1, 100) > cfg.secret_rooms:
                continue

            if self.args.debug:
                print('Secret room from', room._name, 'to', room2._name)
            # Override this room's feature
            room.features = []
            room.features.append(
                features.new(
                    weighted_choice(
                        cfg.master_srooms),
                    room))
            room.features[0].placed()
            # override this room's hallway
            offset = room.halls[d].offset
            if offset < 4:
                offset = 4
            if offset > 9:
                offset = 9
            room.halls[d] = halls.new('single', room, d, offset)
            room.hallLength[d] = 3
            # override the other room's hallway
            od = (d + 2) % 4
            offset = room2.halls[od].offset
            if offset < 4:
                offset = 4
            if offset > 9:
                offset = 9
            room2.halls[od] = halls.new('single', room2, od, offset)

    def setentrance(self):
        if self.args.debug:
            print('Extending entrance to the surface...')
        wcoord = Vec(self.entrance.parent.loc.x + self.position.x,
                     self.position.y - self.entrance.parent.loc.y,
                     self.entrance.parent.loc.z + self.position.z)
        if self.args.debug:
            print('   World coord:', wcoord)
        baseheight = wcoord.y + 2  # plenum + floor
        #newheight = baseheight
        low_height = self.world.max_y + 1
        high_height = baseheight
        if self.args.debug:
            print('   Base height:', baseheight)
        chunk = self.world.get_chunk(wcoord.x >> 4, wcoord.z >> 4)
        surface = chunk.heightmap('WORLD_SURFACE')
        for x in range(wcoord.x + 4, wcoord.x + 12):
            for z in range(wcoord.z + 4, wcoord.z + 12):
                xInChunk = x & 0xf
                zInChunk = z & 0xf
                # Heightmap is a good starting place, but I need to look
                # down through foliage. Water and ice stop the search: the
                # entrance stands on the water's surface (the ruins pile a
                # sandbar under it), not on the bed below.
                y = int(surface[zInChunk, xInChunk]) - 1
                while (
                    y > chunk.min_y and
                    int(chunk.blocks[y - chunk.min_y, zInChunk, xInChunk])
                    not in materials.heightmap_solids
                ):
                    if chunk.get_block(xInChunk, y, zInChunk).name in _WET:
                        self.entrance.inwater = True
                        break
                    y -= 1
                high_height = max(y, high_height)
                low_height = min(y, low_height)
        if self.args.debug:
            print("    Low height:", low_height)
            print("   High height:", high_height)
            if (self.entrance.inwater):
                print("   Entrance is in water.")
        if (low_height - baseheight > 0):
            self.entrance.height += low_height - baseheight
            self.entrance.low_height += low_height - baseheight
        if (high_height - baseheight > 0):
            self.entrance.high_height += high_height - baseheight
        self.entrance.u = int(cfg.tower * self.entrance.u)
        # Check the upper bounds of the tower
        if (high_height + self.entrance.u >= self.world.max_y + 1):
            self.entrance.u = self.world.max_y + 1 - 3 - high_height

    def generatemaps(self):
        for level in range(1, self.levels + 1):
            if randint(1, 100) > cfg.maps:
                next
            m = self.mapstore.generate_map(self, level)
            self.addplaceditem(m, max_lev=level)

    def addplaceditem(self, item_tags, min_lev=-100, max_lev=100):
        '''Put an item (as NBT) in a random container in the dungeon.

        The container is picked once the whole dungeon is built, from those
        on levels min_lev to max_lev (1 is the top level), so the item can
        end up in a chest another feature placed. Used for clues and maps
        that should turn up somewhere in the dungeon.'''
        self.placed_items.append({
            'item': item_tags,
            'min_lev': min_lev,
            'max_lev': max_lev
        })

    def placeitems(self):
        for item in self.placed_items:
            ents = list(self.tile_ents.keys())
            random.shuffle(ents)
            for loc in ents:
                ent = self.tile_ents[loc]
                if (loc != Vec(0,0,0) and
                    loc.y // self.room_height >= item['min_lev'] - 1 and
                    loc.y // self.room_height <= item['max_lev'] - 1):
                    if self.addchestitem_tag(loc, item['item']):
                        break

    def applychanges(self):
        '''Write the block buffer to the specified world'''
        world = self.world
        changed_chunks = set()
        written = set()   # world positions this dungeon wrote
        num_blocks = len(self.blocks)
        # Fill caves
        if (self.dinfo['fill_caves'] is True):
            num = (self.zsize + 10) * (self.xsize + 10)
            pm = pmeter.ProgressMeter()
            pm.init(num, label='Filling in caves:')
            for z in range((self.position.z >> 4) - 5,
                            (self.position.z >> 4) + self.zsize + 5):
                for x in range((self.position.x >> 4) - 5,
                                (self.position.x >> 4) + self.xsize + 5):
                    pm.update_left(num)
                    num -= 1
                    if ((x, z) in self.good_chunks):
                        chunk = world.get_chunk(x, z)
                        # Below the lowest ground in the chunk
                        terrain.fill_caves(chunk, self.good_chunks[(x, z)])
                        changed_chunks.add((x, z))
                        del(self.good_chunks[(x, z)])
            pm.set_complete()
        # Regeneration
        if self.args.command == 'regenerate':
            num = (self.zsize) * (self.xsize)
            pm = pmeter.ProgressMeter()
            pm.init(num, label='Regenerating resources/chests:')
            for z in range((self.position.z >> 4),
                            (self.position.z >> 4) + self.zsize):
                for x in range(self.position.x >> 4,
                                (self.position.x >> 4) + self.xsize):
                    pm.update_left(num)
                    num -= 1
                    chunk = world.get_chunk(x, z)
                    # Repopulate any above ground chests
                    for tileEntity in chunk.block_entities():
                        if tileEntity.get('id') == 'minecraft:chest':
                            p = Vec(int(tileEntity['x']) - self.position.x,
                                    self.position.y - int(tileEntity['y']),
                                    int(tileEntity['z']) - self.position.z)
                            if p.y < 0:
                                self.addchest(p, 0)
                    # Fake the rock under the dungeon: stone and deepslate
                    # up to the dungeon, with ores where the game puts
                    # them and the bedrock floor.
                    terrain.fill_rock(chunk, self.position.y)
                    terrain.scatter_ores(chunk, self.position.y)
                    terrain.bedrock_floor(chunk)
                    changed_chunks.add((x, z))
            pm.set_complete()
        # Blocks
        pm = pmeter.ProgressMeter()
        pm.init(num_blocks, label='Writing block buffer:')
        sandbar_under = (materials.get('minecraft:water').block, materials.get('minecraft:ice').block)
        for block in list(self.blocks.values()):
            # Progress
            pm.update_left(num_blocks)
            num_blocks -= 1
            # Mysteriously, this block contains no material.
            if block.material is None:
                continue
            # Translate block coords to world coords
            x = block.loc.x + self.position.x
            y = self.position.y - block.loc.y
            z = block.loc.z + self.position.z
            # Due to bad planning, sometimes we try to draw outside the bounds
            if (y < world.min_y or y > world.max_y):
                print('WARN: Block outside height bounds. y =', y)
                continue
            # Figure out the chunk and chunk offset
            chunk_z = z >> 4
            chunk_x = x >> 4
            xInChunk = x & 0xf
            zInChunk = z & 0xf
            # get the chunk
            if (world.has_chunk(chunk_x, chunk_z)):
                chunk = world.get_chunk(chunk_x, chunk_z)
            else:
                if (block.material != materials._sandbar):
                    print('Whoops! Block in nonexistent chunk!', end=' ')
                    print('crd: (%d, %d) chk: (%d, %d) mat: %s' % \
                        (x, z, chunk_x, chunk_z, block.material.name))
                continue
            yi = y - chunk.min_y
            existing = int(chunk.blocks[yi, zInChunk, xInChunk])
            # Don't render soft blocks if there is something there already
            if (block.soft is True and not materials.is_air(existing)):
                continue
            mat = block.material
            # Update meta materials
            if (mat._meta):
                mat.update(block.loc.x, block.loc.y, block.loc.z,
                           self.xsize * self.room_size,
                           self.levels * self.room_height,
                           self.zsize * self.room_size)
            # Sandbars only render over water
            if (mat == materials._sandbar and
                    mcworld.state(existing).name not in sandbar_under):
                continue
            # Natural just looks like the existing world block
            if (mat == materials._natural):
                continue

            state = mat.with_props(block.props)

            # Silverfish egg pass
            if (cfg.silverfish > 0 and
                    state.name in _INFESTABLE and
                    random.randint(1, 100) <= cfg.silverfish):
                state = BlockState(_INFESTABLE[state.name], dict(state.properties))

            # Write the block.
            sid = mcworld.state_id(state)
            chunk.blocks[yi, zInChunk, xInChunk] = sid
            written.add((x, y, z))
            # Fences, panes, walls, chests, fluids and the like: have the
            # game fit them to their neighbours when it loads the chunk.
            if mcworld.needs_post_processing(sid):
                chunk.post_process(xInChunk, y, zInChunk)
            # Add this to the list we want to save later.
            changed_chunks.add((chunk_x, chunk_z))
            # Make sure we don't overwrite this chunk in the future.
            if ((chunk_x, chunk_z) in self.good_chunks and
                    mat != materials._sandbar):
                del(self.good_chunks[(chunk_x, chunk_z)])
        pm.set_complete()

        # The game won't pair chests or fit walls under walls when it loads
        # the chunks; do those here.
        to_fit = []
        for p in written:
            s = world.get_block(*p)
            if s.name in fitting.CHESTS or fitting.is_wall(s):
                to_fit.append(p)
        for (x, y, z), state in fitting.fit(to_fit, world.get_block).items():
            world.set_block(x, y, z, state, keep_block_entity=True)

        print('Updating chunks...')
        for cx, cz in changed_chunks:
            chunk = world.get_chunk(cx, cz)
            chunk.mark_blocks_dirty()
            # Block entities of blocks we replaced no longer belong there.
            for te in chunk.block_entities():
                if (int(te['x']), int(te['y']), int(te['z'])) in written:
                    chunk.remove_block_entity(int(te['x']), int(te['y']), int(te['z']))
            # Empty the entities from this chunk
            ec = world.entity_chunk(cx, cz)
            if len(ec.entities):
                del ec.entities[:]
                ec.mark_dirty()

        # Copy over tile entities
        print('Creating tile entities...')
        num = len(self.tile_ents)
        dropped = 0
        for ent in list(self.tile_ents.values()):
            spin(num)
            num -= 1
            # Calculate world coords.
            x = int(ent['x']) + self.position.x
            y = self.position.y - int(ent['y'])
            z = int(ent['z']) + self.position.z
            # Move this tile ent to the world coords.
            ent['x'], ent['y'], ent['z'] = mctags.Int(x), mctags.Int(y), mctags.Int(z)
            # Place the ent!
            if world.has_chunk(x >> 4, z >> 4):
                block = world.get_block(x, y, z).name
                be_id = block_entity_fits(str(ent['id']), block)
                if be_id is None:
                    # Something later in the build replaced the block this
                    # was made for; the game would refuse it.
                    dropped += 1
                    if self.args.debug:
                        print('Dropped a %s block entity at %d %d %d: the block there is %s.'
                              % (ent['id'], x, y, z, block))
                    continue
                ent['id'] = mctags.String(be_id)
                world.set_block_entity(ent)
        if dropped:
            print('Dropped %d block entities whose blocks were built over.' % dropped)
        # Copy over entities
        print('Creating entities...')
        num = len(self.ents)
        for ent in self.ents:
            spin(num)
            num -= 1
            # Calculate world coords.
            x = float(ent['Pos'][0]) + float(self.position.x)
            y = float(self.position.y) - float(ent['Pos'][1])
            z = float(ent['Pos'][2]) + float(self.position.z)
            # Move this ent to the world coords.
            ent['Pos'] = mctags.List([mctags.Double(x), mctags.Double(y), mctags.Double(z)])
            # Hanging entities (paintings, item frames) also record the block
            # they occupy.
            if 'block_pos' in ent:
                bx, by, bz = (int(v) for v in ent['block_pos'])
                ent['block_pos'] = mctags.IntArray([bx + self.position.x,
                                                    self.position.y - by,
                                                    bz + self.position.z])
                hanging_pos(ent)
            # Place the ent!
            world.add_entity(ent)

    def keyName(self):
        ''' Generate a random name for a key 
        This is used by TreasureHunt and Dungeon classes where a new name 
        is required.  It includes colours codes to make it unduplicateable
        using an anvil '''
        _magic = '\u00a7'
        _knamesA = (
            ('big', 1),
            ('small', 1),
            ('ornate', 1),
            ('long', 1),
            ('worn', 1),
            ('complex', 1),
            ('secret', 1),
            ('lost', 1),
            ('hidden', 1),
        )
        _kcolours = {
			#'black': '0',
			'blue': '1',
			'jade': '2',
			'red': '4',
			'purple': '5',
			'golden': '6',
			'silver': '7',
			'yellow': 'e',
			'aqua': '3',
			'steel': '8',
        }
        _knames = (
            ('{M}r{owners} {A} {M}{CC}{C}{M}r key', 5),
            ('{M}r{owners} {M}{CC}{C}{M}r key', 1),
            ('{M}rThe {A} {M}{CC}{C}{M}r key of {owner}', 2),
        )
        if self.owner.endswith("s"):
            owners = self.owner + "'"
        else:
            owners = self.owner + "'s"
        A = weighted_choice(_knamesA)
        C = random.choice( list(_kcolours.keys()) ) 
        CC = _kcolours[ C ]
        name = weighted_choice(_knames).format(A=A,C=C,CC=CC,M=_magic,
            owner=self.owner,owners=owners)
        return name

