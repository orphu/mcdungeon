"""Run inside a checkout of MCDungeon's 1.12 code (commit aac1be3), e.g.

    git worktree add /tmp/mcd_old aac1be3
    cd /tmp/mcd_old && PYTHONPATH=. python /path/to/build_legacy.py OUT_WORLD MANIFEST.json


Builds a Minecraft 1.12 world holding, in chests and spawners, everything
MCDungeon's 1.12 builders produce for a fixed set of inputs, and writes a
manifest of what is where. The 26.3 server then upgrades the world.

usage: python build_legacy.py OUT_WORLD MANIFEST.json
"""
import copy, json, os, random, shutil, sys, zlib
sys.argv = [sys.argv[0]] + sys.argv[1:]
OUT, MANIFEST = sys.argv[1], sys.argv[2]
sys.argv = sys.argv[:1]

import cfg
cfg.Load('default.cfg')
import items, loottable, inventory, utils
from utils import Vec, get_tile_entity_tags
from pymclevel import mclevel, nbt
import dungeon as dungeon_mod

OLD_WORLD = os.path.join('pymclevel', 'testfiles', 'AnvilWorld')
DV_1_12_2 = 1343
ORIGIN_X, ORIGIN_Z, Y = -24, 264, 200

inv = inventory.new(None)
inv.SetDungeonFlag({'Base': 1, 'Patterns': [(11, 'sku'), (15, 'bo'), (4, 'ts')]})

cases = []          # (case_id, kind, payload)


def loot_for(name, count=1, ench=(), **over):
    it = items.byName(name)
    l = loottable.Loot(0, count, it.value, it.data, list(ench), it.p_effect,
                       over.get('customname', it.customname), over.get('flag', it.flag),
                       it.flagparam, over.get('lore', it.lore), it.file)
    return l


failures = {}


def item_case(case_id, loot, seed=0):
    random.seed(seed)
    try:
        tag = copy.deepcopy(inv.buildItemTag(loot))
    except Exception as e:
        failures[case_id] = repr(e)
        return
    cases.append((case_id, 'item', tag))


# 1. Every named item, built the way loot tables build it.
for name in sorted(items._items):
    it = items._items[name]
    if it.flag in ('PAINT',):
        continue
    item_case('item:' + name, loot_for(name), seed=zlib.crc32(name.encode()))

# 2. Every 1.12 enchantment id, on an enchanted book and on a sword.
for eid in range(0, 72):
    item_case('ench_book:%d' % eid, loot_for('enchanted book', ench=[{'id': eid, 'lvl': 2}], flag='ENCH_BOOK'))
    item_case('ench_sword:%d' % eid, loot_for('iron sword', ench=[{'id': eid, 'lvl': 2}]))

# 3. Every 1.12 effect id, as a custom potion effect.
for fid in range(1, 28):
    l = loot_for('water bottle')
    l.p_effect = '%d-1-600' % fid
    item_case('effect:%d' % fid, l)

# 4. Named items with lore, hidden effects, a custom potion colour.
l = loot_for('iron sword', ench=[{'id': 16, 'lvl': 3}])
l.customname = 'Test Blade'
l.lore = 'First line:Second \\sline'
item_case('named_lore', l)
l = loot_for('water bottle')
l.p_effect = '1-0-600,5-1-1200'
l.flag = 'HIDE_ALL'
l.flagparam = 0x28C3CC
l.customname = 'Mixed'
item_case('potion_hidden_coloured', l)

# 5. Dungeon flag on a banner and a shield.
item_case('flag_banner', loot_for('banner', flag='DUNGEON_FLAG'))
item_case('flag_shield', loot_for('shield', flag='DUNGEON_FLAG'))

# Spawners: every mob the default config names, and every custom spawner.
spawner_mobs = set()
for tier in cfg.master_mobs.values():
    for name, weight in tier:
        spawner_mobs.add(name)
spawner_mobs |= {'file_' + k for k in cfg.custom_spawners}
spawners = []
for i, mob in enumerate(sorted(spawner_mobs)):
    tag = dungeon_mod.Dungeon.getspawnertags(None, mob, 0, Vec(0, 0, 0))
    spawners.append(('spawner:' + mob, tag))

# Block entities placed with their blocks: (case, blockid, data, tag)
bes = []
sign = nbt.TAG_Compound()
sign['id'] = nbt.TAG_String('Sign')
for k, t in (('Text1', 'Hello'), ('Text2', 'Second line'), ('Text3', ''), ('Text4', '[MCD]')):
    sign[k] = nbt.TAG_String(utils.encodeJSONtext(t))
bes.append(('sign', 63, 4, sign))
for st in range(6):
    bes.append(('skull:%d' % st, 144, 1, get_tile_entity_tags(eid='skull', SkullType=st, Rot=5)))
