"""Phase 4: the 26.3 world's height, terrain and biomes.

Unit tests cover biome names and tags, config parsing, and the rock, ores
and bedrock terrain.py writes. The rest run MCDungeon on real terrain from
tools/make_terrain.py (deserts, jungles, snow, oceans, rivers and the deep
caves under them) and have the server load the result.
"""

import collections
import json
import os
import random
import shutil
import subprocess
import sys

import numpy
import pytest

from conftest import ENV, PACKAGE, ROOT, mcdungeon

os.chdir(ROOT)
sys.argv = sys.argv[:1]

from mcdungeon import terrain  # noqa: E402
from mcserver import MinecraftServer  # noqa: E402
from mcworld import World, game, state  # noqa: E402

CONFIGS = sorted(f[:-4] for f in os.listdir(os.path.join(PACKAGE, 'configs')) if f.endswith('.cfg'))
CAVE_SPACE = ('minecraft:air', 'minecraft:cave_air', 'minecraft:water', 'minecraft:lava')
DESERT_THEMES = {'egyptian', 'greek', 'roman'}


# --- biome names and tags ---

def test_biome_names_and_tags():
    assert game.biomes('desert') == {'minecraft:desert'}
    assert game.biomes('minecraft:desert, #is_river') == {
        'minecraft:desert', 'minecraft:river', 'minecraft:frozen_river'}
    assert game.biomes(['#minecraft:is_badlands']) == {
        'minecraft:badlands', 'minecraft:eroded_badlands', 'minecraft:wooded_badlands'}
    assert 'minecraft:deep_frozen_ocean' in game.biomes('#is_ocean')
    assert game.biomes('') == frozenset()
    for bad in ('mesa', '#is_mesa', '2'):
        with pytest.raises(game.UnknownName):
            game.biomes(bad)


def test_snowy_biomes():
    for b in ('snowy_plains', 'minecraft:frozen_river', 'ice_spikes', 'snowy_beach', 'grove'):
        assert game.is_snowy(b), b
    for b in ('taiga', 'desert', 'plains', 'nether_wastes', None):
        assert not game.is_snowy(b), b


def test_name_themes_follow_the_biome():
    from mcdungeon import namegenerator
    random.seed(4)
    assert {namegenerator.namegenerator('minecraft:desert').theme for _ in range(30)} <= DESERT_THEMES
    assert namegenerator.namegenerator('minecraft:mushroom_fields').theme == 'welsh'
    assert {namegenerator.namegenerator('minecraft:jungle').theme
            for _ in range(30)} <= {'mayan', 'elven'}
    # Rivers, oceans and unknown biomes draw from every theme
    assert len({namegenerator.namegenerator(None).theme for _ in range(60)}) == 5


# --- configs ---

_LOAD = '''
import json, sys
sys.argv = ['x']
from mcdungeon import cfg
cfg.Load(%r)
print('RESULT ' + json.dumps({
    'river': sorted(cfg.river_biomes), 'ocean': sorted(cfg.ocean_biomes),
    'entrances': {b: dict(v) for b, v in cfg.master_entrances.items()},
    'landmarks': {b: dict(v) for b, v in cfg.master_landmarks.items()},
}))
'''


def load_config(name):
    '''Load a config in a fresh interpreter (cfg keeps state between
    loads); returns (what it read, what it printed).'''
    proc = subprocess.run([sys.executable, '-c', _LOAD % name], cwd=ROOT, env=ENV,
                          capture_output=True, text=True, timeout=120)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    line = [l for l in out.splitlines() if l.startswith('RESULT ')][0]
    return json.loads(line[7:]), out


@pytest.mark.parametrize('name', CONFIGS)
def test_shipped_configs_name_real_biomes(name):
    got, out = load_config(name + '.cfg')
    assert 'WARNING' not in out, out
    assert set(got['river']) == game.BIOME_TAGS['minecraft:is_river']
    assert set(got['ocean']) == game.BIOME_TAGS['minecraft:is_ocean']
    entrances = got['entrances']
    assert 'oasis' in entrances['minecraft:desert']   # configparser lowercases names
    for tag in ('is_jungle', 'is_badlands', 'is_hill', 'is_mountain'):
        for b in game.BIOME_TAGS['minecraft:' + tag]:
            assert b in entrances, b
    assert 'minecraft:savanna_plateau' in entrances
    assert 'minecraft:plains' not in entrances          # the default set


