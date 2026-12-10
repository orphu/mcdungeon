"""Generate mcworld/data/walls.json: how walls fit to the blocks around
them, measured in the game.

A wall's state depends on its neighbours' shapes, which no data report
gives. So this places each block (in its default state), in a server:

* east of a wall: does the wall connect to it?
* above a wall that connects east and west to stone: do the wall's sides
  become tall, and does it raise its post?

and reads back the walls' states from the saved world.

Random ticks are off while it runs, so every block is measured as
placed: otherwise leaves decay and ice melts (from a nearby
lantern's light) at random moments, and the table changes from run to run.

Usage:
    python tools/gen_wall_data.py [SERVER_JAR]
"""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path[:0] = [HERE, os.path.join(ROOT, 'src')]

from mcdungeon import pmeter  # noqa: E402
from mcserver import MinecraftServer, server_jar  # noqa: E402

from mcworld import World  # noqa: E402
from mcworld.blocks import _BLOCKS, TABLE_DATA_VERSION, TABLE_GAME_VERSION  # noqa: E402

OUT = os.path.join(ROOT, 'src', 'mcworld', 'data', 'walls.json')
WALL = 'minecraft:cobblestone_wall'
Y = 200
STEP = 4        # tests sit this far apart, so they can't touch
ROW = 40        # tests per row


def spots(names):
    for i, name in enumerate(names):
        yield name, (i % ROW) * STEP, (i // ROW) * STEP


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else server_jar()
    names = sorted(n for n in _BLOCKS if n not in ('minecraft:air', 'minecraft:void_air',
                                                    'minecraft:cave_air'))
    size = ROW * STEP
    depth = ((len(names) + ROW - 1) // ROW) * STEP
    with tempfile.TemporaryDirectory() as tmp:
        props = {'level-type': 'minecraft:flat', 'generate-structures': 'false',
                 'spawn-protection': '0'}
        print('Starting the Minecraft server...')
        with MinecraftServer(tmp, seed='walls', jar=jar, properties=props) as srv:
            srv.command('gamerule random_tick_speed 0', expect=r'Game ?rule|set to|now')
            srv.command('forceload add -16 -16 %d %d' % (size + 16, depth + 16), timeout=300)
            for z0 in range(0, depth, 16):
                srv.command('fill 0 %d %d %d %d %d minecraft:stone' % (
                    Y - 1, z0, size, Y - 1, min(z0 + 15, depth)), expect=r'Successfully|No blocks')
            pm = pmeter.ProgressMeter()
            pm.init(len(names), label='Placing blocks:')
            for i, (name, x, z) in enumerate(spots(names)):
                # Connection: the block east of a lone wall.
                srv.command('setblock %d %d %d %s' % (x, Y, z, WALL), expect=r'Changed|Could not')
                srv.command('setblock %d %d %d %s' % (x + 1, Y, z, name),
                            expect=r'Changed|Could not')
                # Covering: the block above a wall joined east and west.
                z2 = z + 2
                srv.command('setblock %d %d %d %s' % (x, Y, z2, WALL), expect=r'Changed|Could not')
                srv.command('setblock %d %d %d minecraft:stone' % (x + 1, Y, z2),
                            expect=r'Changed|Could not')
                srv.command('setblock %d %d %d minecraft:stone' % (x - 1, Y, z2),
                            expect=r'Changed|Could not')
                srv.command('setblock %d %d %d %s' % (x, Y + 1, z2, name),
                            expect=r'Changed|Could not')
                pm.update(i + 1)
            pm.set_complete()
            srv.command('save-all flush', expect=r'Saved the game', timeout=300)
            world_dir = srv.world_dir
            connects, covers, posts = [], [], []
            with World(world_dir, readonly=True) as world:
                for name, x, z in spots(names):
                    wall = dict(world.get_block(x, Y, z).properties)
                    if wall.get('east', 'none') != 'none':
                        connects.append(name)
                    wall = dict(world.get_block(x, Y, z + 2).properties)
                    if wall.get('east') == 'tall':
                        covers.append(name)
                    if wall.get('up') == 'true':
                        posts.append(name)
    # Sanity: what the game is known to do.
    assert 'minecraft:stone' in connects and 'minecraft:oak_planks' in connects
    assert 'minecraft:air' not in connects and 'minecraft:oak_leaves' not in connects
    assert 'minecraft:stone' in covers and 'minecraft:torch' in posts
    data = {'game_version': TABLE_GAME_VERSION, 'data_version': TABLE_DATA_VERSION,
            'connects': connects, 'covers_side': covers, 'raises_post': posts}
    with open(OUT, 'w') as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write('\n')
    print('Wrote %s: walls connect to %d blocks, %d cover a side, %d raise the post'
          % (OUT, len(connects), len(covers), len(posts)))


if __name__ == '__main__':
    main()
