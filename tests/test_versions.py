"""Minecraft versions: worlds from the minimum version up open, the data
versions saved files carry, and content too new for a world's version.

The server tests need two servers: the recommended version's and a newer
one's (see newer_server_jar in tools/mcserver.py).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time

import pytest

from conftest import FIXTURE, PACKAGE, ROOT, mcdungeon
from mcserver import MinecraftServer, jar_data_version, newer_server_jar
from mcworld import (MIN_DATA_VERSION, MIN_GAME_VERSION, RECOMMENDED_DATA_VERSION, RECOMMENDED_GAME_VERSION,
                     BlockState, World, WorldVersionError, compat, nbt, version)
import gen_since_data

NEWER = RECOMMENDED_DATA_VERSION + 100


def set_level_version(world, data_version, name):
    path = os.path.join(world, 'level.dat')
    level = nbt.load(path)
    level['Data']['DataVersion'] = nbt.Int(data_version)
    level['Data']['Version']['Name'] = nbt.String(name)
    nbt.save(level, path)


# --- opening worlds ---

def test_refuses_worlds_older_than_the_minimum(world_copy):
    set_level_version(world_copy, 1343, '1.12.2')
    with pytest.raises(WorldVersionError,
                       match=r'1\.12\.2.*needs Minecraft %s.* or newer' % re.escape(MIN_GAME_VERSION)):
        World(world_copy, readonly=True)


def test_opens_the_minimum_version():
    with World(FIXTURE, readonly=True) as w:
        assert w.data_version == MIN_DATA_VERSION
        assert w.game_version == MIN_GAME_VERSION
        assert not w.untested


def test_opens_newer_versions_untested(world_copy):
    set_level_version(world_copy, NEWER, '99.1')
    with World(world_copy) as w:
        assert w.untested
        assert (w.data_version, w.game_version) == (NEWER, '99.1')
        w.set_block(0, 230, 0, BlockState('stone'))
        w.save()
    with World(world_copy, readonly=True) as w:
        assert w.get_block(0, 230, 0) == BlockState('stone')


def test_only_versions_above_the_recommended_one_are_untested(world_copy):
    set_level_version(world_copy, RECOMMENDED_DATA_VERSION, RECOMMENDED_GAME_VERSION)
    with World(world_copy, readonly=True) as w:
        assert not w.untested
    set_level_version(world_copy, RECOMMENDED_DATA_VERSION + 1, 'next')
    with World(world_copy, readonly=True) as w:
        assert w.untested


def test_chunks_older_than_the_minimum_are_not_used(world_copy):
    with World(world_copy) as w:
        c = w.get_chunk(0, 0)
        assert c.is_full
        c.root['DataVersion'] = nbt.Int(MIN_DATA_VERSION - 1)
        c.mark_blocks_dirty()
        w.save()
    with World(world_copy, readonly=True) as w:
        assert not w.get_chunk(0, 0).is_full
        assert w.get_chunk(1, 0).is_full


def test_chunk_status_as_26_4_names_it(world_copy):
    with World(world_copy, readonly=True) as w:
        c = w.get_chunk(0, 0)
        c.root['status'] = c.root.pop('Status')
        assert c.is_full


# --- data versions written ---

def test_saved_files_keep_their_data_versions(world_copy):
    """Nothing is upgraded or downgraded: changed chunks keep the version
    they were read with, and new files get the world's."""
    set_level_version(world_copy, NEWER, '99.1')
    rules = os.path.join(world_copy, 'data', 'minecraft', 'game_rules.dat')
    if os.path.exists(rules):
        os.remove(rules)
    with World(world_copy) as w:
        chunk = w.get_chunk(0, 0)
        assert chunk.data_version == MIN_DATA_VERSION
        w.set_block(0, 230, 0, BlockState('stone'))
        assert w.entities(2, 2) == []                # no entity chunk yet
        w.add_entity(nbt.Compound({
            'id': nbt.String('minecraft:armor_stand'),
            'Pos': nbt.List([nbt.Double(40.5), nbt.Double(230.0), nbt.Double(40.5)])}))
        w.set_game_rule('command_block_output', False)
        w.save()
    with World(world_copy, readonly=True) as w:
        assert w.get_chunk(0, 0).data_version == MIN_DATA_VERSION
        assert int(w.entity_chunk(2, 2).root['DataVersion']) == NEWER
    assert int(nbt.load(rules)['DataVersion']) == NEWER


