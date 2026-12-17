"""End-to-end checks against a real Minecraft server of the recommended
version, loading a world of the minimum version (the fixture) that mcworld
wrote to.

mcworld writes a world, then the vanilla server loads it and confirms what
it finds. Skipped when the server jar is not installed
(see tools/fetch_server.py).
"""

import shutil

import pytest

from conftest import FIXTURE
from mcserver import MinecraftServer, ServerError
from mcworld import BlockState, World, WorldLockedError, nbt
from mcworld.traits import HEIGHTMAP_TYPES

pytestmark = pytest.mark.server

# Written into force-loaded chunks, so the server loads them at startup.
BLOCKS = [
    (0, 230, 0, 'minecraft:oak_stairs[facing=south,half=top]'),
    (1, 230, 0, 'minecraft:oak_stairs'),
    (2, 230, 0, 'minecraft:stone_brick_slab[type=double]'),
    (3, 230, 0, 'minecraft:red_wool'),
    (-17, 230, -17, 'minecraft:cut_copper_stairs[facing=east,shape=inner_left]'),
    (-1, 230, 31, 'minecraft:mossy_stone_bricks'),
    (20, 319, 20, 'minecraft:gold_block'),
    (20, -64, 20, 'minecraft:diamond_block'),
]
GLOWSTONE = (-40, 240, 8)
PILLAR = (40, 8)          # x, z: stone up to y=270
CHEST = (6, 231, 6)



@pytest.fixture
def server_world(tmp_path):
    work = tmp_path / 'server'
    work.mkdir()
    world = work / 'fixture'
    shutil.copytree(FIXTURE, world)
    return str(work), str(world)


def write_test_content(world_path):
    with World(world_path) as w:
        for x, y, z, s in BLOCKS:
            w.set_block(x, y, z, BlockState.parse(s))
        w.set_block(*GLOWSTONE, BlockState('glowstone'))
        x, z = PILLAR
        chunk = w.get_chunk(x >> 4, z >> 4)
        for y in range(chunk.surface_y(x, z) + 1, 271):
            w.set_block(x, y, z, BlockState('stone'))
        w.set_block(*CHEST, BlockState('chest', {'facing': 'north'}))
        w.set_block_entity(nbt.Compound({
            'id': nbt.String('minecraft:chest'),
            'x': nbt.Int(CHEST[0]), 'y': nbt.Int(CHEST[1]), 'z': nbt.Int(CHEST[2]),
            'CustomName': nbt.String('Written Chest'),
            'Items': nbt.List([nbt.Compound({'Slot': nbt.Byte(4), 'id': nbt.String('minecraft:emerald'),
                                             'count': nbt.Int(7)})]),
        }))
        w.add_entity(nbt.Compound({
            'id': nbt.String('minecraft:armor_stand'),
            'Pos': nbt.List([nbt.Double(10.5), nbt.Double(232.0), nbt.Double(10.5)]),
            'Motion': nbt.List([nbt.Double(0), nbt.Double(0), nbt.Double(0)]),
            'Rotation': nbt.List([nbt.Float(0), nbt.Float(0)]),
            'UUID': nbt.IntArray([0x4d43, 0x4455, 0x4e47, 0x454f]),
            'NoGravity': nbt.Byte(1),
            'CustomName': nbt.String('Written Stand'),
        }))
        w.save()


def block_light(world_path, x, y, z):
    with World(world_path, readonly=True) as w:
        c = w.get_chunk(x >> 4, z >> 4)
        sec = [s for s in c.root['sections'] if int(s['Y']) == y >> 4][0]
        i = (y & 15) * 256 + (z & 15) * 16 + (x & 15)
        return (int(sec['BlockLight'][i >> 1]) >> (4 * (i & 1))) & 15


def test_server_loads_what_mcworld_writes(server_world):
    work, world = server_world
    write_test_content(world)

    with MinecraftServer(work, level_name='fixture') as srv:
        for x, y, z, s in BLOCKS:
            assert srv.block_is(x, y, z, s), (x, y, z, s)
        assert srv.block_is(*GLOWSTONE, 'minecraft:glowstone')
        assert srv.block_is(PILLAR[0], 270, PILLAR[1], 'minecraft:stone')

        data = srv.command('data get block %d %d %d' % CHEST,
                           expect=r'has the following block data').string
        assert 'minecraft:emerald' in data and 'Written Chest' in data

        m = srv.command('execute if entity @e[type=minecraft:armor_stand,name="Written Stand"]',
                        expect=r'Test (passed|failed)')
        assert m.group(1) == 'passed'

        # Ask about the session lock while the server holds it.
        with pytest.raises(WorldLockedError):
            World(world)

    assert srv.problems() == []

    # The server recomputed light around the new glowstone ...
    gx, gy, gz = GLOWSTONE
    assert block_light(world, gx, gy, gz) == 15
    assert block_light(world, gx + 1, gy, gz) == 14
    # ... and kept the heightmaps mcworld wrote: they are the game's own.
    # (26.4 does not rebuild missing heightmaps in the chunks it upgrades.)
    with World(world, readonly=True) as w:
        c = w.get_chunk(PILLAR[0] >> 4, PILLAR[1] >> 4)
        assert c.root['isLightOn'] == 1
        assert c.surface_y(PILLAR[0] & 15, PILLAR[1] & 15) == 270
        assert sorted(c.root['Heightmaps']) == sorted(HEIGHTMAP_TYPES)
        for kind in HEIGHTMAP_TYPES:
            assert (c.heightmap(kind) == c._computed_heightmap(kind)).all(), kind
        for x, y, z, s in BLOCKS:
            assert w.get_block(x, y, z) == BlockState.parse(s)


def test_server_refuses_world_mcworld_holds(server_world):
    work, world = server_world
    with World(world):
        srv = MinecraftServer(work, level_name='fixture')
        try:
            with pytest.raises(ServerError):
                srv.start(timeout=120)
        finally:
            if srv.proc is not None and srv.proc.poll() is None:
                srv.proc.kill()         # it started after all
        assert any('session.lock' in line for line in srv.log)
