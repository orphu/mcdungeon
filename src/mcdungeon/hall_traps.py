import inspect
import random
import sys

from mcdungeon import cfg
from mcdungeon import commands
from mcdungeon import materials
from mcdungeon.utils import (
    Vec,
    enum,
    iterate_cube,
    get_tile_entity_tags,
    weighted_choice
)

dv = [
    Vec(0, -1, 0),
    Vec(1, 0, 0),
    Vec(0, 1, 0),
    Vec(-1, 0, 0)
]
dirs = enum('N', 'E', 'S', 'W')


class Blank(object):
    """No trap: the hall is left as it is.

    Also used whenever no other trap fits a hall. Traps are never put in
    halls that lead to secret rooms.
    """
    _name = 'blank'
    _min_width = 0
    _max_width = 32
    _min_length = 0
    _max_length = 32

    def __init__(self, parent, position, size, length, direction):
        self.parent = parent
        self.position = position
        self.size = size
        self.length = length
        self.direction = direction
        # Set delta width and length vectors based on halleasy direction.
        if direction == dirs.E:
            self.dl = Vec(1, 0, 0)
            self.dw = Vec(0, 0, 1)
        else:
            self.dl = Vec(0, 0, 1)
            self.dw = Vec(1, 0, 0)

    def apply_template(self, tmpl, cmds, mat, reps, pos):
        '''
        Apply a template.
        tmpl = the actual template
        mat = materials lookup
        reps for each template row
        pos = starting position
        '''
        for l in range(len(tmpl[0])):
            for rl in range(reps['l'][l]):
                for d in range(len(tmpl)):
                    repw = 0
                    for w in range(len(tmpl[d][l])):
                        for rw in range(reps['w'][w]):
                            q = pos + self.dw * repw \
                                    + Vec(0, -1, 0) * d
                            repw += 1
                            if tmpl[d][l][w] == 'XX':
                                continue
                            elif tmpl[d][l][w] == '~T':
                                if random.randint(1, 100) <= 90:
                                    self.parent.setblock(
                                        q,
                                        materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'),
                                        hide=True
                                    )
                                else:
                                    self.parent.setblock(
                                        q,
                                        materials.get('minecraft:tnt'),
                                        hide=True
                                    )
                                continue
                            elif (
                                tmpl[d][l][w][0] == '~' and
                                random.randint(1, 100) <= 50
                            ):
                                continue
                            # mat maps template codes to [material, props]
                            self.parent.setblock(
                                q,
                                mat[tmpl[d][l][w]][0],
                                mat[tmpl[d][l][w]][1],
                                hide=True
                            )
                            if tmpl[d][l][w] in cmds:
                                self.parent.addtileentity(
                                    get_tile_entity_tags(
                                        eid='command_block',
                                        Pos=q,
                                        Command=cmds[tmpl[d][l][w]]
                                    )
                                )
                pos += self.dl

    def mark_hallway(self, mat):
        ''' Handy way to mark the location of a hall trap on the map. For
        debugging.'''
        for p in iterate_cube(
            self.position,
            self.position + self.dw * (self.size - 1) + self.dl * (self.length - 1)
        ):
            self.parent.setblock(p, mat)

    def render(self):
        pass