head = get_tile_entity_tags(eid='skull', SkullType=3, Rot=2)
head['Owner'] = nbt.TAG_Compound()
head['Owner']['Name'] = nbt.TAG_String('Notch')
bes.append(('skull:player_named', 144, 1, head))
bes.append(('banner', 176, 0, get_tile_entity_tags(eid='banner', Base=4, Patterns=((1, 'ss'), (11, 'sku')))))
bes.append(('command_block', 137, 0, get_tile_entity_tags(eid='command_block', Command='/say hi')))
bes.append(('end_gateway', 209, 0, get_tile_entity_tags(eid='end_gateway', ExitPos=Vec(1, 2, 3), ExactTeleport=1)))
CODES = ['b', 'bl', 'br', 'tl', 'tr', 'bs', 'ts', 'ls', 'rs', 'cs', 'ms', 'drs', 'dls', 'ss', 'cr', 'sc',
         'ld', 'rd', 'lud', 'rud', 'mc', 'mr', 'vh', 'hh', 'vhr', 'hhb', 'bo', 'cbo', 'gra', 'gru', 'bri',
         'sku', 'cre', 'flo', 'moj']
for i, code in enumerate(CODES):
    bes.append(('banner_code:' + code, 176, 0, get_tile_entity_tags(eid='banner', Base=15, Patterns=((i % 16, code),))))
chest = get_tile_entity_tags(eid='chest', CustomName='Library', Lock='secret')
bes.append(('chest_named_locked', 54, 2, chest))


# Entities: (case, tag). Each is tagged with its case id so it can be found
# after the upgrade (the Tags list survives).
from utils import get_entity_mob_tags, get_entity_other_tags, get_entity_item_tags
ents = []
def ent(case_id, tag):
    tag['Tags'] = nbt.TAG_List([nbt.TAG_String('oracle:' + case_id)])
    ents.append((case_id, tag))

def built(name, **kw):
    return copy.deepcopy(inv.buildItemTag(loot_for(name, **kw)))

for prof in range(6):
    ent('villager:%d' % prof, get_entity_mob_tags('villager', Pos=Vec(0, 0, 0), Profession=prof,
                                                  CustomName='Villager %d' % prof))
shop = get_entity_mob_tags('villager', Pos=Vec(0, 0, 0), Profession=1, CustomName='Shopkeeper')
shop['Career'] = nbt.TAG_Int(1)
shop['CareerLevel'] = nbt.TAG_Int(100)
shop['Offers'] = nbt.TAG_Compound()
shop['Offers']['Recipes'] = nbt.TAG_List()
for limited, buy, sell, buyb in ((False, 'emerald', 'iron sword', None), (True, 'gold ingot', 'apple', 'emerald')):
    rec = nbt.TAG_Compound()
    rec['rewardExp'] = nbt.TAG_Byte(0)
    if limited:
        rec['maxUses'] = nbt.TAG_Int(2147483647)
        rec['uses'] = nbt.TAG_Int(2147483647 - 3)
    else:
        rec['maxUses'] = nbt.TAG_Int(5)
    rec['buy'] = built(buy)
    rec['sell'] = built(sell)
    if buyb:
        rec['buyB'] = built(buyb)
    shop['Offers']['Recipes'].append(rec)
ent('villager:shop', shop)
ent('witch', get_entity_mob_tags('witch', Pos=Vec(0, 0, 0), PersistenceRequired=1, CustomName='Hazel', CanPickUpLoot=1))
for mob in ('skeleton', 'wither_skeleton'):
    t = get_entity_mob_tags(mob, Pos=Vec(0, 0, 0), CanPickUpLoot=1, PersistenceRequired=1, CustomName='Guard')
    t['ArmorItems'] = nbt.TAG_List([built('iron boots'), built('iron leggings'), built('iron chestplate'), built('iron helmet')])
    t['ArmorDropChances'] = nbt.TAG_List([nbt.TAG_Float(0.5), nbt.TAG_Float(0.25), nbt.TAG_Float(1.0), nbt.TAG_Float(0.0)])
    t['HandItems'] = nbt.TAG_List([built('iron sword'), nbt.TAG_Compound()])
    t['HandDropChances'] = nbt.TAG_List([nbt.TAG_Float(0.1), nbt.TAG_Float(0.0)])
    ent('mob:' + mob, t)
ent('rabbit:99', get_entity_mob_tags('rabbit', Pos=Vec(0, 0, 0), RabbitType=99, PersistenceRequired=1,
                                     CustomName='Rabbit of Caerbannog', CustomNameVisible=True))
ent('rabbit:3', get_entity_mob_tags('rabbit', Pos=Vec(0, 0, 0), RabbitType=3, PersistenceRequired=1))
ent('evoker', get_entity_mob_tags('evocation_illager', Pos=Vec(0, 0, 0), PersistenceRequired=1, CanPickUpLoot=1))
ent('parrot', get_entity_mob_tags(eid='parrot', Pos=Vec(0, 0, 0)))
ent('item_entity', get_entity_item_tags('item', Pos=Vec(0, 0, 0), Age=-32768, ItemInfo=items.byName('diamond')))
for f in ('S', 'N', 'E', 'W'):
    ent('item_frame:' + f, get_entity_other_tags('item_frame', Pos=Vec(0, 0, 0), Facing=f, ItemRotation=3,
                                                 ItemTags=built('iron sword')))
    ent('painting:' + f, get_entity_other_tags('Painting', Pos=Vec(0, 0, 0), Facing=f, Motive='Wither'))
