from copy import copy
import inspect
import math
import random
import sys

from mcdungeon import blockprops
from mcdungeon.blockprops import NORTH, SOUTH, EAST, WEST, stairs
from mcdungeon import cave_factory
from mcdungeon import cfg
from mcdungeon import items
from mcdungeon import materials
from mcdungeon import perlin
from mcdungeon import mctags
from mcworld import game
from mcdungeon.utils import (
    findChunkDepths,
    get_entity_mob_tags,
    get_entity_other_tags,
    iterate_cube,
    iterate_cylinder,
    iterate_disc,
    iterate_ellipse,
    iterate_four_walls,
    iterate_spiral,
    iterate_tube,
    Vec,
    Vec2f,
    weighted_choice,
)

# Biomes ruins change their materials for
_desert_biomes = game.biomes('desert')
_ice_biomes = game.biomes('snowy_plains, ice_spikes')
_mesa_biomes = game.biomes('#is_badlands')
_swamp_jungle_biomes = game.biomes('swamp, mangrove_swamp, #is_jungle')


class Blank(object):
    """Nothing is built: the surface over this room is left as it is.

    Also the internal base that every other ruin and entrance builds on."""
    _name = 'blank'
    _dnamesA = (
        ('', 10),
        ('Abysmal ', 10),
        ('Abyssal ', 10),
        ('Accursed ', 10),
        ('Ancient ', 10),
        ('Bitter ', 10),
        ('Black ', 10),
        ('Bleak ', 10),
        ('Brutal ', 10),
        ('Chaotic ', 10),
        ('Chaos ', 10),
        ('Corrupt ', 10),
        ('Crooked ', 10),
        ('Cruel ', 10),
        ('Crumbling ', 10),
        ('Cursed ', 10),
        ('Dark ', 10),
        ('Decayed ', 10),
        ('Defiled ', 10),
        ('Devious ', 10),
        ('Deep ', 10),
        ('Dim ', 10),
        ('Dire ', 10),
        ('Doom ', 10),
        ('Dusk ', 10),
        ('Endless ', 10),
        ('Evil ', 10),
        ('Faded ', 10),
        ('Fallen ', 10),
        ('Foggy ', 10),
        ('Forbidden ', 10),
        ('Forgotten ', 10),
        ('Forsaken ', 10),
        ('Foul ', 10),
        ('Grey ', 10),
        ('Grievous ', 10),
        ('Grim ', 10),
        ('Grizzly ', 10),
        ('Harrowing ', 10),
        ('Harsh ', 10),
        ('Hoary ', 10),
        ('Haunted ', 10),
        ('Hidden ', 10),
        ('Howling ', 10),
        ('Infernal ', 10),
        ('Lost ', 10),
        ('Low ', 10),
        ('Mad ', 10),
        ('Maddening ', 10),
        ('Merciless ', 10),
        ('Miasmic ', 10),
        ('Miasmal ', 10),
        ('Misty ', 10),
        ('Mouldering ', 10),
        ('Mysterious ', 10),
        ('Murderous ', 10),
        ('Murky ', 10),
        ('Old ', 10),
        ('Oppressive ', 10),
        ('Pitch ', 10),
        ('Putrid ', 10),
        ('Rotten ', 10),
        ('Rotting ', 10),
        ('Ruined ', 10),
        ('Serpentine ', 10),
        ('Shadow ', 10),
        ('Sunken ', 10),
        ('Tainted ', 10),
        ('Torturous ', 10),
        ('Twilight ', 10),
        ('Unbound ', 10),
        ('Vicious ', 10),
        ('Vile ', 10),
        ('Wailing ', 10),
        ('Wasted ', 10),
        ('Wicked ', 10),
        ('Winding ', 10),
        ('Wretched ', 10),
        ('Whispering ', 10),
    )
    _dnamesB = (
        ('{A}Catacombs', 3),
        ('{A}Crypt', 1),
        ('{{owners}} Crypt', 1),
        ('Crypt of {{owner}}', 1),
        ('{A}Dungeon', 3),
        ('{A}Fortress', 1),
        ('{{owners}} Fortress', 1),
        ('Fortress of {{owner}}', 1),
        ('{{owners}} Hall', 3),
        ('{A}Keep', 1),
        ('{{owners}} Keep', 1),
        ('{A}Mines', 3),
        ('{A}Ruins', 3),
        ('{A}Temple', 1),
        ('{{owners}} Temple', 1),
        ('Temple to {{owner}}', 1),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1),
    )

    def __init__(self, parent):
        self.parent = parent
        self.pos = copy(parent.pos)
        cx = (parent.parent.position.x + parent.loc.x) >> 4
        cz = (parent.parent.position.z + parent.loc.z) >> 4
        self.chunk = Vec(cx, 0, cz)
        # print 'ruin chunk:', self.chunk

    def placed(self, world):
        self.depth = self.parent.parent.good_chunks[(
            self.chunk.x,
            self.chunk.z
        )]
        self.vtrans = max(
            self.parent.parent.position.y - 1,
            self.depth
        ) - self.parent.parent.position.y
        self.loc = Vec(self.pos.x * self.parent.parent.room_size,
                       -self.vtrans,
                       self.pos.z * self.parent.parent.room_size)
        self.setData()

    @classmethod
    def nameDungeon(self):
        # Name this place
        A = weighted_choice(self._dnamesA)
        name = weighted_choice(self._dnamesB).format(A=A)
        return name

    def setData(self):
        pass

    def render(self):
        pass


