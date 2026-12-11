"""Generate mcworld/data/map_style.json, vines.json and heightmaps.json
from a Minecraft server jar, by asking the game's own code about every block state (see
tools/BlockProbe.java). Needs a JDK (javac), not only a Java runtime.

* vines.json -- the faces of each block state vines can attach to, by the
  game's rule (MultifaceBlock.canAttachTo: the face must be full).
* heightmaps.json -- the heightmaps of a finished chunk each block state
  counts in (Heightmap.Types.isOpaque), so mcworld can write them for the
  chunks it changes. A column's height is one above its highest block that
  counts.
* map_style.json -- the character and colour that stand for each block
  state on MCDungeon's maps. The colour is the one the game draws the block
  in on its own maps, as RGB for the HTML maps and as the nearest of the 16
  terminal colours. The character comes from CHAR_RULES below, matched
  against the block's name, the game's block tags and the block's Java
  class.

The tables list, for each block, the value most of its states have, and
then the states that differ: ``{"when": {property: value}, ...}``, using
as few properties as tell them apart.

Usage:
    python tools/gen_block_traits.py [SERVER_JAR]
"""

import colorsys
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'src')]
from gen_game_data import Tags, vanilla_data  # noqa: E402
from mcserver import server_jar  # noqa: E402

DATA = os.path.join(HERE, '..', 'src', 'mcworld', 'data')

ALL_FACES = {'down', 'up', 'north', 'south', 'west', 'east'}

# Map characters, first match wins. Each rule is (kind, value, char[,
# {property: value}: char for states with those properties]). Kinds:
# 'block' (id), 'tag' (block tag), 'class' (Java class name), 'class_has'
# (part of the class name) and 'word' (a word of the block's name, as in
# stone_bricks). A block no rule matches gets the first letter of its name
# no rule uses, upper case for a full cube.
CHAR_RULES = [
    ('block', 'minecraft:air', ' '),
    ('block', 'minecraft:cave_air', ' '),
    ('block', 'minecraft:void_air', ' '),
    ('block', 'minecraft:water', '~'),
    ('block', 'minecraft:lava', '%'),
    ('block', 'minecraft:spawner', 'S'),
    ('block', 'minecraft:trial_spawner', 'S'),
    ('block', 'minecraft:redstone_wire', '+'),
    ('block', 'minecraft:repeater', '>'),
    ('block', 'minecraft:comparator', '>'),
    ('block', 'minecraft:cobweb', '*'),
    ('block', 'minecraft:obsidian', '@'),
    ('block', 'minecraft:bookshelf', '#'),
    ('class_has', 'CommandBlock', '?'),
    ('class_has', 'Chest', 'C'),
    ('class_has', 'Torch', 'T'),
    ('class_has', 'Ladder', 'H'),
    ('tag', 'minecraft:stairs', 'L'),
    ('tag', 'minecraft:slabs', 'd', {'type': 'double'}, 'D'),
    ('class_has', 'SlabBlock', 'd', {'type': 'double'}, 'D'),
    ('tag', 'minecraft:walls', 'o'),
    ('tag', 'minecraft:fences', 'o'),
    ('tag', 'minecraft:bars', 'o'),
    ('class_has', 'Pane', 'o'),
    ('tag', 'minecraft:fence_gates', '+'),
    ('tag', 'minecraft:doors', 'D'),
    ('tag', 'minecraft:trapdoors', '-'),
    ('tag', 'minecraft:all_signs', '['),
    ('tag', 'minecraft:banners', '['),
    ('tag', 'minecraft:rails', '/'),
    ('tag', 'minecraft:buttons', '.'),
    ('tag', 'minecraft:pressure_plates', '_'),
    ('tag', 'minecraft:beds', 'B'),
    ('tag', 'minecraft:flower_pots', 'u'),
    ('tag', 'minecraft:saplings', '!'),
    ('tag', 'minecraft:flowers', 'f'),
    ('tag', 'minecraft:crops', '"'),
    ('tag', 'minecraft:candles', '*'),
    ('tag', 'minecraft:candle_cakes', '*'),
    ('tag', 'minecraft:lanterns', '*'),
    ('tag', 'minecraft:shulker_boxes', 'U'),
    ('tag', 'minecraft:leaves', '&'),
    ('tag', 'minecraft:logs', 'W'),
    ('tag', 'minecraft:planks', '='),
    ('tag', 'minecraft:wool', 'M'),
    ('tag', 'minecraft:wool_carpets', 'm'),
    ('tag', 'minecraft:ores', '$'),
    ('class', 'DropExperienceBlock', '$'),
    ('class', 'RedStoneOreBlock', '$'),
    ('word', 'bricks', '#'),
    ('word', 'tiles', '#'),
    ('word', 'cobblestone', '%'),
    ('word', 'cobbled', '%'),
    ('word', 'sandstone', '~'),
    ('tag', 'minecraft:base_stone_overworld', 'O'),
    ('tag', 'minecraft:base_stone_nether', 'O'),
    ('word', 'stone', 'O'),
    ('tag', 'minecraft:dirt', ','),
    ('tag', 'minecraft:sand', ':'),
    ('word', 'gravel', ':'),
    ('word', 'glass', 'g'),
]

