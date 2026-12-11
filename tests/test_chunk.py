import os

import numpy
import pytest

from conftest import FIXTURE, OVERWORLD
from mcworld import AIR, BlockState, nbt, state_id
from mcworld.chunk import Chunk, ChunkError
from mcworld.traits import HEIGHTMAP_TYPES
from mcworld.region import RegionFile, region_coords


def load(cx, cz, base=FIXTURE):
    rx, rz = region_coords(cx, cz)
    r = RegionFile(os.path.join(base, OVERWORLD, 'region', 'r.%d.%d.mca' % (rx, rz)), rx, rz,
                   readonly=True)
    return Chunk(r.read_chunk(cx, cz))


def reencode(chunk):
    """Encode and parse again, as a save and reload would."""
    return Chunk(nbt.read(nbt.write(chunk.to_nbt()))[1])


def test_manifest_blocks_read_correctly(manifest):
    entries = manifest['blocks'] + manifest['block_entities'] + manifest['many_states']['blocks']
    for e in entries:
        x, y, z = e['pos']
        c = load(x >> 4, z >> 4)
        assert c.get_block(x & 15, y, z & 15) == BlockState.parse(e['state']), e
    # The many_states blocks share a section whose palette needs more than
    # 8 bits per block, so the reads above cover that encoding too.
    ms = manifest['many_states']
    sec = [s for s in load(*ms['chunk']).root['sections'] if int(s['Y']) == ms['section_y']][0]
    assert len(sec['block_states']['palette']) > 256


def test_light_only_sections_are_not_world():
    # The fixture's gold block at y=319 makes the game store a light-only
    # section (Y=20) above the world in chunk 0,0.
    c = load(0, 0)
    assert 20 in [int(s['Y']) for s in c.root['sections']]
    assert c.max_y == 319
    assert sum(c.biome_counts().values()) == 24 * 64


def test_bounds_and_status():
    c = load(0, 0)
    assert c.is_full and (c.min_y, c.max_y) == (-64, 319) and c.height == 384
    assert c.get_block(4, -64, 4) == BlockState('diamond_block')
    assert c.get_block(3, 319, 3) == BlockState('gold_block')
    with pytest.raises(ChunkError):
        c.get_block(0, 320, 0)
    with pytest.raises(ChunkError):
        c.get_block(0, -65, 0)


def test_proto_chunks_are_not_full():
    from mcworld.world import World
    with World(FIXTURE, readonly=True) as w:
        chunks = [w.get_chunk(cx, cz) for cx, cz in w.chunk_positions()]
    assert {c.status for c in chunks} > {'minecraft:full'}     # has proto chunks too
    for c in chunks:
        assert c.is_full == (c.status == 'minecraft:full'), c.status


def test_heightmap_matches_blocks():
    c = load(-2, 1)
    hm = c.heightmap('WORLD_SURFACE')
    for z in range(16):
        for x in range(16):
            col = c.blocks[:, z, x]
            top = c.min_y + numpy.nonzero(col != state_id(AIR))[0][-1]
            assert hm[z, x] - 1 == top
            assert c.surface_y(x, z) == top


def test_biomes():
    c = load(0, 0)
    counts = c.biome_counts()
    assert sum(counts.values()) == 24 * 64
    assert all(name.startswith('minecraft:') for name in counts)
    assert c.biome_at(0, 64, 0) in counts


def test_surface_biomes():
    from mcworld import game
    c = load(0, 0)
    surface = c.surface_biomes()
    assert surface.shape == (16, 16)
    hm = c.heightmap('WORLD_SURFACE')
    for z in range(16):
        for x in range(16):
            assert surface[z, x] == c.biome_at(x, int(hm[z, x]) - 1, z)
            assert surface[z, x] in game.BIOMES
    common = c.surface_biome()
    assert list(surface.flat).count(common) == max(list(surface.flat).count(b) for b in set(surface.flat))


