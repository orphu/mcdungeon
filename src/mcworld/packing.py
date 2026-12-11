"""Packed integer arrays as used in chunk data.

Block state indices, biome indices and heightmaps are stored as fixed-width
unsigned integers packed into 64-bit longs, lowest bits first. Since 1.16 a
value never spans two longs: each long holds ``64 // bits`` values and any
leftover high bits are unused.
"""

import numpy


def longs_needed(count, bits):
    per_long = 64 // bits
    return -(-count // per_long)


def unpack(longs, bits, count):
    """Unpack ``count`` values of width ``bits`` from a long array.
    Returns a numpy uint32 array."""
    per_long = 64 // bits
    words = numpy.ascontiguousarray(longs).astype('>i8', copy=False).view('>u8').astype(numpy.uint64)
    if words.size < longs_needed(count, bits):
        raise ValueError('Packed array too short: %d longs for %d values of %d bits'
                         % (words.size, count, bits))
    mask = numpy.uint64((1 << bits) - 1)
    shifts = (numpy.arange(per_long, dtype=numpy.uint64) * numpy.uint64(bits))
    # values[word, slot] = (word >> (slot*bits)) & mask
    values = (words[:, None] >> shifts[None, :]) & mask
    return values.reshape(-1)[:count].astype(numpy.uint32)


def pack(values, bits):
    """Pack non-negative integers into a big-endian signed long array
    (ready to store as an NBT LongArray)."""
    values = numpy.asarray(values, dtype=numpy.uint64).reshape(-1)
    if values.size and int(values.max()) >= (1 << bits):
        raise ValueError('Value %d does not fit in %d bits' % (int(values.max()), bits))
    per_long = 64 // bits
    n = longs_needed(values.size, bits)
    padded = numpy.zeros(n * per_long, dtype=numpy.uint64)
    padded[:values.size] = values
    shifts = (numpy.arange(per_long, dtype=numpy.uint64) * numpy.uint64(bits))
    words = numpy.bitwise_or.reduce(padded.reshape(n, per_long) << shifts[None, :], axis=1)
    return words.astype('>u8').view('>i8')


def bits_for(n_values, minimum=0):
    """Bits needed to index ``n_values`` distinct values."""
    bits = max(int(n_values - 1).bit_length(), 0) if n_values > 1 else 0
    return max(bits, minimum)
