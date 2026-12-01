# Please note: This project is not under active development and the last supported version is Minecraft 1.12. See the issue queue for more information.

#MCDungeon#

MCDungeon will create a procedurally generated dungeon in a preexisting
Minecraft map. It is not yet feature complete, but can already generate
dungeons with quite a bit of variety. 

Website: http://mcdungeon.bubblemod.org

Documentation: http://mcdungeon-docs.bubblemod.org

##CURRENT FEATURES:##

   * Automatically finds a good location on a map based on range, size, and
     depth parameters. Can detect player structures and try not to overwrite
     them. Avoids placing dungeons in the middle of the ocean.

   * Dungeons can be removed from a map later and the landscape allowed to
     regenerate. 

   * Dungeons can be regenerated in place with a new layout, mobs, and 
     treasure.

   * Can generate multiple dungeons in a map, or try to fill the map with as
     many dungeons as possible.

   * Generates room layouts based on a random weighted selection
     of rooms. Rooms are filled with random hallways, floors, room
     features, and ruins on the surface, all of which are configurable.

   * The density and placement of doors, portcullises, and torches are 
     configurable. Option to place fewer torches as levels go down. Less 
     light == more danger!

   * A "fill caves" mode that will fill in nearby natural caves (and the
     water and lava aquifers leave in them) with stone and deepslate, in an
     attempt to concentrate random monster spawns inside the dungeon.

   * Entrances, treasure hunt landmarks, dungeon names, vines and snow
     follow the biome. Configs name biomes and biome tags (`desert`,
     `#is_badlands`) as Minecraft does.

   * Places stairwells between levels, and a random entrance with a
     spiraling staircase. Some entrances have a configurable height so it 
     can be seen from far away.

   * Places chests with loot around the dungeon in (probably) hard
     to reach places. An arbitrary number of loot tables can be configured
     to provide variety. The density of chests is configurable. Custom
     potions, magic items, and armor. The heads of legendary adventurers. 

   * Places mob spawners throughout the dungeon. These will likely be near
     chests, but not always. Mob types are configurable. The density of
     spawners is configurable. Some 'non-standard' mobs are available.
     Custom mob spawners can be created with an NBT editor.

   * Optional in-game maps of dungeons.

   * Random placement of secret traps and puzzles. Some traps and the exit
     portal use command blocks: on a server, set `enable-command-block=true`
     in `server.properties` for them to work. (They always work in single
     player.)

   * Output floor maps to a terminal with color on ANSI systems.

   * Output entire dungeon maps to HTML. The pages show tiles from the `d`
     folder, so keep a copy of it next to them. Blocks without a tile are
     shown with their terminal map character.

##TODO##

   * More room, hall, floor, feature, and ruin types.
   * More traps!
   * Harder hard mode!
   * More stuff as Minecraft evolves!

##QUICK START##

   The stand-alone versions for Windows and OS X, include a 
   "launcher" script that will run in interactive mode. For advanced
   usage, run the mcdungeon executable from the command line like
   the python version. 

   List available subcommands and options:

   ```
   $ python mcdungeon.py --help
   $ ./mcdungeon --help
   ```

   Help on a specific subcommand:

   ```
   $ python mcdungeon.py <subcommand> --help
   $ ./mcdungeon <subcommand> --help
   ```

##PYTHON REQUIREMENTS##

   * Python 3.11 or newer (tested with 3.11 and 3.13)
   * numpy
   * pyyaml
   * nbt2yaml

   Install them with:

   ```
   $ python3 -m pip install -r requirements.txt
   ```

##PYTHON EXAMPLES##

   These also work for the stand-alone version. Just replace 
   "python mcdungeon.py" with "mcdungeon"

   ```
   $ python mcdungeon.py interactive
   ```

   Run in interactive mode. From here you can add, list, delete or regenerate
   dungeons.

   ```
   $ python mcdungeon.py add Dungeon 5 4 3 --term 1
   ```

   Load a world named 'Dungeon', generate a 5x4x3 dungeon layout
   (5 rooms E/W, 4 rooms N/S, and 3 levels deep) and display
   the results in a terminal window. (In color on ANSI terminals
   only. Sorry Windows) The world files will not be modified, but
   are required. Basically a "dry run."

   ```
   $ python mcdungeon.py add Dungeon 4-6 4-6 5-8 -n 5 --write
   ```

   Generate five random dungeons between the sizes of 4x4x5 and 6x6x8
   and save them to the world.

