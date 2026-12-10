import json
import os
import shutil
import subprocess
import sys

import pytest

# src/ and tools/ are on sys.path (see pytest's pythonpath in pyproject.toml).
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The mcdungeon package: its configs/ and tables/.
PACKAGE = os.path.join(ROOT, 'src', 'mcdungeon')
# For Python run in a subprocess: finds the code in src/.
ENV = dict(os.environ, PYTHONPATH=os.path.join(ROOT, 'src'))

from mcserver import RECOMMENDED_GAME_VERSION, newer_server_jar, server_jar  # noqa: E402

# The test world: a world of the minimum version, made by tools/make_fixtures.py.
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'world-min')
OVERWORLD = os.path.join('dimensions', 'minecraft', 'overworld')


@pytest.fixture(scope='session')
def manifest():
    """What tools/make_fixtures.py placed in the fixture world."""
    with open(FIXTURE + '.json') as f:
        return json.load(f)


def mcdungeon(*args):
    """Run mcdungeon.py; returns (exit code, everything it printed)."""
    proc = subprocess.run([sys.executable, 'mcdungeon.py'] + list(args), cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=900)
    return proc.returncode, proc.stdout.replace('\r', '\n') + proc.stderr


@pytest.fixture(scope='session')
def terrain_world():
    """(path, manifest) of the terrain world tools/make_terrain.py builds
    with the server (built on first use, then kept in the cache). Tests
    using it need the server: mark them ``server``."""
    import make_terrain
    return make_terrain.CACHE, make_terrain.load()


@pytest.fixture
def world_copy(tmp_path):
    """A writable copy of the fixture world."""
    dst = tmp_path / 'world'
    shutil.copytree(FIXTURE, dst)
    return str(dst)


def pytest_collection_modifyitems(config, items):
    skips = []
    if not server_jar():
        skips.append(('server', pytest.mark.skip(
            reason='Minecraft server jar not available (run tools/fetch_server.py)')))
    if not newer_server_jar():
        skips.append(('newer_server', pytest.mark.skip(
            reason='No Minecraft server newer than %s (run tools/fetch_server.py with a '
            'newer version, or set MCDUNGEON_NEWER_SERVER_JAR)' % RECOMMENDED_GAME_VERSION)))
    for item in items:
        for marker, skip in skips:
            if marker in item.keywords:
                item.add_marker(skip)
