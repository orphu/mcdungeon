import json
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))

from mcserver import server_jar  # noqa: E402

FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'world-26.3')
OVERWORLD = os.path.join('dimensions', 'minecraft', 'overworld')


@pytest.fixture(scope='session')
def manifest():
    """What tools/make_fixtures.py placed in the fixture world."""
    with open(FIXTURE + '.json') as f:
        return json.load(f)


@pytest.fixture
def world_copy(tmp_path):
    """A writable copy of the fixture world."""
    dst = tmp_path / 'world'
    shutil.copytree(FIXTURE, dst)
    return str(dst)


def pytest_collection_modifyitems(config, items):
    if server_jar():
        return
    skip = pytest.mark.skip(reason='Minecraft server jar not available '
                                   '(run tools/fetch_server.py)')
    for item in items:
        if 'server' in item.keywords:
            item.add_marker(skip)
