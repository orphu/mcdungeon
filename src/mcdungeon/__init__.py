"""MCDungeon: generates dungeons and treasure hunts in Minecraft worlds.

Run it with ``mcdungeon`` (once installed), ``python -m mcdungeon``, or
``python mcdungeon.py`` in a clone of the repository.
"""

import json
import os
import sys

#: The folder MCDungeon's own configs/ and tables/ are in.
HOME = os.path.dirname(os.path.abspath(__file__))

#: Where a file named relative to HOME (configs/default.cfg,
#: tables/items.txt) is looked for, in order, before the current directory.
#: In a PyInstaller build, HOME is inside the bundle, and files in the
#: folder of the executable come first, so they override the built-in ones.
if getattr(sys, 'frozen', False):
    SEARCH = (os.path.dirname(os.path.abspath(sys.executable)), HOME)
else:
    SEARCH = (HOME,)


def find(path, exists=os.path.isfile):
    '''path in the first folder of SEARCH that has it (by the exists test:
    os.path.isfile, or os.path.isdir for a folder), or else path itself,
    relative to the current directory.'''
    for folder in SEARCH:
        found = os.path.join(folder, path)
        if exists(found):
            return found
    return path

#: Counts MCDungeon releases for one Minecraft version: bump it for each
#: release, and reset it to 1 when moving to a new Minecraft version.
RELEASE = 1


def _recommended_game_version():
    # mcworld.RECOMMENDED_GAME_VERSION, read without importing mcworld (and
    # numpy), so packaging tools can read __version__ from this file alone.
    with open(os.path.join(HOME, '..', 'mcworld', 'data', 'blocks.json')) as f:
        return json.load(f)['game_version']


#: <Minecraft version>-<release>, e.g. 26.4-1. The Minecraft part is the
#: recommended version (see mcworld.version).
__version__ = '%s-%d' % (_recommended_game_version(), RELEASE)
