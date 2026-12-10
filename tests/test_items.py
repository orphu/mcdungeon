"""Items, loot and the item format MCDungeon writes.

The golden test compares MCDungeon's items with the game's own: a Minecraft
1.12 world holding every item MCDungeon 1.12 built from items.txt,
magic_items.txt, potions.txt, dye_colors.txt and the files in items/ was upgraded
by the 26.3 server and re-saved by it. tests/fixtures/legacy_items_26.3.nbt
holds what the game wrote.
"""

import copy
import json
import os
import random

import pytest

from conftest import PACKAGE, ROOT

os.chdir(ROOT)   # as when run from a clone

from mcdungeon import cfg  # noqa: E402
cfg.Load('default.cfg')
from mcdungeon import items  # noqa: E402
from mcdungeon import loottable  # noqa: E402
from mcdungeon import inventory  # noqa: E402
from mcdungeon import mctags  # noqa: E402
from mcdungeon import snbtfiles  # noqa: E402
from mcworld import game, nbt  # noqa: E402

GOLDEN = os.path.join(ROOT, 'tests', 'fixtures', 'legacy_items_26.3.nbt')

# Items whose contents are random, so cannot match a fixed copy.
RANDOM_FLAGS = ('DYED', 'FORTUNE', 'CRAFTING_RECIPE', 'WRITTEN', 'PAINT')

# 1.12 items the game upgrades to a different item than the name says
# (1.12 kept these apart only by data value or block state, which the
# upgrade loses for items). MCDungeon uses the item the name describes.
ID_CORRECTIONS = {
    'red bed': ('minecraft:red_bed', 'minecraft:white_bed'),
    # MCDungeon 1.12's items.txt had Book as paper.
    'book': ('minecraft:book', 'minecraft:paper'),
    'bricks': ('minecraft:bricks', 'minecraft:brick'),
    'large fern': ('minecraft:large_fern', 'minecraft:tall_grass'),
    'tall grass': ('minecraft:tall_grass', 'minecraft:large_fern'),
    'purple shulker box': ('minecraft:purple_shulker_box', 'minecraft:shulker_box'),
}
for _wood in ('acacia', 'birch', 'dark oak', 'jungle', 'spruce'):
    ID_CORRECTIONS['top %s slab' % _wood] = (
        'minecraft:%s_slab' % _wood.replace(' ', '_'), 'minecraft:oak_slab')
for _stone in ('brick', 'cobblestone', 'nether brick', 'quartz', 'sandstone', 'stone brick'):
    ID_CORRECTIONS['top %s slab' % _stone] = (
        'minecraft:%s_slab' % _stone.replace(' ', '_'), 'minecraft:smooth_stone_slab')


@pytest.fixture(scope='module')
def inv():
    i = inventory.new(None)
    i.SetDungeonFlag({'base': 'red', 'patterns': [('yellow', 'skull'), ('white', 'border'),
                                                  ('blue', 'stripe_top')]})
    return i


@pytest.fixture(scope='module')
def golden():
    return nbt.load(GOLDEN)


def _norm(t):
    '''Compare text components and potion effects as the game means them.'''
    if isinstance(t, nbt.Compound):
        if set(t.keys()) == {'text'}:
            return str(t['text'])
        out = {k: _norm(v) for k, v in t.items()}
        if 'duration' in out and 'id' in out:      # a potion effect
            out.setdefault('amplifier', nbt.Byte(0))
            out.pop('show_icon', None)   # 1.12 had no icon flag
        return out
    if isinstance(t, nbt.List):
        return [_norm(x) for x in t]
    if hasattr(t, 'tolist'):
        return t.tolist()
    return t


def _trim_hidden(item):
    '''1.12's HideFlags hid whole kinds of tooltip line, which the upgrade
    turns into hiding components the item may not have. MCDungeon only
    lists components the item has; compare just those.'''
    comps = item.get('components', {})
    hidden = comps.get('minecraft:tooltip_display', {}).get('hidden_components')
    if hidden is not None:
        hidden[:] = [h for h in hidden if h in comps]
    return item


