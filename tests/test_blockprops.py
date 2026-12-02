import pytest

import blockprops as bp
import materials


def test_facings():
    assert bp.rotate_facing('north') == 'east'
    assert bp.rotate_facing('west', 1) == 'north'
    assert bp.rotate_facing('north', -1) == 'west'
    assert bp.rotate_facing('east', 6) == 'west'
    assert bp.rotate_facing('up', 1) == 'up'
    assert [bp.opposite(f) for f in bp.FACINGS] == ['south', 'west', 'north', 'east']


def test_helpers_make_valid_states():
    for f in bp.FACINGS:
        for upside_down in (False, True):
            materials.StoneBrickStairs.with_props(bp.stairs(f, upside_down))
        for upper in (False, True):
            for hinge in ('left', 'right'):
                materials.OakDoor.with_props(bp.door(f, upper, hinge))
            materials.OakTrapdoor.with_props(bp.trapdoor(f, upper))
        materials.OakWood.with_props({'axis': bp.axis_for(f)})
    for half in ('bottom', 'top', 'double'):
        materials.StoneBrickSlab.with_props(bp.slab(half))


def test_rotate_props():
    p = {'facing': 'north', 'half': 'top', 'shape': 'inner_left'}
    assert bp.rotate_props(p, 1) == {'facing': 'east', 'half': 'top', 'shape': 'inner_left'}
    assert bp.rotate_props({'rotation': '14'}, 1) == {'rotation': '2'}
    assert bp.rotate_props({'axis': 'x'}, 1) == {'axis': 'z'}
    assert bp.rotate_props({'axis': 'y'}, 3) == {'axis': 'y'}
    assert bp.rotate_props({'axis': 'x'}, 2) == {'axis': 'x'}
    assert bp.rotate_props({'north': 'true', 'east': 'false', 'south': 'false', 'west': 'false'}, 1) == \
        {'north': 'false', 'east': 'true', 'south': 'false', 'west': 'false'}
    assert bp.rotate_props({'shape': 'ascending_north'}, 1) == {'shape': 'ascending_east'}
    assert bp.rotate_props({'shape': 'north_west'}, 2) == {'shape': 'south_east'}
    assert bp.rotate_props(p, 4) == p


@pytest.mark.parametrize('turns', range(4))
def test_rotated_props_stay_valid(turns):
    cases = [
        (materials.StoneBrickStairs, bp.stairs('north', True)),
        (materials.OakSign, {'rotation': '5'}),
        (materials.OakFence, {'north': 'true', 'west': 'true'}),
        (materials.Rail, {'shape': 'ascending_south'}),
        (materials.OakWood, {'axis': 'x'}),
    ]
    for mat, props in cases:
        mat.with_props(bp.rotate_props(props, turns))
