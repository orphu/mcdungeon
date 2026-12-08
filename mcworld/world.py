"""Worlds: level.dat, dimensions, chunks and entities.

    with World('/path/to/saves/MyWorld') as world:
        chunk = world.get_chunk(0, 0)
        world.set_block(10, 64, -3, BlockState('minecraft:stone_bricks'))
        world.save()

Layout of a world folder (as of 26.3, the minimum version)::

    level.dat
    data/minecraft/*.dat                  (game rules, world gen settings, ...)
    dimensions/<namespace>/<name>/
        region/r.X.Z.mca                  block chunks
        entities/r.X.Z.mca                entity chunks
        poi/r.X.Z.mca                     points of interest
        data/minecraft/*.dat

Opening a world for writing takes the same lock on session.lock that the game
does, so a world that is open in Minecraft cannot be modified at the same
time (and vice versa).
"""

import math
import os
import re

from . import compat, nbt
from .blocks import BlockState
from .chunk import Chunk
from .region import RegionFile, region_coords, region_filename
from .version import MIN_DATA_VERSION, MIN_GAME_VERSION, RECOMMENDED_DATA_VERSION

OVERWORLD = 'minecraft:overworld'
_REGION_NAME = re.compile(r'^r\.(-?\d+)\.(-?\d+)\.mca$')


class WorldError(IOError):
    pass


class WorldVersionError(WorldError):
    pass


class WorldLockedError(WorldError):
    pass


class ChunkNotFound(KeyError):
    pass


# Worlds this process has locked. POSIX record locks belong to the process,
# so a second lock on the same file would "succeed" and closing either file
# would silently release both; track them here instead.
_held_locks = set()


