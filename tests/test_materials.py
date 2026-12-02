import configparser
import os

import pytest

from conftest import ROOT
import materials
from mcworld import BlockState, state_id


def test_every_material_is_a_valid_26_3_state():
    p = configparser.ConfigParser(strict=False, interpolation=None)
    p.read(os.path.join(ROOT, 'materials.cfg'))
    assert len(p.sections()) > 1300
    for sec in p.sections():
        BlockState.parse(p.get(sec, 'state'))     # strict: raises if invalid
    assert materials.num_materials == len(p.sections())


@pytest.mark.parametrize('name,state', [
    # Converted from 1.12 by the game's own upgrade
    ('StoneBrick', 'minecraft:stone_bricks'),
    ('MossyStoneBrick', 'minecraft:mossy_stone_bricks'),
    ('StoneSlab', 'minecraft:smooth_stone_slab[type=bottom,waterlogged=false]'),
    ('StoneStairs', 'minecraft:cobblestone_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]'),
    ('UpperStoneBrickSlab', 'minecraft:stone_brick_slab[type=top,waterlogged=false]'),
    ('TallGrass', 'minecraft:short_grass'),
    ('SmoothSandstone', 'minecraft:cut_sandstone'),
    ('WallSign', 'minecraft:oak_wall_sign[facing=north,waterlogged=false]'),
    # Overrides where the upgrade had no tile entity or neighbours to go on
    ('Torch', 'minecraft:torch'),
    ('RedstoneTorchOn', 'minecraft:redstone_torch[lit=true]'),
    ('FlowerPot', 'minecraft:flower_pot'),
    ('MobHead', 'minecraft:skeleton_skull[powered=false,rotation=0]'),
    ('PurpleShulkerBox', 'minecraft:purple_shulker_box[facing=up]'),
    ('AnvilVeryDmg', 'minecraft:damaged_anvil[facing=north]'),
    ('DoubleFern', 'minecraft:large_fern[half=lower]'),
    # Blocks added since 1.12
    ('WallTorch', 'minecraft:wall_torch[facing=north]'),
    ('DeepslateBricks', 'minecraft:deepslate_bricks'),
    ('PlainStoneSlab', 'minecraft:stone_slab[type=bottom,waterlogged=false]'),
    ('PottedPoppy', 'minecraft:potted_poppy'),
])
def test_material_states(name, state):
    assert getattr(materials, name).state == BlockState.parse(state)


def test_lookups():
    assert materials.materialByName('Stone Brick') is materials.StoneBrick
    assert materials.materialByName('no such material') is None
    assert materials.materialByState(BlockState('stone_bricks')) is materials.StoneBrick
    # Any state of a block finds a material for that block.
    wall_torch = BlockState('wall_torch', {'facing': 'south'})
    assert materials.materialByState(wall_torch).block == 'minecraft:wall_torch'
    assert materials.materialByState(state_id(wall_torch)).block == 'minecraft:wall_torch'


def test_items():
    assert materials.StoneBrick.item == 'minecraft:stone_bricks'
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
        materials.StoneBrick.with_props({'facing': 'west'})


def test_coloured():
    assert materials.coloured(materials.Wool, 'red').block == 'minecraft:red_wool'
    assert materials.coloured(materials.Wool, 'light_blue').block == 'minecraft:light_blue_wool'
    assert materials.coloured(materials.WhiteStainedClay, 'black').block == 'minecraft:black_terracotta'
    banner = materials.coloured(materials.WallBanner, 'cyan')
    assert banner.block == 'minecraft:cyan_wall_banner'
    assert materials.coloured(materials.coloured(materials.Wool, 'light_gray'), 'gray').block == \
        'minecraft:gray_wool'
    with pytest.raises(ValueError):
        materials.coloured(materials.Stone, 'red')
    with pytest.raises(ValueError):
        materials.coloured(materials.Wool, 14)


def test_meta_materials_produce_valid_states():
    for meta in (materials.meta_mossycobble, materials.meta_mossycobblewall,
                 materials.meta_mossystonebrick, materials.meta_stonedungeon,
                 materials.meta_decoratedsandstone, materials.meta_decoratedredsandstone,
                 materials.meta_decoratedprismarine):
        seen = set()
        for i in range(300):
            meta.update(i % 17, i % 23, i % 13, 64, 30, 64)
            seen.add(meta.state)
        assert all(isinstance(s, BlockState) for s in seen) and len(seen) >= 2
