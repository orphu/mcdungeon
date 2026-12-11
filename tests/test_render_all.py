"""Every room, hall, hall trap, floor, feature, ruin, landmark and shop
renders without error, and the recommended version of the game loads the
result without complaint.

tests/render_all.py does the generating; its config offers every class:

* rooms: all but those other rooms place as their parts (pit levels and
  the blanks), which are rendered through the rooms that place them;
  treasure rooms (``_is_treasureroom``) under [treasure rooms].
* features: stairwells (``_is_stairwell``) under [stairwells], secret
  rooms (``_is_secret``) under [secret rooms], the rest but the entrance
  under [features].
* ruins: entrances (named for it, or used for it in configs/default.cfg)
  under [entrances], the rest under [ruins].
* halls, hall traps, floors and landmarks: all of them.
* shops: all those in tables/shops, through the secret shop.
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT
from mcserver import CACHE, DEFAULT_JAR, MinecraftServer
from mcworld import RECOMMENDED_GAME_VERSION, World

SEED = 'mcdungeon-render-all'
# Chunks generated around spawn in each direction: room for the 20 or so
# dungeons it takes (each has one entrance and one treasure room).
RADIUS = 16
WORLD = os.path.join(CACHE, 'render-all-%s-%s' % (RECOMMENDED_GAME_VERSION, SEED))

# Logged while the server is busy, which it is here.
BUSY = ("Can't keep up",)


def build_world():
    """The world the dungeons go in, made by the recommended server on
    first use and kept in the cache."""
    if not os.path.isdir(WORLD):
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, 'tools', 'make_world.py'),
             RECOMMENDED_GAME_VERSION, str(RADIUS), str(RADIUS), WORLD, SEED],
            capture_output=True, text=True, timeout=1800)
        assert proc.returncode == 0, (proc.stdout + proc.stderr)[-3000:]
    return WORLD


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    if not os.path.isfile(DEFAULT_JAR):
        pytest.skip('The Minecraft %s server is not installed (run tools/fetch_server.py)'
                    % RECOMMENDED_GAME_VERSION)
    work = tmp_path_factory.mktemp('render_all')
    world = str(work / 'world')
    shutil.copytree(build_world(), world)
    report = str(work / 'report.json')
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, 'tests', 'render_all.py'), world, report],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1800,
        env=dict(os.environ, PYTHONHASHSEED='0'))
    out = proc.stdout.replace('\r', '\n') + proc.stderr
    with open(report) as f:
        return str(work), world, proc.returncode, out, json.load(f)


@pytest.mark.server
def test_generates_without_error(rendered):
    _, _, code, out, _ = rendered
    assert code == 0, out[-5000:]
    assert 'Traceback' not in out, out[-5000:]


@pytest.mark.server
@pytest.mark.parametrize('category', ['rooms', 'halls', 'hall_traps', 'floors', 'features',
                                      'ruins', 'landmarks', 'shops'])
def test_everything_rendered(rendered, category):
    report = rendered[4]
    assert report['known'][category]
    missing = set(report['known'][category]) - set(report['rendered'].get(category, []))
    assert sorted(missing) == []


def edited(world, chunks=None):
    """The chunks MCDungeon changed and the game has not saved since
    (MCDungeon asks the game to relight them). Read while the server
    runs, so a chunk that fails to read (half written) counts as edited."""
    out = set()
    with World(world, readonly=True) as w:
        for c in (w.chunk_positions() if chunks is None else chunks):
            try:
                if int(w.read_chunk(*c).root.get('isLightOn', 1)) == 0:
                    out.add(c)
            except Exception:
                out.add(c)
    return out


@pytest.mark.server
def test_server_loads_everything(rendered):
    """The recommended version of the game loads, relights and saves
    every chunk MCDungeon changed, without logging a warning or error."""
    import make_world
    work, world, code, out, _ = rendered
    assert code == 0, out[-3000:]
    srv_dir = os.path.join(work, 'server')
    shutil.copytree(world, os.path.join(srv_dir, 'world'))
    chunks = edited(world)
    assert len(chunks) > 100
    xs = [c[0] for c in chunks]
    zs = [c[1] for c in chunks]
    with MinecraftServer(srv_dir, level_name='world', jar=DEFAULT_JAR) as srv:
        for box in make_world.tiles(min(xs), min(zs), max(xs), max(zs)):
            todo = chunks & make_world.chunks_in(box)
            if not todo:
                continue
            srv.command('forceload add ' + make_world.blocks(box),
                        expect=r'[Mm]arked|force loaded')
            for _ in range(300):
                srv.command('save-all flush', expect=r'Saved the game', timeout=600)
                todo = edited(srv.world_dir, todo)
                if not todo:
                    break
            assert sorted(todo) == []
            srv.command('forceload remove ' + make_world.blocks(box),
                        expect=r'[Uu]nmarked|no longer')
    assert [p for p in srv.problems() if not any(b in p for b in BUSY)] == []
    assert edited(os.path.join(srv_dir, 'world')) == set()
