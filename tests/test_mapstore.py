"""Dungeon maps and paintings in Minecraft 26.3's map storage."""

import json
import os
import shutil

import pytest

from conftest import PACKAGE, ROOT

os.chdir(ROOT)

from mcdungeon import mapstore  # noqa: E402
from mcdungeon import mctags  # noqa: E402
from mcdungeon import materials  # noqa: E402
from mcserver import MinecraftServer, jar_data_version, server_jar  # noqa: E402
from mcworld import nbt, version  # noqa: E402
from mcdungeon.utils import Vec  # noqa: E402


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
                self.blocks[Vec(x, 3, z)] = _Block(materials.get('minecraft:air'))
        self.blocks[Vec(5, 3, 5)] = _Block(materials.get('minecraft:chest'))


def _store(world):
    return mapstore.new(world, os.path.join(PACKAGE, 'tables', 'paintings'))


def test_generate_map(tmp_path):
    # An empty folder: no level.dat, so the files get the recommended data
    # version. test_versions checks they get a world's own.
    world = str(tmp_path)
    store = _store(world)
    item = store.generate_map(_Dungeon(), 1)
    assert str(item['id']) == 'minecraft:filled_map'
    comps = item['components']
    assert comps['minecraft:map_id'] == nbt.Int(0)
    assert comps['minecraft:custom_name'] == 'Test Hold Lv 1'

    maps = os.path.join(world, 'data', 'minecraft', 'maps')
    data = nbt.load(os.path.join(maps, '0.dat'))
    assert data['DataVersion'] == version.RECOMMENDED_DATA_VERSION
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
    nbt.save(nbt.Compound({'DataVersion': nbt.Int(version.RECOMMENDED_DATA_VERSION),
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


def test_paintings_are_locked_26_3_maps():
    '''The shipped paintings are 26.3 map files, and every painting
    MCDungeon places is a locked map, whatever file it came from.'''
    folder = os.path.join(PACKAGE, 'tables', 'paintings')
    names = sorted(f for f in os.listdir(folder) if f.endswith('.dat'))
    assert names
    for name in names:
        tag = nbt.load(os.path.join(folder, name))
        assert version.MIN_DATA_VERSION <= tag['DataVersion'] <= version.RECOMMENDED_DATA_VERSION, name
        assert tag['data']['dimension'] == 'minecraft:overworld', name
        assert tag['data']['locked'] == nbt.Byte(1), name
        assert os.path.isfile(os.path.join(folder, name[:-4] + '.txt')), name


def test_painting_from_a_game_map(tmp_path):
    '''A map copied from a world (unlocked, tracking) becomes a locked
    painting; a file that is not a map is refused.'''
    folder = tmp_path / 'paintings'
    folder.mkdir()
    import numpy
    colors = nbt.ByteArray(numpy.array(list(range(0, 248)) * 66 + [0] * 16, 'uint8').view('int8'))
    nbt.save(nbt.Compound({'DataVersion': nbt.Int(version.RECOMMENDED_DATA_VERSION), 'data': nbt.Compound({
        'scale': nbt.Byte(1), 'dimension': nbt.String('minecraft:overworld'),
        'xCenter': nbt.Int(64), 'zCenter': nbt.Int(64), 'unlimitedTracking': nbt.Byte(1),
        'colors': colors})}), str(folder / 'Copied.dat'))
    (folder / 'Copied.txt').write_text('My Map\nA line of lore\n')
    nbt.save(nbt.Compound({'data': nbt.Compound({'colors': nbt.ByteArray([1, 2])})}),
             str(folder / 'Short.dat'))
    (folder / 'Short.txt').write_text('Too short\n')
    store = mapstore.new(str(tmp_path / 'world'), str(folder))
    item = store.add_painting('Copied')
    mapid = int(item['components']['minecraft:map_id'])
    placed = nbt.load(os.path.join(store.mapstore, '%d.dat' % mapid))['data']
    assert placed['locked'] == nbt.Byte(1) and placed['trackingPosition'] == nbt.Byte(0)
    assert placed['unlimitedTracking'] == nbt.Byte(0)
    assert placed['colors'] == colors
    assert item['components']['minecraft:lore'] == mctags.text_list(['A line of lore'])
    with pytest.raises(SystemExit):
        store.add_painting('Short')


# Map fields the game reads, and their types (MapItemSavedData)
GAME_MAP_FIELDS = {'scale': nbt.Byte, 'dimension': nbt.String, 'xCenter': nbt.Int,
                   'zCenter': nbt.Int, 'colors': nbt.ByteArray, 'locked': nbt.Byte,
                   'trackingPosition': nbt.Byte, 'unlimitedTracking': nbt.Byte,
                   'banners': nbt.List, 'frames': nbt.List}


@pytest.mark.server
def test_game_reads_our_maps(tmp_path, world_copy):
    '''The game loads every painting and a dungeon map without complaint
    when an item frame shows it, writes its own maps with the same fields,
    and keeps ours as they are.'''
    store = _store(world_copy)
    ids = [int(store.add_painting(n)['components']['minecraft:map_id'])
           for n in sorted(store_paintings(store))]
    ids.append(int(store.generate_map(_Dungeon(), 1)['components']['minecraft:map_id']))
    srv_dir = str(tmp_path / 'server')
    shutil.copytree(world_copy, os.path.join(srv_dir, 'world'))
    maps = os.path.join(srv_dir, 'world', 'data', 'minecraft', 'maps')
    ours = {i: open(os.path.join(maps, '%d.dat' % i), 'rb').read() for i in ids}
    # A broken map, to show the game really reads the maps it is shown
    broken = mapstore.map_data(nbt.ByteArray([0] * 16384))
    broken['data']['colors'] = nbt.String('not colours')
    nbt.save(broken, os.path.join(maps, '9999.dat'))
    with MinecraftServer(srv_dir, level_name='world') as srv:
        srv.command('forceload add 0 0 63 15')
        srv.command('fill 0 99 0 63 99 1 minecraft:stone', expect=r'filled|Successfully')
        for n, i in enumerate(ids + [9999]):
            x, z = n % 64, n // 64
            # (Pos too: the frame's block must be near it as it loads)
            srv.command('summon minecraft:item_frame %d 100 %d {Facing:1b,block_pos:[I;%d,100,%d],'
                        'Pos:[%d.5d,100.0d,%d.5d],Item:{id:"minecraft:filled_map",count:1,'
                        'components:{"minecraft:map_id":%d}}}'
                        % (x, z, x, z, x, z, i), expect=r'Summoned')
        # An explorer map: the game writes a map of its own
        srv.command('loot spawn 0 100 4 loot minecraft:chests/shipwreck_map')
        srv.wait_ticks(40)      # (so the frames show their maps)
        srv.command('save-all flush', expect=r'Saved the game')
    problems = srv.problems()
    assert len(problems) == 1 and 'maps/9999' in problems[0], problems
    game_map = nbt.load(os.path.join(maps, '%d.dat' % (max(ids) + 1)))
    assert game_map['DataVersion'] == jar_data_version(server_jar())     # the game's own
    assert set(game_map['data']) <= set(GAME_MAP_FIELDS)
    for i in ids:
        tag = nbt.load(os.path.join(maps, '%d.dat' % i))
        assert set(tag) == set(game_map)
        for k, v in tag['data'].items():
            assert type(v) is GAME_MAP_FIELDS[k], (i, k)
        with open(os.path.join(maps, '%d.dat' % i), 'rb') as f:
            assert f.read() == ours[i]


def store_paintings(store):
    return [f[:-4] for f in os.listdir(store.painting_path) if f.endswith('.dat')]
