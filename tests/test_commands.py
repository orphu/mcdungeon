"""Command blocks: the commands MCDungeon's traps and exit portal run, in
Minecraft 26.3 syntax, and what they do when the game runs them."""

import configparser
import json
import os
import re
import shutil

import pytest

from conftest import FIXTURE, ROOT, mcdungeon
from mcserver import MinecraftServer
from mcworld import BlockState, World, game, nbt
from mcworld.blocks import _BLOCKS

import commands
import hall_traps
import materials
from utils import Vec

BENIGN = ('OFFLINE', 'online-mode', 'make no attempt', 'hackers', 'codename')
CONFIGS = sorted(
    [os.path.join('configs', f) for f in os.listdir(os.path.join(ROOT, 'configs'))
     if f.endswith('.cfg')] +
    [os.path.join('example_configs', f) for f in os.listdir(os.path.join(ROOT, 'example_configs'))
     if f.endswith('.cfg')])


# --- SNBT and command text ---

def test_snbt():
    N = nbt
    tag = N.Compound({
        'id': N.String('minecraft:arrow'), 'pickup': N.Byte(2), 's': N.Short(-3),
        'n': N.Int(5), 'age': N.Long(201), 'f': N.Float(1.5), 'd': N.Double(0.2),
        'Motion': N.List([N.Double(0), N.Double(-1)]), 'empty': N.List(subtype=N.Int),
        'portal': N.IntArray([1, -2, 3]), 'bytes': N.ByteArray([1, 2]),
        'longs': N.LongArray([7]), 'text': N.String('say "hi" \\ there'),
        'minecraft:potion_contents': N.Compound({'potion': N.String('minecraft:poison')}),
        'with space': N.Compound(),
    })
    assert nbt.to_snbt(tag) == (
        '{id:"minecraft:arrow",pickup:2b,s:-3s,n:5,age:201L,f:1.5f,d:0.2d,'
        'Motion:[0.0d,-1.0d],empty:[],portal:[I;1,-2,3],bytes:[B;1b,2b],longs:[L;7L],'
        'text:"say \\"hi\\" \\\\ there",'
        '"minecraft:potion_contents":{potion:"minecraft:poison"},"with space":{}}')
    with pytest.raises(TypeError):
        nbt.to_snbt(nbt.Compound({'plain': 5}))


def test_command_text():
    assert commands.rel((0, 1, -1)) == '~ ~1 ~-1'
    assert commands.rel(Vec(2, 0, 0)) == '~2 ~ ~'
    assert commands.rel((1.8, 3, 0)) == '~1.8 ~3 ~'
    assert (commands.fill((2, 1, -1), (9, 1, -1), materials.Stone)
            == 'fill ~2 ~1 ~-1 ~9 ~1 ~-1 minecraft:stone replace')
    assert (commands.fill((0, 0, 0), (1, 1, 1), 'iron_bars')
            == 'fill ~ ~ ~ ~1 ~1 ~1 minecraft:iron_bars replace')
    gateway = nbt.Compound({'ExactTeleport': nbt.Byte(1),
                            'exit_portal': nbt.IntArray([10, 70, -5])})
    assert (commands.fill((0, 1, -1), (0, 3, -2), materials.EndGateway, gateway)
            == 'fill ~ ~1 ~-1 ~ ~3 ~-2 minecraft:end_gateway'
               '{ExactTeleport:1b,exit_portal:[I;10,70,-5]} replace')
    assert (commands.summon('minecraft:arrow', (0, 3, 1.8), commands.motion(0, 0.2, 1), 'pickup:2b')
            == 'summon minecraft:arrow ~ ~3 ~1.8 {Motion:[0.0d,0.2d,1.0d],pickup:2b}')
    assert commands.summon('minecraft:bat', (0, 0, 0)) == 'summon minecraft:bat ~ ~ ~'
    assert (commands.playsound('minecraft:block.piston.extend', target='@p', volume=10)
            == 'playsound minecraft:block.piston.extend block @p ~ ~ ~ 10.0 1.0')


class _Hall:
    '''Just enough of a dungeon for a hall trap to render into.'''

    def __init__(self):
        self.blocks = {}
        self.tile_ents = []

    def setblock(self, pos, mat, props=None, hide=False):
        self.blocks[pos] = type('B', (), {'material': mat, 'props': props})()

    def addtileentity(self, tag):
        self.tile_ents.append(tag)


def _trap_commands():
    import cfg
    if not cfg.lookup_projectile_traps:
        # cfg.Load can only run once per process; other tests may have
        # loaded default.cfg already.
        cfg.Load('default.cfg')
    out = []
    for name in ('arrowtrap', 'explodingarrowtrap', 'lavatrap', 'portcullis'):
        for direction in (hall_traps.dirs.E, hall_traps.dirs.S):
            for size in (3, 4, 5, 7):
                hall = _Hall()
                trap = hall_traps.new(name, hall, Vec(0, 10, 0), size, 12, direction)
                if size < trap._min_width or size > trap._max_width:
                    continue
                trap.render()
                out += [(name, str(t['Command'])) for t in hall.tile_ents]
    return out


