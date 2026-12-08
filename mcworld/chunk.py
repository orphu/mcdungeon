"""Chunks: block states, biomes, heightmaps and block entities.

Blocks are exposed as one numpy array per chunk, ``chunk.blocks``, of
interned state ids (see mcworld.blocks), indexed ``[y - min_y, z, x]`` with
x and z local to the chunk (0-15). That is the order the game stores blocks
in, so each 16-block slab of the array is one section. Bulk numpy edits are
fine; call ``mark_blocks_dirty()`` afterwards. ``get_block``/``set_block``
work with BlockState objects and track changes themselves.

Only what was changed is re-encoded on save; everything else in the chunk's
NBT is written back exactly as the game wrote it.
"""

import collections
import functools

import numpy

from . import nbt, packing
from .blocks import BlockState, state, state_id
from .traits import HEIGHTMAP_TYPES, heightmap_types
from .version import MIN_DATA_VERSION

FULL = 'minecraft:full'

# Block state properties the game works out from a block's neighbours:
# fence, pane, bar, wall and wire sides, stair shapes, gates set into walls.
_NEIGHBOUR_PROPERTIES = frozenset(('north', 'east', 'south', 'west', 'up', 'down',
                                   'shape', 'in_wall', 'snowy'))
# Blocks whose state or behaviour depends on their neighbours without such
# a property: chests pair up, fluids flow.
_NEIGHBOUR_BLOCKS = frozenset(('minecraft:chest', 'minecraft:trapped_chest',
                               'minecraft:water', 'minecraft:lava'))


@functools.lru_cache(maxsize=None)
def needs_post_processing(sid):
    """True if the block with state id ``sid`` looks or behaves according
    to its neighbours, so the game should recompute it once loaded (see
    Chunk.post_process)."""
    s = state(int(sid))
    props = dict(s.properties)
    return (s.name in _NEIGHBOUR_BLOCKS or props.get('waterlogged') == 'true'
            or not _NEIGHBOUR_PROPERTIES.isdisjoint(props))


class ChunkError(ValueError):
    pass


# --- palette entries ---

_entry_cache = {}


def _palette_entry_sid(entry):
    """State id for a block palette entry in any of the forms the game
    writes: a plain name string (default state), a compound wrapping a plain
    string under the empty key, or a compound with id and properties."""
    if isinstance(entry, str):
        key = (str(entry), ())
    elif '' in entry:
        key = (str(entry['']), ())
    elif 'id' in entry:
        props = entry.get('properties') or {}
        key = (str(entry['id']), tuple(sorted((str(k), str(v)) for k, v in props.items())))
    elif 'Name' in entry:   # older form, accepted for robustness
        props = entry.get('Properties') or {}
        key = (str(entry['Name']), tuple(sorted((str(k), str(v)) for k, v in props.items())))
    else:
        raise ChunkError('Unrecognized block palette entry %r' % (entry,))
    sid = _entry_cache.get(key)
    if sid is None:
        sid = state_id(BlockState(key[0], dict(key[1]), strict=False))
        _entry_cache[key] = sid
    return sid


def _encode_palette(sids):
    """Build a block palette the way the game writes it: plain strings when
    every state is its block's default, otherwise compounds, with default
    states wrapped as {"": name} and others as {id, properties}."""
    states = [state(int(s)) for s in sids]
    if all(st.is_default() for st in states):
        return nbt.List([nbt.String(st.name) for st in states], subtype=nbt.String)
    out = nbt.List(subtype=nbt.Compound)
    for st in states:
        if st.is_default():
            out.append(nbt.Compound({'': nbt.String(st.name)}))
        else:
            out.append(nbt.Compound({
                'id': nbt.String(st.name),
                'properties': nbt.Compound({k: nbt.String(v) for k, v in st.properties}),
            }))
    return out


# --- biomes ---

_biome_names = []
_biome_ids = {}
NO_BIOME = 0xFFFF   # marks cells of sections that store no biomes


def biome_id(name):
    i = _biome_ids.get(name)
    if i is None:
        i = len(_biome_names)
        _biome_names.append(name)
        _biome_ids[name] = i
    return i


def biome_name(i):
    return _biome_names[i]