def test_map_files_get_the_worlds_data_version(world_copy):
    from mcdungeon import mapstore
    set_level_version(world_copy, NEWER, '99.1')
    store = mapstore.new(world_copy, os.path.join(PACKAGE, 'tables', 'paintings'))
    assert store.data_version == NEWER
    assert int(store.idcounts['DataVersion']) == NEWER
    store.add_painting('adele_bloch_bauer')
    maps = os.path.join(world_copy, mapstore.MAPS_DIR)
    written = [f for f in os.listdir(maps) if f.endswith('.dat')]
    assert 'last_id.dat' in written and len(written) >= 2
    for f in written:
        assert int(nbt.load(os.path.join(maps, f))['DataVersion']) == NEWER, f


# --- content newer than the world ---

@pytest.fixture
def newer_since(monkeypatch):
    """Pretend the recommended version is 99.1 and these were added in it:
    a block, a property of an existing block, a value of an existing
    property, and an item, an entity type and a data component."""
    dv = 6000
    monkeypatch.setattr(compat, 'RECOMMENDED_DATA_VERSION', dv)
    monkeypatch.setattr(compat, 'VERSIONS', [(MIN_GAME_VERSION, MIN_DATA_VERSION), ('99.1', dv)])
    monkeypatch.setattr(compat, 'BLOCKS', {'minecraft:sculk_shrieker': dv})
    monkeypatch.setattr(compat, 'BLOCK_PROPERTIES', {'minecraft:jukebox': {'has_record': dv}})
    monkeypatch.setattr(compat, 'BLOCK_VALUES',
                        {'minecraft:cherry_stairs': {'facing': {'west': dv}}})
    monkeypatch.setattr(compat, 'NAMES', {
        'minecraft:sculk_shrieker': dv, 'minecraft:echo_shard': dv,
        'minecraft:allay': dv, 'minecraft:ominous_bottle_amplifier': dv})
    compat.state_since.cache_clear()
    yield
    compat.state_since.cache_clear()


def test_newer_content_is_reported(world_copy, newer_since):
    with World(world_copy) as w:
        w.set_block(0, 230, 0, BlockState('stone'))
        assert w.newer_content() == {}               # what was there is fine
        w.set_block(1, 230, 0, BlockState('sculk_shrieker'))
        w.set_block(2, 230, 0, BlockState('jukebox'))                     # default: fine
        w.set_block(3, 230, 0, BlockState('cherry_stairs', {'facing': 'east'}))
        assert w.newer_content() == {'minecraft:sculk_shrieker': '99.1'}
        w.set_block(4, 230, 0, BlockState('jukebox', {'has_record': 'true'}))
        w.set_block(5, 230, 0, BlockState('cherry_stairs', {'facing': 'west'}))
        w.set_block(6, 230, 0, BlockState('chest'))
        w.set_block_entity(nbt.Compound({
            'id': nbt.String('minecraft:chest'), 'x': nbt.Int(6), 'y': nbt.Int(230), 'z': nbt.Int(0),
            'Items': nbt.List([nbt.Compound({
                'Slot': nbt.Byte(0), 'id': nbt.String('minecraft:echo_shard'), 'count': nbt.Int(1),
                'components': nbt.Compound({
                    'minecraft:ominous_bottle_amplifier': nbt.Int(1)})})])}))
        w.add_entity(nbt.Compound({
            'id': nbt.String('minecraft:allay'),
            'Pos': nbt.List([nbt.Double(-20.5), nbt.Double(230.0), nbt.Double(-20.5)])}))
        assert w.newer_content() == {
            'minecraft:sculk_shrieker': '99.1',
            'minecraft:jukebox[has_record=true]': '99.1',
            'minecraft:cherry_stairs[facing=west]': '99.1',
            'minecraft:echo_shard': '99.1',
            'minecraft:ominous_bottle_amplifier': '99.1',
            'minecraft:allay': '99.1',
        }
        w.save()
        assert w.newer_content() == {}               # saved: nothing changed now


def test_newer_content_is_fine_in_newer_worlds(world_copy, newer_since):
    set_level_version(world_copy, 6000, '99.1')
    with World(world_copy) as w:
        w.set_block(1, 230, 0, BlockState('sculk_shrieker'))
        assert w.newer_content() == {}


def test_warning_lists_newer_content_once(world_copy, newer_since, capsys, monkeypatch):
    from mcdungeon import utils
    monkeypatch.setattr(utils, '_warned_content', set())
    with World(world_copy) as w:
        w.set_block(1, 230, 0, BlockState('sculk_shrieker'))
        utils.warn_newer_content(w)
        out = capsys.readouterr().out
        assert out.startswith('WARNING: This world was saved by Minecraft %s' % MIN_GAME_VERSION)
        assert 'Minecraft 99.1: minecraft:sculk_shrieker' in out
        utils.warn_newer_content(w)
        assert capsys.readouterr().out == ''


