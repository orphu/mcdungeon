'''Read the SNBT files in tables/items/ and tables/spawners/.

``tagsfromfile`` returns a fresh mcworld.nbt Compound on every call, so
callers can change what they get without affecting later loads.
'''

import copy

from mcworld import nbt

#: The extension of MCDungeon's item and spawner files.
EXTENSION = '.snbt'

_tag_cache = {}


def tagsfromfile(filename, defaults=None):
    '''Load an SNBT file. If ``defaults`` (a Compound) is given, the file's
    tags are merged over a copy of it.'''
    if filename not in _tag_cache:
        tag = nbt.load_snbt(filename)
        if not isinstance(tag, nbt.Compound):
            raise nbt.NBTError('%s: expected a compound {...}, found %s'
                               % (filename, type(tag).__name__))
        _tag_cache[filename] = tag
    tags = copy.deepcopy(_tag_cache[filename])
    if defaults is None:
        return tags
    out = copy.deepcopy(defaults)
    out.update(tags)
    return out
