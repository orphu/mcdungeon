"""Generate mcworld's game data tables from a Minecraft server jar.

Writes:

* mcworld/data/blocks.json -- every block with its state properties,
  allowed values and default state.
* mcworld/data/game.json -- items (English name, stack size, enchantability),
  enchantments (weight, levels, costs, which items they apply to, exclusive
  sets, table/treasure/curse flags) and the registries MCDungeon checks names
  against: potions, effects, entity types, villager professions and types,
  painting variants, banner patterns and recipes (with their types); and
  biomes (temperature,
  precipitation) with the biome tags expanded.

Everything comes from the game itself: the server's data reports and the
vanilla data pack inside the jar (with item and enchantment tags expanded).

Usage:
    python tools/gen_game_data.py [SERVER_JAR]
"""

import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'src')]
from mcserver import server_jar  # noqa: E402

DATA = os.path.join(HERE, '..', 'src', 'mcworld', 'data')


def run_reports(jar, tmp):
    subprocess.run(['java', '-DbundlerMainClass=net.minecraft.data.Main', '-jar',
                    os.path.abspath(jar), '--reports', '--output', 'generated'],
                   cwd=tmp, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return os.path.join(tmp, 'generated', 'reports')


def vanilla_data(jar):
    """{path: bytes} for data/minecraft/... inside the bundled server jar."""
    with zipfile.ZipFile(jar) as outer:
        inner_name = next(n for n in outer.namelist()
                          if n.startswith('META-INF/versions/') and n.endswith('.jar'))
        inner = zipfile.ZipFile(io.BytesIO(outer.read(inner_name)))
    return {n[len('data/minecraft/'):]: inner.read(n) for n in inner.namelist()
            if n.startswith('data/minecraft/') and not n.endswith('/')}


def names_in(files, folder):
    prefix = folder + '/'
    return sorted('minecraft:' + p[len(prefix):-5] for p in files
                  if p.startswith(prefix) and p.endswith('.json'))


class Tags:
    def __init__(self, files, kind):
        self.raw = {}
        prefix = 'tags/%s/' % kind
        for p, data in files.items():
            if p.startswith(prefix) and p.endswith('.json'):
                self.raw['minecraft:' + p[len(prefix):-5]] = json.loads(data)['values']

    def expand(self, ref, seen=()):
        """A tag reference ('#minecraft:x'), a single id, or a list of either."""
        if isinstance(ref, list):
            out = set()
            for r in ref:
                out |= self.expand(r, seen)
            return out
        if not ref.startswith('#'):
            return {ref}
        tag = ref[1:]
        out = set()
        for v in self.raw.get(tag, []):
            v = v if isinstance(v, str) else v['id']
            if v.startswith('#'):
                if v[1:] not in seen:
                    out |= self.expand(v, seen + (tag,))
            else:
                out.add(v)
        return out


def blocks_table(rep):
    with open(os.path.join(rep, 'blocks.json')) as f:
        report = json.load(f)
    blocks = {}
    for name in sorted(report):
        info = report[name]
        props = info.get('properties') or {}
        default = next(s for s in info['states'] if s.get('default'))
        entry = {}
        if props:
            entry['properties'] = props
            entry['default'] = default['properties']
        blocks[name] = entry
    return blocks


def english(jar):
    """The game's en_us translations."""
    with zipfile.ZipFile(jar) as outer:
        inner_name = next(n for n in outer.namelist()
                          if n.startswith('META-INF/versions/') and n.endswith('.jar'))
        inner = zipfile.ZipFile(io.BytesIO(outer.read(inner_name)))
    return json.loads(inner.read('assets/minecraft/lang/en_us.json'))


def items_table(rep, lang):
    d = os.path.join(rep, 'minecraft', 'components', 'item')
    items = {}
    for fn in sorted(os.listdir(d)):
        with open(os.path.join(d, fn)) as f:
            comps = json.load(f)['components']
        entry = {'stack': comps.get('minecraft:max_stack_size', 64)}
        name = comps.get('minecraft:item_name')
        if isinstance(name, dict) and 'translate' in name:
            entry['name'] = lang[name['translate']]
        if 'minecraft:enchantable' in comps:
            entry['enchantable'] = comps['minecraft:enchantable']['value']
        if 'minecraft:max_damage' in comps:
            entry['durability'] = comps['minecraft:max_damage']
        items['minecraft:' + fn[:-5]] = entry
    return items


def enchantments_table(files):
    item_tags = Tags(files, 'item')
    ench_tags = Tags(files, 'enchantment')
    table = ench_tags.expand('#minecraft:in_enchanting_table')
    treasure = ench_tags.expand('#minecraft:treasure')
    curse = ench_tags.expand('#minecraft:curse')
    out = {}
    for name in names_in(files, 'enchantment'):
        e = json.loads(files['enchantment/%s.json' % name.split(':', 1)[1]])
        supported = sorted(item_tags.expand(e['supported_items']))
        entry = {
            'weight': e['weight'],
            'max_level': e['max_level'],
            'min_cost': [e['min_cost']['base'], e['min_cost']['per_level_above_first']],
            'max_cost': [e['max_cost']['base'], e['max_cost']['per_level_above_first']],
            'supported': supported,
            'table': name in table,
            'treasure': name in treasure,
            'curse': name in curse,
        }
        if 'primary_items' in e:
            entry['primary'] = sorted(item_tags.expand(e['primary_items']))
        if 'exclusive_set' in e:
            entry['exclusive'] = sorted(ench_tags.expand(e['exclusive_set']) - {name})
        out[name] = entry
    mining = sorted(item_tags.expand('#minecraft:enchantable/mining'))
    return out, mining


def recipe_types(files):
    '''Recipe -> its type (minecraft:crafting_shaped, minecraft:smelting...).'''
    return {name: json.loads(files['recipe/%s.json' % name.split(':', 1)[1]])['type']
            for name in names_in(files, 'recipe')}


def painting_sizes(files):
    '''Painting variant -> [width, height] in blocks.'''
    out = {}
    for path, data in files.items():
        if path.startswith('painting_variant/') and path.endswith('.json'):
            v = json.loads(data)
            out['minecraft:' + path[len('painting_variant/'):-5]] = [v['width'], v['height']]
    return dict(sorted(out.items()))


def biomes_table(files):
    '''Biome -> {temperature, precipitation}, and biome tag -> biomes.'''
    biomes = {}
    for name in names_in(files, 'worldgen/biome'):
        b = json.loads(files['worldgen/biome/%s.json' % name.split(':', 1)[1]])
        biomes[name] = {'temperature': b['temperature'],
                        'precipitation': bool(b['has_precipitation'])}
    tags = Tags(files, 'worldgen/biome')
    expanded = {tag: sorted(tags.expand('#' + tag)) for tag in sorted(tags.raw)}
    return biomes, expanded


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else server_jar()
    if not jar:
        sys.exit('Server jar not found; pass its path or run tools/fetch_server.py')
    with zipfile.ZipFile(jar) as z:
        version = json.loads(z.read('version.json'))
    files = vanilla_data(jar)
    with tempfile.TemporaryDirectory() as tmp:
        rep = run_reports(jar, tmp)
        blocks = blocks_table(rep)
        items = items_table(rep, english(jar))
        with open(os.path.join(rep, 'registries.json')) as f:
            registries = json.load(f)
    enchantments, mining = enchantments_table(files)
    biomes, biome_tags = biomes_table(files)

    def registry(name):
        return sorted(registries[name]['entries'])

    stamp = {'game_version': version['id'], 'data_version': version['world_version']}
    game = dict(stamp)
    game.update({
        'items': items,
        'enchantments': enchantments,
        'mining_tools': mining,
        'potions': registry('minecraft:potion'),
        'effects': registry('minecraft:mob_effect'),
        'entity_types': registry('minecraft:entity_type'),
        'villager_professions': registry('minecraft:villager_profession'),
        'villager_types': registry('minecraft:villager_type'),
        'painting_variants': painting_sizes(files),
        'banner_patterns': names_in(files, 'banner_pattern'),
        'recipes': recipe_types(files),
        'biomes': biomes,
        'biome_tags': biome_tags,
    })
    os.makedirs(DATA, exist_ok=True)
    for fn, payload in (('blocks.json', dict(stamp, blocks=blocks)), ('game.json', game)):
        with open(os.path.join(DATA, fn), 'w') as f:
            json.dump(payload, f, separators=(',', ':'), sort_keys=True)
            f.write('\n')
    print('Wrote %d blocks, %d items, %d enchantments, %d recipes for %s (data version %d)'
          % (len(blocks), len(items), len(enchantments), len(game['recipes']),
             version['id'], version['world_version']))


if __name__ == '__main__':
    main()