class _SessionLock:
    """The game's session.lock: an exclusive OS-level lock on the file,
    held while the world is open."""

    def __init__(self, path):
        self.path = os.path.realpath(path)
        if self.path in _held_locks:
            raise WorldLockedError('The world is already open for writing in this program.')
        self.f = open(path, 'a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.lockf(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise WorldLockedError('The world is in use (session.lock is held). Close it in '
                                   'Minecraft or stop the server first.')
        _held_locks.add(self.path)
        # The game writes a snowman; matching it keeps the file recognisable.
        self.f.seek(0)
        self.f.truncate()
        self.f.write('☃'.encode('utf-8'))
        self.f.flush()

    def release(self):
        if self.f.closed:
            return
        try:
            if os.name == 'nt':
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.lockf(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()
            _held_locks.discard(self.path)


class EntityChunk:
    """The entities stored for one chunk (in entities/r.X.Z.mca)."""

    def __init__(self, cx, cz, root=None, data_version=RECOMMENDED_DATA_VERSION):
        self.cx = cx
        self.cz = cz
        if root is None:
            root = nbt.Compound({
                'DataVersion': nbt.Int(data_version),
                'Position': nbt.IntArray([cx, cz]),
                'Entities': nbt.List(subtype=nbt.Compound),
            })
        self.root = root
        self.dirty = False

    @property
    def entities(self):
        """The list of entity compounds. Call ``mark_dirty()`` after editing
        it directly."""
        return self.root['Entities']

    def add(self, entity):
        if 'id' not in entity or 'Pos' not in entity:
            raise WorldError('Entity needs id and Pos')
        self.entities.append(entity)
        self.dirty = True

    def mark_dirty(self):
        self.dirty = True

    def to_nbt(self):
        return self.root


def level_data_version(path):
    """Data version of the world at ``path`` (from its level.dat), or None
    if there is no world there."""
    level = os.path.join(path, 'level.dat')
    if not os.path.isfile(level):
        return None
    return int(nbt.load(level).get('Data', nbt.Compound()).get('DataVersion', 0))


class World:
    """A Minecraft world, saved by the minimum version or newer (see
    mcworld.version).

    ``readonly`` worlds take no lock and refuse to save. Worlds saved by a
    version older than the minimum are refused: open them in a newer
    Minecraft first so the game upgrades them. Worlds newer than the
    recommended version open (see ``untested``).
    """

    def __init__(self, path, dimension=OVERWORLD, readonly=False):
        self.path = os.path.abspath(path)
        self.readonly = readonly
        level = os.path.join(self.path, 'level.dat')
        if not os.path.isfile(level):
            raise WorldError('%s is not a Minecraft world (no level.dat)' % self.path)
        self.level = nbt.load(level)
        data = self.level.get('Data', nbt.Compound())
        #: Data version and name of the game that last saved the world.
        self.data_version = int(data.get('DataVersion', 0))
        self.game_version = str(data.get('Version', {}).get('Name', 'unknown'))
        if self.data_version < MIN_DATA_VERSION:
            raise WorldVersionError(
                'This world was saved by Minecraft %s (data version %d). MCDungeon '
                'needs Minecraft %s (data version %d) or newer. Open the world in '
                'Minecraft %s or newer first to upgrade it.'
                % (self.game_version, self.data_version, MIN_GAME_VERSION,
                   MIN_DATA_VERSION, MIN_GAME_VERSION))
        self.level_dirty = False
        self._game_rules = None
        self.game_rules_dirty = False

        ns, _, name = dimension.partition(':')
        self.dimension = dimension
        self.dimension_path = os.path.join(self.path, 'dimensions', ns, name)

        self._lock = None if readonly else _SessionLock(os.path.join(self.path, 'session.lock'))
        self._regions = {}      # (kind, rx, rz) -> RegionFile
        self._chunks = {}       # (cx, cz) -> Chunk
        self._entity_chunks = {}

    @property
    def untested(self):
        """True if the world was saved by a version newer than the
        recommended one, which mcworld has not been tested with."""
        return self.data_version > RECOMMENDED_DATA_VERSION

    # --- context manager / lifetime ---

    def close(self):
        """Release the session lock. Unsaved changes are discarded."""
        if self._lock is not None:
            self._lock.release()
            self._lock = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # --- level.dat ---

    @property
    def name(self):
        return str(self.level['Data'].get('LevelName', os.path.basename(self.path)))

    @property
    def spawn(self):
        """World spawn position (x, y, z)."""
        pos = self.level['Data']['spawn']['pos']
        return int(pos[0]), int(pos[1]), int(pos[2])

    def set_spawn(self, x, y, z):
        self.level['Data']['spawn']['pos'] = nbt.IntArray([x, y, z])
        self.level_dirty = True

    # --- game rules (data/minecraft/game_rules.dat) ---

    def _game_rules_path(self):
        return os.path.join(self.path, 'data', 'minecraft', 'game_rules.dat')

    def _rules(self):
        if self._game_rules is None:
            path = self._game_rules_path()
            if os.path.isfile(path):
                self._game_rules = nbt.load(path)
            else:
                self._game_rules = nbt.Compound({'data': nbt.Compound(),
                                                 'DataVersion': nbt.Int(self.data_version)})
        return self._game_rules['data']

    @staticmethod
    def _rule_key(name):
        return name if ':' in name else 'minecraft:' + name

    def get_game_rule(self, name, default=None):
        """A game rule's value (bool or int), e.g. 'command_block_output'.
        Rules the world has never stored return ``default``."""
        v = self._rules().get(self._rule_key(name))
        if v is None:
            return default
        return bool(v) if isinstance(v, nbt.Byte) else int(v)

    def set_game_rule(self, name, value):
        """Set a boolean or integer game rule."""
        if isinstance(value, bool):
            tag = nbt.Byte(1 if value else 0)
        elif isinstance(value, int):
            tag = nbt.Int(value)
        else:
            raise WorldError('Game rule values are bools or ints, not %r' % (value,))
        self._rules()[self._rule_key(name)] = tag
        self.game_rules_dirty = True

    # --- regions ---

    def _region_dir(self, kind):
        return os.path.join(self.dimension_path, kind)

    def _region(self, kind, rx, rz):
        key = (kind, rx, rz)
        r = self._regions.get(key)
        if r is None:
            r = RegionFile(os.path.join(self._region_dir(kind), region_filename(rx, rz)),
                           rx, rz, readonly=self.readonly)
            self._regions[key] = r
        return r

    def _region_coords_on_disk(self, kind='region'):
        d = self._region_dir(kind)
        if not os.path.isdir(d):
            return []
        out = []
        for fn in os.listdir(d):
            m = _REGION_NAME.match(fn)
            if m:
                out.append((int(m.group(1)), int(m.group(2))))
        return sorted(out)

    # --- chunks ---

    def chunk_positions(self):
        """Positions (cx, cz) of every stored chunk, including chunks that are
        not fully generated (see Chunk.is_full)."""
        out = []
        for rx, rz in self._region_coords_on_disk():
            out.extend(self._region('region', rx, rz).chunk_positions())
        return out

    @property
    def chunk_count(self):
        return len(self.chunk_positions())

    def has_chunk(self, cx, cz):
        if (cx, cz) in self._chunks:
            return True
        rx, rz = region_coords(cx, cz)
        return self._region('region', rx, rz).has_chunk(cx, cz)

    def chunk_timestamp(self, cx, cz):
        """Unix time the chunk was last saved."""
        rx, rz = region_coords(cx, cz)
        return self._region('region', rx, rz).timestamp(cx, cz)

    def get_chunk(self, cx, cz):
        """The chunk at (cx, cz). Raises ChunkNotFound if it was never
        generated. Chunks are cached until saved or unloaded."""
        c = self._chunks.get((cx, cz))
        if c is None:
            rx, rz = region_coords(cx, cz)
            root = self._region('region', rx, rz).read_chunk(cx, cz)
            if root is None:
                raise ChunkNotFound((cx, cz))
            c = Chunk(root)
            self._chunks[(cx, cz)] = c
        return c

    def read_chunk(self, cx, cz):
        """Read a chunk without caching it (for scanning many chunks). The
        cached copy is returned if the chunk is already loaded. Changes to an
        uncached chunk are not saved."""
        c = self._chunks.get((cx, cz))
        if c is not None:
            return c
        rx, rz = region_coords(cx, cz)
        root = self._region('region', rx, rz).read_chunk(cx, cz)
        if root is None:
            raise ChunkNotFound((cx, cz))
        return Chunk(root)

    def unload_chunk(self, cx, cz):
        """Drop a chunk from the cache, discarding unsaved changes."""
        self._chunks.pop((cx, cz), None)
        self._entity_chunks.pop((cx, cz), None)

    def delete_chunk(self, cx, cz):
        """Remove a chunk (blocks, entities and points of interest); the game
        generates it afresh next time it is needed."""
        self._check_writable()
        self.unload_chunk(cx, cz)
        rx, rz = region_coords(cx, cz)
        for kind in ('region', 'entities', 'poi'):
            if os.path.exists(os.path.join(self._region_dir(kind), region_filename(rx, rz))):
                self._region(kind, rx, rz).delete_chunk(cx, cz)

    # --- blocks (absolute coordinates) ---

    def get_block(self, x, y, z):
        return self.get_chunk(x >> 4, z >> 4).get_block(x & 15, y, z & 15)

    def set_block(self, x, y, z, block, keep_block_entity=False):
        self.get_chunk(x >> 4, z >> 4).set_block(x & 15, y, z & 15, block,
                                                 keep_block_entity=keep_block_entity)

    def block_entity(self, x, y, z):
        return self.get_chunk(x >> 4, z >> 4).block_entity(x, y, z)

    def set_block_entity(self, tag):
        x, z = int(tag['x']), int(tag['z'])
        self.get_chunk(x >> 4, z >> 4).set_block_entity(tag)

    @property
    def min_y(self):
        return self._height_sample().min_y

    @property
    def max_y(self):
        return self._height_sample().max_y

    def _height_sample(self):
        for c in self._chunks.values():
            if c.section_count:
                return c
        for cx, cz in self.chunk_positions():
            c = self.get_chunk(cx, cz)
            if c.is_full:
                return c
        raise WorldError('World has no generated chunks')

    # --- entities ---

    def entity_chunk(self, cx, cz):
        """Entities stored for chunk (cx, cz); empty if there are none yet."""
        ec = self._entity_chunks.get((cx, cz))
        if ec is None:
            rx, rz = region_coords(cx, cz)
            root = self._region('entities', rx, rz).read_chunk(cx, cz)
            ec = EntityChunk(cx, cz, root, data_version=self.data_version)
            self._entity_chunks[(cx, cz)] = ec
        return ec

    def entities(self, cx, cz):
        return self.entity_chunk(cx, cz).entities

    def add_entity(self, entity):
        """Add an entity compound (needs id and Pos) to the chunk containing
        its position."""
        pos = entity['Pos']
        cx, cz = math.floor(float(pos[0])) >> 4, math.floor(float(pos[2])) >> 4
        self.entity_chunk(cx, cz).add(entity)

    # --- saving ---

    def _check_writable(self):
        if self.readonly:
            raise WorldError('World was opened read-only')
        if self._lock is None:
            raise WorldError('World is closed')

    def newer_content(self):
        """Content in the changed chunks and entity chunks that the world's
        game version does not have yet, so may not work there:
        {description: game version that added it}. Call it before save(),
        which clears the changes. Commands in command blocks are not checked.
        """
        found = compat.newer_content(self._chunks.values(), self._entity_chunks.values(),
                                     self.data_version)
        return {k: compat.version_name(dv) for k, dv in sorted(found.items())}

    def save(self):
        """Write every modified chunk, entity chunk and level.dat.

        Chunks whose blocks changed are written with their light cleared,
        for the game to recompute when it loads them, and with heightmaps
        computed from their blocks (see Chunk.to_nbt)."""
        self._check_writable()
        for (cx, cz), c in self._chunks.items():
            if c.dirty:
                rx, rz = region_coords(cx, cz)
                self._region('region', rx, rz).write_chunk(cx, cz, c.to_nbt())
                c.dirty = False
        for (cx, cz), ec in self._entity_chunks.items():
            if ec.dirty:
                rx, rz = region_coords(cx, cz)
                self._region('entities', rx, rz).write_chunk(cx, cz, ec.to_nbt())
                ec.dirty = False
        if self.level_dirty:
            nbt.save(self.level, os.path.join(self.path, 'level.dat'))
            self.level_dirty = False
        if self.game_rules_dirty:
            os.makedirs(os.path.dirname(self._game_rules_path()), exist_ok=True)
            nbt.save(self._game_rules, self._game_rules_path())
            self.game_rules_dirty = False


__all__ = ['World', 'WorldError', 'WorldVersionError', 'WorldLockedError', 'ChunkNotFound',
           'EntityChunk', 'BlockState', 'OVERWORLD', 'level_data_version']
