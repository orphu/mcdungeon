"""Generate mcworld/data/ground.json from a Minecraft server jar: the
blocks that are natural ground, found by having the server generate bare
terrain.

The game has no idea of "natural ground", so this makes one from its world
generation. A data pack copies every biome of the overworld, the nether
and the end, keeping only the features that replace terrain in place
(ores, disks, geodes and the like, TERRAIN_FEATURES below) and dropping
everything that adds to it: trees, plants, fire, springs, lakes. A world
preset lays the overworld and nether biomes out in a checkerboard of one
chunk each, so a small area holds every biome, structures are off, and
random ticks are off (so no water freezes and no grass spreads).
The server generates an area of each dimension (the overworld with
several seeds), and every block found there that is a full cube is
ground. The table lists just the blocks: how many of each the server
generates varies a little from run to run (the game decorates chunks on
several threads, and features at chunk edges overlap in whatever order
the threads reach them).

Needs mcworld/data/vines.json from tools/gen_block_traits.py (for which
blocks are full cubes). Takes a few minutes.

Usage:
    python tools/gen_ground_data.py [SERVER_JAR]
"""

import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'src')]
from gen_block_traits import write_table  # noqa: E402
from make_world import chunks_in, generate, tiles  # noqa: E402
from mcserver import MinecraftServer, ServerError, server_jar  # noqa: E402

DATA = os.path.join(HERE, '..', 'src', 'mcworld', 'data')

# Feature types that only replace terrain blocks where they are.
TERRAIN_FEATURES = {
    'minecraft:ore', 'minecraft:scattered_ore', 'minecraft:disk', 'minecraft:geode',
    'minecraft:netherrack_replace_blobs', 'minecraft:underwater_magma',
}

# World seeds to generate with. Some terrain depends on the seed (the
# colours of the badlands bands), so the overworld is generated with each.
SEEDS = ['20261206', '1', '-7364829']

# (dimension, biome tag laid out in a checkerboard or None, radius in
# chunks, generated with every seed or just the first)
DIMENSIONS = [
    ('minecraft:overworld', 'minecraft:is_overworld', 16, True),
    ('minecraft:the_nether', 'minecraft:is_nether', 12, False),
    ('minecraft:the_end', None, 6, False),
]


def game_files(jar):
    '''{path: bytes} for data/minecraft/... and version.json in the jar.'''
    with zipfile.ZipFile(jar) as outer:
        inner_name = next(n for n in outer.namelist()
                          if n.startswith('META-INF/versions/') and n.endswith('.jar'))
        inner = zipfile.ZipFile(io.BytesIO(outer.read(inner_name)))
    return {n: inner.read(n) for n in inner.namelist()
            if (n.startswith('data/minecraft/') and n.endswith('.json')) or n == 'version.json'}


def load(files, path):
    return json.loads(files['data/minecraft/' + path])


def feature_type(files, placed):
    '''The type of the feature a placed feature places.'''
    feature = load(files, 'worldgen/placed_feature/%s.json' % placed.split(':', 1)[1])['feature']
    if isinstance(feature, str):
        feature = load(files, 'worldgen/feature/%s.json' % feature.split(':', 1)[1])
    return feature['type']


def biomes(files, tag):
    from mcworld import game
    return sorted(game.BIOME_TAGS[tag]) if tag else []


def make_pack(files, pack):
    fmt = json.loads(files['version.json'])['pack_version']['data_major']
    with open(os.path.join(pack, 'pack.mcmeta'), 'w') as f:
        json.dump({'pack': {'description': 'MCDungeon: bare terrain',
                            'min_format': fmt, 'max_format': fmt}}, f)
    types = {}
    kept = Counter()
    for path in sorted(files):
        if not path.startswith('data/minecraft/worldgen/biome/'):
            continue
        biome = json.loads(files[path])
        steps = []
        for step in biome['features']:
            keep = []
            for placed in step:
                if placed not in types:
                    types[placed] = feature_type(files, placed)
                if types[placed] in TERRAIN_FEATURES:
                    keep.append(placed)
                    kept[types[placed]] += 1
            steps.append(keep)
        biome['features'] = steps
        out = os.path.join(pack, path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w') as f:
            json.dump(biome, f)
    missing = TERRAIN_FEATURES - set(types.values())
    if missing:
        print('WARNING: no biome uses these feature types any more:', sorted(missing))

    preset = load(files, 'worldgen/world_preset/normal.json')
    for dim, tag, _, _ in DIMENSIONS:
        if tag:
            preset['dimensions'][dim]['generator']['biome_source'] = {
                'type': 'minecraft:checkerboard', 'biomes': biomes(files, tag), 'scale': 0}
    out = os.path.join(pack, 'data/minecraft/worldgen/world_preset/normal.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w') as f:
        json.dump(preset, f)
    return kept


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else server_jar()
    files = game_files(jar)
    from mcworld import World
    from mcworld.blocks import BlockState, TABLE_DATA_VERSION, TABLE_GAME_VERSION
    from mcworld.traits import vine_faces

    found = Counter()
    areas = {}
    for i, seed in enumerate(SEEDS):
        dims = [d for d in DIMENSIONS if i == 0 or d[3]]
        work = tempfile.mkdtemp(prefix='mcd_ground_')
        try:
            pack = os.path.join(work, 'world', 'datapacks', 'mcdungeon_bare_terrain')
            os.makedirs(pack)
            kept = make_pack(files, pack)
            if i == 0:
                print('Keeping terrain features: %s' % ', '.join(
                    '%s (%d)' % kv for kv in sorted(kept.items())))
            with MinecraftServer(work, level_name='world', seed=seed, jar=jar, memory='3G',
                                 properties={'generate-structures': 'false'}) as srv:
                srv.command('gamerule random_tick_speed 0', expect=r'Game ?rule|set to|now')
                for dim, tag, r, _ in dims:
                    area = (-r, -r, r, r)
                    areas[dim] = area
                    print('Seed %s: generating %s chunks %d %d to %d %d' % ((seed, dim) + area))
                    generate(srv, tiles(*area), (2 * r + 1) ** 2, dim)
                    srv.command('execute in %s run forceload remove all' % dim,
                                expect=r'[Uu]nmarked|[Rr]emoved|no longer')
            problems = [l for l in srv.problems() if "Can't keep up" not in l]
            if problems:
                raise ServerError('The server reported:\n  ' + '\n  '.join(problems))
            for dim, tag, r, _ in dims:
                with World(srv.world_dir, dimension=dim, readonly=True) as w:
                    for c in sorted(chunks_in(areas[dim])):
                        ch = w.read_chunk(*c)
                        if not ch.is_full:
                            raise ServerError('%s chunk %s did not finish generating'
                                              % (dim, c))
                        for state, n in ch.block_counts().items():
                            found[state.name] += n
        finally:
            shutil.rmtree(work, ignore_errors=True)

    full = {'down', 'up', 'north', 'south', 'west', 'east'}
    ground = sorted(b for b in found if vine_faces(BlockState(b)) == full)
    print('Found %d blocks; %d are full cubes: %s' % (len(found), len(ground), ', '.join(
        g.split(':', 1)[1] for g in ground)))
    head = {'game_version': TABLE_GAME_VERSION, 'data_version': TABLE_DATA_VERSION,
            'sampled': {'seeds': SEEDS, 'features': sorted(TERRAIN_FEATURES),
                        'areas': {d: list(a) for d, a in areas.items()}}}
    write_table(os.path.join(DATA, 'ground.json'), head, ground)
    print('Wrote ground.json.')


if __name__ == '__main__':
    main()