def test_since_records_what_each_version_added():
    v1 = (1, {'minecraft:stone': {}, 'minecraft:door': {'open': ['true', 'false']}},
          {'minecraft:stone', 'minecraft:door', 'minecraft:apple'})
    v2 = (2, {'minecraft:stone': {}, 'minecraft:moss': {},
              'minecraft:door': {'open': ['true', 'false'], 'lit': ['true', 'false']}},
          {'minecraft:stone', 'minecraft:moss', 'minecraft:door', 'minecraft:apple',
           'minecraft:pear', 'minecraft:gone'})
    v3 = (3, {'minecraft:stone': {}, 'minecraft:moss': {},
              'minecraft:door': {'open': ['true', 'false', 'ajar'], 'lit': ['true', 'false']}},
          {'minecraft:stone', 'minecraft:moss', 'minecraft:door', 'minecraft:apple',
           'minecraft:pear'})
    assert gen_since_data.since([v1, v2, v3]) == {
        'blocks': {'minecraft:moss': 2},
        'block_properties': {'minecraft:door': {'lit': 2}},
        'block_values': {'minecraft:door': {'open': {'ajar': 3}}},
        'names': {'minecraft:moss': 2, 'minecraft:pear': 2},    # not 'gone': 3 dropped it
    }


# --- The data tables ---

def test_data_tables_fit_together():
    assert version.data_problems() == []


def _edit_table(data_dir, name, change):
    path = os.path.join(data_dir, name)
    with open(path) as f:
        table = json.load(f)
    change(table)
    with open(path, 'w') as f:
        json.dump(table, f)


@pytest.fixture
def data_copy(tmp_path):
    dst = str(tmp_path / 'data')
    shutil.copytree(version.DATA_DIR, dst)
    return dst


def test_data_problems_finds_a_stale_table(data_copy):
    _edit_table(data_copy, 'walls.json', lambda t: t.update(game_version='0.1', data_version=1))
    [problem] = version.data_problems(data_copy)
    assert problem.startswith('walls.json is for 0.1 (data version 1)')


def test_data_problems_finds_since_data_not_reaching_the_tables(data_copy):
    def newer(t):
        t.update(game_version='99.1', data_version=NEWER)
    for name in ('blocks.json', 'game.json', 'block_entities.json', 'walls.json',
                 'map_style.json', 'ground.json', 'vines.json', 'heightmaps.json'):
        _edit_table(data_copy, name, newer)
    [problem] = version.data_problems(data_copy)
    assert problem.startswith('since.json covers') and problem.endswith('to 99.1')