def test_block_entities():
    c = load(0, 0)
    chest = c.block_entity(8, 200, 2)
    assert chest['id'] == 'minecraft:chest'
    assert chest['CustomName'] == 'Fixture Chest'
    assert [(str(i['id']), int(i['count'])) for i in chest['Items']] == \
        [('minecraft:diamond', 3), ('minecraft:oak_planks', 64)]
    assert c.block_entity(0, 0, 0) is None


def test_unchanged_chunk_is_written_back_identically():
    c = load(1, 1)
    before = nbt.write(load(1, 1).root)
    c.blocks  # decode, but change nothing
    assert nbt.write(c.to_nbt()) == before


def test_set_block_round_trip():
    c = load(0, 0)
    stairs = BlockState('oak_stairs', {'facing': 'west', 'half': 'top'})
    c.set_block(1, 100, 2, stairs)
    c.set_block(15, -64, 15, 'minecraft:red_wool')
    c.set_block(0, 319, 0, BlockState('oak_stairs'))      # default state
    back = reencode(c)
    assert back.get_block(1, 100, 2) == stairs
    assert back.get_block(15, -64, 15) == BlockState('red_wool')
    assert back.get_block(0, 319, 0) == BlockState('oak_stairs')
    # Everything else is unchanged.
    orig = load(0, 0)
    changed = numpy.argwhere(back.blocks != orig.blocks)
    assert len(changed) == 3


def test_bulk_array_edit():
    c = load(0, 0)
    sid = state_id(BlockState('stone_bricks'))
    c.blocks[100 - c.min_y:110 - c.min_y, :, :] = sid
    c.mark_blocks_dirty()
    back = reencode(c)
    assert (back.blocks[100 - c.min_y:110 - c.min_y] == sid).all()


def test_palette_written_like_the_game():
    c = load(0, 0)
    # Section 16 (y 256-271): all air, then two default-state blocks.
    c.set_block(0, 260, 0, BlockState('stone'))
    c.set_block(1, 260, 0, BlockState('oak_stairs'))
    sec = [s for s in c.to_nbt()['sections'] if int(s['Y']) == 16][0]
    pal = sec['block_states']['palette']
    assert pal.subtype is nbt.String and set(pal) == {'minecraft:air', 'minecraft:stone',
                                                      'minecraft:oak_stairs'}
    # Adding a non-default state switches to compounds, wrapping plain names.
    c.set_block(2, 260, 0, BlockState('oak_stairs', {'facing': 'east'}))
    sec = [s for s in c.to_nbt()['sections'] if int(s['Y']) == 16][0]
    pal = sec['block_states']['palette']
    assert pal.subtype is nbt.Compound
    assert {'': 'minecraft:stone'} in pal
    assert {'id': 'minecraft:oak_stairs', 'properties': {'facing': 'east', 'half': 'bottom',
            'shape': 'straight', 'waterlogged': 'false'}} in pal


def test_uniform_section_has_no_data():
    c = load(0, 0)
    c.blocks[0:16] = state_id(BlockState('bedrock'))
    c.mark_blocks_dirty()
    sec = [s for s in c.to_nbt()['sections'] if int(s['Y']) == -4][0]
    assert list(sec['block_states']['palette']) == ['minecraft:bedrock']
    assert 'data' not in sec['block_states']


def test_saving_changed_blocks_requests_relight_and_writes_heightmaps():
    c = load(0, 0)
    c.set_block(0, 100, 0, BlockState('glowstone'))
    root = c.to_nbt()
    assert root['isLightOn'] == 0
    assert all('BlockLight' not in s and 'SkyLight' not in s for s in root['sections'])
    assert sorted(root['Heightmaps']) == sorted(HEIGHTMAP_TYPES)
    back = Chunk(nbt.read(nbt.write(root))[1])
    for kind in HEIGHTMAP_TYPES:
        assert (back.heightmap(kind) == back._computed_heightmap(kind)).all(), kind


