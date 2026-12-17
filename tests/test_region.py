import gzip
import os
import struct

import numpy
import pytest

from conftest import FIXTURE, OVERWORLD
from mcworld import nbt
from mcworld.region import (SECTOR, RegionError, RegionFile, region_coords,
                            COMPRESSION_GZIP, COMPRESSION_NONE, COMPRESSION_LZ4)


def small_chunk(cx, cz, payload=b''):
    return nbt.Compound({'xPos': nbt.Int(cx), 'zPos': nbt.Int(cz),
                         'blob': nbt.ByteArray(numpy.frombuffer(payload, dtype='>i1'))})


def incompressible(n, seed=0):
    return numpy.random.default_rng(seed).integers(0, 256, n, dtype=numpy.uint8).tobytes()


def test_region_coords():
    assert region_coords(0, 0) == (0, 0)
    assert region_coords(31, 31) == (0, 0)
    assert region_coords(32, -1) == (1, -1)
    assert region_coords(-33, -32) == (-2, -1)


def test_reads_fixture_regions():
    path = os.path.join(FIXTURE, OVERWORLD, 'region', 'r.-1.-1.mca')
    r = RegionFile(path, -1, -1, readonly=True)
    positions = r.chunk_positions()
    assert positions
    # Every chunk listed reads back as itself, with a timestamp.
    for cx, cz in positions:
        root = r.read_chunk(cx, cz)
        assert (int(root['xPos']), int(root['zPos'])) == (cx, cz)
        assert r.timestamp(cx, cz) > 0
    # A chunk the region does not hold reads as None.
    missing = next((cx, cz) for cx in range(-32, 0) for cz in range(-32, 0)
                   if (cx, cz) not in positions)
    assert r.read_chunk(*missing) is None


def test_rejects_chunk_from_another_region(tmp_path):
    r = RegionFile(str(tmp_path / 'r.0.0.mca'), 0, 0)
    with pytest.raises(RegionError):
        r.has_chunk(32, 0)


def test_write_read_and_reopen(tmp_path):
    path = str(tmp_path / 'r.0.0.mca')
    r = RegionFile(path, 0, 0)
    assert r.chunk_positions() == []
    r.write_chunk(3, 4, small_chunk(3, 4, b'abc'), timestamp=1234)
    r2 = RegionFile(path, 0, 0)
    assert r2.chunk_positions() == [(3, 4)]
    assert r2.timestamp(3, 4) == 1234
    assert bytes(r2.read_chunk(3, 4)['blob'].view('u1')) == b'abc'
    assert os.path.getsize(path) % SECTOR == 0


def test_growing_chunk_moves_without_overwriting_neighbours(tmp_path):
    path = str(tmp_path / 'r.0.0.mca')
    r = RegionFile(path, 0, 0)
    r.write_chunk(0, 0, small_chunk(0, 0, b'first'))
    r.write_chunk(1, 0, small_chunk(1, 0, b'second'))
    # Grow chunk 0,0 well past its single sector.
    big = incompressible(3 * SECTOR)
    r.write_chunk(0, 0, small_chunk(0, 0, big))
    r2 = RegionFile(path, 0, 0)
    assert bytes(r2.read_chunk(0, 0)['blob'].view('u1')) == big
    assert bytes(r2.read_chunk(1, 0)['blob'].view('u1')) == b'second'
    # Shrinking again reuses space rather than growing the file.
    size = os.path.getsize(path)
    r.write_chunk(0, 0, small_chunk(0, 0, b'tiny'))
    assert os.path.getsize(path) == size
    assert bytes(RegionFile(path, 0, 0).read_chunk(1, 0)['blob'].view('u1')) == b'second'


def test_sectors_never_overlap_after_many_writes(tmp_path):
    path = str(tmp_path / 'r.0.0.mca')
    r = RegionFile(path, 0, 0)
    rng = numpy.random.default_rng(1)
    expected = {}
    for step in range(60):
        cx, cz = int(rng.integers(0, 6)), int(rng.integers(0, 6))
        data = incompressible(int(rng.integers(10, 5 * SECTOR)), seed=step)
        r.write_chunk(cx, cz, small_chunk(cx, cz, data))
        expected[(cx, cz)] = data
    r2 = RegionFile(path, 0, 0)
    used = set()
    for loc in r2._locations:
        if loc:
            span = set(range(loc >> 8, (loc >> 8) + (loc & 0xFF)))
            assert not span & used and min(span) >= 2
            used |= span
    for (cx, cz), data in expected.items():
        assert bytes(r2.read_chunk(cx, cz)['blob'].view('u1')) == data


def test_oversized_chunk_goes_to_external_file(tmp_path):
    path = str(tmp_path / 'r.0.0.mca')
    r = RegionFile(path, 0, 0)
    huge = incompressible(256 * SECTOR)
    r.write_chunk(2, 2, small_chunk(2, 2, huge))
    assert os.path.exists(str(tmp_path / 'c.2.2.mcc'))
    assert bytes(RegionFile(path, 0, 0).read_chunk(2, 2)['blob'].view('u1')) == huge
    # Writing it small again removes the external file.
    r.write_chunk(2, 2, small_chunk(2, 2, b'small'))
    assert not os.path.exists(str(tmp_path / 'c.2.2.mcc'))


def test_delete(tmp_path):
    path = str(tmp_path / 'r.0.0.mca')
    r = RegionFile(path, 0, 0)
    r.write_chunk(5, 5, small_chunk(5, 5))
    r.delete_chunk(5, 5)
    assert not RegionFile(path, 0, 0).has_chunk(5, 5)


def _raw_region(path, cx, cz, ctype, payload):
    with open(path, 'wb') as f:
        f.write(b'\x00' * 2 * SECTOR)
        body = struct.pack('>IB', len(payload) + 1, ctype) + payload
        body += b'\x00' * (-len(body) % SECTOR)
        f.write(body)
        f.seek(((cx & 31) + (cz & 31) * 32) * 4)
        f.write(struct.pack('>I', (2 << 8) | (len(body) // SECTOR)))


def test_reads_gzip_and_uncompressed_chunks(tmp_path):
    root = small_chunk(0, 0, b'xyz')
    for ctype, payload in ((COMPRESSION_GZIP, gzip.compress(nbt.write(root))),
                           (COMPRESSION_NONE, nbt.write(root))):
        path = str(tmp_path / ('r.0.0.%d.mca' % ctype))
        _raw_region(path, 0, 0, ctype, payload)
        assert RegionFile(path, 0, 0).read_chunk(0, 0) == root


def test_lz4_gives_a_clear_error(tmp_path):
    path = str(tmp_path / 'r.0.0.mca')
    _raw_region(path, 0, 0, COMPRESSION_LZ4, b'whatever')
    with pytest.raises(RegionError, match='region-file-compression=deflate'):
        RegionFile(path, 0, 0).read_chunk(0, 0)


def test_readonly_refuses_writes():
    path = os.path.join(FIXTURE, OVERWORLD, 'region', 'r.0.0.mca')
    with pytest.raises(RegionError):
        RegionFile(path, 0, 0, readonly=True).write_chunk(0, 0, small_chunk(0, 0))
