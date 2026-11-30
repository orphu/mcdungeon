"""Items, loot and the item format MCDungeon writes for Minecraft 26.3.

The golden test compares MCDungeon's items with the game's own: a Minecraft
1.12 world holding every item MCDungeon 1.12 built from items.txt,
magic_items.txt, potions.txt, dye_colors.txt and items/*.yaml was upgraded
by the 26.3 server and re-saved by it (tools/convert_items.py describes
this). tests/fixtures/legacy_items_26.3.nbt holds what the game wrote.
"""

import copy
import os
import random

import pytest

from conftest import ROOT

os.chdir(ROOT)   # items.py and cfg.py find their data files from here

import cfg  # noqa: E402
cfg.Load('default.cfg')
import items  # noqa: E402
import loottable  # noqa: E402
import inventory  # noqa: E402
import mctags  # noqa: E402
import nbtyamlbridge  # noqa: E402
from mcworld import game, nbt  # noqa: E402

GOLDEN = os.path.join(ROOT, 'tests', 'fixtures', 'legacy_items_26.3.nbt')

# Items whose contents are random, so cannot match a fixed copy.
RANDOM_FLAGS = ('DYED', 'FORTUNE', 'RECIPE', 'WRITTEN', 'PAINT')

# 1.12 items the game upgrades to a different item than the name says
# (1.12 kept these apart only by data value or block state, which the
# upgrade loses for items). MCDungeon uses the item the name describes.
ID_CORRECTIONS = {
    'bed block': ('minecraft:red_bed', 'minecraft:white_bed'),
    'brick block': ('minecraft:bricks', 'minecraft:brick'),
    'double fern': ('minecraft:large_fern', 'minecraft:tall_grass'),
    'double tall grass': ('minecraft:tall_grass', 'minecraft:large_fern'),
    'purple shulker box': ('minecraft:purple_shulker_box', 'minecraft:shulker_box'),
}
for _wood in ('acacia', 'birch', 'dark oak', 'jungle', 'spruce'):
    ID_CORRECTIONS['upper %s wood slab' % _wood] = (
        'minecraft:%s_slab' % _wood.replace(' ', '_'), 'minecraft:oak_slab')
for _stone in ('brick', 'cobblestone', 'nether brick', 'quartz', 'sandstone', 'stone brick'):
    ID_CORRECTIONS['upper %s slab' % _stone] = (
        'minecraft:%s_slab' % _stone.replace(' ', '_'), 'minecraft:smooth_stone_slab')


@pytest.fixture(scope='module')
def inv():
    i = inventory.new(None)
    i.SetDungeonFlag({'Base': 1, 'Patterns': [(11, 'sku'), (15, 'bo'), (4, 'ts')]})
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


def test_items_match_the_game(inv, golden):
    checked = 0
    mismatched = []
    for key, want in golden['items'].items():
        if not key.startswith('item:'):
            continue
        name = key[len('item:'):]
        it = items.byName(name)
        assert it is not None, name
        if it.flag in RANDOM_FLAGS:
            continue
        a = _ours(inv, it, int(want['count']))
        b = _game_side(name, want)
        if a != b:
            mismatched.append((name, a, b))
        checked += 1
    assert checked > 1000
    assert mismatched == []


def test_random_items_have_the_right_shape(inv):
    random.seed(1)
    for it in [items.byName('blue leather helmet'), items.byName('fortune cookie')]:
        tag = inv.buildItemTag(loottable.Loot.of(it))
        nbt.write(tag)
    cookie = inv.buildItemTag(loottable.Loot.of(items.byName('fortune cookie')))
    assert 'minecraft:lore' in cookie['components']
    dyed = inv.buildItemTag(loottable.Loot.of(items.byName('blue leather helmet')))
    assert isinstance(dyed['components']['minecraft:dyed_color'], nbt.Int)
    book = inv.buildItemTag(loottable.Loot.of(items.byName('written book')))
    assert str(book['id']) in ('minecraft:written_book', 'minecraft:writable_book')
    if str(book['id']) == 'minecraft:written_book':
        content = book['components']['minecraft:written_book_content']
        assert len(content['pages']) > 0 and 'raw' in content['pages'][0]
    recipe = inv.buildItemTag(loottable.Loot.of(items.byName('knowledge book')))
    assert str(recipe['components']['minecraft:recipes'][0]) in game.RECIPES


def test_every_item_id_is_known():
    for name, it in items._items.items():
        assert it.id in game.ITEMS, (name, it.id)


