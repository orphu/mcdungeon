"""What MCDungeon knows about blocks beyond their states.

From tables in mcworld/data/ that are generated from the game:

* map_style.json -- the character and colour that stand for a block state
  on MCDungeon's maps. The colour is the one the game draws the block in
  on its own maps ("rgb", None where it draws nothing), and the closest of
  the 16 terminal colours. tools/gen_block_traits.py.
* vines.json -- the faces of a block state vines can attach to: by the
  game's rule, its full faces. tools/gen_block_traits.py.
* heightmaps.json -- the heightmaps of a finished chunk each block state
  counts in, by the game's rules (Heightmap.Types). A column's height is
  one above its highest block that counts. tools/gen_block_traits.py.
* ground.json -- blocks that are natural ground (terrain), for finding the
  surface of the world under trees, plants and buildings: the full cubes
  the game generates as bare terrain. tools/gen_ground_data.py.

map_style.json, vines.json and heightmaps.json give each block a value, then the states
that differ: the first entry of "states" whose "when" properties all match
the state wins.
"""

import json
import os

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')


def _load(name, part='blocks'):
    with open(os.path.join(_DIR, name)) as f:
        return json.load(f)[part]


_STYLES = _load('map_style.json')
_VINES = _load('vines.json')
_HEIGHTMAPS = _load('heightmaps.json')

#: The heightmaps the game keeps in a finished chunk.
HEIGHTMAP_TYPES = tuple(_load('heightmaps.json', 'types'))

#: Blocks that are natural ground.
GROUND_BLOCKS = frozenset(_load('ground.json'))

#: Style of a block with no entry in map_style.json.
DEFAULT_STYLE = (' ', 'WHITE', None)

#: Every face of a block.
FACES = frozenset(('down', 'up', 'north', 'south', 'west', 'east'))

_NO_FACES = frozenset()


def _for_state(entry, state):
    for alt in entry.get('states', ()):
        if all(state.get(k) == v for k, v in alt['when'].items()):
            return alt
    return entry


def map_style(state):
    '''(character, terminal colour name, "#rrggbb" or None) for a
    BlockState on MCDungeon's maps.'''
    s = _STYLES.get(state.name)
    if s is None:
        return DEFAULT_STYLE
    s = _for_state(s, state)
    return s['char'], s['color'], s.get('rgb')


_faces = {}


def vine_faces(state):
    '''The faces of a BlockState vines can attach to (its full faces), a
    frozenset of 'down', 'up', 'north', 'south', 'west' and 'east'.'''
    out = _faces.get(state)
    if out is None:
        v = _VINES.get(state.name)
        out = frozenset(_for_state(v, state)['faces']) if v else _NO_FACES
        _faces[state] = out
    return out


_heightmap_types = {}


def heightmap_types(state):
    '''The heightmaps (of HEIGHTMAP_TYPES) a BlockState counts in, a
    frozenset.'''
    out = _heightmap_types.get(state)
    if out is None:
        h = _HEIGHTMAPS.get(state.name)
        out = frozenset(_for_state(h, state)['types']) if h else _NO_FACES
        _heightmap_types[state] = out
    return out
