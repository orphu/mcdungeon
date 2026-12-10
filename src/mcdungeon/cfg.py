import configparser
from copy import copy
import os
import re
import sys

from mcdungeon import HOME
from mcdungeon import items
from mcdungeon import materials
from mcdungeon import shop
from mcdungeon import snbtfiles
from mcdungeon.utils import TABLES, Vec
cache_dir = 'mcdungeon_cache'

loops = '0'
min_dist = '2'
max_dist = '10'
maximize_distance = 'True'
offset = ''
bury = 'True'
tower = '2.0'
ruin_ruins = 'True'
doors = '25'
torches_top = '50'
torches_bottom = '50'
wall = 'minecraft:cobblestone'
secret_door = 'minecraft:cobblestone'
floor = 'minecraft:stone'
ceiling = 'minecraft:cobblestone'
subfloor = 'minecraft:bedrock'
exit_portal = 'False'
chests = '10'
double_treasure = 'False'
enchant_system = 'table+book'
spawners = '2'
hidden_spawners = 'False'
SpawnCount = 4
SpawnMaxNearbyEntities = 6
SpawnMinDelay = 200
SpawnMaxDelay = 800
SpawnRequiredPlayerRange = 16
treasure_SpawnCount = 4
treasure_SpawnMaxNearbyEntities = 6
treasure_SpawnMinDelay = 200
treasure_SpawnMaxDelay = 800
treasure_SpawnRequiredPlayerRange = 16
chest_traps = '3'
sand_traps = '40'
skeleton_balconies = '25'
fill_caves = 'False'
torches_position = 3
hall_piston_traps = 75
resetting_hall_pistons = 'True'
secret_rooms = '75'
silverfish = '0'
maps = '0'
mapstore = ''
portal_exit = Vec(0, 0, 0)
dungeon_name = None
# Biome names and #tags (see configs/default.cfg)
DEFAULT_RIVER_BIOMES = '#is_river'
DEFAULT_OCEAN_BIOMES = '#is_ocean'
river_biomes = frozenset()
ocean_biomes = frozenset()
use_incomplete_chunks = 'False'

master_halls = []
master_hall_traps = []
master_rooms = []
master_srooms = []
master_features = []
master_stairwells = []
master_floors = []
master_ruins = [('blank', 1)]
default_entrances = []
master_entrances = {}
master_treasure = [('pitwitharchers', 1)]
master_projectile_traps = [('Arrow', 'arrow,20,pickup:2b')]
lookup_projectile_traps = {}
master_chest_traps = []
lookup_chest_traps = {}
master_mobs = {}
max_mob_tier = 0
structure_values = []
custom_spawners = {}
default_landmarks = []
master_landmarks = {}

file_extra_items = ''
file_dyes = os.path.join(TABLES, 'dye_colors.txt')
file_potions = os.path.join(TABLES, 'potions.txt')
file_magic_items = os.path.join(TABLES, 'magic_items.txt')
file_fortunes = os.path.join(TABLES, 'fortunes.txt')
dir_paintings = os.path.join(TABLES, 'paintings')
dir_books = os.path.join(TABLES, 'books')
dir_shops = os.path.join(TABLES, 'shops')
dir_extra_spawners = ''
dir_extra_items = ''

th_locked = 'False'
th_bonus = 0
th_intermediate = 0
th_spawners = 'False'
master_landmark_mobs = []

class _Parser(configparser.ConfigParser):
    '''A ConfigParser whose keys can be item ids, as in loot tables
    ("minecraft:torch: 100,5-20,0"): a line is split at its first "=" or
    ": " (a colon followed by a space or the end of the line), or at its
    first colon if it has neither.'''
    OPTCRE = re.compile(configparser.ConfigParser._OPT_TMPL.format(
        delim=r'=|:(?=\s|$)|:(?!.*(?:=|:(?:\s|$)))'), re.VERBOSE)


parser = _Parser(strict=False)


def get(section, var, default):
    global parser
    try:
        temp = parser.get(section, var)
    except:
        return default
    return temp


def getPath(section, var, default):
    global parser
    try:
        temp = parser.get(section, var)
    except:
        return default
    # Convert backslashes to forward slahes, normpath will then convert
    # them to the OS directory seperator
    temp = temp.replace('\\', '/')
    # Paths other than the default are relative to the config folder
    return os.path.join('configs', os.path.normpath(temp))


