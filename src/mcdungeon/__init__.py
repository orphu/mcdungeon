"""MCDungeon: generates dungeons and treasure hunts in Minecraft worlds.

Run it with ``mcdungeon`` (once installed), ``python -m mcdungeon``, or
``python mcdungeon.py`` in a clone of the repository.
"""

import json
import os

#: The folder MCDungeon's own configs/ and tables/ are in. A file named
#: relative to it (configs/default.cfg, tables/items.txt) is looked for
#: here first, then in the current directory.
HOME = os.path.dirname(os.path.abspath(__file__))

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