def test_saving_a_changed_proto_chunk_drops_its_heightmaps():
    # The game keeps other heightmaps while it generates a chunk; it
    # rebuilds them.
    c = load(-16, -16)
    assert c.status == 'minecraft:structure_starts'
    c.set_block(0, 100, 0, BlockState('stone'))
    assert len(c.to_nbt()['Heightmaps']) == 0


def test_computed_heightmaps_match_the_games():
    from mcworld import World
    with World(FIXTURE, readonly=True) as w:
        full = [w.get_chunk(cx, cz) for cx, cz in w.chunk_positions()]
    full = [c for c in full if c.is_full]
    assert len(full) > 50
    for c in full:
        for kind in HEIGHTMAP_TYPES:
            assert (c.heightmap(kind) == c._computed_heightmap(kind)).all(), (c.cx, c.cz, kind)


def test_replaced_blocks_lose_their_block_entities():
    c = load(0, 0)
    assert c.block_entity(8, 200, 2) is not None          # the fixture chest
    # Changing a block's state but not the block keeps its block entity ...
    c.set_block(8, 200, 2, BlockState('chest', {'facing': 'east'}), keep_block_entity=True)
    assert c.block_entity(8, 200, 2) is not None
    # ... replacing the block removes it.
    c.set_block(8, 200, 2, BlockState('stone'))
    assert c.block_entity(8, 200, 2) is None
    assert all(int(be['x']) != 8 or int(be['y']) != 200 for be in c.to_nbt()['block_entities'])


def test_bulk_edits_drop_block_entities_of_replaced_blocks():
    c = load(0, 0)
    # Bulk edit over the chest, like filling a volume with stone.
    c.blocks[200 - c.min_y, 0:4, 6:12] = state_id(BlockState('stone'))
    c.mark_blocks_dirty()
    # A block entity added on purpose after reading is kept even though its
    # block (stone) does not match; the caller is responsible for it.
    added = nbt.Compound({'id': nbt.String('minecraft:barrel'), 'x': nbt.Int(9),
                          'y': nbt.Int(200), 'z': nbt.Int(1)})
    c.set_block_entity(added)
    root = c.to_nbt()
    positions = {(int(b['x']), int(b['y']), int(b['z'])) for b in root['block_entities']}
    assert (8, 200, 2) not in positions
    assert (9, 200, 1) in positions


def test_add_block_entity():
    c = load(0, 0)
    tag = nbt.Compound({'id': nbt.String('minecraft:barrel'), 'x': nbt.Int(5), 'y': nbt.Int(70),
                        'z': nbt.Int(5), 'Items': nbt.List(subtype=nbt.Compound)})
    c.set_block_entity(tag)
    back = reencode(c)
    assert back.block_entity(5, 70, 5)['id'] == 'minecraft:barrel'
    with pytest.raises(ChunkError):
        c.set_block_entity(nbt.Compound({'id': nbt.String('minecraft:barrel'), 'x': nbt.Int(40),
                                         'y': nbt.Int(70), 'z': nbt.Int(5)}))


def test_heightmaps_after_edits():
    c = load(-2, 1)
    stored = c.heightmap('WORLD_SURFACE').copy()
    c.set_block(3, 300, 4, BlockState('stone'))
    c.set_block(7, c.surface_y(7, 9), 9, BlockState('air'))     # dig out a surface block
    nbt_root = c.to_nbt()
    back = Chunk(nbt.read(nbt.write(nbt_root))[1])
    for chunk in (c, back):
        hm = chunk.heightmap('WORLD_SURFACE')
        assert hm[4, 3] == 301
        assert hm[9, 7] < stored[9, 7]
        expected = stored.copy()
        expected[4, 3] = 301
        expected[9, 7] = hm[9, 7]
        assert (hm == expected).all()
        for kind in HEIGHTMAP_TYPES:
            assert chunk.heightmap(kind)[4, 3] == 301
        with pytest.raises(KeyError):
            chunk.heightmap('OCEAN_FLOOR_WG')       # only kept while generating