def _game_side(name, want):
    want = _trim_hidden(_norm(want))
    comps = want.get('components', {})
    if want['id'].endswith('_spawn_egg'):
        # The upgrade leaves the 1.12 EntityTag behind; the egg's item
        # already says which mob it spawns.
        comps.pop('minecraft:entity_data', None)
    if want['id'].endswith('_banner'):
        # The banner's colour is the item itself.
        comps.pop('minecraft:base_color', None)
    if not comps:
        want.pop('components', None)
    if name in ID_CORRECTIONS:
        assert want['id'] == ID_CORRECTIONS[name][1]
        want['id'] = ID_CORRECTIONS[name][0]
    return want


def _ours(inv, it, count):
    got = _trim_hidden(_norm(inv.buildItemTag(loottable.Loot.of(it, count))))
    if it.name.startswith('magic_'):
        # The 1.12 builder this fixture came from never applied magic item
        # enchantments; check them separately.
        comps = got.get('components', {})
        key = 'minecraft:stored_enchantments' if it.flag == 'ENCH_BOOK' else 'minecraft:enchantments'
        assert comps.pop(key) == {e: lvl for e, lvl in it.ench}, it.name
        if not comps:
            got.pop('components', None)
    return got


# Items whose book commands were rewritten for 26.3 after the upgrade (the
# game upgrades a book's text but not the commands in it). They are compared
# without those commands; test_item_file_commands_run checks the commands.
REWRITTEN_COMMANDS = {'file_spellbook_fireball'}


def _without_commands(tag):
    tag = copy.deepcopy(tag)

    def blank(t):
        if isinstance(t, dict):
            if 'click_event' in t and 'command' in t['click_event']:
                t['click_event']['command'] = nbt.String('')
            for v in t.values():
                blank(v)
        elif isinstance(t, list):
            for v in t:
                blank(v)
    blank(tag)
    return tag


def test_items_match_the_game(inv, golden):
    checked = 0
    plain = 0
    mismatched = []
    for key, want in golden['items'].items():
        if not key.startswith('item:'):
            continue
        name = key[len('item:'):]
        # A special item by its name; any other 1.12 name was a plain game
        # item, now named by its id.
        it = items._items.get(name)
        if it is None:
            it = items.byName(ID_CORRECTIONS.get(name, (str(want['id']),))[0])
            plain += 1
        if it.flag in RANDOM_FLAGS:
            continue
        a = _ours(inv, it, int(want['count']))
        b = _game_side(name, want)
        if name in REWRITTEN_COMMANDS:
            assert list(_click_commands(a)) != list(_click_commands(b)), name
            a, b = _without_commands(a), _without_commands(b)
        if a != b:
            mismatched.append((name, a, b))
        checked += 1
    assert checked > 1000 and plain > 600
    assert mismatched == []


def test_items_txt_holds_only_special_items():
    with open(os.path.join(PACKAGE, 'tables', 'items.txt')) as f:
        entries = [[p.strip() for p in line.split(',')] for line in f
                   if line.strip() and not line.startswith('#')]
    assert len(entries) == 17
    for name, item_id, flag in entries:
        assert flag and ':' not in name, name
        it = items.byName(name)
        assert (it.id, it.flag, it.maxstack) == (item_id, flag, game.max_stack(item_id)), name


def test_game_items_by_id():
    book = items.byName('minecraft:book')
    assert (book.id, book.maxstack, book.flag) == ('minecraft:book', 64, '')
    assert items.byName(' Minecraft:Ender_Pearl ').maxstack == 16
    assert items.byName('minecraft:book') is book
    # English names and unknown ids are not items.
    assert items.byName('book') is None
    assert items.byName('minecraft:no_such_item') is None