def _known_mob(name, section):
    '''Is a mob table entry a game entity (by its id, or a namespaced id
    written with !) or a custom spawner (file_<name>)?'''
    from mcworld import game
    n = name.lower()
    if n.startswith('file_'):
        ok = n[5:] in custom_spawners
    elif '!' in n:
        ok = True
    else:
        ok = game.qualify(n) in game.ENTITY_TYPES
    if not ok:
        hint = ' (did you mean file_%s?)' % name if n in custom_spawners else ''
        print('WARNING: Unknown mob %r in [%s]%s. Ignoring it.' % (name, section, hint))
    return ok


def _biome_list(spec, where):
    '''The biomes named by a comma-separated list of biome names and
    #tags. Unknown entries are reported and skipped.'''
    from mcworld import game
    out = set()
    for ref in spec.split(','):
        if not ref.strip():
            continue
        try:
            out |= game.biomes([ref])
        except game.UnknownName:
            print('WARNING: Unknown biome %r in %s. Ignoring it.' % (ref.strip(), where))
    return frozenset(out)


def _biome_sections(kind):
    '''{biome: items} from the [<kind>.<biomes>] sections, where <biomes>
    is a comma-separated list of biome names and #tags.'''
    out = {}
    prefix = kind + '.'
    for name in parser.sections():
        if name.startswith(prefix):
            for biome in _biome_list(name[len(prefix):], '[%s]' % name):
                out[biome] = parser.items(name)
    return out


def str2bool(string):
    if (
        string.lower() is False or
        string.lower() == 'false' or
        string.lower() == 'no' or
        string == '0'
    ):
        return False
    return True


def isDir(folder):
    if os.path.isdir(os.path.join(HOME, folder)):
        return True
    elif os.path.isdir(folder):
        return True
    return False


def isFile(file):
    if os.path.isfile(os.path.join(HOME, file)):
        return True
    elif os.path.isfile(file):
        return True
    return False


def LoadSpawners(path=os.path.join(TABLES, 'spawners')):
    global custom_spawners
    try:
        if os.path.isdir(os.path.join(HOME, path)):
            spawners_path = os.path.join(HOME, path)
        else:
            spawners_path = path
        for file in os.listdir(spawners_path):
            stem, ext = os.path.splitext(file)
            if ext == snbtfiles.EXTENSION:
                custom_spawners[stem.lower()] = os.path.join(
                    spawners_path,
                    file
                )
    except:
        print('Could not find spawners directory!')


