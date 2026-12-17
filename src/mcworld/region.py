"""Anvil region files (r.X.Z.mca).

A region holds up to 32x32 chunks. The file starts with two 4 KiB tables:
chunk locations (3-byte sector offset + 1-byte sector count) and last-write
timestamps. Each chunk is stored in whole 4 KiB sectors as a 4-byte length,
a 1-byte compression type and the compressed NBT. Chunks too big for 255
sectors are stored in a separate c.X.Z.mcc file, flagged by setting the high
bit of the compression type.

Used for both block chunks (region/) and entity chunks (entities/).
"""

import gzip
import os
import struct
import time
import zlib

from . import nbt

SECTOR = 4096
HEADER_SECTORS = 2
MAX_SECTORS = 255

COMPRESSION_GZIP = 1
COMPRESSION_ZLIB = 2
COMPRESSION_NONE = 3
COMPRESSION_LZ4 = 4
COMPRESSION_CUSTOM = 127
EXTERNAL_FLAG = 128


class RegionError(IOError):
    pass


def region_coords(cx, cz):
    """Region containing chunk (cx, cz)."""
    return cx >> 5, cz >> 5


def region_filename(rx, rz):
    return 'r.%d.%d.mca' % (rx, rz)


class RegionFile:
    """One region file. Chunk coordinates are absolute (world chunk coords).

    Opened lazily; missing files read as empty and are created on first write.
    """

    def __init__(self, path, rx, rz, readonly=False):
        self.path = path
        self.rx = rx
        self.rz = rz
        self.readonly = readonly
        self._locations = [0] * 1024
        self._timestamps = [0] * 1024
        self._load_header()

    # --- header ---

    def _load_header(self):
        if not os.path.exists(self.path):
            return
        with open(self.path, 'rb') as f:
            header = f.read(SECTOR * HEADER_SECTORS)
        if len(header) < SECTOR * HEADER_SECTORS:
            # Truncated or empty file: treat as having no chunks, like the game.
            return
        self._locations = list(struct.unpack('>1024I', header[:SECTOR]))
        self._timestamps = list(struct.unpack('>1024I', header[SECTOR:]))

    def _index(self, cx, cz):
        if region_coords(cx, cz) != (self.rx, self.rz):
            raise RegionError('Chunk %d,%d is not in region %d,%d' % (cx, cz, self.rx, self.rz))
        return (cx & 31) + (cz & 31) * 32

    def chunk_positions(self):
        """Absolute positions of every chunk stored in this region."""
        out = []
        for i, loc in enumerate(self._locations):
            if loc:
                out.append((self.rx * 32 + (i & 31), self.rz * 32 + (i >> 5)))
        return out

    def has_chunk(self, cx, cz):
        return self._locations[self._index(cx, cz)] != 0

    def timestamp(self, cx, cz):
        """Unix time the chunk was last written (0 if absent)."""
        return self._timestamps[self._index(cx, cz)]

    # --- reading ---

    def _external_path(self, cx, cz):
        return os.path.join(os.path.dirname(self.path), 'c.%d.%d.mcc' % (cx, cz))

    def read_raw(self, cx, cz):
        """Uncompressed NBT bytes for a chunk, or None if absent."""
        loc = self._locations[self._index(cx, cz)]
        if not loc:
            return None
        offset, count = loc >> 8, loc & 0xFF
        with open(self.path, 'rb') as f:
            f.seek(offset * SECTOR)
            head = f.read(5)
            if len(head) < 5:
                raise RegionError('Chunk %d,%d points past the end of %s' % (cx, cz, self.path))
            length, ctype = struct.unpack('>IB', head)
            if length < 1 or length > count * SECTOR:
                raise RegionError('Chunk %d,%d has a bad length (%d) in %s'
                                  % (cx, cz, length, self.path))
            payload = f.read(length - 1)
        if ctype & EXTERNAL_FLAG:
            with open(self._external_path(cx, cz), 'rb') as f:
                payload = f.read()
            ctype &= ~EXTERNAL_FLAG
        return _decompress(payload, ctype, cx, cz)

    def read_chunk(self, cx, cz):
        """Parsed chunk NBT (a Compound), or None if absent."""
        raw = self.read_raw(cx, cz)
        if raw is None:
            return None
        return nbt.read(raw)[1]

    # --- writing ---

    def write_chunk(self, cx, cz, root, timestamp=None):
        """Compress and store a chunk compound, allocating sectors as needed."""
        if self.readonly:
            raise RegionError('Region %s is read-only' % self.path)
        data = zlib.compress(nbt.write(root))
        idx = self._index(cx, cz)
        ext_path = self._external_path(cx, cz)

        ctype = COMPRESSION_ZLIB
        if len(data) + 5 > MAX_SECTORS * SECTOR:
            # Oversized: store the payload in c.X.Z.mcc, leave a stub here.
            with open(ext_path, 'wb') as f:
                f.write(data)
            data = b''
            ctype |= EXTERNAL_FLAG
        elif os.path.exists(ext_path):
            os.remove(ext_path)

        blob = struct.pack('>IB', len(data) + 1, ctype) + data
        needed = -(-len(blob) // SECTOR)
        blob += b'\x00' * (needed * SECTOR - len(blob))

        self._ensure_file()
        offset = self._allocate(idx, needed)
        with open(self.path, 'r+b') as f:
            f.seek(offset * SECTOR)
            f.write(blob)
            self._locations[idx] = (offset << 8) | needed
            self._timestamps[idx] = int(time.time() if timestamp is None else timestamp)
            self._write_header_entry(f, idx)

    def delete_chunk(self, cx, cz):
        if self.readonly:
            raise RegionError('Region %s is read-only' % self.path)
        idx = self._index(cx, cz)
        if not self._locations[idx]:
            return
        self._locations[idx] = 0
        self._timestamps[idx] = 0
        with open(self.path, 'r+b') as f:
            self._write_header_entry(f, idx)
        ext = self._external_path(cx, cz)
        if os.path.exists(ext):
            os.remove(ext)

    def _ensure_file(self):
        if not os.path.exists(self.path) or os.path.getsize(self.path) < SECTOR * HEADER_SECTORS:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, 'wb') as f:
                f.write(b'\x00' * (SECTOR * HEADER_SECTORS))
            self._locations = [0] * 1024
            self._timestamps = [0] * 1024

    def _allocate(self, idx, needed):
        """Choose a sector offset for ``needed`` sectors for chunk ``idx``:
        its current place if it still fits, else the first free gap, else the
        end of the file."""
        used = bytearray()
        for i, loc in enumerate(self._locations):
            if not loc or i == idx:
                continue
            off, cnt = loc >> 8, loc & 0xFF
            if len(used) < off + cnt:
                used.extend(b'\x00' * (off + cnt - len(used)))
            for s in range(off, off + cnt):
                used[s] = 1
        total = max(len(used), HEADER_SECTORS)
        used.extend(b'\x00' * (total - len(used)))
        for s in range(HEADER_SECTORS):
            used[s] = 1

        cur = self._locations[idx]
        if cur:
            off = cur >> 8
            if all(not used[s] for s in range(off, min(off + needed, total))):
                return off
        run = 0
        for s in range(HEADER_SECTORS, total):
            run = run + 1 if not used[s] else 0
            if run == needed:
                return s - needed + 1
        # Append, reusing any free tail run.
        start = total - run
        return start

    def _write_header_entry(self, f, idx):
        f.seek(idx * 4)
        f.write(struct.pack('>I', self._locations[idx]))
        f.seek(SECTOR + idx * 4)
        f.write(struct.pack('>I', self._timestamps[idx]))


def _decompress(payload, ctype, cx, cz):
    if ctype == COMPRESSION_ZLIB:
        return zlib.decompress(payload)
    if ctype == COMPRESSION_GZIP:
        return gzip.decompress(payload)
    if ctype == COMPRESSION_NONE:
        return payload
    if ctype == COMPRESSION_LZ4:
        raise RegionError('Chunk %d,%d uses LZ4 compression, which mcworld does not '
                          'support. Set region-file-compression=deflate in '
                          'server.properties and let the server rewrite the world.' % (cx, cz))
    raise RegionError('Chunk %d,%d uses unsupported compression type %d' % (cx, cz, ctype))
