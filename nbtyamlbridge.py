'''Read and write NBT as YAML (the nbt2yaml format used by items/ and
spawners/).

``tagsfromfile`` returns a fresh mcworld.nbt Compound on every call, so
callers can change what they get without affecting later loads.
'''

import copy

from nbt2yaml import dump_yaml, parse_yaml, parse

from mcworld import nbt

_tag_cache = {}

_SCALARS = {
    parse.TAG_Byte: nbt.Byte, parse.TAG_Short: nbt.Short, parse.TAG_Int: nbt.Int,
    parse.TAG_Long: nbt.Long, parse.TAG_Float: nbt.Float, parse.TAG_Double: nbt.Double,
    parse.TAG_String: nbt.String,
}
_ARRAYS = {
    parse.TAG_Byte_Array: nbt.ByteArray, parse.TAG_Int_Array: nbt.IntArray,
    parse.TAG_Long_Array: nbt.LongArray,
}
_TO_YAML = {v: k for k, v in list(_SCALARS.items()) + list(_ARRAYS.items())}
_TO_YAML[nbt.Compound] = parse.TAG_Compound
_TO_YAML[nbt.List] = parse.TAG_List


def tagsfromfile(filename, defaults=None):
    '''Load a YAML NBT file. If ``defaults`` (a Compound) is given, the
    file's tags are merged over a copy of it.'''
    if filename not in _tag_cache:
        _tag_cache[filename] = loadfile(filename)
    tags = copy.deepcopy(_tag_cache[filename])
    if defaults is None:
        return tags
    out = copy.deepcopy(defaults)
    out.update(tags)
    return out


def loadfile(filename):
    with open(filename, 'rb') as f:
        return convert(parse_yaml(f))


def savefile(filename, compound):
    '''Write a Compound as a YAML NBT file.'''
    with open(filename, 'w') as f:
        f.write(dump_yaml(to_yaml(compound)))


def _value(tag_type, data):
    if tag_type in _SCALARS:
        return _SCALARS[tag_type](data)
    if tag_type in _ARRAYS:
        return _ARRAYS[tag_type](list(data))
    if tag_type is parse.TAG_Compound:
        out = nbt.Compound()
        for item in data:
            out[item.name] = _value(item.type, item.data)
        return out
    if tag_type is parse.TAG_List:
        sub, items = data
        values = [_value(sub, item) for item in items]
        subtype = _SCALARS.get(sub) or _ARRAYS.get(sub) or {
            parse.TAG_Compound: nbt.Compound, parse.TAG_List: nbt.List}.get(sub)
        return nbt.List(values, subtype=subtype)
    raise ValueError('Unsupported YAML NBT type %r' % (tag_type,))


def convert(tag):
    '''nbt2yaml structure -> mcworld.nbt Compound.'''
    return _value(tag.type, tag.data)


def _node(name, value):
    t, data = _yaml_data(value)
    return parse.Tag._tuple(t, name, data)


def _yaml_data(value):
    t = type(value)
    if isinstance(value, nbt.Compound):
        return parse.TAG_Compound, [_node(k, v)
                                   for k, v in value.items()]
    if isinstance(value, nbt.List):
        sub = value.subtype or (type(value[0]) if len(value) else nbt.Compound)
        return parse.TAG_List, (_TO_YAML[sub], [_yaml_data(v)[1] for v in value])
    if t in (nbt.ByteArray, nbt.IntArray, nbt.LongArray):
        return _TO_YAML[t], [int(x) for x in value]
    if t in (nbt.Float, nbt.Double):
        return _TO_YAML[t], float(value)
    if t is nbt.String:
        return parse.TAG_String, str(value)
    return _TO_YAML[t], int(value)


def to_yaml(compound):
    '''mcworld.nbt Compound -> nbt2yaml structure.'''
    t, data = _yaml_data(compound)
    return parse.Tag._tuple(t, "", data)