pose = nbt.TAG_Compound()
pose['RightArm'] = nbt.TAG_List([nbt.TAG_Float(-90.0), nbt.TAG_Float(0.0), nbt.TAG_Float(0.0)])
st = get_entity_other_tags('armor_stand', ShowArms=1, NoGravity=1, Invisible=0, Pose=pose, DisabledSlots=2039583,
                           NoBasePlate=1, Rotation=Vec(0, 45, 0), Pos=(0, 0, 0))
st['HandItems'] = nbt.TAG_List([built('iron sword'), nbt.TAG_Compound()])
st['ArmorItems'] = nbt.TAG_List([nbt.TAG_Compound(), nbt.TAG_Compound(), nbt.TAG_Compound(), built('iron helmet')])
ent('armor_stand', st)

# The shop flyer: a written book with a JSON page.
note = nbt.TAG_Compound()
note['id'] = nbt.TAG_String(items.byName('written book').id)
note['Damage'] = nbt.TAG_Short(0)
note['Count'] = nbt.TAG_Byte(1)
note['tag'] = nbt.TAG_Compound()
note['tag']['title'] = nbt.TAG_String('Shop Flyer')
note['tag']['author'] = nbt.TAG_String('Bob')
note['tag']['pages'] = nbt.TAG_List([nbt.TAG_String(utils.encodeJSONtext(
    {"text": "Grand Opening", "bold": True, "extra": [{"text": "\n\nShop", "bold": False}]}))])
cases.append(('flyer', 'item', note))

# --- write the world ---
if os.path.exists(OUT):
    shutil.rmtree(OUT)
shutil.copytree(OLD_WORLD, OUT)
os.makedirs(os.path.join(OUT, 'data'), exist_ok=True)
world = mclevel.fromFile(OUT)
manifest = {'items': {}, 'spawners': {}, 'block_entities': {}, 'failures': failures}
slot_positions = []
idx = 0


def next_pos():
    global idx
    x = ORIGIN_X + (idx % 40) * 3
    z = ORIGIN_Z + (idx // 40) * 3
    idx += 1
    return x, Y, z


def place(x, y, z, block_id, data, te):
    chunk = world.getChunk(x >> 4, z >> 4)
    chunk.Blocks[x & 15, z & 15, y] = block_id
    chunk.Data[x & 15, z & 15, y] = data
    te['x'] = nbt.TAG_Int(x)
    te['y'] = nbt.TAG_Int(y)
    te['z'] = nbt.TAG_Int(z)
    world.addTileEntity(te)


# Items, 27 per chest
for start in range(0, len(cases), 27):
    x, y, z = next_pos()
    ch = get_tile_entity_tags(eid='chest')
    for slot, (cid, kind, tag) in enumerate(cases[start:start + 27]):
        tag['Slot'] = nbt.TAG_Byte(slot)
        ch['Items'].append(tag)
        manifest['items'][cid] = [x, y, z, slot]
    place(x, y, z, 54, 2, ch)
for cid, tag in spawners:
    x, y, z = next_pos()
    place(x, y, z, 52, 0, tag)
    manifest['spawners'][cid] = [x, y, z]
for cid, bid, data, tag in bes:
    x, y, z = next_pos()
    place(x, y, z, bid, data, tag)
    manifest['block_entities'][cid] = [x, y, z]

manifest['entities'] = {}
for cid, tag in ents:
    x, y, z = next_pos()
    # A stone roof keeps undead from burning during the live load.
    chunk = world.getChunk(x >> 4, z >> 4)
    chunk.Blocks[x & 15, z & 15, y + 3] = 1
    chunk.Blocks[x & 15, z & 15, y - 1] = 1
    tag['Pos'][0].value = x + 0.5
    tag['Pos'][1].value = float(y)
    tag['Pos'][2].value = z + 0.5
    if 'TileX' in tag:
        # Hang frames and paintings on a stone block.
        tag['TileX'].value, tag['TileY'].value, tag['TileZ'].value = x, y, z
        chunk.Blocks[x & 15, z & 15, y] = 0
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c2 = world.getChunk((x + dx) >> 4, (z + dz) >> 4)
            c2.Blocks[(x + dx) & 15, (z + dz) & 15, y] = 1
    world.addEntity(tag)
    manifest['entities'][cid] = [x, y, z]

for chunk in world.getChunks():
    chunk.root_tag['DataVersion'] = nbt.TAG_Int(DV_1_12_2)
    chunk.chunkChanged(False)
world.root_tag['Data']['DataVersion'] = nbt.TAG_Int(DV_1_12_2)
world.saveInPlace()
world.close()
json.dump(manifest, open(MANIFEST, 'w'), indent=0)
print('items: %d  spawners: %d  block entities: %d' % (len(cases), len(spawners), len(bes)))
