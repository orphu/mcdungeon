# MCDungeon tools

Scripts for developing MCDungeon: they fetch and drive Minecraft servers,
build test worlds, regenerate the game data in `src/mcworld/data/`, and try out
parts of the generator. None of them are needed to run MCDungeon itself.

Run them from the repository root, e.g. `python3 tools/make_world.py ...`.
They use the code in `src/`, so MCDungeon needn't be installed. Anything that starts a server needs Java 25 or newer, and accepts Mojang's
EULA (https://aka.ms/MinecraftEULA) for local, offline use. Servers and
the worlds the tests build are kept in `~/.cache/mcdungeon-dev/`.

## Servers for the tests

Some tests start a real Minecraft server, of the recommended version, to
check that the worlds `mcworld` writes load correctly. They are skipped
until its jar is installed:

```
$ python3 tools/fetch_server.py
```

Set `MCDUNGEON_SERVER_JAR` to use another copy. A few tests also need
the server of a version newer than the recommended one, to check worlds
it saved. They use the newest server in the cache whose worlds are newer
than the recommended version's: install one with
`python3 tools/fetch_server.py VERSION`, or set
`MCDUNGEON_NEWER_SERVER_JAR`. Until there is one, they are skipped.

## Minecraft servers

| File | Purpose |
|---|---|
| `fetch_server.py` | Downloads a Minecraft server jar (by default the recommended version, see `src/mcworld/version.py`) into the cache, checking its SHA-1 against Mojang's version manifest. `python3 tools/fetch_server.py [VERSION]` |
| `mcserver.py` | A library that runs a vanilla server offline on 127.0.0.1 in a scratch folder and drives it through its console. The tests and the other tools use it to build worlds and to check that the worlds mcworld writes load cleanly. Also finds the server jars: `MCDUNGEON_SERVER_JAR` (default: the recommended version's) and, for the tests of newer worlds, `MCDUNGEON_NEWER_SERVER_JAR` or the newest newer server in the cache. |

## Test worlds

| File | Purpose |
|---|---|
| `make_fixtures.py` | Rebuilds the small test world, `tests/fixtures/world-min`, with the server of the minimum version (downloaded if needed), with known contents (block states, blocks at the build limits, a section with hundreds of states, block entities, named entities), and records what it placed in `tests/fixtures/world-min.json`. |
| `make_terrain.py` | Builds a world of real terrain for the terrain tests: plains, desert, jungle, snow, ocean and river areas, with the caves and aquifers under them. It's too big to commit, so `tests/conftest.py` builds it on first use and keeps it in the cache. `python3 tools/make_terrain.py [DEST]` |
| `make_world.py` | Generates a world with the server of any Minecraft version (downloaded if needed): every chunk within X chunks of the spawn chunk east and west, and Z north and south, written to WORLD, which must not exist. The seed is random unless one is given; `--memory` sets the server's Java heap (default 2G) for large areas. `python3 tools/make_world.py VERSION X Z WORLD [SEED] [--memory 4G]`, e.g. a 21 x 21 chunk world: `python3 tools/make_world.py 26.3 10 10 testworld` |

## Game data

These regenerate the tables in `src/mcworld/data/` from a server jar
(default: the recommended version's), so MCDungeon follows the game's own
data and behaviour rather than hand-kept lists.

| File | Purpose |
|---|---|
| `update_game_data.sh` | Runs all of the generators below for every version from the minimum up to the recommended one (the last in its `VERSIONS` list), which moves MCDungeon to that recommended version. Needs a JDK (Java 25 or newer with `javac`), not only a Java runtime. MCDungeon refuses to start if the tables in `src/mcworld/data/` come from different versions, so regenerate them all together. See `src/mcworld/version.py` for the other steps of an update. Set `PYTHON` to choose the interpreter. |
| `gen_game_data.py` | `blocks.json` (every block, its properties, values and default state) and `game.json` (items, enchantments, recipes, biomes and biome tags, and the registries MCDungeon checks names against: potions, effects, entities, villagers, paintings, banner patterns), from the server's data reports and the vanilla data pack. |
| `gen_block_traits.py` | `map_style.json` (each block state's map colour and map character), `vines.json` (the faces vines can attach to) and `heightmaps.json` (the heightmaps each state counts in), by asking the server's own code about every block state through `BlockProbe.java`. Needs a JDK (`javac`). |
| `BlockProbe.java` | The Java side of `gen_block_traits.py`: runs against the server's unobfuscated classes and writes, for every block state, its class, map colour, vine faces and heightmaps. If Mojang renames something it uses, it fails to compile rather than writing wrong data. |
| `gen_wall_data.py` | `walls.json`: how walls connect to and rise beside each block, measured by placing every block next to and above a wall in the server (with random ticks off, so the results don't change from run to run). |
| `gen_block_entity_data.py` | `block_entities.json`: the block entity type of each block, found by placing every block in the server and reading back the block entities it made. |
| `gen_ground_data.py` | `ground.json`: the blocks that count as natural ground, found by having the server generate bare terrain (no trees, plants or structures) in every biome. Needs `vines.json` first. Takes a few minutes. |
| `gen_since_data.py` | `since.json`: the version each block, property, item, entity and so on first appeared in, from the servers of every version from the minimum up to the recommended one. `python3 tools/gen_since_data.py [--out FILE] JAR [JAR ...]` |

## Documentation

The pages in `docs/` are published to the GitHub wiki and shipped in
the stand-alone downloads. Some are written by hand; the rest are generated
by `gen_docs.py`, and start with a comment saying so:

| Page | Made from |
|---|---|
| `Command-Line-Options.md` | The command line parser, `mcdungeon.cli.buildParser()`: its help texts. |
| `Config-Reference.md` | `src/mcdungeon/configs/default.cfg` and its comments. |
| `Feature-Types.md` | An index of the pages below. |
| `Rooms.md`, `Treasure-Rooms.md`, `Halls.md`, `Hall-Traps.md`, `Floors.md`, `Features.md`, `Stairwells.md`, `Secret-Rooms.md`, `Ruins.md`, `Entrances.md`, `Landmarks.md` | One page for each config section of types: the docstrings of their classes, in alphabetical order, and their weights in `default.cfg`. A class without a docstring gets a placeholder. |
| `Other-Types.md` | The same for the classes that aren't in `default.cfg`. |

So to change one of them, change its source (a help text, a comment in
`default.cfg`, a docstring) and run:

```
$ python3 tools/gen_docs.py
```

`python3 tools/gen_docs.py --check` fails if a generated page is out of
date, or one it no longer makes is still there; CI runs it, and so does
`tests/test_docs.py`. A new category of types needs an entry in
`CATEGORIES` in `gen_docs.py`.

The wiki's sidebar, `docs/_Sidebar.md`, is written by hand: add new
pages to it.

Comments in `default.cfg` become Markdown like this: an empty comment
line separates paragraphs; a paragraph whose first line is indented, a
`key: value` line, or an indented line after one ending in a colon is
shown as code; lines starting with `* ` are list items, and indented
lines continue the line above. A comment directly above an option or a
`[section]` describes it.

The `wiki` workflow (`.github/workflows/wiki.yml`) makes the wiki an
exact copy of `docs/` whenever `docs/` changes on `master`. Run by hand
(Actions, wiki, Run workflow), it publishes the `docs/` of the branch,
tag or commit typed in, `master` by default. The wiki's
own editor shouldn't be used: the next publish overwrites it. Links
between pages are written as `[Config reference](Config-Reference.md)`,
which work in the repository; the copy for the wiki drops the `.md`.

## Demos

Small scripts that print samples of one part of the generator, to see
what it makes. They can be run from any folder.

| File | Purpose |
|---|---|
| `cave_demo.py` | Prints some examples from `cave_factory`. |
| `dungeon_name_test.py` | Prints 50 random dungeon names, in the styles of several ruins, with owners from the name generator for random biomes. |
| `perlin_test.py` | Prints a 16 x 16 sample of the simplex noise in `perlin.py` as characters from light to dense. |