def test_unknown_biomes_are_reported(tmp_path):
    with open(os.path.join(PACKAGE, 'configs', 'default.cfg')) as f:
        text = f.read()
    text = text.replace('river_biomes: #is_river', 'river_biomes: river, mud_flats')
    text = text.replace('ocean_biomes: #is_ocean', 'ocean_biomes:')
    text = text.replace('[entrances.desert]', '[entrances.desert,#is_mesa]')
    path = tmp_path / 'biomes.cfg'
    path.write_text(text)
    got, out = load_config(str(path))
    assert "Unknown biome 'mud_flats' in river_biomes" in out
    assert "Unknown biome '#is_mesa' in [entrances.desert,#is_mesa]" in out
    assert got['river'] == ['minecraft:river']
    assert got['ocean'] == []                           # empty turns the check off
    assert 'minecraft:desert' in got['entrances']


# --- rock, ores and bedrock ---

@pytest.fixture
def chunk(world_copy):
    with World(world_copy) as w:
        yield w.get_chunk(0, 0)


def names_by_y(chunk, top=None):
    '''{block name: absolute ys holding it}, below absolute ``top``.'''
    out = collections.defaultdict(set)
    view = chunk.blocks if top is None else chunk.blocks[:top - chunk.min_y]
    for sid in numpy.unique(view):
        ys = numpy.nonzero((view == sid).any(axis=(1, 2)))[0] + chunk.min_y
        out[state(int(sid)).name] |= set(int(y) for y in ys)
    return out


def test_deepslate_gives_way_to_stone():
    assert terrain.deepslate_chance(-64) == 1 and terrain.deepslate_chance(-1) == 1
    assert terrain.deepslate_chance(0) == 1 and 0 < terrain.deepslate_chance(4) < 1
    assert terrain.deepslate_chance(8) == 0 and terrain.deepslate_chance(200) == 0


def test_fill_caves_fills_air_and_fluids(chunk):
    b = chunk.blocks
    water, lava, air = (terrain._sid(n) for n in
                        ('minecraft:water', 'minecraft:lava[level=0]', 'minecraft:cave_air'))
    top = 40
    i = top - chunk.min_y
    b[i - 70:i - 60, 2:6, 2:6] = water         # an aquifer around y -30
    b[5:8, 0:16, 0:16] = lava                  # a lava lake at y -59
    b[i - 20:i, 8:12, 8:12] = air              # a cave reaching up to the top
    b[i:i + 5, 8:12, 8:12] = air               # and above it, left alone
    chunk.mark_blocks_dirty()
    random.seed(1)
    filled = terrain.fill_caves(chunk, top)
    assert filled >= 10 * 16 + 3 * 256 + 20 * 16    # at least what was put there
    below = names_by_y(chunk, top)
    for name in CAVE_SPACE:
        assert name not in below, name
    assert (chunk.blocks[i:i + 5, 8:12, 8:12] == air).all()
    # What was filled is stone or deepslate by depth
    assert (chunk.blocks[5:8] == terrain.DEEPSLATE).all()              # y -59 to -57
    assert (chunk.blocks[i - 70:i - 60, 2:6, 2:6] == terrain.DEEPSLATE).all()  # y -30
    assert (chunk.blocks[i - 20:i, 8:12, 8:12] == terrain.STONE).all()  # y 20 to 39


def test_fill_caves_follows_the_seed(world_copy):
    def run():
        with World(world_copy, readonly=True) as w:
            c = w.get_chunk(1, 1)
            c.blocks[:100] = terrain._sid('minecraft:air')
            random.seed(7)
            terrain.fill_caves(c, 100)
            return c.blocks.copy()
    assert (run() == run()).all()


