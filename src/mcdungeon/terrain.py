'''Natural rock for Minecraft 26.3's underground.

Since Minecraft 1.18 the world reaches down to y -64. Stone gives way to
deepslate between y 8 and 0, caves are far larger, and aquifers fill many of
them with water, or lava near the bottom of the world. MCDungeon uses this
module to fill the caves around a dungeon (fill_caves) and to rebuild the
rock, ores and bedrock under a regenerated dungeon.

Random choices come from the ``random`` module, so they follow the dungeon's
seed.
'''

import random

import numpy

import mcworld

STONE = mcworld.state_id(mcworld.BlockState('minecraft:stone'))
DEEPSLATE = mcworld.state_id(mcworld.BlockState('minecraft:deepslate'))
BEDROCK = mcworld.state_id(mcworld.BlockState('minecraft:bedrock'))

# Deepslate replaces stone below DEEPSLATE_TOP, all of it below y 0
DEEPSLATE_TOP = 8

# What fill_caves fills: open cave space and the fluids aquifers put there
CAVE_SPACE = frozenset(['minecraft:air', 'minecraft:cave_air', 'minecraft:water',
                        'minecraft:lava', 'minecraft:bubble_column'])

# Ores as the game spreads them since 1.18: (ore, lowest y, highest y, the y
# where they are most common or None if even throughout, percent of rock
# that is this ore there). A triangle peaking at its y, like the game's
# trapezoid placements, approximated.
ORES = (
    ('coal', 0, 192, 96, 1.0),
    ('copper', -16, 112, 48, 0.7),
    ('iron', -24, 56, 16, 0.7),
    ('iron', -64, 72, None, 0.15),
    ('lapis', -32, 32, 0, 0.15),
    ('gold', -64, 32, -16, 0.15),
    ('redstone', -64, 16, None, 0.5),
    ('diamond', -64, 16, -64, 0.15),
)

# Percent of each of the bottom layers that is bedrock, from the bottom up
BEDROCK_LAYERS = (100, 80, 60, 40, 20)


def _rng():
    return numpy.random.default_rng(random.getrandbits(64))


def _sid(text):
    '''Interned state id for a block state such as 'minecraft:lava[level=0]'.'''
    return mcworld.state_id(mcworld.BlockState.parse(text))


def deepslate_chance(y):
    '''Chance (0 to 1) that natural rock at absolute ``y`` is deepslate.'''
    y = numpy.asarray(y, dtype=float)
    return numpy.clip((DEEPSLATE_TOP - y) / DEEPSLATE_TOP, 0.0, 1.0)


def _rock(chunk, lo, hi, rng):
    '''Stone or deepslate for every block in chunk layers [lo, hi)
    (absolute y), shape (hi - lo, 16, 16).'''
    ys = numpy.arange(lo, hi)[:, None, None]
    deep = rng.random((hi - lo, 16, 16)) < deepslate_chance(ys)
    return numpy.where(deep, DEEPSLATE, STONE).astype(chunk.blocks.dtype)


def _layers(chunk, top):
    '''The chunk's layers below absolute ``top``, as (lo, hi) absolute y.'''
    hi = min(top, chunk.max_y + 1)
    return chunk.min_y, hi


def fill_caves(chunk, top):
    '''Fill the cave space (air and fluids) below absolute y ``top`` with
    stone and deepslate. Returns the number of blocks filled.'''
    lo, hi = _layers(chunk, top)
    if hi <= lo:
        return 0
    view = chunk.blocks[:hi - lo]
    present = numpy.unique(view)
    fill = [s for s in present if mcworld.state(int(s)).name in CAVE_SPACE]
    if not fill:
        return 0
    where = numpy.isin(view, fill)
    rock = _rock(chunk, lo, hi, _rng())
    view[where] = rock[where]
    chunk.mark_blocks_dirty()
    return int(where.sum())


def fill_rock(chunk, top):
    '''Replace everything below absolute y ``top`` with stone and
    deepslate.'''
    lo, hi = _layers(chunk, top)
    if hi <= lo:
        return
    chunk.blocks[:hi - lo] = _rock(chunk, lo, hi, _rng())
    chunk.mark_blocks_dirty()


def ore_chance(y, low, high, peak, percent):
    '''Chance (0 to 1) of an ore at absolute ``y`` (see ORES).'''
    y = numpy.asarray(y, dtype=float)
    inside = (y >= low) & (y < high)
    if peak is None:
        weight = numpy.ones_like(y)
    else:
        reach = numpy.where(y < peak, max(peak - low, 1), max(high - peak, 1))
        weight = numpy.clip(1.0 - numpy.abs(y - peak) / reach, 0.0, 1.0)
    return numpy.where(inside, weight * percent / 100.0, 0.0)


def scatter_ores(chunk, top):
    '''Scatter ores through the stone and deepslate below absolute y
    ``top``: each ore in stone, its deepslate form in deepslate.'''
    lo, hi = _layers(chunk, top)
    if hi <= lo:
        return
    rng = _rng()
    view = chunk.blocks[:hi - lo]
    ys = numpy.arange(lo, hi)[:, None, None]
    for ore, low, high, peak, percent in ORES:
        chance = ore_chance(ys, low, high, peak, percent)
        hit = rng.random(view.shape) < chance
        for host, name in ((STONE, 'minecraft:%s_ore' % ore),
                           (DEEPSLATE, 'minecraft:deepslate_%s_ore' % ore)):
            view[hit & (view == host)] = _sid(name)
    chunk.mark_blocks_dirty()


def bedrock_floor(chunk):
    '''The rough bedrock floor at the bottom of the world.'''
    rng = _rng()
    for i, percent in enumerate(BEDROCK_LAYERS):
        layer = chunk.blocks[i]
        layer[rng.random(layer.shape) * 100 < percent] = BEDROCK
    chunk.mark_blocks_dirty()
