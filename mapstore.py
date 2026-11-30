# Generates map items from MCDungeon block arrays
#
# Minecraft 26.3 keeps map data in <world>/data/minecraft/maps/:
#
#   last_id.dat   {DataVersion, data: {map: Int}}  the last map id handed out
#   <id>.dat      {DataVersion, data: {scale: Byte, dimension: String,
#                  xCenter: Int, zCenter: Int, colors: ByteArray[16384],
#                  locked: Byte, trackingPosition: Byte, unlimitedTracking: Byte}}
#
# Both are gzipped NBT. colors is indexed x + z * 128, 0 == upper left.
# A map item is a minecraft:filled_map with a minecraft:map_id component.
#
# MCDungeon also keeps mcdungeon_maps.json there: the map ids each dungeon
# uses, and the ids of deleted dungeons' maps, which can be reused.

import os
import sys
import json
import shutil
import hashlib

from numpy import uint8, zeros

import mctags
from mcworld import nbt, version
from mcworld.nbt import Byte, Compound, Int, String
from utils import Vec
import materials

CACHE_NAME = 'mcdungeon_maps.json'
MAPS_DIR = os.path.join('data', 'minecraft', 'maps')

_VALID_CHARACTERS = set("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
                        "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~ ")


def _map_file(mapid):
    return '%d.dat' % mapid


def _clean(line):
    return ''.join(x for x in line if x in _VALID_CHARACTERS)