def test_regenerated_rock_has_modern_ores_and_bedrock(chunk):
    random.seed(3)
    top = 100
    terrain.fill_rock(chunk, top)
    terrain.scatter_ores(chunk, top)
    terrain.bedrock_floor(chunk)
    at = names_by_y(chunk, top)
    for ore in {o[0] for o in terrain.ORES}:
        ranges = [(lo, hi) for o, lo, hi, _, _ in terrain.ORES if o == ore]
        plain, deep = at.get('minecraft:%s_ore' % ore, set()), \
            at.get('minecraft:deepslate_%s_ore' % ore, set())
        assert all(any(lo <= y < hi for lo, hi in ranges) for y in plain | deep), ore
        assert all(y >= 0 for y in plain), ore
        assert all(y < terrain.DEEPSLATE_TOP for y in deep), ore
    # Every ore is there in the rock it belongs in
    for name in ('coal_ore', 'copper_ore', 'iron_ore', 'deepslate_iron_ore', 'deepslate_gold_ore',
                 'deepslate_redstone_ore', 'deepslate_lapis_ore', 'deepslate_diamond_ore'):
        assert at.get('minecraft:' + name), name
    assert min(at['minecraft:stone']) >= 0 and max(at['minecraft:deepslate']) < terrain.DEEPSLATE_TOP
    # Diamonds are most common at the bottom
    diamond = [o for o in terrain.ORES if o[0] == 'diamond'][0][1:]
    assert terrain.ore_chance(-64, *diamond) > terrain.ore_chance(-20, *diamond) > \
        terrain.ore_chance(10, *diamond) > terrain.ore_chance(16, *diamond) == 0
    # The bedrock floor: solid at the bottom, thinning out, none above it
    bedrock = (chunk.blocks == terrain.BEDROCK).sum(axis=(1, 2))
    assert bedrock[0] == 256 and 256 > bedrock[1] > bedrock[3] > bedrock[4] > 0
    assert bedrock[5:top - chunk.min_y].sum() == 0


# --- real terrain ---

def area_chunks(manifest, name):
    cx0, cz0, cx1, cz1 = manifest['areas'][name]['chunks']
    return [(cx, cz) for cx in range(cx0, cx1 + 1) for cz in range(cz0, cz1 + 1)]


@pytest.mark.server
def test_biomes_match_the_server(terrain_world):
    """The server's /locate found each biome at a point; mcworld reads the
    same biome there."""
    path, manifest = terrain_world
    with World(path, readonly=True) as w:
        for name, a in manifest['areas'].items():
            x, y, z = a['located']
            c = w.read_chunk(x >> 4, z >> 4)
            assert c.biome_at(x & 15, y, z & 15) == a['biome'], name
            # Biomes vary with height: over deep ocean the surface may be
            # plain ocean. MCDungeon goes by the tag there.
            surface = c.surface_biomes()[z & 15, x & 15]
            if name in ('ocean', 'river'):
                assert surface in game.BIOME_TAGS['minecraft:is_' + name], (name, surface)
            else:
                assert surface == a['biome'], name


def classify(world_path, chunks, config='default.cfg'):
    '''mcdungeon.cli.classifyChunk for each chunk: {chunk: (kind, biome, depth)}.'''
    code = '''
import json, sys
sys.argv = ['x']
import mcworld
from mcdungeon import cli
cli.load()
cli.cfg.Load(%r)
cli.world = mcworld.World(%r, readonly=True)
out = [cli.classifyChunk(c) for c in %r]
print('RESULT ' + json.dumps(out))
''' % (config, world_path, list(chunks))
    proc = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=ENV, capture_output=True,
                          text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    line = [l for l in proc.stdout.splitlines() if l.startswith('RESULT ')][0]
    return {(cx, cz): (kind, biome, depth) for cx, cz, kind, biome, depth in json.loads(line[7:])}