class ArrowTrap(Blank):
    """Pressure plates in the hall fire projectiles out of the walls.

    About half the floor blocks get a stone pressure plate. Stepping on one
    makes hidden command blocks shoot across the hall from chiseled stone
    bricks in both walls. The projectile is picked from the projectile traps
    in the config. Fits halls of any width.
    """
    _name = 'arrowtrap'
    _min_width = 3
    _min_length = 3
    _explosions = False

    def render(self):
        # Figure out what sort of thing will be fired
        name = weighted_choice(cfg.master_projectile_traps)
        data_tag = cfg.lookup_projectile_traps[name][2]
        name = cfg.lookup_projectile_traps[name][0]

        # Start position
        pos = self.position.down(5) + self.dl - self.dw

        # Materials lookup
        # Default is looking East
        mat = {
            'RW': [materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), None],
            '*>': [materials.get('minecraft:repeater[facing=south]'), {'facing': 'north'}],
            '<*': [materials.get('minecraft:repeater[facing=south]'), {'facing': 'south'}],
            'C1': [materials.get('minecraft:command_block[facing=down]'), None],
            'C2': [materials.get('minecraft:command_block[facing=down]'), None],
            '[]': [materials.get('minecraft:chiseled_stone_bricks'), None],
            '~P': [materials.get('minecraft:stone_pressure_plate'), None],
            '~T': [materials.get('minecraft:tnt'), None],
        }

        # Commands: fire the projectile across the hall from both sides.
        def fire(side):
            # side is +1 or -1 along the hall's width
            if self.direction == dirs.S:
                at, heading = (1.8 * side, 3, 0), (1.0 * side, 0.2, 0.0)
            else:
                at, heading = (0, 3, 1.8 * side), (0.0, 0.2, 1.0 * side)
            return commands.summon(name, at, commands.motion(*heading), data_tag)
        cmds = {'C1': fire(1), 'C2': fire(-1)}

        # If looking South, rotate some materials.
        if self.direction == dirs.S:
            mat['*>'][1] = {'facing': 'west'}
            mat['<*'][1] = {'facing': 'east'}

        # Trap template.
        # tmpl[level][dl][dw]
        tmpl = [[
            ['C1', '<*', 'RW', '*>', 'C2'],
        ], [
            ['XX', 'XX', 'XX', 'XX', 'XX'],
        ], [
            ['XX', 'XX', '~P', 'XX', 'XX'],
        ], [
            ['XX', '[]', 'XX', '[]', 'XX'],
        ]]

        # Make boom!
        if self._explosions:
            tmpl[0][0][2] = '~T'
            tmpl[0][0][0] = '[]'
            tmpl[0][0][4] = '[]'

        # Repetitions for each template row and column.
        reps = {
            'w': [1, 1, self.size - 2, 1, 1],
            'l': [self.length - 2],
        }

        self.apply_template(tmpl, cmds, mat, reps, pos)

        # Vary the timing on the repeaters
        for p in iterate_cube(
            self.position.down(5),
            self.position.down(5) + self.dw * (self.size - 1) + self.dl * (self.length - 1)
        ):
            if (
                p in self.parent.blocks and
                self.parent.blocks[p].material == materials.get('minecraft:repeater[facing=south]')
            ):
                props = dict(self.parent.blocks[p].props or {})
                props['delay'] = str(random.choice((2, 3, 4)))
                self.parent.blocks[p].props = props


class ExplodingArrowTrap(ArrowTrap):
    """Like ArrowTrap, but the pressure plates set off hidden TNT instead.

    Nothing is fired from the walls; instead about one block in ten of the
    wiring under the floor is TNT, which explodes when a nearby plate is
    stepped on.
    """
    _name = 'explodingarrowtrap'
    _explosions = True

    def render(self):
        super(ExplodingArrowTrap, self).render()


