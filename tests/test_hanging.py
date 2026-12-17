"""Paintings and item frames: where MCDungeon puts them, and that the game
keeps them there."""

import os
import shutil
import sys

import pytest

from conftest import FIXTURE, ROOT

os.chdir(ROOT)
sys.argv = sys.argv[:1]

from mcdungeon import mctags  # noqa: E402
from mcdungeon import utils  # noqa: E402
from mcdungeon.utils import Vec  # noqa: E402
from mcserver import MinecraftServer  # noqa: E402
from mcworld import BlockState, World, game  # noqa: E402

DUNGEON_Y = 120      # a dungeon's origin; dungeon y grows downward
FACINGS = {'S': (0, 0, 1), 'N': (0, 0, -1), 'E': (1, 0, 0), 'W': (-1, 0, 0)}


def place(kind, wall, facing, variant=None):
    '''A hanging entity on the world block ``wall``, as a dungeon places it.'''
    local = Vec(wall[0], DUNGEON_Y - wall[1], wall[2])
    if kind == 'painting':
        e = utils.get_entity_other_tags('painting', Pos=local, Facing=facing,
                                        Variant=variant)
    else:
        e = utils.get_entity_other_tags('item_frame', Pos=local, Facing=facing)
    bx, by, bz = (int(v) for v in e['block_pos'])
    e['block_pos'] = mctags.IntArray([bx, DUNGEON_Y - by, bz])
    utils.hanging_pos(e)
    return e


def covered(e, width, height):
    '''The blocks a hanging entity covers, from its Pos as the game sees it.'''
    px, py, pz = (float(v) for v in e['Pos'])
    f = {0: 'S', 1: 'W', 2: 'N', 3: 'E'}[int(e['facing'])] if 'facing' in e else \
        {3: 'S', 2: 'N', 4: 'W', 5: 'E'}[int(e['Facing'])]
    out = FACINGS[f]
    # Step back out of the wall into the block in front of it
    cx, cz = px + out[0] * 0.25, pz + out[2] * 0.25
    ys = range(int(round(py - height / 2.0)), int(round(py + height / 2.0)))
    if f in 'NS':
        xs = range(int(round(cx - width / 2.0)), int(round(cx + width / 2.0)))
        return {(x, y, int(cz // 1)) for x in xs for y in ys}
    zs = range(int(round(cz - width / 2.0)), int(round(cz + width / 2.0)))
    return {(int(cx // 1), y, z) for z in zs for y in ys}


def _one_variant_per_size():
    by_size = {}
    for variant, size in sorted(game.PAINTING_VARIANTS.items()):
        by_size.setdefault(tuple(size), variant)
    return sorted(by_size.values())


@pytest.mark.parametrize('variant', _one_variant_per_size())
@pytest.mark.parametrize('facing', 'NSEW')
def test_painting_covers_the_wall_it_was_given(variant, facing):
    width, height = game.PAINTING_VARIANTS[variant]
    wall = (10, 60, -30)
    e = place('painting', wall, facing, variant)
    out = FACINGS[facing]
    front = (wall[0] + out[0], wall[1], wall[2] + out[2])
    if facing in 'NS':
        want = {(front[0] + a, front[1] + h, front[2]) for a in range(width) for h in range(height)}
    else:
        want = {(front[0], front[1] + h, front[2] + a) for a in range(width) for h in range(height)}
    assert covered(e, width, height) == want
    assert tuple(int(v) for v in e['block_pos']) in want


def test_item_frame_hangs_in_front_of_its_wall():
    for facing, out in FACINGS.items():
        e = place('item_frame', (5, 70, 5), facing)
        assert [int(v) for v in e['block_pos']] == [5 + out[0], 70, 5 + out[2]]


@pytest.mark.server
def test_game_keeps_hanging_entities_where_we_put_them(tmp_path):
    """The game works out a hanging entity's Pos from its block_pos, and
    removes ones that do not fit. Every size and facing comes back as written."""
    world = str(tmp_path / 'server' / 'world')
    shutil.copytree(FIXTURE, world)
    stone, air = BlockState('minecraft:stone'), BlockState('minecraft:air')
    placed = {}
    variants = [(v, game.PAINTING_VARIANTS[v]) for v in sorted(game.PAINTING_VARIANTS)]
    seen_sizes, cases = set(), []
    for v, size in variants:
        if tuple(size) not in seen_sizes:
            seen_sizes.add(tuple(size))
            cases.append(('painting', v))
    cases.append(('item_frame', None))
    with World(world) as w:
        for i, (kind, variant) in enumerate(cases):
            for j, facing in enumerate('SNEW'):
                wall = (i * 8, 100, j * 8 - 20)
                for a in range(-1, 6):
                    for h in range(-1, 6):
                        for d in (-1, 0, 1):
                            if facing in 'NS':
                                p = (wall[0] + a, wall[1] + h, wall[2] + d)
                            else:
                                p = (wall[0] + d, wall[1] + h, wall[2] + a)
                            w.set_block(*p, stone if d == 0 else air)
                e = place(kind, wall, facing, variant)
                w.add_entity(e)
                placed[tuple(int(v) for v in e['block_pos'])] = [float(v) for v in e['Pos']]
        w.save()
    with MinecraftServer(str(tmp_path / 'server'), level_name='world') as srv:
        srv.command('forceload add -16 -32 %d 16' % (len(cases) * 8 + 16), timeout=300)
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    after = {}
    with World(world, readonly=True) as w:
        for cx, cz in w.chunk_positions():
            for e in w.entities(cx, cz):
                if str(e['id']) in ('minecraft:painting', 'minecraft:item_frame'):
                    after[tuple(int(v) for v in e['block_pos'])] = [float(v) for v in e['Pos']]
    assert len(placed) == len(cases) * 4
    assert {k: after.get(k) for k in placed} == placed
