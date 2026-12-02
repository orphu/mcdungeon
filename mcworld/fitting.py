"""Fitting blocks to their neighbours where the game won't do it on load.

The game fits most blocks to their neighbours itself when a chunk loads,
if they are listed in its PostProcessing (see Chunk.post_process). Two
things it gets wrong or doesn't do there:

* Chests. The game never pairs two single chests into a double chest; it
  only does that when a player places one. ``pair_chests`` pairs them.
* Walls under walls. A wall's sides are tall when the block above covers
  them, and the game fits each listed block once, with its neighbours as
  they are at the time. A wall fitted before the wall above it comes out
  low. ``fit_walls`` works each wall out from the top down, so the wall
  above is already right.

Both work on a ``get(x, y, z) -> BlockState`` function and return
{(x, y, z): BlockState} for the blocks that change.

Which blocks a wall connects to and is covered by comes from the game, in
mcworld/data/walls.json (made by tools/gen_wall_data.py).
"""

import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'walls.json')) as _f:
    _WALLS = json.load(_f)
_CONNECTS = frozenset(_WALLS['connects'])
_COVERS_SIDE = frozenset(_WALLS['covers_side'])
_RAISES_POST = frozenset(_WALLS['raises_post'])

SIDES = {'north': (0, 0, -1), 'east': (1, 0, 0), 'south': (0, 0, 1), 'west': (-1, 0, 0)}
_CLOCKWISE = {'north': 'east', 'east': 'south', 'south': 'west', 'west': 'north'}
_COUNTER_CLOCKWISE = {v: k for k, v in _CLOCKWISE.items()}
_OPPOSITE = {'north': 'south', 'south': 'north', 'east': 'west', 'west': 'east'}
CHESTS = ('minecraft:chest', 'minecraft:trapped_chest')


def _add(pos, d):
    return pos[0] + d[0], pos[1] + d[1], pos[2] + d[2]


def _props(state):
    return dict(state.properties)


# --- chests ---

def pair_chests(positions, get):
    """Pair single chests in ``positions`` that sit side by side, facing the
    same way, with a single chest of the same kind also in ``positions``.
    A chest is the left half when its partner is clockwise of its facing."""
    positions = set(positions)
    out = {}
    paired = set()
    for pos in sorted(positions):
        if pos in paired:
            continue
        s = get(*pos)
        p = _props(s)
        if s.name not in CHESTS or p.get('type') != 'single':
            continue
        facing = p['facing']
        for side, half, other_half in ((_CLOCKWISE[facing], 'left', 'right'),
                                       (_COUNTER_CLOCKWISE[facing], 'right', 'left')):
            other = _add(pos, SIDES[side])
            if other not in positions or other in paired:
                continue
            o = get(*other)
            op = _props(o)
            if o.name == s.name and op.get('type') == 'single' and op['facing'] == facing:
                out[pos] = s.with_properties(type=half)
                out[other] = o.with_properties(type=other_half)
                paired |= {pos, other}
                break
    return out


# --- walls ---

def is_wall(state):
    return state.name.endswith('_wall') and 'up' in _props(state) and 'east' in _props(state)


def _connects(wall_side, n):
    '''Does a wall connect, on ``wall_side``, to block state ``n``?'''
    if is_wall(n):
        return True
    p = _props(n)
    if n.name.endswith('_fence_gate'):
        # Gates join walls along their length: a gate facing north or south
        # runs east-west.
        return p['facing'] not in (wall_side, _OPPOSITE[wall_side])
    return n.name in _CONNECTS


def _covers(side, above):
    '''Does the block above a wall cover the wall's ``side``, making it tall?'''
    if is_wall(above):
        return _props(above)[side] != 'none'
    return above.name in _COVERS_SIDE


def _raise_post(sides, above):
    '''Port of the game's rule for a wall's centre post.'''
    if is_wall(above) and _props(above)['up'] == 'true':
        return True
    n, e, s, w = (sides[k] for k in ('north', 'east', 'south', 'west'))
    if (n == s == e == w == 'none') or ((n == 'none') != (s == 'none')) or \
            ((e == 'none') != (w == 'none')):
        return True
    if (n == 'tall' and s == 'tall') or (e == 'tall' and w == 'tall'):
        return False
    if is_wall(above):
        # Any side of a wall above runs over the centre.
        return any(_props(above)[k] != 'none' for k in SIDES)
    return above.name in _RAISES_POST


def fit_wall(pos, get):
    """The state of the wall at ``pos`` fitted to its neighbours (as ``get``
    reports them), or None if it isn't a wall."""
    s = get(*pos)
    if not is_wall(s):
        return None
    above = get(*_add(pos, (0, 1, 0)))
    sides = {}
    for side, d in SIDES.items():
        if _connects(side, get(*_add(pos, d))):
            sides[side] = 'tall' if _covers(side, above) else 'low'
        else:
            sides[side] = 'none'
    return s.with_properties(up='true' if _raise_post(sides, above) else 'false', **sides)


def fit_walls(positions, get):
    """Fit the walls in ``positions``, top down, each seeing the ones above
    it already fitted."""
    out = {}

    def view(x, y, z):
        return out.get((x, y, z)) or get(x, y, z)
    for pos in sorted(positions, key=lambda p: (-p[1], p[0], p[2])):
        new = fit_wall(pos, view)
        if new is not None and new != get(*pos):
            out[pos] = new
    return out


def fit(positions, get):
    """Pair chests and fit walls among ``positions``: {pos: new state}."""
    out = pair_chests(positions, get)

    def view(x, y, z):
        return out.get((x, y, z)) or get(x, y, z)
    out.update(fit_walls(positions, view))
    return out


__all__ = ['fit', 'fit_wall', 'fit_walls', 'is_wall', 'pair_chests']
