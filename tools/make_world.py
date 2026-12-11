"""Generate a Minecraft world with a vanilla server.

Downloads the server jar for VERSION if it is not already in the cache
(see tools/fetch_server.py), starts it on a new world, and generates every
chunk within X chunks of the spawn chunk east and west, and Z chunks north
and south. The finished world is written to WORLD, which must not exist.

Usage:
    python tools/make_world.py VERSION X Z WORLD [SEED] [--memory 4G]

For example, ``make_world.py 26.3 10 10 myworld`` makes a 21 x 21 chunk
world (336 x 336 blocks) centred on spawn, with a random seed.

The chunks are generated a batch at a time: one /forceload command covers
at most 256 chunks, and keeping the whole area loaded at once would need a
lot of memory. The force-loading is removed before the world is saved.
Running the server accepts Mojang's EULA (https://aka.ms/MinecraftEULA).
"""

import argparse
import os
import shutil
import sys
import tempfile
import time
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'src')]

import fetch_server  # noqa: E402
from mcdungeon import pmeter  # noqa: E402
from mcserver import MinecraftServer, ServerError, cached_jar, full_chunks  # noqa: E402
from mcworld import World  # noqa: E402

TILE = 16            # tile side in chunks: 256 chunks, the /forceload limit
BATCH = 4            # tiles force-loaded at a time
STALL = 600          # give up if no chunk finishes for this many seconds


def jar_for(version):
    '''The server jar for ``version``, downloaded if needed. Uses a cached
    jar without checking it if Mojang can't be reached.'''
    try:
        return fetch_server.download(version)
    except urllib.error.URLError as e:
        jar = cached_jar(version)
        if os.path.isfile(jar):
            print('Could not reach Mojang (%s); using the cached jar.' % e.reason)
            return jar
        sys.exit('Could not download the %s server: %s' % (version, e.reason))


def tiles(cx0, cz0, cx1, cz1):
    '''The area split into boxes of at most TILE x TILE chunks.'''
    return [(x, z, min(x + TILE - 1, cx1), min(z + TILE - 1, cz1))
            for x in range(cx0, cx1 + 1, TILE) for z in range(cz0, cz1 + 1, TILE)]


def chunks_in(box):
    cx0, cz0, cx1, cz1 = box
    return {(cx, cz) for cx in range(cx0, cx1 + 1) for cz in range(cz0, cz1 + 1)}


def blocks(box):
    '''A chunk box as the block corners /forceload takes.'''
    cx0, cz0, cx1, cz1 = box
    return '%d %d %d %d' % (cx0 * 16, cz0 * 16, cx1 * 16 + 15, cz1 * 16 + 15)


def unfinished(world_dir, area):
    '''The chunks in ``area`` that are missing or not fully generated,
    read once the server has stopped (errors here are real).'''
    with World(world_dir, readonly=True) as w:
        return sorted(c for c in chunks_in(area)
                      if not w.has_chunk(*c) or not w.read_chunk(*c).is_full)


def generate(srv, boxes, total, dimension='minecraft:overworld'):
    '''Generate the chunks in ``boxes`` (in ``dimension``), a batch of
    force-loaded boxes at a time.'''
    run = 'execute in %s run ' % dimension
    pm = pmeter.ProgressMeter()
    pm.init(total, label='Generating chunks:')
    done = 0
    for i in range(0, len(boxes), BATCH):
        batch = boxes[i:i + BATCH]
        for box in batch:
            srv.command(run + 'forceload add ' + blocks(box), expect=r'[Mm]arked|force loaded')
        waiting = set().union(*(chunks_in(b) for b in batch))
        last_progress = time.monotonic()
        while waiting:
            srv.command('save-all flush', expect=r'Saved the game', timeout=600)
            ready = full_chunks(srv.world_dir, waiting, dimension)
            if ready:
                waiting -= ready
                done += len(ready)
                pm.update(done)
                last_progress = time.monotonic()
            elif time.monotonic() - last_progress > STALL:
                raise ServerError('No chunk finished generating in %d seconds; %d still '
                                  'waiting' % (STALL, len(waiting)))
            if waiting:
                time.sleep(.5)
        for box in batch:
            srv.command(run + 'forceload remove ' + blocks(box), expect=r'[Uu]nmarked|no longer')
    pm.set_complete()


def main():
    p = argparse.ArgumentParser(description='Generate a Minecraft world around spawn '
                                'with a vanilla server.')
    p.add_argument('version', help='Minecraft version, e.g. 26.3 or 26.4-rc-1')
    p.add_argument('x', type=int, help='chunks to generate east and west of the spawn chunk')
    p.add_argument('z', type=int, help='chunks to generate north and south of the spawn chunk')
    p.add_argument('world', help='where to write the world; must not exist')
    p.add_argument('seed', nargs='?', help='world seed (default: random)')
    p.add_argument('--memory', default='2G', help='server Java heap (default: 2G)')
    args = p.parse_args()
    if args.x < 0 or args.z < 0:
        p.error('X and Z must be 0 or more')
    dest = os.path.abspath(args.world)
    if os.path.exists(dest):
        p.error('%s already exists' % dest)
    name = os.path.basename(dest)

    jar = jar_for(args.version)
    work = tempfile.mkdtemp(prefix='mcd_world_')
    try:
        with MinecraftServer(work, level_name=name, seed=args.seed, jar=jar,
                             memory=args.memory) as srv:
            srv.command('save-all flush', expect=r'Saved the game', timeout=600)
            with World(srv.world_dir, readonly=True) as w:
                sx, sy, sz = w.spawn
            seed = srv.command('seed', expect=r'Seed: \[(?P<seed>-?\d+)\]').group('seed')
            scx, scz = sx >> 4, sz >> 4
            area = (scx - args.x, scz - args.z, scx + args.x, scz + args.z)
            total = (2 * args.x + 1) * (2 * args.z + 1)
            print('Seed %s, spawn at %d %d %d (chunk %d %d).' % (seed, sx, sy, sz, scx, scz))
            print('Generating chunks %d %d to %d %d (%d chunks).' % (area + (total,)))
            generate(srv, tiles(*area), total)
            # Nothing should stay force-loaded in the saved world.
            srv.command('forceload remove all', expect=r'[Uu]nmarked|[Rr]emoved|no longer')
        # Falling behind is expected while the server is busy generating.
        problems = [l for l in srv.problems() if "Can't keep up" not in l]
        if problems:
            print('The server reported:\n  ' + '\n  '.join(problems))
        missing = unfinished(srv.world_dir, area)
        if missing:
            raise ServerError('%d chunks did not finish generating, e.g. %s'
                              % (len(missing), missing[:5]))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copytree(srv.world_dir, dest)
        lock = os.path.join(dest, 'session.lock')
        if os.path.exists(lock):
            os.remove(lock)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print('Wrote %s (Minecraft %s, seed %s).' % (dest, args.version, seed))


if __name__ == '__main__':
    main()
