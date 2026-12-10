> [!IMPORTANT]
> This is an *experimental* version of MCDungeon. It addresses a lot of tech
> debt to make it work with Minecraft 26.3+.

> [!WARNING]
> *AI was used in this effort.* If you have qualms about that, I suggest you
> do not use this branch. This is an experiment. It's existence is not an
> indicator of any current or future work on this project.

# MCDungeon

MCDungeon will create a procedurally generated dungeon in a preexisting
Minecraft map. It is not yet feature complete, but can already generate
dungeons with quite a bit of variety.

Website: http://mcdungeon.bubblemod.org

Documentation: http://mcdungeon-docs.bubblemod.org

## CURRENT FEATURES:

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

   * Output dungeon maps to HTML. (mainly for debug)

## TODO

   * More room, hall, floor, feature, and ruin types.
   * More traps!
   * Harder hard mode!
   * More stuff as Minecraft evolves!

## QUICK START

   MCDungeon works with worlds from Minecraft 26.3 up.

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

## PYTHON REQUIREMENTS

   * Python 3.11 or newer (tested with 3.15.2)
   * numpy
   * pyyaml
   * pytest (for development)

   To run MCDungeon from a clone of the repository, install the
   requirements and run `mcdungeon.py`:

   ```
   $ python3 -m pip install numpy pyyaml
   $ python3 mcdungeon.py --help
   ```

   Or install MCDungeon itself, which installs the requirements and adds a
   `mcdungeon` command:

   ```
   $ python3 -m pip install .
   $ mcdungeon --help
   ```

## PYTHON EXAMPLES

   These also work for the stand-alone version, and once MCDungeon is
   installed. Just replace "python mcdungeon.py" with "mcdungeon"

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

## EXAMPLE CONFIGURATIONS

   Several example configs are included, in `src/mcdungeon/configs/`. These
   can be copied and/or modifed to suit your own tastes. Name a config with
   `-c`: one of these by name (`-c maze.cfg`), one in a `configs` folder in
   the current directory, or a path to any config file.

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

## DEVELOPMENT

   The code is in `src/`: the `mcdungeon` package (with its `configs/` and
   `tables/`) and `mcworld`, which reads and writes the worlds. The
   scripts in `tools/` (see `tools/README.md`) and the tests run it from
   there, so it needn't be installed. Install the development requirements
   and run the tests:

   ```
   $ python3 -m pip install numpy pyyaml pytest
   $ python3 -m pytest
   ```

   Or install MCDungeon in editable mode, with the test requirements:
   `python3 -m pip install -e '.[dev]'`.

   Some tests start a real Minecraft server, of the recommended version, to
   check that worlds written by `mcworld` load correctly. They are skipped
   unless the server jar is installed. To install it (this accepts Mojang's
   EULA,
   https://aka.ms/MinecraftEULA, for local test use):

   ```
   $ python3 tools/fetch_server.py
   ```

   The jar is stored in `~/.cache/mcdungeon-dev/`; set `MCDUNGEON_SERVER_JAR`
   to use another copy. Java 25 or newer is required.

   A few tests also need the server of a version newer than the recommended
   one, to check worlds it saved. They use the newest server in the cache
   whose worlds are newer than the recommended version's: install one with
   `python3 tools/fetch_server.py VERSION`, or set
   `MCDUNGEON_NEWER_SERVER_JAR`. Until there is one, they are skipped.

   Other tools:

   * `tools/make_fixtures.py` rebuilds the test world in `tests/fixtures/`
     (`world-min`) with the server of the minimum version.
   * `tools/make_terrain.py` builds a world of real terrain (deserts,
     jungles, snow, oceans, rivers and the deep caves under them) for the
     terrain tests. It is too big to commit, so the tests build it on first
     use and keep it in `~/.cache/mcdungeon-dev/`.
   * `tools/make_world.py` generates a Minecraft world, with the
     server of any Minecraft version, which it downloads into
     `~/.cache/mcdungeon-dev/` if needed. It generates every chunk within X
     chunks of the spawn chunk east and west and Z chunks north and south,
     and writes the world to the path given, which must not exist. The seed
     is random unless one is given; `--memory` sets the server's Java heap
     (default 2G) for large areas. For example, a 21 x 21 chunk world:

     ```
     $ python3 tools/make_world.py 26.3 10 10 testworld [SEED]
     ```

   * `tools/update_game_data.sh` runs the generators below for every
     version from the minimum up to the recommended one (the last in its
     list), which moves MCDungeon to that recommended version. It needs a
     JDK (Java 25 or newer with `javac`), not only a Java runtime. MCDungeon
     refuses to start if the tables in `src/mcworld/data/` come from different
     versions.
   * `tools/gen_game_data.py` regenerates `src/mcworld/data/` (tables of blocks,
     items, enchantments and other game registries) from the server jar.
   * `tools/gen_wall_data.py` regenerates `src/mcworld/data/walls.json`, which
     records how walls fit to the blocks around them, by testing every
     block next to and above a wall in the server.
   * `tools/gen_block_entity_data.py` regenerates
     `src/mcworld/data/block_entities.json`, which records the block entity
     type of each block, by placing every block in the server.
   * `tools/gen_block_traits.py` regenerates `src/mcworld/data/map_style.json`,
     `vines.json` and `heightmaps.json` by asking the server's own code
     about every block state (`tools/BlockProbe.java`): the colour the game
     draws each block on its maps, which faces vines can grow on, which
     heightmaps the block counts in (so mcworld can write a changed chunk's
     heightmaps), and the block's kind, from which it picks the character
     for MCDungeon's maps.
   * `tools/gen_ground_data.py` regenerates `src/mcworld/data/ground.json`, the
     blocks that count as natural ground, by having the server generate
     bare terrain (no trees, plants or structures) in every biome.
   * `tools/gen_since_data.py` regenerates `src/mcworld/data/since.json`, which
     records the Minecraft version each block, item, entity and so on first
     appeared in, from the servers of every version from the minimum up to
     the recommended one.

## CREDITS

Thanks to the following for their code, interest, inspiration, and great
ideas!  (in no particular order)

BeeTLe BeTHLeHeM, codewarrior, Link1999, SoNick, Commander Keen,
Yelik, NoiGren, whoiscraig, ChocolateySyrup, Sevminer, AnderZ EL,
SuddenLee, Silre, NuclearDemon, bking1138, BarthVader,  koredozo,
janxious, compgurusteve, Meindratheal, ChosenLama, JiFish, djchrisblue,
sshipway, denemanow.