def Load(filename='default.cfg'):
    global parser, offset, tower, doors, torches_top, wall, \
        floor, ceiling, exit_portal, master_halls, master_rooms, \
        master_features, master_floors, chests, double_treasure, \
        enchant_system, spawners, master_mobs, torches_bottom, min_dist, \
        max_dist, loops, fill_caves, \
        subfloor, torches_position, skeleton_balconies, \
        sand_traps, master_ruins, ruin_ruins, \
        maximize_distance, hall_piston_traps, resetting_hall_pistons, \
        structure_values, default_entrances, master_entrances, \
        master_treasure, secret_rooms, secret_door, silverfish, bury, \
        master_projectile_traps, maps, mapstore, \
        max_mob_tier, custom_spawners, \
        master_stairwells, hidden_spawners, master_srooms, SpawnCount, \
        SpawnMaxNearbyEntities, SpawnMinDelay, SpawnMaxDelay, \
        SpawnRequiredPlayerRange, chest_traps, master_chest_traps, \
        treasure_SpawnCount, treasure_SpawnMaxNearbyEntities, \
        treasure_SpawnMinDelay, treasure_SpawnMaxDelay, \
        treasure_SpawnRequiredPlayerRange, file_extra_items, file_dyes, \
        file_potions, file_magic_items, file_fortunes, \
        dir_paintings, \
        dir_books, dir_shops, dir_extra_spawners, dir_extra_items, \
        river_biomes, ocean_biomes, use_incomplete_chunks, master_hall_traps, \
        master_landmarks, default_landmarks, master_landmark_mobs, \
        th_locked, th_bonus, th_intermediate, th_spawners

    # A name in the configs folder (MCDungeon's own, or under the
    # current directory), or a path to a config file.
    tried = []
    for path in (os.path.join(HOME, 'configs', filename),
                 os.path.join('configs', filename), filename):
        if path not in tried:
            tried.append(path)
    found = next((p for p in tried if os.path.isfile(p)), None)
    if found is None:
        sys.exit('Config file "%s" not found. Looked for:\n    %s'
                 % (filename, '\n    '.join(tried)))
    filename = found

    print('Reading config from', filename, '...')
    try:
        with open(filename, encoding='utf-8') as fh:
            parser.read_file(fh)
    except (OSError, UnicodeDecodeError, configparser.Error) as e:
        sys.exit('Could not read config file %s: %s' % (filename, e))

    # Load the various extra file locations
    file_extra_items = getPath('locations',
                               'file_extra_items',
                               file_extra_items)
    file_dyes = getPath('locations', 'file_dyes', file_dyes)
    file_potions = getPath('locations', 'file_potions', file_potions)
    file_magic_items = getPath('locations',
                               'file_magic_items',
                               file_magic_items)
    file_fortunes = getPath('locations', 'file_fortunes', file_fortunes)
    dir_paintings = getPath('locations', 'dir_paintings', dir_paintings)
    dir_books = getPath('locations', 'dir_books', dir_books)
    dir_shops = getPath('locations', 'dir_shops', dir_shops)
    dir_extra_spawners = getPath('locations',
                                 'dir_extra_spawners',
                                 dir_extra_spawners)
    dir_extra_items = getPath('locations', 'dir_extra_items', dir_extra_items)

    # These are not used until actual generation begins, so check they are
    # good now.
    if isFile(file_fortunes) is False:
        print("Warning: fortune file '" + file_fortunes + "' not found.")
    if isDir(dir_paintings) is False:
        print("Warning: paintings directory '" + dir_paintings + "' not found.")
    if isDir(dir_books) is False:
        print("Warning: books directory '" + dir_books + "' not found.")
    if isDir(dir_shops) is False:
        print("Warning: shops directory '" + dir_shops + "' not found.")
    if dir_extra_spawners != '':
        if isDir(dir_extra_spawners) is False:
            print("Warning: extra spawners directory '" +\
                  dir_extra_spawners +\
                  "' not found.")
            dir_extra_spawners = ''
    if dir_extra_items != '':
        if isDir(dir_extra_items) is False:
            print("Warning: extra items directory '" +\
                  dir_extra_items +\
                  "' not found.")
            dir_extra_items = ''

    # Only vanilla items have been loaded so far, we can now load the rest
    if file_extra_items != '':
        items.LoadItems(file_extra_items)
    if dir_extra_items != '':
        items.LoadItemFiles(dir_extra_items)
    items.LoadDyedArmour(file_dyes)
    items.LoadPotions(file_potions)
    items.LoadMagicItems(file_magic_items)
    shop.Load(dir_shops)

    LoadSpawners()
    if dir_extra_spawners != '':
        LoadSpawners(dir_extra_spawners)
    if len(custom_spawners) > 0:
        print('Loaded', len(custom_spawners), 'custom spawners.')

    # Load master tables from .cfg.
    master_halls = parser.items('halls')
    try:
        master_hall_traps = parser.items('hall traps')
    except:
        print('WARNING: No hall traps section found in config. Using default.')
        master_hall_traps = [['Blank', 100]]

    master_rooms = parser.items('rooms')
    master_srooms = parser.items('secret rooms')
    master_features = parser.items('features')
    master_stairwells = parser.items('stairwells')
    master_floors = parser.items('floors')

    try:
        temp_projectile_traps = parser.items('projectile traps')
    except:
        print('WARNING: No projectile traps section found in config. Using default.')
        temp_projectile_traps = master_projectile_traps

    temp_chest_traps = parser.items('chest_traps')
    try:
        master_ruins = parser.items('ruins')
    except:
        print('WARNING: No ruins section found in config. Using default.')
    try:
        master_treasure = parser.items('treasure rooms')
    except:
        print('WARNING: No treasure rooms section found in config. '\
              ' Using default.')

    # Load per-biome entrances.
    # First, the default
    try:
        default_entrances = parser.items('entrances')
    except:
        default_entrances = [('SquareTowerEntrance', 10)]
    # Biome specific entrance definitions.
    master_entrances = _biome_sections('entrances')

    # Load per-biome landmarks.
    # First, the default
    try:
        default_landmarks = parser.items('landmarks')
    except:
        default_landmarks = [('SignPost', 10)]
    # Biome specific landmark definitions.
    master_landmarks = _biome_sections('landmarks')

    # Load the mob spawner tables
    max_mob_tier = 0
    if parser.has_section('mobs'):
        print('WARNING: This config file contains old-stye mob definitions.')
        print('You should update your config file with the new mob features.')
        temp_mobs = parser.items('mobs')
    elif parser.has_section('mobs.0'):
        temp_mobs = parser.items('mobs.0')
    else:
        sys.exit('Failed to read mob config from config file.')
    while len(temp_mobs) != 0:
        for mob in temp_mobs:
            mob_name = mob[0]
            if max_mob_tier not in master_mobs:
                master_mobs[max_mob_tier] = []
            if _known_mob(mob_name, 'mobs.%d' % max_mob_tier):
                master_mobs[max_mob_tier].append((mob_name, mob[1]))
        max_mob_tier += 1
        try:
            temp_mobs = parser.items('mobs.' + str(max_mob_tier))
        except:
            temp_mobs = []
            max_mob_tier -= 1
			
	# Landmark spawner mobs table
    if parser.has_section('landmark_mobs'):
        master_landmark_mobs = [m for m in parser.items('landmark_mobs')
                                if _known_mob(m[0], 'landmark_mobs')]
    else:
        master_landmark_mobs = master_mobs[0]
			
    # Process projectile traps config
    from mcworld import game
    master_projectile_traps = []
    for d in temp_projectile_traps:
        name = d[0].lower()
        try:
            (ent_name, prob, data) = (d[1].split(',', 2) + [''])[:3]
            prob = int(prob)
        except ValueError:
            print('WARNING: Projectile trap %r is not "entity, weight, data tag". '
                  'Ignoring it.' % d[0])
            continue
        ent_name = game.qualify(ent_name)
        if ent_name not in game.ENTITY_TYPES:
            print('WARNING: Unknown entity %r for projectile trap %r. Ignoring it.'
                  % (ent_name, d[0]))
            continue
        lookup_projectile_traps[name] = (ent_name, prob, data.strip())
        master_projectile_traps.append((name, prob))

    # Process chest_traps config
    for d in temp_chest_traps:
        (prob, number) = d[1].split(',')
        name = d[0].lower()
        lookup_chest_traps[name] = (prob, number)
        master_chest_traps.append((name, prob))

    # Load other config options
    offset = get('dungeon', 'offset', offset)
    bury = str2bool(get('dungeon', 'force_bury', bury))

    tower = float(get('dungeon', 'tower', tower))
    ruin_ruins = str2bool(get('dungeon', 'ruin_ruins', ruin_ruins))
    doors = int(get('dungeon', 'doors', doors))
    torches_top = int(get('dungeon',
                          'torches_top',
                          torches_top))
    torches_bottom = int(get('dungeon',
                             'torches_bottom',
                             torches_bottom))
    torches_position = int(get('dungeon',
                               'torches_position',
                               torches_position))

    wall = get('dungeon', 'wall', wall).lower()
    ceiling = get('dungeon', 'ceiling', ceiling).lower()
    floor = get('dungeon', 'floor', floor).lower()
    subfloor = get('dungeon', 'subfloor', subfloor).lower()
    secret_door = get('dungeon', 'secret_door', secret_door).lower()

    exit_portal = str2bool(get('dungeon', 'exit_portal', exit_portal))

    chests = float(get('dungeon', 'chests', chests))
    double_treasure = str2bool(get('dungeon',
                                   'double_treasure',
                                   double_treasure))
    enchant_system = get('dungeon', 'enchant_system', enchant_system).lower()
    spawners = float(get('dungeon', 'spawners', spawners))
    hidden_spawners = str2bool(get('dungeon',
                                   'hidden_spawners',
                                   hidden_spawners))
    SpawnCount = int(get('dungeon', 'SpawnCount', SpawnCount))
    SpawnMaxNearbyEntities = int(get('dungeon',
                                     'SpawnMaxNearbyEntities',
                                     SpawnMaxNearbyEntities))
    SpawnMinDelay = int(get('dungeon', 'SpawnMinDelay', SpawnMinDelay))
    SpawnMaxDelay = int(get('dungeon', 'SpawnMaxDelay', SpawnMaxDelay))
    SpawnRequiredPlayerRange = int(get('dungeon',
                                       'SpawnRequiredPlayerRange',
                                       SpawnRequiredPlayerRange))
    # These fall back to the above when not set
    treasure_SpawnCount = int(get('dungeon',
                                  'treasure_SpawnCount',
                                  SpawnCount))
    treasure_SpawnMaxNearbyEntities = int(get(
        'dungeon',
        'treasure_SpawnMaxNearbyEntities',
        SpawnMaxNearbyEntities)
    )
    treasure_SpawnMinDelay = int(get('dungeon',
                                     'treasure_SpawnMinDelay',
                                     SpawnMinDelay))
    treasure_SpawnMaxDelay = int(get('dungeon',
                                     'treasure_SpawnMaxDelay',
                                     SpawnMaxDelay))
    treasure_SpawnRequiredPlayerRange = int(get(
        'dungeon',
        'treasure_SpawnRequiredPlayerRange',
        SpawnRequiredPlayerRange)
    )
    min_dist = int(get('dungeon', 'min_dist', min_dist))
    max_dist = int(get('dungeon', 'max_dist', max_dist))
    maximize_distance = str2bool(get('dungeon', 'maximize_distance',
                                     maximize_distance))
    chest_traps = int(get('dungeon', 'chest_traps', chest_traps))
    hall_piston_traps = int(get('dungeon', 'hall_piston_traps',
                                hall_piston_traps))
    resetting_hall_pistons = str2bool(get('dungeon',
                                          'resetting_hall_pistons',
                                          resetting_hall_pistons))
    skeleton_balconies = int(get('dungeon', 'skeleton_balconies',
                                 skeleton_balconies))
    sand_traps = int(get('dungeon', 'sand_traps', sand_traps))
    loops = int(get('dungeon', 'loops', loops))

    fill_caves = str2bool(get('dungeon', 'fill_caves', fill_caves))
    secret_rooms = int(get('dungeon', 'secret_rooms', secret_rooms))
    silverfish = int(get('dungeon', 'silverfish', silverfish))
    maps = int(get('dungeon', 'maps', maps))
    mapstore = get('dungeon', 'mapstore', mapstore)

    th_locked = str2bool(get('treasure hunt', 'locked', th_locked))
    th_bonus = int(get('treasure hunt', 'bonus', th_bonus))
    th_intermediate = int(get('treasure hunt', 'intermediate', th_intermediate))
    th_spawners = str2bool(get('treasure hunt', 'spawners', th_spawners))
	
    if (tower < 1.0):
        sys.exit('The tower height parameter is too small. This should be '
                 ' >= 1.0. Check the cfg file.')

    if (chests < 0.0 or chests > 10.0):
        sys.exit('Chests should be between 0 and 10. Check the cfg file.')

    if (spawners < 0.0 or spawners > 10.0):
        sys.exit('Spawners should be between 0 and 10. Check the cfg file.')

    if (torches_position < 1 or torches_position > 3):
        sys.exit('torches_position should be between 1-3. Check the cfg file.')

    # Set the wall, ceiling, and floor materials: a block state, or one of
    # MCDungeon's meta materials (meta_stonedungeon, ...).
    for setting, value in (('wall', wall), ('ceiling', ceiling), ('floor', floor),
                           ('subfloor', subfloor), ('secret_door', secret_door)):
        if value.startswith('meta_'):
            mat = getattr(materials, value, None)
            if not isinstance(mat, materials.MetaMaterial):
                sys.exit('Unknown meta material %r for %s in the [dungeon] section of '
                         'the config.' % (value, setting))
        else:
            try:
                mat = materials.get(value)
            except ValueError as e:
                sys.exit('Bad block %r for %s in the [dungeon] section of the config: %s'
                         % (value, setting, e))
        setattr(materials, '_' + setting, copy(mat))

    # Load structure list: block ids. Any state of a listed block counts.
    for a in str(get('dungeon', 'structures', '')).split(','):
        a = a.strip().lower()
        if not a:
            continue
        try:
            structure_values.append(materials.get(a).block)
        except ValueError as e:
            sys.exit('Bad block %r in structures in the [dungeon] section of the config: %s'
                     % (a, e))

    # Restricted biomes
    river_biomes = _biome_list(get('dungeon', 'river_biomes', DEFAULT_RIVER_BIOMES),
                               'river_biomes')
    ocean_biomes = _biome_list(get('dungeon', 'ocean_biomes', DEFAULT_OCEAN_BIOMES),
                               'ocean_biomes')

    use_incomplete_chunks = str2bool(get('dungeon', 'use_incomplete_chunks',
                                     use_incomplete_chunks))
