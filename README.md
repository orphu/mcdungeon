> [!IMPORTANT]
> This is an *experimental* version of MCDungeon. It addresses a lot of tech
> debt to make it work with Minecraft 26.3+.

> [!WARNING]
> *AI was used in this effort.* If you have qualms about that, I suggest you
> do not use this branch. This is an experiment. It's existence is not an
> indicator of any current or future work on this project.

# MCDungeon

MCDungeon will create a procedurally generated dungeon in a preexisting
Minecraft map. 

Documentation: the [wiki](https://github.com/orphu/mcdungeon/wiki)

## FEATURES:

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

## CREDITS

Thanks to the following for their code, interest, inspiration, and great
ideas!  (in no particular order)

BeeTLe BeTHLeHeM, codewarrior, Link1999, SoNick, Commander Keen,
Yelik, NoiGren, whoiscraig, ChocolateySyrup, Sevminer, AnderZ EL,
SuddenLee, Silre, NuclearDemon, bking1138, BarthVader,  koredozo,
janxious, compgurusteve, Meindratheal, ChosenLama, JiFish, djchrisblue,
sshipway, denemanow.