@pytest.mark.server
def test_oceans_and_rivers_are_avoided(terrain_world):
    """Chunks whose surface is all ocean or all river are classed O or R,
    so no dungeon goes there; ground chunks get their lowest ground as
    their depth."""
    path, manifest = terrain_world
    chunks = area_chunks(manifest, 'ocean') + area_chunks(manifest, 'river') + \
        area_chunks(manifest, 'plains')
    got = classify(path, chunks)
    oceans = game.BIOME_TAGS['minecraft:is_ocean']
    rivers = game.BIOME_TAGS['minecraft:is_river']
    kinds = collections.Counter(k for k, _, _ in got.values())
    assert kinds['O'] and kinds['R'] and kinds['G'], kinds
    with World(path, readonly=True) as w:
        for c, (kind, biome, depth) in got.items():
            ch = w.read_chunk(*c)
            surface = set(ch.surface_biomes().flat)
            if surface <= set(oceans):
                assert kind == 'O' and biome in oceans, (c, kind, biome)
            if surface <= set(rivers):
                assert kind == 'R' and biome in rivers, (c, kind, biome)
            if kind == 'G':
                # Lowest ground: at or below the lowest surface (trees and
                # grass are above the ground).
                assert ch.min_y < depth < int(ch.heightmap('WORLD_SURFACE').min()), (c, depth)


def test_chunks_with_player_blocks_are_skipped(world_copy):
    """A chunk holding one of default.cfg's structure blocks, in any
    state, is classed S; the same chunk without it is not."""
    blocks = ['minecraft:wall_torch[facing=east]',
              'minecraft:redstone_wall_torch[facing=south,lit=false]',
              'minecraft:lantern[hanging=true,waterlogged=false]']
    near = [(cx, cz) for cx in range(-4, 4) for cz in range(-4, 4)]
    before = classify(world_copy, near)
    ground = [c for c in near if before[c][0] == 'G']
    assert len(ground) > len(blocks), before
    edited, control = ground[:len(blocks)], ground[len(blocks)]
    with World(world_copy) as w:
        for (cx, cz), block in zip(edited, blocks):
            w.set_block(cx * 16 + 8, before[cx, cz][2] - 5, cz * 16 + 8, block)
        w.save()
    after = classify(world_copy, edited + [control])
    assert {c: after[c][0] for c in edited} == {c: 'S' for c in edited}
    assert after[control] == before[control]


def entrance_config(tmp_path, entrances):
    '''default.cfg with the entrances given as {section: entrance}; every
    other biome specific entrance list is dropped.'''
    with open(os.path.join(PACKAGE, 'configs', 'default.cfg')) as f:
        lines = f.read().split('\n')
    out, section = [], None
    for line in lines:
        if line.startswith('['):
            section = line[1:-1]
            if section.startswith('entrances.') and section not in entrances:
                section = 'dropped'
                continue
            out.append(line)
            if section in entrances:
                out.append('%s: 1' % entrances[section])
            continue
        if section == 'dropped' or (section in entrances and ':' in line):
            continue
        out.append(line)
    path = tmp_path / 'entrances.cfg'
    path.write_text('\n'.join(out))
    return str(path)


# Where each test dungeon goes: the corner of 4x4 chunks in a terrain area,
# picked by hand to sit on the area's biome (away from the beaches, rivers,
# oceans and forests at the areas' edges).
SPOTS = {
    'desert': (172, -158),
    'jungle': (-52, 25),
    'snowy': (58, 45),
    'plains': (-17, -16),
}


def corner(terrain_world, area):
    """The test dungeon's corner in a terrain area. Fails if the game no
    longer puts the area's biome there, so a new version that moves the
    biomes says so instead of failing a test in some other way."""
    path, manifest = terrain_world
    a = manifest['areas'][area]
    cx, cz = SPOTS[area]
    x0, z0, x1, z1 = a['chunks']
    assert x0 <= cx and cx + 3 <= x1 and z0 <= cz and cz + 3 <= z1, \
        'SPOTS[%r] is outside the %s area %s: pick a new spot' % (area, area, a['chunks'])
    found = collections.Counter()
    with World(path, readonly=True) as w:
        for x in range(cx, cx + 4):
            for z in range(cz, cz + 4):
                found.update(w.read_chunk(x, z).surface_biomes().flat)
    assert found.most_common(1)[0][0] == a['biome'], \
        'SPOTS[%r] is mostly %s, not %s: pick a new spot' % (area, found.most_common(3), a['biome'])
    return cx, cz


