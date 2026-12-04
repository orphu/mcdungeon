"""The Minecraft versions mcworld works with.

Versions:

* The **minimum** version is the oldest whose worlds mcworld opens. Older
  worlds are refused. It moves up only when a newer version changes
  something mcworld depends on (a breaking change).

* The **recommended** version is the one mcworld's data tables
  (mcworld/data/) come from: every block, item, entity and so on it knows.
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

To move to a new recommended version: fetch its server
(tools/fetch_server.py VERSION), regenerate mcworld/data/ with
tools/gen_game_data.py, tools/gen_wall_data.py and
tools/gen_block_entity_data.py, regenerate since.json with
tools/gen_since_data.py over every version from the minimum up, update the
constants here, and check for names Mojang renamed or removed since the
minimum: older worlds still contain them.
"""

from .blocks import TABLE_DATA_VERSION, TABLE_GAME_VERSION

#: Oldest game version whose worlds mcworld opens.
MIN_GAME_VERSION = '26.3'
MIN_DATA_VERSION = 5023

#: Game version mcworld's data tables come from.
RECOMMENDED_GAME_VERSION = '26.3'
RECOMMENDED_DATA_VERSION = 5023

assert MIN_DATA_VERSION <= RECOMMENDED_DATA_VERSION
assert (TABLE_GAME_VERSION, TABLE_DATA_VERSION) == \
    (RECOMMENDED_GAME_VERSION, RECOMMENDED_DATA_VERSION), \
    'mcworld/data/blocks.json is for %s (%d), but the recommended version is %s (%d)' % (
        TABLE_GAME_VERSION, TABLE_DATA_VERSION,
        RECOMMENDED_GAME_VERSION, RECOMMENDED_DATA_VERSION)