def test_magic_item_lines():
    m = items._MAGIC.match('Parachute:minecraft:feather,minecraft:feather_falling-5,'
                           'unbreaking-2:\\s4Warning!:Not responsible: for falling.')
    assert m.group('name', 'base', 'ench') == (
        'Parachute', 'minecraft:feather', 'minecraft:feather_falling-5,unbreaking-2')
    assert m.group('lore') == '\\s4Warning!:Not responsible: for falling.'
    m = items._MAGIC.match('Smitten:random leather cap,smite-10')
    assert m.group('base', 'ench', 'lore') == ('random leather cap', 'smite-10', None)
    assert items._MAGIC.match('No enchantments:minecraft:stick') is None


def _named_items():
    '''(where, item name) for every loot item the shipped configs, shops,
    magic items and code name.'''
    import configparser
    import glob
    import re
    for path in sorted(glob.glob(os.path.join(PACKAGE, 'configs', '*.cfg'))):
        parser = cfg._Parser(strict=False, interpolation=None)
        parser.read(path)
        for section in parser.sections():
            if section.startswith('tier') or section == 'chest_traps':
                for key in parser.options(section):
                    for name in key.split(','):
                        yield path, name.strip()
    for path in sorted(glob.glob(os.path.join(PACKAGE, 'tables', 'shops', '*.cfg'))):
        parser = configparser.RawConfigParser(strict=False)
        parser.read(path)
        for section in parser.sections():
            for key in ('free_sample', 'input', 'input2', 'output'):
                if parser.has_option(section, key):
                    for name in parser.get(section, key).split(',')[0].split('/'):
                        yield path, name.strip()
    with open(os.path.join(PACKAGE, 'tables', 'magic_items.txt')) as f:
        for line in f:
            if line.strip() and not line.startswith('#'):
                yield 'magic_items.txt', items._MAGIC.match(line.strip()).group('base')
    for path in sorted(glob.glob(os.path.join(PACKAGE, '*.py'))):
        with open(path) as f:
            text = f.read()
        for name in re.findall(r"""(?:byName|buildFrameItemTag)\((['"])((?:\\.|(?!\1).)*)\1""",
                               text):
            yield path, name[1].replace("\\'", "'")


def test_every_named_item_exists():
    named = list(_named_items())
    assert len(named) > 1000
    missing = sorted({(os.path.basename(w), n) for w, n in named
                      if n and items.byName(n.lower()) is None})
    assert missing == []


def test_random_items_have_the_right_shape(inv, monkeypatch):
    random.seed(1)
    cookie = inv.buildItemTag(loottable.Loot.of(items.byName('fortune cookie')))
    assert 'minecraft:lore' in cookie['components']
    dyed = inv.buildItemTag(loottable.Loot.of(items.byName('blue leather cap')))
    assert isinstance(dyed['components']['minecraft:dyed_color'], nbt.Int)
    book = inv.buildItemTag(loottable.Loot.of(items.byName('written book')))
    assert str(book['id']) == 'minecraft:written_book'
    content = book['components']['minecraft:written_book_content']
    assert len(content['pages']) > 0 and 'raw' in content['pages'][0]
    recipe = inv.buildItemTag(loottable.Loot.of(items.byName('knowledge book')))
    assert str(recipe['components']['minecraft:recipes'][0]) in game.CRAFTING_RECIPES
    for tag in (cookie, dyed, book, recipe):
        nbt.write(tag)
    # With no books to copy, a book and quill instead.
    monkeypatch.setattr(inv, 'booklist', [])
    blank = inv.buildItemTag(loottable.Loot.of(items.byName('written book')))
    assert str(blank['id']) == 'minecraft:writable_book'


def test_every_item_id_is_known():
    for name, it in items._items.items():
        assert it.id in game.ITEMS, (name, it.id)