class Chunk:
    """A chunk loaded from a region file."""

    def __init__(self, root):
        if 'xPos' not in root or 'zPos' not in root:
            raise ChunkError('Chunk NBT has no position')
        self.root = root
        self.cx = int(root['xPos'])
        self.cz = int(root['zPos'])
        sections = root.get('sections', nbt.List(subtype=nbt.Compound))
        # The game also stores light-only sections one above and below the
        # buildable range; only sections with block states count as world.
        ys = sorted(int(s['Y']) for s in sections if 'block_states' in s)
        self.min_section = int(root['yPos']) if 'yPos' in root else (ys[0] if ys else 0)
        top = ys[-1] if ys else self.min_section - 1
        self.section_count = max(top - self.min_section + 1, 0)
        self._sections = {int(s['Y']): s for s in sections
                          if self.min_section <= int(s['Y']) <= top}
        self._blocks = None
        self._biomes = None
        self._block_entities = None
        # Block id under each block entity read from disk, recorded when the
        # blocks are first decoded, so block entities whose block is later
        # replaced (e.g. by a bulk array edit) can be dropped on save.
        self._be_blocks = None
        self._be_dirty = False
        # Positions (x, y, z), x and z local, to add to PostProcessing.
        self._post_process = set()
        self.blocks_dirty = False
        self.dirty = False

    # --- basic properties ---

    @property
    def status(self):
        # 26.4 renamed Status to status.
        return str(self.root.get('Status', self.root.get('status', '')))

    @property
    def is_full(self):
        """True for fully generated chunks saved by a version mcworld
        supports. Others should not be edited: proto-chunks are still being
        generated, and chunks last saved by a version older than the minimum
        (the game upgrades chunks only when it loads them) may be in a format
        mcworld does not know."""
        return self.status == FULL and self.data_version >= MIN_DATA_VERSION

    @property
    def data_version(self):
        return int(self.root.get('DataVersion', 0))

    @property
    def min_y(self):
        return self.min_section * 16

    @property
    def max_y(self):
        """Highest buildable y (inclusive)."""
        return (self.min_section + self.section_count) * 16 - 1

    @property
    def height(self):
        return self.section_count * 16

    def _check_y(self, y):
        if not self.min_y <= y <= self.max_y:
            raise ChunkError('y=%d is outside the chunk (%d..%d)' % (y, self.min_y, self.max_y))

    # --- blocks ---

    @property
    def blocks(self):
        """State ids, shape (height, 16, 16), indexed [y - min_y, z, x]."""
        if self._blocks is None:
            self._blocks = self._decode_blocks()
        return self._blocks

    def _decode_blocks(self):
        arr = self._decode_block_array()
        self._be_blocks = {}
        for (x, y, z) in self._be_index():
            if self.min_y <= y <= self.max_y:
                self._be_blocks[(x, y, z)] = int(arr[y - self.min_y, z & 15, x & 15])
        return arr

    def _decode_block_array(self):
        arr = numpy.zeros((self.height, 16, 16), dtype=numpy.uint32)
        for sy, sec in self._sections.items():
            bs = sec.get('block_states')
            if bs is None or 'palette' not in bs:
                continue
            pal = numpy.array([_palette_entry_sid(e) for e in bs['palette']], dtype=numpy.uint32)
            base = (sy - self.min_section) * 16
            if 'data' not in bs or len(pal) == 1:
                arr[base:base + 16] = pal[0]
            else:
                bits = packing.bits_for(len(pal), minimum=4)
                idx = packing.unpack(bs['data'], bits, 4096)
                if idx.max() >= len(pal):
                    raise ChunkError('Section %d of chunk %d,%d has palette indices out of range'
                                     % (sy, self.cx, self.cz))
                arr[base:base + 16] = pal[idx].reshape(16, 16, 16)
        return arr

    def get_block(self, x, y, z):
        """Block state at local x, z (0-15) and absolute y."""
        self._check_y(y)
        return state(int(self.blocks[y - self.min_y, z & 15, x & 15]))

    def set_block(self, x, y, z, block, keep_block_entity=False):
        """Set the block at local x, z (0-15) and absolute y. ``block`` is a
        BlockState, a state string, or a state id. Any block entity at that
        position is removed unless ``keep_block_entity`` is true."""
        self._check_y(y)
        if isinstance(block, BlockState):
            sid = state_id(block)
        elif isinstance(block, str):
            sid = state_id(BlockState.parse(block))
        else:
            sid = int(block)
        self.blocks[y - self.min_y, z & 15, x & 15] = sid
        self.blocks_dirty = True
        self.dirty = True
        if not keep_block_entity:
            self.remove_block_entity(self.cx * 16 + (x & 15), y, self.cz * 16 + (z & 15))

    def post_process(self, x, y, z):
        """Ask the game to recompute the block at local x, z (0-15) and
        absolute y from its neighbours when the chunk is next loaded, via
        the chunk's PostProcessing lists. World generation uses these for
        blocks placed before their neighbours existed."""
        self._check_y(y)
        self._post_process.add((x & 15, y, z & 15))
        self.dirty = True

    def mark_blocks_dirty(self):
        """Call after editing ``blocks`` directly."""
        self.blocks_dirty = True
        self.dirty = True

    def block_counts(self):
        """Counter of BlockState -> number of blocks in the chunk."""
        ids, counts = numpy.unique(self.blocks, return_counts=True)
        return collections.Counter({state(int(i)): int(c) for i, c in zip(ids, counts)})

    # --- heightmaps ---

    def heightmap(self, kind='WORLD_SURFACE'):
        """Heightmap as a (16, 16) array indexed [z, x], holding the
        absolute y of the lowest air block above the column's highest
        matching block (so the surface block is at value - 1).

        After a block change, or when the chunk has no stored heightmap of
        the kind, the heightmaps the game keeps (HEIGHTMAP_TYPES) are
        computed from the blocks, by the game's rules (see
        mcworld.traits); any other kind raises KeyError."""
        hms = self.root.get('Heightmaps', {})
        if kind not in hms or self.blocks_dirty:
            if kind in HEIGHTMAP_TYPES and self.section_count:
                return self._computed_heightmap(kind)
            raise KeyError(kind)
        bits = packing.bits_for(self.height + 1)
        vals = packing.unpack(hms[kind], bits, 256).astype(numpy.int32) + self.min_y
        return vals.reshape(16, 16)

    def _computed_heightmap(self, kind):
        """A heightmap computed from the blocks: one above the highest
        block in each column that counts in it."""
        ids = [int(i) for i in numpy.unique(self.blocks)]
        counts = numpy.isin(self.blocks, [i for i in ids if kind in heightmap_types(state(i))])
        # Index of the highest block that counts in each column.
        top = self.height - 1 - numpy.argmax(counts[::-1], axis=0)
        return numpy.where(counts.any(axis=0), top + 1, 0).astype(numpy.int32) + self.min_y

    def _encode_heightmaps(self):
        """The heightmaps the game keeps, computed from the blocks, as the
        game stores them: heights above the chunk's bottom, packed."""
        bits = packing.bits_for(self.height + 1)
        return nbt.Compound({
            kind: nbt.LongArray(packing.pack((self._computed_heightmap(kind) - self.min_y).reshape(-1),
                                             bits))
            for kind in HEIGHTMAP_TYPES})

    def surface_y(self, x, z, kind='WORLD_SURFACE'):
        """Absolute y of the highest matching block in column x, z (local)."""
        return int(self.heightmap(kind)[z & 15, x & 15]) - 1

    # --- biomes ---

    @property
    def biomes(self):
        """Biome ids (see biome_name), shape (height // 4, 4, 4), indexed
        [(y - min_y) // 4, z // 4, x // 4]."""
        if self._biomes is None:
            arr = numpy.full((self.section_count * 4, 4, 4), NO_BIOME, dtype=numpy.uint16)
            for sy, sec in self._sections.items():
                b = sec.get('biomes')
                if b is None or 'palette' not in b:
                    continue
                pal = numpy.array([biome_id(str(n)) for n in b['palette']], dtype=numpy.uint16)
                base = (sy - self.min_section) * 4
                if 'data' not in b or len(pal) == 1:
                    arr[base:base + 4] = pal[0]
                else:
                    idx = packing.unpack(b['data'], packing.bits_for(len(pal)), 64)
                    arr[base:base + 4] = pal[idx].reshape(4, 4, 4)
            self._biomes = arr
        return self._biomes

    def biome_at(self, x, y, z):
        """Biome name at local x, z and absolute y (None if not stored)."""
        self._check_y(y)
        i = int(self.biomes[(y - self.min_y) >> 2, (z & 15) >> 2, (x & 15) >> 2])
        return None if i == NO_BIOME else biome_name(i)

    def surface_biomes(self):
        """The biome at each column's surface (its highest block that is not
        air), as a (16, 16) array of names indexed [z, x]; None where the
        chunk stores no biome."""
        try:
            top = self.heightmap('WORLD_SURFACE') - 1
        except KeyError:
            top = numpy.full((16, 16), self.max_y, dtype=numpy.int32)
        cy = (numpy.clip(top, self.min_y, self.max_y) - self.min_y) >> 2
        zs, xs = numpy.indices((16, 16)) >> 2
        ids = self.biomes[cy, zs, xs]
        names = numpy.empty((16, 16), dtype=object)
        for i in numpy.unique(ids):
            names[ids == i] = None if i == NO_BIOME else biome_name(int(i))
        return names

    def surface_biome(self):
        """The most common biome at the chunk's surface (None if the chunk
        stores no biomes)."""
        counts = collections.Counter(n for n in self.surface_biomes().flat if n is not None)
        return counts.most_common(1)[0][0] if counts else None

    def biome_counts(self):
        """Counter of biome name -> number of 4x4x4 biome cells."""
        ids, counts = numpy.unique(self.biomes, return_counts=True)
        return collections.Counter({biome_name(int(i)): int(c) for i, c in zip(ids, counts)
                                    if i != NO_BIOME})

    # --- block entities ---

    def _be_index(self):
        if self._block_entities is None:
            self._block_entities = {}
            for be in self.root.get('block_entities', []):
                self._block_entities[(int(be['x']), int(be['y']), int(be['z']))] = be
        return self._block_entities

    def block_entities(self):
        """All block entity compounds in the chunk."""
        return list(self._be_index().values())

    def block_entity(self, x, y, z):
        """Block entity at absolute coordinates, or None. To change one, pass
        the modified compound to set_block_entity so it is saved."""
        return self._be_index().get((x, y, z))

    def set_block_entity(self, tag):
        """Add or replace a block entity. ``tag`` must have id, x, y, z."""
        for k in ('id', 'x', 'y', 'z'):
            if k not in tag:
                raise ChunkError('Block entity needs %r' % k)
        pos = (int(tag['x']), int(tag['y']), int(tag['z']))
        if (pos[0] >> 4, pos[2] >> 4) != (self.cx, self.cz):
            raise ChunkError('Block entity at %s is not in chunk %d,%d' % (pos, self.cx, self.cz))
        self._be_index()[pos] = tag
        if self._be_blocks is not None:
            self._be_blocks.pop(pos, None)     # added deliberately: keep it
        self._be_dirty = True
        self.dirty = True

    def remove_block_entity(self, x, y, z):
        if self._be_index().pop((x, y, z), None) is not None:
            self._be_dirty = True
            self.dirty = True

    # --- saving ---

    def to_nbt(self, relight=True):
        """The chunk compound, with any changes encoded.

        When blocks changed, ``relight`` clears stored light and asks the game
        to recompute it on load, and the heightmaps are recomputed: written
        for a finished chunk, removed from others (the game rebuilds those).
        (Minecraft 26.4 does not rebuild missing heightmaps when it upgrades
        a chunk saved by an older version.)"""
        root = self.root
        if self.blocks_dirty and self._blocks is not None:
            # A block entity can only exist on its own kind of block; drop
            # the ones whose block was replaced since the chunk was read.
            for pos, sid in list((self._be_blocks or {}).items()):
                x, y, z = pos
                now = int(self._blocks[y - self.min_y, z & 15, x & 15])
                if now != sid and state(now).name != state(sid).name:
                    self.remove_block_entity(x, y, z)
                    del self._be_blocks[pos]
            self._encode_blocks()
            if relight:
                root['isLightOn'] = nbt.Byte(0)
                for sec in root['sections']:
                    sec.pop('BlockLight', None)
                    sec.pop('SkyLight', None)
                # Light-only sections are now empty; drop them.
                root['sections'] = nbt.List([sec for sec in root['sections'] if len(sec) > 1],
                                            subtype=nbt.Compound)
            root['Heightmaps'] = (self._encode_heightmaps() if self.status == FULL
                                  else nbt.Compound())
            self.blocks_dirty = False
        if self._be_dirty:
            root['block_entities'] = nbt.List(list(self._block_entities.values()),
                                              subtype=nbt.Compound)
            self._be_dirty = False
        if self._post_process:
            self._encode_post_processing()
        return root

    def _encode_post_processing(self):
        """Add the marked positions to PostProcessing: one list per section,
        bottom first, of shorts packing x | y << 4 | z << 8 within the
        section. The game fits each section's list in order, so each list
        runs from the top of the section down: a wall's sides depend on the
        block above it, which is then fitted first."""
        old = self.root.get('PostProcessing', nbt.List(subtype=nbt.List))
        lists = []
        for i in range(self.section_count):
            seen = set(int(v) for v in old[i]) if i < len(old) else set()
            lists.append(seen)
        for x, y, z in self._post_process:
            i = (y - self.min_y) >> 4
            lists[i].add(x | (y & 15) << 4 | z << 8)
        self.root['PostProcessing'] = nbt.List(
            [nbt.List([nbt.Short(v) for v in sorted(vals, key=lambda v: (-(v >> 4 & 15), v))],
                      subtype=nbt.Short) if vals
             else nbt.List() for vals in lists], subtype=nbt.List)
        self._post_process = set()

    def _encode_blocks(self):
        sections = self.root.setdefault('sections', nbt.List(subtype=nbt.Compound))
        by_y = {int(s['Y']): s for s in sections}
        for i in range(self.section_count):
            sy = self.min_section + i
            flat = self._blocks[i * 16:(i + 1) * 16].reshape(-1)
            uniq, inverse = numpy.unique(flat, return_inverse=True)
            bs = nbt.Compound({'palette': _encode_palette(uniq)})
            if len(uniq) > 1:
                bits = packing.bits_for(len(uniq), minimum=4)
                bs['data'] = nbt.LongArray(packing.pack(inverse, bits))
            sec = by_y.get(sy)
            if sec is None:
                sec = nbt.Compound({'Y': nbt.Byte(sy)})
                sections.append(sec)
                by_y[sy] = sec
            sec['block_states'] = bs
        sections.sort(key=lambda s: int(s['Y']))