class new:

    def __init__(self, mapstore, dir_paintings='paintings'):
        self.mapstore = os.path.join(mapstore, MAPS_DIR)
        os.makedirs(self.mapstore, exist_ok=True)

        # The game's last map id, if the world has made any maps.
        self.last_id_path = os.path.join(self.mapstore, 'last_id.dat')
        if os.path.isfile(self.last_id_path):
            self.idcounts = nbt.load(self.last_id_path)
        else:
            self.idcounts = Compound()
        self.idcounts.setdefault('data', Compound())
        self.idcounts['DataVersion'] = Int(version.DATA_VERSION)

        # Load the mcdungeon map ID usage cache
        cache = os.path.join(self.mapstore, CACHE_NAME)
        if os.path.isfile(cache):
            try:
                with open(cache) as f:
                    raw = json.load(f)
                self.mapcache = {
                    'used': {str(k): set(int(m) for m in v)
                             for k, v in raw['used'].items()},
                    'available': set(int(m) for m in raw['available'])}
            except Exception as e:
                print(e)
                print("Failed to read the mcdungeon maps cache file.")
                print("The file tracking MCDungeon map usage may be corrupt.")
                print("You can try deleting or moving this file to recover:")
                print(cache)
                sys.exit(1)
        else:
            print('Mapstore cache not found. Creating new one...')
            self.mapcache = {'used': {}, 'available': set()}

        # Map file hashes, so a painting already in the world is reused
        self.maphash = {}
        for file in os.listdir(self.mapstore):
            stem = file[:-4]
            if file.endswith('.dat') and stem.isdigit():
                with open(os.path.join(self.mapstore, file), 'rb') as f:
                    self.maphash[hashlib.md5(f.read()).digest()] = int(stem)

        # Store paintings path
        if os.path.isdir(os.path.join(sys.path[0], dir_paintings)):
            self.painting_path = os.path.join(sys.path[0], dir_paintings)
        elif os.path.isdir(dir_paintings):
            self.painting_path = dir_paintings
        else:
            sys.exit("Error: Could not find the paintings folder!")

    def _next_id(self):
        '''Take the next map id from the game's counter.'''
        data = self.idcounts['data']
        mapid = int(data.get('map', -1)) + 1
        data['map'] = Int(mapid)
        return mapid

    def update_mapstore(self):
        '''Flushes last_id.dat and the mcdungeon maps cache to disk'''
        try:
            with open(os.path.join(self.mapstore, CACHE_NAME), 'w') as f:
                json.dump({'used': {k: sorted(v) for k, v in self.mapcache['used'].items()},
                           'available': sorted(self.mapcache['available'])}, f)
        except Exception as e:
            print(e)
            sys.exit('Failed to write %s.' % CACHE_NAME)
        try:
            nbt.save(self.idcounts, self.last_id_path)
        except Exception as e:
            print(e)
            sys.exit('Failed to write last_id.dat.')

    def delete_maps(self, loc):
        '''Delete maps for the given dungeon key and return those map IDs to the
        avilable pool.'''
        if loc in self.mapcache['used']:
            self.mapcache['available'].update(self.mapcache['used'][loc])
            for m in self.mapcache['used'][loc]:
                try:
                    os.remove(os.path.join(self.mapstore, _map_file(m)))
                except OSError:
                    pass
            del(self.mapcache['used'][loc])
            self.update_mapstore()
        else:
            print('No maps found for dungeon at ', loc)

    def add_painting(self, painting_file):
        '''Copy a painting's map into the world (once) and return a map item
        for it, named and described by the painting's .txt file.'''
        src = os.path.join(self.painting_path, painting_file + '.dat')
        with open(src, 'rb') as f:
            painting_file_hash = hashlib.md5(f.read()).digest()
        # Look up file in hashtable
        if painting_file_hash in self.maphash:
            mapid = self.maphash[painting_file_hash]
        else:
            mapid = self._next_id()
            # Copy the map to the data dir
            dest = os.path.join(self.mapstore, _map_file(mapid))
            try:
                shutil.copy(src, dest)
            except OSError:
                sys.exit('Error when placing painting in map directory.')
            self.maphash[painting_file_hash] = mapid   # Update hashtable
            self.update_mapstore()

        # The first line is the name; up to 5 lines of 50 chars of lore follow.
        with open(os.path.join(self.painting_path, painting_file + '.txt')) as f:
            loredata = f.read().splitlines()
        name = _clean(loredata.pop(0)) if loredata else painting_file
        lore = [_clean(p)[:50] for p in loredata[:5]]
        comps = {'map_id': Int(mapid), 'custom_name': mctags.text(name)}
        if lore:
            comps['lore'] = mctags.text_list(lore)
        return mctags.item('filled_map', components=comps)

    def generate_map(self, dungeon, level):
        '''Generate a new map, save it to disk, flush the cache, and return a
        map item with the appropriate map ID.'''

        dungeon_key = '%s,%s' % (dungeon.position.x, dungeon.position.z)
        if dungeon_key not in self.mapcache['used']:
            self.mapcache['used'][dungeon_key] = set()

        # Find a map id. Look in the available list for old mcdungeon maps
        # that can be reused. If not, take the game's next id.
        if len(self.mapcache['available']) == 0:
            mapid = self._next_id()
        else:
            mapid = self.mapcache['available'].pop()
        self.mapcache['used'][dungeon_key].add(mapid)
        filename = os.path.join(self.mapstore, _map_file(mapid))

        # The map is locked, so the game never redraws it. The centre is far
        # away too, where players are unlikely to go.
        tags = Compound({
            'DataVersion': Int(version.DATA_VERSION),
            'data': Compound({
                'scale': Byte(0),
                'dimension': String('minecraft:overworld'),
                'xCenter': Int(-12500000),
                'zCenter': Int(-12500000),
                'locked': Byte(1),
                'trackingPosition': Byte(0),
                'unlimitedTracking': Byte(0),
            }),
        })
        colors = zeros(16384, uint8)

        # Generate the map.
        blocks = dungeon.blocks
        y = level * dungeon.room_height - 3
        # Scale the map. We only scale up, not down since scaling
        # looks terrible.
        max_dungeon = max(dungeon.xsize * dungeon.room_size,
                          dungeon.zsize * dungeon.room_size)
        max_dungeon = max(128, max_dungeon)

        # If the size is less than 8, try to center it.
        xoffset = 0
        zoffset = 0
        if dungeon.xsize * dungeon.room_size < 128:
            xoffset = (128 - dungeon.xsize * dungeon.room_size) // 2
        if dungeon.zsize * dungeon.room_size < 128:
            zoffset = (128 - dungeon.zsize * dungeon.room_size) // 2

        # Draw pixels on the map corresponding to blocks just above
        # floor level. Color chests and spawners. Hide things that should be
        # hidden.
        for x in range(128):
            for z in range(128):
                block = Vec(x * max_dungeon // 128 - xoffset,
                            y,
                            z * max_dungeon // 128 - zoffset)
                if block in blocks:
                    mat = blocks[block].material
                    if mat == materials.StonePressurePlate:
                        colors[x + z * 128] = 10
                    elif blocks[block].hide is True:
                        colors[x + z * 128] = 0
                    elif blocks[block].blank is True:
                        colors[x + z * 128] = 0
                    elif mat == materials.Air:
                        colors[x + z * 128] = 10
                    elif mat == materials.Spawner:
                        colors[x + z * 128] = 48
                    elif (mat == materials.Chest or
                          mat == materials.TrappedChest):
                        colors[x + z * 128] = 42
                    else:
                        colors[x + z * 128] = 54
                else:
                    colors[x + z * 128] = 0

        # Draw the level number in the corner
        digits = [
            [0, 1, 0,
             1, 0, 1,
             1, 0, 1,
             1, 0, 1,
             0, 1, 0],
            [0, 1, 0,
             1, 1, 0,
             0, 1, 0,
             0, 1, 0,
             1, 1, 1],
            [1, 1, 1,
             0, 0, 1,
             1, 1, 1,
             1, 0, 0,
             1, 1, 1],
            [1, 1, 0,
             0, 0, 1,
             0, 1, 0,
             0, 0, 1,
             1, 1, 0],
            [1, 0, 1,
             1, 0, 1,
             1, 1, 1,
             0, 0, 1,
             0, 0, 1],
            [1, 1, 1,
             1, 0, 0,
             1, 1, 1,
             0, 0, 1,
             1, 1, 1],
            [0, 1, 1,
             1, 0, 0,
             1, 1, 1,
             1, 0, 1,
             1, 1, 1],
            [1, 1, 1,
             0, 0, 1,
             0, 1, 0,
             0, 1, 0,
             0, 1, 0],
            [1, 1, 1,
             1, 0, 1,
             1, 1, 1,
             1, 0, 1,
             1, 1, 1],
            [1, 1, 1,
             1, 0, 1,
             1, 1, 1,
             0, 0, 1,
             1, 1, 1]
        ]
        sx = 120
        if level < 10:
            sx = 124
        sz = 123
        for d in str(level):
            for x in range(3):
                for z in range(5):
                    if digits[int(d)][x + z * 3] == 1:
                        colors[x + sx + (z + sz) * 128] = 16
            sx += 4

        # Save the map file, cache, and last_id.dat
        tags['data']['colors'] = nbt.ByteArray(colors.view('int8'))
        nbt.save(tags, filename)
        self.update_mapstore()

        # Return a map item
        name = (dungeon.dungeon_name + ' Lv {l}').format(l=level)
        print(name)
        return mctags.item('filled_map', components={
            'map_id': Int(mapid), 'custom_name': mctags.text(name)})