class LavaTrap(Blank):
    """A stretch of floor that pulls away to drop the player into lava.

    A pressure plate at each end of the trap triggers sticky pistons hidden
    in the walls, which pull the floor blocks aside over a lava pit; the
    floor closes again afterwards. Only fits Single and Double halls at
    least 9 blocks long.
    """
    _name = 'lavatrap'
    _min_width = 3
    _max_width = 4
    _min_length = 9

    def render(self):
        # Length of the actual trap door part.
        tlength = self.length - 8

        # Materials lookup
        # Default is looking East
        mat = {
            'CC': [materials._ceiling, None],
            'SF': [materials._subfloor, None],
            'RW': [materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), None],
            'RB': [materials.get('minecraft:redstone_block'), None],
            '-*': [materials.get('minecraft:redstone_wall_torch'), {'facing': 'south', 'lit': 'true'}],
            '*-': [materials.get('minecraft:redstone_wall_torch'), {'facing': 'north', 'lit': 'true'}],
            'P>': [materials.get('minecraft:sticky_piston[facing=down]'), {'facing': 'south', 'extended': 'true'}],
            '-|': [materials.get('minecraft:piston_head[facing=down]'), {'facing': 'south', 'type': 'sticky'}],
            '<P': [materials.get('minecraft:sticky_piston[facing=down]'), {'facing': 'north', 'extended': 'true'}],
            '|-': [materials.get('minecraft:piston_head[facing=down]'), {'facing': 'north', 'type': 'sticky'}],
            'C1': [materials.get('minecraft:command_block[facing=down]'), None],
            'C2': [materials.get('minecraft:command_block[facing=down]'), None],
            'C3': [materials.get('minecraft:command_block[facing=down]'), None],
            'C4': [materials.get('minecraft:command_block[facing=down]'), None],
            'C5': [materials.get('minecraft:command_block[facing=down]'), None],
            'C6': [materials.get('minecraft:command_block[facing=down]'), None],
            'C7': [materials.get('minecraft:command_block[facing=down]'), None],
            'C8': [materials.get('minecraft:command_block[facing=down]'), None],
            'PP': [materials.get('minecraft:stone_pressure_plate'), None],
            'AR': [materials.get('minecraft:air'), None],
            'LA': [materials.get('minecraft:lava'), None],
            'ST': [materials.get('minecraft:stone'), None],
        }
        # Commands that open and close the trap. Offsets are for a hall
        # running East; a hall running South swaps x and z.
        far = tlength + 1
        if self.direction == dirs.S:
            def o(x, y, z):
                return (z, y, x)
        else:
            def o(x, y, z):
                return (x, y, z)
        stone, redstone = materials.get('minecraft:stone'), materials.get('minecraft:redstone_block')
        cmds = {
            'C1': commands.fill(o(2, 1, -1), o(far, 1, -1), stone),
            'C2': commands.fill(o(2, 1, 1), o(far, 1, 1), stone),
            'C3': commands.fill(o(-2, 1, -1), o(-far, 1, -1), stone),
            'C4': commands.fill(o(-2, 1, 1), o(-far, 1, 1), stone),
            'C5': commands.fill(o(2, 0, 0), o(far, 0, 0), redstone),
            'C6': commands.fill(o(2, 0, 0), o(far, 0, 0), redstone),
            'C7': commands.fill(o(-2, 0, 0), o(-far, 0, 0), redstone),
            'C8': commands.fill(o(-2, 0, 0), o(-far, 0, 0), redstone),
        }

        # If looking South, rotate some materials.
        if self.direction == dirs.S:
            mat['-*'][1] = {'facing': 'east', 'lit': 'true'}
            mat['*-'][1] = {'facing': 'west', 'lit': 'true'}
            mat['P>'][1] = {'facing': 'east', 'extended': 'true'}
            mat['-|'][1] = {'facing': 'east', 'type': 'sticky'}
            mat['<P'][1] = {'facing': 'west', 'extended': 'true'}
            mat['|-'][1] = {'facing': 'west', 'type': 'sticky'}

        # Trap template.
        # tmpl[level][dl][dw]
        tmpl = [[
            ['SF', 'SF', 'SF', 'SF', 'SF', 'SF'],
            ['SF', 'SF', 'LA', 'LA', 'SF', 'SF'],
            ['SF', 'SF', 'LA', 'LA', 'SF', 'SF'],
            ['SF', 'SF', 'LA', 'LA', 'SF', 'SF'],
            ['SF', 'SF', 'SF', 'SF', 'SF', 'SF'],
        ], [
            ['*-', 'C1', 'XX', 'XX', 'C2', '-*'],
            ['AR', 'RW', 'XX', 'XX', 'RW', 'AR'],
            ['P>', '-|', 'XX', 'XX', '|-', '<P'],
            ['AR', 'RW', 'XX', 'XX', 'RW', 'AR'],
            ['*-', 'C3', 'XX', 'XX', 'C4', '-*'],
        ], [
            ['C5', 'XX', 'XX', 'XX', 'XX', 'C6'],
            ['ST', 'XX', 'PP', 'PP', 'XX', 'ST'],
            ['RB', 'XX', 'XX', 'XX', 'XX', 'RB'],
            ['ST', 'XX', 'PP', 'PP', 'XX', 'ST'],
            ['C7', 'XX', 'XX', 'XX', 'XX', 'C8'],
        ]]
        # Repetitions for each template row and column.
        reps = {
            'w': [1, 1, 1, 1, 1, 1],
            'l': [1, 1, tlength, 1, 1],
        }
        # Starting position. Always the NW corner.
        pos = self.position.down(5) - self.dw + self.dl * 2

        # 1 width hallway
        if self.size < 4:
            tmpl = [[e[:3] for e in d] for d in tmpl]

        self.apply_template(tmpl, cmds, mat, reps, pos)