##EXAMPLE CONFIGURATIONS##

   Several example configs are included. These can be copied and/or modifed
   to suit your own tastes.

   * default.cfg
   
     A little of everything. This one is heavily commented. If you want to
     know what a config option does, look here.

   * more_mobs.cfg
 
     This produces maps that are the same as the default, but with
     more types of monsters and more spawners.

   * caverns.cfg   

     Mostly cavern type rooms. Very few "dungeon" looking rooms
     except the treasure chambers. It's a bit like exploring caves
     with the occasional dungeon room.

   * maze.cfg 

     Basically bumps up the number of corridor type rooms and the
     number of loops the dungeon layout has. You'll end up with
     fewer rooms and lots of twisty halls to get lost in. 

   * easy_mode.cfg 

     Better treasure, fewer monsters and traps. Easier dungeon layout
     (very linear) and maps of every level.

   * hard_mode.cfg

     Less treasure in upper levels, more confusing dungeon layout
     (lots of loops) more monster spawners. Hidden spawners. Creepers
     are more common. Buffed monster spawners. No maps. It also
     fills in all the surrounding underground caves so that monsters
     spawn inside the dungeon much more frequently. No exit portals.

##DEVELOPMENT##

   MCDungeon is being moved to Minecraft 26.3. The new world layer lives in
   the `mcworld` package; it reads and writes 26.3 worlds only.

   Install the development requirements and run the tests:

   ```
   $ python3 -m pip install -r requirements-dev.txt
   $ python3 -m pytest
   ```

   Some tests start a real Minecraft 26.3 server to check that worlds written
   by `mcworld` load correctly. They are skipped unless the server jar is
   installed. To install it (this accepts Mojang's EULA,
   https://aka.ms/MinecraftEULA, for local test use):

   ```
   $ python3 tools/fetch_server.py
   ```

   The jar is stored in `~/.cache/mcdungeon-dev/`; set `MCDUNGEON_SERVER_JAR`
   to use another copy. Java 25 or newer is required.

   Other tools:

   * `tools/make_fixtures.py` rebuilds the test world in `tests/fixtures/`.
   * `tools/make_terrain.py` builds a world of real terrain (deserts,
     jungles, snow, oceans, rivers and the deep caves under them) for the
     terrain tests. It is too big to commit, so the tests build it on first
     use and keep it in `~/.cache/mcdungeon-dev/`.
   * `tools/gen_game_data.py` regenerates `mcworld/data/` (tables of blocks,
     items, enchantments and other game registries) from the server jar.
   * `tools/legacy_block_map.py` and `tools/convert_materials.py` record how
     `materials.cfg` was converted from Minecraft 1.12 block ids: the 26.3
     server upgrades a world holding every 1.12 block, and the result gives
     each material's block state.
   * `tools/convert_items.py` records the same for items: the data files
     (`items.txt`, `magic_items.txt`, `potions.txt`, `items/`, `spawners/`,
     `shops/`) were converted by having the server upgrade everything
     MCDungeon 1.12 built from them. `tests/fixtures/legacy_items_26.3.nbt`
     keeps the game's result, and the tests compare MCDungeon's items with it.
     `tools/legacy_items/` builds and upgrades that world.
   * `tools/convert_paintings.py` converted the painting maps in `paintings/`
     from the 1.12 map format, and `tools/rekey_tiles.py` renamed the HTML
     map tiles in `d/` from 1.12 block ids to block names.
   * The 1.12 halves of these tools need pymclevel and the 1.12 code, which
     are no longer in the repository: run them from commit 21007e6 (blocks)
     or aac1be3 (items).

##CREDITS##

Thanks to the following for their code, interest, inspiration, and great
ideas!  (in no particular order)

BeeTLe BeTHLeHeM, codewarrior, Link1999, SoNick, Commander Keen,
Yelik, NoiGren, whoiscraig, ChocolateySyrup, Sevminer, AnderZ EL,
SuddenLee, Silre, NuclearDemon, bking1138, BarthVader,  koredozo,
janxious, compgurusteve, Meindratheal, ChosenLama, JiFish, djchrisblue,
sshipway, denemanow.
