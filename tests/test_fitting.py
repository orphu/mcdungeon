"""Pairing chests and fitting walls (mcworld.fitting)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcworld import BlockState  # noqa: E402
from mcworld import fitting  # noqa: E402


def _world(blocks):
    '''A get() over {pos: state text}; everything else is air.'''
    states = {p: BlockState.parse(t if t.startswith('minecraft:') else 'minecraft:' + t)
              for p, t in blocks.items()}

    def get(x, y, z):
        return states.get((x, y, z), BlockState('minecraft:air'))
    return get


def _p(state):
    return dict(state.properties)


# --- chests ---

def test_side_by_side_chests_pair():
    blocks = {(0, 0, 0): 'chest[facing=north]', (1, 0, 0): 'chest[facing=north]'}
    out = fitting.pair_chests(blocks, _world(blocks))
    # Facing north, the partner to the east (clockwise) makes this the left half.
    assert _p(out[0, 0, 0])['type'] == 'left'
    assert _p(out[1, 0, 0])['type'] == 'right'
    assert _p(out[0, 0, 0])['facing'] == 'north'


def test_chest_halves_follow_facing():
    blocks = {(0, 0, 0): 'chest[facing=east]', (0, 0, 1): 'chest[facing=east]'}
    out = fitting.pair_chests(blocks, _world(blocks))
    # Facing east, clockwise is south (+z).
    assert _p(out[0, 0, 0])['type'] == 'left' and _p(out[0, 0, 1])['type'] == 'right'


def test_chests_that_dont_pair():
    cases = [
        # Different facing
        {(0, 0, 0): 'chest[facing=north]', (1, 0, 0): 'chest[facing=south]'},
        # One behind the other
        {(0, 0, 0): 'chest[facing=north]', (0, 0, 1): 'chest[facing=north]'},
        # A chest and a trapped chest
        {(0, 0, 0): 'chest[facing=north]', (1, 0, 0): 'trapped_chest[facing=north]'},
        # One on top of the other
        {(0, 0, 0): 'chest[facing=north]', (0, 1, 0): 'chest[facing=north]'},
    ]
    for blocks in cases:
        assert fitting.pair_chests(blocks, _world(blocks)) == {}, blocks


def test_only_listed_chests_pair():
    blocks = {(0, 0, 0): 'chest[facing=north]', (1, 0, 0): 'chest[facing=north]'}
    assert fitting.pair_chests([(0, 0, 0)], _world(blocks)) == {}


def test_three_chests_in_a_row_make_one_double_and_a_single():
    blocks = {(x, 0, 0): 'chest[facing=north]' for x in range(3)}
    out = fitting.pair_chests(blocks, _world(blocks))
    assert sorted(out) == [(0, 0, 0), (1, 0, 0)]


def test_trapped_chests_pair():
    blocks = {(0, 0, 0): 'trapped_chest[facing=west]', (0, 0, -1): 'trapped_chest[facing=west]'}
    out = fitting.pair_chests(blocks, _world(blocks))
    assert {_p(s)['type'] for s in out.values()} == {'left', 'right'}


# --- walls ---

def _fit(blocks, pos=(0, 0, 0)):
    return _p(fitting.fit_wall(pos, _world(blocks)))


def test_lone_wall_is_a_post():
    assert _fit({(0, 0, 0): 'cobblestone_wall'}) == dict(
        north='none', east='none', south='none', west='none', up='true', waterlogged='false')


def test_wall_line():
    blocks = {(x, 0, 0): 'cobblestone_wall' for x in range(3)}
    middle = _fit(blocks, (1, 0, 0))
    assert (middle['east'], middle['west'], middle['north'], middle['up']) == \
        ('low', 'low', 'none', 'false')
    end = _fit(blocks, (0, 0, 0))
    assert (end['east'], end['west'], end['up']) == ('low', 'none', 'true')


def test_wall_connects_to_full_blocks_not_leaves():
    for block, joins in (('stone', True), ('oak_planks', True), ('glass', True),
                         ('iron_bars', True), ('glass_pane', True), ('oak_leaves', False),
                         ('carved_pumpkin', False), ('oak_fence', False), ('torch', False)):
        side = _fit({(0, 0, 0): 'cobblestone_wall', (1, 0, 0): block})['east']
        assert (side != 'none') == joins, block


def test_wall_and_gate():
    # A gate facing north runs east-west, so it joins walls east and west of it.
    assert _fit({(0, 0, 0): 'cobblestone_wall',
                 (1, 0, 0): 'oak_fence_gate[facing=north]'})['east'] == 'low'
    assert _fit({(0, 0, 0): 'cobblestone_wall',
                 (1, 0, 0): 'oak_fence_gate[facing=east]'})['east'] == 'none'


def test_wall_under_a_block_is_tall():
    blocks = {(0, 0, 0): 'cobblestone_wall', (1, 0, 0): 'cobblestone_wall',
              (-1, 0, 0): 'stone', (0, 1, 0): 'stone'}
    fit = _fit(blocks)
    assert (fit['east'], fit['west'], fit['up']) == ('tall', 'tall', 'false')
    # A torch on top keeps the post, and covers no side.
    blocks[0, 1, 0] = 'torch'
    fit = _fit(blocks)
    assert (fit['east'], fit['west'], fit['up']) == ('low', 'low', 'true')


def test_stacked_walls_are_fitted_top_down():
    blocks = {(x, y, 0): 'cobblestone_wall' for x in range(2) for y in range(3)}
    get = _world(blocks)
    out = fitting.fit_walls(blocks, get)
    # The top row is low; the rows under it are tall where the wall above
    # has the same side.
    assert _p(out[0, 2, 0])['east'] == 'low'
    assert _p(out[0, 1, 0])['east'] == 'tall'
    assert _p(out[0, 0, 0])['east'] == 'tall'
    assert _p(out[1, 0, 0])['west'] == 'tall'


def test_wall_under_a_crossing_wall_keeps_its_post():
    # The wall above runs north-south over an east-west wall: its sides cover
    # the centre, not the lower wall's sides.
    blocks = {(0, 0, 0): 'cobblestone_wall', (1, 0, 0): 'stone', (-1, 0, 0): 'stone',
              (0, 1, 0): 'cobblestone_wall[north=low,south=low,up=false]'}
    fit = _fit(blocks)
    assert (fit['east'], fit['west'], fit['up']) == ('low', 'low', 'true')


def test_fit_leaves_other_blocks_alone():
    blocks = {(0, 0, 0): 'stone', (1, 0, 0): 'oak_fence'}
    assert fitting.fit(blocks, _world(blocks)) == {}


def test_wall_data_is_for_this_game_version():
    import json
    from mcworld import RECOMMENDED_DATA_VERSION
    with open(os.path.join(os.path.dirname(fitting.__file__), 'data', 'walls.json')) as f:
        assert json.load(f)['data_version'] == RECOMMENDED_DATA_VERSION