def new_blocks(world, original, corner, names):
    '''Blocks named ``names`` MCDungeon added in the 4x4 chunks at
    ``corner``: {name: count}.'''
    out = collections.Counter()
    with World(world, readonly=True) as new, World(original, readonly=True) as old:
        for cx in range(corner[0], corner[0] + 4):
            for cz in range(corner[1], corner[1] + 4):
                a, b = new.read_chunk(cx, cz).blocks, old.read_chunk(cx, cz).blocks
                diff = a != b
                for sid in numpy.unique(a[diff]):
                    n = state(int(sid)).name
                    if n in names:
                        out[n] += int(((a == sid) & diff).sum())
    return out


def add_dungeon(terrain_world, tmp_path, spot, levels, *args):
    path, _ = terrain_world
    world = str(tmp_path / spot)
    shutil.copytree(path, world)
    cx, cz = corner(terrain_world, spot)
    code, out = mcdungeon('add', world, '4', '4', str(levels), '--offset', str(cx * 16), '60',
                          str(cz * 16), '--force-bury', '--write', '-s', spot,
                          '--workers', '1', *args)
    assert code == 0, out[-3000:]
    assert 'Placed 1 dungeons!' in out, out[-3000:]
    return world, out


def misplaced_block_entities(world):
    """Block entities in the edited chunks that are not the kind their
    block has: [(pos, block, block entity id)]."""
    from mcworld.blocks import block_entity_type
    out = []
    with World(world, readonly=True) as w:
        for cx, cz in w.chunk_positions():
            c = w.read_chunk(cx, cz)
            if int(c.root.get('isLightOn', 1)) != 0:
                continue
            for be in c.block_entities():
                pos = (int(be['x']), int(be['y']), int(be['z']))
                block = w.get_block(*pos).name
                if block_entity_type(block) != str(be['id']):
                    out.append((pos, block, str(be['id'])))
    return out


def server_problems(world, work):
    '''Load every chunk MCDungeon edited in the server and save them again;
    returns the server's complaints.'''
    with World(world, readonly=True) as w:
        edited = [c for c in w.chunk_positions()
                  if int(w.read_chunk(*c).root.get('isLightOn', 1)) == 0]
    assert edited
    srv_dir = os.path.join(work, 'server')
    shutil.copytree(world, os.path.join(srv_dir, 'world'))
    with MinecraftServer(srv_dir, level_name='world') as srv:
        xs, zs = [c[0] for c in edited], [c[1] for c in edited]
        srv.command('forceload add %d %d %d %d' % (min(xs) * 16, min(zs) * 16,
                                                   max(xs) * 16 + 15, max(zs) * 16 + 15),
                    timeout=300)
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    with World(os.path.join(srv_dir, 'world'), readonly=True) as w:
        unsaved = [c for c in edited if int(w.read_chunk(*c).root.get('isLightOn', 1)) == 0]
    assert unsaved == []
    return srv.problems()


@pytest.mark.server
def test_entrances_follow_the_biome(terrain_world, tmp_path):
    config = entrance_config(tmp_path, {'entrances': 'SquareTowerEntrance',
                                        'entrances.desert': 'Oasis'})
    world, out = add_dungeon(terrain_world, tmp_path, 'desert', 2, '-c', config)
    assert 'Biome: minecraft:desert' in out
    name = [l for l in out.splitlines() if l.startswith('Dungeon name:')][0]
    assert 'Oasis' in name, name
    theme = [l for l in out.splitlines() if l.startswith('Theme:')][0].split()[1]
    assert theme in DESERT_THEMES
    assert server_problems(world, str(tmp_path)) == []

    _, out = add_dungeon(terrain_world, tmp_path, 'plains', 2, '-c', config)
    assert 'Biome: minecraft:plains' in out
    name = [l for l in out.splitlines() if l.startswith('Dungeon name:')][0]
    assert 'Oasis' not in name, name