class EvilRunestones(Blank):
    """A blighted patch of netherrack and soul sand ringed by obsidian stones.

    Netherrack (sometimes burning) and soul sand creep out across the 16x16
    area, and obsidian arches stand along its edges; their height scales
    with the tower setting. The stairwell opens in the middle and a supply
    chest sits near one corner."""
    _name = 'evilrunestones'
    _dnamesB = (
        ('{A}Gates', 2),
        ('{A}Pillars', 2),
        ('{A}Pit', 2),
        ('{A}Runestones', 2),
        ('{A}Stones', 2),
        ('{A}Teeth', 2),
    )

    def render(self):
        # For most of this one, we render directly to the chunk structure.
        # This works out better in the end.
        height = int(self.parent.parent.room_height * cfg.tower)
        # This chunk
        cx = (self.parent.parent.position.x + self.parent.loc.x) >> 4
        cz = (self.parent.parent.position.z + self.parent.loc.z) >> 4
        chunk = self.parent.parent.world.get_chunk(cx, cz)
        # dungeon y
        dy = self.parent.parent.position.y
        # Noise function
        pn = perlin.SimplexNoise(256)

        # Replacement setblock function.
        def sb(p, mat, chunk=chunk):
            chunk.set_block(p.x, p.y, p.z, mat.state)

        # Height of the runestones
        runes = {}
        for x in range(16):
            for z in range(16):
                runes[x, z] = random.randint(height // 2, height)
        # First free y above the surface, indexed [z, x]
        heightmap = chunk.heightmap('WORLD_SURFACE')
        # Iterate over the chunk
        for x in range(16):
            for z in range(16):
                # find the height at this block
                y = min(int(heightmap[z, x]), chunk.max_y)
                while (
                    y > chunk.min_y and
                    chunk.get_block(x, y, z) not in materials.heightmap_solids
                ):
                    y = y - 1
                q = Vec(x, y, z)
                # create a chest
                if (x == 2 and z == 2):
                    cp = Vec(cx * 16 + x - self.parent.parent.position.x,
                             self.parent.parent.position.y - y - 1,
                             cz * 16 + z - self.parent.parent.position.z)
                    self.parent.parent.setblock(cp, materials.get('minecraft:chest'))
                    self.parent.parent.addchest(cp, 0)
                    # The portal exit point is here
                    self.parent.parent.dinfo['portal_exit'] = cp.up(2)

                    for r in iterate_cube(q.down(2), q.trans(0, height, 0)):
                        sb(r, materials.get('minecraft:air'))
                    continue
                # If we are above the entrance, clear the air and continue
                if (x >= 6 and x <= 9 and z >= 6 and z <= 9):
                    for r in iterate_cube(
                        Vec(q.x, dy, q.z),
                        q.trans(0, height, 0)
                    ):
                        sb(r, materials.get('minecraft:air'))
                    continue
                # Draw some creeping Netherrack and SoulSand.
                # Clear the air above
                for r in iterate_cube(q.down(1), q.trans(0, height, 0)):
                    if (chunk.get_block(r.x, r.y, r.z).name !=
                            materials.get('minecraft:obsidian').block):
                        sb(r, materials.get('minecraft:air'))
                d = ((Vec2f(q.x, q.z) - Vec2f(7, 7)).mag()) / 16
                n = (pn.noise3(q.x / 4.0, 0, q.z / 4.0) + 1.0) / 2.0
                if (n >= d + .20):
                    sb(q, materials.get('minecraft:netherrack'))
                    # Netherrack might be on fire!
                    if random.randint(1, 100) <= 5:
                        sb(q.down(1), materials.get('minecraft:fire'))
                elif (n > d):
                    sb(q, materials.get('minecraft:soul_sand'))
                # We are on an edge. Draw a runestone.
                # N/S edges
                if ((x == 0 or x == 15) and z >= 3 and z <= 9 and z % 3 == 0):
                    h = runes[x, z]
                    for r in iterate_cube(q, q.trans(0, h, 0)):
                        sb(r, materials.get('minecraft:obsidian'))
                    for r in iterate_cube(q.trans(0, h, 0), q.trans(0, h, 3)):
                        sb(r, materials.get('minecraft:obsidian'))
                    for r in iterate_cube(q.trans(0, 0, 3), q.trans(0, h, 3)):
                        sb(r, materials.get('minecraft:obsidian'))
                # E/W edges
                if ((z == 0 or z == 15) and x >= 3 and x <= 9 and x % 3 == 0):
                    h = runes[x, z]
                    for r in iterate_cube(q, q.trans(0, h, 0)):
                        sb(r, materials.get('minecraft:obsidian'))
                    for r in iterate_cube(q.trans(0, h, 0), q.trans(3, h, 0)):
                        sb(r, materials.get('minecraft:obsidian'))
                    for r in iterate_cube(q.trans(3, 0, 0), q.trans(3, h, 0)):
                        sb(r, materials.get('minecraft:obsidian'))


class StepPyramid(Blank):
    """A huge stepped pyramid, 4x4 chunks wide and about 30 blocks high.

    Stairs climb all four faces to doorways into the hollow interior, which
    hides a chest or spawner or two; a supply chest waits at the summit.
    Glass-capped sandstone in deserts, red sandstone in badlands, ice in
    snowy biomes, a Maya-style temple in swamps and jungles."""
    _name = 'steppyramid'
    _dnamesB = (
        ('{A}Catacombs', 3),
        ('{A}Ruins', 3),
        ('{A}Temple', 1),
        ('{{owners}} Temple', 1),
        ('Temple to {{owner}}', 1),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1),
        ('{A}Pyramid', 1),
        ('{{owners}} Pyramid', 1),
        ('Pyramid of {{owner}}', 1),
    )

    def setData(self):
        # The StepPyramid will be 4x4 chunks.
        # Figure out if we have to move West or North to fit.
        xsize = self.parent.parent.xsize
        zsize = self.parent.parent.zsize
        self.spos = copy(self.pos)
        while self.spos.x > xsize - 4:
            self.spos.x -= 1
        while self.spos.z > zsize - 4:
            self.spos.z -= 1
        # Now go through and override the ruins on any chunks we cover
        # to be blank.
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 3, 0, self.spos.z + 3)):
            if p == self.pos:
                continue
            blank = new('blank', self.parent.parent.rooms[p])
            self.parent.parent.rooms[p].ruins = [blank]
        # Find the low point in this region
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 3, 0, self.spos.z + 3)):
            cx = (self.parent.parent.position.x >> 4) + p.x
            cz = (self.parent.parent.position.z >> 4) + p.z
            self.depth = min(self.depth,
                             self.parent.parent.good_chunks[(cx, cz)])
        self.depth = max(self.depth, 62, self.parent.parent.position.y)
        self.vtrans = self.depth - self.parent.parent.position.y + 1
        self.loc = Vec(self.spos.x * self.parent.parent.room_size,
                       -self.vtrans,
                       self.spos.z * self.parent.parent.room_size)
        # Figure out how high the entrances should be.
        # min is 2, max is 22.
        cx = self.parent.parent.position.x >> 4
        cz = self.parent.parent.position.z >> 4
        world = self.parent.parent.world
        # N side
        (low1, high1) = findChunkDepths(Vec(cx, 0, cz + 1), world)
        (low2, high2) = findChunkDepths(Vec(cx, 0, cz + 2), world)
        self.ent_n = min(
            22, max(
                1, high1 - self.depth, high2 - self.depth) + 1)
        # S side
        (low1, high1) = findChunkDepths(Vec(cx + 3, 0, cz + 1), world)
        (low2, high2) = findChunkDepths(Vec(cx + 3, 0, cz + 2), world)
        self.ent_s = min(
            22, max(
                1, high1 - self.depth, high2 - self.depth) + 1)
        # E side
        (low1, high1) = findChunkDepths(Vec(cx + 1, 0, cz + 3), world)
        (low2, high2) = findChunkDepths(Vec(cx + 2, 0, cz + 3), world)
        self.ent_e = min(
            22, max(
                1, high1 - self.depth, high2 - self.depth) + 1)
        # W side
        (low1, high1) = findChunkDepths(Vec(cx + 1, 0, cz), world)
        (low2, high2) = findChunkDepths(Vec(cx + 2, 0, cz), world)
        self.ent_w = min(
            22, max(
                1, high1 - self.depth, high2 - self.depth) + 1)

    def render(self):
        # Biome materials
        if self.parent.parent.biome in _desert_biomes:
            mat_ext = materials.get('minecraft:cut_sandstone')
            mat_block = materials.meta_decoratedsandstone
            mat_ruins = materials.meta_decoratedsandstone
            mat_stair = materials.get('minecraft:sandstone_stairs[facing=east]')
            mat_slab = materials.get('minecraft:sandstone_slab')
            mat_floor = materials.get('minecraft:sand')
        elif self.parent.parent.biome in _ice_biomes:
            mat_ext = materials.get('minecraft:packed_ice')
            mat_block = materials.get('minecraft:ice')
            mat_ruins = materials.get('minecraft:packed_ice')
            mat_stair = materials.get('minecraft:quartz_stairs[facing=east]')
            mat_slab = materials.get('minecraft:quartz_slab')
            mat_floor = materials.get('minecraft:packed_ice')
        elif self.parent.parent.biome in _mesa_biomes:
            mat_ext = materials.get('minecraft:cut_red_sandstone')
            mat_block = materials.meta_decoratedredsandstone
            mat_ruins = materials.meta_decoratedredsandstone
            mat_stair = materials.get('minecraft:red_sandstone_stairs[facing=east]')
            mat_slab = materials.get('minecraft:red_sandstone_slab')
            mat_floor = materials.get('minecraft:red_sand')
        elif self.parent.parent.biome in _swamp_jungle_biomes:
            mat_ext = materials.meta_mossycobble
            mat_block = materials.meta_mossycobble
            mat_ruins = materials.meta_mossystonebrick
            mat_stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
            mat_slab = materials.get('minecraft:stone_brick_slab')
            mat_floor = materials.get('minecraft:stone')
        else:
            mat_ext = materials.meta_mossystonebrick
            mat_block = materials.meta_mossystonebrick
            mat_ruins = materials.meta_mossystonebrick
            mat_stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
            mat_slab = materials.get('minecraft:smooth_stone_slab')
            mat_floor = materials.get('minecraft:stone')

        c1 = self.loc
        c3 = c1 + Vec(self.parent.parent.room_size * 4 - 1,
                      0,
                      self.parent.parent.room_size * 4 - 1)
        # corner of the inner shaft
        start = Vec(self.parent.loc.x + 5,
                    c1.y,
                    self.parent.loc.z + 5)
        # Walls and airspace of the pyramid
        for y in range(29):
            for p in iterate_cube(c1.trans(y + 1, -y, y + 1),
                                  c3.trans(-y - 1, -y, -y - 1)):
                self.parent.parent.setblock(p, materials.get('minecraft:air'))
            for p in iterate_four_walls(c1.trans(y, -y, y),
                                        c3.trans(-y, -y, -y), 0):
                self.parent.parent.setblock(p, mat_ext)
                # In swamp/jungle the steps are extra steppy.
                if (
                    y % 2 == 0 and
                    self.parent.parent.biome in _swamp_jungle_biomes
                ):
                    self.parent.parent.setblock(p.up(1), mat_ext)
        # Floor. From pyramid base to just above ceiling.
        for p in iterate_four_walls(c1,
                                    c3, c1.y):
            self.parent.parent.setblock(p, mat_ext, hide=True)
        # Cover the floor with stuff
        pn = perlin.SimplexNoise(256)
        for p in iterate_cube(c1, c3):
            d = ((Vec2f(p.x, p.z) - Vec2f(c1.x + 32, c1.z + 32)).mag()) / 64
            n = (pn.noise3(p.x / 4.0, p.y / 4.0, p.z / 4.0) + 1.0) / 2.0
            if (n >= d + .20):
                self.parent.parent.setblock(p, mat_floor)
            elif (n >= d + .10):
                self.parent.parent.setblock(p, mat_ruins)
            elif (n >= d):
                self.parent.parent.setblock(p, materials.get('minecraft:gravel'))
            else:
                self.parent.parent.setblock(p, mat_block)
        # Build internal ruins.
        cchance = 80
        for p in iterate_cube(Vec(0, 0, 0), Vec(3, 0, 3)):
            wfunc = iterate_four_walls
            if random.randint(1, 100) <= 50:
                wfunc = iterate_tube
            pp1 = c1.trans(p.x * 16 + 1, 0, p.z * 16 + 1)
            pp2 = pp1.trans(13, 0, 13)
            # place a chest here
            if random.randint(1, 100) <= cchance:
                cchance //= 5
                cp = pp1.trans(3, -1, 3)
                if random.randint(1, 100) <= 50:
                    self.parent.parent.setblock(cp, materials.get('minecraft:chest'))
                    self.parent.parent.addchest(cp, 0)
                else:
                    self.parent.parent.setblock(cp, materials.get('minecraft:spawner'))
                    self.parent.parent.addspawner(cp, tier=0)
            height = 5
            for j in wfunc(pp1, pp2, 0):
                depth = (pn.noise3(j.x / 4.0,
                                   0,
                                   j.z / 4.0) + 1.0) / 2.0 * height
                for x in iterate_cube(j, j.up(depth)):
                    if (
                        x in self.parent.parent.blocks and
                        self.parent.parent.blocks[x].material == materials.get('minecraft:air')
                    ):
                        self.parent.parent.setblock(x, mat_ruins)

        # Clean up the stairwell shaft. Clear the air, make a half step around
        # it, extend the walls, and redraw the stairs.
        self.parent.parent.entrance.height = abs(-c1.y - 2) + 2
        for p in iterate_cube(start, start.trans(5, -c1.y - 1, 5)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        for p in iterate_four_walls(
                Vec(start.x, -1, start.z),
                Vec(start.x + 5, -1, start.z + 5), -c1.y - 2
                ):
            self.parent.parent.setblock(p, materials._wall)
        for p in iterate_four_walls(start, start.trans(5, 0, 5), 0):
            self.parent.parent.setblock(p, materials.get('minecraft:smooth_stone_slab'))
        mat = materials.get('minecraft:oak_slab')
        if random.randint(1, 100) <= 50:
            mat = materials.get('minecraft:smooth_stone_slab')
        for p in iterate_spiral(Vec(start.x + 1, 7, start.z + 1),
                                Vec(start.x + 5, 7, start.z + 5),
                                (abs(c1.y) + 3) * 2):
            self.parent.parent.setblock(
                Vec(p.x, 0 + int(p.y // 2), p.z),
                mat,
                blockprops.slab('top' if (p.y & 1) == 0 else 'bottom')
                )
        # Entrances.
        # Draw stairs up the sides.
        for y in range(29):
            # North Side
            # caps on either side
            self.parent.parent.setblock(c1.trans(y, -y - 1, 29), mat_slab)
            self.parent.parent.setblock(c1.trans(y, -y - 1, 34), mat_slab)
            # draw different stuff depending on the height
            # Go ahead and draw exterior stairs at every level.
            # (we'll overwrite some below)
            for p in iterate_cube(c1.trans(y, -y, 30),
                                  c1.trans(y, -y, 33)):
                self.parent.parent.setblock(p,
                                            mat_stair, stairs(EAST))
                self.parent.parent.delblock(p.up(1))
                self.parent.parent.setblock(p.trans(1, 0, 0),
                                            mat_block)
            # Above floor, but below entry level,
            # draw the interior stairs and airspace.
            if (y > 0 and y <= self.ent_n):
                for p in iterate_cube(c1.trans(y, -y, 28),
                                      c1.trans(y, -y, 35)):
                    for x in range(2, 6):
                        self.parent.parent.setblock(p.trans(x, 0, 0),
                                                    materials.get('minecraft:air'))
                    self.parent.parent.setblock(p.trans(6, 0, 0),
                                                mat_stair, stairs(EAST))
                    self.parent.parent.setblock(p.trans(7, 0, 0),
                                                mat_block)
            # At entry level, draw a platform floor.
            if (self.ent_n == y):
                for p in iterate_cube(c1.trans(y + 1, -y, 30),
                                      c1.trans(y + 8, -y, 33)):
                    self.parent.parent.setblock(p, mat_block)
            # Above the entry platform, draw some walls
            if (y > self.ent_n and y < self.ent_n + 4):
                p = c1.trans(y, -y, 30)
                self.parent.parent.setblock(p, mat_block)
                self.parent.parent.setblock(p.trans(1, 0, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 0, 1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(1, 0, 1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(0, 0, 2), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(1, 0, 2), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(0, 0, 3), mat_block)
                self.parent.parent.setblock(p.trans(1, 0, 3), mat_block)
            # Add a ceiling for the entryway.
            if (y == self.ent_n + 4):
                p = c1.trans(y - 3, -y, 30)
                self.parent.parent.setblock(p.trans(1, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                p = c1.trans(y - 3, -y, 33)
                self.parent.parent.setblock(p.trans(1, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                for p in iterate_cube(c1.trans(y - 3, -y, 30),
                                      c1.trans(y + 1, -y, 33)):
                    self.parent.parent.setblock(p, mat_block)

            # South Side
            self.parent.parent.setblock(c1.trans(63 - y, -y - 1, 29), mat_slab)
            self.parent.parent.setblock(c1.trans(63 - y, -y - 1, 34), mat_slab)
            for p in iterate_cube(c1.trans(63 - y, -y, 30),
                                  c1.trans(63 - y, -y, 33)):
                self.parent.parent.setblock(p,
                                            mat_stair, stairs(WEST))
                self.parent.parent.delblock(p.up(1))
                self.parent.parent.setblock(p.trans(-1, 0, 0),
                                            mat_block)
            if (y > 0 and y <= self.ent_s):
                for p in iterate_cube(c1.trans(63 - y, -y, 28),
                                      c1.trans(63 - y, -y, 35)):
                    for x in range(2, 6):
                        self.parent.parent.setblock(p.trans(-x, 0, 0),
                                                    materials.get('minecraft:air'))
                    self.parent.parent.setblock(p.trans(-6, 0, 0),
                                                mat_stair, stairs(WEST))
                    self.parent.parent.setblock(p.trans(-7, 0, 0),
                                                mat_block)
            if (self.ent_s == y):
                for p in iterate_cube(c1.trans(63 - y - 1, -y, 30),
                                      c1.trans(63 - y - 8, -y, 33)):
                    self.parent.parent.setblock(p, mat_block)
            if (y > self.ent_s and y < self.ent_s + 4):
                p = c1.trans(63 - y, -y, 30)
                self.parent.parent.setblock(p, mat_block)
                self.parent.parent.setblock(p.trans(-1, 0, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 0, 1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(-1, 0, 1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(0, 0, 2), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(-1, 0, 2), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(0, 0, 3), mat_block)
                self.parent.parent.setblock(p.trans(-1, 0, 3), mat_block)
            if (y == self.ent_s + 4):
                p = c1.trans(63 - y + 3, -y, 30)
                self.parent.parent.setblock(p.trans(-1, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                p = c1.trans(63 - y + 3, -y, 33)
                self.parent.parent.setblock(p.trans(-1, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                for p in iterate_cube(c1.trans(63 - y + 3, -y, 30),
                                      c1.trans(63 - y - 1, -y, 33)):
                    self.parent.parent.setblock(p, mat_block)

            # West Side
            self.parent.parent.setblock(c1.trans(29, -y - 1, y), mat_slab)
            self.parent.parent.setblock(c1.trans(34, -y - 1, y), mat_slab)
            for p in iterate_cube(c1.trans(30, -y, y),
                                  c1.trans(33, -y, y)):
                self.parent.parent.setblock(p, mat_stair, stairs(SOUTH))
                self.parent.parent.delblock(p.up(1))
                self.parent.parent.setblock(p.trans(0, 0, 1),
                                            mat_block)
            if (y > 0 and y <= self.ent_w):
                for p in iterate_cube(c1.trans(28, -y, y),
                                      c1.trans(35, -y, y)):
                    for x in range(2, 6):
                        self.parent.parent.setblock(p.trans(0, 0, x),
                                                    materials.get('minecraft:air'))
                    self.parent.parent.setblock(p.trans(0, 0, 6),
                                                mat_stair, stairs(SOUTH))
                    self.parent.parent.setblock(p.trans(0, 0, 7),
                                                mat_block)
            if (self.ent_w == y):
                for p in iterate_cube(c1.trans(30, -y, y + 1),
                                      c1.trans(33, -y, y + 8)):
                    self.parent.parent.setblock(p, mat_block)
            if (y > self.ent_w and y < self.ent_w + 4):
                p = c1.trans(30, -y, y)
                self.parent.parent.setblock(p, mat_block)
                self.parent.parent.setblock(p.trans(0, 0, 1), mat_block)
                self.parent.parent.setblock(p.trans(1, 0, 0), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(1, 0, 1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(2, 0, 0), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(2, 0, 1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(3, 0, 0), mat_block)
                self.parent.parent.setblock(p.trans(3, 0, 1), mat_block)
            if (y == self.ent_w + 4):
                p = c1.trans(30, -y, y - 3)
                self.parent.parent.setblock(p.trans(0, 1, 1), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                p = c1.trans(33, -y, y - 3)
                self.parent.parent.setblock(p.trans(0, 1, 1), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                for p in iterate_cube(c1.trans(30, -y, y - 3),
                                      c1.trans(33, -y, y + 1)):
                    self.parent.parent.setblock(p, mat_block)

            # East Side
            self.parent.parent.setblock(c1.trans(29, -y - 1, 63 - y), mat_slab)
            self.parent.parent.setblock(c1.trans(34, -y - 1, 63 - y), mat_slab)
            for p in iterate_cube(c1.trans(30, -y, 63 - y),
                                  c1.trans(33, -y, 63 - y)):
                self.parent.parent.setblock(p,
                                            mat_stair, stairs(NORTH))
                self.parent.parent.delblock(p.up(1))
                self.parent.parent.setblock(p.trans(0, 0, -1),
                                            mat_block)
            if (y > 0 and y <= self.ent_e):
                for p in iterate_cube(c1.trans(28, -y, 63 - y),
                                      c1.trans(35, -y, 63 - y)):
                    for x in range(2, 6):
                        self.parent.parent.setblock(p.trans(0, 0, -x),
                                                    materials.get('minecraft:air'))
                    self.parent.parent.setblock(p.trans(0, 0, -6),
                                                mat_stair, stairs(NORTH))
                    self.parent.parent.setblock(p.trans(0, 0, -7),
                                                mat_block)
            if (self.ent_e == y):
                for p in iterate_cube(c1.trans(30, -y, 63 - y - 1),
                                      c1.trans(33, -y, 63 - y - 8)):
                    self.parent.parent.setblock(p, mat_block)
            if (y > self.ent_e and y < self.ent_e + 4):
                p = c1.trans(30, -y, 63 - y)
                self.parent.parent.setblock(p, mat_block)
                self.parent.parent.setblock(p.trans(0, 0, -1), mat_block)
                self.parent.parent.setblock(p.trans(1, 0, 0), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(1, 0, -1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(2, 0, 0), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(2, 0, -1), materials.get('minecraft:air'))
                self.parent.parent.setblock(p.trans(3, 0, 0), mat_block)
                self.parent.parent.setblock(p.trans(3, 0, -1), mat_block)
            if (y == self.ent_e + 4):
                p = c1.trans(30, -y, 63 - y + 3)
                self.parent.parent.setblock(p.trans(0, 1, -1), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                p = c1.trans(33, -y, 63 - y + 3)
                self.parent.parent.setblock(p.trans(0, 1, -1), mat_block)
                self.parent.parent.setblock(p.trans(0, 1, 0), mat_block)
                self.parent.parent.setblock(p.trans(0, 2, 0), mat_block)
                for p in iterate_cube(c1.trans(30, -y, 63 - y + 3),
                                      c1.trans(33, -y, 63 - y - 1)):
                    self.parent.parent.setblock(p, mat_block)

        # Topper
        # Deserts have a fancy glass tipped pyramid
        if (
            self.parent.parent.biome in _desert_biomes or
            self.parent.parent.biome in _mesa_biomes
        ):
            # Orange glass in mesas
            if (self.parent.parent.biome in _mesa_biomes):
                topperglass = materials.get('minecraft:orange_stained_glass')
            else:
                topperglass = materials.get('minecraft:glass')
            for y in range(29, 33):
                for p in iterate_cube(c1.trans(y, -y, y),
                                      c3.trans(-y, -y, -y)):
                    self.parent.parent.setblock(p, materials.get('minecraft:air'))
                for p in iterate_four_walls(c1.trans(y - 1, -y, y - 1),
                                            c3.trans(-y + 1, -y, -y + 1), 0):
                    self.parent.parent.setblock(p, topperglass)
            for p in iterate_cube(c1.trans(29, -28, 29),
                                  c3.trans(-29, -28, -29)):
                self.parent.parent.setblock(p, mat_block)
            for p in iterate_cube(c1.trans(32, -31, 32),
                                  c3.trans(-32, -28, -32)):
                self.parent.parent.setblock(p, materials.get('minecraft:air'))
            # holes in the glass
            for p in iterate_cube(c1.trans(32, -30, 28),
                                  c3.trans(-32, -29, -28)):
                self.parent.parent.setblock(p, materials.get('minecraft:air'))
            for p in iterate_cube(c1.trans(28, -30, 32),
                                  c3.trans(-28, -29, -32)):
                self.parent.parent.setblock(p, materials.get('minecraft:air'))
                # Spires
            if self.parent.parent.biome in _desert_biomes:
                for y in range(6):
                    self.parent.parent.setblock(c1.trans(20, -20 - y, 20),
                                                materials.get('minecraft:chiseled_sandstone'))
                    self.parent.parent.setblock(c1.trans(43, -20 - y, 20),
                                                materials.get('minecraft:chiseled_sandstone'))
                    self.parent.parent.setblock(c3.trans(-20, -20 - y, -20),
                                                materials.get('minecraft:chiseled_sandstone'))
                    self.parent.parent.setblock(c3.trans(-43, -20 - y, -20),
                                                materials.get('minecraft:chiseled_sandstone'))
                for y in range(2):
                    self.parent.parent.setblock(c1.trans(20, -26 - y, 20),
                                                materials.get('minecraft:oak_fence'))
                    self.parent.parent.setblock(c1.trans(43, -26 - y, 20),
                                                materials.get('minecraft:oak_fence'))
                    self.parent.parent.setblock(c3.trans(-20, -26 - y, -20),
                                                materials.get('minecraft:oak_fence'))
                    self.parent.parent.setblock(c3.trans(-43, -26 - y, -20),
                                                materials.get('minecraft:oak_fence'))
        # swamps and jungles are myan-like
        elif self.parent.parent.biome in _swamp_jungle_biomes:
            # Supports
            self.parent.parent.setblock(c1.trans(29, -29, 29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'))
            self.parent.parent.setblock(c1.trans(29, -30, 29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'),
                                        stairs(WEST))
            self.parent.parent.setblock(c1.trans(29, -31, 29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'))
            self.parent.parent.setblock(c1.trans(34, -29, 29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'),
                                        stairs(WEST))
            self.parent.parent.setblock(c1.trans(34, -30, 29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'))
            self.parent.parent.setblock(c1.trans(34, -31, 29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'),
                                        stairs(WEST))
            self.parent.parent.setblock(c1.trans(29, -29, 34),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'))
            self.parent.parent.setblock(c1.trans(29, -30, 34),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'),
                                        stairs(WEST))
            self.parent.parent.setblock(c1.trans(29, -31, 34),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'))
            self.parent.parent.setblock(c3.trans(-29, -29, -29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'),
                                        stairs(WEST))
            self.parent.parent.setblock(c3.trans(-29, -30, -29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'))
            self.parent.parent.setblock(c3.trans(-29, -31, -29),
                                        materials.get('minecraft:stone_brick_stairs[facing=east]'),
                                        stairs(WEST))
            # Roof
            for p in iterate_cube(c1.trans(29, -32, 29),
                                  c3.trans(-29, -32, -29)):
                self.parent.parent.setblock(p, materials.get('minecraft:chiseled_stone_bricks'))
            for p in iterate_cube(c1.trans(29, -28, 29),
                                  c3.trans(-29, -28, -29)):
                self.parent.parent.setblock(p, mat_floor)
            for p in iterate_cube(c1.trans(32, -32, 32),
                                  c3.trans(-32, -28, -32)):
                self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Other toppers
        else:
            # Supports
            self.parent.parent.setblock(c1.trans(29, -29, 29), mat_block)
            self.parent.parent.setblock(c1.trans(29, -30, 29), mat_block)
            self.parent.parent.setblock(c1.trans(34, -29, 29), mat_block)
            self.parent.parent.setblock(c1.trans(34, -30, 29), mat_block)
            self.parent.parent.setblock(c1.trans(29, -29, 34), mat_block)
            self.parent.parent.setblock(c1.trans(29, -30, 34), mat_block)
            self.parent.parent.setblock(c3.trans(-29, -29, -29), mat_block)
            self.parent.parent.setblock(c3.trans(-29, -30, -29), mat_block)
            # Roof
            for p in iterate_cube(c1.trans(28, -31, 28),
                                  c3.trans(-28, -31, -28)):
                self.parent.parent.setblock(p, mat_slab)
            for p in iterate_cube(c1.trans(29, -28, 29),
                                  c3.trans(-29, -28, -29)):
                self.parent.parent.setblock(p, mat_block)
            for p in iterate_cube(c1.trans(32, -31, 32),
                                  c3.trans(-32, -28, -32)):
                self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Supply chest
        p = c1.trans(30, -29, 30)
        self.parent.parent.setblock(p, materials.get('minecraft:chest'))
        self.parent.parent.addchest(p, 0)
        # Portal exit point
        self.parent.parent.dinfo['portal_exit'] = Vec(p.x + 1,
                                                      p.y,
                                                      p.z)


class RoundTowerEntrance(Blank):
    """A round stone tower over the entrance, with battlements at two levels.

    A 14-block drum with arched doorways rises one floor to a battlemented
    roof holding the supply chest; a narrower tower climbs to a second ring
    of battlements, as tall as the tower setting makes it. Mossy stone
    brick, or sandstone, ice, terracotta or cobblestone by biome."""
    _name = 'roundtowerentrance'
    _ruin = False
    _mat = materials.meta_mossystonebrick
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = True
    _dnamesB = (
        ('{A}Catacombs', 3),
        ('{A}Crypt', 1),
        ('{{owners}} Crypt', 1),
        ('Crypt of {{owner}}', 1),
        ('{A}Dungeon', 3),
        ('{A}Fortress', 1),
        ('{{owners}} Fortress', 1),
        ('Fortress of {{owner}}', 1),
        ('{{owners}} Hall', 3),
        ('{A}Keep', 1),
        ('{{owners}} Keep', 1),
        ('{A}Mines', 3),
        ('{A}Ruins', 3),
        ('{A}Tower', 3),
        ('{{owners}} Tower', 3),
        ('Tower to {{owner}}', 3),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1),
    )

    def render(self):
        # adjust to biomes if needed
        if self._biome is True:
            # Desert
            if self.parent.parent.biome in _desert_biomes:
                self._mat = materials.meta_decoratedsandstone
                self._stair = materials.get('minecraft:sandstone_stairs[facing=east]')
            # Ice Spikes
            elif self.parent.parent.biome in _ice_biomes:
                self._mat = materials.get('minecraft:packed_ice')
                self._stair = materials.get('minecraft:quartz_stairs[facing=east]')
            # Mesas
            elif self.parent.parent.biome in _mesa_biomes:
                self._mat = materials.get('minecraft:terracotta')
                self._stair = materials.get('minecraft:oak_stairs[facing=east]')
            # Swamps and such
            elif self.parent.parent.biome in _swamp_jungle_biomes:
                self._mat = materials.meta_mossycobble
                self._stair = materials.get('minecraft:cobblestone_stairs[facing=east]')

        # The room floor Y location
        room_floor = self.parent.loc.y + self.parent.parent.room_height - 3
        # The height of one room
        rheight = self.parent.parent.room_height
        # Entrance Level
        elev = room_floor - self.parent.parent.entrance.low_height
        # Ground level
        glev = room_floor - self.parent.parent.entrance.high_height
        # Chest level
        clev = glev - rheight
        # Battlement level
        blev = glev - rheight * 2 * cfg.tower
        maxlev = (self.parent.parent.world.max_y + 1 -
                  self.parent.parent.position.y)
        if -blev >= maxlev:
            blev = -maxlev + 2

        # corner of the inner shaft
        start = Vec(self.parent.loc.x + 6,
                    glev,
                    self.parent.loc.z + 6)
        # Corner of the inner wall
        wstart = start.trans(-1, 0, -1)
        # B Level is the upper battlements level
        b1 = Vec(wstart.x - 1, blev, wstart.z - 1)
        b2 = b1.trans(7, 0, 0)
        b3 = b1.trans(7, 0, 7)
        b4 = b1.trans(0, 0, 7)
        # C level is the chest level
        c1 = Vec(wstart.x - 4, clev, wstart.z - 4)
        c2 = c1.trans(13, 0, 0)
        c3 = c1.trans(13, 0, 13)
        c4 = c1.trans(0, 0, 13)
        # lower tower from ground up to chest level.
        #    The floor
        for p in iterate_cylinder(Vec(c1.x, glev, c1.z),
                                  Vec(c3.x, elev + 1, c3.z)):
            self.parent.parent.setblock(p, self._mat)
        #    The ceiling
        for p in iterate_cylinder(Vec(c1.x, clev + 1, c1.z),
                                  Vec(c3.x, clev + 1, c3.z)):
            self.parent.parent.setblock(p, self._mat)
        #    Outer wall and airspace
        for p in iterate_cylinder(c1.down(2),
                                  Vec(c3.x, glev, c3.z)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        for p in iterate_tube(Vec(c1.x, elev, c1.z),
                              Vec(c3.x, elev, c3.z),
                              abs(elev - clev)):
            self.parent.parent.setblock(p, self._mat)
        #    Battlements
        for p in iterate_cube(Vec(0, 0, 0), Vec(5, 0, 5)):
            if (((p.x + p.z) & 1) == 1):
                self.parent.parent.setblock(c1 + p, materials.get('minecraft:air'))
                self.parent.parent.setblock(c2.trans(-p.x, p.y, p.z),
                                            materials.get('minecraft:air'))
                self.parent.parent.setblock(c3.trans(-p.x, p.y, -p.z),
                                            materials.get('minecraft:air'))
                self.parent.parent.setblock(c4.trans(p.x, p.y, -p.z),
                                            materials.get('minecraft:air'))
        # Upper tower from chest level to battlement
        for p in iterate_cylinder(b1, Vec(b3.x, clev, b3.z)):
            self.parent.parent.setblock(p, self._mat)
        for p in iterate_cube(Vec(0, 0, 0), Vec(4, 0, 4)):
            if (((p.x + p.z) & 1) == 1):
                self.parent.parent.setblock(b1 + p, materials.get('minecraft:air'))
                self.parent.parent.setblock(b2.trans(-p.x, p.y, p.z),
                                            materials.get('minecraft:air'))
                self.parent.parent.setblock(b3.trans(-p.x, p.y, -p.z),
                                            materials.get('minecraft:air'))
                self.parent.parent.setblock(b4.trans(p.x, p.y, -p.z),
                                            materials.get('minecraft:air'))
        # Chest level openings
        # W/E
        for p in iterate_cube(Vec(b1.x + 3, clev, b1.z),
                              Vec(b1.x + 4, clev - 2, b1.z + 7)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # N/S
        for p in iterate_cube(Vec(b1.x, clev, b1.z + 3),
                              Vec(b1.x + 7, clev - 2, b1.z + 4)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Ground level openings
        # W side
        for p in iterate_cube(wstart.trans(2, 0, 0), wstart.trans(3, -2, -4)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # E side
        for p in iterate_cube(wstart.trans(2, 0, 5), wstart.trans(3, -2, 9)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # N side
        for p in iterate_cube(wstart.trans(0, 0, 2), wstart.trans(-4, -2, 3)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # S side
        for p in iterate_cube(wstart.trans(5, 0, 2), wstart.trans(9, -2, 3)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Clear air space inside the stairwell shaft
        for p in iterate_cube(Vec(wstart.x + 1, elev + 1, wstart.z + 1),
                              Vec(wstart.x + 4, blev - 2, wstart.z + 4)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Internal columns
        for p in iterate_cube(Vec(b1.x + 1, elev, b1.z + 1),
                              Vec(b1.x + 1, clev, b1.z + 1)):
            self.parent.parent.setblock(p, materials.get('minecraft:smooth_stone_slab[type=double]'))
        for p in iterate_cube(Vec(b2.x - 1, elev, b2.z + 1),
                              Vec(b2.x - 1, clev, b2.z + 1)):
            self.parent.parent.setblock(p, materials.get('minecraft:smooth_stone_slab[type=double]'))
        for p in iterate_cube(Vec(b3.x - 1, elev, b3.z - 1),
                              Vec(b3.x - 1, clev, b3.z - 1)):
            self.parent.parent.setblock(p, materials.get('minecraft:smooth_stone_slab[type=double]'))
        for p in iterate_cube(Vec(b4.x + 1, elev, b4.z - 1),
                              Vec(b4.x + 1, clev, b4.z - 1)):
            self.parent.parent.setblock(p, materials.get('minecraft:smooth_stone_slab[type=double]'))
        # (re)draw the staircase
        self.parent.parent.entrance.height = abs(room_floor - elev - 1)
        mat = materials.get('minecraft:oak_slab')
        if random.randint(1, 100) <= 50:
            mat = materials.get('minecraft:smooth_stone_slab')
        for p in iterate_spiral(Vec(start.x, room_floor + 4, start.z),
                                Vec(start.x + 4, room_floor + 4, start.z + 4),
                                (room_floor - blev) * 2):
            self.parent.parent.setblock(
                Vec(p.x, p.y // 2, p.z), mat,
                blockprops.slab('top' if (p.y & 1) == 0 else 'bottom'))
        # Supply chest
        pos = Vec(b1.x, clev, b1.z - 1)
        self.parent.parent.setblock(pos, materials.get('minecraft:chest'))
        self.parent.parent.addchest(pos, 0)
        # Portal exit point
        self.parent.parent.dinfo['portal_exit'] = Vec(pos.w(1).x,
                                                      clev,
                                                      pos.s(1).z)

        # Add a few details with upside-down stairs
        # Upside-down stair states for each side
        N = stairs(SOUTH, True)  # North side stair
        S = stairs(NORTH, True)  # South
        E = stairs(WEST, True)  # East
        W = stairs(EAST, True)  # West
        sb = self.parent.parent.setblock
        # Ground level archways
        sb(c1.trans(6, 3, 0), self._stair, E)
        sb(c1.trans(7, 3, 0), self._stair, W)
        sb(c4.trans(6, 3, 0), self._stair, E)
        sb(c4.trans(7, 3, 0), self._stair, W)
        sb(c1.trans(0, 3, 6), self._stair, S)
        sb(c1.trans(0, 3, 7), self._stair, N)
        sb(c2.trans(0, 3, 6), self._stair, S)
        sb(c2.trans(0, 3, 7), self._stair, N)

        # Ruin
        if self._ruin is True:
            ruinBlocks(b1.trans(0, rheight - 1, 0),
                       b3.trans(0, rheight - 1, 0),
                       rheight,
                       self.parent.parent)
        # Sandbar island
        if (self.parent.parent.entrance.inwater is False):
            return
        d = 2
        s1 = Vec(wstart.x - 3, glev + 1, wstart.z - 3)
        s3 = Vec(wstart.x + 8, glev + 1, wstart.z + 8)
        # Down to the dungeon's top: sandbar replaces only water, so the
        # island reaches the bed however deep the water is.
        for y in range(abs(glev)):
            for p in iterate_disc(s1.trans(-d, y, -d),
                                  s3.trans(d, y, d)):
                if (p not in self.parent.parent.blocks):
                    self.parent.parent.setblock(p, materials._sandbar)
            d += 1


class CastleEntrance(Blank):
    """A tall castle tower over the entrance.

    Arched doorways lead to stair that climb the castle tower."""
    _name = 'castleentrance'
    _ruin = False
    _mat = materials.meta_castlewall
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = True
    _dnamesB = (
        ('{A}Castle', 1),
        ('{{owners}} Castle', 1),
    )

    def setData(self):
        # The castle may extend in the cardinal directions. 
        # blank any adjacent ruins to make room.
        xsize = self.parent.parent.xsize
        zsize = self.parent.parent.zsize
        for p in (
            Vec(self.pos.x-1, 0, self.pos.z),
            Vec(self.pos.x+1, 0, self.pos.z),
            Vec(self.pos.x, 0, self.pos.z-1),
            Vec(self.pos.x, 0, self.pos.z+1),
        ):
            if (
                p.x >= 0 and
                p.x < xsize and
                p.z >= 0 and
                p.z < zsize
            ):
                blank = new('blank', self.parent.parent.rooms[p])
                self.parent.parent.rooms[p].ruins = [blank]


    def render(self):
        dungeon = self.parent.parent
        sb = dungeon.setblock
        air = materials.get('minecraft:air')
        trapdoor = materials.get('minecraft:spruce_trapdoor')
        lantern = random.choice((
            materials.get('minecraft:lantern'),
            materials.get('minecraft:soul_lantern'),
            materials.get('minecraft:waxed_copper_lantern'),
            materials.get('minecraft:waxed_exposed_copper_lantern'),
            materials.get('minecraft:waxed_oxidized_copper_lantern'),
            materials.get('minecraft:waxed_weathered_copper_lantern'),
        ))
        wood = random.choice((
            'oak',
            'spruce',
            'birch',
            'jungle',
            'dark_oak',
            'poplar',
            'spruce',
        ))
        bed_style = random.choice(
            (
                'black',
                'blue',
                'brown',
                'gray',
                'green',
                'magenta',
                'orange',
                'purple',
                'red',
                'straw',
                )
        )
        # Translate local room points to dungeon points
        L = self.parent.loc
        def at(x, y, z):
            return Vec(L.x + x, y, L.z + z)

        # Used to make sure we have solid ground.
        # We use Y as radius
        island_discs = [
            at(7, 9, 7),
        ]

        # The room floor Y location
        room_floor = self.parent.loc.y + dungeon.room_height - 3
        # The height of one room
        rheight = dungeon.room_height
        # Entrance Level (the lowest ground)
        elev = room_floor - dungeon.entrance.low_height
        # Ground level (the highest ground), the tower's ground floor
        glev = room_floor - dungeon.entrance.high_height
        # Roof level. The flagpole reaches 6 blocks above it, so keep that
        # inside the world.
        rlev = glev - rheight * 2 * cfg.tower
        top = dungeon.position.y - dungeon.world.max_y
        rlev = int(max(rlev, top + 6))

        # The castle consists of four spires with adjoined walls.
        # Two walls per side.
        #
        # 12
        # 43
        height1 = rheight * 2
        height2 = rheight * 4
        height3 = rheight * 6
        height4 = rheight * 8

        # Base of the tower is 13x13. Spires are 7x7 and overlap by 1 block

        # Clear the interior
        for p in iterate_cube(
            at(1, glev, 1),
            at(13, glev - height4, 13),
        ):
            sb(p, air)
        # Foundation, from the ground floor down to the lowest ground.
        for p in iterate_cube(at(1, glev, 1), at(13, elev + 1, 13)):
            sb(p, self._mat)

        # 2nd floor
        for p in iterate_cube(
            at(2, glev - height1, 2),
            at(12, glev - height1, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))

        # 3rd floor
        for p in iterate_cube(
            at(2, glev - height2, 7),
            at(12, glev - height2, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))
        for p in iterate_cube(
            at(7, glev - height2, 2),
            at(12, glev - height2, 7)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))

        # 4th floor
        for p in iterate_cube(
            at(2, glev - height3, 7),
            at(12, glev - height3, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))

        # 5th floor
        for p in iterate_cube(
            at(2, glev - height4, 7),
            at(7, glev - height4, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))

        # Walls up to the first 2 levels
        # Spire 1
        for p in iterate_cube(
            at(1, glev, 1),
            at(7, glev - height1, 1),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(1, glev, 1),
            at(1, glev - height1, 7),
        ):
            sb(p, self._mat)
        # Spire 2
        for p in iterate_cube(
            at(7, glev, 1),
            at(13, glev - height2, 1),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(13, glev, 1),
            at(13, glev - height2, 7),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(7, glev - height1, 7),
            at(7, glev - height2, 1),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(1, glev - height1, 7),
            at(7, glev - height2, 7),
        ):
            sb(p, self._mat)
        # Spire 3
        for p in iterate_cube(
            at(7, glev - height2, 7),
            at(13, glev - height3, 7),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(13, glev, 7),
            at(13, glev - height3, 13),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(7, glev, 13),
            at(13, glev - height3, 13),
        ):
            sb(p, self._mat)
        # Spire 4
        for p in iterate_cube(
            at(1, glev- height2, 7),
            at(7, glev - height4, 7),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(7, glev- height3, 7),
            at(7, glev - height4, 13),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(7, glev, 13),
            at(1, glev - height4, 13),
        ):
            sb(p, self._mat)
        for p in iterate_cube(
            at(1, glev, 13),
            at(1, glev - height4, 7),
        ):
            sb(p, self._mat)

        def battlement(start, direction):
            stairs = (
                materials.get("minecraft:andesite_stairs"),
                materials.get("minecraft:stone_stairs"),
                materials.get("minecraft:stone_brick_stairs"),
            )
            battlementA = {'facing': 'west', 'half': 'bottom'}
            battlementB = {'facing': 'east', 'half': 'bottom'}
            battlementC = {'facing': 'south', 'half': 'top'}
            button = materials.get('minecraft:stone_button[facing=north]')
            q = Vec(1, 0, 0)
            v = Vec(0, 0, -1)

            if direction is SOUTH:
                battlementA = {'facing': 'west', 'half': 'bottom'}
                battlementB = {'facing': 'east', 'half': 'bottom'}
                battlementC = {'facing': 'north', 'half': 'top'}
                button = materials.get('minecraft:stone_button[facing=south]')
                q = Vec(1, 0, 0)
                v = Vec(0, 0, 1)
            if direction is WEST:
                battlementA = {'facing': 'north', 'half': 'bottom'}
                battlementB = {'facing': 'south', 'half': 'bottom'}
                battlementC = {'facing': 'east', 'half': 'top'}
                button = materials.get('minecraft:stone_button[facing=west]')
                q = Vec(0, 0, 1)
                v = Vec(-1, 0, 0)
            if direction is EAST:
                battlementA = {'facing': 'north', 'half': 'bottom'}
                battlementB = {'facing': 'south', 'half': 'bottom'}
                battlementC = {'facing': 'west', 'half': 'top'}
                button = materials.get('minecraft:stone_button[facing=east]')
                q = Vec(0, 0, 1)
                v = Vec(1, 0, 0)

            sb(start,        random.choice(stairs), battlementA)
            sb(start + q,    random.choice(stairs), battlementA)
            sb(start+ q * 2, random.choice(stairs), battlementA)
            sb(start+ q * 3, self._mat)
            sb(start+ q * 3 + Vec(0, -1, 0), lantern)
            sb(start+ q * 4, random.choice(stairs), battlementB)
            sb(start+ q * 5, random.choice(stairs), battlementB)
            sb(start+ q * 6, random.choice(stairs), battlementB)
            start += Vec(0, 1, 0)
            sb(start+ q * 0, random.choice(stairs), battlementC)
            sb(start+ q * 1, self._mat)
            sb(start+ q * 1 + v, button)
            sb(start+ q * 2, random.choice(stairs), battlementC)
            sb(start+ q * 3, self._mat)
            sb(start+ q * 3 + v, button)
            sb(start+ q * 4, random.choice(stairs), battlementC)
            sb(start+ q * 5, self._mat)
            sb(start+ q * 5 + v, button)
            sb(start+ q * 6, random.choice(stairs), battlementC)
            start += Vec(0, 1, 0)
            sb(start+ q * 1, random.choice(stairs), battlementC)
            sb(start+ q * 3, random.choice(stairs), battlementC)
            sb(start+ q * 5, random.choice(stairs), battlementC)

        # Spire 4 battlements
        battlement(at(1, glev - height4 - 1, 6), NORTH)
        battlement(at(1, glev - height4 - 1, 14), SOUTH)
        battlement(at(0, glev - height4 - 1, 7), WEST)
        battlement(at(8, glev - height4 - 1, 7), EAST)

        # Spire 3 battlements
        battlement(at(7, glev - height3 - 1, 6), NORTH)
        battlement(at(7, glev - height3 - 1, 14), SOUTH)
        battlement(at(14, glev - height3 - 1, 7), EAST)

        # Spire 2 battlements
        battlement(at(7, glev - height2 - 1, 0), NORTH)
        battlement(at(6, glev - height2 - 1, 1), WEST)
        battlement(at(14, glev - height2 - 1, 1), EAST)

        # Spire 1 battlements
        battlement(at(1, glev - height1 - 1, 0), NORTH)
        battlement(at(0, glev - height1 - 1, 1), WEST)

        # Draw a cool door with a gate-like situation.
        def gate(start, direction, draw_base=True):
            # default is NORTH
            vf = Vec(1, 0, 0)
            vo = Vec(0, 0, -1)
            vi = Vec(0, 0, 1)
            vd = Vec(0, 1, 0)
            stair_face = 'east'
            stair_face_base = 'south'
            door_face = 'south'
            door_type = materials.get('minecraft:spruce_door')
            trap_door_type = materials.get('minecraft:dark_oak_trapdoor[open=true]')
            # Gates above ground level are light weight
            if start.y < glev-5:
                door_type = materials.get('minecraft:oak_door')
                trap_door_type = materials.get('minecraft:spruce_trapdoor[open=true]')

            if direction is SOUTH:
                vf = Vec(-1, 0, 0)
                vo = Vec(0, 0, 1)
                vi = Vec(0, 0, -1)
                stair_face = 'west'
                stair_face_base = 'north'
                door_face = 'north'
            if direction is EAST:
                vf = Vec(0, 0, -1)
                vo = Vec(1, 0, 0)
                vi = Vec(-1, 0, 0)
                stair_face = 'north'
                stair_face_base = 'west'
                door_face = 'west'
            if direction is WEST:
                vf = Vec(0, 0, 1)
                vo = Vec(-1, 0, 0)
                vi = Vec(1, 0, 0)
                stair_face = 'south'
                stair_face_base = 'east'
                door_face = 'east'

            # Door and door frame
            for p in range(0, 3):
                for q in range(1, 5):
                    sb(start-vf+vf*p+vd*q-vo,
                       trap_door_type,
                       {'facing':door_face})
            sb(start+vd*3-vo,door_type,blockprops.door(door_face, upper=True, hinge='left'))
            sb(start+vd*4-vo,door_type,blockprops.door(door_face, upper=False, hinge='left'))

            # Archway
            sb(start + vo, materials.get('minecraft:deepslate_tiles'))
            sb(start + vo - vf, materials.get('minecraft:deepslate_tile_slab'))
            sb(start + vo + vf, materials.get('minecraft:deepslate_tile_slab'))
            start += Vec(0, 1, 0)
            sb(start - vf*2 + vo, materials.get('minecraft:deepslate_tile_stairs'),
               {'facing': stair_face})
            sb(start + vf*2 + vo, materials.get('minecraft:deepslate_tile_stairs'),
               {'facing': blockprops.opposite(stair_face)})
            sb(start - vf + vo, materials.get('minecraft:deepslate_tile_slab[type=top]'))
            sb(start + vf + vo, materials.get('minecraft:deepslate_tile_slab[type=top]'))
            sb(start + vo, lantern, {'hanging':'true'})
            sb(start, air)
            sb(start + vf, materials.get('minecraft:stone_brick_stairs[half=top]'), {'facing':stair_face})
            sb(start - vf, materials.get('minecraft:stone_brick_stairs[half=top]'), {'facing':blockprops.opposite(stair_face)})
            for p in range(1, 4):
                sb(start+vo-vf*2+vd*p, materials.get('minecraft:deepslate_brick_wall'))
                sb(start+vo-vf*1+vd*p, air)
                sb(start+vo-vf*0+vd*p, air)
                sb(start+vo+vf*1+vd*p, air)
                sb(start+vo+vf*2+vd*p, materials.get('minecraft:deepslate_brick_wall'))
                sb(start-vf*1+vd*p, air)
                sb(start+vf*1+vd*p, air)
                sb(start+vd*p, air)
            if draw_base:
                sb(start-vf*2+vd*4+vo, materials.get('minecraft:deepslate_tiles'))
                sb(start+vf*2+vd*4+vo, materials.get('minecraft:deepslate_tiles'))
                sb(start-vf+vd*4+vo, materials.get('minecraft:mud_brick_stairs'), {'facing':stair_face_base})
                sb(start+vf+vd*4+vo, materials.get('minecraft:mud_brick_stairs'), {'facing':stair_face_base})
                sb(start+vd*4+vo, materials.get('minecraft:mud_brick_stairs'), {'facing':stair_face_base})
                sb(start-vf+vd*4, materials.get('minecraft:mud_bricks'))
                sb(start+vf+vd*4, materials.get('minecraft:mud_bricks'))
                sb(start+vd*4, materials.get('minecraft:mud_bricks'))

        # Arches and doors on each floor
        gate(at(7, glev - 5, 1), NORTH)
        gate(at(10, glev - 5, 13), SOUTH)
        gate(at(13, glev - 5, 7), EAST)
        gate(at(1, glev - 5, 4), WEST)
        gate(at(4, glev - height1 - 5, 7), NORTH, draw_base=False)
        gate(at(7, glev - height1 - 5, 4), WEST, draw_base=False)
        gate(at(10, glev - height2 - 5, 7), NORTH, draw_base=False)
        gate(at(7, glev - height3 - 5, 10), EAST, draw_base=False)

        # Bottom floor
        for p in iterate_cube(
            at(2, glev, 2),
            at(12, glev, 12)
        ):
            sb(p, materials.get('minecraft:mud_bricks'))

        # Stair drawing function
        def stairs(start, direction, steps, material):
            # default in NORTH
            vs = Vec(0, -1, -1)
            if direction is SOUTH:
                vs = Vec(0, -1, 1)
            if direction is EAST:
                vs = Vec(1, -1, 0)
            if direction is WEST:
                vs = Vec(-1, -1, 0)

            stair_mat = materials.get(f'minecraft:{material}_stairs[facing={direction}]')
            slab_mat = materials.get(f'minecraft:{material}_slab[type=top]')

            for p in range(steps):
                sb(start + vs*p + Vec(0,-1, 0), air)
                sb(start + vs*p + Vec(0,-2, 0), air)
                sb(start + vs*p + Vec(0,-3, 0), air)
                sb(start + vs*p, stair_mat)
                sb(start + vs*p + Vec(0, 1, 0), slab_mat)

        # First floor to mezzanine floor stairs
        for p in iterate_cube(
            at(2, glev-rheight, 2),
            at(12, glev-rheight, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))
        for p in iterate_cube(
            at(5, glev-rheight, 5),
            at(9, glev-rheight, 9)
        ):
            sb(p, air)
        for p in iterate_four_walls(
            at(4, glev-rheight-1, 4),
            at(10, glev-rheight-1, 10),
            0
        ):
            sb(p, materials.get(f'minecraft:{wood}_fence'))
        stairs(at(2, glev-1, 10), NORTH, rheight, wood)
        stairs(at(3, glev-1, 10), NORTH, rheight, wood)
        stairs(at(8, glev-rheight-1, 11), WEST, rheight, wood)
        stairs(at(8, glev-rheight-1, 12), WEST, rheight, wood)

        # Mezzanine to 2nd floor
        stairs(at(11, glev-rheight*2-1, 4), SOUTH, rheight, wood)
        stairs(at(12, glev-rheight*2-1, 4), SOUTH, rheight, wood)
        stairs(at(10, glev-rheight*3-1, 11), WEST, rheight, wood)
        stairs(at(10, glev-rheight*3-1, 12), WEST, rheight, wood)
        for p in iterate_cube(
            at(11, glev-rheight*3, 10),
            at(12, glev-rheight*3, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))

        # 2nd floor to 3rd floor
        for p in iterate_cube(
            at(2, glev-rheight*5, 8),
            at(12, glev-rheight*5, 12)
        ):
            sb(p, materials.get(f'minecraft:{wood}_slab[type=top]'))
        for p in iterate_cube(
            at(4, glev-rheight*5, 8),
            at(9, glev-rheight*5, 10)
        ):
            sb(p, air)
        stairs(at(4, glev-rheight*4-1, 8), EAST, rheight, wood)
        stairs(at(4, glev-rheight*4-1, 9), EAST, rheight, wood)

        # Ladders to the upper floors
        for p in iterate_cube(
            at(2, glev-rheight*5-1, 8),
            at(2, glev-rheight*6, 8)
        ):
            sb(p, materials.get('minecraft:ladder[facing=south]'))
        sb(at(2, glev-rheight*6-1, 8), materials.get('minecraft:spruce_trapdoor[facing=south]'))
        for p in iterate_cube(
            at(2, glev-rheight*6-1, 12),
            at(2, glev-rheight*8, 12)
        ):
            sb(p, materials.get('minecraft:ladder[facing=north]'))
        sb(at(2, glev-rheight*8-1, 12), materials.get('minecraft:spruce_trapdoor'))

        # Bring the entrance up to the first floor level
        dungeon.entrance.height = abs(glev - 3)

        # Portal exit point
        dungeon.dinfo['portal_exit'] = at(2, glev - height4 - 1, 9)

        # Random windows

        def place_window(start, direction, split=False, banner=False):
            shutter = materials.get(f'minecraft:spruce_trapdoor[facing={direction}]')
            gate = materials.get(f'minecraft:{wood}_fence_gate[facing={blockprops.opposite(direction)},open=true]')

            # Default is NORTH
            vo = Vec(0, 0, -1)
            vr = Vec(-1, 0, 0)
            if direction is SOUTH:
                vo = Vec(0, 0, 1)
                vr = Vec(1, 0, 0)
            if direction is WEST:
                vo = Vec(-1, 0, 0)
                vr = Vec(0, 0, -1)
            if direction is EAST:
                vo = Vec(1, 0, 0)
                vr = Vec(0, 0, 1)

            if split:
                place_window(start.up(1)+vr, direction)
                place_window(start-vr, direction)
                return

            if banner:
                # place a banner on the inside wall instead, but only if the
                # block is free
                flag = start.up(1)+vo*-1
                if dungeon.isair(flag):
                    sb(flag, materials.get('minecraft:white_wall_banner'), {'facing': blockprops.opposite(direction)})
                    dungeon.adddungeonbanner(flag)
                return

            # 50% lantern in the window
            if random.randint(1, 100) <= 50:
                sb(start.up(1), lantern, {'hanging':'true'})
            else:
                sb(start.up(1), air)
            sb(start, air)
            sb(start.up(1)+vo, gate)
            sb(start.up(2)+vo, shutter)

        def place_bars(start, direction, mat=materials.get(f'minecraft:{wood}_fence')):
                place_window(start, direction)
                sb(start.down(1), mat)
                sb(start, mat)
                sb(start.up(1), mat)

        # Iterate though possible window locations and place them
        windows = (
            # floor 1
            (at(3, glev-2, 1), NORTH),
            (at(11, glev-2, 1), NORTH),
            (at(13, glev-2, 3), EAST),
            (at(13, glev-2, 11), EAST),
            (at(3, glev-2, 13), SOUTH),
            (at(6, glev-2, 13), SOUTH),
            (at(1, glev-2, 8), WEST),
            (at(1, glev-2, 11), WEST),
            # floor 2
            (at(3, glev-rheight-2, 1), NORTH),
            (at(11, glev-rheight-2, 1), NORTH),
            (at(13, glev-rheight-2, 3), EAST),
            (at(13, glev-rheight-2, 11), EAST),
            (at(3, glev-rheight-2, 13), SOUTH),
            # (at(11, glev-rheight-2, 13), SOUTH), #  This one has a room
            (at(1, glev-rheight-2, 8), WEST),
            (at(1, glev-rheight-2, 11), WEST),
            # Floor 3 
            (at(10, glev-rheight*2-2, 1), NORTH),
            (at(13, glev-rheight*2-2, 4), EAST),
            (at(13, glev-rheight*2-2, 10), EAST),
            (at(4, glev-rheight*2-2, 13), SOUTH),
            (at(10, glev-rheight*2-2, 13), SOUTH),
            (at(1, glev-rheight*2-2, 10), WEST),
            # Floor 4
            (at(4, glev-rheight*3-2, 7), NORTH),
            (at(10, glev-rheight*3-2, 1), NORTH),
            (at(13, glev-rheight*3-2, 4), EAST),
            (at(13, glev-rheight*3-2, 10), EAST),
            (at(4, glev-rheight*3-2, 13), SOUTH),
            (at(10, glev-rheight*3-2, 13), SOUTH),
            (at(7, glev-rheight*3-2, 4), WEST),
            (at(1, glev-rheight*3-2, 10), WEST),
            # Floor 5
            (at(4, glev-rheight*4-2, 7), NORTH),
            (at(13, glev-rheight*4-2, 10), EAST),
            (at(4, glev-rheight*4-2, 13), SOUTH),
            (at(10, glev-rheight*4-2, 13), SOUTH),
            (at(1, glev-rheight*4-2, 10), WEST),
            # Floor 6
            (at(4, glev-rheight*5-2, 7), NORTH),
            (at(10, glev-rheight*5-2, 7), NORTH),
            (at(13, glev-rheight*5-2, 10), EAST),
            (at(4, glev-rheight*5-2, 13), SOUTH),
            (at(10, glev-rheight*5-2, 13), SOUTH),
            (at(1, glev-rheight*5-2, 10), WEST),
            # floor 7
            (at(4, glev-rheight*6-2, 7), NORTH),
            #(at(7, glev-rheight*6-2, 10), EAST),
            (at(4, glev-rheight*6-2, 13), SOUTH),
            (at(1, glev-rheight*6-2, 10), WEST),
            # floor 8
            (at(4, glev-rheight*7-2, 7), NORTH),
            (at(7, glev-rheight*7-2, 10), EAST),
            (at(4, glev-rheight*7-2, 13), SOUTH),
            (at(1, glev-rheight*7-2, 10), WEST),
        )
        for window in windows:
            # 40% chance no window
            if random.randint(1, 100) <= 40:
                # parts that are not windows get a dungeon banner on the inside
                place_window(window[0], window[1], banner=True)
                continue

            # First floor windows are all iron bars
            if window[0].y > glev-rheight:
                place_bars(window[0].up(1), window[1], materials.get('minecraft:iron_bars'))
                continue
            # Random window style
            r = random.randint(1, 100)
            if window[0].y < glev-rheight*2 and r <= 30:  # split window
                place_window(window[0], window[1], split=True)
            elif r <= 70:  # Bars
                place_bars(window[0], window[1])
            else:  # Normal window
                place_window(window[0], window[1])


        # Hanging lantern
        for p in range(1, 8):
            if random.randint(1, 100) <= 80:
                sb(at(7, glev-rheight*2+p, 7), materials.get('minecraft:iron_chain'))
            else:
                sb(at(7, glev-rheight*2+p, 7), materials.get('minecraft:lantern'), {'hanging':'true'})
        sb(at(7, glev-rheight*2+1, 7), materials.get('minecraft:tuff_brick_wall'))
        sb(at(7, glev-rheight*2+7, 7), materials.get('minecraft:iron_chain'))
        sb(at(7, glev-rheight*2+8, 7), materials.get('minecraft:shroomlight'))
        sb(at(6, glev-rheight*2+8, 7), materials.get('minecraft:bamboo_trapdoor[open=true,facing=west]'))
        sb(at(8, glev-rheight*2+8, 7), materials.get('minecraft:bamboo_trapdoor[open=true,facing=east]'))
        sb(at(7, glev-rheight*2+8, 6), materials.get('minecraft:bamboo_trapdoor[open=true,facing=north]'))
        sb(at(7, glev-rheight*2+8, 8), materials.get('minecraft:bamboo_trapdoor[open=true,facing=south]'))

        # Entry bases
        def entry_base(start, direction):
            stairs = (
                materials.get("minecraft:andesite_stairs[half=top]"),
                materials.get("minecraft:stone_stairs[half=top]"),
                materials.get("minecraft:stone_brick_stairs[half=top]"),
            )
            # default is NORTH
            vo = Vec(0, 0, -1)
            vs = Vec(1, 0, 0)
            face_side = WEST
            if direction is SOUTH:
                vo = Vec(0, 0, 1)
                vs = Vec(-1, 0, 0)
                face_side = EAST
            if direction is WEST:
                vo = Vec(-1, 0, 0)
                vs = Vec(0, 0, -1)
                face_side = SOUTH
            if direction is EAST:
                vo = Vec(1, 0, 0)
                vs = Vec(0, 0, 1)
                face_side = NORTH

            # Clear the area
            for p in iterate_cube(
                start.up(1)-vs*2+vo*2,
                start.up(13)+vs*2+vo*5
            ):
                sb(p, air)

            # Ground support
            t = start+vo*3
            island_discs.append(
                Vec(t.x, 3, t.z)
            )

            # Top frame is the same on all
            sb(start.up(6)+vs*2+vo, self._mat)
            sb(start.up(6)-vs*2+vo, self._mat)
            sb(start.up(6)+vs*2+vo*5, self._mat)
            sb(start.up(6)-vs*2+vo*5, self._mat)
            for p in range(3):
                sb(start.up(6)+vs*2+vo*2+vo*p, random.choice(stairs), {'facing':face_side})
                sb(start.up(6)-vs*2+vo*2+vo*p, random.choice(stairs), {'facing':blockprops.opposite(face_side)})
                sb(start.up(6)+vs-vs*p+vo*5, random.choice(stairs), {'facing':blockprops.opposite(direction)})
            button = materials.get('minecraft:stone_button')
            sb(start.up(6)-vs*3+vo, button, {'facing':face_side})
            sb(start.up(6)+vs*3+vo, button,  {'facing':blockprops.opposite(face_side)})
            sb(start.up(6)-vs*3+vo*5, button, {'facing':face_side})
            sb(start.up(6)+vs*3+vo*5, button,  {'facing':blockprops.opposite(face_side)})
            sb(start.up(6)-vs*2+vo*6, button, {'facing':direction})
            sb(start.up(6)+vs*2+vo*6, button, {'facing':direction})
            for p in range(-1, 2):
                for q in range(1, 5):
                    sb(start.up(6)+vs*p+vo*q, materials.get(f'minecraft:{wood}_slab[type=top]'))

            # Exterior frames
            r = random.randint(1, 100)
            # Enclosed frame
            if r <= 50:
                for p in iterate_four_walls(
                    start+vs*2,
                    start-vs*2+vo*5,
                    5
                ):
                    sb(p, self._mat)
                for p in iterate_cube(
                    start.up(1)+vs-vo,
                    start.up(5)-vs
                ):
                    sb(p, air)
                sb(start, materials.get('minecraft:mud_bricks'))
                sb(start-vs, materials.get('minecraft:mud_bricks'))
                sb(start+vs, materials.get('minecraft:mud_bricks'))
                for p in range(3):
                    sb(start.up(p)+vs*3+vo*2, self._mat)
                    sb(start.up(p)-vs*3+vo*2, self._mat)
                    sb(start.up(p)+vs*3+vo*4, self._mat)
                    sb(start.up(p)-vs*3+vo*4, self._mat)
                sb(start.up(3)+vs*3+vo*2, random.choice(stairs), {'half':'bottom','facing':face_side})
                sb(start.up(3)+vs*3+vo*4, random.choice(stairs), {'half':'bottom','facing':face_side})
                sb(start.up(3)-vs*3+vo*2, random.choice(stairs), {'half':'bottom','facing':blockprops.opposite(face_side)})
                sb(start.up(3)-vs*3+vo*4, random.choice(stairs), {'half':'bottom','facing':blockprops.opposite(face_side)})

                # Add a gate, or make the end open
                r = random.randint(1, 100)
                if r <= 75:
                    gate(start.up(4)+vo*5,direction, draw_base=False)
                    # Ground support
                    t = start+vo*4
                    island_discs.append(
                        Vec(t.x, 3, t.z)
                    )
                else:
                    # Open end
                    # Ground support
                    t = start+vo*5
                    island_discs.append(
                        Vec(t.x, 4, t.z)
                    )
                    for p in iterate_cube(
                        start+vo*5+vs,
                        start.up(4)+vo*8-vs
                    ):
                        sb(p, air)
                    for p in iterate_cube(
                        start.down(1)+vo*6+vs,
                        start.down(1)+vo*8-vs
                    ):
                        sb(p, materials.get('minecraft:mud_bricks'))
                        sb(p.up(1), air)
                        sb(p.up(2), air)
                    m = materials.get('minecraft:deepslate_tile_slab')
                    for p in range(5):
                        sb(start.up(4)-vs*2+vo*8+vs*p, m)
                        sb(start.up(4)-vs*2+vo*7+vs*p, m, {'type':'top'})
                        sb(start.up(5)-vs*2+vo*6+vs*p, m)
                    for p in range(3):
                        sb(start.up(p+1)+vs*2+vo*8, materials.get('minecraft:tuff_brick_wall'))
                        sb(start.up(p+1)-vs*2+vo*8, materials.get('minecraft:tuff_brick_wall'))
                    sb(start+vs*2+vo*8, materials.get('minecraft:tuff_wall'))
                    sb(start-vs*2+vo*8, materials.get('minecraft:tuff_wall'))
                    sb(start.down(1)+vs*2+vo*8, materials.get('minecraft:chiseled_tuff'))
                    sb(start.down(1)-vs*2+vo*8, materials.get('minecraft:chiseled_tuff'))
                    # Decos
                    m = materials.get('minecraft:barrel')
                    sb(start-vs+vo*5, m, {'facing':face_side})
                    sb(start-vs+vo*6, m, {'facing':direction})
                    sb(start.up(1)-vs+vo*6, m, {'facing':direction})
                    sb(start.up(2)-vs+vo*6, lantern)
                    m = materials.get('minecraft:hay_block[axis=x]')
                    sb(start+vs+vo*5, m)
                    sb(start+vs+vo*4, m, {'axis':'z'})
                    sb(start+vs+vo*3, m)
                    sb(start+vs+vo*2, m, {'axis':'z'})
                    sb(start.up(1)+vs+vo*4, m)
                    sb(start.up(1)+vs+vo*3, m, {'axis':'z'})
                    sb(start.up(1)+vs+vo*2, m)
                    sb(start.up(2)+vs+vo*3, m)

            # Open frame
            else:
                sb(start.up(5)+vs*2+vo*5, materials.get('minecraft:chiseled_tuff'))
                sb(start.up(5)-vs*2+vo*5, materials.get('minecraft:chiseled_tuff'))
                for p in range(4):
                    sb(start.up(p+1)+vs*2+vo*5, materials.get('minecraft:tuff_brick_wall'))
                    sb(start.up(p+1)-vs*2+vo*5, materials.get('minecraft:tuff_brick_wall'))
                sb(start+vs*2+vo*5, materials.get('minecraft:tuff_wall'))
                sb(start-vs*2+vo*5, materials.get('minecraft:tuff_wall'))

        # Entry tops
        def entry_top(start, direction):
            barrel = materials.get('minecraft:barrel[facing=up]')
            column = materials.get(f'minecraft:stripped_{wood}_log[axis=y]')
            planks = materials.get(f'minecraft:{wood}_planks')
            stairs = materials.get(f'minecraft:{wood}_stairs')
            fence = materials.get(f'minecraft:{wood}_fence')
            roof = (
                materials.get('minecraft:deepslate_tile_stairs'),
                materials.get('minecraft:polished_deepslate_stairs'),
                materials.get('minecraft:cobbled_deepslate_stairs'),
                materials.get('minecraft:deepslate_brick_stairs'),
            )
            tiles = (
                materials.get('minecraft:deepslate_tile_slab'),
                materials.get('minecraft:polished_deepslate_slab'),
                materials.get('minecraft:cobbled_deepslate_slab'),
                materials.get('minecraft:deepslate_brick_slab'),
            )

            # default is NORTH
            vo = Vec(0, 0, -1)
            vs = Vec(1, 0, 0)
            face_side = WEST
            if direction is SOUTH:
                vo = Vec(0, 0, 1)
                vs = Vec(-1, 0, 0)
                face_side = EAST
            if direction is WEST:
                vo = Vec(-1, 0, 0)
                vs = Vec(0, 0, -1)
                face_side = SOUTH
            if direction is EAST:
                vo = Vec(1, 0, 0)
                vs = Vec(0, 0, 1)
                face_side = NORTH
            oface_side = blockprops.opposite(face_side)
            odirection = blockprops.opposite(direction)

            sb(start+vo+vs*2, barrel)
            sb(start+vo-vs*2, barrel)
            sb(start+vo*5+vs*2, barrel)
            sb(start+vo*5-vs*2, barrel)
            sb(start.up(1)+vo+vs*2, column)
            sb(start.up(1)+vo-vs*2, column)
            sb(start.up(1)+vo*5+vs*2, column)
            sb(start.up(1)+vo*5-vs*2, column)
            sb(start.up(2)+vo+vs*2, column)
            sb(start.up(2)+vo-vs*2, column)
            sb(start.up(2)+vo*5+vs*2, column)
            sb(start.up(2)+vo*5-vs*2, column)
            sb(start.up(3)+vo+vs*2, barrel)
            sb(start.up(3)+vo-vs*2, barrel)
            sb(start.up(3)+vo*5+vs*2, barrel)
            sb(start.up(3)+vo*5-vs*2, barrel)

            for p in range(4):
                sb(start.up(p)+vo*5+vs, planks)
                sb(start.up(p)+vo*5-vs, planks)
                sb(start.up(p)+vo*2+vs*2, planks)
                sb(start.up(p)+vo*2-vs*2, planks)
                sb(start.up(p)+vo*4+vs*2, planks)
                sb(start.up(p)+vo*4-vs*2, planks)

            sb(start+vo*5, stairs, {'facing': odirection})
            sb(start+vo*3-vs*2, stairs, {'facing': oface_side})
            sb(start+vo*3+vs*2, stairs, {'facing': face_side})
            sb(start.up(3)+vo*5, stairs, {'half':'top','facing': odirection})
            sb(start.up(3)+vo*3-vs*2, stairs, {'half':'top','facing': oface_side})
            sb(start.up(3)+vo*3+vs*2, stairs, {'half':'top','facing': face_side})
            window = materials.get('minecraft:oak_trapdoor[open=true]')
            sb(start.up(1)+vo*5, window, {'facing': direction})
            sb(start.up(1)+vo*3-vs*2, window, {'facing': face_side})
            sb(start.up(1)+vo*3+vs*2, window, {'facing': oface_side})
            window = materials.get('minecraft:oak_trapdoor[half=top,open=true]')
            sb(start.up(2)+vo*5, window, {'facing': direction})
            sb(start.up(2)+vo*3-vs*2, window, {'facing': face_side})
            sb(start.up(2)+vo*3+vs*2, window, {'facing': oface_side})

            # roofs
            for p in range(1, 7):
                sb(start.up(4)+vs*3+vo*p, random.choice(roof), {'facing':face_side})
                sb(start.up(4)-vs*3+vo*p, random.choice(roof), {'facing':oface_side})
                sb(start.up(5)+vs*2+vo*p, random.choice(roof), {'facing':face_side})
                sb(start.up(5)-vs*2+vo*p, random.choice(roof), {'facing':oface_side})
                sb(start.up(6)+vs*1+vo*p, random.choice(roof), {'facing':face_side})
                sb(start.up(6)-vs*1+vo*p, random.choice(roof), {'facing':oface_side})
                sb(start.up(7)+vo*p, random.choice(tiles))
            sb(start.up(7)+vo*6, random.choice(roof), {'facing':direction})
            sb(start.up(4)+vo*5-vs*2, fence)
            sb(start.up(4)+vo*5-vs*1, fence)
            sb(start.up(4)+vo*5-vs*0, fence)
            sb(start.up(4)+vo*5+vs*1, fence)
            sb(start.up(4)+vo*5+vs*2, fence)
            sb(start.up(5)+vo*5-vs*1, fence)
            sb(start.up(5)+vo*5-vs*0, fence)
            sb(start.up(5)+vo*5+vs*1, fence)
            sb(start.up(6)+vo*5-vs*0, fence)
            for p in range(-1,2):
                for q in range(4):
                    sb(start.up(q)+vs*p, air)
                    sb(start.up(q)+vs*p+vo, air)
            sb(start.up(3), lantern, {'hanging':'true'})
            sb(start.up(3)-vs, materials.get(f'minecraft:stone_stairs[half=top,facing={face_side}]'))
            sb(start.up(3)+vs, materials.get(f'minecraft:stone_stairs[half=top,facing={oface_side}]'))

            # Room decorations
            room_style = weighted_choice(
                (
                    ('bedroom', 6),
                    ('library', 1),
                )
            )
            bed_head = materials.get(f'{bed_style}_bed[facing={direction},part=head]')
            bed_foot = materials.get(f'{bed_style}_bed[facing={direction},part=foot]')
            side_tables = (
                (
                    ('minecraft:composter', 4),
                    ('minecraft:scaffolding', 4),
                    ('minecraft:cartography_table', 2),
                    ('minecraft:crafting_table', 2),
                    ('minecraft:barrel', 2),
                )
            )
            table_items = (
                (
                    ('minecraft:sea_pickle[waterlogged=false,pickles=1]', 2),
                    ('minecraft:sea_pickle[waterlogged=false,pickles=2]', 2),
                    ('minecraft:sea_pickle[waterlogged=false,pickles=3]', 2),
                    ('minecraft:sea_pickle[waterlogged=false,pickles=4]', 2),
                    ('minecraft:candle[lit=true,candles=1]', 1),
                    ('minecraft:candle[lit=true,candles=2]', 1),
                    ('minecraft:candle[lit=true,candles=3]', 1),
                    ('minecraft:candle[lit=true,candles=4]', 1),
                    ('minecraft:candle[candles=1]', 1),
                    ('minecraft:candle[candles=2]', 1),
                    ('minecraft:candle[candles=3]', 1),
                    ('minecraft:candle[candles=4]', 1),
                    ('minecraft:potted_acacia_sapling', 1),
                    ('minecraft:potted_allium', 1),
                    ('minecraft:potted_azalea_bush', 1),
                    ('minecraft:potted_bamboo', 1),
                    ('minecraft:potted_cherry_sapling', 1),
                    ('minecraft:potted_crimson_roots', 1),
                    ('minecraft:potted_dead_bush', 1),
                    ('minecraft:potted_lily_of_the_valley', 1),
                    ('minecraft:potted_warped_fungus', 1),
                    ('minecraft:green_carpet', 3),
                    ('minecraft:brown_carpet', 3),
                    ('minecraft:gray_carpet', 3),
                    ('minecraft:moss_carpet', 3),
                )
            )
            if room_style == 'bedroom':
                if random.randint(1, 100) <= 50:
                    sb(start+vo*3, bed_foot)
                    sb(start+vo*4, bed_head)
                if random.randint(1, 100) <= 75:
                    sb(start+vo*4+vs, materials.get(weighted_choice(side_tables)))
                    if random.randint(1, 100) <= 50:
                        sb(start.up(1)+vo*4+vs, materials.get(weighted_choice(table_items)))
                if random.randint(1, 100) <= 75:
                    sb(start+vo*4-vs, materials.get(weighted_choice(side_tables)))
                    if random.randint(1, 100) <= 50:
                        sb(start.up(1)+vo*4-vs, materials.get(weighted_choice(table_items)))
            else:
                self.parent.parent.addlectern(start+vo*4, facing=odirection)
                for p in range(0, 4):
                    sb(start.up(p)+vo*4+vs, materials.get(f'minecraft:chiseled_bookshelf[facing={odirection}]'))
                    sb(start.up(p)+vo*4-vs, materials.get(f'minecraft:chiseled_bookshelf[facing={odirection}]'))

        # Entry roads
        if self.pos.x > 0:
            for p in iterate_cube(
                at(-4, glev+1, 3),
                at(-1, glev+1, 5),
            ):
                sb(p, materials.get('minecraft:mud_bricks'))
                sb(p.up(1), air)
                sb(p.up(2), air)
            entry_base(at(1, glev, 4), WEST)
            entry_top(at(1, glev-7, 4), WEST)
        if self.pos.x < self.parent.parent.xsize-1:
            for p in iterate_cube(
                at(15, glev+1, 6),
                at(18, glev+1, 8),
            ):
                sb(p, materials.get('minecraft:mud_bricks'))
                sb(p.up(1), air)
                sb(p.up(2), air)
            entry_base(at(13, glev, 7), EAST)
            entry_top(at(13, glev-7, 7), EAST)
        if self.pos.z > 0:
            for p in iterate_cube(
                at(6, glev+1, -4),
                at(8, glev+1, -1),
            ):
                sb(p, materials.get('minecraft:mud_bricks'))
                sb(p.up(1), air)
                sb(p.up(2), air)
            entry_base(at(7, glev, 1), NORTH)
            entry_top(at(7, glev-7, 1), NORTH)
        if self.pos.z < self.parent.parent.zsize-1:
            for p in iterate_cube(
                at(9, glev+1, 15),
                at(11, glev+1, 18),
            ):
                sb(p, materials.get('minecraft:mud_bricks'))
                sb(p.up(1), air)
                sb(p.up(2), air)
            entry_base(at(10, glev, 13), SOUTH)
            entry_top(at(10, glev-7, 13), SOUTH)

        # Sandbar/grass island
        # We have a list of discs that were added above based on the shape of
        # the castle
        island_mat = materials.get('minecraft:grass_block')
        if (dungeon.entrance.inwater is True):
            island_mat = materials._sandbar
        d = 0
        grow_chance = 100
        for y in range(abs(glev)):
            for disc in island_discs:
                s1 = Vec(disc.x-disc.y-d, glev+1+y, disc.z-disc.y-d)
                s2 = Vec(disc.x+disc.y+d, glev+1+y, disc.z+disc.y+d)
                for p in iterate_disc(s1, s2):
                    if (p not in dungeon.blocks):
                        sb(p, island_mat)
            if random.randint(1, 100) <= grow_chance:
                d += 1
                grow_chance *= .85

        # Supply chest 
        pos = at(12, glev - height1 - 1, 11)
        sb(pos, materials.get('minecraft:chest'), {'facing': WEST})
        dungeon.addchest(pos, 0)

        # some barrels
        p = 4
        q = 1
        while p > 0:
            for x in range(p):
                sb(at(12-x, glev - height1 - q, 12), materials.get('minecraft:barrel'))
            q += 1
            p -= random.randint(1, 2)

        return
        # Flagpole, fenced at its foot, flying the dungeon's banner.
        pole = at(7, rlev, 11)
        bamboo = materials.get('minecraft:bamboo_fence')
        ring = ((-1, -1), (0, -1), (1, -1), (1, 0),
                (1, 1), (0, 1), (-1, 1), (-1, 0))
        for k, (dx, dz) in enumerate(ring):
            # Join each post to the posts on either side of it.
            props = {}
            for ox, oz in (ring[k - 1], ring[(k + 1) % 8]):
                d = Vec(ox - dx, 0, oz - dz)
                props[{(0, -1): NORTH, (0, 1): SOUTH,
                       (-1, 0): WEST, (1, 0): EAST}[(d.x, d.z)]] = 'true'
            sb(pole.trans(dx, -1, dz), bamboo, props)
        for y in range(1, 6):
            sb(pole.up(y), materials.get('minecraft:spruce_fence'))
        sb(pole.up(6), materials.get('minecraft:lightning_rod'))
        flag = pole.trans(0, -5, 1)
        sb(flag, materials.get('minecraft:white_wall_banner'), {'facing': SOUTH})
        dungeon.adddungeonbanner(flag)

        # (re)draw the staircase, from the entrance room up to the roof.
        dungeon.entrance.height = abs(room_floor - elev - 1)
        mat = materials.get('minecraft:spruce_slab')
        if random.randint(1, 100) <= 50:
            mat = materials.get('minecraft:smooth_stone_slab')
        for p in iterate_spiral(at(6, room_floor * 2 + 1, 6),
                                at(10, room_floor * 2 + 1, 10),
                                (room_floor - rlev) * 2 + 2):
            sb(Vec(p.x, p.y // 2, p.z), mat,
               blockprops.slab('top' if (p.y & 1) == 0 else 'bottom'))


class SquareTowerEntrance(Blank):
    """A square stone tower over the entrance, with battlements at two levels.

    A thick-walled base rises one floor to a 10x10 battlemented platform
    holding the supply chest; a narrower tower climbs to a second
    battlemented top, as tall as the tower setting makes it. Materials
    follow the biome as for RoundTowerEntrance."""
    _name = 'squaretowerentrance'
    _ruin = False
    _mat = materials.meta_mossystonebrick
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _support = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = True
    _dnamesB = (
        ('{A}Catacombs', 3),
        ('{A}Crypt', 1),
        ('{{owners}} Crypt', 1),
        ('Crypt of {{owner}}', 1),
        ('{A}Dungeon', 3),
        ('{A}Fortress', 1),
        ('{{owners}} Fortress', 1),
        ('Fortress of {{owner}}', 1),
        ('{{owners}} Hall', 3),
        ('{A}Keep', 1),
        ('{{owners}} Keep', 1),
        ('{A}Mines', 3),
        ('{A}Ruins', 3),
        ('{A}Tower', 3),
        ('{{owners}} Tower', 3),
        ('Tower to {{owner}}', 3),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1),
    )

    def render(self):
        # adjust to biomes if needed
        if self._biome is True:
            # Desert
            if self.parent.parent.biome in _desert_biomes:
                self._mat = materials.meta_decoratedsandstone
                self._support = materials.get('minecraft:oak_stairs[facing=east]')
                self._stair = materials.get('minecraft:sandstone_stairs[facing=east]')
            # Ice Spikes
            elif self.parent.parent.biome in _ice_biomes:
                self._mat = materials.get('minecraft:packed_ice')
                self._support = materials.get('minecraft:quartz_stairs[facing=east]')
                self._stair = materials.get('minecraft:quartz_stairs[facing=east]')
            # Mesas
            elif self.parent.parent.biome in _mesa_biomes:
                self._mat = materials.get('minecraft:terracotta')
                self._support = materials.get('minecraft:oak_stairs[facing=east]')
                self._stair = materials.get('minecraft:oak_stairs[facing=east]')
            # Swamps and such
            elif self.parent.parent.biome in _swamp_jungle_biomes:
                self._mat = materials.meta_mossycobble
                self._support = materials.get('minecraft:cobblestone_stairs[facing=east]')
                self._stair = materials.get('minecraft:cobblestone_stairs[facing=east]')

        # The room floor Y location
        room_floor = self.parent.loc.y + self.parent.parent.room_height - 3
        # The height of one room
        rheight = self.parent.parent.room_height
        # Entrance Level
        elev = room_floor - self.parent.parent.entrance.low_height
        # Ground level
        glev = room_floor - self.parent.parent.entrance.high_height
        # Chest level
        clev = glev - rheight
        # Battlement level
        blev = glev - rheight * 2 * cfg.tower
        maxlev = (self.parent.parent.world.max_y + 1 -
                  self.parent.parent.position.y)
        if -blev >= maxlev:
            blev = -maxlev + 2

        # corner of the inner shaft
        start = Vec(self.parent.loc.x + 6,
                    glev,
                    self.parent.loc.z + 6)
        # Corner of the inner wall
        wstart = start.trans(-1, 0, -1)
        # B Level is the upper battlements level
        b1 = Vec(wstart.x - 1, blev, wstart.z - 1)
        b2 = b1.trans(7, 0, 0)
        b3 = b1.trans(7, 0, 7)
        b4 = b1.trans(0, 0, 7)
        # C level is the chest level
        c1 = Vec(wstart.x - 2, clev, wstart.z - 2)
        c2 = c1.trans(9, 0, 0)
        c3 = c1.trans(9, 0, 9)
        c4 = c1.trans(0, 0, 9)
        # Chest level battlements
        #    This is the solid outer wall right under the battlements
        for p in iterate_cube(c1, c3):
            self.parent.parent.setblock(p, self._mat)
        #    The "floor" This extends to the ground to make the base thicker.
        for p in iterate_cube(c1.trans(1, 1, 1),
                              Vec(c3.x - 1, elev, c3.z - 1)):
            self.parent.parent.setblock(p, self._mat)
        #    Place the battlement blocks on the wall
        for p in iterate_cube(Vec(0, -1, 0), Vec(4, -1, 4)):
            if (((p.x + p.z) & 1) == 0):
                self.parent.parent.setblock(c1 + p, self._mat)
                self.parent.parent.setblock(c2.trans(-p.x, p.y, p.z),
                                            self._mat)
                self.parent.parent.setblock(c3.trans(-p.x, p.y, -p.z),
                                            self._mat)
                self.parent.parent.setblock(c4.trans(p.x, p.y, -p.z),
                                            self._mat)
        #     Carve out a walkway
        for p in iterate_cube(c1.trans(1, 0, 1),
                              c3.trans(-1, -10, -1)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Battlements (top of the tower)
        #    This is the solid outer wall right under the battlements
        for p in iterate_cube(b1, b3):
            self.parent.parent.setblock(p, self._mat)
        #    Place the battlement blocks on the wall
        for p in iterate_cube(Vec(0, -1, 0), Vec(2, -1, 2)):
            if (((p.x + p.z) & 1) == 0):
                self.parent.parent.setblock(b1 + p, self._mat)
                self.parent.parent.setblock(b2.trans(-p.x, p.y, p.z),
                                            self._mat)
                self.parent.parent.setblock(b3.trans(-p.x, p.y, -p.z),
                                            self._mat)
                self.parent.parent.setblock(b4.trans(p.x, p.y, -p.z),
                                            self._mat)
        # Clear air space inside the tower
        for p in iterate_cube(Vec(wstart.x, elev, wstart.z),
                              Vec(wstart.x + 5, blev - 2, wstart.z + 5)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Walls
        for p in iterate_four_walls(Vec(wstart.x, elev, wstart.z),
                                    Vec(wstart.x + 5, elev, wstart.z + 5),
                                    elev - blev - 1):
            self.parent.parent.setblock(p, self._mat)
        # Chest level openings
        # W side
        for p in iterate_cube(c1.trans(3, 0, 2), c1.trans(6, -3, 2)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # E side
        for p in iterate_cube(c1.trans(3, 0, 7), c1.trans(6, -3, 7)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # N side
        for p in iterate_cube(c1.trans(2, 0, 3), c1.trans(2, -3, 6)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # S side
        for p in iterate_cube(c1.trans(7, 0, 3), c1.trans(7, -3, 6)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # Ground level openings
        # W side
        for p in iterate_cube(wstart.trans(2, 0, 0),
                              wstart.trans(3, -3, -1)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # E side
        for p in iterate_cube(wstart.trans(2, 0, 5), wstart.trans(3, -3, 6)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # N side
        for p in iterate_cube(wstart.trans(0, 0, 2), wstart.trans(-1, -3, 3)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # S side
        for p in iterate_cube(wstart.trans(5, 0, 2), wstart.trans(6, -3, 3)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        # (re)draw the staircase
        self.parent.parent.entrance.height = abs(room_floor - elev - 1)
        mat = materials.get('minecraft:oak_slab')
        if random.randint(1, 100) <= 50:
            mat = materials.get('minecraft:smooth_stone_slab')
        for p in iterate_spiral(Vec(start.x, room_floor + 4, start.z),
                                Vec(start.x + 4, room_floor + 4, start.z + 4),
                                (room_floor - blev) * 2):
            self.parent.parent.setblock(
                Vec(p.x, p.y // 2, p.z), mat,
                blockprops.slab('top' if (p.y & 1) == 0 else 'bottom'))
        # Supply chest
        pos = c1.trans(1, 0, 1)
        self.parent.parent.setblock(pos, materials.get('minecraft:chest'))
        self.parent.parent.addchest(pos, 0)
        # Portal exit point
        self.parent.parent.dinfo['portal_exit'] = Vec(pos.s(2).x,
                                                      clev,
                                                      pos.s(2).z)

        # Add a few details with upside-down stairs
        # Upside-down stair states for each side
        N = stairs(SOUTH, True)  # North side stair
        S = stairs(NORTH, True)  # South
        E = stairs(WEST, True)  # East
        W = stairs(EAST, True)  # West
        sb = self.parent.parent.setblock
        # Some supports under the lower battlements
        sb(c1.trans(3, 1, 0), self._support, N)
        sb(c1.trans(6, 1, 0), self._support, N)
        sb(c4.trans(3, 1, 0), self._support, S)
        sb(c4.trans(6, 1, 0), self._support, S)
        sb(c1.trans(0, 1, 3), self._support, W)
        sb(c1.trans(0, 1, 6), self._support, W)
        sb(c2.trans(0, 1, 3), self._support, E)
        sb(c2.trans(0, 1, 6), self._support, E)
        # Supports under the upper battlements
        sb(b1.trans(2, 1, 0), self._support, N)
        sb(b1.trans(5, 1, 0), self._support, N)
        sb(b4.trans(2, 1, 0), self._support, S)
        sb(b4.trans(5, 1, 0), self._support, S)
        sb(b1.trans(0, 1, 2), self._support, W)
        sb(b1.trans(0, 1, 5), self._support, W)
        sb(b2.trans(0, 1, 2), self._support, E)
        sb(b2.trans(0, 1, 5), self._support, E)
        # Ground level archways
        sb(c1.trans(4, 3, 1), self._stair, E)
        sb(c1.trans(5, 3, 1), self._stair, W)
        sb(c4.trans(4, 3, -1), self._stair, E)
        sb(c4.trans(5, 3, -1), self._stair, W)
        sb(c1.trans(1, 3, 4), self._stair, S)
        sb(c1.trans(1, 3, 5), self._stair, N)
        sb(c2.trans(-1, 3, 4), self._stair, S)
        sb(c2.trans(-1, 3, 5), self._stair, N)
        # Chest level archways
        sb(c1.trans(3, -3, 2), self._stair, E)
        sb(c1.trans(6, -3, 2), self._stair, W)
        sb(c4.trans(3, -3, -2), self._stair, E)
        sb(c4.trans(6, -3, -2), self._stair, W)
        sb(c1.trans(2, -3, 3), self._stair, S)
        sb(c1.trans(2, -3, 6), self._stair, N)
        sb(c2.trans(-2, -3, 3), self._stair, S)
        sb(c2.trans(-2, -3, 6), self._stair, N)

        # Ruin
        if self._ruin is True:
            ruinBlocks(b1.trans(0, rheight - 1, 0),
                       b3.trans(0, rheight - 1, 0),
                       rheight,
                       self.parent.parent)
        # Sandbar island
        if (self.parent.parent.entrance.inwater is False):
            return
        d = 2
        s1 = Vec(wstart.x - 3, glev + 1, wstart.z - 3)
        s3 = Vec(wstart.x + 8, glev + 1, wstart.z + 8)
        # Down to the dungeon's top: sandbar replaces only water, so the
        # island reaches the bed however deep the water is.
        for y in range(abs(glev)):
            for p in iterate_disc(s1.trans(-d, y, -d),
                                  s3.trans(d, y, d)):
                if (p not in self.parent.parent.blocks):
                    self.parent.parent.setblock(p, materials._sandbar)
            d += 1


# Square tower variants
class RuinedSquareTowerEntrance(SquareTowerEntrance):
    """Like SquareTowerEntrance, but the top of the tower has crumbled away.

    No crumbling happens if ruin_ruins is off."""
    _name = 'ruinedsquaretowerentrance'
    _ruin = True


class SquareTowerEntranceStoneBrick(SquareTowerEntrance):
    """Like SquareTowerEntrance, but always mossy stone brick."""
    _name = 'squaretowerentrancestonebrick'
    _ruin = False
    _mat = materials.meta_mossystonebrick
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = False


class RuinedSquareTowerEntranceStoneBrick(SquareTowerEntrance):
    """Like RuinedSquareTowerEntrance, but always mossy stone brick."""
    _name = 'ruinedsquaretowerentrancestonebrick'
    _ruin = True
    _mat = materials.meta_mossystonebrick
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = False


class SquareTowerEntranceCobble(SquareTowerEntrance):
    """Like SquareTowerEntrance, but always mossy cobblestone."""
    _name = 'squaretowerentrancecobble'
    _ruin = False
    _mat = materials.meta_mossycobble
    _stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
    _biome = False


class RuinedSquareTowerEntranceCobble(SquareTowerEntrance):
    """Like RuinedSquareTowerEntrance, but always mossy cobblestone."""
    _name = 'ruinedsquaretowerentrancecobble'
    _ruin = True
    _mat = materials.meta_mossycobble
    _stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
    _biome = False


# Round tower variants
class RuinedRoundTowerEntrance(RoundTowerEntrance):
    """Like RoundTowerEntrance, but the top of the tower has crumbled away.

    No crumbling happens if ruin_ruins is off."""
    _name = 'ruinedroundtowerentrance'
    _ruin = True


class RoundTowerEntranceCobble(RoundTowerEntrance):
    """Like RoundTowerEntrance, but always mossy cobblestone."""
    _name = 'roundtowerentrancecobble'
    _ruin = False
    _mat = materials.meta_mossycobble
    _stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
    _biome = False


class RuinedRoundTowerEntranceCobble(RoundTowerEntrance):
    """Like RuinedRoundTowerEntrance, but always mossy cobblestone."""
    _name = 'ruinedroundtowerentrancecobble'
    _ruin = True
    _mat = materials.meta_mossycobble
    _stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
    _biome = False


class RoundTowerEntranceStoneBrick(RoundTowerEntrance):
    """Like RoundTowerEntrance, but always mossy stone brick."""
    _name = 'roundtowerentrancestonebrick'
    _ruin = False
    _mat = materials.meta_mossystonebrick
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = False


class RuinedRoundTowerEntranceStoneBrick(RoundTowerEntrance):
    """Like RuinedRoundTowerEntrance, but always mossy stone brick."""
    _name = 'ruinedroundtowerentrancestonebrick'
    _ruin = True
    _mat = materials.meta_mossystonebrick
    _stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
    _biome = False


class RuinedFane(Blank):
    """A ruined Gothic church, 2x3 chunks, built over the entrance.

    A tall nave with pews and a raised altar, flanked by low wings and four
    buttressed corner towers about 30 blocks high that may be crumbled. A
    double supply chest sits on the altar, sometimes with a cleric villager
    nearby. Sandstone, ice and snow, or terracotta in desert, snowy and
    badlands biomes."""
    _name = 'ruinedfane'
    _dnamesB = (
        ('{A}Catacombs', 3),
        ('{A}Crypt', 1),
        ('{{owners}} Crypt', 1),
        ('Crypt of {{owner}}', 1),
        ('{A}Fortress', 1),
        ('{{owners}} Fortress', 1),
        ('Fortress of {{owner}}', 1),
        ('{{owners}} Hall', 3),
        ('{A}Keep', 1),
        ('{{owners}} Keep', 1),
        ('{A}Fane', 3),
        ('{A}Ruins', 3),
        ('{A}Temple', 1),
        ('{{owners}} Temple', 1),
        ('Temple to {{owner}}', 1),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1),
    )

    def render(self):

        wall = materials.get('minecraft:stone_bricks')
        buttress = materials.get('minecraft:cobblestone')
        buttressStair = materials.get('minecraft:cobblestone_stairs[facing=east]')
        soil = materials.get('minecraft:dirt')
        topsoil = materials.get('minecraft:grass_block')
        floor = materials.get('minecraft:stone')
        singleSlab = materials.get('minecraft:smooth_stone_slab')
        doubleSlab = materials.get('minecraft:smooth_stone_slab[type=double]')
        stair = materials.get('minecraft:stone_brick_stairs[facing=east]')

        N = stairs(NORTH)  # North ascending stair
        S = stairs(SOUTH)  # South
        E = stairs(EAST)  # East
        W = stairs(WEST)  # West

        # Desert
        if self.parent.parent.biome in _desert_biomes:
            wall = materials.get('minecraft:cut_sandstone')
            buttress = materials.get('minecraft:sandstone')
            buttressStair = materials.get('minecraft:sandstone_stairs[facing=east]')
            soil = materials.get('minecraft:sand')
            topsoil = materials.get('minecraft:sand')
            floor = materials.get('minecraft:stone')
            singleSlab = materials.get('minecraft:sandstone_slab')
            doubleSlab = materials.get('minecraft:chiseled_sandstone')
            stair = materials.get('minecraft:oak_stairs[facing=east]')
        # Ice Spikes
        elif self.parent.parent.biome in _ice_biomes:
            wall = materials.get('minecraft:packed_ice')
            buttress = materials.get('minecraft:ice')
            buttressStair = materials.get('minecraft:quartz_stairs[facing=east]')
            soil = materials.get('minecraft:snow_block')
            topsoil = materials.get('minecraft:snow_block')
            floor = materials.get('minecraft:snow_block')
            singleSlab = materials.get('minecraft:quartz_slab')
            doubleSlab = materials.get('minecraft:chiseled_quartz_block')
            stair = materials.get('minecraft:quartz_stairs[facing=east]')
        # Mesas
        elif self.parent.parent.biome in _mesa_biomes:
            wall = materials.get('minecraft:terracotta')
            buttress = materials.get('minecraft:terracotta')
            buttressStair = materials.get('minecraft:oak_stairs[facing=east]')
            soil = materials.get('minecraft:red_sand')
            topsoil = materials.get('minecraft:red_sand')
            floor = materials.get('minecraft:brown_terracotta')
            singleSlab = materials.get('minecraft:orange_terracotta')
            doubleSlab = materials.get('minecraft:orange_terracotta')
            stair = materials.get('minecraft:oak_stairs[facing=east]')

        # the fane is 2 chunks by 3 chunks
        # do we need to move it west or north?
        xsize = self.parent.parent.xsize
        zsize = self.parent.parent.zsize
        self.spos = copy(self.pos)
        movedX = 0
        movedZ = 0
        if self.spos.x > xsize - 2:
            self.spos.x -= 1
            movedX += 1
        if self.spos.z > zsize - 3:
            self.spos.z -= 2
            movedZ += 2
        # Now go through and override the ruins on any chunks we covered to
        # be blank.
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 1, 0, self.spos.z + 2)):
            if p == self.pos:
                continue
            blank = new('blank', self.parent.parent.rooms[p])
            self.parent.parent.rooms[p].ruins = [blank]

        # where to begin
        # Floor height at NW corner
        start = self.parent.loc + Vec(0, self.parent.parent.room_height - 3, 0)
        # translate it 4 on the x/z to surround the stairs, translate it
        # more x/z if we had to move the building inside the dungeon
        # boundary. Move up to ground level for the entrance.
        start = start.trans(4 - self.parent.parent.room_size * movedX,
                            -self.parent.parent.entrance.low_height,
                            4 - self.parent.parent.room_size * movedZ)

        # clear the inside
        for p in iterate_cube(start.trans(1, 0, 1),
                              start.trans(22, -9, 38)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        for p in iterate_cube(start.trans(8, -9, 1),
                              start.trans(15, -15, 38)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        for p in iterate_cube(
                start.trans(0, 1, 0),
                start.trans(23, self.parent.loc.y - start.y, 39)
                ):
            self.parent.parent.setblock(p, soil)
        for p in iterate_cube(start.trans(0, 0, 0),
                              start.trans(23, 0, 39)):
            self.parent.parent.setblock(p, topsoil)

        # make four corner towers
        locs = [
            start,
            start.trans(16, 0, 0),
            start.trans(0, 0, 32),
            start.trans(16, 0, 32)
        ]

        for loc in locs:
            # level one
            for p in iterate_cube(loc, loc.trans(7, 0, 7)):
                self.parent.parent.setblock(p, floor)

            for p in iterate_four_walls(loc, loc.trans(7, 0, 7), 10):
                self.parent.parent.setblock(p, wall)

            for p in iterate_cube(loc.down(3), loc.up(10)):
                self.parent.parent.setblock(p.trans(1, 0, -1), buttress)
                self.parent.parent.setblock(p.trans(3, 0, -1), buttress)
                self.parent.parent.setblock(p.trans(4, 0, -1), buttress)
                self.parent.parent.setblock(p.trans(6, 0, -1), buttress)
                self.parent.parent.setblock(p.trans(1, 0, 8), buttress)
                self.parent.parent.setblock(p.trans(3, 0, 8), buttress)
                self.parent.parent.setblock(p.trans(4, 0, 8), buttress)
                self.parent.parent.setblock(p.trans(6, 0, 8), buttress)
                self.parent.parent.setblock(p.trans(-1, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(-1, 0, 3), buttress)
                self.parent.parent.setblock(p.trans(-1, 0, 4), buttress)
                self.parent.parent.setblock(p.trans(-1, 0, 6), buttress)
                self.parent.parent.setblock(p.trans(8, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(8, 0, 3), buttress)
                self.parent.parent.setblock(p.trans(8, 0, 4), buttress)
                self.parent.parent.setblock(p.trans(8, 0, 6), buttress)

            for p in [Vec(1, -11, -1),
                      Vec(3, -11, -1),
                      Vec(4, -11, -1),
                      Vec(6, -11, -1)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            S)
            for p in [Vec(1, -11, 8),
                      Vec(3, -11, 8),
                      Vec(4, -11, 8),
                      Vec(6, -11, 8)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            N)
            for p in [Vec(-1, -11, 1),
                      Vec(-1, -11, 3),
                      Vec(-1, -11, 4),
                      Vec(-1, -11, 6)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            E)
            for p in [Vec(8, -11, 1),
                      Vec(8, -11, 3),
                      Vec(8, -11, 4),
                      Vec(8, -11, 6)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            W)

            # level 2
            for p in iterate_cube(loc.up(11), loc.up(20)):
                self.parent.parent.setblock(p.trans(0, 0, 0), wall)
                self.parent.parent.setblock(p.trans(1, 0, 0), buttress)
                self.parent.parent.setblock(p.trans(2, 0, 0), wall)
                self.parent.parent.setblock(p.trans(3, 0, 0), buttress)
                self.parent.parent.setblock(p.trans(4, 0, 0), buttress)
                self.parent.parent.setblock(p.trans(5, 0, 0), wall)
                self.parent.parent.setblock(p.trans(6, 0, 0), buttress)
                self.parent.parent.setblock(p.trans(7, 0, 0), wall)
                self.parent.parent.setblock(p.trans(0, 0, 7), wall)
                self.parent.parent.setblock(p.trans(1, 0, 7), buttress)
                self.parent.parent.setblock(p.trans(2, 0, 7), wall)
                self.parent.parent.setblock(p.trans(3, 0, 7), buttress)
                self.parent.parent.setblock(p.trans(4, 0, 7), buttress)
                self.parent.parent.setblock(p.trans(5, 0, 7), wall)
                self.parent.parent.setblock(p.trans(6, 0, 7), buttress)
                self.parent.parent.setblock(p.trans(7, 0, 7), wall)

                self.parent.parent.setblock(p.trans(0, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(0, 0, 2), wall)
                self.parent.parent.setblock(p.trans(0, 0, 3), buttress)
                self.parent.parent.setblock(p.trans(0, 0, 4), buttress)
                self.parent.parent.setblock(p.trans(0, 0, 5), wall)
                self.parent.parent.setblock(p.trans(0, 0, 6), buttress)
                self.parent.parent.setblock(p.trans(7, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(7, 0, 2), wall)
                self.parent.parent.setblock(p.trans(7, 0, 3), buttress)
                self.parent.parent.setblock(p.trans(7, 0, 4), buttress)
                self.parent.parent.setblock(p.trans(7, 0, 5), wall)
                self.parent.parent.setblock(p.trans(7, 0, 6), buttress)

            for p in [Vec(1, -21, 0),
                      Vec(3, -21, 0),
                      Vec(4, -21, 0),
                      Vec(6, -21, 0)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            S)
            for p in [Vec(1, -21, 7),
                      Vec(3, -21, 7),
                      Vec(4, -21, 7),
                      Vec(6, -21, 7)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            N)
            for p in [Vec(0, -21, 1),
                      Vec(0, -21, 3),
                      Vec(0, -21, 4),
                      Vec(0, -21, 6)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            E)
            for p in [Vec(7, -21, 1),
                      Vec(7, -21, 3),
                      Vec(7, -21, 4),
                      Vec(7, -21, 6)]:
                self.parent.parent.setblock(loc.trans(p.x, p.y, p.z),
                                            buttressStair,
                                            W)

            # level 3
            for p in iterate_cube(loc.up(21), loc.up(30)):
                self.parent.parent.setblock(p.trans(1, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(2, 0, 1), wall)
                self.parent.parent.setblock(p.trans(3, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(4, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(5, 0, 1), wall)
                self.parent.parent.setblock(p.trans(6, 0, 1), buttress)
                self.parent.parent.setblock(p.trans(1, 0, 6), buttress)
                self.parent.parent.setblock(p.trans(2, 0, 6), wall)
                self.parent.parent.setblock(p.trans(3, 0, 6), buttress)
                self.parent.parent.setblock(p.trans(4, 0, 6), buttress)
                self.parent.parent.setblock(p.trans(5, 0, 6), wall)
                self.parent.parent.setblock(p.trans(6, 0, 6), buttress)

                self.parent.parent.setblock(p.trans(1, 0, 2), wall)
                self.parent.parent.setblock(p.trans(1, 0, 3), buttress)
                self.parent.parent.setblock(p.trans(1, 0, 4), buttress)
                self.parent.parent.setblock(p.trans(1, 0, 5), wall)
                self.parent.parent.setblock(p.trans(6, 0, 2), wall)
                self.parent.parent.setblock(p.trans(6, 0, 3), buttress)
                self.parent.parent.setblock(p.trans(6, 0, 4), buttress)
                self.parent.parent.setblock(p.trans(6, 0, 5), wall)

            # follies
            for p in iterate_cube(loc.up(32), loc.up(33)):
                self.parent.parent.setblock(p.trans(2, 0, 2), wall)
                self.parent.parent.setblock(p.trans(2, 0, 5), wall)
                self.parent.parent.setblock(p.trans(5, 0, 2), wall)
                self.parent.parent.setblock(p.trans(5, 0, 5), wall)

            for p in iterate_cube(loc.trans(2, -31, 2), loc.trans(5, -31, 5)):
                self.parent.parent.setblock(p, wall)

            # Randomly ruin
            if random.random() < .50:
                h = random.randint(0, 10)
                ruinBlocks(loc.trans(0, -25 + h, 0),
                           loc.trans(7, -25 + h, 7),
                           10 + h,
                           self.parent.parent,
                           aggressive=True)

        # curtains
        for p in iterate_cube(start.trans(1, 0, 8),
                              start.trans(1, -9, 31)):
            self.parent.parent.setblock(p, wall)
        for p in iterate_cube(start.trans(22, 0, 8),
                              start.trans(22, -9, 31)):
            self.parent.parent.setblock(p, wall)
        for p in iterate_cube(start.trans(8, 0, 1),
                              start.trans(15, -15, 1)):
            self.parent.parent.setblock(p, wall)
        for p in iterate_cube(start.trans(8, 0, 38),
                              start.trans(15, -15, 38)):
            self.parent.parent.setblock(p, wall)

        # wing ceilings
        for p in iterate_cube(start.trans(1, -10, 8),
                              start.trans(7, -10, 31)):
            self.parent.parent.setblock(p, wall)
        for p in iterate_cube(start.trans(15, -10, 8),
                              start.trans(22, -10, 31)):
            self.parent.parent.setblock(p, wall)

        # tall ceiling
        for p in iterate_cube(start.trans(8, -15, 1),
                              start.trans(15, -15, 38)):
            if (p.z % 7 != 0):
                self.parent.parent.setblock(p, wall)
        # and curtains
        for p in iterate_cube(start.trans(8, -10, 1),
                              start.trans(8, -15, 38)):
            self.parent.parent.setblock(p, wall)
            self.parent.parent.setblock(p.trans(7, 0, 0), wall)

        # floors
        for p in iterate_cube(start.trans(8, 0, 1),
                              start.trans(15, 0, 38)):
            self.parent.parent.setblock(p, floor)
        for p in iterate_cube(start.trans(1, 0, 8),
                              start.trans(7, 0, 31)):
            self.parent.parent.setblock(p, floor)
            self.parent.parent.setblock(p.trans(14, 0, 0), floor)

        # interior   bring it in from 1,0,8  21,0,31
        for p in iterate_cube(start.trans(3, 0, 12),
                              start.trans(19, 0, 29)):
            if(p.x == start.x + 11 or p.x == start.x + 12):
                # carpet would probably have deteriorated on a top floor
                continue
            elif p.z % 2 == 0:
                # pew
                self.parent.parent.setblock(p.up(1), stair, S)

        # raised altar
        for p in iterate_cube(start.trans(8, -1, 2),
                              start.trans(15, -1, 7)):
            self.parent.parent.setblock(p, wall)
        for p in iterate_cube(start.trans(7, -1, 8),
                              start.trans(16, -1, 8)):
            self.parent.parent.setblock(p, stair, N)

        mats = [
            materials.get('minecraft:air'),       # 0
            buttress,            # 1
            doubleSlab,          # 2
            materials.get('minecraft:iron_bars'),  # 3
            singleSlab           # 4
        ]
        template = [
            [[0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 2, 2, 2, 2, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0],
             [3, 3, 3, 0, 0, 3, 3, 3]],
            [[0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 4, 0, 0, 4, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0],
             [0, 0, 0, 0, 0, 0, 0, 0]],
            [[4, 0, 0, 0, 0, 0, 0, 4],
             [1, 0, 0, 0, 0, 0, 0, 1],
             [1, 0, 0, 0, 0, 0, 0, 1],
             [4, 0, 0, 0, 0, 0, 0, 4],
             [1, 0, 0, 0, 0, 0, 0, 1],
             [0, 0, 0, 0, 0, 0, 0, 0]]
        ]

        o = start.trans(8, -2, 2)
        for y in range(3):
            for x in range(8):
                for z in range(6):
                    p = o.trans(x, -y, z)
                    self.parent.parent.setblock(p, mats[template[y][z][x]])

        # Supply chest
        loc = start.trans(8 + 3, -2, 2 + 2)
        # A double chest facing north (left half to the west)
        self.parent.parent.setblock(loc, materials.get('minecraft:chest'),
                                    {'facing': NORTH, 'type': 'left'})
        self.parent.parent.setblock(loc.trans(1, 0, 0), materials.get('minecraft:chest'),
                                    {'facing': NORTH, 'type': 'right'})
        self.parent.parent.addchest(loc, 0)

        # Exit Portal
        self.parent.parent.dinfo['portal_exit'] = loc.s(10)

        # Random chance of a villager priest running around in here.
        if random.random() < .25:
            self.parent.parent.addentity(
                get_entity_mob_tags('villager', Pos=loc.n(1), Profession='cleric')
            )

        self.parent.parent.addentity(
            get_entity_other_tags('painting',
                                  Pos=loc.n(3).up(3),
                                  Facing='S',
                                  Variant='wither')
        )

        # windows
        locs = [Vec(1, -3, 12),
                Vec(22, -3, 12),
                Vec(1, -3, 20),
                Vec(22, -3, 20),
                Vec(1, -3, 28),
                Vec(22, -3, 28)]
        for loc in locs:
            self.parent.parent.delblock(start.trans(loc.x, loc.y - 5, loc.z))
            for p in iterate_cube(start.trans(loc.x, loc.y, loc.z),
                                  start.trans(loc.x, loc.y - 4, loc.z)):
                self.parent.parent.delblock(p.trans(0, 0, -1))
                self.parent.parent.delblock(p)
                self.parent.parent.delblock(p.trans(0, 0, 1))

        # door
        self.parent.parent.delblock(start.trans(11, -11, 38))
        self.parent.parent.delblock(start.trans(12, -11, 38))
        for p in iterate_cube(start.trans(10, -1, 38),
                              start.trans(13, -10, 38)):
            self.parent.parent.delblock(p)

        # inner doorways
        locs = [Vec(5, -1, 7),
                Vec(2 + 16, -1, 7),
                Vec(7, -1, 32 + 2),
                Vec(16, -1, 32 + 2)]
        for loc in locs:
            self.parent.parent.setblock(start.trans(loc.x, loc.y, loc.z),
                                        materials.get('minecraft:air'))
            self.parent.parent.setblock(start.trans(loc.x, loc.y - 1, loc.z),
                                        materials.get('minecraft:air'))

        # extend the stair up
        estart = self.parent.loc.up(self.parent.parent.room_height - 3)
        for p in iterate_cube(estart.trans(6, 0, 6), estart.trans(9, -6, 9)):
            self.parent.parent.setblock(p, materials.get('minecraft:air'))
        mat = materials.get('minecraft:smooth_stone_slab')
        for p in iterate_spiral(
                Vec(estart.x + 6, estart.y, estart.z + 6),
                Vec(estart.x + 6 + 4, estart.y, estart.z + 6 + 4),
                10
                ):
            self.parent.parent.setblock(
                Vec(p.x, p.y // 2, p.z), mat,
                blockprops.slab('top' if (p.y & 1) == 0 else 'bottom'))
        for p in iterate_four_walls(estart.trans(5, 0, 5),
                                    estart.trans(10, 0, 10),
                                    3):
            self.parent.parent.setblock(p, wall)


class Barrow(Blank):
    """A grassy burial mound, 2x2 chunks, ringed by standing stones.

    A vine-hung shaft leads into the hollow mound, lined with stone-brick
    burial niches holding name signs and armour-stand corpses in leather
    armour. A supply chest sits on top. Sandstone, terracotta, or snow and
    quartz in desert, badlands and snowy biomes."""
    _name = 'barrow'
    _earth = materials.get('minecraft:dirt')
    _grass = materials.get('minecraft:grass_block')
    _floor = materials.meta_mossycobble
    _stones = materials.get('minecraft:chiseled_stone_bricks')
    _tallgrass = materials.get('minecraft:short_grass')

    _dnamesB = (
        ('{A}Cairn', 1),
        ('{{owners}} Cairn', 1),
        ('Cairn of {{owner}}', 1),
        ('{A}Barrow', 1),
        ('{{owners}} Barrow', 2),
        ('Barrow of {{owner}}', 2),
        ('{A}Kurgan', 1),
        ('{{owners}} Kurgan', 1),
        ('Kurgan of {{owner}}', 1),
        ('{A}Henge', 1),
        ('{A}Menhir', 1),
        ('{A}Stones', 1),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1),
        ('{A}Tumulus', 1),
        ('{{owners}} Tumulus', 2),
        ('Tumulus of {{owner}}', 2),
    )

    def setData(self):
        # Desert
        if self.parent.parent.biome in _desert_biomes:
            self._earth = materials.get('minecraft:sandstone')
            self._grass = materials.get('minecraft:cut_sandstone')
            self._stones = materials.get('minecraft:chiseled_sandstone')
            self._tallgrass = materials.get('minecraft:air')
        # Mesas
        elif self.parent.parent.biome in _mesa_biomes:
            self._earth = materials.get('minecraft:red_sand')
            self._grass = materials.get('minecraft:terracotta')
            self._stones = materials.get('minecraft:brown_terracotta')
            self._tallgrass = materials.get('minecraft:air')
        # Ice spikes
        elif self.parent.parent.biome in _ice_biomes:
            self._earth = materials.get('minecraft:snow_block')
            self._grass = materials.get('minecraft:snow_block')
            self._stones = materials.get('minecraft:chiseled_quartz_block')
            self._tallgrass = materials.get('minecraft:packed_ice')
        # Swamps, rivers, and jungles
        elif self.parent.parent.biome in _swamp_jungle_biomes:
            self._earth = materials.get('minecraft:dirt')
            self._grass = materials.get('minecraft:grass_block')
            self._stones = materials.get('minecraft:chiseled_stone_bricks')
            self._tallgrass = materials.get('minecraft:short_grass')

        # The Dolmen will be 2x2 chunks.
        # Figure out if we have to move West or North to fit.
        xsize = self.parent.parent.xsize
        zsize = self.parent.parent.zsize
        self.spos = copy(self.pos)
        while self.spos.x > xsize - 2:
            self.spos.x -= 1
        while self.spos.z > zsize - 2:
            self.spos.z -= 1
        # Now go through and override the ruins on any chunks we cover
        # to be blank.
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 1, 0, self.spos.z + 1)):
            if p == self.pos:
                continue
            blank = new('blank', self.parent.parent.rooms[p])
            self.parent.parent.rooms[p].ruins = [blank]
        # Find the high/low points in this region
        self.low = 1024
        self.high = 0
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 1, 0, self.spos.z + 1)):
            cx = (self.parent.parent.position.x >> 4) + p.x
            cz = (self.parent.parent.position.z >> 4) + p.z
            (a, b) = findChunkDepths(Vec(cx, 0, cz),
                                     self.parent.parent.world)
            self.low = min(self.low, a)
            self.high = max(self.high, b)
        self.depth = self.low
        self.depth = max(self.depth, self.parent.parent.position.y)
        self.vtrans = self.depth - self.parent.parent.position.y
        self.loc = Vec(self.spos.x * self.parent.parent.room_size,
                       -self.vtrans,
                       self.spos.z * self.parent.parent.room_size)

    def render(self):
        sb = self.parent.parent.setblock
        c1 = self.loc
        c3 = self.loc + Vec(self.parent.parent.room_size * 2 - 1,
                            0,
                            self.parent.parent.room_size * 2 - 1)

        # Mound
        height = max(self.high - self.low + 2, 6)
        for z in range(32):
            for x in range(32):
                x1 = (x - 16) / 16.0
                z1 = (z - 16) / 16.0
                if math.sqrt(x1 * x1 + z1 * z1) > 1:
                    continue
                y = math.sqrt(abs(1.0 - x1 * x1 - z1 * z1))
                for yy in range(int(y * height)):
                    sb(c1 + Vec(x, -yy, z), self._earth)
                sb(c1 + Vec(x, 0, z), self._floor)
                sb(c1 + Vec(x, -y * height, z), self._grass)

        # Standing stones
        for p in iterate_ellipse(c1 + Vec(8, 0, 8), c3 - Vec(8, 0, 8)):
            if (random.randint(0, 100) < 80):
                continue
            for y in range(1, int(height) + 4):
                sb(p.up(y), self._stones)

        # Hollow it out.
        air = []
        blocks = self.parent.parent.blocks
        for x in range(32):
            for z in range(32):
                for y in range(1, 5):
                    p = c1 + Vec(x, -y, z)
                    if (
                        p in blocks and
                        x != 16 and
                        z != 16 and
                        p.up(1) in blocks and
                        p.n(1) in blocks and
                        p.s(1) in blocks and
                        p.w(1) in blocks and
                        p.e(1) in blocks
                    ):
                        air.append(p)
        for p in air:
            sb(p, materials.get('minecraft:air'))

        # A way in.
        for x in range(15, 18):
            for z in range(15, 18):
                for y in range(1, int(height) + 1):
                    p = c1 + Vec(x, -y, z)
                    sb(p, materials.get('minecraft:air'))
        for x in range(15, 18):
            for z in range(15, 18):
                for y in range(1, int(height) + 1):
                    p = c1 + Vec(x, -y, z)
                    self.parent.parent.vines(p, grow=True)

        # More vines
        for x in range(32):
            for z in range(32):
                for y in range(int(height), int(height) + 4):
                    if (random.randint(0, 100) < 30):
                        p = c1 + Vec(x, -y, z)
                        self.parent.parent.vines(p, grow=True)

        # Coffins
        def ssb(p, m, props):
            if (
                p in blocks and
                (
                    blocks[p].material == self._earth or
                    blocks[p].material == materials.get('minecraft:air')
                )
            ):
                sb(p, m, props)

        def addnameplate(p, name):
            if (
                p in blocks and
                blocks[p].material == materials.get('minecraft:oak_wall_sign')
            ):
                self.parent.parent.addsign(p,
                                           '',
                                           name,
                                           '',
                                           '')

        # Random wood slab types
        woodslabs = (materials.get('minecraft:oak_slab'),
                     materials.get('minecraft:spruce_slab'),
                     materials.get('minecraft:birch_slab'),
                     materials.get('minecraft:jungle_slab'))
        matsE = {
            'W': (woodslabs[random.randint(2, 3)], None),
            '-': (materials.get('minecraft:stone_brick_slab'), blockprops.slab('top')),
            '_': (materials.get('minecraft:stone_brick_slab'), None),
            '1': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(EAST, True)),
            '2': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(WEST, True)),
            '3': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(WEST)),
            '4': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(EAST)),
            '#': (materials.meta_mossystonebrick, None),
            '*': (materials.get('minecraft:air'), None),
        }
        matsW = {
            'W': (woodslabs[random.randint(0, 3)], None),
            '-': (materials.get('minecraft:stone_brick_slab'), blockprops.slab('top')),
            '_': (materials.get('minecraft:stone_brick_slab'), None),
            '1': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(WEST, True)),
            '2': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(EAST, True)),
            '3': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(EAST)),
            '4': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(WEST)),
            '#': (materials.meta_mossystonebrick, None),
            '*': (materials.get('minecraft:air'), None),
        }
        matsN = {
            'W': (woodslabs[random.randint(0, 3)], None),
            '-': (materials.get('minecraft:stone_brick_slab'), blockprops.slab('top')),
            '_': (materials.get('minecraft:stone_brick_slab'), None),
            '1': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(SOUTH, True)),
            '2': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(NORTH, True)),
            '3': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(NORTH)),
            '4': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(SOUTH)),
            '#': (materials.meta_mossystonebrick, None),
            '*': (materials.get('minecraft:air'), None),
        }
        matsS = {
            'W': (woodslabs[random.randint(0, 3)], None),
            '-': (materials.get('minecraft:stone_brick_slab'), blockprops.slab('top')),
            '_': (materials.get('minecraft:stone_brick_slab'), None),
            '1': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(NORTH, True)),
            '2': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(SOUTH, True)),
            '3': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(SOUTH)),
            '4': (materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(NORTH)),
            '#': (materials.meta_mossystonebrick, None),
            '*': (materials.get('minecraft:air'), None),
        }
        mid = (('2', '*', '*', '*', '1', '#'),
               ('3', 'W', 'W', 'W', '4', '#'))
        out = (('2', '-', '*', '-', '1', '#'),
               ('3', '_', '*', '_', '4', '#'))

        def placeCorpse(pos, rot, invisible=0):
            '''Arrange a couple of Armor Stands to look like a corpse.
            pos = position. About where the chest should be
            rot = rotation of the corpse.
                s = Head facing South
                w = Head facing West
                n = head facign North
                e = head facing East'''

            # Some offsets
            # South
            if rot == 's':
                off1 = (0.5, 0.0, 1.0)
                off2 = (0.5, -0.75, -0.5)
                r = 180
            # East
            elif rot == 'e':
                off1 = (1.0, 0.0, 0.5)
                off2 = (-0.5, -0.75, 0.5)
                r = 90
            # North
            elif rot == 'n':
                off1 = (0.5, 0.0, 0.0)
                off2 = (0.5, -0.75, 1.5)
                r = 0
            # West
            elif rot == 'w':
                off1 = (0.0, 0.0, 0.5)
                off2 = (1.5, -0.75, 0.5)
                r = 270
            else:
                return

            # generate some armor and stuff. Some parts might be missing.
            head = None
            chest = None
            legs = None
            if random.random() < .85:
                head = items.byName(
                    random.choice((
                        "minecraft:leather_helmet",
                        "minecraft:skeleton_skull",
                    ))
                )
            if random.random() < .85:
                chest = items.byName('minecraft:leather_chestplate')
            if random.random() < .85:
                legs = items.byName('minecraft:leather_leggings')

            # The first armor stand covers the head, chest and arms.
            pose = mctags.Compound()
            for part, angles in (('Body', (-90, 0, 0)),
                                 ('Head', (-90, 0, 0)),
                                 ('LeftArm', (-100, 0, 0)),
                                 ('RightArm', (-100, 0, 0))):
                pose[part] = mctags.List([mctags.Float(a) for a in angles],
                                         subtype=mctags.Float)

            tags = get_entity_other_tags("armor_stand",
                                         ShowArms=1,
                                         NoGravity=1,
                                         Invisible=invisible,
                                         Pose=pose,
                                         DisabledSlots=2039583,
                                         NoBasePlate=1,
                                         Rotation=Vec(0, r, 0),
                                         Pos=(pos.x+off1[0],
                                              pos.y+off1[1],
                                              pos.z+off1[2]))
            mctags.set_equipment(tags, {
                'chest': mctags.item(chest.id) if chest is not None else None,
                'head': mctags.item(head.id) if head is not None else None,
            })
            self.parent.parent.addentity(tags)

            # The second covers the legs
            pose = mctags.Compound()
            for part in ('LeftLeg', 'RightLeg'):
                pose[part] = mctags.List([mctags.Float(a) for a in (-90, 0, 0)],
                                         subtype=mctags.Float)

            tags = get_entity_other_tags("armor_stand",
                                         NoGravity=1,
                                         Invisible=1,
                                         Pose=pose,
                                         DisabledSlots=2039583,
                                         NoBasePlate=1,
                                         Rotation=Vec(0, r+180, 0),
                                         Pos=(pos.x+off2[0],
                                              pos.y+off2[1],
                                              pos.z+off2[2]))
            if legs is not None:
                mctags.set_equipment(tags, {'legs': mctags.item(legs.id)})
            self.parent.parent.addentity(tags)

        # Build the tombs.
        for x in range(3, 16):
            # The stone parts
            for y in range(4):
                p = c1 + Vec(16, -4, 16) + Vec(x, y, 0)
                ssb(p,
                    matsE[mid[y % 2][(x - 3) % 6]][0],
                    matsE[mid[y % 2][(x - 3) % 6]][1])
                ssb(p.n(1),
                    matsE[out[y % 2][(x - 3) % 6]][0],
                    matsE[out[y % 2][(x - 3) % 6]][1])
                ssb(p.s(1),
                    matsE[out[y % 2][(x - 3) % 6]][0],
                    matsE[out[y % 2][(x - 3) % 6]][1])

                p = c1 + Vec(16, -4, 16) + Vec(-x, y, 0)
                ssb(p,
                    matsW[mid[y % 2][(x - 3) % 6]][0],
                    matsW[mid[y % 2][(x - 3) % 6]][1])
                ssb(p.n(1),
                    matsW[out[y % 2][(x - 3) % 6]][0],
                    matsW[out[y % 2][(x - 3) % 6]][1])
                ssb(p.s(1),
                    matsW[out[y % 2][(x - 3) % 6]][0],
                    matsW[out[y % 2][(x - 3) % 6]][1])

                p = c1 + Vec(16, -4, 16) + Vec(0, y, x)
                ssb(p,
                    matsN[mid[y % 2][(x - 3) % 6]][0],
                    matsN[mid[y % 2][(x - 3) % 6]][1])
                ssb(p.e(1),
                    matsN[out[y % 2][(x - 3) % 6]][0],
                    matsN[out[y % 2][(x - 3) % 6]][1])
                ssb(p.w(1),
                    matsN[out[y % 2][(x - 3) % 6]][0],
                    matsN[out[y % 2][(x - 3) % 6]][1])

                p = c1 + Vec(16, -4, 16) + Vec(0, y, -x)
                ssb(p,
                    matsS[mid[y % 2][(x - 3) % 6]][0],
                    matsS[mid[y % 2][(x - 3) % 6]][1])
                ssb(p.e(1),
                    matsS[out[y % 2][(x - 3) % 6]][0],
                    matsS[out[y % 2][(x - 3) % 6]][1])
                ssb(p.w(1),
                    matsS[out[y % 2][(x - 3) % 6]][0],
                    matsS[out[y % 2][(x - 3) % 6]][1])

                # Name plates
                if (
                    (x + 1) % 6 == 0 and
                    y % 2 == 1
                ):
                    p = c1 + Vec(16, -4, 16) + Vec(x, y, 0)
                    name = self.parent.parent.namegen.genname()
                    ssb(p.n(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(NORTH))
                    ssb(p.n(2), materials.get('minecraft:oak_wall_sign'), {'facing': NORTH})
                    addnameplate(p.n(2), name)
                    ssb(p.s(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(SOUTH))
                    ssb(p.s(2), materials.get('minecraft:oak_wall_sign'), {'facing': SOUTH})
                    addnameplate(p.s(2), name)

                    p = c1 + Vec(16, -4, 16) + Vec(-x, y, 0)
                    name = self.parent.parent.namegen.genname()
                    ssb(p.n(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(NORTH))
                    ssb(p.n(2), materials.get('minecraft:oak_wall_sign'), {'facing': NORTH})
                    addnameplate(p.n(2), name)
                    ssb(p.s(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(SOUTH))
                    ssb(p.s(2), materials.get('minecraft:oak_wall_sign'), {'facing': SOUTH})
                    addnameplate(p.s(2), name)

                    p = c1 + Vec(16, -4, 16) + Vec(0, y, x)
                    name = self.parent.parent.namegen.genname()
                    ssb(p.e(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(EAST))
                    ssb(p.e(2), materials.get('minecraft:oak_wall_sign'), {'facing': EAST})
                    addnameplate(p.e(2), name)
                    ssb(p.w(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(WEST))
                    ssb(p.w(2), materials.get('minecraft:oak_wall_sign'), {'facing': WEST})
                    addnameplate(p.w(2), name)

                    p = c1 + Vec(16, -4, 16) + Vec(0, y, -x)
                    name = self.parent.parent.namegen.genname()
                    ssb(p.e(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(EAST))
                    ssb(p.e(2), materials.get('minecraft:oak_wall_sign'), {'facing': EAST})
                    addnameplate(p.e(2), name)
                    ssb(p.w(1), materials.get('minecraft:stone_brick_stairs[facing=east]'), stairs(WEST))
                    ssb(p.w(2), materials.get('minecraft:oak_wall_sign'), {'facing': WEST})
                    addnameplate(p.w(2), name)

                # Corpses
                if (
                    (x + 1) % 6 == 0 and
                    y == 1
                ):
                    # East
                    placeCorpse(c1 + Vec(16, -1.5, 16) + Vec(x, y, 0),
                                'e')
                    placeCorpse(c1 + Vec(16, -3.5, 16) + Vec(x, y, 0),
                                'e', invisible=1)
                    # West
                    placeCorpse(c1 + Vec(16, -1.5, 16) + Vec(-x, y, 0),
                                'w')
                    placeCorpse(c1 + Vec(16, -3.5, 16) + Vec(-x, y, 0),
                                'w', invisible=1)
                    # North
                    placeCorpse(c1 + Vec(16, -1.5, 16) + Vec(0, y, -x),
                                'n')
                    placeCorpse(c1 + Vec(16, -3.5, 16) + Vec(0, y, -x),
                                'n', invisible=1)
                    # South
                    placeCorpse(c1 + Vec(16, -1.5, 16) + Vec(0, y, x),
                                's')
                    placeCorpse(c1 + Vec(16, -3.5, 16) + Vec(0, y, x),
                                's', invisible=1)

        # Grass
        for x in range(32):
            for z in range(32):
                for y in range(1, int(height) + 1):
                    if (random.randint(0, 100) < 80):
                        continue
                    p = c1 + Vec(x, -y, z)
                    if (
                        p not in blocks and
                        p.down(1) in blocks and
                        blocks[p.down(1)].material == self._grass
                    ):
                        sb(p, self._tallgrass, soft=True)

        # Stairwell height
        self.parent.parent.entrance.height = abs(-c1.y - 2) + 5

        # Supply chest
        loc = c1 + Vec(14, -int(height), 14)
        sb(loc, materials.get('minecraft:chest'), {'facing': NORTH})
        self.parent.parent.addchest(loc, 0)

        # Exit Portal
        self.parent.parent.dinfo['portal_exit'] = c1 + Vec(16, -1, 16)


class Oasis(Blank):
    """A desert oasis, 3x3 chunks: an irregular pond ringed by grassy banks.

    Sugar cane, ferns and dead bushes grow at the water's edge, palm trees
    (some with a parrot) stand further back, and a small terracotta
    pavilion covers the stairwell. A supply chest is left on the bank."""
    _name = 'oasis'
    _dnamesB = (
        ('Oasis', 1),
        ('{A}Oasis', 5),
    )

    def setData(self):
        # The Oasis will be 3x3 chunks.
        # Figure out if we have to move West or North to fit.
        xsize = self.parent.parent.xsize
        zsize = self.parent.parent.zsize
        self.spos = copy(self.pos)
        while self.spos.x > xsize - 3:
            self.spos.x -= 1
        while self.spos.z > zsize - 3:
            self.spos.z -= 1
        # Now go through and override the ruins on any chunks we cover
        # to be blank.
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 2, 0, self.spos.z + 2)):
            if p == self.pos:
                continue
            blank = new('blank', self.parent.parent.rooms[p])
            self.parent.parent.rooms[p].ruins = [blank]
        # Find the high/low points in this region
        self.low = 1024
        self.high = 0
        for p in iterate_cube(Vec(self.spos.x, 0, self.spos.z),
                              Vec(self.spos.x + 1, 0, self.spos.z + 1)):
            cx = (self.parent.parent.position.x >> 4) + p.x
            cz = (self.parent.parent.position.z >> 4) + p.z
            (a, b) = findChunkDepths(Vec(cx, 0, cz),
                                     self.parent.parent.world)
            self.low = min(self.low, a)
            self.high = max(self.high, b)
        self.depth = self.low + 1
        self.depth = max(self.depth, self.parent.parent.position.y)
        self.vtrans = self.depth - self.parent.parent.position.y
        self.loc = Vec(self.spos.x * self.parent.parent.room_size,
                       -self.vtrans,
                       self.spos.z * self.parent.parent.room_size)

    def render(self):
        sb = self.parent.parent.setblock
        c1 = self.loc

        # Cave shape for the water
        pond = cave_factory.new(32, 32)
        pond.resize_map(48, 48)
        # Add the area of the stairwell as an exit.
        x1 = (self.pos.x - self.spos.x) * 16 + 5
        y1 = (self.pos.z - self.spos.z) * 16 + 5
        stairwell = []
        for p in range(y1, y1 + 6):
            pond.add_exit((p, x1), (p, x1 + 5))
            for x in range(6):
                stairwell.append(c1 + Vec(x1 + x, 0, p))
        pond.gen_map(mode=random.choice(('default', 'room')))

        # The water
        for p in pond.iterate_map(cave_factory.FLOOR):
            q = c1 + Vec(p[0], 0, p[1])
            sb(q.down(1), materials.get('minecraft:sandstone'))
            sb(q, materials.get('minecraft:water'))

        # A couple of passes with grass.
        # First band is where reeds might grow.
        reeds = []
        for p in pond.iterate_walls():
            q = c1 + Vec(p[0], 0, p[1])
            reeds.append(q)
            sb(q, materials.get('minecraft:grass_block'))
        # Second pass is where palms may grow.
        pond.reduce_map()
        palms = []
        for p in pond.iterate_walls():
            q = c1 + Vec(p[0], 0, p[1])
            palms.append(q)
            sb(q, materials.get('minecraft:grass_block'))
        pond.reduce_map()

        # Now progressively clear out space above.
        # Now add air.
        for h in range(1, self.high - self.low + 10):
            for p in pond.iterate_map(cave_factory.FLOOR):
                q = c1 + Vec(p[0], -h, p[1])
                sb(q, materials.get('minecraft:air'))
            pond.reduce_map()

        # Reeds
        notchest = []
        for p in reeds:
            if p in stairwell:
                continue
            if random.randint(1, 100) <= 10:
                notchest.append(p)
                sb(p.up(1), materials.get('minecraft:sugar_cane'))
                sb(p.up(2), materials.get('minecraft:sugar_cane'))
                sb(p.up(3), materials.get('minecraft:sugar_cane'))
            elif random.randint(1, 100) <= 50:
                sb(p.up(1), (materials.get('minecraft:dead_bush'),
                             materials.get('minecraft:short_grass'),
                             materials.get('minecraft:fern'))[random.randint(0, 2)])

        # Palms
        for p in palms:
            # Reeds override
            if p in stairwell or p in reeds:
                continue
            # 10% change of a palm tree
            if random.randint(1, 100) <= 10:
                notchest.append(p)
                h = random.randint(4, 8)
                # Fronds
                sb(p.up(h + 1), materials.get('minecraft:jungle_leaves'))
                sb(p.up(h).n(1), materials.get('minecraft:jungle_leaves'))
                sb(p.up(h).s(1), materials.get('minecraft:jungle_leaves'))
                sb(p.up(h).e(1), materials.get('minecraft:jungle_leaves'))
                sb(p.up(h).w(1), materials.get('minecraft:jungle_leaves'))
                # 50% of trees have long leaves
                if random.randint(1, 100) <= 50:
                    sb(p.up(h).n(2), materials.get('minecraft:jungle_leaves'))
                    sb(p.up(h).s(2), materials.get('minecraft:jungle_leaves'))
                    sb(p.up(h).e(2), materials.get('minecraft:jungle_leaves'))
                    sb(p.up(h).w(2), materials.get('minecraft:jungle_leaves'))
                # Trunk
                for q in iterate_cube(p.up(1), p.up(h)):
                    sb(q, materials.get('minecraft:jungle_log'))
                # 50% chance of a parrot in this tree (random color)
                if random.randint(1, 100) <= 50:
                    parrot = get_entity_mob_tags(eid='parrot', Pos=p.up(h+1))
                    self.parent.parent.addentity(parrot)
            # No tree or reed has a 60% chance of being grass/fern/shrub
            elif random.randint(1, 100) <= 60:
                sb(p.up(1), (materials.get('minecraft:dead_bush'),
                             materials.get('minecraft:short_grass'),
                             materials.get('minecraft:fern'))[random.randint(0, 2)])

        # Draw a little cistern around the stairwell.
        mats = [
            materials.get('minecraft:terracotta'),
            materials.get('minecraft:white_terracotta'),
            materials.get('minecraft:orange_terracotta'),
            materials.get('minecraft:yellow_terracotta'),
            materials.get('minecraft:light_gray_terracotta'),
        ]
        random.shuffle(mats)
        st = c1 + Vec((self.pos.x - self.spos.x) * 16 + 5,
                      -1,
                      (self.pos.z - self.spos.z) * 16 + 5)
        for p in iterate_cube(st, st.up(4)):
            sb(p, mats[0])
            sb(p.trans(5, 0, 0), mats[0])
            sb(p.trans(0, 0, 5), mats[0])
            sb(p.trans(5, 0, 5), mats[0])
        sb(st.trans(1, -3, 0), mats[0])
        sb(st.trans(4, -3, 0), mats[0])
        sb(st.trans(1, -3, 5), mats[0])
        sb(st.trans(4, -3, 5), mats[0])
        sb(st.trans(0, -3, 1), mats[0])
        sb(st.trans(0, -3, 4), mats[0])
        sb(st.trans(5, -3, 1), mats[0])
        sb(st.trans(5, -3, 4), mats[0])
        for p in iterate_cube(st.trans(1, -4, 0), st.trans(4, -4, 0)):
            sb(p, mats[1])
            sb(p.s(5), mats[1])
        for p in iterate_cube(st.trans(0, -4, 1), st.trans(0, -4, 4)):
            sb(p, mats[1])
            sb(p.e(5), mats[1])
        for p in iterate_four_walls(st.trans(1, -5, 1), st.trans(4, -5, 4), 0):
            sb(p, mats[2])
        for p in iterate_four_walls(st.trans(2, -6, 2), st.trans(3, -6, 3), 0):
            sb(p, mats[3])

        # Stairwell height
        self.parent.parent.entrance.height = abs(-c1.y - 2) + 5

        # Supply chest
        loc = random.choice(list((set(reeds) & set(palms)) - set(notchest)))
        sb(loc.up(1), materials.get('minecraft:chest'), {'facing': NORTH})
        self.parent.parent.addchest(loc.up(1), 0)

        # Exit Portal
        self.parent.parent.dinfo['portal_exit'] = c1 + Vec(24, -3, 24)


# Other ruins

class CircularTower(Blank):
    """The broken shell of a round stone tower, 7 to 15 blocks across.

    A hollow ring of wall about 9 blocks high at a random spot in the
    chunk, crumbled from the top. Mossy stone brick, or sandstone,
    terracotta, packed ice or mossy cobblestone in desert, badlands, snowy
    and swamp/jungle biomes."""
    _name = 'circulartower'

    def setData(self):
        self.wallsf = iterate_tube

    def render(self):
        # Use sandstone for deserts
        if self.parent.parent.biome in _desert_biomes:
            mat = materials.meta_decoratedsandstone
        # Mesas
        elif self.parent.parent.biome in _mesa_biomes:
            mat = materials.get('minecraft:terracotta')
        # Ice Spikes
        elif self.parent.parent.biome in _ice_biomes:
            mat = materials.get('minecraft:packed_ice')
        # Use cobblestone for jungle and swamp
        elif self.parent.parent.biome in _swamp_jungle_biomes:
            mat = materials.meta_mossycobble
        # Otherwise use stone brick
        else:
            mat = materials.meta_mossystonebrick

        c1 = self.loc
        c3 = c1 + Vec(self.parent.parent.room_size - 2,
                      0,
                      self.parent.parent.room_size - 2)
        # Jitter!
        scale = random.randint(0, 8)
        x_jitter = random.randint(0, scale)
        z_jitter = random.randint(0, scale)
        c1 += Vec(scale - x_jitter, 0, scale - z_jitter)
        c3 += Vec(-x_jitter, 0, -z_jitter)

        height = int(self.parent.parent.room_height * 1.5)
        for p in self.wallsf(c1, c3, height):
            self.parent.parent.setblock(p, mat, hide=True)
        ruinBlocks(c1.up(1), c3.up(1), height, self.parent.parent)


class SquareTower(CircularTower):
    """Like CircularTower, but with square walls."""
    _name = 'squaretower'

    def setData(self):
        self.wallsf = iterate_four_walls


class Arches(Blank):
    """Four stone archways in a 2x2 grid, filling one chunk.

    Columns about 12 blocks tall carry stepped arches topped with slabs,
    and about half the arches are crumbled. Mossy stone brick, or
    sandstone, packed ice or terracotta in desert, snowy and badlands
    biomes."""
    _name = 'arches'

    def render(self):
        height = self.parent.parent.room_height * 2
        sb = self.parent.parent.setblock
        # Sandstone in deserts
        if self.parent.parent.biome in _desert_biomes:
            mat = materials.meta_decoratedsandstone
            stair = materials.get('minecraft:sandstone_stairs[facing=east]')
            slab1 = materials.get('minecraft:sandstone_slab')
            slab2 = materials.get('minecraft:sandstone_slab')
        # Ice Spikes
        elif self.parent.parent.biome in _ice_biomes:
            mat = materials.get('minecraft:packed_ice')
            stair = materials.get('minecraft:ice')
            slab1 = materials.get('minecraft:quartz_slab')
            slab2 = materials.get('minecraft:quartz_slab')
        # Mesas
        elif self.parent.parent.biome in _mesa_biomes:
            mat = materials.get('minecraft:terracotta')
            stair = materials.get('minecraft:oak_stairs[facing=east]')
            slab1 = materials.get('minecraft:terracotta')
            slab2 = materials.get('minecraft:terracotta')
        # Swamps and jungles are cobblestone
        elif self.parent.parent.biome in _desert_biomes:
            mat = materials.meta_mossycobble
            stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
            slab1 = materials.get('minecraft:cobblestone_slab')
            slab2 = materials.get('minecraft:smooth_stone_slab')
        else:
            mat = materials.meta_mossystonebrick
            stair = materials.get('minecraft:stone_brick_stairs[facing=east]')
            slab1 = materials.get('minecraft:stone_brick_slab')
            slab2 = materials.get('minecraft:cobblestone_slab')

        # Upside-down stairs. (In ice biomes 'stair' is plain ice, which
        # takes no stair properties.)
        def ustair(facing):
            if stair.block.endswith('_stairs'):
                return stairs(facing, True)
            return None

        for xo in range(2):
            for zo in range(2):
                c1 = self.loc + Vec(8 * xo, 0, 8 * zo)
                c3 = c1 + Vec(7, 0, 7)
                # columns
                for p in iterate_cube(c1, c1.trans(0, -height, 0)):
                    sb(p, mat, hide=True)
                    sb(p.trans(7, 0, 0), mat, hide=True)
                    sb(p.trans(7, 0, 7), mat, hide=True)
                    sb(p.trans(0, 0, 7), mat, hide=True)
                # First level
                p = c1.trans(0, -height + 2, 0)
                sb(p.trans(1, 0, 0), stair, ustair(WEST))
                sb(p.trans(6, 0, 0), stair, ustair(EAST))
                sb(p.trans(0, 0, 1), stair, ustair(NORTH))
                sb(p.trans(7, 0, 1), stair, ustair(NORTH))
                sb(p.trans(0, 0, 6), stair, ustair(SOUTH))
                sb(p.trans(7, 0, 6), stair, ustair(SOUTH))
                sb(p.trans(1, 0, 7), stair, ustair(WEST))
                sb(p.trans(6, 0, 7), stair, ustair(EAST))
                # Second level
                p = p.trans(0, -1, 0)
                sb(p.trans(1, 0, 0), mat)
                sb(p.trans(6, 0, 0), mat)
                sb(p.trans(0, 0, 1), mat)
                sb(p.trans(7, 0, 1), mat)
                sb(p.trans(0, 0, 6), mat)
                sb(p.trans(7, 0, 6), mat)
                sb(p.trans(1, 0, 7), mat)
                sb(p.trans(6, 0, 7), mat)
                # ---
                sb(p.trans(2, 0, 0), stair, ustair(WEST))
                sb(p.trans(5, 0, 0), stair, ustair(EAST))
                sb(p.trans(0, 0, 2), stair, ustair(NORTH))
                sb(p.trans(7, 0, 2), stair, ustair(NORTH))
                sb(p.trans(0, 0, 5), stair, ustair(SOUTH))
                sb(p.trans(7, 0, 5), stair, ustair(SOUTH))
                sb(p.trans(2, 0, 7), stair, ustair(WEST))
                sb(p.trans(5, 0, 7), stair, ustair(EAST))
                # Top layer
                p = p.trans(0, -1, 0)
                for p in iterate_four_walls(p, p.trans(7, 0, 7), 0):
                    if (
                        cfg.ruin_ruins is False or
                        random.randint(1, 100) <= 50
                    ):
                        if (random.randint(1, 100) <= 25):
                            sb(p, slab1)
                        else:
                            sb(p, slab2)

                # Maybe ruin this section
                if (random.randint(1, 100) <= 50):
                    ruinBlocks(c1.up(1), c3.up(1), height, self.parent.parent)


class HouseFrame(Blank):
    """The stone shell of a small house: a floor, a gable end and a side wall.

    The floor is 8x8. The gable has two tall windows or one big arch, a
    lone post marks the far corner, and now and then a couple of flower
    pots are left behind. About half are crumbled further. Materials follow
    the biome as for CircularTower."""
    _name = 'houseframe'

    def render(self):
        # Use sandstone for deserts
        if self.parent.parent.biome in _desert_biomes:
            mat = materials.meta_decoratedsandstone
            stair = materials.get('minecraft:sandstone_stairs[facing=east]')
        # Ice Spikes
        elif self.parent.parent.biome in _ice_biomes:
            mat = materials.get('minecraft:packed_ice')
            stair = materials.get('minecraft:quartz_stairs[facing=east]')
        # Mesas
        elif self.parent.parent.biome in _mesa_biomes:
            mat = materials.get('minecraft:terracotta')
            stair = materials.get('minecraft:oak_stairs[facing=east]')
        # Use cobblestone for jungle and swamp
        elif self.parent.parent.biome in _swamp_jungle_biomes:
            mat = materials.meta_mossycobble
            stair = materials.get('minecraft:cobblestone_stairs[facing=east]')
        # Otherwise use stone brick
        else:
            mat = materials.meta_mossystonebrick
            stair = materials.get('minecraft:stone_brick_stairs[facing=east]')

        # what direction will the stairs face?
        E = EAST
        W = WEST

        # got the mats. now draw the base. start one higher so it's less buried
        start = self.loc.trans(3 + random.randint(0, 2),
                               -1,
                               3 + random.randint(0, 2))
        for p in iterate_cube(start, start.trans(7, 0, 7)):
            self.parent.parent.setblock(p, mat)

        # now draw the A frame
        start = start.trans(0, -1, 0)

        # will the head be in the south (7) or north (0)
        head = random.randint(0, 1) * 7

        for p in iterate_cube(start.trans(0, 0, head),
                              start.trans(6, -3, head)):
            self.parent.parent.setblock(p, mat)

        for p in iterate_cube(start.trans(1, -4, head),
                              start.trans(5, -4, head)):
            self.parent.parent.setblock(p, mat)
        self.parent.parent.setblock(start.trans(0, -4, head), stair, stairs(E))
        self.parent.parent.setblock(start.trans(6, -4, head), stair, stairs(W))

        for p in iterate_cube(start.trans(2, -5, head),
                              start.trans(4, -5, head)):
            self.parent.parent.setblock(p, mat)
        self.parent.parent.setblock(start.trans(1, -5, head), stair, stairs(E))
        self.parent.parent.setblock(start.trans(5, -5, head), stair, stairs(W))

        self.parent.parent.setblock(start.trans(2, -6, head), stair, stairs(E))
        self.parent.parent.setblock(start.trans(3, -6, head), mat)
        self.parent.parent.setblock(start.trans(4, -6, head), stair, stairs(W))

        # cut out the window(s)
        if(random.randint(0, 100) < 50):
            # two tall windows
            self.parent.parent.delblock(start.trans(2, -1, head))
            self.parent.parent.delblock(start.trans(4, -1, head))
            self.parent.parent.delblock(start.trans(2, -2, head))
            self.parent.parent.delblock(start.trans(4, -2, head))
            self.parent.parent.delblock(start.trans(2, -3, head))
            self.parent.parent.delblock(start.trans(4, -3, head))
        else:
            # one big arch
            for p in iterate_cube(start.trans(2, 0, head),
                                  start.trans(4, -2, head)):
                self.parent.parent.delblock(p)
            self.parent.parent.setblock(start.trans(2, -3, head), stair,
                                        stairs(W, True))
            self.parent.parent.delblock(start.trans(3, -3, head))
            self.parent.parent.setblock(start.trans(4, -3, head), stair,
                                        stairs(E, True))

        # then draw the long wall
        for p in iterate_cube(start, start.trans(0, 0, 7)):
            self.parent.parent.setblock(p, mat)
            self.parent.parent.setblock(p.up(1), mat)
            if(random.randint(0, 100) < 50):
                self.parent.parent.setblock(p.up(2), mat)

        # and the corner post opposite
        for p in iterate_cube(start.trans(7, 0, 7 - head),
                              start.trans(7, -3, 7 - head)):
            self.parent.parent.setblock(p, mat)

        # and maybe some ancient pottery
        if (random.randint(1, 100) < 10):
            self.parent.parent.setblock(start.trans(2 + random.randint(0, 3),
                                                    0,
                                                    2),
                                        materials.get('minecraft:flower_pot'), soft=True)
            self.parent.parent.setblock(start.trans(2 + random.randint(0, 3),
                                                    0,
                                                    3),
                                        materials.get('minecraft:flower_pot'), soft=True)

        # ruin it! (maybe)
        if (random.randint(1, 100) < 50):
            ruinBlocks(start, start.trans(7, 0, 7), 7, self.parent.parent)


class MazeEntrance(Blank):
    """A stone labyrinth around the entrance, usually 3x3 chunks.

    One chunk instead when the entrance is at the dungeon's edge. Walls
    rise towards an open courtyard in the middle holding the stairwell and
    a supply chest, with a way in on each side. Stone brick, or sandstone,
    ice or terracotta in desert, snowy and badlands biomes."""
    _name = 'mazeentrance'
    _biome = True
    _mats = {
        'stone': ((materials.get('minecraft:mossy_stone_bricks'), 7),
                  (materials.get('minecraft:cracked_stone_bricks'), 2),
                  (materials.get('minecraft:chiseled_stone_bricks'), 1)),
        'desert': ((materials.get('minecraft:sandstone'), 5),
                   (materials.get('minecraft:cut_sandstone'), 3),
                   (materials.get('minecraft:chiseled_sandstone'), 2)),
        'ice': ((materials.get('minecraft:packed_ice'), 8), (materials.get('minecraft:ice'), 2)),
        'mesa': ((materials.get('minecraft:terracotta'), 1), (materials.get('minecraft:terracotta'), 1))
    }
    _size = 1

    _dnamesB = (
        ('{{owners}} Labyrinth', 5),
        ('{A}Labyrinth', 5),
        ('Labyrinth to {{owner}}', 5),
        ('The {A}Labyrinth', 5),
        ('{A}Catacombs', 1),
        ('{A}Ruins', 1),
        ('{A}Temple', 1),
        ('{{owners}} Temple', 1),
        ('Temple to {{owner}}', 1),
        ('{A}Tomb', 1),
        ('{{owners}} Tomb', 1),
        ('Tomb of {{owner}}', 1)
    )

    def setData(self):
        # the maze will be 3x3 if the entrance isn't on the edge of the
        # dungeon chunks it will be 1x1 otherwise
        xsize = self.parent.parent.xsize
        zsize = self.parent.parent.zsize
        if (
            self.pos.x > 0 and
            self.pos.z > 0 and
            self.pos.x < xsize - 1 and
            self.pos.z < zsize - 1
        ):
            self._size = 3

        maze_pos = self.pos

        # clear all ruins with 3x3 block around dungeon entrance
        # the maze will be 3x3 chunks with the entrance in the center chunk
        if self._size == 3:
            for p in iterate_cube(Vec(maze_pos.x - 1, 0, maze_pos.z - 1),
                                  Vec(maze_pos.x + 1, 0, maze_pos.z + 1)):
                if p == self.pos:
                    continue
                blank = new('blank', self.parent.parent.rooms[p])
                self.parent.parent.rooms[p].ruins = [blank]

    def _gen_maze_dfs(self):
        '''
        Generates a maze using caver algorithm.
        Returns 2D array of 1s and 0s that represent the maze.
        (0: wall, 1: open)
        '''
        cw = self._size * 16
        cl = self._size * 16
        canvas_width = cw - ((cw) + 1) % 2
        canvas_length = cl - ((cl) + 1) % 2
        blocks = [
            [0 for j in range(canvas_length)] for i in range(canvas_width)
        ]
        start_x = random.randint(0, canvas_width // 2 - 1) * 2 + 1
        start_z = 1
        unvisited = []  # keep track of the unvisited nodes in a stack
        cur = (start_x, start_z)
        while True:
            blocks[cur[0]][cur[1]] = 1
            neighbors = self._get_open_neighbors(blocks,
                                                 canvas_width,
                                                 canvas_length,
                                                 cur[0],
                                                 cur[1])
            if len(neighbors) > 0:
                # pick a neighbor, and add the rest to the back of unvisited
                next = neighbors.pop(random.randint(0, len(neighbors) - 1))
                if len(neighbors) > 0:
                    unvisited += [cur]
                # hollow out hole in between cur and next
                if next[0] < cur[0]:  # left
                    blocks[cur[0] - 1][cur[1]] = 1
                elif next[0] > cur[0]:  # right
                    blocks[cur[0] + 1][cur[1]] = 1
                elif next[1] < cur[1]:  # down
                    blocks[cur[0]][cur[1] - 1] = 1
                elif next[1] > cur[1]:  # up
                    blocks[cur[0]][cur[1] + 1] = 1
                cur = next
            elif len(unvisited) > 0:
                cur = unvisited.pop()
            else:
                break
        # add an entrance on each side
        # front
        x = random.randint(0, canvas_width // 2 - 1) * 2 + 1
        blocks[x][0] = 1
        # back
        x = random.randint(0, canvas_width // 2 - 1) * 2 + 1
        blocks[x][canvas_length - 1] = 1
        # left
        z = random.randint(0, canvas_length // 2 - 1) * 2 + 1
        blocks[0][z] = 1
        # right
        z = random.randint(0, canvas_length // 2 - 1) * 2 + 1
        blocks[canvas_width - 1][z] = 1

        # post-process to smooth out turns in the maze
        # use a sliding 2x2 window
        for i in range(canvas_width - 2):
            for j in range(canvas_length - 2):
                count = blocks[i][j] + \
                    2 * blocks[i + 1][j] + \
                    4 * blocks[i][j + 1] + \
                    8 * blocks[i + 1][j + 1]
                if count == 8:
                    blocks[i][j] = 1
                elif count == 4:
                    blocks[i + 1][j] = 1
                elif count == 2:
                    blocks[i][j + 1] = 1
                elif count == 1:
                    blocks[i + 1][j + 1] = 1

        return blocks

    def _get_open_neighbors(self, blocks, canvas_width, canvas_length, i, j):
        if i % 2 != 1 or j % 2 != 1:
            return
        neighbors = []
        # check 4 directions
        if i > 1 and blocks[i - 2][j] == 0:  # left
            neighbors.append((i - 2, j))
        if i < canvas_width - 2 and blocks[i + 2][j] == 0:  # right
            neighbors.append((i + 2, j))
        if j > 1 and blocks[i][j - 2] == 0:  # down
            neighbors.append((i, j - 2))
        if j < canvas_length - 2 and blocks[i][j + 2] == 0:
            neighbors.append((i, j + 2))
        return neighbors

    def render(self):
        '''
        Renders a maze around the entrance shaft.
        '''
        blocks = self._gen_maze_dfs()
        if len(blocks) == 0:  # not sure if this check is necessary...
            return
        mats = self._mats['stone']
        if self._biome is True:
            if self.parent.parent.biome in _desert_biomes:
                mats = self._mats['desert']
            elif self.parent.parent.biome in _ice_biomes:
                mats = self._mats['ice']
            elif self.parent.parent.biome in _mesa_biomes:
                mats = self._mats['mesa']

        # The room floor Y location
        room_floor = self.parent.loc.y + self.parent.parent.room_height - 3
        # The height of one room
        rheight = self.parent.parent.room_height
        # Ground level
        glev = room_floor - self.parent.parent.entrance.high_height
        # start = self.parent.loc.trans(-16, glev, -16)

        sc = int(self._size // 2) * 16
        start = Vec(self.loc.x - sc, self.parent.loc.y + glev, self.loc.z - sc)

        # render the floor of the labyrinth
        for i in range(len(blocks)):
            for j in range(len(blocks[0])):
                self.parent.parent.setblock(start.trans(i, 0, j),
                                            weighted_choice(mats))

        pn = perlin.SimplexNoise(256)

        open_x_start = sc + 4
        open_z_start = sc + 4
        open_x_end = sc + 11
        open_z_end = sc + 11

        for i in range(len(blocks)):
            for j in range(len(blocks[0])):
                if (
                    i <= open_x_start
                    or i >= open_x_end
                    or j <= open_z_start
                    or j >= open_z_end
                ):
                    # walls near the middle of the labyrinth are taller
                    # than the edges
                    height = (
                        (
                            pn.noise2(i/32.0, j/32.0)+1.0
                        )/2.0*self.parent.parent.room_height
                    )*(
                        (16*self._size)//(abs(j-(sc+8))+abs(i-(sc+8)))
                    )+7
                    for y in range(int(height)):
                        if blocks[i][j] == 0:  # wall
                            self.parent.parent.setblock(
                                start.trans(i, -y, j),
                                weighted_choice(mats)
                            )
                        else:
                            self.parent.parent.setblock(
                                start.trans(i, -y, j),
                                materials.get('minecraft:air')
                            )
                else:
                    for y in range(20):
                        self.parent.parent.setblock(
                            start.trans(i, -y, j),
                            materials.get('minecraft:air')
                        )
                for y in range(abs(glev) + 1):
                    self.parent.parent.setblock(
                        start.trans(i, y, j),
                        weighted_choice(mats)
                    )

        # adjust the entrance height to match with the floor of the labyrinth
        self.parent.parent.entrance.height = abs(room_floor - glev)

        # Supply chest
        chest_pos = start.trans(sc + 7, -1, sc + 5)
        self.parent.parent.setblock(chest_pos, materials.get('minecraft:chest'))
        self.parent.parent.addchest(chest_pos, 0)
        # Portal exit point
        self.parent.parent.dinfo['portal_exit'] = Vec(chest_pos.x + 1,
                                                      chest_pos.y,
                                                      chest_pos.z)

        # draw sandbar if necessary
        if (self.parent.parent.entrance.inwater):
            gstart = Vec(
                self.parent.loc.x - sc,
                glev,
                self.parent.loc.z - sc
            )
            d = 2
            s1 = Vec(gstart.x - 3, glev + 1, start.z - 3)
            s3 = Vec(gstart.x + self._size * 3 + 3,
                     glev + 1,
                     start.z + self._size * 3 + 3)
            # Down to the dungeon's top: sandbar replaces only water, so the
            # island reaches the bed however deep the water is.
            for y in range(abs(glev)):
                for p in iterate_disc(s1.trans(-d, y, -d),
                                      s3.trans(d, y, d)):
                    if (p not in self.parent.parent.blocks):
                        self.parent.parent.setblock(p, materials._sandbar)
                d += 1


def ruinBlocks(p1, p2, height, dungeon, override=False, aggressive=False):
    pn = perlin.SimplexNoise(256)
    if (
        override is True or
        cfg.ruin_ruins is False
    ):
        return
    for x in range(p1.x, p2.x + 1):
        for z in range(p1.z, p2.z + 1):
            depth = (pn.noise3(x / 4.0, 0, z / 4.0) + 1.0) / 2.0 * height
            for p in iterate_cube(Vec(x, p1.y - depth, z),
                                  Vec(x, p1.y - height, z)):
                dungeon.delblock(p)
    # Look for floating blocks
    floaters = []
    for p in iterate_cube(p1, Vec(p2.x, p2.y - height, p2.z)):
        if (
            (
                p in dungeon.blocks and
                dungeon.blocks[p].material != materials.get('minecraft:air')
            ) and
            (
                p.down(1) not in dungeon.blocks or
                dungeon.blocks[p.down(1)].material == materials.get('minecraft:air')
            ) and
            (
                p.n(1) not in dungeon.blocks or
                dungeon.blocks[p.n(1)].material == materials.get('minecraft:air')
            ) and
            (
                p.s(1) not in dungeon.blocks or
                dungeon.blocks[p.s(1)].material == materials.get('minecraft:air')
            ) and
            (
                p.e(1) not in dungeon.blocks or
                dungeon.blocks[p.e(1)].material == materials.get('minecraft:air')
            ) and
            (
                p.w(1) not in dungeon.blocks or
                dungeon.blocks[p.w(1)].material == materials.get('minecraft:air')
            )
        ):
            floaters.append(p)
    for p in floaters:
        dungeon.delblock(p)
    # In aggressive mode, we'll cull out anything that is not supported
    # directly underneath. Usually this breaks the stairs, but looks better
    # for some structures.
    if aggressive is True:
        for p in iterate_cube(p1, p2):
            for q in range(p.y, p.up(height).y, -1):
                pp = Vec(p.x, q, p.z)
                if (
                    pp.down(1) not in dungeon.blocks or
                    dungeon.blocks[pp.down(1)].material == materials.get('minecraft:air')
                ):
                    dungeon.delblock(pp)


# Catalog the ruins we know about.
_ruins = {}
# List of classes in this module.
for name, obj in inspect.getmembers(sys.modules[__name__], inspect.isclass):
    # Only count the ones that are subclasses if of ruins.Blank
    if issubclass(obj, Blank):
        _ruins[obj._name] = obj


def new(name, parent):
    '''Return a new instance of the ruin of a given name. Supply the parent
    dungeon object.'''
    if name in list(_ruins.keys()):
        return _ruins[name](parent)
    return Blank(parent)
