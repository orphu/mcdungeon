"""Dungeon maps and paintings in Minecraft 26.3's map storage."""

import json
import os
import shutil

import pytest

from conftest import ROOT

os.chdir(ROOT)

import mapstore  # noqa: E402
import materials  # noqa: E402
from mcserver import MinecraftServer  # noqa: E402
from mcworld import nbt, version  # noqa: E402
from utils import Vec  # noqa: E402


class _Block:
    def __init__(self, material):
        self.material = material
        self.hide = False
        self.blank = False


class _Dungeon:
    dungeon_name = 'Test Hold'
    room_height = 6
    room_size = 16
    xsize = zsize = 2

    def __init__(self, x=100):
        self.position = Vec(x, 64, 200)
        self.blocks = {}
        for x in range(32):
            for z in range(32):
                self.blocks[Vec(x, 3, z)] = _Block(materials.Air)
        self.blocks[Vec(5, 3, 5)] = _Block(materials.Chest)


def _store(world):
    return mapstore.new(world, os.path.join(ROOT, 'paintings'))


def test_generate_map(tmp_path):
    world = str(tmp_path)
    store = _store(world)
    item = store.generate_map(_Dungeon(), 1)
    assert str(item['id']) == 'minecraft:filled_map'
    comps = item['components']
    assert comps['minecraft:map_id'] == nbt.Int(0)
    assert comps['minecraft:custom_name'] == 'Test Hold Lv 1'

    maps = os.path.join(world, 'data', 'minecraft', 'maps')
    data = nbt.load(os.path.join(maps, '0.dat'))
    assert data['DataVersion'] == version.DATA_VERSION
    d = data['data']
    assert d['dimension'] == 'minecraft:overworld'
    assert d['locked'] == nbt.Byte(1)
    assert isinstance(d['colors'], nbt.ByteArray) and len(d['colors']) == 16384
    assert set(d['colors'].tolist()) >= {10, 42}        # floor and a chest
    assert nbt.load(os.path.join(maps, 'last_id.dat'))['data']['map'] == nbt.Int(0)
    with open(os.path.join(maps, mapstore.CACHE_NAME)) as f:
        assert json.load(f) == {'used': {'100,200': [0]}, 'available': []}


def test_ids_continue_and_deleted_ids_are_reused(tmp_path):
    world = str(tmp_path)
    store = _store(world)
    a = [int(store.generate_map(_Dungeon(1), lv)['components']['minecraft:map_id']) for lv in (1, 2)]
    b = int(store.generate_map(_Dungeon(2), 1)['components']['minecraft:map_id'])
    assert a == [0, 1] and b == 2
    store.delete_maps('1,200')
    assert not os.path.exists(os.path.join(store.mapstore, '0.dat'))
    # A new store reads the cache and the game's counter back
    store = _store(world)
    assert store.mapcache['available'] == {0, 1}
    reused = int(store.generate_map(_Dungeon(3), 1)['components']['minecraft:map_id'])
    assert reused in (0, 1)
    store.mapcache['available'].clear()
    assert int(store.generate_map(_Dungeon(3), 2)['components']['minecraft:map_id']) == 3


def test_existing_game_maps_are_not_reused(tmp_path):
    maps = tmp_path / 'data' / 'minecraft' / 'maps'
    maps.mkdir(parents=True)
    nbt.save(nbt.Compound({'DataVersion': nbt.Int(version.DATA_VERSION),
                           'data': nbt.Compound({'map': nbt.Int(41)})}),
             str(maps / 'last_id.dat'))
    store = _store(str(tmp_path))
    item = store.generate_map(_Dungeon(), 1)
    assert item['components']['minecraft:map_id'] == nbt.Int(42)


def test_painting(tmp_path):
    store = _store(str(tmp_path))
    names = sorted(f[:-4] for f in os.listdir(store.painting_path) if f.endswith('.dat'))
    assert names
    first = store.add_painting(names[0])
    again = store.add_painting(names[0])
    assert first['components']['minecraft:map_id'] == again['components']['minecraft:map_id']
    assert str(first['id']) == 'minecraft:filled_map'
    assert 'minecraft:custom_name' in first['components']
    nbt.write(first)


@pytest.mark.server
def test_game_continues_our_map_ids(tmp_path, world_copy):
    store = _store(world_copy)
    for level in (1, 2, 3):
        store.generate_map(_Dungeon(), level)
    srv_dir = str(tmp_path / 'server')
    shutil.copytree(world_copy, os.path.join(srv_dir, 'world'))
    with MinecraftServer(srv_dir, level_name='world') as srv:
        srv.command('forceload add 0 0')
        # An explorer map takes the next map id from the game's counter.
        srv.command('loot spawn 0 100 0 loot minecraft:chests/shipwreck_map')
        srv.command('save-all flush', expect=r'Saved the game')
    maps = os.path.join(srv_dir, 'world', 'data', 'minecraft', 'maps')
    assert os.path.exists(os.path.join(maps, '3.dat'))
    assert nbt.load(os.path.join(maps, 'last_id.dat'))['data']['map'] == nbt.Int(3)
    # Our maps are still there, untouched
    ours = nbt.load(os.path.join(maps, '0.dat'))['data']
    assert ours['locked'] == nbt.Byte(1) and ours['xCenter'] == nbt.Int(-12500000)
