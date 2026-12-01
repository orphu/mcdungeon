"""Rename the HTML map tiles in d/ from 1.12 block ids to 26.3 block states.

One-time conversion, kept as a record of how d/ was produced.

The tiles were named "<id>-<data>.png" after Minecraft 1.12 blocks. Each
becomes "<block>.png" (e.g. oak_stairs.png), the tile for any state of that
block, plus "<block>[<property>=<value>,...].png" for states that looked
different, keyed by just the properties that made the difference
(e.g. oak_stairs[facing=west,half=bottom].png). dungeon.py picks the tile
whose properties best match a block's state.

The id-data to state mapping is the one tools/legacy_block_map.py made with
the game's own upgrade.

Usage:
    python tools/rekey_tiles.py LEGACY_MAP.json [--dry-run]
"""

import collections
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, ROOT)

from mcworld.blocks import BlockState  # noqa: E402

TILES = os.path.join(ROOT, 'd')

# Tiles the isolated upgrade could not place: skulls were tile entities in
# 1.12 (data is the facing: 1 on the floor, 2-5 on a wall).
OVERRIDES = {
    '144-1': 'minecraft:skeleton_skull',
    '144-2': 'minecraft:skeleton_wall_skull[facing=north]',
    '144-3': 'minecraft:skeleton_wall_skull[facing=south]',
    '144-4': 'minecraft:skeleton_wall_skull[facing=west]',
    '144-5': 'minecraft:skeleton_wall_skull[facing=east]',
}
# The tile for hidden blocks and empty space keeps a name of its own.
BLANK = ('0', 'blank.png')


def tile_name(state, props):
    name = state.name.split(':', 1)[1]
    if not props:
        return name + '.png'
    return '%s[%s].png' % (name, ','.join('%s=%s' % kv for kv in props))


def _deciding(tiles):
    '''The fewest properties whose values decide which image a block's
    tiles show.'''
    import itertools
    keys = sorted(set().union(*(dict(s.properties) for _, s, _ in tiles)))
    keys = [k for k in keys if len({dict(s.properties).get(k) for _, s, _ in tiles}) > 1]
    for n in range(1, len(keys) + 1):
        for subset in itertools.combinations(keys, n):
            image = {}
            if all(image.setdefault(tuple(dict(s.properties).get(k) for k in subset), d) == d
                   for _, s, d in tiles):
                return list(subset)
    return keys


def plan(legacy):
    '''{old file: new file or None to delete}.'''
    out = {}
    groups = collections.defaultdict(list)

    def order(f):
        return [int(x) for x in f[:-4].split('-')]
    for f in sorted(os.listdir(TILES), key=order):
        key = f[:-4]
        if key == BLANK[0]:
            out[f] = BLANK[1]
            continue
        block_id, data = (key.split('-') + ['0'])[:2]
        text = OVERRIDES.get(key) or legacy.get('%s:%s' % (block_id, data))
        if not text or (text == 'minecraft:air' and key != '0-0'):
            out[f] = None
            continue
        state = BlockState.parse(text)
        props = dict(state.properties)
        # The two halves of doors and tall plants were separate blocks in
        # 1.12 (a door's top half is data 8 and up); the top halves' other
        # properties are guesses. Keep the bottom halves.
        if props.get('half') == 'upper' or (state.name.endswith('_door') and int(data) >= 8):
            out[f] = None
            continue
        with open(os.path.join(TILES, f), 'rb') as fh:
            digest = hashlib.md5(fh.read()).hexdigest()
        groups[state.name].append((f, state, digest))
    for name, tiles in groups.items():
        first_file, first_state, first_digest = tiles[0]
        out[first_file] = tile_name(first_state, ())
        if len({d for _, _, d in tiles}) == 1:
            for f, _, _ in tiles[1:]:
                out[f] = None
            continue
        vary = _deciding(tiles)
        seen = set()
        for f, s, d in tiles[1:]:
            p = dict(s.properties)
            combo = tuple((k, p[k]) for k in vary if k in p)
            if d == first_digest or not combo or combo in seen:
                out[f] = None
                continue
            seen.add(combo)
            out[f] = tile_name(s, combo)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    with open(args[0]) as f:
        legacy = json.load(f)
    moves = plan(legacy)
    targets = [t for t in moves.values() if t]
    assert len(targets) == len(set(targets)), 'two tiles for one name'
    if '--dry-run' in sys.argv:
        for old, new in sorted(moves.items()):
            print('%-12s %s' % (old, new or '(dropped)'))
        return
    for old, new in moves.items():
        src = os.path.join('d', old)
        if new is None:
            subprocess.check_call(['git', 'rm', '-q', src], cwd=ROOT)
        else:
            subprocess.check_call(['git', 'mv', src, os.path.join('d', new)], cwd=ROOT)
    print('Kept %d tiles, dropped %d' % (len(targets), len(moves) - len(targets)))


if __name__ == '__main__':
    main()