DATA_DIRS = (os.path.join('src', 'mcdungeon', 'tables', 'items'),
             os.path.join('src', 'mcdungeon', 'tables', 'spawners'),
             os.path.join('example_configs', 'sample_themed', 'items'),
             os.path.join('example_configs', 'sample_themed', 'spawners'))


def _data_files():
    for d in DATA_DIRS:
        for fn in sorted(os.listdir(os.path.join(ROOT, d))):
            if fn != 'README.txt':
                yield d, fn


def test_data_files_are_valid():
    """Every item and spawner file is SNBT, and names items and entities
    the game knows, in the current format."""
    files = list(_data_files())
    assert len(files) > 80
    for d, fn in files:
        assert fn.endswith('.snbt'), fn
        tag = snbtfiles.tagsfromfile(os.path.join(ROOT, d, fn))
        nbt.write(tag)
        if d.endswith('items'):
            assert str(tag['id']) in game.ITEMS, fn
            assert 'tag' not in tag and 'Damage' not in tag, fn
        else:
            assert 'SpawnData' in tag or 'SpawnPotentials' in tag, fn
            ents = []
            if 'SpawnData' in tag:
                ents.append(tag['SpawnData']['entity'])
            ents += [p['data']['entity'] for p in tag.get('SpawnPotentials', [])]
            for ent in ents:
                assert str(ent['id']) in game.ENTITY_TYPES, fn


def test_tagsfromfile_returns_a_fresh_copy():
    path = os.path.join(PACKAGE, 'tables', 'items', 'head_notch.snbt')
    a = snbtfiles.tagsfromfile(path)
    a['count'] = nbt.Int(9)
    b = snbtfiles.tagsfromfile(path)
    assert 'count' not in b


def test_snbt_files_are_laid_out_as_mcdungeon_writes_them(tmp_path):
    '''Each file is what save_snbt writes for its tags, so files stay
    consistent and a rewrite changes nothing.'''
    for d, fn in _data_files():
        path = os.path.join(ROOT, d, fn)
        out = str(tmp_path / fn)
        nbt.save_snbt(nbt.load_snbt(path), out)
        with open(path) as a, open(out) as b:
            assert a.read() == b.read(), path


def test_tagsfromfile_names_the_file_on_errors(tmp_path):
    bad = tmp_path / 'bad.snbt'
    bad.write_text('{id: "minecraft:diamond",\n components: {]}')
    with pytest.raises(nbt.NBTError, match=r'bad.snbt: SNBT line 2, column 15'):
        snbtfiles.tagsfromfile(str(bad))
    notcompound = tmp_path / 'list.snbt'
    notcompound.write_text('[1, 2]')
    with pytest.raises(nbt.NBTError, match='expected a compound'):
        snbtfiles.tagsfromfile(str(notcompound))


# --- the data files' formats ---

def test_parse_enchantments():
    assert items.parse_enchantments('sharpness-5, minecraft:smite-2') == [
        ('minecraft:sharpness', 5), ('minecraft:smite', 2)]
    with pytest.raises(game.UnknownName):
        items.parse_enchantments('sharpnes-5')


def test_parse_potion():
    assert items.parse_potion(['strong_healing']) == 'minecraft:strong_healing'
    assert items.parse_potion(['regeneration-0-900', 'haste-2-1800']) == [
        ('minecraft:regeneration', 0, 900), ('minecraft:haste', 2, 1800)]
    with pytest.raises(game.UnknownName):
        items.parse_potion(['speedy-0-10'])


def test_potion_variants():
    for prefix, base in (('', 'minecraft:potion'), ('splash ', 'minecraft:splash_potion'),
                         ('lingering ', 'minecraft:lingering_potion')):
        it = items.byName(prefix + 'bottle of absinthe')
        assert it.id == base and it.p_effect
    arrow = items.byName('bottle of absinthe arrow')
    assert arrow.id == 'minecraft:tipped_arrow' and arrow.maxstack == 64


