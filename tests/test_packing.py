import numpy
import pytest

from mcworld import packing


@pytest.mark.parametrize('bits', list(range(1, 17)) + [32])
def test_round_trip_every_width(bits):
    rng = numpy.random.default_rng(bits)
    values = rng.integers(0, 1 << bits, size=4096, dtype=numpy.uint64)
    longs = packing.pack(values, bits)
    assert longs.dtype == numpy.dtype('>i8')
    assert longs.size == packing.longs_needed(4096, bits)
    assert numpy.array_equal(packing.unpack(longs, bits, 4096), values)


def test_values_do_not_span_longs():
    # 5-bit values: 12 per long with 4 unused high bits.
    longs = packing.pack(numpy.full(13, 31), 5)
    assert longs.size == 2
    assert int(longs.view('>u8')[0]) == (1 << 60) - 1
    assert int(longs.view('>u8')[1]) == 31


def test_known_layout():
    # Lowest bits hold the first value.
    longs = packing.pack([1, 2, 3], 4)
    assert int(longs.view('>u8')[0]) == 0x321


def test_value_too_wide():
    with pytest.raises(ValueError):
        packing.pack([16], 4)


def test_short_input_rejected():
    with pytest.raises(ValueError):
        packing.unpack(numpy.zeros(10, '>i8'), 4, 4096)


@pytest.mark.parametrize('n,minimum,expected', [(1, 0, 0), (2, 0, 1), (3, 0, 2), (16, 0, 4),
                                                (17, 0, 5), (1, 4, 4), (300, 4, 9), (385, 0, 9)])
def test_bits_for(n, minimum, expected):
    assert packing.bits_for(n, minimum) == expected