RULE_CHARS = {c for rule in CHAR_RULES for c in (rule[2],) + tuple(rule[4:5])}

# The 16 terminal colours (as in materials.HTML_COLORS).
TERMINAL = ('BLACK', 'DGREY', 'GREY', 'WHITE', 'RED', 'BRED', 'YELLOW', 'BYELLOW',
            'GREEN', 'BGREEN', 'CYAN', 'BCYAN', 'BLUE', 'BBLUE', 'PURPLE', 'BPURPLE')


def terminal_colour(rgb):
    '''The terminal colour closest in kind to an RGB colour: greys by
    brightness, other colours by hue, bright if light.'''
    if rgb == 0:
        return 'GREY'          # the game draws nothing (glass, air...)
    r, g, b = ((rgb >> s & 255) / 255 for s in (16, 8, 0))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.25:
        return 'BLACK' if v < 0.15 else 'DGREY' if v < 0.4 else 'GREY' if v < 0.8 else 'WHITE'
    h *= 360
    base = ('RED' if h < 20 or h >= 330 else 'YELLOW' if h < 70 else 'GREEN' if h < 160
            else 'CYAN' if h < 200 else 'BLUE' if h < 260 else 'PURPLE')
    return 'B' + base if v > 0.75 else base


def server_classpath(jar, tmp):
    '''Unpack the bundled server jar: its game jar and libraries.'''
    with zipfile.ZipFile(jar) as z:
        names = [n for n in z.namelist() if n.endswith('.jar') and
                 n.startswith(('META-INF/versions/', 'META-INF/libraries/'))]
        for n in names:
            z.extract(n, tmp)
    return os.pathsep.join(os.path.join(tmp, n) for n in names)


