"""Build the test fixture world with a local vanilla server of the minimum
Minecraft version (mcworld.version.MIN_GAME_VERSION), downloaded if needed,
so the tests check that MCDungeon reads and writes the oldest worlds it
supports.

Creates a seeded world, force-loads a 6x6 chunk area spanning negative and
positive coordinates (so it contains fully generated chunks in four region
files), and places known content:

* individual block states with properties
* blocks at the lowest and highest buildable y
* one section holding several hundred distinct block states, so palette
  indices need more than 8 bits
* block entities (chest with items, sign, spawner)
* named entities in positive and negative chunks

Every placement is confirmed by the server, and what was placed is recorded
in tests/fixtures/world-min.json for the tests to assert against.

Usage:
    python tools/make_fixtures.py
"""

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'src'))

from make_world import jar_for  # noqa: E402
from mcserver import MinecraftServer, ServerError  # noqa: E402
from mcworld import MIN_GAME_VERSION, blocks  # noqa: E402

SEED = 'mcdungeon-fixture'
FIXTURE_DIR = os.path.join(ROOT, 'tests', 'fixtures', 'world-min')
MANIFEST = os.path.join(ROOT, 'tests', 'fixtures', 'world-min.json')

# Force-loaded area, in blocks: chunks -3..2 on both axes.
AREA = (-48, -48, 47, 47)
PAD_Y = 200
MANY_STATES_ORIGIN = (16, 192, 16)   # section y=12 of chunk (1, 1)

SINGLE_BLOCKS = [
    # (x, y, z, state) -- placed with `setblock ... strict`
    (0, PAD_Y, 0, 'minecraft:oak_stairs[facing=east,half=top,shape=straight,waterlogged=false]'),
    (1, PAD_Y, 0, 'minecraft:stone_brick_slab[type=top,waterlogged=false]'),
    (2, PAD_Y, 0, 'minecraft:red_wool'),
    (3, PAD_Y, 0, 'minecraft:wall_torch[facing=north]'),
    (4, PAD_Y, 0, 'minecraft:oak_door[facing=south,half=lower,hinge=left,open=false,powered=false]'),
    (4, PAD_Y + 1, 0, 'minecraft:oak_door[facing=south,half=upper,hinge=left,open=false,powered=false]'),
    (5, PAD_Y, 0, 'minecraft:iron_bars[east=true,north=false,south=false,waterlogged=false,west=true]'),
    (6, PAD_Y, 0, 'minecraft:stone_bricks'),
    # Negative coordinates (chunk -1,-1)
    (-1, PAD_Y, -1, 'minecraft:mossy_stone_bricks'),
    (-16, PAD_Y, -16, 'minecraft:spruce_stairs[facing=west,half=bottom,shape=outer_left,waterlogged=false]'),
    (-5, PAD_Y, -3, 'minecraft:blue_concrete'),
    # Height extremes
    (3, 319, 3, 'minecraft:gold_block'),
    (4, -64, 4, 'minecraft:diamond_block'),
]

BLOCK_ENTITIES = [
    # (x, y, z, state, snbt, checks) -- checks are substrings expected in
    # `data get block` output, proving the block entity data was stored.
    (8, PAD_Y, 2, 'minecraft:chest[facing=west,type=single,waterlogged=false]',
     '{CustomName:"Fixture Chest",Items:[{Slot:0b,id:"minecraft:diamond",count:3},'
     '{Slot:5b,id:"minecraft:oak_planks",count:64}]}',
     ['minecraft:diamond', 'Fixture Chest']),
    (9, PAD_Y, 2, 'minecraft:oak_sign[rotation=4,waterlogged=false]',
     '{front_text:{messages:["Hello","Fixture","",""]}}',
     ['Hello', 'Fixture']),
    (10, PAD_Y, 2, 'minecraft:spawner',
     '{SpawnData:{entity:{id:"minecraft:husk"}}}',
     ['minecraft:husk']),
]

ENTITIES = [
    # (type, x, y, z, name, extra snbt) -- a stone platform is placed below.
    ('minecraft:husk', 8.5, PAD_Y + 1, 8.5, 'Fixture Husk',
     'NoAI:1b,PersistenceRequired:1b,Silent:1b'),
    ('minecraft:armor_stand', -7.5, PAD_Y + 1, -7.5, 'Fixture Stand', 'NoGravity:1b'),
]


def many_states():
    """Several hundred distinct, self-supporting block states that never
    change on their own (no gravity, no growth, no shape updates)."""
    out = []
    for name in sorted(blocks._BLOCKS):
        short = name.split(':', 1)[1]
        props = blocks.block_properties(name)
        if not props:
            if (short.endswith(('_wool', '_planks', '_ore')) or
                    (short.endswith('_terracotta') and 'glazed' not in short) or
                    (short.endswith('_concrete')) or
                    short in ('stone', 'granite', 'diorite', 'andesite', 'calcite', 'tuff',
                              'cobblestone', 'bricks', 'stone_bricks', 'obsidian',
                              'iron_block', 'gold_block', 'diamond_block', 'emerald_block',
                              'lapis_block', 'coal_block', 'netherite_block')):
                out.append(name)
        elif set(props) == {'axis'} and (short.endswith(('_log', '_wood', '_stem', '_hyphae'))
                                        or short in ('quartz_pillar', 'purpur_pillar',
                                                     'bone_block', 'basalt', 'polished_basalt')):
            out.extend('%s[axis=%s]' % (name, a) for a in props['axis'])
        elif set(props) == {'facing'} and short.endswith('_glazed_terracotta'):
            out.extend('%s[facing=%s]' % (name, f) for f in props['facing'])
    return out


