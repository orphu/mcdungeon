"""Fitting blocks to their neighbours: MCDungeon's own pass (mcworld.fitting)
plus the game's, through each chunk's PostProcessing list.

Each case places blocks with the states MCDungeon's rooms write (fences
with no sides, single chests, still fluids) in the fixture world, high in
the air. One copy of each case goes through what MCDungeon does when it
writes a dungeon: chests paired and walls fitted, then the blocks that
depend on their neighbours marked for post processing. An identical copy
is left as written, as a control. The server then loads the chunks and
runs for a few seconds, and each case's expectations are checked against
what the game made of both copies.
"""

import os
import shutil

import pytest

from conftest import FIXTURE
from mcserver import MinecraftServer

from mcworld import World, fitting, needs_post_processing, state_id

Y = 230
# Cases sit 3 blocks apart along z, inside the force-loaded -48..47, with
# the marked and control copies side by side in x. Fluids go in their own
# columns further east so that flowing water can't reach the other cases.
FIRST_Z = -46
# x of the marked and control copies
BLOCKS_X = {True: 16, False: 4}
FLUIDS_X = {True: 40, False: 28}

# name: (blocks placed as (dx, dy, dz, state), checks as (dx, dy, dz,
# state the game should have made, or 'not <state>'))
CASES = {
    'fence line': (
        [(0, 0, 0, 'oak_fence'), (1, 0, 0, 'oak_fence'), (2, 0, 0, 'oak_fence')],
        [(1, 0, 0, 'oak_fence[east=true,west=true,north=false,south=false]'),
         (0, 0, 0, 'oak_fence[east=true,west=false]')]),
    'fence to solid block': (
        [(0, 0, 0, 'stone'), (1, 0, 0, 'oak_fence')],
        [(1, 0, 0, 'oak_fence[west=true,east=false]')]),
    'fence to gate': (
        [(0, 0, 0, 'oak_fence'), (1, 0, 0, 'oak_fence_gate[facing=north]'),
         (2, 0, 0, 'oak_fence')],
        [(0, 0, 0, 'oak_fence[east=true]'), (2, 0, 0, 'oak_fence[west=true]')]),
    'gate in wall': (
        [(0, 0, 0, 'cobblestone_wall'), (1, 0, 0, 'oak_fence_gate[facing=north]'),
         (2, 0, 0, 'cobblestone_wall')],
        [(1, 0, 0, 'oak_fence_gate[in_wall=true]')]),
    'nether brick fence': (
        [(0, 0, 0, 'nether_brick_fence'), (1, 0, 0, 'nether_brick_fence')],
        [(0, 0, 0, 'nether_brick_fence[east=true]')]),
    'glass pane': (
        [(0, 0, 0, 'glass'), (1, 0, 0, 'glass_pane'), (2, 0, 0, 'glass_pane'),
         (3, 0, 0, 'glass')],
        [(1, 0, 0, 'glass_pane[east=true,west=true]'),
         (2, 0, 0, 'glass_pane[east=true,west=true]')]),
    'iron bars': (
        [(0, 0, 0, 'iron_bars'), (1, 0, 0, 'iron_bars'), (2, 0, 0, 'iron_bars')],
        [(1, 0, 0, 'iron_bars[east=true,west=true,north=false]')]),
    'wall': (
        [(0, 0, 0, 'cobblestone_wall'), (1, 0, 0, 'cobblestone_wall'),
         (2, 0, 0, 'cobblestone_wall')],
        [(1, 0, 0, 'cobblestone_wall[east=low,west=low,north=none,up=false]'),
         (0, 0, 0, 'cobblestone_wall[east=low,west=none,up=true]')]),
    'wall under wall': (
        [(0, 0, 0, 'cobblestone_wall'), (1, 0, 0, 'cobblestone_wall'),
         (0, 1, 0, 'cobblestone_wall'), (1, 1, 0, 'cobblestone_wall')],
        [(0, 0, 0, 'cobblestone_wall[east=tall]')]),
    'wall under fitted wall': (
        [(0, 0, 0, 'cobblestone_wall'), (1, 0, 0, 'cobblestone_wall'),
         (0, 1, 0, 'cobblestone_wall[east=low]'), (1, 1, 0, 'cobblestone_wall[west=low]')],
        [(0, 0, 0, 'cobblestone_wall[east=tall]')]),
    # Section boundary: y 239 is the top of one section, 240 the bottom of
    # the next, which the game fits after it.
    'wall under wall across sections': (
        [(0, 9, 0, 'cobblestone_wall'), (1, 9, 0, 'cobblestone_wall'),
         (0, 10, 0, 'cobblestone_wall'), (1, 10, 0, 'cobblestone_wall')],
        [(0, 9, 0, 'cobblestone_wall[east=tall]'), (1, 9, 0, 'cobblestone_wall[west=tall]'),
         (0, 10, 0, 'cobblestone_wall[east=low]')]),
    'stair corner': (
        [(0, 0, 0, 'oak_stairs[facing=east]'), (1, 0, 0, 'oak_stairs[facing=north]')],
        [(0, 0, 0, 'oak_stairs[shape=outer_left]')]),
    'redstone wire': (
        [(0, -1, 0, 'stone'), (1, -1, 0, 'stone'), (2, -1, 0, 'stone'),
         (0, 0, 0, 'redstone_wire'), (1, 0, 0, 'redstone_wire'), (2, 0, 0, 'redstone_wire')],
        [(1, 0, 0, 'redstone_wire[east=side,west=side]')]),
    'double chest': (
        [(0, 0, 0, 'chest[facing=north,type=single]'),
         (1, 0, 0, 'chest[facing=north,type=single]')],
        [(0, 0, 0, 'not chest[type=single]'), (1, 0, 0, 'not chest[type=single]')]),
    'half double chest': (
        [(0, 0, 0, 'chest[facing=north,type=left]'),
         (1, 0, 0, 'chest[facing=north,type=single]')],
        [(1, 0, 0, 'chest[type=right]')]),
    'snowy grass': (
        [(0, 0, 0, 'grass_block[snowy=false]'), (0, 1, 0, 'snow_block')],
        [(0, 0, 0, 'grass_block[snowy=true]')]),
}
FLUID_CASES = {
    'water flows': (
        [(0, 0, 0, 'water[level=0]')],
        [(0, -1, 0, 'water')]),
    'lava flows': (
        [(0, 0, 0, 'lava[level=0]')],
        [(0, -1, 0, 'lava')]),
    'waterlogged block leaks': (
        [(0, 0, 0, 'oak_fence[waterlogged=true]')],
        [(0, -1, 0, 'water')]),
}
ALL = dict(CASES, **FLUID_CASES)


