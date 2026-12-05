import configparser
import os
import random

import pytest

from conftest import ROOT
import materials
from mcworld import BlockState, state_id


def test_every_material_is_a_valid_state():
    p = configparser.ConfigParser(strict=False, interpolation=None)
    p.read(os.path.join(ROOT, 'materials.cfg'))
    assert len(p.sections()) > 1300
    for sec in p.sections():
        BlockState.parse(p.get(sec, 'state'))     # strict: raises if invalid
    assert materials.num_materials == len(p.sections())


# Materials whose state has properties (plain blocks are covered by
# test_materials_are_named_after_their_blocks).
@pytest.mark.parametrize('name,state', [
    ('SmoothStoneSlab', 'minecraft:smooth_stone_slab[type=bottom,waterlogged=false]'),
    ('StoneSlab', 'minecraft:stone_slab[type=bottom,waterlogged=false]'),
    ('CobblestoneStairs', 'minecraft:cobblestone_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]'),
    ('TopStoneBrickSlab', 'minecraft:stone_brick_slab[type=top,waterlogged=false]'),
    ('OakWallSign', 'minecraft:oak_wall_sign[facing=north,waterlogged=false]'),
    ('RedstoneTorch', 'minecraft:redstone_torch[lit=true]'),
    ('UnlitRedstoneTorch', 'minecraft:redstone_torch[lit=false]'),
    ('SkeletonSkull', 'minecraft:skeleton_skull[powered=false,rotation=0]'),
    ('PurpleShulkerBox', 'minecraft:purple_shulker_box[facing=up]'),
    ('DamagedAnvil', 'minecraft:damaged_anvil[facing=north]'),
    ('LargeFern', 'minecraft:large_fern[half=lower]'),
    ('WallTorch', 'minecraft:wall_torch[facing=north]'),
])
def test_material_states(name, state):
    assert getattr(materials, name).state == BlockState.parse(state)


# Words in front of a block's name that tell its extra materials apart,
# from the state they have: Top Oak Slab, Lit Furnace...
QUALIFIERS = {'top': ('type', 'top'), 'double': ('type', 'double'), 'lit': ('lit', 'true'),
              'unlit': ('lit', 'false'), 'powered': ('powered', 'true'),
              'inverted': ('inverted', 'true')}


def test_materials_are_named_after_their_blocks():
    p = configparser.ConfigParser(strict=False, interpolation=None)
    p.read(os.path.join(ROOT, 'materials.cfg'))
    wrong = []
    for sec in p.sections():
        state = BlockState.parse(p.get(sec, 'state'))
        words = sec.lower().split()
        while words[0] in QUALIFIERS and '_'.join(words) != state.name.split(':')[1]:
            k, v = QUALIFIERS[words.pop(0)]
            if state[k] != v:
                wrong.append((sec, str(state)))
        if '_'.join(words) != state.name.split(':')[1]:
            wrong.append((sec, str(state)))
    assert wrong == []


def test_lookups():
    assert materials.materialByName('Stone Bricks') is materials.StoneBricks
    assert materials.materialByName('no such material') is None
    assert materials.materialByState(BlockState('stone_bricks')) is materials.StoneBricks
    # Any state of a block finds a material for that block.
    wall_torch = BlockState('wall_torch', {'facing': 'south'})
    assert materials.materialByState(wall_torch).block == 'minecraft:wall_torch'
    assert materials.materialByState(state_id(wall_torch)).block == 'minecraft:wall_torch'


def test_items():
    assert materials.StoneBricks.item == 'minecraft:stone_bricks'
    assert materials.WallTorch.item == 'minecraft:torch'
    assert materials.RedstoneWire.item == 'minecraft:redstone'
    assert materials.Water.item is None


def test_ground_and_vine_sets():
    for ground in ('minecraft:stone', 'minecraft:grass_block', 'minecraft:deepslate',
                   'minecraft:tuff', 'minecraft:mud', 'minecraft:sand'):
        assert ground in materials.heightmap_solids
    assert 'minecraft:oak_leaves' not in materials.heightmap_solids
    assert materials.Stone in materials.heightmap_solids
    assert BlockState('grass_block', {'snowy': 'true'}) in materials.heightmap_solids
    assert state_id(BlockState('stone')) in materials.heightmap_solids
    assert materials.Stone in materials.vine_solids
    assert materials.Glass not in materials.vine_solids


def test_air():
    for air in ('minecraft:air', 'minecraft:cave_air', 'minecraft:void_air'):
        assert materials.is_air(air)
    assert materials.is_air(materials.Air)
    assert materials.is_air(0)
    assert not materials.is_air(materials.Stone)


def test_with_props():
    s = materials.StoneBrickStairs.with_props({'facing': 'west', 'half': 'top'})
    assert s['facing'] == 'west' and s['half'] == 'top'
    assert materials.StoneBrickStairs.with_props(None) is materials.StoneBrickStairs.state
    with pytest.raises(ValueError):
        materials.StoneBricks.with_props({'facing': 'west'})


def test_coloured():
    assert materials.coloured(materials.WhiteWool, 'red').block == 'minecraft:red_wool'
    assert materials.coloured(materials.WhiteWool, 'light_blue').block == 'minecraft:light_blue_wool'
    assert materials.coloured(materials.WhiteTerracotta, 'black').block == 'minecraft:black_terracotta'
    banner = materials.coloured(materials.WhiteWallBanner, 'cyan')
    assert banner.block == 'minecraft:cyan_wall_banner'
    assert materials.coloured(materials.coloured(materials.WhiteWool, 'light_gray'), 'gray').block == \
        'minecraft:gray_wool'
    with pytest.raises(ValueError):
        materials.coloured(materials.Stone, 'red')
    with pytest.raises(ValueError):
        materials.coloured(materials.WhiteWool, 14)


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