def test_mcworld_imports_while_tables_are_regenerated(data_copy):
    # As after tools/gen_game_data.py, before the other generators run.
    def newer(t):
        t.update(game_version='99.1', data_version=NEWER)
    for name in ('blocks.json', 'game.json'):
        _edit_table(data_copy, name, newer)
    # Run a copy of mcworld that reads the edited tables.
    pkg = os.path.join(os.path.dirname(data_copy), 'mcworld')
    shutil.copytree(os.path.join(ROOT, 'src', 'mcworld'), pkg, ignore=shutil.ignore_patterns('data'))
    shutil.move(data_copy, os.path.join(pkg, 'data'))
    out = subprocess.run(
        [sys.executable, '-c', 'import mcworld, mcworld.compat, mcworld.fitting, mcworld.traits\n'
         'print(mcworld.RECOMMENDED_GAME_VERSION, len(mcworld.version.data_problems()))'],
        cwd=os.path.dirname(pkg), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    # block_entities, walls, map_style, ground, vines and heightmaps are out
    # of date, and since.json does not reach 99.1.
    assert out.stdout.split() == ['99.1', '7']


# --- test servers ---

def test_newer_server_jar_picks_the_newest_newer_cached_server(tmp_path, monkeypatch):
    import zipfile
    import mcserver

    def fake(version, dv):
        jar = tmp_path / ('server-%s' % version) / 'server.jar'
        jar.parent.mkdir()
        with zipfile.ZipFile(jar, 'w') as z:
            z.writestr('version.json', json.dumps({'id': version, 'world_version': dv}))
        return str(jar)
    monkeypatch.setattr(mcserver, 'CACHE', str(tmp_path))
    monkeypatch.delenv('MCDUNGEON_NEWER_SERVER_JAR', raising=False)
    fake('old', MIN_DATA_VERSION)
    current = fake('current', RECOMMENDED_DATA_VERSION)
    assert mcserver.newer_server_jar() is None
    fake('next', RECOMMENDED_DATA_VERSION + 10)
    newest = fake('later', RECOMMENDED_DATA_VERSION + 20)
    (tmp_path / 'server-broken').mkdir()
    (tmp_path / 'server-broken' / 'server.jar').write_text('not a jar')
    assert mcserver.newer_server_jar() == newest
    # The environment variable wins, if it names a newer server.
    monkeypatch.setenv('MCDUNGEON_NEWER_SERVER_JAR', str(tmp_path / 'server-next' / 'server.jar'))
    assert mcserver.newer_server_jar() == str(tmp_path / 'server-next' / 'server.jar')
    monkeypatch.setenv('MCDUNGEON_NEWER_SERVER_JAR', current)
    assert mcserver.newer_server_jar() is None


# --- MCDungeon ---

def test_untested_version_waits_for_a_key(world_copy):
    set_level_version(world_copy, NEWER, '99.1')
    env = dict(os.environ, PYTHONUNBUFFERED='1')
    log = os.path.join(os.path.dirname(world_copy), 'out.txt')
    with open(log, 'w') as out:
        proc = subprocess.Popen([sys.executable, 'mcdungeon.py', 'list', world_copy],
                                cwd=ROOT, stdin=subprocess.PIPE, stdout=out,
                                stderr=subprocess.STDOUT, text=True, env=env)
        try:
            deadline = time.time() + 60
            while 'Press Enter' not in open(log).read():
                assert proc.poll() is None, open(log).read()
                assert time.time() < deadline, open(log).read()
                time.sleep(0.2)
            time.sleep(1)
            assert proc.poll() is None                   # still waiting
            proc.communicate('\n', timeout=120)
        finally:
            proc.kill()
    text = open(log).read()
    assert proc.returncode == 0, text
    assert ('WARNING: This world was saved by Minecraft 99.1 (data version %d). MCDungeon '
            'has not been tested with Minecraft versions newer than %s'
            % (NEWER, RECOMMENDED_GAME_VERSION)) in text
    assert 'Scanning world' in text                      # went on after the key


def test_tested_versions_do_not_wait(world_copy):
    code, out = mcdungeon('list', world_copy)
    assert code == 0, out[-2000:]
    assert 'WARNING' not in out and 'Press Enter' not in out


# --- real servers ---


def data_library(world):
    with World(world, readonly=True) as w:
        for cx, cz in w.chunk_positions():
            for be in w.read_chunk(cx, cz).block_entities():
                if be.get('CustomName') == 'MCDungeon Data Library':
                    return (int(be['x']), int(be['y']), int(be['z'])), (cx, cz)
    return None


def add_dungeon(world):
    code, out = mcdungeon('add', world, '4', '4', '2', '--write', '-s', 'versions',
                          '--workers', '1')
    assert code == 0, out[-3000:]
    assert 'Placed 1 dungeons!' in out
    return out


@pytest.mark.server
@pytest.mark.newer_server
def test_dungeon_in_older_world_loads_in_newer_game(tmp_path):
    """A dungeon added to a world of the recommended version loads in a
    newer game, which upgrades the chunks MCDungeon wrote."""
    work = tmp_path / 'server'
    world = str(work / 'world')
    shutil.copytree(FIXTURE, world)
    add_dungeon(world)
    (x, y, z), (cx, cz) = data_library(world)
    with World(world, readonly=True) as w:
        assert w.get_chunk(cx, cz).data_version == MIN_DATA_VERSION
    with MinecraftServer(str(work), level_name='world', jar=newer_server_jar()) as srv:
        srv.command('forceload add %d %d' % (x, z), expect=r'.')
        assert srv.block_is(x, y, z, 'minecraft:chest')
    assert srv.problems() == []


@pytest.mark.server
@pytest.mark.newer_server
def test_dungeon_in_newer_world(tmp_path):
    """A world saved by a newer game than the recommended one: MCDungeon
    warns, adds a dungeon without changing data versions, and the newer
    game loads it."""
    work = tmp_path / 'server'
    world = str(work / 'world')
    shutil.copytree(FIXTURE, world)
    with MinecraftServer(str(work), level_name='world', jar=newer_server_jar(),
                         extra_args=['--forceUpgrade']) as srv:
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    with World(world, readonly=True) as w:
        assert w.untested and w.data_version == jar_data_version(newer_server_jar())
        newer = w.data_version
    out = add_dungeon(world)
    assert ('has not been tested with Minecraft versions newer than %s'
            % RECOMMENDED_GAME_VERSION) in out
    (x, y, z), (cx, cz) = data_library(world)
    with World(world, readonly=True) as w:
        assert w.get_chunk(cx, cz).data_version == newer
    with MinecraftServer(str(work), level_name='world', jar=newer_server_jar()) as srv:
        srv.command('forceload add %d %d' % (x, z), expect=r'.')
        assert srv.block_is(x, y, z, 'minecraft:chest')
        srv.command('data get block %d %d %d' % (x, y, z), expect=r'has the following block data')
        assert 'MCDungeon Data Library' in srv.log[-1]
    assert srv.problems() == []