def test_magic_items_have_their_enchantments():
    magic = [it for name, it in items._items.items() if name.startswith('magic_')]
    assert len(magic) > 20
    for it in magic:
        assert it.ench, it.name
        for ench, lvl in it.ench:
            assert ench in game.ENCHANTMENTS and lvl > 0


def test_shops_use_professions():
    from mcdungeon import shop
    shop.Load(cfg.dir_shops)
    assert shop._shops
    for s in shop._shops:
        assert s.profession in game.VILLAGER_PROFESSIONS, s.name


# --- enchanting ---

@pytest.mark.parametrize('system', ['table', 'table+book', 'extended', 'zistonian', 'anything'])
def test_enchanting(system, monkeypatch):
    monkeypatch.setattr(cfg, 'enchant_system', system)
    random.seed(system)
    sword = items.byName('minecraft:diamond_sword')
    stick = items.byName('minecraft:stick')
    seen = set()
    for level in (1, 10, 30, 50):
        for _ in range(60):
            got = dict(loottable.enchant(sword, level))
            seen.update(got)
            for ench, lvl in got.items():
                info = game.ENCHANTMENTS[ench]
                assert 1 <= lvl <= info['max_level']
                assert loottable.applies(ench, sword.id, system)
                # No two enchantments that exclude each other
                assert not set(info.get('exclusive', ())) & (set(got) - {ench})
    assert 'minecraft:sharpness' in seen
    stick_enchants = set()
    for _ in range(200):
        stick_enchants.update(dict(loottable.enchant(stick, 30)))
    if system in ('zistonian', 'anything'):
        assert stick_enchants
    else:
        assert not stick_enchants


def test_table_offers_no_treasure(monkeypatch):
    monkeypatch.setattr(cfg, 'enchant_system', 'table')
    assert not loottable.applies('minecraft:mending', 'minecraft:diamond_pickaxe')
    monkeypatch.setattr(cfg, 'enchant_system', 'table+book')
    assert loottable.applies('minecraft:mending', 'minecraft:diamond_pickaxe')


# --- builders ---

def test_text_components():
    assert mctags.text('hi') == nbt.String('hi')
    t = mctags.text({'text': 'a', 'bold': True, 'extra': [{'text': 'b'}, 'c']})
    nbt.write(nbt.Compound({'t': t}))
    assert t['bold'] == nbt.Byte(1)
    # Plain strings in extra become text components too.
    assert t['extra'] == nbt.List([nbt.Compound({'text': nbt.String('b')}),
                                   nbt.Compound({'text': nbt.String('c')})])


def test_sign():
    s = mctags.sign((1, 2, 3), ['one', 'two'])
    assert str(s['id']) == 'minecraft:sign'
    msgs = s['front_text']['messages']
    assert len(msgs) == 4 and msgs[0] == 'one' and msgs[3] == ''
    nbt.write(s)


def test_spawner():
    sp = mctags.spawner((0, 0, 0), mctags.Compound({'id': mctags.String('minecraft:skeleton')}))
    assert str(sp['SpawnData']['entity']['id']) == 'minecraft:skeleton'
    nbt.write(sp)


def test_entities_need_game_ids():
    from mcdungeon import utils
    assert str(utils.get_entity_mob_tags('evoker')['id']) == 'minecraft:evoker'
    for old in ('evocation_illager', 'zombie_pigman', 'xp_orb'):
        with pytest.raises(game.UnknownName):
            utils.get_entity_base_tags(old)


def test_villager_professions_are_ids():
    from mcdungeon import utils
    v = utils.get_entity_mob_tags('villager', Profession='cleric')
    assert str(v['VillagerData']['profession']) == 'minecraft:cleric'
    assert str(utils.get_entity_mob_tags('villager')['VillagerData']['profession']) == 'minecraft:farmer'
    with pytest.raises(game.UnknownName):
        utils.get_entity_mob_tags('villager', Profession='2')