def _origin(name, marked):
    if name in FLUID_CASES:
        i, x = list(FLUID_CASES).index(name), FLUIDS_X[marked]
    else:
        i, x = list(CASES).index(name), BLOCKS_X[marked]
    return x, Y, FIRST_Z + 3 * i


assert -48 <= FIRST_Z - 1 and FIRST_Z + 3 * len(CASES) <= 47


def _state(text):
    return text if text.startswith('minecraft:') else 'minecraft:' + text


def _build(world_dir):
    assert Y + 9 == 239, 'the section boundary case needs Y = 230'
    with World(world_dir) as world:
        for name, (blocks, _) in ALL.items():
            for marked in (True, False):
                ox, oy, oz = _origin(name, marked)
                # Clear the case's space first.
                ys = [dy for _, dy, _, _ in blocks]
                for dx in range(-1, 5):
                    for dy in range(min(ys) - 2, max(ys) + 3):
                        for dz in range(-1, 2):
                            world.set_block(ox + dx, oy + dy, oz + dz, 'minecraft:air')
                placed = []
                for dx, dy, dz, state in blocks:
                    placed.append((ox + dx, oy + dy, oz + dz))
                    world.set_block(*placed[-1], _state(state))
                if not marked:
                    continue
                # What dungeon.py does with the blocks it writes.
                for pos, state in fitting.fit(placed, world.get_block).items():
                    world.set_block(*pos, state, keep_block_entity=True)
                for x, y, z in placed:
                    if needs_post_processing(state_id(world.get_block(x, y, z))):
                        world.get_chunk(x >> 4, z >> 4).post_process(x & 15, y, z & 15)
        world.save()


def _check(srv, origin, check):
    ox, oy, oz = origin
    dx, dy, dz, want = check
    negate = want.startswith('not ')
    hit = srv.block_is(ox + dx, oy + dy, oz + dz, _state(want[4:] if negate else want))
    return hit != negate


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    '''{(case, marked): [(check, passed)]} after the server has loaded
    the cases and run for five seconds of game time.'''
    from test_commands import _wait_ticks
    work = tmp_path_factory.mktemp('postprocess')
    srv_dir = str(work / 'server')
    world_dir = os.path.join(srv_dir, 'world')
    shutil.copytree(FIXTURE, world_dir)
    _build(world_dir)
    out = {}
    with MinecraftServer(srv_dir, level_name='world') as srv:
        srv.command('forceload add -48 -48 47 47', timeout=300)
        _wait_ticks(srv, 100)
        for name, (_, checks) in ALL.items():
            for marked in (True, False):
                origin = _origin(name, marked)
                out[name, marked] = [(c, _check(srv, origin, c)) for c in checks]
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    problems = srv.problems()
    with World(world_dir, readonly=True) as world:
        left = {}
        for name in ALL:
            x, y, z = _origin(name, True)
            pp = world.get_chunk(x >> 4, z >> 4).root.get('PostProcessing')
            left[name] = sum(len(v) for v in pp) if pp is not None else None
        # What the game left at each checked position, for the reports.
        for (name, marked), checks in out.items():
            ox, oy, oz = _origin(name, marked)
            out[name, marked] = [
                (c, ok, str(world.get_block(ox + c[0], oy + c[1], oz + c[2])))
                for c, ok in checks]
    return out, problems, left


@pytest.mark.server
@pytest.mark.parametrize('name', list(ALL))
def test_marked_blocks_are_fitted(results, name):
    out, _, _ = results
    failed = [(c[3], 'got ' + got) for c, ok, got in out[name, True] if not ok]
    assert not failed, failed


@pytest.mark.server
@pytest.mark.parametrize('name', list(ALL))
def test_unmarked_blocks_are_left_alone(results, name):
    '''The control: without the marks, the game leaves the blocks as they
    were written, so it is PostProcessing that fits the marked ones.'''
    out, _, _ = results
    passed = [(c[3], 'got ' + got) for c, ok, got in out[name, False] if ok]
    assert not passed, passed


@pytest.mark.server
def test_game_clears_post_processing(results):
    _, problems, left = results
    assert problems == [] or all('OFFLINE' in p or 'online-mode' in p or 'hackers' in p
                                 or 'make no attempt' in p or 'codename' in p
                                 for p in problems), problems
    assert set(left.values()) == {0}, left
