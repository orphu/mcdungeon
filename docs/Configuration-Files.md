# Configuration files

A configuration file (config) decides what MCDungeon builds: the rooms,
halls and traps it picks from, the mobs and loot, the lighting, and much
more. Choose one with `-c` (or `--config`), or pick one from the list in
interactive mode. Without `-c`, MCDungeon uses `default.cfg`.

```sh
python3 mcdungeon.py add Dungeon 5 4 3 -c hard_mode.cfg --write
```

## Built-in configs

The configs below come with MCDungeon, in its own `configs` folder:

| Version | Built-in configs folder |
|---|---|
| Stand-alone | `_internal/mcdungeon/configs/` |
| Python | `src/mcdungeon/configs/` |

Leave these as they are: they're replaced when you update MCDungeon. Copy
one to make your own instead.

### default.cfg

A little of everything. This one is heavily commented. If you want to
know what a config option does, look here.

### more_mobs.cfg

The same dungeons as the default, but with more types of monsters and
more spawners.

### caverns.cfg

Mostly cavern-type rooms. Very few "dungeon" looking rooms except the
treasure chambers. It's a bit like exploring caves with the occasional
dungeon room.

### maze.cfg

More corridor-type rooms and more loops in the dungeon layout. You'll end
up with fewer rooms and lots of twisty halls to get lost in.

### easy_mode.cfg

Better treasure, fewer monsters and traps, an easier dungeon layout (very
linear), and maps of every level.

### hard_mode.cfg

Less treasure in the upper levels, a more confusing dungeon layout (lots
of loops), and more monster spawners. Hidden spawners. Creepers are more
common. Buffed monster spawners. No maps. It also fills in the
surrounding underground caves, so monsters spawn inside the dungeon much
more often. No exit portals.

> [!NOTE]
> Filling caves needs a lot of room, so use `hard_mode.cfg` on a large
> enough world.
## Your own configs

Put your own configs in a `configs` folder at the top of MCDungeon's
folder, and choose them by name with `-c myconfig.cfg`. They appear in
interactive mode's list too.

| Version | Your configs folder |
|---|---|
| Stand-alone | `configs/`, next to the `mcdungeon` executable. It's already there. |
| Python | `configs/` in the folder you run MCDungeon from (the top of the clone). Create it. |

To start one, copy a built-in config into your `configs` folder, rename
it, and edit it. `default.cfg` explains every option in its comments, and
the [Config reference](Config-Reference.md) lists them all.

> [!TIP]
> In the stand-alone version, a config in your `configs` folder is used
> instead of a built-in one with the same name. To change how
> `default.cfg` works, copy it into `configs/` and edit the copy. The
> Python version always uses its built-in configs first, so give yours a
> new name.

`-c` also takes a path to a config anywhere: `-c ~/mcd/castle.cfg`.

The `example_configs` folder has more examples, such as
`sample_themed.cfg`. These show how to build a particular kind of config
and aren't meant to be used as they are.

