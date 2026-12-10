"""End-to-end: MCDungeon generates a dungeon into a world of the minimum
Minecraft version (the fixture)."""

import os
import re

import pytest

from conftest import mcdungeon
from mcserver import MinecraftServer
from mcworld import RECOMMENDED_GAME_VERSION, World

STILL_ENTITIES = ('minecraft:item_frame', 'minecraft:glow_item_frame',
                  'minecraft:painting', 'minecraft:armor_stand')


@pytest.fixture(scope='module')
def generated(tmp_path_factory):
    import shutil
    from conftest import FIXTURE
    work = tmp_path_factory.mktemp('gen')
    world = str(work / 'world')
    shutil.copytree(FIXTURE, world)
    code, out = mcdungeon('add', world, '4', '4', '2', '--write', '-s', 'pytest', '--workers', '1')
    assert code == 0, out[-3000:]
    assert 'Placed 1 dungeons!' in out
    return str(work), world, out


def data_library(world):
    with World(world, readonly=True) as w:
        for cx, cz in w.chunk_positions():
            for be in w.read_chunk(cx, cz).block_entities():
                if be.get('CustomName') == 'MCDungeon Data Library':
                    return int(be['x']), int(be['y']), int(be['z'])
    return None


def test_dungeon_written(generated):
    _, world, out = generated
    pos = data_library(world)
    assert pos is not None
    with World(world, readonly=True) as w:
        assert w.get_block(*pos).name == 'minecraft:chest'
        assert w.get_game_rule('command_block_output') is False
        # Edited chunks ask the game to relight them.
        assert w.get_chunk(pos[0] >> 4, pos[2] >> 4).root['isLightOn'] == 0


def test_block_entities_fit_their_blocks(generated):
    """Every block entity MCDungeon wrote is the kind its block has (the
    game refuses any other)."""
    from mcworld.blocks import block_entity_type
    _, world, _ = generated
    checked = 0
    with World(world, readonly=True) as w:
        for cx, cz in edited_chunks(world):
            for be in w.read_chunk(cx, cz).block_entities():
                pos = (int(be['x']), int(be['y']), int(be['z']))
                block = w.get_block(*pos).name
                assert block_entity_type(block) == str(be['id']), (pos, block, str(be['id']))
                checked += 1
    assert checked > 10


def test_block_entity_fits():
    from mcdungeon.dungeon import block_entity_fits
    assert block_entity_fits('minecraft:chest', 'minecraft:chest') == 'minecraft:chest'
    assert block_entity_fits('minecraft:chest', 'minecraft:trapped_chest') == \
        'minecraft:trapped_chest'
    assert block_entity_fits('minecraft:sign', 'minecraft:oak_wall_hanging_sign') == \
        'minecraft:hanging_sign'
    assert block_entity_fits('minecraft:mob_spawner', 'minecraft:spawner') == \
        'minecraft:mob_spawner'
    # Built over
    assert block_entity_fits('minecraft:command_block', 'minecraft:chiseled_stone_bricks') is None
    assert block_entity_fits('minecraft:skull', 'minecraft:air') is None
    assert block_entity_fits('minecraft:mob_spawner', 'minecraft:chest') is None


def test_list_finds_the_dungeon(generated):
    _, world, _ = generated
    code, out = mcdungeon('list', world, '--workers', '1')
    assert code == 0, out[-2000:]
    pos = data_library(world)
    assert re.search(r'\|\s+%d %d \|' % (pos[0], pos[2]), out), out[-2000:]
    # It lists the version that made the dungeon.
    assert re.search(r'\| +%s-\d+ \|' % re.escape(RECOMMENDED_GAME_VERSION), out), out[-2000:]


def test_version_is_minecraft_version_and_release():
    """<Minecraft version>-<release>, the Minecraft part being the version
    mcworld targets."""
    code, out = mcdungeon('--version')
    assert code == 0, out
    assert re.search(r'^mcdungeon\.py %s-[1-9]\d*$' % re.escape(RECOMMENDED_GAME_VERSION), out, re.M), out


def test_no_command_prints_usage():
    code, out = mcdungeon()
    assert code == 2, out
    assert 'usage:' in out and 'the following arguments are required: command' in out, out
    assert 'Traceback' not in out


