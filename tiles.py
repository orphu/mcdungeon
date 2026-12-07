'''Tile images for MCDungeon's HTML maps.

The tiles live in d/, named after blocks: "oak_stairs.png" shows any state
of the block; "oak_stairs[facing=west,half=bottom].png" shows states with
those properties. tile() picks the image that best matches a block state.
Blocks with no image at all are drawn as a cell holding the material's
map character, in the colour the game draws the block on its own maps.
'''

import os
import sys
from urllib.parse import quote

TILE_DIR = 'd'
BLANK = 'blank.png'

# Properties that change how a block looks from above the most.
_WEIGHTS = {'facing': 3, 'axis': 3, 'rotation': 3, 'shape': 2, 'face': 2, 'hinge': 2,
            'type': 2, 'half': 1}

_index = {}


def _folder():
    for base in (sys.path[0], os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        path = os.path.join(base, TILE_DIR)
        if os.path.isfile(os.path.join(path, BLANK)):
            return path
    return None


def index(folder=None):
    '''{block name: [(properties, file)]} for the tiles in ``folder``.'''
    folder = folder or _folder()
    if folder in _index:
        return _index[folder]
    out = {}
    for f in os.listdir(folder) if folder else ():
        if not f.endswith('.png') or f == BLANK:
            continue
        stem = f[:-4]
        props = {}
        if stem.endswith(']') and '[' in stem:
            stem, rest = stem[:-1].split('[', 1)
            props = dict(p.split('=', 1) for p in rest.split(','))
        out.setdefault('minecraft:' + stem, []).append((props, f))
    _index[folder] = out
    return out


def _score(tile_props, state_props):
    score = 0
    for k, v in tile_props.items():
        w = _WEIGHTS.get(k, 1)
        score += w if state_props.get(k) == v else -w
    return score


def tile(state, folder=None):
    '''The tile file for a block state, or None if the block has none.'''
    choices = index(folder).get(state.name)
    if not choices:
        return None
    props = dict(state.properties)
    return max(choices, key=lambda c: (_score(c[0], props), -len(c[0]), c[1]))[1]


def cell(mat, state=None, folder=None):
    '''The HTML table cell for a material (as placed, in ``state``).'''
    state = state if state is not None else mat.state
    f = tile(state, folder)
    if f is not None:
        return '<td><img src="%s/%s" alt="" title="%s"></td>' % (
            TILE_DIR, quote(f), state.name.split(':', 1)[1])
    char = (getattr(mat, 'char', ' ') or ' ').replace('&', '&amp;').replace('<', '&lt;')
    color = getattr(mat, 'rgb', None)
    if not color:
        import materials
        color = materials.HTML_COLORS.get(getattr(mat, 'color_name', 'WHITE'), '#ffffff')
    return '<td class="n" style="color:%s" title="%s">%s</td>' % (
        color, state.name.split(':', 1)[1], char)


def blank():
    return '<td><img src="%s/%s" alt=""></td>' % (TILE_DIR, BLANK)


# Styles for the map table: tiles are 12 pixels square; cells without a
# tile show the block's map character on black.
STYLE = '''<style>
table.map td { width: 12px; height: 12px; padding: 0; }
table.map img { display: block; width: 12px; height: 12px; }
table.map td.n { background: #000; font: bold 10px/12px monospace;
                 text-align: center; overflow: hidden; }
</style>'''