def place(srv, x, y, z, state, snbt=''):
    m = srv.command('setblock %d %d %d %s%s strict' % (x, y, z, state, snbt),
                    expect=r'Changed the block|Could not set|not loaded|Unknown|Incorrect|'
                           r'Expected|Invalid|out of the world')
    if 'Changed the block' not in m.group(0):
        raise ServerError('setblock %d %d %d %s failed: %s' % (x, y, z, state, m.group(0)))
    if not srv.block_is(x, y, z, state):
        raise ServerError('Block at %d %d %d is not %s after placing it' % (x, y, z, state))


def wait_until_loaded(srv, x, y, z, attempts=120):
    """Force-loaded chunks generate asynchronously; retry until placeable."""
    import time
    for _ in range(attempts):
        m = srv.command('setblock %d %d %d minecraft:bedrock' % (x, y, z),
                        expect=r'Changed the block|Could not set|not loaded')
        if 'not loaded' not in m.group(0):
            return
        time.sleep(0.5)
    raise ServerError('Area never finished loading')


def main():
    build = tempfile.mkdtemp(prefix='mcd_fixture_')
    manifest = {'seed': SEED, 'force_loaded_blocks': AREA, 'blocks': [],
                'block_entities': [], 'entities': [], 'many_states': {}}
    jar = jar_for(MIN_GAME_VERSION)
    with MinecraftServer(build, level_name='fixture', seed=SEED, jar=jar) as srv:
        for rule, value in (('spawn_mobs', 'false'), ('advance_time', 'false'),
                            ('advance_weather', 'false'), ('random_tick_speed', '0'),
                            ('mob_griefing', 'false')):
            srv.command('gamerule %s %s' % (rule, value), expect=r'Game ?rule|set to|now')
        srv.command('forceload add %d %d %d %d' % AREA, expect=r'[Mm]arked|force loaded')

        # Wait for the far corners to finish generating.
        for x, z in ((AREA[0], AREA[1]), (AREA[2], AREA[3]), (AREA[0], AREA[3]), (AREA[2], AREA[1])):
            wait_until_loaded(srv, x, 318, z)
            srv.command('setblock %d 318 %d minecraft:air' % (x, z), expect=r'.')

        for x, y, z, state in SINGLE_BLOCKS:
            place(srv, x, y, z, state)
            manifest['blocks'].append({'pos': [x, y, z], 'state': state})

        for x, y, z, state, snbt, checks in BLOCK_ENTITIES:
            place(srv, x, y, z, state, snbt)
            out = srv.command('data get block %d %d %d' % (x, y, z),
                              expect=r'has the following block data').string
            line = srv.log[-1]
            missing = [c for c in checks if c not in line]
            if missing:
                raise ServerError('Block entity at %d %d %d lacks %s: %s' % (x, y, z, missing, line))
            manifest['block_entities'].append({'pos': [x, y, z], 'state': state, 'contains': checks})

        for etype, x, y, z, name, extra in ENTITIES:
            place(srv, int(x // 1), int(y) - 1, int(z // 1), 'minecraft:stone')
            srv.command('summon %s %s %s %s {CustomName:"%s",%s}' % (etype, x, y, z, name, extra),
                        expect=r'Summoned new')
            manifest['entities'].append({'id': etype, 'pos': [x, y, z], 'name': name})

        states = many_states()
        ox, oy, oz = MANY_STATES_ORIGIN
        positions = []
        for i, state in enumerate(states):
            layer, rest = divmod(i, 256)
            z, x = divmod(rest, 16)
            if layer >= 16:
                break
            p = (ox + x, oy + layer, oz + z)
            place(srv, p[0], p[1], p[2], state)
            positions.append({'pos': list(p), 'state': state})
        manifest['many_states'] = {'chunk': [1, 1], 'section_y': oy // 16,
                                   'count': len(positions), 'blocks': positions}
        print('Placed %d distinct states in one section' % len(positions))

    problems = [p for p in srv.problems() if 'OFFLINE' not in p and 'online-mode' not in p
                and 'make no attempt' not in p and 'hackers' not in p and 'codename' not in p]
    if problems:
        print('Server warnings:\n  ' + '\n  '.join(problems))

    world = srv.world_dir
    if os.path.exists(FIXTURE_DIR):
        shutil.rmtree(FIXTURE_DIR)
    os.makedirs(FIXTURE_DIR)
    shutil.copy2(os.path.join(world, 'level.dat'), FIXTURE_DIR)
    shutil.copytree(os.path.join(world, 'data'), os.path.join(FIXTURE_DIR, 'data'))
    ow = os.path.join(world, 'dimensions', 'minecraft', 'overworld')
    for sub in ('region', 'entities', 'poi', 'data'):
        if os.path.isdir(os.path.join(ow, sub)):
            shutil.copytree(os.path.join(ow, sub),
                            os.path.join(FIXTURE_DIR, 'dimensions', 'minecraft', 'overworld', sub))
    manifest['spawn'] = None
    with open(MANIFEST, 'w') as f:
        json.dump(manifest, f, indent=1)
        f.write('\n')
    shutil.rmtree(build)
    print('Fixture written to %s' % os.path.relpath(FIXTURE_DIR))


if __name__ == '__main__':
    main()
