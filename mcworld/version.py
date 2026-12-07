"""The Minecraft versions mcworld works with.

Versions:

* The **minimum** version is the oldest whose worlds mcworld opens. Older
  worlds are refused. It moves up only when a newer version changes
  something mcworld depends on (a breaking change).

* The **recommended** version is the one mcworld's data tables
  (mcworld/data/) come from: every block, item, entity and so on it knows.
  It is read from mcworld/data/blocks.json, so regenerating the tables
  moves it.
  Worlds between the two versions are read and written. Anything written
  into them that their version does not have yet is reported (see
  World.newer_content), using mcworld/data/since.json, which records the
  version each name first appeared in. Worlds newer than the recommended
  version open too, but mcworld has not been tested with them.

mcworld never upgrades or downgrades data: everything it saves keeps the
data version it was read with, and new files get the world's, so the game
upgrades them as it would its own.

What mcworld depends on, and so what sets the minimum (26.3):

* The world layout: dimensions/<namespace>/<name>/{region,entities,poi},
  and game rules in data/minecraft/game_rules.dat.
* level.dat: Data.DataVersion, Data.Version.Name and the Data.spawn
  compound.
* Chunks: top-level xPos/yPos/zPos, Status 'minecraft:full' (status
  from 26.4), sections with block_states and biomes palettes,
  block_entities, Heightmaps and PostProcessing.
* Entity chunks, and items as id, count and data components.
* Map files in data/minecraft/maps/.

To move to a new recommended version, list every version from the minimum
up to it in tools/update_game_data.sh and run it. It does the following:

* Fetch its server
    tools/fetch_server.py VERSION

* Regenerate mcworld/data/
    tools/gen_game_data.py SERVER_JAR
    tools/gen_wall_data.py SERVER_JAR
    tools/gen_block_entity_data.py SERVER_JAR

* Regenerate since.json
    tools/gen_since_data.py MIN_SERVER_JAR SERVER_JAR SERVER_JAR ...

map_style.json, ground.json and vines.json (see mcworld/traits.py) are not
generated yet: they hold what MCDungeon's old materials.cfg said about each
block. Until they are, move their game_version and data_version along by
hand, and add any new blocks.
"""

import json
import os

from .blocks import TABLE_DATA_VERSION, TABLE_GAME_VERSION

#: Oldest game version whose worlds mcworld opens.
MIN_GAME_VERSION = '26.3'
MIN_DATA_VERSION = 5023

#: Game version mcworld's data tables come from (mcworld/data/blocks.json).
RECOMMENDED_GAME_VERSION = TABLE_GAME_VERSION
RECOMMENDED_DATA_VERSION = TABLE_DATA_VERSION

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')


def data_problems(data_dir=DATA_DIR):
    """Why mcworld's data tables do not fit together: a list of messages,
    empty when they do.

    Each table must come from the same game version as blocks.json, and
    since.json must cover every version from the minimum up to it. This is
    not checked on import, because the tools that regenerate the tables
    import mcworld while they are only partly regenerated.
    """
    def load(name):
        with open(os.path.join(data_dir, name)) as f:
            return json.load(f)

    blocks = load('blocks.json')
    want = (blocks['game_version'], blocks['data_version'])
    problems = []
    if blocks['data_version'] < MIN_DATA_VERSION:
        problems.append('blocks.json is for %s (data version %d), older than the minimum, %s (%d)'
                        % (want + (MIN_GAME_VERSION, MIN_DATA_VERSION)))
    for name in ('game.json', 'block_entities.json', 'walls.json', 'map_style.json',
                 'ground.json', 'vines.json'):
        table = load(name)
        got = (table.get('game_version'), table.get('data_version'))
        if got != want:
            problems.append('%s is for %s (data version %s), but blocks.json is for %s (%d)'
                            % ((name,) + got + want))
    versions = [tuple(v) for v in load('since.json')['versions']]
    if not versions or versions[0][1] != MIN_DATA_VERSION or versions[-1] != want:
        problems.append('since.json covers %s, but must go from the minimum, %s, to %s'
                        % (' to '.join(v[0] for v in versions[::max(len(versions) - 1, 1)])
                           or 'nothing', MIN_GAME_VERSION, want[0]))
    return problems
