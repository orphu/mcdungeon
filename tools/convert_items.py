"""Convert MCDungeon's item, potion, spawner and shop data to Minecraft 26.3.

One-time conversion, kept as a record of how the data files were produced.

The 26.3 server was given a Minecraft 1.12 world containing everything
MCDungeon's 1.12 code built from these files -- every named item, every
enchantment and effect id, every YAML item and spawner -- and upgraded it
(see tools/legacy_block_map.py for the same approach with blocks; like
that tool, the 1.12 side needs commit 21007e6, which still has pymclevel). That
upgraded world, loaded and re-saved by the game, decides each conversion:

* items.txt: 1.12 id + data value -> 26.3 item id. Generic spawn eggs with
  an ENTITYTAG flag become the per-mob spawn egg items.
* magic_items.txt: numeric enchantment ids -> enchantment names.
* potions.txt: numeric effect ids -> effect names.
* items/*.yaml, spawners/*.yaml: the game's 26.3 form of each file.
* shops/*.cfg: numeric villager professions -> profession names.
* recipes.txt: entries the game no longer has are dropped.

The upgraded world comes from tools/legacy_items/: build_legacy.py (run in
a checkout of the 1.12 code) builds it, and upgrade.py has the 26.3 server
upgrade it and writes ORACLE.nbt. tests/fixtures/legacy_items_26.3.nbt is
the items and spawners part of that file.

Usage:
    python tools/convert_items.py ORACLE.nbt
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path[:0] = [ROOT]

from mcworld import game, nbt  # noqa: E402
import nbtyamlbridge  # noqa: E402


def rel(*p):
    return os.path.join(ROOT, *p)


def data_lines(path):
    with open(path) as f:
        return f.read().split('\n')


def write(path, lines):
    with open(path, 'w') as f:
        f.write('\n'.join(lines))


def tables(oracle):
    items = oracle['items']
    ench = {}
    for k, v in items.items():
        if k.startswith('ench_book:'):
            se = v.get('components', {}).get('minecraft:stored_enchantments', {})
            if se:
                ench[int(k.split(':')[1])] = list(se.keys())[0]
    effects = {}
    for k, v in items.items():
        if k.startswith('effect:'):
            ce = v['components']['minecraft:potion_contents']['custom_effects']
            effects[int(k.split(':')[1])] = str(ce[0]['id'])
    return ench, effects


def short(name):
    return name.split(':', 1)[1] if name.startswith('minecraft:') else name


def convert_items_txt(oracle, report):
    out = []
    for line in data_lines(rel('items.txt')):
        s = line.strip()
        if not s or s.startswith('#'):
            if s.startswith('# Item Name,ID,Data Value,Maximum Stack Size'):
                line = '# Item Name,Item ID,Maximum Stack Size,Special Flag (optional)'
            out.append(line)
            continue
        parts = s.split(',')
        name, old_id, data, stack = parts[:4]
        flag = parts[4] if len(parts) > 4 else ''
        got = oracle['items'].get('item:' + name.lower())
        if got is None:
            report.append('items.txt: no 26.3 item for %r (%s:%s); dropped' % (name, old_id, data))
            continue
        new_id = str(got['id'])
        if flag.startswith('ENTITYTAG:') and new_id.endswith('_spawn_egg'):
            flag = ''
        fields = [name, new_id, str(game.max_stack(new_id))]
        if flag:
            fields.append(flag)
        out.append(','.join(fields))
    write(rel('items.txt'), out)


def convert_magic_items(ench, report):
    out = []
    for line in data_lines(rel('magic_items.txt')):
        s = line.strip()
        if not s or s.startswith('#'):
            out.append(line)
            continue
        if s.count(':') == 1:
            name, stuff = s.split(':')
            lore = None
        else:
            name, stuff, lore = s.split(':', 2)
        base, enchs = stuff.split(',', 1)
        new = []
        for e in enchs.split(','):
            eid, lvl = e.split('-')
            n = ench.get(int(eid))
            if n is None or n == 'null':
                report.append('magic_items.txt: %s: unknown enchantment id %s dropped' % (name, eid))
                continue
            new.append('%s-%s' % (short(n), lvl))
        rebuilt = '%s:%s,%s' % (name, base, ','.join(new))
        if lore is not None:
            rebuilt += ':' + lore
        out.append(rebuilt)
    write(rel('magic_items.txt'), out)


def fix_doc(lines, old, new):
    return [l.replace(old, new) for l in lines]


def convert_potions(effects, report, path='potions.txt'):
    out = []
    for line in data_lines(rel(path)):
        s = line.strip()
        if not s or s.startswith('#'):
            out.append(line)
            continue
        parts = s.split(',')
        name, rest = parts[0], parts[1:]
        new = []
        for p in rest:
            m = re.match(r'^(\d+)-(\d+)-(\d+)$', p)
            if m:
                fid, amp, dur = m.groups()
                new.append('%s-%s-%s' % (short(effects[int(fid)]), amp, dur))
            elif re.match(r'^\d+$', p):
                # A bare number was a 1.12 potion data value, which the
                # loader never accepted in a custom effect list.
                report.append('%s: %s: dropped legacy potion value %s' % (path, name, p))
            elif p.startswith('minecraft:') and p not in game.POTIONS:
                report.append('%s: %s: unknown potion %s' % (path, name, p))
                new.append(p)
            else:
                new.append(p)
        out.append(','.join([name] + new))
    write(rel(path), out)


def convert_yaml(oracle, report):
    for fn in sorted(os.listdir(rel('items'))):
        if not fn.endswith('.yaml'):
            continue
        key = 'item:file_' + fn[:-5].lower()
        item = oracle['items'].get(key)
        if item is None:
            report.append('items/%s: no 26.3 equivalent' % fn)
            continue
        item = nbt.Compound(item)
        item.pop('count', None)
        nbtyamlbridge.savefile(rel('items', fn), item)
    for fn in sorted(os.listdir(rel('spawners'))):
        if not fn.endswith('.yaml'):
            continue
        key = 'spawner:file_' + fn[:-5].lower()
        sp = oracle['spawners'].get(key)
        if sp is None:
            report.append('spawners/%s: no 26.3 equivalent' % fn)
            continue
        original = nbtyamlbridge.loadfile(rel('spawners', fn))
        kept = nbt.Compound({k: v for k, v in sp.items() if k in original})
        nbtyamlbridge.savefile(rel('spawners', fn), kept)


# 1.12 shop professions (career 1, which the shop code always used), except
# where a 26.3 profession matches the shop exactly.
PROFESSIONS = {0: 'farmer', 1: 'librarian', 2: 'cleric', 3: 'armorer', 4: 'butcher', 5: 'nitwit'}
SHOP_PROFESSION = {'fletcher.cfg': 'fletcher', 'tanner.cfg': 'leatherworker'}


def convert_shops(report):
    for fn in sorted(os.listdir(rel('shops'))):
        if not fn.endswith('.cfg'):
            continue
        lines = data_lines(rel('shops', fn))
        out = []
        for line in lines:
            m = re.match(r'^profession_ID:\s*(\d+)\s*$', line)
            if m:
                prof = SHOP_PROFESSION.get(fn, PROFESSIONS[int(m.group(1))])
                line = 'profession: minecraft:%s' % prof
            out.append(line)
        write(rel('shops', fn), out)


def convert_recipes(report):
    """The 1.12 list held every crafting recipe; use every 26.3 one."""
    import json
    sys.path.insert(0, HERE)
    from gen_game_data import vanilla_data
    from mcserver import server_jar
    files = vanilla_data(server_jar())
    crafting = []
    for path, data in sorted(files.items()):
        if path.startswith('recipe/') and path.endswith('.json'):
            kind = json.loads(data).get('type', '')
            if kind in ('minecraft:crafting_shaped', 'minecraft:crafting_shapeless'):
                crafting.append('minecraft:' + path[len('recipe/'):-5])
    header = [l for l in data_lines(rel('recipes.txt')) if l.startswith('#')]
    write(rel('recipes.txt'), header + crafting + [''])
    report.append('recipes.txt: replaced with the %d 26.3 crafting recipes' % len(crafting))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    oracle = nbt.load(sys.argv[1])
    ench, effects = tables(oracle)
    report = []
    convert_items_txt(oracle, report)
    convert_magic_items(ench, report)
    convert_potions(effects, report)
    themed = os.path.join('example_configs', 'sample_themed', 'potions.txt')
    convert_potions(effects, report, themed)
    convert_yaml(oracle, report)
    convert_shops(report)
    convert_recipes(report)
    print('\n'.join(report) or 'No problems.')


if __name__ == '__main__':
    main()
