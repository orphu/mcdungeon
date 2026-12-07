import random

import pytest

import conftest  # noqa: F401  (puts the repo on the path)
import materials
from mcworld import BlockState, state_id


def test_get_fills_in_defaults_and_caches():
    stairs = materials.get('minecraft:oak_stairs')
    full = 'minecraft:oak_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]'
    assert stairs.state == BlockState.parse(full)
    assert stairs.block == 'minecraft:oak_stairs'
    # The same state always gives the same material, however it is given.
    assert materials.get(full) is stairs
    assert materials.get(BlockState('oak_stairs')) is stairs
    assert materials.get(state_id(BlockState('oak_stairs'))) is stairs
    assert materials.get('minecraft:oak_stairs[facing=east]') is not stairs


@pytest.mark.parametrize('spec', ['minecraft:no_such_block', 'Oak Planks',
                                  'minecraft:oak_slab[type=sideways]',
                                  'minecraft:stone[facing=north]'])
def test_get_refuses_what_minecraft_does_not_have(spec):
    with pytest.raises(ValueError):
        materials.get(spec)


def test_every_block_has_a_material():
    from mcworld.blocks import _BLOCKS
    for name in _BLOCKS:
        assert materials.get(name).block == name


def test_map_style():
    stone = materials.get('minecraft:stone')
    assert (stone.char, stone.color_name) == ('O', 'GREY')
    # Some blocks look different in some states.
    assert materials.get('minecraft:oak_slab[type=top]').char == 'd'
    assert materials.get('minecraft:oak_slab[type=double]').char == 'D'
    assert materials.get('minecraft:furnace').color_name == 'DGREY'
    assert materials.get('minecraft:furnace[lit=true]').color_name == 'RED'
    # A block with no style is a blank.
    from mcworld import traits
    from mcworld.blocks import _BLOCKS
    unstyled = next(b for b in sorted(_BLOCKS) if b not in traits._STYLES)
    mat = materials.get(unstyled)
    assert (mat.char, mat.color_name) == traits.DEFAULT_STYLE


def test_tables_name_real_blocks_and_states():
    from mcworld import traits
    from mcworld.blocks import known_block
    for name, style in traits._STYLES.items():
        assert known_block(name), name
        assert style['color'] in materials.HTML_COLORS, name
        for alt in style.get('states', ()):
            BlockState(name, alt['when'])        # strict: raises if invalid
            assert alt['color'] in materials.HTML_COLORS, name
    for name in traits.GROUND_BLOCKS | traits.VINE_BLOCKS:
        assert known_block(name), name


def test_ground_and_vine_sets():
    for ground in ('minecraft:stone', 'minecraft:grass_block', 'minecraft:deepslate',
                   'minecraft:tuff', 'minecraft:mud', 'minecraft:sand'):
        assert ground in materials.heightmap_solids
    assert 'minecraft:oak_leaves' not in materials.heightmap_solids
    assert materials.get('minecraft:stone') in materials.heightmap_solids
    assert BlockState('grass_block', {'snowy': 'true'}) in materials.heightmap_solids
    assert state_id(BlockState('stone')) in materials.heightmap_solids
    assert materials.get('minecraft:stone') in materials.vine_solids
    assert materials.get('minecraft:glass') not in materials.vine_solids


def test_air():
    for air in ('minecraft:air', 'minecraft:cave_air', 'minecraft:void_air'):
        assert materials.is_air(air)
    assert materials.is_air(materials.get('minecraft:air'))
    assert materials.is_air(0)
    assert not materials.is_air(materials.get('minecraft:stone'))


def test_with_props():
    s = materials.get('minecraft:stone_brick_stairs[facing=east]').with_props({'facing': 'west', 'half': 'top'})
    assert s['facing'] == 'west' and s['half'] == 'top'
    assert materials.get('minecraft:stone_brick_stairs[facing=east]').with_props(None) is materials.get('minecraft:stone_brick_stairs[facing=east]').state
    with pytest.raises(ValueError):
        materials.get('minecraft:stone_bricks').with_props({'facing': 'west'})


def test_coloured():
    assert materials.coloured(materials.get('minecraft:white_wool'), 'red').block == 'minecraft:red_wool'
    assert materials.coloured(materials.get('minecraft:white_wool'), 'light_blue').block == 'minecraft:light_blue_wool'
    assert materials.coloured(materials.get('minecraft:white_terracotta'), 'black').block == 'minecraft:black_terracotta'
    banner = materials.coloured(materials.get('minecraft:white_wall_banner'), 'cyan')
    assert banner.block == 'minecraft:cyan_wall_banner'
    assert materials.coloured(materials.coloured(materials.get('minecraft:white_wool'), 'light_gray'), 'gray').block == \
        'minecraft:gray_wool'
    with pytest.raises(ValueError):
        materials.coloured(materials.get('minecraft:stone'), 'red')
    with pytest.raises(ValueError):
        materials.coloured(materials.get('minecraft:white_wool'), 14)


def test_meta_materials_mix_their_blocks():
    """Each meta material picks only among its own blocks, and more than
    one of them as the position changes."""
    want = {
        'meta_mossycobble': {'cobblestone', 'mossy_cobblestone'},
        'meta_mossycobblewall': {'cobblestone_wall', 'mossy_cobblestone_wall'},
        'meta_mossystonebrick': {'stone_bricks', 'mossy_stone_bricks', 'cracked_stone_bricks',
                                 'chiseled_stone_bricks'},
        'meta_stonedungeon': {'stone_bricks', 'mossy_stone_bricks', 'cracked_stone_bricks',
                              'chiseled_stone_bricks', 'cobblestone', 'mossy_cobblestone'},
        'meta_decoratedsandstone': {'sandstone', 'cut_sandstone', 'chiseled_sandstone'},
        'meta_decoratedredsandstone': {'red_sandstone', 'cut_red_sandstone',
                                       'chiseled_red_sandstone'},
        'meta_decoratedprismarine': {'prismarine', 'prismarine_bricks'},
    }
    random.seed(0)
    for name, blocks in want.items():
        meta = getattr(materials, name)
        seen = set()
        for i in range(300):
            meta.update(i % 17, i % 23, i % 13, 64, 30, 64)
            seen.add(meta.state.name)
        assert seen <= {'minecraft:' + b for b in blocks} and len(seen) > 1, (name, seen)
