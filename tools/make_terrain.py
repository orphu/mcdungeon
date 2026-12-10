"""Build a terrain test world with a local vanilla server.

The fixture world in tests/fixtures is small and flat on purpose. Phase 4
tests need real 26.3 terrain instead: deserts, jungles, snow, oceans,
rivers, and the deep caves and aquifers under them. This tool asks the
server where those biomes are for a fixed seed, force-loads an area around
each one, and records what it found in terrain.json next to the world:

    {"seed": ..., "areas": {"desert": {"biome": "minecraft:desert",
                                       "located": [x, y, z],
                                       "chunks": [cx0, cz0, cx1, cz1]}, ...}}

The world is about 25 MB, so it is not committed. tests/conftest.py builds
it on first use and keeps it in the cache directory (see CACHE).

Usage:
    python tools/make_terrain.py [DEST]
"""

import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'src'))

from mcserver import MinecraftServer, ServerError, full_chunks  # noqa: E402
from mcworld import World, version  # noqa: E402

SEED = 'mcdungeon-terrain'
CACHE = os.path.join(os.path.expanduser('~'), '.cache', 'mcdungeon-dev',
                     'terrain-%s-%s' % (version.RECOMMENDED_GAME_VERSION, SEED))
MANIFEST = 'terrain.json'

# (area name, biome to locate, half width in chunks). The plains area is
# big enough for a dungeon with fill_caves and room to spare.
AREAS = (
    ('plains', 'minecraft:plains', 6),
    ('desert', 'minecraft:desert', 3),
    ('jungle', 'minecraft:jungle', 3),
    ('snowy', 'minecraft:snowy_plains', 3),
    ('ocean', 'minecraft:deep_ocean', 2),
    ('river', 'minecraft:river', 2),
)

_LOCATED = r'nearest (?P<b>\S+) is at \[(?P<x>-?\d+), (?P<y>~|-?\d+), (?P<z>-?\d+)\]'


def locate(srv, biome):
    m = srv.command('locate biome %s' % biome, expect=_LOCATED + '|Could not find',
                    timeout=300)
    if not m.group('x'):
        raise ServerError('The server found no %s' % biome)
    y = m.group('y')
    return [int(m.group('x')), 0 if y == '~' else int(y), int(m.group('z'))]


def _chunks(boxes):
    return {(cx, cz) for cx0, cz0, cx1, cz1 in boxes
            for cx in range(cx0, cx1 + 1) for cz in range(cz0, cz1 + 1)}


def _unfinished(world_dir, boxes):
    """The chunks in ``boxes`` that are missing or not fully generated,
    read once the server has stopped (errors here are real)."""
    with World(world_dir, readonly=True) as w:
        return sorted(c for c in _chunks(boxes)
                      if not w.has_chunk(*c) or not w.read_chunk(*c).is_full)


def build(dest=CACHE):
    """Build the terrain world at ``dest`` (replacing it) and return the
    manifest."""
    work = tempfile.mkdtemp(prefix='mcd_terrain_')
    manifest = {'seed': SEED, 'game_version': version.RECOMMENDED_GAME_VERSION, 'areas': {}}
    try:
        with MinecraftServer(work, level_name='terrain', seed=SEED) as srv:
            for rule, value in (('spawn_mobs', 'false'), ('advance_time', 'false'),
                                ('advance_weather', 'false'), ('random_tick_speed', '0')):
                srv.command('gamerule %s %s' % (rule, value), expect=r'Game ?rule|set to|now')
            boxes = []
            for name, biome, half in AREAS:
                x, y, z = locate(srv, biome)
                box = [(x >> 4) - half, (z >> 4) - half, (x >> 4) + half - 1, (z >> 4) + half - 1]
                srv.command('forceload add %d %d %d %d' % (box[0] * 16, box[1] * 16,
                                                           box[2] * 16 + 15, box[3] * 16 + 15),
                            expect=r'[Mm]arked|force loaded')
                manifest['areas'][name] = {'biome': biome, 'located': [x, y, z], 'chunks': box}
                boxes.append(box)
            # Force-loaded chunks generate in the background; wait until every
            # one is saved fully generated.
            waiting = _chunks(boxes)
            for _ in range(120):
                srv.command('save-all flush', expect=r'Saved the game', timeout=600)
                waiting -= full_chunks(srv.world_dir, waiting)
                if not waiting:
                    break
                time.sleep(2)
            else:
                raise ServerError('The terrain areas never finished generating')
        missing = _unfinished(os.path.join(work, 'terrain'), boxes)
        if missing:
            raise ServerError('%d terrain chunks did not finish generating, e.g. %s'
                              % (len(missing), missing[:5]))
        if os.path.exists(dest):
            shutil.rmtree(dest)
        shutil.copytree(os.path.join(work, 'terrain'), dest)
        for lock in ('session.lock',):
            if os.path.exists(os.path.join(dest, lock)):
                os.remove(os.path.join(dest, lock))
        with open(os.path.join(dest, MANIFEST), 'w') as f:
            json.dump(manifest, f, indent=1)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return manifest


def load(dest=CACHE):
    """The manifest of the terrain world at ``dest``, building the world
    if it is missing."""
    path = os.path.join(dest, MANIFEST)
    if not os.path.exists(path):
        return build(dest)
    with open(path) as f:
        return json.load(f)


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else CACHE
    m = build(out)
    for name, a in m['areas'].items():
        print('%-7s %-24s at %s, chunks %s' % (name, a['biome'], a['located'], a['chunks']))
    print('Wrote', out)
