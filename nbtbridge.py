'''TEMPORARY bridge between pymclevel's NBT tags and mcworld's.

MCDungeon still builds tile entities, entities and its data libraries with
pymclevel's TAG_* classes. The world is now read and written by mcworld, so
tags are converted at the boundary. This module goes away when item and
entity data move to mcworld.nbt directly (phase 3 of the 26.3 migration).
'''

import numpy

from mcworld import nbt as mc
from pymclevel import nbt as old

_TO_MC = {
    old.TAG_Byte: mc.Byte, old.TAG_Short: mc.Short, old.TAG_Int: mc.Int,
    old.TAG_Long: mc.Long, old.TAG_Float: mc.Float, old.TAG_Double: mc.Double,
    old.TAG_String: mc.String,
}
_FROM_MC = {v: k for k, v in _TO_MC.items()}


def to_mc(tag):
    '''Convert a pymclevel tag tree to mcworld tags.'''
    if isinstance(tag, old.TAG_Compound):
        return mc.Compound({t.name: to_mc(t) for t in tag.value})
    if isinstance(tag, old.TAG_List):
        sub = _TO_MC.get(old.tag_classes[tag.list_type])
        items = [to_mc(t) for t in tag.value]
        if sub is None:
            sub = {old.TAG_COMPOUND: mc.Compound, old.TAG_LIST: mc.List,
                   old.TAG_BYTE_ARRAY: mc.ByteArray,
                   old.TAG_INT_ARRAY: mc.IntArray}.get(tag.list_type)
        return mc.List(items, subtype=sub)
    if isinstance(tag, old.TAG_Int_Array):
        return mc.IntArray(numpy.asarray(tag.value).astype('>i4'))
    if isinstance(tag, old.TAG_Byte_Array):
        return mc.ByteArray(numpy.asarray(tag.value).astype('>i1'))
    cls = _TO_MC.get(type(tag))
    if cls is None:
        raise TypeError('Cannot convert %r' % (tag,))
    value = tag.value
    if cls in (mc.Byte, mc.Short, mc.Int, mc.Long):
        bits = cls.bits
        value = int(value)
        if value >= 1 << (bits - 1):          # unsigned in pymclevel, signed in NBT
            value -= 1 << bits
    return cls(value)


def from_mc(tag, name=''):
    '''Convert an mcworld tag tree to pymclevel tags.'''
    if isinstance(tag, mc.Compound):
        out = old.TAG_Compound(name=name)
        for k, v in tag.items():
            out[k] = from_mc(v, k)
        return out
    if isinstance(tag, mc.List):
        items = [from_mc(t) for t in tag]
        sub = _FROM_MC.get(tag.subtype)
        if sub is None:
            sub = {mc.Compound: old.TAG_Compound, mc.List: old.TAG_List,
                   mc.ByteArray: old.TAG_Byte_Array,
                   mc.IntArray: old.TAG_Int_Array}.get(tag.subtype, old.TAG_Compound)
        return old.TAG_List(items, name=name, list_type=sub.tagID)
    if isinstance(tag, mc.IntArray):
        return old.TAG_Int_Array(numpy.asarray(tag).astype('>u4'), name=name)
    if isinstance(tag, mc.ByteArray):
        return old.TAG_Byte_Array(numpy.asarray(tag).astype('uint8'), name=name)
    if isinstance(tag, mc.LongArray):
        raise TypeError('pymclevel has no long arrays')
    cls = _FROM_MC[type(tag)]
    if cls is old.TAG_String:
        return cls(str(tag), name=name)
    if cls in (old.TAG_Float, old.TAG_Double):
        return cls(float(tag), name=name)
    return cls(int(tag), name=name)
