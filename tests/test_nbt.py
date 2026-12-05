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


@pytest.mark.parametrize('cls,bits', [(nbt.Byte, 8), (nbt.Short, 16), (nbt.Int, 32),
                                      (nbt.Long, 64)])
def test_integer_range_is_enforced(cls, bits):
    low, high = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    assert (cls(low), cls(high)) == (low, high)
    for bad in (low - 1, high + 1):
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


# --- SNBT ---

def _same(a, b):
    '''Equal values of the same tag types all the way down.'''
    assert type(a) is type(b), (a, b)
    if isinstance(a, dict):
        assert list(a) == list(b)
        for k in a:
            _same(a[k], b[k])
    elif isinstance(a, list):
        assert len(a) == len(b) and a.subtype is b.subtype
        for x, y in zip(a, b):
            _same(x, y)
    else:
        assert a == b


def test_snbt_reads_every_type():
    tag = nbt.from_snbt('''{
        b: 1b, s: -2s, i: 3, l: 4L, f: 1.5f, d: 2.5, d2: 3d, e: 1e3,
        yes: true, no: false,
        bare: creeper, q: "a \\"quoted\\" word", sq: 'it\\'s',
        "minecraft:key": {}, empty: [], ints: [1, 2], lists: [[1b], []],
        ba: [B; 1b, -2b], ia: [I; 1, 2], la: [L; 1L, 2],
    }''')
    assert [type(tag[k]) for k in ('b', 's', 'i', 'l', 'f', 'd', 'd2', 'e')] == [
        nbt.Byte, nbt.Short, nbt.Int, nbt.Long, nbt.Float, nbt.Double, nbt.Double, nbt.Double]
    assert (tag['yes'], tag['no']) == (1, 0) and type(tag['yes']) is nbt.Byte
    assert tag['bare'] == 'creeper' and type(tag['bare']) is nbt.String
    assert tag['q'] == 'a "quoted" word' and tag['sq'] == "it's"
    assert tag['e'] == 1000.0
    assert tag['ints'].subtype is nbt.Int and tag['lists'].subtype is nbt.List
    assert tag['empty'] == [] and tag['empty'].subtype is None
    assert type(tag['ba']) is nbt.ByteArray and list(tag['ba']) == [1, -2]
    assert type(tag['la']) is nbt.LongArray and list(tag['la']) == [1, 2]


def test_snbt_escapes():
    assert nbt.from_snbt(r'"tab\there\nnew \\ é \x41"') == 'tab\there\nnew \\ é A'


def test_snbt_round_trips_through_both_layouts():
    tag = nbt.Compound({
        'id': nbt.String('minecraft:firework_rocket'),
        'components': nbt.Compound({
            'minecraft:fireworks': nbt.Compound({
                'explosions': nbt.List([nbt.Compound({
                    'shape': nbt.String('creeper'),
                    'colors': nbt.IntArray([4312372, 3887386])})]),
                'flight_duration': nbt.Byte(3)}),
            'minecraft:custom_name': nbt.String('Mr. "Creeper"'),
            'minecraft:repair_cost': nbt.Int(2),
            'weights': nbt.List([nbt.Float(0.5), nbt.Float(-1.0)]),
            'Motion': nbt.List([nbt.Double(0.0), nbt.Double(0.2), nbt.Double(-1.0)]),
            'pickup': nbt.Byte(2),
            'big': nbt.Long(-(1 << 63)),
        }),
    })
    for text in (nbt.to_snbt(tag), nbt.to_snbt(tag, indent=2), nbt.to_snbt(tag, indent=4, width=20)):
        _same(nbt.from_snbt(text), tag)


def test_snbt_compact_output():
    '''The one-line form commands are built from.'''
    N = nbt
    tag = N.Compound({
        'id': N.String('minecraft:arrow'), 'pickup': N.Byte(2), 's': N.Short(-3),
        'n': N.Int(5), 'age': N.Long(201), 'f': N.Float(1.5), 'd': N.Double(0.2),
        'Motion': N.List([N.Double(0), N.Double(-1)]), 'empty': N.List(subtype=N.Int),
        'portal': N.IntArray([1, -2, 3]), 'bytes': N.ByteArray([1, 2]),
        'longs': N.LongArray([7]), 'text': N.String('say "hi" \\ there'),
        'minecraft:potion_contents': N.Compound({'potion': N.String('minecraft:poison')}),
        'with space': N.Compound(),
    })
    assert nbt.to_snbt(tag) == (
        '{id:"minecraft:arrow",pickup:2b,s:-3s,n:5,age:201L,f:1.5f,d:0.2d,'
        'Motion:[0.0d,-1.0d],empty:[],portal:[I;1,-2,3],bytes:[B;1b,2b],longs:[L;7L],'
        'text:"say \\"hi\\" \\\\ there",'
        '"minecraft:potion_contents":{potion:"minecraft:poison"},"with space":{}}')
    with pytest.raises(TypeError):
        nbt.to_snbt(nbt.Compound({'plain': 5}))


def test_snbt_layout():
    tag = nbt.from_snbt('{id: "minecraft:player_head", components: {"minecraft:profile": {name: "jeb_"}}}')
    assert nbt.to_snbt(tag, indent=2, width=40) == (
        '{\n'
        '  id: "minecraft:player_head",\n'
        '  components: {\n'
        '    "minecraft:profile": {name: "jeb_"}\n'
        '  }\n'
        '}')
    # Short enough: one line, with spaces
    assert nbt.to_snbt(tag, indent=2, width=100) == (
        '{id: "minecraft:player_head", components: {"minecraft:profile": {name: "jeb_"}}}')


def test_snbt_file_round_trip(tmp_path):
    tag = nbt.Compound({'id': nbt.String('minecraft:diamond'), 'n': nbt.Short(5)})
    path = str(tmp_path / 'x.snbt')
    nbt.save_snbt(tag, path)
    _same(nbt.load_snbt(path), tag)


@pytest.mark.parametrize('text,message', [
    ('{a: 1', "line 1, column 6: expected '}'"),
    ('{a 1}', "expected ':'"),
    ('{a: 1, a: 2}', "key 'a' given twice"),
    ('[1, 2b]', 'list mixes Byte and Int'),
    ('128b', 'out of range for Byte'),
    ('[B; 300]', 'out of range for ByteArray'),
    ('[I; 1.5]', 'IntArray holds Int values, not Double'),
    ('"open', 'unterminated string'),
    (r'"\q"', r'unknown escape \\q'),
    ('{a: 1} x', "unexpected 'x' after the value"),
    ('{\n  a: 1,\n  b: }', 'line 3, column 6: expected a value'),
    ('', 'expected a value'),
])
def test_snbt_errors(text, message):
    with pytest.raises(nbt.NBTError, match=message):
        nbt.from_snbt(text)