def test_trap_commands_use_modern_syntax():
    cmds = _trap_commands()
    kinds = {c.split()[0] for _, c in cmds}
    assert kinds == {'summon', 'fill', 'playsound'}
    for trap, cmd in cmds:
        assert not cmd.startswith('/'), cmd
        words = cmd.split()
        if words[0] == 'fill':
            # fill x y z x y z block replace -- no 1.12 data value
            assert len(words) == 9 and words[-1] == 'replace', cmd
            block = BlockState.parse(words[7].split('{')[0])
            assert block.name in _BLOCKS, cmd
        elif words[0] == 'summon':
            assert words[1] in game.ENTITY_TYPES, cmd
            assert 'direction:' not in cmd, cmd


@pytest.mark.parametrize('name', CONFIGS)
def test_projectile_ammo_is_valid(name):
    '''Every shipped config's projectile traps name a real projectile, and
    their data tags are balanced SNBT.'''
    p = configparser.RawConfigParser(strict=False)
    p.read(os.path.join(ROOT, name))
    if not p.has_section('projectile traps'):
        return
    for key, value in p.items('projectile traps'):
        entity, weight, data = (value.split(',', 2) + [''])[:3]
        assert 'minecraft:' + entity.strip() in game.ENTITY_TYPES, (name, key)
        assert int(weight) >= 0
        assert data.count('{') == data.count('}') and data.count('[') == data.count(']')
        assert 'Count:' not in data and 'tag:' not in data, (name, key)


def test_unknown_projectiles_are_reported(tmp_path):
    with open(os.path.join(ROOT, 'configs', 'default.cfg')) as f:
        text = f.read()
    text = text.replace('[projectile traps]\n',
                        '[projectile traps]\nRock: boulder,5,\nBroken: arrow\n', 1)
    cfg_path = tmp_path / 'bad.cfg'
    cfg_path.write_text(text)
    import subprocess
    import sys
    out = subprocess.run(
        [sys.executable, '-c', 'import cfg; cfg.Load(%r); '
         'print(sorted(cfg.lookup_projectile_traps))' % str(cfg_path)],
        cwd=ROOT, capture_output=True, text=True).stdout
    assert "Unknown entity 'minecraft:boulder' for projectile trap 'rock'" in out
    assert "Projectile trap 'broken' is not" in out
    loaded = out.strip().splitlines()[-1]
    assert "'rock'" not in loaded and "'broken'" not in loaded and "'arrow'" in loaded


# --- In the game ---

def _config(tmp_path, sections):
    '''default.cfg with the given sections' contents replaced.'''
    with open(os.path.join(ROOT, 'configs', 'default.cfg')) as f:
        lines = f.read().split('\n')
    out, section = [], None
    for line in lines:
        if line.startswith('['):
            section = line[1:-1]
            out.append(line)
            if section in sections:
                out += ['%s: %s' % kv for kv in sections[section].items()]
            continue
        if section in sections and ':' in line and not line.startswith('#'):
            continue
        out.append(line)
    path = tmp_path / 'commands.cfg'
    path.write_text('\n'.join(out))
    return str(path)


def _command_blocks(world):
    out = {}
    with World(world, readonly=True) as w:
        for cx, cz in w.chunk_positions():
            for be in w.read_chunk(cx, cz).block_entities():
                if str(be['id']) == 'minecraft:command_block':
                    out[(int(be['x']), int(be['y']), int(be['z']))] = be
    return out


def _end_gateways(world):
    out = {}
    with World(world, readonly=True) as w:
        for cx, cz in w.chunk_positions():
            for be in w.read_chunk(cx, cz).block_entities():
                if str(be['id']) == 'minecraft:end_gateway':
                    out[(int(be['x']), int(be['y']), int(be['z']))] = be
    return out


def _fill_already_done(world, pos, cmd):
    '''True if every block in ``world`` in the area a command block's fill
    command covers is already the block it fills with.'''
    m = re.match(r'fill ((?:~-?\d* ?){6})(minecraft:[a-z_]+)', cmd)
    assert m, cmd
    offsets = [int(c[1:] or 0) for c in m.group(1).split()]
    lo = [pos[i] + min(offsets[i], offsets[i + 3]) for i in range(3)]
    hi = [pos[i] + max(offsets[i], offsets[i + 3]) for i in range(3)]
    with World(world, readonly=True) as w:
        return all(w.get_block(x, y, z).name == m.group(2)
                   for x in range(lo[0], hi[0] + 1)
                   for y in range(lo[1], hi[1] + 1)
                   for z in range(lo[2], hi[2] + 1))


def _output_key(be):
    '''The translation key of a command block's last output (the output
    is "[time] " followed by the message).'''
    def find(t):
        if isinstance(t, dict):
            if 'translate' in t:
                return str(t['translate'])
            for part in t.get('extra', []):
                key = find(part)
                if key:
                    return key
        return None
    out = be.get('LastOutput')
    if isinstance(out, str):
        out = json.loads(out)
    return find(out)


def _wait_ticks(srv, ticks):
    import time

    def now():
        return int(srv.command('time query gametime', expect=r'time is (\d+)').group(1))
    end = now() + ticks
    while now() < end:
        time.sleep(0.2)


