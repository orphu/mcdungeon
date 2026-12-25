"""The dungeon's block queries."""

import numpy
import pytest

from mcdungeon import materials  # noqa: E402
from mcdungeon.dungeon import Dungeon  # noqa: E402
from mcdungeon.utils import Vec  # noqa: E402


@pytest.fixture
def dungeon():
    d = Dungeon.__new__(Dungeon)
    d.blocks = {}
    d.xsize = d.zsize = 1                   # what setblock needs for its heightmap
    d.room_size = 16
    d.heightmap = numpy.zeros((16, 16), dtype=int)
    return d


@pytest.mark.parametrize('block', ['minecraft:air', 'minecraft:cave_air', 'minecraft:void_air'])
def test_isair_for_air_placed(dungeon, block):
    dungeon.setblock(Vec(1, 2, 3), materials.get(block))
    assert dungeon.isair(Vec(1, 2, 3))


def test_isair_not_for_other_blocks(dungeon):
    dungeon.setblock(Vec(1, 2, 3), materials.get('minecraft:stone'))
    dungeon.setblock(Vec(1, 3, 3), materials.meta_mossycobble)
    assert not dungeon.isair(Vec(1, 2, 3))
    assert not dungeon.isair(Vec(1, 3, 3))


def test_isair_not_where_nothing_is_placed(dungeon):
    # getblock gives False there, which materials.is_air takes for air
    assert not dungeon.isair(Vec(5, 5, 5))
    dungeon.setblock(Vec(5, 5, 5), materials.get('minecraft:air'))
    dungeon.delblock(Vec(5, 5, 5))
    assert not dungeon.isair(Vec(5, 5, 5))
