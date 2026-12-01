'''Commands for MCDungeon's command blocks, in Minecraft 26.3 syntax.

Command blocks run these when a trap or portal fires. Positions are offsets
from the command block (``~`` coordinates), given as (x, y, z) tuples or
Vecs. Block arguments may be a Material, a BlockState or a block id;
NBT arguments are mcworld.nbt tags and are written as SNBT.

Each function returns the command text without a leading slash.
'''

from mcworld import nbt
from mcworld.blocks import BlockState


def _offset(v):
    v = float(v)
    if v == 0:
        return '~'
    return '~%s' % (int(v) if v == int(v) else repr(v))


def rel(pos):
    '''Relative coordinates: (2, 1, -1) -> "~2 ~1 ~-1".'''
    x, y, z = (pos.x, pos.y, pos.z) if hasattr(pos, 'x') else pos
    return ' '.join(_offset(c) for c in (x, y, z))


def block_arg(block, data=None):
    '''A block argument: the block id, plus SNBT for its block entity.
    Materials and states are given with their properties.'''
    state = getattr(block, 'state', block)
    if isinstance(state, BlockState):
        text = str(state)
    else:
        text = str(state)
        if ':' not in text.split('[', 1)[0]:
            text = 'minecraft:' + text
    if data is not None:
        text += nbt.to_snbt(data)
    return text


def fill(start, end, block, data=None, mode='replace'):
    '''Fill the box between two offsets with a block.'''
    return 'fill %s %s %s %s' % (rel(start), rel(end), block_arg(block, data), mode)


def summon(entity, offset, data=None, extra=''):
    '''Summon an entity at an offset. ``data`` is a Compound; ``extra`` is
    more SNBT fields as text ("pickup:2b,..."), as configs give them.'''
    fields = []
    if data:
        fields.append(nbt.to_snbt(data)[1:-1])
    if extra and extra.strip():
        fields.append(extra.strip())
    cmd = 'summon %s %s' % (entity, rel(offset))
    if fields:
        cmd += ' {%s}' % ','.join(fields)
    return cmd


def motion(dx, dy, dz):
    '''A Motion tag for a projectile.'''
    return nbt.Compound({'Motion': nbt.List([nbt.Double(dx), nbt.Double(dy), nbt.Double(dz)])})


def playsound(sound, offset=(0, 0, 0), source='block', target='@a[distance=..16]',
              volume=1.0, pitch=1.0):
    '''Play a sound to players near the command block.'''
    return 'playsound %s %s %s %s %s %s' % (sound, source, target, rel(offset),
                                            repr(float(volume)), repr(float(pitch)))
