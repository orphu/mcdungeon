"""--html writes a working map: one page with every level of the dungeon."""

import json
import os
import re
import shutil
import subprocess

import pytest

from conftest import FIXTURE, mcdungeon


@pytest.fixture(scope='module')
def page(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('html')
    world = str(tmp / 'world')
    shutil.copytree(FIXTURE, world)
    maps = tmp / 'maps'
    maps.mkdir()
    code, out = mcdungeon('add', world, '4', '4', '2', '--html', str(maps / '__DUNGEON__'),
                          '-s', 'html', '--workers', '1')
    assert code == 0, out[-3000:]
    pages = os.listdir(str(maps))
    assert len(pages) == 1 and pages[0].endswith('.html')
    with open(str(maps / pages[0]), encoding='utf-8') as f:
        return f.read()


def test_map_shows_every_level(page):
    d = json.loads(re.search(r'const D = (\{.*?\});\n', page).group(1).replace('<\\/', '</'))
    assert (d['width'], d['height']) == (64, 64)
    assert len(d['levels']) == 2
    for cells in d['levels']:
        assert len(cells) == 64 * 64
        shown = [v for v in cells if v >= 0]
        assert len(shown) > 0.5 * len(cells)
        # It looks through the ceiling: wall tops, and floors further down.
        depths = {v & 63 for v in shown}
        assert 0 in depths and max(depths) >= 3
    # Chests and spawners say what they hold.
    tips = [t[0] for level in d['contents'] for t in level.values()]
    assert 'Chest:' in tips and 'Spawner:' in tips


def test_map_script_runs(page, tmp_path):
    """The page's script parses (checked with node, if it is installed)."""
    node = shutil.which('node')
    if node is None:
        pytest.skip('node is not installed')
    script = tmp_path / 'map.js'
    script.write_text(page.split('<script>', 1)[1].split('</script>', 1)[0])
    proc = subprocess.run([node, '--check', str(script)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