class Portcullis(Blank):
    """A gate across the hall that opens briefly with a button.

    The gate is a row of oak fence, nether brick fence, iron bars or
    cobblestone wall from floor to ceiling. Wooden buttons on the walls on
    either side lift it with a piston sound, and it drops shut again
    shortly after. Only fits halls at least three blocks wide and 7 long.
    """
    _name = 'portcullis'
    _min_width = 5
    _min_length = 7

    def render(self):
        pos = self.position.down(4) \
            - self.dw * 2 \
            + self.dl * (random.randint(0, max(0, self.length - 7)))

        mat = {
            'RW': [materials.get('minecraft:redstone_wire[east=side,north=side,south=side,west=side]'), None],
            '^^': [materials.get('minecraft:repeater[facing=south]'), {'facing': 'west', 'delay': '4'}],
            ']]': [materials.get('minecraft:oak_button[face=ceiling]'), {'face': 'wall', 'facing': 'south'}],
            '[[': [materials.get('minecraft:oak_button[face=ceiling]'), {'face': 'wall', 'facing': 'north'}],
            'C1': [materials.get('minecraft:command_block[facing=down]'), None],
            'C2': [materials.get('minecraft:command_block[facing=down]'), None],
            'oo': [materials.get('minecraft:oak_fence'), None],
            'C3': [materials.get('minecraft:command_block[facing=down]'), None],
            'C4': [materials.get('minecraft:command_block[facing=down]'), None],
            'C5': [materials.get('minecraft:command_block[facing=down]'), None],
            'C6': [materials.get('minecraft:command_block[facing=down]'), None],
            'WA': [materials._wall, None],
        }

        # Random gate material.
        gate = random.choice((materials.get('minecraft:oak_fence'), materials.get('minecraft:nether_brick_fence'),
                              materials.get('minecraft:iron_bars'), materials.get('minecraft:cobblestone_wall[up=false]')))
        mat['oo'][0] = gate

        # Commands that raise and drop the gate. Offsets are for a hall
        # running East.
        last = self.size - 1
        cmds = {
            'C1': commands.playsound('minecraft:block.piston.contract', target='@p', volume=10),
            'C2': commands.playsound('minecraft:block.piston.extend', target='@p', volume=10),
            'C3': commands.fill((-2, 2, 2), (-2, 2, last), gate.block),
            'C4': commands.fill((-2, 0, 2), (-2, 0, last), gate.block),
            'C5': commands.fill((-2, 1, -2), (-2, 1, -last), materials.get('minecraft:air')),
        }
        if self.direction == dirs.S:
            cmds['C3'] = commands.fill((2, 2, -2), (last, 2, -2), gate.block)
            cmds['C4'] = commands.fill((2, 0, -2), (last, 0, -2), gate.block)
            cmds['C5'] = commands.fill((-2, 1, -2), (-last, 1, -2), materials.get('minecraft:air'))

        tmpl = [[
            ['XX', 'XX', 'RW', 'XX', 'XX', 'XX', 'RW', 'XX', 'XX'],
            ['XX', 'RW', 'RW', 'XX', 'XX', 'XX', 'RW', 'RW', 'XX'],
            ['XX', '^^', 'RW', 'XX', 'XX', 'XX', 'RW', '^^', 'XX'],
            ['C1', 'C3', 'C2', 'XX', 'XX', 'XX', 'C2', 'C5', 'C1'],
        ], [
            ['XX', 'XX', 'WA', ']]', 'XX', '[[', 'WA', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'oo', 'oo', 'oo', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'WA', ']]', 'XX', '[[', 'WA', 'XX', 'XX'],
            ['XX', 'C4', 'XX', 'XX', 'XX', 'XX', 'XX', 'C5', 'XX'],
        ], [
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'oo', 'oo', 'oo', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
        ], [
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'oo', 'oo', 'oo', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
        ], [
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'oo', 'oo', 'oo', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
            ['XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX', 'XX'],
        ]]

        reps = {
            'w': [1, 1, 1, 1, self.size - 4, 1, 1, 1, 1],
            'l': [1, 1, 1, 1],
        }

        if self.direction == dirs.S:
            mat[']]'][1] = {'face': 'wall', 'facing': 'east'}
            mat['[['][1] = {'face': 'wall', 'facing': 'west'}
            mat['^^'][1] = {'facing': 'north', 'delay': '4'}

        self.apply_template(tmpl, cmds, mat, reps, pos)

# Catalog the halls we know about.
_hall_traps = {}
# List of classes in this module.
for name, obj in inspect.getmembers(sys.modules[__name__], inspect.isclass):
    # Only count the ones that are subclasses if of hall_traps.Blank
    if issubclass(obj, Blank):
        _hall_traps[obj._name] = obj


def new(name, parent, position, size, length, direction):
    '''Return a new instance of the trap of a given name. Supply the parent
    hall object.'''
    if name in list(_hall_traps.keys()):
        return _hall_traps[name](parent, position, size, length, direction)
    return Blank(parent, position, size, length, direction)