def test_yaml_files_are_valid_26_3():
    for d in ('items', 'spawners'):
        for fn in sorted(os.listdir(os.path.join(ROOT, d))):
            if not fn.endswith('.yaml'):
                continue
            tag = nbtyamlbridge.tagsfromfile(os.path.join(ROOT, d, fn))
            nbt.write(tag)
            if d == 'items':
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
    path = os.path.join(ROOT, 'items', 'head_notch.yaml')
    a = nbtyamlbridge.tagsfromfile(path)
    a['count'] = nbt.Int(9)
    b = nbtyamlbridge.tagsfromfile(path)
    assert 'count' not in b


def test_yaml_round_trip(tmp_path):
    for fn in sorted(os.listdir(os.path.join(ROOT, 'items')))[:20]:
        if not fn.endswith('.yaml'):
            continue
        tag = nbtyamlbridge.loadfile(os.path.join(ROOT, 'items', fn))
        out = str(tmp_path / fn)
        nbtyamlbridge.savefile(out, tag)
        assert nbtyamlbridge.loadfile(out) == tag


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
    import shop
    shop.Load(cfg.dir_shops)
    assert shop._shops
    for s in shop._shops:
        assert s.profession in game.VILLAGER_PROFESSIONS, s.name


# --- enchanting ---

@pytest.mark.parametrize('system', ['table', 'table+book', 'extended', 'zistonian', 'anything'])
def test_enchanting(system, monkeypatch):
    monkeypatch.setattr(cfg, 'enchant_system', system)
    random.seed(system)
    sword = items.byName('diamond sword')
    stick = items.byName('stick')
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


def test_sign():
    s = mctags.sign((1, 2, 3), ['one', 'two'])
    assert str(s['id']) == 'minecraft:sign'
    msgs = s['front_text']['messages']
    assert len(msgs) == 4 and msgs[0] == 'one' and msgs[3] == ''
    nbt.write(s)


def test_spawner_and_renamed_mobs():
    assert mctags.entity_id('zombie_pigman') == 'minecraft:zombified_piglin'
    assert mctags.entity_id('evocation_illager') == 'minecraft:evoker'
    assert mctags.entity_id('minecraft:zombie') == 'minecraft:zombie'
    sp = mctags.spawner((0, 0, 0), mctags.Compound({'id': mctags.String(mctags.entity_id('Skeleton'))}))
    assert str(sp['SpawnData']['entity']['id']) == 'minecraft:skeleton'
    nbt.write(sp)
    for name in mctags.ENTITY_RENAMES.values():
        assert 'minecraft:' + name in game.ENTITY_TYPES, name


def test_banner_codes_are_game_patterns():
    for code, pattern in mctags.BANNER_PATTERNS.items():
        assert 'minecraft:' + pattern in game.BANNER_PATTERNS, code
    p = mctags.banner_patterns([(1, 'bts'), ('white', 'minecraft:skull')])
    assert [str(x['pattern']) for x in p] == ['minecraft:triangles_bottom', 'minecraft:skull']
    assert [str(x['color']) for x in p] == ['red', 'white']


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
        from utils import Vec
        self.dinfo = {'dungeon_name': 'Pytest Keep', 'full_name': 'The Pytest Keep',
                      'portal_exit': Vec(1, 2, 3), 'nested': {'vec': [1, 2, 3]}}
        self.position = Vec(100, 64, -200)
        self.entrance_pos = Vec(4, 0, 4)
        self.entrance = _Entrance()
        self.xsize, self.zsize, self.levels = 4, 5, 3


def test_data_library_round_trip():
    import utils
    from utils import Vec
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
    import utils
    lib = utils.encodeDungeonInfo(_Dungeon(), '0.99')
    for book in lib['Items']:
        data = book['components']['minecraft:custom_data']
        for v in data.values():
            assert isinstance(v, nbt.String)
            assert str(v).startswith('{')


def test_decode_rejects_other_chests():
    import utils
    with pytest.raises(SystemExit):
        utils.decodeDungeonInfo(nbt.Compound({'CustomName': nbt.String('Chest')}))


def test_frame_item(inv):
    tag = inv.buildFrameItemTag('diamond sword', ench=[('minecraft:sharpness', 2)], customname='Pointy')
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
    paths = glob.glob(os.path.join(ROOT, 'configs', '*.cfg'))
    paths += glob.glob(os.path.join(ROOT, 'example_configs', '*.cfg'))
    themed = os.path.join(ROOT, 'example_configs', 'sample_themed', 'spawners')
    saved = dict(cfg.custom_spawners)
    try:
        for fn in os.listdir(themed):
            if fn.endswith('.yaml'):
                cfg.custom_spawners.setdefault(fn[:-5].lower(), os.path.join(themed, fn))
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
    assert cfg._known_mob('evocation_illager', 'mobs.0')
