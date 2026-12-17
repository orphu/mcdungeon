# Building features

Everything MCDungeon builds is drawn by a Python class: each room, hall,
floor, feature, hall trap, ruin, entrance and landmark. This page shows
how they work, using a feature as the example. The
[Function reference](Function-Reference.md) lists the functions they
build with.

## How a dungeon is built

1. **Layout.** MCDungeon lays out the rooms of each level on a grid and
   joins them with halls. Then it picks a floor, a feature and (on the
   top level) a ruin for each room, by weight from the config.
2. **Render.** It calls each one's `render()`: ruins, rooms, halls,
   floors, then features, then hall traps. Doors, torches, chests and
   spawners are added last.
3. **Write.** Nothing touches the world until the end. Each `render()`
   puts blocks in the dungeon with `setblock`, and the dungeon writes
   them all to the world when it is saved (with `--write`). Because a
   later `setblock` replaces an earlier one, a feature draws over its
   room, and a hall trap over its hall.

## Coordinates

Points are `Vec(x, y, z)` objects in **dungeon coordinates**:

| Axis | Direction |
|---|---|
| `x` | Grows to the east |
| `z` | Grows to the south |
| `y` | Grows **downwards**: `0` is the top of the top level, and negative `y` is above the dungeon |

`Vec(0, 0, 0)` is the dungeon's top north-west corner. A `Vec` has
helpers for moving it, each giving a new `Vec`:

| Helper | Gives |
|---|---|
| `p.e(n)`, `p.w(n)` | `n` blocks east or west |
| `p.s(n)`, `p.n(n)` | `n` blocks south or north |
| `p.up(n)`, `p.down(n)` | `n` blocks up or down |
| `p.trans(x, y, z)` | Moved by `x`, `y` and `z` |
| `p + q`, `p - q` | Added or subtracted |

A room knows where it is and how much floor it has:

| | |
|---|---|
| `room.loc` | The room's north-west corner, in dungeon coordinates |
| `room.canvasWidth()`, `room.canvasLength()` | The size of the room's open floor, east-west and north-south |
| `room.canvasHeight()` | The `y` of the floor. The air just above it is `canvasHeight() - 1`. |
| `room.canvasCenter()` | The middle of the floor, in the room's own coordinates (a `Vec2f`) |

## Materials

A block is a `Material`. Get one from `mcdungeon.materials`:

```python
materials.get('minecraft:stone_bricks')
materials.get('minecraft:oak_stairs[facing=east]')  # with block state properties
materials.meta_mossycobble                          # a mix of blocks
```

`materials.get` takes any Minecraft block state. Properties left out take
the block's defaults, and a block Minecraft doesn't have raises
`ValueError`.

## A feature

A feature is a class in `src/mcdungeon/features.py` that subclasses
`Blank`:

- `_name` is its name in the config.
- Its docstring is its description on the [Features](Features.md) page.
- `placed()` is called when it is picked, to set things up. `render()`
  is called later to draw it.
- `self.parent` is the room it is in, and `self.parent.parent` the
  dungeon.

This one builds a pedestal in the middle of the room with a chest on top:

```python
class Pedestal(Blank):
    """A stone brick pedestal in the middle of the room, with a chest on top."""
    _name = 'pedestal'

    def render(self):
        room = self.parent
        dungeon = room.parent
        # Rooms too small for it are left empty.
        if room.canvasWidth() < 5 or room.canvasLength() < 5:
            return
        # The middle of the room's floor, in the room's own coordinates.
        c = room.canvasCenter()
        floor = room.canvasHeight()
        # The block just above the floor in the middle, in dungeon coordinates.
        middle = room.loc + Vec(int(c.x), floor - 1, int(c.z))

        # A 3x3 pedestal, one block high.
        for p in iterate_cube(middle.trans(-1, 0, -1), middle.trans(1, 0, 1)):
            dungeon.setblock(p, materials.get('minecraft:stone_bricks'))

        # A ring of slabs round its foot.
        for p in iterate_four_walls(middle.trans(-2, 0, -2), middle.trans(2, 0, 2), 0):
            dungeon.setblock(p, materials.get('minecraft:stone_brick_slab'))

        # A chest on top, filled from the loot tier for its depth.
        chest = middle.up(1)
        dungeon.setblock(chest, materials.get('minecraft:chest'), {'facing': 'south'})
        dungeon.addchest(chest)
```

The pattern is the same in every feature:

1. Work out the points from the room's position and size.
2. Loop over an iterator, such as `iterate_cube`, and `setblock` each
   point.
3. For blocks with contents (chests, spawners, signs), place the block
   with `setblock` first, then fill it with an `add` function such as
   `addchest`.

MCDungeon finds the class by itself. To use it, give it a weight in the
`[features]` section of a config:

```ini
[features]
pedestal: 10
```

Then run `python3 tools/gen_docs.py`, which adds it to the
[Features](Features.md) page. If the class has no docstring, the page
shows a placeholder.

## Other kinds

Rooms, halls, floors, hall traps and ruins work the same way, each in its
own file (`rooms.py`, `halls.py`, `floors.py`, `hall_traps.py`,
`ruins.py`) with its own `Blank` base class and config section. Entrances
are ruins, and treasure rooms are rooms. Look at the existing classes in
each file for the attributes and methods that kind has.
