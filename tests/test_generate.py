"""End-to-end: MCDungeon generates a dungeon into a Minecraft 26.3 world."""

import os
import re
import subprocess
import sys

import pytest

from conftest import ROOT
from mcserver import MinecraftServer
from mcworld import BlockState, World

# Messages about block entity and entity *contents* (items, spawner data,
# signs, paintings), which still use the Minecraft 1.12 layout until those
# are converted. Block and chunk problems are never tolerated.
PENDING_CONTENT_CONVERSION = (
    'Serialization errors', 'Failed to decode value', 'Failed to read field',
    'Skipping block entity with invalid type', 'Block-attached entity at invalid position',
    'Skipping Entity with id',
)
BENIGN = ('OFFLINE', 'online-mode', 'make no attempt', 'hackers', 'codename')


def mcdungeon(*args):
    proc = subprocess.run([sys.executable, 'mcdungeon.py'] + list(args), cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=600)
    return proc.returncode, proc.stdout.replace('\r', '\n') + proc.stderr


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


def test_list_finds_the_dungeon(generated):
    _, world, _ = generated
    code, out = mcdungeon('list', world, '--workers', '1')
    assert code == 0, out[-2000:]
    pos = data_library(world)
    assert re.search(r'\|\s+%d %d \|' % (pos[0], pos[2]), out), out[-2000:]


@pytest.mark.server
def test_server_loads_generated_dungeon(generated):
    work, world, _ = generated
    import shutil
    srv_dir = os.path.join(work, 'server')
    shutil.copytree(world, os.path.join(srv_dir, 'world'))
    pos = data_library(world)
    with MinecraftServer(srv_dir, level_name='world') as srv:
        assert srv.block_is(*pos, 'minecraft:chest')
    problems = [p for p in srv.problems() if not any(b in p for b in BENIGN)]
    unexpected = [p for p in problems if not any(c in p for c in PENDING_CONTENT_CONVERSION)]
    assert unexpected == []
