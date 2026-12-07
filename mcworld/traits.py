"""What MCDungeon knows about blocks beyond their states.

From the tables in mcworld/data/:

* map_style.json -- the character and colour that stand for a block on
  MCDungeon's terminal and HTML maps. A block may have styles for some of
  its states: the first whose ``when`` properties all match is used.
* ground.json -- blocks that are natural ground (terrain), for finding the
  surface of the world under trees, plants and buildings.
* vines.json -- blocks vines can grow on.

These came from MCDungeon's old materials.cfg and are not yet generated
from the game; see mcworld/version.py.
"""

import json
import os

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')


def _load(name):
    with open(os.path.join(_DIR, name)) as f:
        return json.load(f)


_STYLES = _load('map_style.json')['blocks']

#: Blocks that are natural ground.
GROUND_BLOCKS = frozenset(_load('ground.json')['blocks'])

#: Blocks vines can grow on.
VINE_BLOCKS = frozenset(_load('vines.json')['blocks'])

#: Style of a block with no entry in map_style.json.
DEFAULT_STYLE = (' ', 'WHITE')


def map_style(state):
    '''(character, colour name) for a BlockState on MCDungeon's maps.'''
    s = _STYLES.get(state.name)
    if s is None:
        return DEFAULT_STYLE
    for alt in s.get('states', ()):
        if all(state.get(k) == v for k, v in alt['when'].items()):
            return alt['char'], alt['color']
    return s['char'], s['color']