def test_banner_patterns():
    p = mctags.banner_patterns([('red', 'triangles_bottom'), ('white', 'minecraft:skull')])
    assert [str(x['pattern']) for x in p] == ['minecraft:triangles_bottom', 'minecraft:skull']
    assert [str(x['color']) for x in p] == ['red', 'white']
    with pytest.raises(game.UnknownName):
        mctags.banner_patterns([('red', 'bts')])
    with pytest.raises(ValueError):
        mctags.banner_patterns([(1, 'skull')])


def test_flags_use_colour_names_and_pattern_ids():
    from mcdungeon import flaggenerator
    random.seed(3)
    for _ in range(200):
        f = flaggenerator.generateflag()
        assert f['base'] in mctags.DYE_COLOURS
        mctags.banner_patterns(f['patterns'])


def test_written_book():
    b = mctags.written_book('A title that is far longer than thirty-two', 'me', ['p1', {'text': 'p2'}])
    assert len(str(b['title']['raw'])) == 32
    assert b['pages'][0]['raw'] == 'p1'
    nbt.write(b)


# --- the data library ---

class _Entrance:
    height = 5


class _Dungeon:
    def __init__(self):
        from mcdungeon.utils import Vec
        self.dinfo = {'dungeon_name': 'Pytest Keep', 'full_name': 'The Pytest Keep',
                      'portal_exit': Vec(1, 2, 3), 'nested': {'vec': [1, 2, 3]}}
        self.position = Vec(100, 64, -200)
        self.entrance_pos = Vec(4, 0, 4)
        self.entrance = _Entrance()
        self.xsize, self.zsize, self.levels = 4, 5, 3


def test_data_library_round_trip():
    from mcdungeon import utils
    from mcdungeon.utils import Vec
    d = _Dungeon()
    lib = utils.encodeDungeonInfo(d, '0.99')
    for k, v in (('x', 100), ('y', 64), ('z', -200)):
        lib[k] = nbt.Int(v)
    lib = nbt.read(nbt.write(lib))[1]     # through real NBT
    info = utils.decodeDungeonInfo(lib)
    assert info['position'] == Vec(100, 64, -200)
    assert info['portal_exit'] == Vec(1, 2, 3)
    assert info['entrance_pos'] == Vec(4, 0, 4)
    # A dict that only looks like a stored vector stays a dict
    assert info['nested'] == {'vec': [1, 2, 3]}
    assert info['dungeon_name'] == 'Pytest Keep' and info['levels'] == 3
    # The library is locked
    assert 'lock' in lib


def test_data_library_is_not_pickle():
    from mcdungeon import utils
    lib = utils.encodeDungeonInfo(_Dungeon(), '0.99')
    for book in lib['Items']:
        data = book['components']['minecraft:custom_data']
        for v in data.values():
            assert isinstance(v, nbt.String)
            assert isinstance(json.loads(str(v)), dict)


def test_decode_rejects_other_chests():
    from mcdungeon import utils
    with pytest.raises(SystemExit):
        utils.decodeDungeonInfo(nbt.Compound({'CustomName': nbt.String('Chest')}))


def test_frame_item(inv):
    tag = inv.buildFrameItemTag('minecraft:diamond_sword', ench=[('minecraft:sharpness', 2)], customname='Pointy')
    assert tag['components']['minecraft:enchantments'] == {'minecraft:sharpness': 2}
    assert tag['components']['minecraft:custom_name'] == 'Pointy'
    assert 'Slot' not in tag


def test_dungeon_flag_items(inv):
    banner = inv.buildItemTag(loottable.Loot.of(items.byName('dungeon banner')))
    assert str(banner['id']) == 'minecraft:red_banner'
    shield = inv.buildItemTag(loottable.Loot.of(items.byName('dungeon shield')))
    assert shield['components']['minecraft:base_color'] == 'red'
    assert len(shield['components']['minecraft:banner_patterns']) == 3