def test_region_and_poi_output(generated, tmp_path):
    """WorldGuard regions cover the dungeon's chunks over the whole world
    height; the Overviewer POI list names it."""
    import yaml
    _, world, _ = generated
    regions = str(tmp_path / 'regions.yml')
    code, out = mcdungeon('genregions', world, '--regionfile', regions, '--workers', '1')
    assert code == 0, out[-2000:]
    with open(regions) as f:
        data = yaml.safe_load(f)
    ours = {k: v for k, v in data['regions'].items() if k.startswith('mcd_')}
    assert len(ours) == 1
    region = list(ours.values())[0]
    assert region['min']['y'] == -64.0 and region['max']['y'] == 319.0
    x, y, z = data_library(world)
    assert region['min']['x'] <= x < region['max']['x']
    assert region['min']['z'] <= z < region['max']['z']
    assert region['max']['x'] - region['min']['x'] == 4 * 16

    code, out = mcdungeon('genpoi', world, '--workers', '1')
    assert code == 0, out[-2000:]
    assert "{'id':'MCDungeon'," in out, out[-2000:]
    # The marker is where the exit portal leads
    from mcdungeon import utils
    with World(world, readonly=True) as w:
        info = utils.decodeDungeonInfo(w.block_entity(x, y, z))
    px = info['position'].x + info['portal_exit'].x
    pz = info['position'].z + info['portal_exit'].z
    assert "'x':%d," % px in out and "'z':%d," % pz in out


def edited_chunks(world):
    with World(world, readonly=True) as w:
        return sorted((cx, cz) for cx, cz in w.chunk_positions()
                      if int(w.read_chunk(cx, cz).root.get('isLightOn', 1)) == 0)


def contents(world, chunks):
    """What MCDungeon put in the chunks: block entities and their items,
    spawned mobs, sign text and entities."""
    out = {}
    with World(world, readonly=True) as w:
        for cx, cz in chunks:
            for be in w.read_chunk(cx, cz).block_entities():
                key = ('block entity', str(be['id']), int(be['x']), int(be['y']), int(be['z']))
                out[key] = (
                    [(int(i['Slot']), str(i['id']), int(i['count']),
                      sorted(i.get('components', {}).keys())) for i in be.get('Items', [])],
                    str(be.get('SpawnData', {}).get('entity', {}).get('id', '')),
                    [str(m) for m in be.get('front_text', {}).get('messages', [])])
            for e in w.entities(cx, cz):
                # Mobs and dropped things move, burn and despawn once the
                # game runs; compare the entities that stay put.
                if str(e['id']) not in STILL_ENTITIES:
                    continue
                pos = tuple(round(float(v), 2) for v in e['Pos'])
                out[('entity', str(e['id'])) + pos] = (
                    str(e.get('CustomName', '')), str(e.get('Item', {}).get('id', '')),
                    str(e.get('variant', '')))
    return out


@pytest.mark.server
def test_server_loads_generated_dungeon(generated):
    """The game loads and re-saves every chunk MCDungeon wrote, without
    complaint, and keeps everything MCDungeon put there."""
    work, world, _ = generated
    import shutil
    srv_dir = os.path.join(work, 'server')
    shutil.copytree(world, os.path.join(srv_dir, 'world'))
    pos = data_library(world)
    chunks = edited_chunks(world)
    assert chunks
    xs = [c[0] for c in chunks]
    zs = [c[1] for c in chunks]
    with MinecraftServer(srv_dir, level_name='world') as srv:
        srv.command('forceload add %d %d %d %d' % (min(xs) * 16, min(zs) * 16,
                                                   max(xs) * 16 + 15, max(zs) * 16 + 15),
                    timeout=300)
        assert srv.block_is(*pos, 'minecraft:chest')
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    problems = srv.problems()
    assert problems == []

    saved = os.path.join(srv_dir, 'world')
    assert edited_chunks(saved) == []          # the game relit and re-saved them all
    before = contents(world, chunks)
    after = contents(saved, chunks)
    assert len(before) > 10
    assert [k for k in before if k not in after] == []
    assert {k: (before[k], after[k]) for k in before if before[k] != after[k]} == {}

    # The data library still reads back after the game re-saved it.
    from mcdungeon import utils
    with World(saved, readonly=True) as w:
        info = utils.decodeDungeonInfo(w.block_entity(*pos))
    assert info['levels'] == 2 and info['xsize'] == 4
