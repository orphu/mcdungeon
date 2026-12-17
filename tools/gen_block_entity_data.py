"""Generate mcworld/data/block_entities.json: which block entity type each
block has, measured in the game.

No data report says which blocks carry a block entity, so this places
every block (in its default state) in a server, saves the world, and reads
back the block entities the game created. Blocks are set strictly (no
neighbour updates), so that wall signs and the like stay without support.
(moving_piston is left out: its block entity only exists while a piston
moves.)

Usage:
    python tools/gen_block_entity_data.py [SERVER_JAR]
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

OUT = os.path.join(ROOT, 'src', 'mcworld', 'data', 'block_entities.json')
Y = 200
STEP = 3        # blocks sit this far apart (two block tall ones fit)
ROW = 40        # blocks per row


def spots(names):
    for i, name in enumerate(names):
        yield name, (i % ROW) * STEP, (i // ROW) * STEP


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else server_jar()
    names = sorted(_BLOCKS)
    size = ROW * STEP
    depth = ((len(names) + ROW - 1) // ROW) * STEP
    with tempfile.TemporaryDirectory() as tmp:
        props = {'level-type': 'minecraft:flat', 'generate-structures': 'false',
                 'spawn-protection': '0'}
        print('Starting the Minecraft server...')
        with MinecraftServer(tmp, seed='block entities', jar=jar, properties=props) as srv:
            srv.command('forceload add -16 -16 %d %d' % (size + 16, depth + 16), timeout=300)
            srv.command('gamerule random_tick_speed 0', expect=r'.')
            # A floor, so that blocks that fall (suspicious sand) stay put.
            for z0 in range(0, depth, 16):
                srv.command('fill 0 %d %d %d %d %d minecraft:stone' % (
                    Y - 1, z0, size, Y - 1, min(z0 + 15, depth)), expect=r'Successfully|No blocks')
            pm = pmeter.ProgressMeter()
            pm.init(len(names), label='Placing blocks:')
            for i, (name, x, z) in enumerate(spots(names)):
                srv.command('setblock %d %d %d %s strict' % (x, Y, z, name),
                            expect=r'Changed|Could not')
                pm.update(i + 1)
            pm.set_complete()
            srv.command('save-all flush', expect=r'Saved the game', timeout=300)
            types = {}
            with World(srv.world_dir, readonly=True) as world:
                for name, x, z in spots(names):
                    if world.get_block(x, Y, z).name != name:
                        continue     # the game would not place it
                    be = world.block_entity(x, Y, z)
                    if be is not None:
                        types[name] = str(be['id'])
    # Sanity: what the game is known to do.
    assert types['minecraft:chest'] == 'minecraft:chest'
    assert types['minecraft:trapped_chest'] == 'minecraft:trapped_chest'
    assert types['minecraft:spawner'] == 'minecraft:mob_spawner'
    assert types['minecraft:oak_wall_sign'] == 'minecraft:sign'
    assert types['minecraft:suspicious_sand'] == 'minecraft:brushable_block'
    assert 'minecraft:stone' not in types
    data = {'game_version': TABLE_GAME_VERSION, 'data_version': TABLE_DATA_VERSION,
            'block_entities': dict(sorted(types.items()))}
    with open(OUT, 'w') as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write('\n')
    print('Wrote %s: %d of %d blocks have a block entity, of %d types'
          % (OUT, len(types), len(names), len(set(types.values()))))


if __name__ == '__main__':
    main()