def probe(jar):
    tmp = tempfile.mkdtemp(prefix='mcd_probe_')
    try:
        cp = server_classpath(jar, tmp)
        out = os.path.join(tmp, 'probe.json')
        p = subprocess.run(['java', '-cp', cp, os.path.join(HERE, 'BlockProbe.java'), out],
                           cwd=tmp, capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit('BlockProbe failed:\n' + p.stdout[-3000:] + p.stderr[-3000:])
        with open(out) as f:
            return json.load(f)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def by_state(states, value):
    '''{"value": most common, "states": [{"when": {...}, "value": ...}]}
    for a block, using the fewest properties that tell the states apart.'''
    values = [value(s) for s in states]
    common = Counter(json.dumps(v, sort_keys=True) for v in values).most_common(1)[0][0]
    common = json.loads(common)
    if all(v == common for v in values):
        return common, []
    props = sorted(states[0]['properties'])
    for n in range(1, len(props) + 1):
        for keys in itertools.combinations(props, n):
            seen = {}
            if all(seen.setdefault(tuple(s['properties'][k] for k in keys), v) == v
                   for s, v in zip(states, values)):
                alts = [({k: x for k, x in zip(keys, vals)}, v)
                        for vals, v in sorted(seen.items()) if v != common]
                return common, alts
    raise AssertionError('states differ in nothing')


def char_for(name, info, tags):
    '''(char, {when: char}) for a block from CHAR_RULES.'''
    for rule in CHAR_RULES:
        kind, value, char = rule[:3]
        hit = ((kind == 'block' and name == value) or
               (kind == 'word' and value in name.split(':', 1)[1].split('_')) or
               (kind == 'tag' and name in tags.get(value, ())) or
               (kind == 'class' and info['class'] == value) or
               (kind == 'class_has' and value in info['class']))
        if hit:
            return char, (rule[3], rule[4]) if len(rule) > 3 else None
    full = any(set(s['vine_faces']) == ALL_FACES for s in info['states'])
    path = name.split(':', 1)[1]
    for letter in path.replace('_', ''):
        letter = letter.upper() if full else letter.lower()
        if letter not in RULE_CHARS:
            return letter, None
    return '?', None


def write_table(path, head, blocks):
    '''A table with one block to a line, so changes diff well. ``blocks``
    is {name: entry}, or a list of names.'''
    lines = ['{']
    for k in sorted(head):
        lines.append(' %s: %s,' % (json.dumps(k), json.dumps(head[k])))
    if isinstance(blocks, dict):
        lines.append(' "blocks": {')
        lines.append(',\n'.join('  %s: %s' % (json.dumps(name), json.dumps(blocks[name], sort_keys=True))
                                for name in sorted(blocks)))
        lines.append(' }')
    else:
        lines.append(' "blocks": [')
        lines.append(',\n'.join('  %s' % json.dumps(name) for name in sorted(blocks)))
        lines.append(' ]')
    lines.append('}')
    with open(path, 'w') as f:
        f.write('\n'.join(lines) + '\n')


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else server_jar()
    blocks = probe(jar)
    block_tags = Tags(vanilla_data(jar), 'block')
    tags = {}
    for rule in CHAR_RULES:
        if rule[0] == 'tag':
            tags[rule[1]] = block_tags.expand('#' + rule[1])

    styles, vines, heightmaps = {}, {}, {}
    kept = set()
    for name in sorted(blocks):
        info = blocks[name]
        char, alt = char_for(name, info, tags)

        def style(s):
            c = char
            if alt and all(s['properties'].get(k) == v for k, v in alt[0].items()):
                c = alt[1]
            rgb = s['map_color']
            return {'char': c, 'color': terminal_colour(rgb),
                    'rgb': '#%06x' % rgb if rgb else None}
        common, alts = by_state(info['states'], style)
        entry = dict(common)
        if alts:
            entry['states'] = [dict(v, when=w) for w, v in alts]
        styles[name] = entry

        common, alts = by_state(info['states'], lambda s: sorted(s['vine_faces']))
        if common or alts:
            entry = {'faces': common}
            if alts:
                entry['states'] = [{'when': w, 'faces': v} for w, v in alts]
            vines[name] = entry

        kept.update(t for st in info['states'] for t in st['heightmaps'])
        common, alts = by_state(info['states'], lambda s: sorted(s['heightmaps']))
        if common or alts:
            entry = {'types': common}
            if alts:
                entry['states'] = [{'when': w, 'types': v} for w, v in alts]
            heightmaps[name] = entry

    from mcworld.blocks import TABLE_DATA_VERSION, TABLE_GAME_VERSION
    head = {'game_version': TABLE_GAME_VERSION, 'data_version': TABLE_DATA_VERSION}
    for fname, body, extra in (('map_style.json', styles, {}), ('vines.json', vines, {}),
                               ('heightmaps.json', heightmaps, {'types': sorted(kept)})):
        write_table(os.path.join(DATA, fname), dict(head, **extra), body)
    print('Wrote styles for %d blocks, vine faces for %d and heightmaps for %d.'
          % (len(styles), len(vines), len(heightmaps)))


if __name__ == '__main__':
    main()
