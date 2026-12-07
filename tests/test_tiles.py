"""HTML maps: tile images named after 26.3 blocks, and the pages that use
them."""

import os
import re
import shutil
from urllib.parse import unquote

from conftest import FIXTURE, ROOT, mcdungeon

os.chdir(ROOT)

import materials  # noqa: E402
import tiles  # noqa: E402
from mcworld import BlockState  # noqa: E402
from mcworld.blocks import _BLOCKS  # noqa: E402

TILES = os.path.join(ROOT, 'd')


def test_tiles_are_named_after_real_block_states():
    names = sorted(os.listdir(TILES))
    assert 'blank.png' in names
    index = tiles.index(TILES)
    assert sum(len(v) for v in index.values()) == len(names) - 1
    for block, choices in index.items():
        assert block in _BLOCKS, block
        # Every block with variants also has its plain tile
        assert {} in [p for p, _ in choices], block
        for props, f in choices:
            # The properties are the block's own, with values it can take
            state = BlockState(block).with_properties(**props)
            assert dict(state.properties).items() >= props.items(), f


def test_best_tile_for_a_state():
    stairs = materials.get('minecraft:oak_stairs[facing=east]')
    assert tiles.tile(stairs.with_props({'facing': 'east'}), TILES) == 'oak_stairs.png'
    assert (tiles.tile(stairs.with_props({'facing': 'north', 'half': 'top'}), TILES)
            == 'oak_stairs[facing=north,half=top].png')
    # No tile for west and upside down: the west tile beats the plain one
    assert (tiles.tile(stairs.with_props({'facing': 'west', 'half': 'top'}), TILES)
            == 'oak_stairs[facing=west,half=bottom].png')
    wire = BlockState.parse('minecraft:redstone_wire[power=12]')
    assert tiles.tile(wire, TILES) == 'redstone_wire[power=12].png'
    assert tiles.tile(materials.get('minecraft:stone').state, TILES) == 'stone.png'
    assert tiles.tile(BlockState('minecraft:deepslate_bricks'), TILES) is None


def test_cells():
    cell = tiles.cell(materials.get('minecraft:stone'))
    assert cell == '<td><img src="d/stone.png" alt="" title="stone"></td>'
    # Brackets in tile names are escaped in the page
    stairs = materials.get('minecraft:oak_stairs[facing=east]')
    assert 'src="d/oak_stairs%5Bfacing%3Dnorth%2Chalf%3Dtop%5D.png"' in tiles.cell(
        stairs, stairs.with_props({'facing': 'north', 'half': 'top'}))
    # No tile: the map character in the game's map colour for the block
    mat = materials.get('minecraft:deepslate_bricks')
    assert tiles.cell(mat) == ('<td class="n" style="color:%s" title="deepslate_bricks">%s</td>'
                               % (mat.rgb, mat.char))
    # ... or a terminal colour if the game draws nothing for it.
    mat = materials.get('minecraft:activator_rail')
    assert mat.rgb is None and materials.HTML_COLORS[mat.color_name] in tiles.cell(mat)


def test_materials_used_by_mcdungeon_mostly_have_tiles():
    '''Most blocks the dungeon code places by name have a tile.'''
    import glob
    used = set()
    for f in glob.glob(os.path.join(ROOT, '*.py')):
        with open(f) as fh:
            used |= set(re.findall(r"materials\.get\('([^']+)'\)", fh.read()))
    mats = [materials.get(u) for u in used]
    with_tile = [m for m in mats if tiles.tile(m.state, TILES)]
    assert len(mats) > 200
    assert len(with_tile) > 0.85 * len(mats)


def test_html_map(tmp_path):
    world = str(tmp_path / 'world')
    shutil.copytree(FIXTURE, world)
    out_base = str(tmp_path / 'maps' / '__DUNGEON__')
    os.makedirs(os.path.dirname(out_base))
    code, out = mcdungeon('add', world, '4', '4', '2', '--html', out_base, '-s', 'html',
                          '--workers', '1')
    assert code == 0, out[-3000:]
    pages = sorted(os.listdir(str(tmp_path / 'maps')))
    assert len(pages) == 2 and all(p.endswith(('-1.html', '-2.html')) for p in pages)
    with open(str(tmp_path / 'maps' / pages[0])) as f:
        html = f.read()
    srcs = re.findall(r'<img src="d/([^"]+)"', html)
    cells = html.count('<td')
    assert cells == 4 * 16 * 4 * 16
    assert len(set(srcs)) > 5
    for src in set(srcs):
        assert os.path.isfile(os.path.join(TILES, unquote(src))), src
    # The level is walled and floored with tiles, not blanks
    assert srcs.count('blank.png') < len(srcs) / 2
