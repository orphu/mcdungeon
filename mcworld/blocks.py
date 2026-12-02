"""Block states.

A block state is a block name plus its state properties, e.g.
``minecraft:oak_stairs[facing=east,half=top,shape=straight,waterlogged=false]``.

States are canonical: properties missing from the input are filled in from
the block's default state, so ``BlockState('minecraft:oak_stairs')`` equals
the fully spelled-out default. Blocks unknown to the table (e.g. from mods)
are kept exactly as given.

For fast bulk work, chunks store blocks as small integers ("state ids")
interned in a process-wide table: ``state_id(state)`` and ``state(sid)``
convert between the two. Air is always id 0.
"""

import json
import os
import re

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'blocks.json')

with open(_DATA) as _f:
    _TABLE = json.load(_f)

#: Game version and data version the block table was generated from.
TABLE_GAME_VERSION = _TABLE['game_version']
TABLE_DATA_VERSION = _TABLE['data_version']
_BLOCKS = _TABLE['blocks']


with open(os.path.join(os.path.dirname(_DATA), 'block_entities.json')) as _f:
    _BE = json.load(_f)
assert _BE['data_version'] == TABLE_DATA_VERSION, \
    'mcworld/data/block_entities.json is for another game version'
_BLOCK_ENTITIES = _BE['block_entities']


def block_entity_type(name):
    """The block entity type the game gives a block ('minecraft:chest'),
    or None if the block has none. Measured in the game by
    tools/gen_block_entity_data.py."""
    return _BLOCK_ENTITIES.get(_qualify(name))


def known_block(name):
    """True if ``name`` is a block in the current game version."""
    return _qualify(name) in _BLOCKS


def block_properties(name):
    """Allowed values for each state property of a block: {prop: [values]}."""
    return dict(_BLOCKS[_qualify(name)].get('properties', {}))


def default_properties(name):
    return dict(_BLOCKS[_qualify(name)].get('default', {}))


def _qualify(name):
    return name if ':' in name else 'minecraft:' + name


class BlockStateError(ValueError):
    pass


_STATE_RE = re.compile(r'^\s*([a-z0-9_.\-]+(?::[a-z0-9_./\-]+)?)\s*(?:\[(.*)\])?\s*$')


class BlockState:
    """An immutable, hashable block state."""

    __slots__ = ('name', 'properties', '_key')

    def __init__(self, name, properties=None, *, strict=True):
        name = _qualify(name)
        props = {str(k): _prop_str(v) for k, v in (properties or {}).items()}
        info = _BLOCKS.get(name)
        if info is not None:
            allowed = info.get('properties', {})
            for k, v in props.items():
                if k not in allowed:
                    if strict:
                        raise BlockStateError('%s has no property %r (has: %s)'
                                              % (name, k, ', '.join(sorted(allowed)) or 'none'))
                elif v not in allowed[k]:
                    if strict:
                        raise BlockStateError('%s: %s=%s is not one of %s'
                                              % (name, k, v, allowed[k]))
            full = dict(info.get('default', {}))
            full.update(props)
            props = full
        object.__setattr__(self, 'name', name)
        object.__setattr__(self, 'properties', tuple(sorted(props.items())))
        object.__setattr__(self, '_key', (name, self.properties))

    def __setattr__(self, *a):
        raise AttributeError('BlockState is immutable')

    @classmethod
    def parse(cls, text, *, strict=True):
        """Parse 'minecraft:oak_stairs[facing=east,half=top]'."""
        m = _STATE_RE.match(text)
        if not m:
            raise BlockStateError('Cannot parse block state %r' % text)
        props = {}
        if m.group(2):
            for part in m.group(2).split(','):
                if not part.strip():
                    continue
                if '=' not in part:
                    raise BlockStateError('Bad property %r in %r' % (part, text))
                k, v = part.split('=', 1)
                props[k.strip()] = v.strip()
        return cls(m.group(1), props, strict=strict)

    def get(self, prop, default=None):
        for k, v in self.properties:
            if k == prop:
                return v
        return default

    def __getitem__(self, prop):
        v = self.get(prop)
        if v is None:
            raise KeyError(prop)
        return v

    def with_properties(self, **props):
        """A copy with some properties changed."""
        d = dict(self.properties)
        d.update({k: _prop_str(v) for k, v in props.items()})
        return BlockState(self.name, d)

    @property
    def props(self):
        return dict(self.properties)

    def is_default(self):
        """True if every property has its default value (the state the game
        writes to a palette as just the block name)."""
        info = _BLOCKS.get(self.name)
        if info is None:
            return not self.properties
        return dict(self.properties) == info.get('default', {})

    def __eq__(self, other):
        return isinstance(other, BlockState) and self._key == other._key

    def __hash__(self):
        return hash(self._key)

    def __str__(self):
        if not self.properties:
            return self.name
        return '%s[%s]' % (self.name, ','.join('%s=%s' % kv for kv in self.properties))

    def __repr__(self):
        return 'BlockState(%r)' % str(self)


def _prop_str(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


# --- interning ---

_states = []
_ids = {}


def state_id(state):
    """Process-wide small integer for a block state (air is 0)."""
    if isinstance(state, str):
        state = BlockState.parse(state)
    sid = _ids.get(state)
    if sid is None:
        sid = len(_states)
        _states.append(state)
        _ids[state] = sid
    return sid


def state(sid):
    """The block state for an interned id."""
    return _states[sid]


AIR = BlockState('minecraft:air')
assert state_id(AIR) == 0