@pytest.mark.server
def test_snow_and_vines_follow_the_biome(terrain_world, tmp_path):
    path, _ = terrain_world
    added = {}
    for spot in ('snowy', 'jungle', 'desert'):
        world, out = add_dungeon(terrain_world, tmp_path, spot, 2)
        added[spot] = new_blocks(world, path, corner(terrain_world, spot),
                                 ('minecraft:snow', 'minecraft:vine'))
    assert added['snowy']['minecraft:snow'] > 0
    assert added['jungle']['minecraft:snow'] == added['desert']['minecraft:snow'] == 0
    # Some ruins grow vines anywhere; the jungle adds many more
    assert added['jungle']['minecraft:vine'] > 5 * max(added['desert']['minecraft:vine'], 1)
    assert server_problems(os.path.join(str(tmp_path), 'snowy'), str(tmp_path / 's')) == []


@pytest.mark.server
def test_ruins_take_on_the_biome(terrain_world, tmp_path):
    """The square tower entrance is built of sandstone in the desert and of
    packed ice on snowy plains."""
    path, _ = terrain_world
    config = entrance_config(tmp_path, {'entrances': 'SquareTowerEntrance'})
    looks = ('minecraft:sandstone_stairs', 'minecraft:packed_ice', 'minecraft:stone_brick_stairs')
    added = {}
    for spot in ('desert', 'snowy', 'plains'):
        world, _ = add_dungeon(terrain_world, tmp_path, spot, 2, '-c', config)
        added[spot] = new_blocks(world, path, corner(terrain_world, spot), looks)
    # Rooms below use some of these anywhere; the tower uses them by the score
    assert added['desert']['minecraft:sandstone_stairs'] > 3 * added['plains']['minecraft:sandstone_stairs']
    assert added['plains']['minecraft:stone_brick_stairs'] > 10 * added['desert']['minecraft:stone_brick_stairs']
    assert added['snowy']['minecraft:packed_ice'] > 100
    assert not added['plains']['minecraft:packed_ice'] and not added['desert']['minecraft:packed_ice']


@pytest.fixture(scope='module')
def deep(terrain_world, tmp_path_factory):
    '''A 14 level dungeon with fill_caves in the plains: it reaches below
    y 0, into the deepslate.'''
    tmp = tmp_path_factory.mktemp('deep')
    with open(os.path.join(PACKAGE, 'configs', 'default.cfg')) as f:
        text = f.read().replace('\nfill_caves: false', '\nfill_caves: True')
    config = tmp / 'fill.cfg'
    config.write_text(text)
    world, out = add_dungeon(terrain_world, tmp, 'plains', 14, '-c', str(config))
    m = [l for l in out.splitlines() if l.startswith('Location set to:')][0]
    top = int(m.split('(')[1].split(',')[1])
    return tmp, world, top, out


def cave_space_below(world, original, at, top):
    '''For the dungeon's 4x4 chunks at corner ``at``: blocks below ``top``
    that are cave space now, and {name: count} of what used to be cave
    space there.'''
    left, became = 0, collections.Counter()
    with World(world, readonly=True) as new, World(original, readonly=True) as old:
        for cx in range(at[0], at[0] + 4):
            for cz in range(at[1], at[1] + 4):
                a, b = new.read_chunk(cx, cz), old.read_chunk(cx, cz)
                i = top - a.min_y
                na, nb = a.blocks[:i], b.blocks[:i]
                names = {int(s): state(int(s)).name for s in numpy.unique(numpy.concatenate(
                    [na.ravel(), nb.ravel()]))}
                space = [s for s, n in names.items() if n in CAVE_SPACE]
                left += int(numpy.isin(na, space).sum())
                was = numpy.isin(nb, space)
                ys = numpy.nonzero(was)[0] + a.min_y
                for y, s in zip(ys, na[was]):
                    became[(names[int(s)], 'deep' if y < 0 else 'mid' if y < 8 else 'high')] += 1
    return left, became


