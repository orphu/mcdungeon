import glob
import os

import numpy
import pytest

from conftest import FIXTURE, OVERWORLD
from mcworld import nbt
from mcworld.region import RegionFile


def roundtrip(root):
    return nbt.read(nbt.write(root))[1]


def test_scalar_types_keep_their_type():
    root = nbt.Compound({
        'b': nbt.Byte(-5), 's': nbt.Short(300), 'i': nbt.Int(-70000),
        'l': nbt.Long(1 << 40), 'f': nbt.Float(1.5), 'd': nbt.Double(-2.25),
        'str': nbt.String('hi'),
    })
    back = roundtrip(root)
    assert back == root
    for k in root:
        assert type(back[k]) is type(root[k])


def test_values_behave_like_builtins():
    assert nbt.Int(3) + 1 == 4
    assert nbt.String('abc').upper() == 'ABC'
    assert nbt.Compound({'x': nbt.Int(1)})['x'] == 1


@pytest.mark.parametrize('cls,bad', [(nbt.Byte, 128), (nbt.Byte, -129), (nbt.Short, 1 << 15),
                                     (nbt.Int, 1 << 31), (nbt.Long, 1 << 63)])
def test_integer_range_is_enforced(cls, bad):
    with pytest.raises(OverflowError):
        cls(bad)


def test_arrays():
    root = nbt.Compound({
        'ba': nbt.ByteArray([1, -2, 3]),
        'ia': nbt.IntArray([1 << 30, -5]),
        'la': nbt.LongArray([1 << 62, -1]),
    })
    back = roundtrip(root)
    for k in root:
        assert type(back[k]) is type(root[k])
        assert numpy.array_equal(back[k], root[k])
    # Arrays read from disk are writable copies.
    back['la'][0] = 7


def test_lists_including_empty_and_nested():
    root = nbt.Compound({
        'ints': nbt.List([nbt.Int(1), nbt.Int(2)]),
        'empty_typed': nbt.List(subtype=nbt.Compound),
        'empty_untyped': nbt.List(),
        'nested': nbt.List([nbt.List([nbt.String('a')]), nbt.List(subtype=nbt.String)]),
    })
    back = roundtrip(root)
    assert back['ints'] == [1, 2] and back['ints'].subtype is nbt.Int
    assert back['empty_typed'] == [] and back['empty_typed'].subtype is nbt.Compound
    assert back['empty_untyped'] == [] and back['empty_untyped'].subtype is None
    assert back['nested'][0] == ['a']


def test_plain_python_values_are_rejected():
    with pytest.raises(TypeError, match='plain int'):
        nbt.write(nbt.Compound({'count': 3}))
    with pytest.raises(TypeError, match='plain str'):
        nbt.write(nbt.Compound({'list': nbt.List(['a'])}))
    with pytest.raises(TypeError, match='does not match list type'):
        nbt.write(nbt.Compound({'list': nbt.List([nbt.Int(1), nbt.Short(2)])}))


@pytest.mark.parametrize('text', ['plain', 'café', 'nul\x00inside', 'emoji \U0001F600 here', ''])
def test_modified_utf8_strings(text):
    root = nbt.Compound({text: nbt.String(text)})
    data = nbt.write(root)
    assert roundtrip(root) == root
    if '\x00' in text:
        assert b'\x00inside' not in data and b'\xc0\x80' in data
    if '\U0001F600' in text:
        # Java writes supplementary characters as a CESU-8 surrogate pair.
        assert b'\xed\xa0\xbd\xed\xb8\x80' in data


def test_truncated_data_raises():
    data = nbt.write(nbt.Compound({'a': nbt.String('hello')}))
    with pytest.raises(nbt.NBTError):
        nbt.read(data[:-3])


def test_compression_formats(tmp_path):
    root = nbt.Compound({'a': nbt.Int(1)})
    for comp in ('gzip', 'zlib', None):
        assert nbt.loads(nbt.dumps(root, compression=comp)) == root
    p = str(tmp_path / 'x.dat')
    nbt.save(root, p)
    assert nbt.load(p) == root and not os.path.exists(p + '.tmp')


def test_every_fixture_chunk_and_file_round_trips_byte_for_byte():
    count = 0
    for path in glob.glob(os.path.join(FIXTURE, OVERWORLD, '*', 'r.*.mca')):
        rx, rz = map(int, os.path.basename(path).split('.')[1:3])
        reg = RegionFile(path, rx, rz, readonly=True)
        for cx, cz in reg.chunk_positions():
            raw = reg.read_raw(cx, cz)
            name, root = nbt.read(raw)
            assert nbt.write(root, name) == raw
            count += 1
    for path in [os.path.join(FIXTURE, 'level.dat')] + glob.glob(os.path.join(FIXTURE, 'data', '*', '*.dat')):
        raw = nbt._decompress(open(path, 'rb').read())
        name, root = nbt.read(raw)
        assert nbt.write(root, name) == raw
    assert count > 500