@pytest.fixture(scope='module')
def triggered(tmp_path_factory):
    '''A dungeon full of hall traps whose command blocks have all been run
    by the server once.'''
    work = tmp_path_factory.mktemp('commands')
    world = str(work / 'world')
    shutil.copytree(FIXTURE, world)
    config = _config(work, {'hall traps': {'ArrowTrap': 10, 'ExplodingArrowTrap': 10,
                                           'LavaTrap': 10, 'Portcullis': 10}})
    code, out = mcdungeon('add', world, '4', '4', '2', '-c', config, '--write',
                          '-s', 'commands', '--workers', '1')
    assert code == 0, out[-3000:]
    assert 'Placed 1 dungeons!' in out
    before = _command_blocks(world)
    srv_dir = str(work / 'server')
    shutil.copytree(world, os.path.join(srv_dir, 'world'))
    xs = [p[0] for p in before]
    zs = [p[2] for p in before]
    with MinecraftServer(srv_dir, level_name='world',
                         properties={'enable-command-block': 'true'}) as srv:
        srv.command('forceload add %d %d %d %d' % (min(xs), min(zs), max(xs), max(zs)),
                    timeout=300)
        for x, y, z in before:
            srv.command('data merge block %d %d %d {auto:1b}' % (x, y, z),
                        expect=r'Modified block data|Nothing changed')
        # Let a second of game time pass, so each runs.
        _wait_ticks(srv, 20)
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    problems = [p for p in srv.problems() if not any(b in p for b in BENIGN)]
    return world, os.path.join(srv_dir, 'world'), before, problems, out


@pytest.mark.server
def test_trap_commands_run(triggered):
    written, saved, before, problems, _ = triggered
    assert problems == []
    after = _command_blocks(saved)
    assert set(after) == set(before)
    kinds = {}
    for pos, be in after.items():
        cmd = str(be['Command'])
        key = _output_key(be)
        kinds.setdefault(cmd.split()[0], []).append(key)
        if cmd.startswith('playsound'):
            # No player to hear it
            assert key in ('commands.playsound.success.single',
                           'argument.entity.notfound.player'), (pos, cmd, key)
        elif key == 'commands.fill.failed':
            # A fill that changes nothing: fine if its area already held
            # the block, like closing a gate that is already closed. (All
            # the command blocks run at once, so the open command may have
            # emptied it since; look at the dungeon as it was written.)
            assert _fill_already_done(written, pos, cmd), (pos, cmd)
        else:
            assert int(be['SuccessCount']) > 0, (pos, cmd, be.get('LastOutput'))
    assert {'fill', 'summon', 'playsound'} <= set(kinds)


@pytest.mark.server
def test_exit_portal_leads_out(triggered):
    world, saved, before, _, out = triggered
    portal = [be for be in before.values() if 'end_gateway' in str(be['Command'])]
    assert len(portal) == 1
    gateways = _end_gateways(saved)
    assert len(gateways) == 6          # a 2 x 3 portal
    with World(world, readonly=True) as w:
        lib = None
        import utils
        for cx, cz in w.chunk_positions():
            for be in w.read_chunk(cx, cz).block_entities():
                if be.get('CustomName') == 'MCDungeon Data Library':
                    lib = utils.decodeDungeonInfo(be)
    exit_ = lib['portal_exit']
    expect = [lib['position'].x + exit_.x, lib['position'].y - exit_.y,
              lib['position'].z + exit_.z]
    for be in gateways.values():
        assert list(be['exit_portal']) == expect
        assert int(be['ExactTeleport']) == 1


def _projectiles():
    out = []
    for name in CONFIGS:
        p = configparser.RawConfigParser(strict=False)
        p.read(os.path.join(ROOT, name))
        if p.has_section('projectile traps'):
            for key, value in p.items('projectile traps'):
                entity, _, data = (value.split(',', 2) + [''])[:3]
                out.append(('minecraft:' + entity.strip(), data.strip()))
    return sorted(set(out))


@pytest.mark.server
def test_projectile_ammo_summons(tmp_path):
    '''Every projectile the shipped configs fire can be summoned as the
    traps summon it, and a thrown potion keeps its potion.'''
    shutil.copytree(FIXTURE, str(tmp_path / 'world'))
    with MinecraftServer(str(tmp_path), level_name='world') as srv:
        for i, (entity, data) in enumerate(_projectiles()):
            cmd = commands.summon(entity, (0, 0, 0), commands.motion(0, 0, 0),
                                  'NoGravity:1b,Tags:["t%d"],%s' % (i, data))
            srv.command('execute positioned 8 120 8 run ' + cmd, expect=r'Summoned new')
            if 'potion_contents' in data:
                potion = data.split('potion:"')[1].split('"')[0]
                m = srv.command('data get entity @e[tag=t%d,limit=1] Item' % i,
                                expect=r'has the following entity data: (.*)')
                assert potion in m.group(1), m.group(1)
    assert [p for p in srv.problems() if not any(b in p for b in BENIGN)] == []
