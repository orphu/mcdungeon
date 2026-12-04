import pytest

from mcworld import blocks
from mcworld.blocks import AIR, BlockState, BlockStateError


def test_defaults_are_filled_in():
    s = BlockState('minecraft:oak_stairs')
    assert s['facing'] == 'north' and s['half'] == 'bottom' and s['waterlogged'] == 'false'
    assert s.is_default()
    assert s == BlockState.parse('minecraft:oak_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]')


def test_parse_and_str_round_trip():
    s = BlockState.parse('oak_stairs[ half=top , facing=east ]')
    assert s.name == 'minecraft:oak_stairs'
    assert str(s) == 'minecraft:oak_stairs[facing=east,half=top,shape=straight,waterlogged=false]'
    assert BlockState.parse(str(s)) == s
    assert not s.is_default()


def test_properties_without_values_block():
    assert str(BlockState('stone_bricks')) == 'minecraft:stone_bricks'
    assert BlockState('stone_bricks').is_default()


def test_bool_and_int_property_values():
    assert BlockState('oak_door', {'open': True})['open'] == 'true'
    assert BlockState('oak_sign', {'rotation': 4})['rotation'] == '4'


def test_validation():
    with pytest.raises(BlockStateError, match='no property'):
        BlockState('stone', {'facing': 'east'})
    with pytest.raises(BlockStateError, match='not one of'):
        BlockState('oak_stairs', {'facing': 'up'})
    with pytest.raises(BlockStateError):
        BlockState.parse('not a [ state')


def test_unknown_blocks_kept_as_given():
    s = BlockState('somemod:widget', {'level': '3'})
    assert str(s) == 'somemod:widget[level=3]'
    assert not blocks.known_block('somemod:widget')


def test_with_properties_and_hashing():
    a = BlockState('oak_stairs', {'facing': 'east'})
    b = a.with_properties(half='top')
    assert b['half'] == 'top' and b['facing'] == 'east' and a['half'] == 'bottom'
    assert len({a, BlockState.parse(str(a)), b}) == 2
    with pytest.raises(AttributeError):
        a.name = 'x'


def test_interning():
    assert blocks.state_id(AIR) == 0
    sid = blocks.state_id('minecraft:red_wool')
    assert blocks.state_id(BlockState('red_wool')) == sid
    assert blocks.state(sid) == BlockState('red_wool')


def test_table_matches_target_version():
    from mcworld import version
    assert blocks.TABLE_DATA_VERSION == version.RECOMMENDED_DATA_VERSION
    assert blocks.known_block('minecraft:copper_bulb')     # a recent block


def test_block_entity_types_come_from_the_game():
    import json
    import os
    with open(os.path.join(os.path.dirname(blocks.__file__), 'data', 'block_entities.json')) as f:
        data = json.load(f)
    assert data['data_version'] == blocks.TABLE_DATA_VERSION
    assert all(blocks.known_block(b) for b in data['block_entities'])
    assert blocks.block_entity_type('chest') == 'minecraft:chest'
    assert blocks.block_entity_type('minecraft:spawner') == 'minecraft:mob_spawner'
    assert blocks.block_entity_type('creeper_wall_head') == 'minecraft:skull'
    assert blocks.block_entity_type('red_wall_banner') == 'minecraft:banner'
    assert blocks.block_entity_type('chiseled_stone_bricks') is None
    assert blocks.block_entity_type('red_bed') is None       # no longer has one
