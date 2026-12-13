import sys
import inspect

from mcdungeon import materials
from mcdungeon import doors
from mcdungeon import cfg
from mcdungeon.utils import *
from random import *


class Blank(object):
    """No hall: the rooms on this side are not connected.

    Used internally for sides with no passage; it is not listed in the
    default config.
    """
    _name = 'blank'
    size = 0

    def __init__(self, parent, direction, offset):
        self.parent = parent
        self.direction = direction
        self.offset = offset

    def render(self):
        pass


class Single(Blank):
    """A hall one block wide, with walls, floor and ceiling.

    The end of the hall can get a single door and torches.
    """
    _name = 'single'
    size = 3

    def render(self):
        drawHall(self)


class Double(Blank):
    """A hall two blocks wide, with walls, floor and ceiling.

    The end of the hall can get a double door and torches.
    """
    _name = 'double'
    size = 4

    def render(self):
        drawHall(self)


class Triple(Blank):
    """A hall three blocks wide, with walls, floor and ceiling.

    Too wide for a door; the end of the hall can get torches.
    """
    _name = 'triple'
    size = 5

    def render(self):
        drawHall(self)


class Four(Blank):
    """A hall four blocks wide, with walls, floor and ceiling.

    Too wide for a door; the end of the hall can get torches.
    """
    _name = 'four'
    size = 6

    def render(self):
        drawHall(self)


class Ten(Blank):
    """A wide hall, ten blocks across, with walls, floor and ceiling.

    Too wide for a door; the end of the hall can get torches.
    """
    _name = 'ten'
    size = 12

    def render(self):
        drawHall(self)


def drawHall(hall):
    length = hall.parent.hallLength[hall.direction]
    start = hall.parent.loc
    if (hall.direction == 0):
        start += Vec(0, 0, 0)
        start = start.e(hall.offset)
        stepw = Vec(1, 0, 0)
        stepl = Vec(0, 0, 1)
        torch_facing = 'south'
    elif(hall.direction == 1):
        start += Vec(hall.parent.parent.room_size - 1, 0, 0)
        start = start.s(hall.offset)
        stepw = Vec(0, 0, 1)
        stepl = Vec(-1, 0, 0)
        torch_facing = 'west'
    elif(hall.direction == 2):
        start += Vec(0, 0, hall.parent.parent.room_size - 1)
        start = start.e(hall.offset)
        stepw = Vec(1, 0, 0)
        stepl = Vec(0, 0, -1)
        torch_facing = 'north'
    else:
        start += Vec(0, 0, 0)
        start = start.s(hall.offset)
        stepw = Vec(0, 0, 1)
        stepl = Vec(1, 0, 0)
        torch_facing = 'east'
    for j in range(length):
        pen = start + stepl * j
        # First wall
        for k in range(hall.parent.parent.room_height - 1):
            hall.parent.parent.setblock(pen.down(k), materials._wall)
        # hallway (ceiling and floor)
        for x in range(hall.size - 2):
            pen += stepw
            hall.parent.parent.setblock(pen, materials._ceiling)
            for k in range(1, hall.parent.parent.room_height - 2):
                hall.parent.parent.setblock(pen.down(k), materials.get('minecraft:air'))
            hall.parent.parent.setblock(
                pen.down(hall.parent.parent.room_height - 2),
                materials._floor)
        # Second wall
        pen += stepw
        for k in range(hall.parent.parent.room_height - 1):
            hall.parent.parent.setblock(pen.down(k), materials._wall)

    # Possible torches.
    pen = start + stepl * length
    hall.parent.parent.torches[pen.down(1)] = torch_facing
    hall.parent.parent.torches[
        pen.down(1) + (stepw * (hall.size - 1))] = torch_facing

    # Possible doors
    # Only halls of width 1 and 2 can have doors (single and double doors)
    if (3 <= hall.size <= 4):
        # find a starting position at the end of the hall
        pen = start + stepl * (length - 1)
        pen = pen.down(1)
        door = pen
        # Look for adjacent doors. We don't want doors upon doors.
        box = Box(door, 0, 0, 0)
        abort = False
        for x in iterate_points_surrounding_box(box):
            if (x in hall.parent.parent.doors):
                abort = True
        # Create the door
        if (abort == False):
            # Give this door a direction.
            hall.parent.parent.doors[door] = doors.Door()
            hall.parent.parent.doors[door].material = hall.parent.parent.doormaterial
            hall.parent.parent.doors[door].direction = hall.direction
            # place the actual door positions
            for x in range(hall.size - 2):
                pen += stepw
                hall.parent.parent.doors[door].doors.append(pen)


# Catalog the halls we know about.
_halls = {}
# List of classes in this module.
for name, obj in inspect.getmembers(sys.modules[__name__], inspect.isclass):
    # Only count the ones that are subclasses if of halls.Blank
    if issubclass(obj, Blank):
        _halls[obj._name] = obj


def new(name, parent, direction, offset):
    '''Return a new instance of the hall of a given name. Supply the parent
    dungeon object.'''
    if name in list(_halls.keys()):
        return _halls[name](parent, direction, offset)
    return Blank(parent, direction, offset)


def sizeByName(name):
    if name in _halls:
        return _halls[name].size
    return Blank.size
