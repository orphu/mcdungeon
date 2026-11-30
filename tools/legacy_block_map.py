"""Find out what Minecraft 26.3 turns each Minecraft 1.12 block into.

Builds a 1.12-format world (with pymclevel) holding every legacy block
id:data combination, each in its own cell surrounded by air, then lets the
26.3 server upgrade it (--forceUpgrade) and reads the result with mcworld.
The game's own upgrade decides every mapping, including later renames and
property changes.

This was used once, to convert materials.cfg and MCDungeon's numeric data
values to block states. It needs pymclevel, which is no longer in the
repository; it is kept only as a record of how the conversion was done.
To run it, check out commit 21007e6, which still has pymclevel.

Usage:
    python tools/legacy_block_map.py OUT.json

OUT.json maps "id:data" to a block state string. Blocks with no isolated
equivalent (unused ids, parts that need a tile entity) come out as air.
"""

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

from mcserver import MinecraftServer  # noqa: E402

OLD_WORLD = os.path.join(ROOT, 'pymclevel', 'testfiles', 'AnvilWorld')
DATA_VERSION_1_12_2 = 1343
# A fully present 9x9 chunk area of the old test world, 12 chunks from
# spawn so the server never ticks it (gravity blocks stay put).
ORIGIN_X, ORIGIN_Z, Y = -24, 264, 200
SPACING = 2


def position(block_id, data):
    i = block_id * 16 + data
    return ORIGIN_X + (i % 64) * SPACING, Y, ORIGIN_Z + (i // 64) * SPACING


def build_old_world(path):
    from pymclevel import mclevel, nbt
    shutil.copytree(OLD_WORLD, path)
    world = mclevel.fromFile(path)
    touched = set()
    for block_id in range(1, 256):
        for data in range(16):
            x, y, z = position(block_id, data)
            chunk = world.getChunk(x >> 4, z >> 4)
            chunk.Blocks[x & 15, z & 15, y] = block_id
            chunk.Data[x & 15, z & 15, y] = data
            touched.add(chunk)
    for chunk in world.getChunks():
        chunk.root_tag['DataVersion'] = nbt.TAG_Int(DATA_VERSION_1_12_2)
        chunk.chunkChanged(False)
    world.root_tag['Data']['DataVersion'] = nbt.TAG_Int(DATA_VERSION_1_12_2)
    world.saveInPlace()
    world.close()


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out_path = sys.argv[1]
    work = tempfile.mkdtemp(prefix='mcd_legacy_')
    try:
        build_old_world(os.path.join(work, 'legacy'))
        with MinecraftServer(work, level_name='legacy', extra_args=['--forceUpgrade']):
            pass
        from mcworld import World
        mapping = {}
        with World(os.path.join(work, 'legacy'), readonly=True) as w:
            for block_id in range(256):
                for data in range(16):
                    x, y, z = position(block_id, data)
                    mapping['%d:%d' % (block_id, data)] = str(w.get_block(x, y, z))
        with open(out_path, 'w') as f:
            json.dump(mapping, f, indent=0, sort_keys=False)
        print('Wrote %d mappings to %s' % (len(mapping), out_path))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
