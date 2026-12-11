'''Block state property helpers: orientations and rotation.

Dungeon coordinates use the world's horizontal directions (x grows east,
z grows south), so facing names apply unchanged. Rotations are clockwise
quarter turns seen from above.
'''

# Horizontal facings in clockwise order.
FACINGS = ('north', 'east', 'south', 'west')

NORTH, EAST, SOUTH, WEST = FACINGS
UP, DOWN = 'up', 'down'

_OPPOSITE = {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east',
             'up': 'down', 'down': 'up'}


def opposite(facing):
    return _OPPOSITE[facing]


def rotate_facing(facing, turns=1):
    '''Rotate a facing clockwise by quarter turns. Up and down are unchanged.'''
    if facing in ('up', 'down'):
        return facing
    return FACINGS[(FACINGS.index(facing) + turns) % 4]


def stairs(facing, upside_down=False):
    '''Stairs climbing toward ``facing`` (the full-height back is on that side).'''
    return {'facing': facing, 'half': 'top' if upside_down else 'bottom'}


def slab(half='bottom'):
    '''``half`` is 'bottom', 'top' or 'double'.'''
    return {'type': half}


def door(facing, upper=False, hinge='left', open_=False):
    '''A door half. ``facing`` is the direction a player faces when walking
    through it to close it (the side the door sits against).'''
    return {'facing': facing, 'half': 'upper' if upper else 'lower', 'hinge': hinge,
            'open': 'true' if open_ else 'false'}


def trapdoor(facing, upper=False, open_=False):
    return {'facing': facing, 'half': 'top' if upper else 'bottom',
            'open': 'true' if open_ else 'false'}


def axis_for(facing):
    '''Log/pillar axis running along a direction.'''
    return {'north': 'z', 'south': 'z', 'east': 'x', 'west': 'x',
            'up': 'y', 'down': 'y'}[facing]


_RAIL_TURN = {
    'north_south': 'east_west', 'east_west': 'north_south',
    'ascending_north': 'ascending_east', 'ascending_east': 'ascending_south',
    'ascending_south': 'ascending_west', 'ascending_west': 'ascending_north',
    'north_east': 'south_east', 'south_east': 'south_west',
    'south_west': 'north_west', 'north_west': 'north_east',
}


def rotate_props(props, turns=1):
    '''Rotate a set of block state properties clockwise by quarter turns.

    Handles facings, 16-step rotations (signs, banners, heads), axes,
    side connections (fences, walls, panes, redstone, vines) and rail
    shapes. Other properties are returned unchanged.'''
    turns %= 4
    if not turns:
        return dict(props)
    out = {}
    sides = {}
    for k, v in props.items():
        if k == 'facing':
            out[k] = rotate_facing(v, turns)
        elif k == 'rotation':
            out[k] = str((int(v) + 4 * turns) % 16)
        elif k == 'axis' and turns % 2:
            out[k] = {'x': 'z', 'z': 'x'}.get(v, v)
        elif k in FACINGS:
            sides[rotate_facing(k, turns)] = v
        elif k == 'shape' and v in _RAIL_TURN:
            for _ in range(turns):
                v = _RAIL_TURN[v]
            out[k] = v
        else:
            out[k] = v
    out.update(sides)
    return out