@pytest.mark.server
def test_deep_dungeon_fills_the_caves_under_it(terrain_world, deep):
    path, _ = terrain_world
    tmp, world, top, out = deep
    bottom = top - 14 * 6
    assert bottom < 0, 'the dungeon should reach into the deepslate'
    # Below the dungeon (and its subfloor) nothing is left of the caves...
    left, became = cave_space_below(world, path, corner(terrain_world, 'plains'), bottom - 6)
    assert left == 0
    # ...which were filled with stone above y 8 and deepslate below y 0
    assert sum(became.values()) > 1000
    kinds = {k for k, v in became.items()}
    assert ('minecraft:deepslate', 'deep') in kinds
    assert not [k for k in kinds if k[1] == 'deep' and k[0] != 'minecraft:deepslate']
    assert not [k for k in kinds if k[1] == 'high' and k[0] == 'minecraft:deepslate']
    assert server_problems(world, str(tmp)) == []


@pytest.mark.server
def test_regenerate_rebuilds_the_rock(terrain_world, deep, tmp_path):
    """regenerate builds a new dungeon over the old one and rebuilds the
    rock under it: bedrock at the bottom, then deepslate (all of it is
    below y 0) with deepslate ores. Block entities fit their blocks."""
    _, world, top, _ = deep
    regen = str(tmp_path / 'regen')
    shutil.copytree(world, regen)
    cx, cz = corner(terrain_world, 'plains')
    code, out = mcdungeon('regenerate', regen, '-d', str(cx * 16), str(cz * 16), '--workers', '1')
    assert code == 0, out[-3000:]
    below = top - 14 * 6 - 6          # under the dungeon and its subfloor
    assert below < 0
    changed = 0
    with World(regen, readonly=True) as w, World(world, readonly=True) as before:
        at = collections.defaultdict(set)
        for x in range(cx, cx + 4):
            for z in range(cz, cz + 4):
                c = w.read_chunk(x, z)
                assert (c.blocks[0] == terrain.BEDROCK).all()
                for name, ys in names_by_y(c, below).items():
                    at[name] |= ys
                i = below - c.min_y
                changed += int((c.blocks[:i] != before.read_chunk(x, z).blocks[:i]).sum())
    assert changed > 1000, 'the rock was not rebuilt'
    assert at['minecraft:deepslate'] and at['minecraft:deepslate_diamond_ore']
    assert at['minecraft:deepslate_redstone_ore'] and at['minecraft:deepslate_iron_ore']
    assert not at.get('minecraft:diamond_ore') and not at.get('minecraft:stone')
    assert misplaced_block_entities(regen) == []
    assert server_problems(regen, str(tmp_path)) == []


@pytest.mark.server
def test_trapped_chests_keep_their_loot(terrain_world, tmp_path):
    """Chest traps put a trapped chest over a dispenser. Its block entity
    must be a trapped chest's too, or the game drops it with the loot."""
    with open(os.path.join(PACKAGE, 'configs', 'default.cfg')) as f:
        text = f.read().replace('\nchest_traps: 3', '\nchest_traps: 100')
    config = tmp_path / 'traps.cfg'
    config.write_text(text)
    world, _ = add_dungeon(terrain_world, tmp_path, 'plains', 2, '-c', str(config))

    def trapped(path):
        out = {}
        with World(path, readonly=True) as w:
            for cx, cz in w.chunk_positions():
                for be in w.read_chunk(cx, cz).block_entities():
                    if str(be['id']) == 'minecraft:trapped_chest':
                        pos = (int(be['x']), int(be['y']), int(be['z']))
                        assert w.get_block(*pos).name == 'minecraft:trapped_chest'
                        out[pos] = len(be.get('Items', []))
        return out

    before = trapped(world)
    assert before and sum(before.values()) > 0
    assert server_problems(world, str(tmp_path)) == []
    assert trapped(os.path.join(str(tmp_path), 'server', 'world')) == before
