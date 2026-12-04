"""Which game version each block, item, entity and so on first appeared in.

mcworld's tables come from the recommended version, but it also writes
worlds as old as the minimum (see mcworld.version). Content those older
worlds' game does not have yet would not load there, so it is reported:
``newer_content`` lists it for a world before it is saved.

mcworld/data/since.json comes from tools/gen_since_data.py, which compares
every version from the minimum up to the recommended one. It records only
what is newer than the minimum:

* blocks: block -> data version
* block_properties: block -> {property: data version}, for properties
  added to an existing block. A newer property left at its default is not
  reported: older games ignore properties they do not know.
* block_values: block -> {property: {value: data version}}
* names: every other namespaced id (items, entity and block entity types,
  effects, potions, enchantments, item data components, painting variants,
  banner patterns, and blocks again, as NBT refers to them by name) ->
  data version. An id in several registries gets its oldest.
"""

import functools
import json
import os

import numpy

from .blocks import default_properties, state
from .version import MIN_DATA_VERSION, RECOMMENDED_DATA_VERSION

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'since.json')
with open(_DATA) as _f:
    _SINCE = json.load(_f)

#: [(game version, data version)], from the minimum to the recommended.
VERSIONS = [(str(n), int(dv)) for n, dv in _SINCE['versions']]
assert VERSIONS[0][1] == MIN_DATA_VERSION and VERSIONS[-1][1] == RECOMMENDED_DATA_VERSION, \
    'mcworld/data/since.json covers %s to %s; regenerate it with tools/gen_since_data.py' % (
        VERSIONS[0][0], VERSIONS[-1][0])

BLOCKS = _SINCE['blocks']
BLOCK_PROPERTIES = _SINCE['block_properties']
BLOCK_VALUES = _SINCE['block_values']
NAMES = _SINCE['names']


def version_name(data_version):
    """The game version with this data version, e.g. '26.4'."""
    for name, dv in VERSIONS:
        if dv == data_version:
            return name
    return 'data version %d' % data_version


@functools.lru_cache(maxsize=None)
def state_since(sid):
    """What is newer than the minimum about block state ``sid``:
    a tuple of (description, data version)."""
    s = state(int(sid))
    if s.name in BLOCKS:
        return ((s.name, BLOCKS[s.name]),)
    out = []
    props = BLOCK_PROPERTIES.get(s.name, {})
    values = BLOCK_VALUES.get(s.name, {})
    if props or values:
        defaults = default_properties(s.name)
        for k, v in s.properties:
            dv = values.get(k, {}).get(v)
            if dv is None and k in props and v != defaults.get(k):
                dv = props[k]
            if dv is not None:
                out.append(('%s[%s=%s]' % (s.name, k, v), dv))
    return tuple(out)


def nbt_since(tag, found):
    """Add every newer-than-minimum id in an NBT tag (as a string value or
    a compound key) to ``found``: {id: data version}."""
    if isinstance(tag, dict):
        for k, v in tag.items():
            if k in NAMES:
                found[k] = NAMES[k]
            nbt_since(v, found)
    elif isinstance(tag, str):
        dv = NAMES.get(str(tag))
        if dv is not None:
            found[str(tag)] = dv
    elif isinstance(tag, list):     # (not arrays: they hold numbers)
        for v in tag:
            nbt_since(v, found)


def newer_content(chunks, entity_chunks, data_version):
    """Content in the changed ``chunks`` and ``entity_chunks`` that a game
    at ``data_version`` does not have: {description: data version}."""
    if data_version >= RECOMMENDED_DATA_VERSION:
        return {}
    found = {}
    for c in chunks:
        if not c.dirty:
            continue
        if c.blocks_dirty and c._blocks is not None:
            for sid in numpy.unique(c._blocks):
                for what, dv in state_since(int(sid)):
                    found[what] = dv
        if c._be_dirty:
            nbt_since(c.block_entities(), found)
    for ec in entity_chunks:
        if ec.dirty:
            nbt_since(ec.entities, found)
    return {k: v for k, v in found.items() if v > data_version}
