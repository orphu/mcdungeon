import random

import pytest

import conftest  # noqa: F401  (puts the repo on the path)
from mcdungeon import materials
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
    # The game's map colour, and the nearest terminal colour.
    stone = materials.get('minecraft:stone')
    assert (stone.char, stone.color_name, stone.rgb) == ('O', 'GREY', '#707070')
    assert materials.get('minecraft:stone_bricks').char == '#'
    assert materials.get('minecraft:spawner').char == 'S'
    # Characters follow the kind of block, and some states.
    assert materials.get('minecraft:stone_brick_stairs').char == 'L'
    assert materials.get('minecraft:oak_slab[type=top]').char == 'd'
    assert materials.get('minecraft:oak_slab[type=double]').char == 'D'
    assert materials.get('minecraft:air').char == ' '
    # Blocks the game draws nothing for on its maps have no colour of their own.
    glass = materials.get('minecraft:glass')
    assert glass.rgb is None and glass.color_name == 'GREY'
    # Colours can change with the state (a log's end grain).
    assert materials.get('minecraft:oak_log[axis=x]').rgb != \
        materials.get('minecraft:oak_log[axis=y]').rgb


def test_tables_name_real_blocks_and_states():
    from mcworld import traits
    from mcworld.blocks import _BLOCKS, known_block
    # Every block has a style, and every listed state is a real one.
    assert set(traits._STYLES) == set(_BLOCKS)
    for table in (traits._STYLES, traits._VINES, traits._HEIGHTMAPS):
        for name, entry in table.items():
            for alt in entry.get('states', ()):
                BlockState(name, alt['when'])        # strict: raises if invalid
    for name, style in traits._STYLES.items():
        for s in [style] + style.get('states', []):
            assert s['color'] in materials.HTML_COLORS, name
            assert len(s['char']) == 1, name
    for name, entry in traits._VINES.items():
        for v in [entry] + entry.get('states', []):
            assert set(v['faces']) <= traits.FACES, name
    for name, entry in traits._HEIGHTMAPS.items():
        for v in [entry] + entry.get('states', []):
            assert set(v['types']) <= set(traits.HEIGHTMAP_TYPES), name
    for name in traits.GROUND_BLOCKS:
        assert known_block(name), name


def test_heightmap_types():
    """The heightmaps a block counts in, by the game's rules."""
    from mcworld.traits import HEIGHTMAP_TYPES, heightmap_types
    assert set(HEIGHTMAP_TYPES) == {'WORLD_SURFACE', 'OCEAN_FLOOR', 'MOTION_BLOCKING',
                                    'MOTION_BLOCKING_NO_LEAVES'}
    every = set(HEIGHTMAP_TYPES)

    def types(spec):
        return heightmap_types(BlockState.parse(spec))
    assert types('minecraft:air') == types('minecraft:cave_air') == set()
    assert types('minecraft:stone') == types('minecraft:glass') == every
    # Things you can walk through are only the surface.
    for thin in ('minecraft:cobweb', 'minecraft:torch', 'minecraft:short_grass'):
        assert types(thin) == {'WORLD_SURFACE'}, thin
    # Water blocks motion for rain and mobs, but is not the ocean floor.
    assert types('minecraft:water') == every - {'OCEAN_FLOOR'}
    assert types('minecraft:kelp') == every - {'OCEAN_FLOOR'}
    assert types('minecraft:oak_leaves[waterlogged=false]') == every - {'MOTION_BLOCKING_NO_LEAVES'}
    assert types('minecraft:oak_leaves[waterlogged=true]') == every


def test_ground():
    for ground in ('minecraft:stone', 'minecraft:grass_block', 'minecraft:deepslate',
                   'minecraft:tuff', 'minecraft:mud', 'minecraft:sand',
                   'minecraft:netherrack', 'minecraft:end_stone', 'minecraft:red_terracotta'):
        assert ground in materials.heightmap_solids, ground
    # Not trees, plants, buildings or things that aren't full cubes.
    for not_ground in ('minecraft:oak_leaves', 'minecraft:oak_log', 'minecraft:short_grass',
                       'minecraft:cobblestone', 'minecraft:stone_bricks', 'minecraft:snow',
                       'minecraft:water', 'minecraft:air', 'minecraft:amethyst_cluster'):
        assert not_ground not in materials.heightmap_solids, not_ground
    assert materials.get('minecraft:stone') in materials.heightmap_solids
    assert BlockState('grass_block', {'snowy': 'true'}) in materials.heightmap_solids
    assert state_id(BlockState('stone')) in materials.heightmap_solids


def test_full_faces():
    """Faces vines grow on and things stand on, by the game's rule."""
    stone = materials.get('minecraft:stone')
    assert all(materials.full_face(stone, f) for f in ('up', 'down', 'north', 'east'))
    # Glass and planks hold vines in the game.
    assert materials.full_face(materials.get('minecraft:glass'), 'north')
    assert materials.full_face(materials.get('minecraft:oak_planks'), 'west')
    # Slabs and stairs have full faces only on some sides.
    bottom = BlockState.parse('minecraft:oak_slab[type=bottom]')
    assert materials.full_face(bottom, 'down') and not materials.full_face(bottom, 'up')
    assert not materials.full_face(bottom, 'north')
    assert materials.full_face(BlockState.parse('minecraft:oak_slab[type=double]'), 'north')
    stairs = BlockState.parse('minecraft:stone_brick_stairs[facing=east,half=bottom]')
    assert materials.full_face(stairs, 'east') and not materials.full_face(stairs, 'west')
    for none in ('minecraft:air', 'minecraft:torch', 'minecraft:oak_fence'):
        assert not materials.full_face(materials.get(none), 'north'), none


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
        'meta_castlewall': {'stone', 'andesite', 'stone_bricks'},
    }
    random.seed(0)
    for name, blocks in want.items():
        meta = getattr(materials, name)
        seen = set()
        for i in range(300):
            meta.update(i % 17, i % 23, i % 13, 64, 30, 64)
            seen.add(meta.state.name)
        assert seen <= {'minecraft:' + b for b in blocks} and len(seen) > 1, (name, seen)
