import math
import os

import pytest

from conftest import FIXTURE
from mcworld import (BlockState, ChunkNotFound, World, WorldError, WorldLockedError,
                     WorldVersionError, nbt)


def test_open_fixture_readonly(manifest):
    w = World(FIXTURE, readonly=True)
    assert w.name == 'fixture'
    assert (w.min_y, w.max_y) == (-64, 319)
    assert len(w.spawn) == 3
    positions = w.chunk_positions()
    assert w.chunk_count == len(positions)
    # The force-loaded 6x6 area is fully generated.
    full = {p for p in positions if w.get_chunk(*p).is_full}
    assert {(cx, cz) for cx in range(-3, 3) for cz in range(-3, 3)} <= full
    with pytest.raises(WorldError):
        w.save()


def test_absolute_coordinates_including_negative(manifest):
    w = World(FIXTURE, readonly=True)
    for e in manifest['blocks']:
        assert w.get_block(*e['pos']) == BlockState.parse(e['state'])
    assert w.block_entity(8, 200, 2)['id'] == 'minecraft:chest'


def test_missing_chunk():
    w = World(FIXTURE, readonly=True)
    assert not w.has_chunk(500, 500)
    with pytest.raises(ChunkNotFound):
        w.get_chunk(500, 500)


def test_entities(manifest):
    w = World(FIXTURE, readonly=True)
    for e in manifest['entities']:
        x, _, z = e['pos']
        found = [ent for ent in w.entities(math.floor(x) >> 4, math.floor(z) >> 4)
                 if ent.get('CustomName') == e['name']]
        assert len(found) == 1 and found[0]['id'] == e['id']
        assert [float(v) for v in found[0]['Pos']] == e['pos']
    assert w.entities(100, 100) == []


def test_refuses_other_versions(world_copy):
    level = nbt.load(os.path.join(world_copy, 'level.dat'))
    level['Data']['DataVersion'] = nbt.Int(1343)        # Minecraft 1.12.2
    level['Data']['Version']['Name'] = nbt.String('1.12.2')
    nbt.save(level, os.path.join(world_copy, 'level.dat'))
    with pytest.raises(WorldVersionError, match='1.12.2.*26.3'):
        World(world_copy, readonly=True)


def test_not_a_world(tmp_path):
    with pytest.raises(WorldError, match='level.dat'):
        World(str(tmp_path))


def test_session_lock(world_copy):
    with World(world_copy):
        with pytest.raises(WorldLockedError):
            World(world_copy)
        World(world_copy, readonly=True)    # reading is still allowed
    World(world_copy).close()               # released on close


def test_edit_save_reopen(world_copy):
    stairs = BlockState('oak_stairs', {'facing': 'south'})
    with World(world_copy) as w:
        w.set_block(-20, 120, 33, stairs)
        w.set_block(5, 70, 5, 'minecraft:barrel[facing=up]')
        w.set_block_entity(nbt.Compound({
            'id': nbt.String('minecraft:barrel'), 'x': nbt.Int(5), 'y': nbt.Int(70), 'z': nbt.Int(5),
            'Items': nbt.List([nbt.Compound({'Slot': nbt.Byte(0), 'id': nbt.String('minecraft:apple'),
                                             'count': nbt.Int(2)})])}))
        w.add_entity(nbt.Compound({
            'id': nbt.String('minecraft:armor_stand'),
            'Pos': nbt.List([nbt.Double(-0.5), nbt.Double(80.0), nbt.Double(-0.5)]),
            'CustomName': nbt.String('Added Stand')}))
        w.set_spawn(1, 90, 2)
        w.save()
    with World(world_copy, readonly=True) as w:
        assert w.get_block(-20, 120, 33) == stairs
        assert w.get_block(5, 70, 5) == BlockState.parse('minecraft:barrel[facing=up]')
        assert w.block_entity(5, 70, 5)['Items'][0]['id'] == 'minecraft:apple'
        assert any(e.get('CustomName') == 'Added Stand' for e in w.entities(-1, -1))
        assert w.spawn == (1, 90, 2)
        chunk = w.get_chunk(-20 >> 4, 33 >> 4)
        assert chunk.root['isLightOn'] == 0


def test_only_changed_chunks_are_rewritten(world_copy):
    path = os.path.join(world_copy, 'dimensions', 'minecraft', 'overworld', 'region', 'r.-1.-1.mca')
    before = open(path, 'rb').read()
    with World(world_copy) as w:
        w.get_chunk(-1, -1).blocks            # read only
        w.set_block(5, 70, 5, BlockState('stone'))   # region 0,0
        w.save()
    assert open(path, 'rb').read() == before


def test_unload_discards_changes(world_copy):
    with World(world_copy) as w:
        w.set_block(0, 100, 0, BlockState('stone'))
        w.unload_chunk(0, 0)
        assert w.get_block(0, 100, 0) != BlockState('stone')


def test_delete_chunk(world_copy):
    with World(world_copy) as w:
        assert w.has_chunk(-1, -1) and w.entities(-1, -1)
        w.delete_chunk(-1, -1)
    with World(world_copy, readonly=True) as w:
        assert not w.has_chunk(-1, -1)
        assert w.entities(-1, -1) == []


def test_game_rules(world_copy):
    with World(world_copy, readonly=True) as w:
        assert w.get_game_rule('command_block_output') is True
        assert w.get_game_rule('minecraft:random_tick_speed') == 0      # set by the fixture
        assert w.get_game_rule('no_such_rule', 'x') == 'x'
    with World(world_copy) as w:
        w.set_game_rule('command_block_output', False)
        w.set_game_rule('max_command_forks', 1234)
        with pytest.raises(WorldError):
            w.set_game_rule('command_block_output', 'false')
        w.save()
    with World(world_copy, readonly=True) as w:
        assert w.get_game_rule('command_block_output') is False
        assert w.get_game_rule('max_command_forks') == 1234


def test_read_chunk_does_not_cache(world_copy):
    with World(world_copy) as w:
        c = w.read_chunk(0, 0)
        c.set_block(0, 100, 0, BlockState('stone'))      # not saved: not cached
        assert w.get_chunk(0, 0) is not c
        w.get_chunk(0, 0).set_block(1, 100, 0, BlockState('stone'))
        assert w.read_chunk(0, 0).get_block(1, 100, 0) == BlockState('stone')
        with pytest.raises(ChunkNotFound):
            w.read_chunk(500, 500)
        w.save()
    with World(world_copy, readonly=True) as w:
        assert w.get_block(0, 100, 0) != BlockState('stone')
        assert w.get_block(1, 100, 0) == BlockState('stone')