def test_configs_name_only_known_mobs(capsys):
    import configparser
    import glob
    paths = glob.glob(os.path.join(PACKAGE, 'configs', '*.cfg'))
    paths += glob.glob(os.path.join(ROOT, 'example_configs', '*.cfg'))
    themed = os.path.join(ROOT, 'example_configs', 'sample_themed', 'spawners')
    saved = dict(cfg.custom_spawners)
    try:
        for fn in os.listdir(themed):
            stem, ext = os.path.splitext(fn)
            if ext == snbtfiles.EXTENSION:
                cfg.custom_spawners.setdefault(stem.lower(), os.path.join(themed, fn))
        checked = 0
        for path in paths:
            p = configparser.ConfigParser(strict=False)
            p.read(path)
            for sec in p.sections():
                if sec.startswith('mobs') or sec == 'landmark_mobs':
                    for name, _ in p.items(sec):
                        assert cfg._known_mob(name, sec), (path, sec, name)
                        checked += 1
        assert checked > 50
    finally:
        cfg.custom_spawners.clear()
        cfg.custom_spawners.update(saved)


def test_unknown_mobs_are_reported(capsys):
    assert not cfg._known_mob('zombie_pumpkin', 'landmark_mobs')
    assert 'did you mean file_zombie_pumpkin' in capsys.readouterr().out
    assert cfg._known_mob('file_Zombie_Pumpkin', 'landmark_mobs')
    assert cfg._known_mob('evoker', 'mobs.0')
    assert not cfg._known_mob('evocation_illager', 'mobs.0')


# --- commands in item files ---

def _click_commands(tag):
    if isinstance(tag, dict):
        if 'click_event' in tag and str(tag['click_event'].get('action')) == 'run_command':
            yield str(tag['click_event']['command'])
        for v in tag.values():
            yield from _click_commands(v)
    elif isinstance(tag, list):
        for v in tag:
            yield from _click_commands(v)


@pytest.mark.server
def test_item_file_commands_run(tmp_path):
    '''Every command a book's text runs when clicked is valid in the
    game, and the spellbook's fireballs keep their power and motion.
    (Commands aimed at a player, like give @p, are only parsed: the test
    server has no players.)'''
    import shutil
    from conftest import FIXTURE
    from mcserver import MinecraftServer, ServerError
    cmds = []
    for d, fn in _data_files():
        cmds += [(fn, c) for c in _click_commands(snbtfiles.tagsfromfile(os.path.join(ROOT, d, fn)))]
    assert len(cmds) >= 5
    shutil.copytree(FIXTURE, str(tmp_path / 'world'))
    with MinecraftServer(str(tmp_path), level_name='world') as srv:
        # The check catches a broken command: the 1.12 spellbook's.
        with pytest.raises(ServerError):
            srv.command('summon Fireball ~0 ~2 ~-1 {ExplosionPower:5,direction:[0.0,0.0,-4.0]}',
                        expect=r'Summoned new')
        for fn, cmd in cmds:
            # Run from the console there is no player for @p: the game parses
        # the command, then reports no player.
            srv.command(cmd.lstrip('/'), expect=r'Summoned new|No player was found')
            if 'minecraft:fireball' in cmd:
                sel = '@e[type=minecraft:fireball,limit=1,sort=nearest]'
                power = srv.command('data get entity %s ExplosionPower' % sel,
                                    expect=r'entity data: (\S+)').group(1)
                motion = srv.command('data get entity %s Motion' % sel,
                                     expect=r'entity data: (\[.*\])').group(1)
                srv.command('kill @e[type=minecraft:fireball]', expect=r'Killed|No entity')
                assert power == '5b', (fn, cmd)
                assert motion != '[0.0d, 0.0d, 0.0d]', (fn, cmd, motion)
