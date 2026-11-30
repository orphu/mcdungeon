"""Convert materials.cfg from Minecraft 1.12 block ids to 26.3 block states.

One-time conversion, kept as a record of how materials.cfg was produced.

* Existing materials keep their names, map characters, colours and flags;
  their (blockid, datavalue) is replaced by the block state Minecraft 26.3
  itself produces when upgrading that block (see tools/legacy_block_map.py).
* A material is added for every block that has arrived since 1.12, named
  after the block (minecraft:deepslate_bricks -> "Deepslate Bricks").
* Each material gets the item id used when it appears as loot, taken from
  the game's item registry.

Usage:
    python tools/convert_materials.py LEGACY_MAP.json [SERVER_JAR]
"""

import configparser
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

from mcserver import server_jar  # noqa: E402
from mcworld.blocks import BlockState, _BLOCKS  # noqa: E402

CFG = os.path.join(ROOT, 'materials.cfg')

# States the isolated upgrade cannot know: they came from tile entities or
# from block ids that the game now derives from neighbours.
OVERRIDES = {
    'Mob Head': 'minecraft:skeleton_skull',
    'Flower Pot': 'minecraft:flower_pot',
    'Redstone Comparator On': 'minecraft:comparator[facing=south,powered=true]',
    # Data value 0 upgrades to a wall torch; the material is the standing
    # torch, and wall torches are separate blocks (and materials) now.
    'Torch': 'minecraft:torch',
    'Redstone Torch Off': 'minecraft:redstone_torch[lit=false]',
    'Redstone Torch On': 'minecraft:redstone_torch[lit=true]',
    # The 1.13 upgrade turns purple shulker boxes into undyed ones.
    'Purple Shulker Box': 'minecraft:purple_shulker_box',
    # These 1.12 entries had wrong data values; follow their names.
    'Anvil Slightly Dmg': 'minecraft:chipped_anvil',
    'Anvil Very Dmg': 'minecraft:damaged_anvil',
    'Double Fern': 'minecraft:large_fern[half=lower]',
    'Double Tall Grass': 'minecraft:tall_grass[half=lower]',
}

# Names for added materials where the block id would clash with an
# existing material's name.
NEW_NAMES = {
    'minecraft:pumpkin': 'Uncarved Pumpkin',
    # 1.12's "smooth" sandstones are now cut sandstone; these are the newer
    # smooth sandstone blocks.
    'minecraft:smooth_sandstone': 'Smoothed Sandstone',
    'minecraft:smooth_red_sandstone': 'Smoothed Red Sandstone',
    # 1.12's "Stone Slab" and "Stone Stairs" were smooth stone and
    # cobblestone; these are the newer plain stone versions.
    'minecraft:stone_slab': 'Plain Stone Slab',
    'minecraft:stone_stairs': 'Plain Stone Stairs',
}

# Blocks with no material: internal blocks the game manages itself.
TECHNICAL = {
    'minecraft:cave_air', 'minecraft:void_air', 'minecraft:moving_piston',
    'minecraft:bubble_column', 'minecraft:frosted_ice', 'minecraft:structure_void',
    'minecraft:jigsaw', 'minecraft:structure_block', 'minecraft:test_block',
    'minecraft:test_instance_block', 'minecraft:light',
}

# Block -> item, where the item is not simply named after the block.
ITEM_FOR_BLOCK = {
    'minecraft:redstone_wire': 'minecraft:redstone',
    'minecraft:tripwire': 'minecraft:string',
    'minecraft:cocoa': 'minecraft:cocoa_beans',
    'minecraft:carrots': 'minecraft:carrot',
    'minecraft:potatoes': 'minecraft:potato',
    'minecraft:beetroots': 'minecraft:beetroot_seeds',
    'minecraft:wheat': 'minecraft:wheat_seeds',
    'minecraft:melon_stem': 'minecraft:melon_seeds',
    'minecraft:attached_melon_stem': 'minecraft:melon_seeds',
    'minecraft:pumpkin_stem': 'minecraft:pumpkin_seeds',
    'minecraft:attached_pumpkin_stem': 'minecraft:pumpkin_seeds',
    'minecraft:sweet_berry_bush': 'minecraft:sweet_berries',
    'minecraft:cave_vines': 'minecraft:glow_berries',
    'minecraft:cave_vines_plant': 'minecraft:glow_berries',
    'minecraft:tall_seagrass': 'minecraft:seagrass',
    'minecraft:big_dripleaf_stem': 'minecraft:big_dripleaf',
    'minecraft:pitcher_crop': 'minecraft:pitcher_pod',
    'minecraft:torchflower_crop': 'minecraft:torchflower_seeds',
    'minecraft:powder_snow': 'minecraft:powder_snow_bucket',
    'minecraft:water_cauldron': 'minecraft:cauldron',
    'minecraft:lava_cauldron': 'minecraft:cauldron',
    'minecraft:powder_snow_cauldron': 'minecraft:cauldron',
    'minecraft:candle_cake': 'minecraft:cake',
    'minecraft:bamboo_sapling': 'minecraft:bamboo',
}

# Natural terrain: what the dungeon finder treats as solid ground.
GROUND_TAGS = ('dirt', 'sand', 'base_stone_overworld', 'terracotta')
GROUND_BLOCKS = {
    'minecraft:grass_block', 'minecraft:podzol', 'minecraft:mycelium', 'minecraft:gravel',
    'minecraft:clay', 'minecraft:mud', 'minecraft:moss_block', 'minecraft:pale_moss_block',
    'minecraft:snow_block', 'minecraft:calcite', 'minecraft:dripstone_block',
    'minecraft:smooth_basalt', 'minecraft:suspicious_gravel', 'minecraft:packed_ice',
    'minecraft:sandstone', 'minecraft:red_sandstone',
}

# Name fragments of blocks vines cannot attach to (not full, solid faces).
NO_VINES = ('air', 'stairs', 'slab', '_wall', 'fence', 'pane', 'door', 'button',
            'pressure_plate', 'sign', 'torch', 'lantern', 'chain', 'carpet', 'rail',
            'sapling', 'flower', 'tulip', 'grass', 'fern', 'bush', 'vine', 'coral',
            'banner', 'head', 'skull', 'candle', 'pot', 'bars', 'glass', 'leaves', 'ladder',
            'lever', 'rod', 'bed', 'cake', 'campfire', 'anvil', 'bell', 'chest', 'hopper',
            'cauldron', 'stand', 'scaffolding', 'snow', 'water', 'lava', 'fire', 'portal',
            'wire', 'kelp', 'seagrass', 'pickle', 'sprouts', 'roots', 'dripleaf', 'azalea',
            'berries', 'petals', 'egg', 'amethyst_cluster', 'bud', 'sculk_vein', 'sensor',
            'shrieker', 'pointed_dripstone', 'frogspawn', 'hanging', 'moss_carpet',
            'leaf_litter', 'eyeblossom', 'cactus', 'crop', 'stem', 'wheat', 'carrots',
            'potatoes', 'beetroots', 'cocoa', 'mushroom', 'web', 'tripwire', 'repeater',
            'comparator', 'daylight', 'piston', 'lily', 'dandelion', 'poppy', 'orchid',
            'allium', 'bluet', 'daisy', 'cornflower', 'lily_of_the_valley', 'rose',
            'lilac', 'peony', 'sunflower', 'barrier', 'end_rod', 'conduit', 'grindstone',
            'lectern', 'stonecutter', 'enchanting_table', 'brewing', 'composter',
            'trial_spawner', 'vault', 'decorated_pot', 'heavy_core', 'shelf', 'golem',
            'firefly', 'cactus_flower', 'spawner', 'beacon', 'ice')

COLORS = [('light_blue', 'BCYAN'), ('light_gray', 'GREY'), ('white', 'WHITE'),
          ('orange', 'YELLOW'), ('magenta', 'BPURPLE'), ('yellow', 'BYELLOW'),
          ('lime', 'BGREEN'), ('pink', 'BRED'), ('gray', 'DGREY'), ('cyan', 'CYAN'),
          ('purple', 'PURPLE'), ('blue', 'BLUE'), ('brown', 'YELLOW'), ('green', 'GREEN'),
          ('red', 'RED'), ('black', 'BLACK'), ('copper', 'YELLOW'), ('deepslate', 'DGREY'),
          ('tuff', 'GREY'), ('mud', 'YELLOW'), ('moss', 'GREEN'), ('cherry', 'BRED'),
          ('mangrove', 'RED'), ('bamboo', 'BYELLOW'), ('pale', 'WHITE'), ('crimson', 'RED'),
          ('warped', 'CYAN'), ('blackstone', 'DGREY'), ('basalt', 'DGREY'), ('quartz', 'WHITE'),
          ('amethyst', 'PURPLE'), ('prismarine', 'CYAN'), ('sculk', 'BLUE'), ('nether', 'RED'),
          ('end', 'BYELLOW'), ('purpur', 'BPURPLE'), ('gold', 'BYELLOW'), ('iron', 'WHITE'),
          ('diamond', 'BCYAN'), ('emerald', 'BGREEN'), ('lapis', 'BLUE'), ('redstone', 'RED')]


def reports(jar):
    tmp = tempfile.mkdtemp(prefix='mcd_reports_')
    subprocess.run(['java', '-DbundlerMainClass=net.minecraft.data.Main', '-jar',
                    os.path.abspath(jar), '--reports', '--output', 'generated'],
                   cwd=tmp, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return os.path.join(tmp, 'generated', 'reports')


def item_stacks(rep):
    d = os.path.join(rep, 'minecraft', 'components', 'item')
    out = {}
    for fn in os.listdir(d):
        with open(os.path.join(d, fn)) as f:
            comps = json.load(f)['components']
        out['minecraft:' + fn[:-5]] = comps.get('minecraft:max_stack_size', 64)
    return out


def block_tags(jar):
    """Expanded vanilla block tags from the data pack inside the server jar."""
    with zipfile.ZipFile(jar) as outer:
        inner_name = next(n for n in outer.namelist()
                          if n.startswith('META-INF/versions/') and n.endswith('.jar'))
        import io
        inner = zipfile.ZipFile(io.BytesIO(outer.read(inner_name)))
    raw = {}
    prefix = 'data/minecraft/tags/block/'
    for n in inner.namelist():
        if n.startswith(prefix) and n.endswith('.json'):
            raw[n[len(prefix):-5]] = json.loads(inner.read(n))['values']

    def expand(tag, seen=()):
        out = set()
        for v in raw.get(tag, []):
            v = v if isinstance(v, str) else v['id']
            if v.startswith('#'):
                t = v[1:].split(':', 1)[-1]
                if t not in seen:
                    out |= expand(t, seen + (tag,))
            else:
                out.add(v)
        return out
    return {t: expand(t) for t in raw}


def item_for(block, items):
    if block in ITEM_FOR_BLOCK:
        return ITEM_FOR_BLOCK[block]
    candidates = [block,
                  block.replace('_wall_', '_').replace('wall_', ''),
                  re.sub(r'_plant$', '', block)]
    if block.startswith('minecraft:potted_'):
        candidates.append('minecraft:flower_pot')
    for c in candidates:
        if c in items:
            return c
    return None


def title(block):
    return ' '.join(w.capitalize() for w in block.split(':', 1)[1].split('_'))


def char_and_color(block):
    name = block.split(':', 1)[1]
    color = next((c for word, c in COLORS if word in name), 'GREY')
    if any(w in name for w in ('torch', 'lantern', 'candle', 'lamp')):
        ch, color = '*', 'BYELLOW'
    elif any(w in name for w in ('stairs', 'slab')):
        ch = '='
    elif any(w in name for w in ('door', 'gate')):
        ch = '+'
    elif any(w in name for w in ('fence', 'wall', 'bars', 'pane')):
        ch = '#'
    else:
        ch = name[0].upper()
    return ch, color


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    legacy = json.load(open(sys.argv[1]))
    jar = sys.argv[2] if len(sys.argv) > 2 else server_jar()
    rep = reports(jar)
    stacks = item_stacks(rep)
    tags = block_tags(jar)
    ground = set(GROUND_BLOCKS)
    for t in GROUND_TAGS:
        ground |= tags[t]

    old = configparser.ConfigParser(strict=False, interpolation=None,
                                    defaults={'blockid': '0', 'datavalue': '0', 'maxstack': '64',
                                              'heightmap': 'False', 'attach_vines': 'True',
                                              'char': ' ', 'color': 'WHITE'})
    old.read(CFG)

    out = [HEADER]
    covered = set()
    used_names = set()
    for sec in old.sections():
        st = OVERRIDES.get(sec) or legacy['%s:%s' % (old.get(sec, 'blockid'), old.get(sec, 'datavalue'))]
        state = BlockState.parse(st)
        covered.add(state.name)
        used_names.add(re.sub(r'\s+', '', sec).lower())
        lines = ['[%s]' % sec, 'state=%s' % state]
        item = item_for(state.name, stacks)
        if item and item != state.name:
            lines.append('item=%s' % item)
        elif not item:
            lines.append('item=none')
        stack = stacks.get(item, 64) if item else 64
        if stack != 64:
            lines.append('maxstack=%d' % stack)
        if old.get(sec, 'heightmap').lower() == 'true':
            lines.append('heightmap=True')
        if old.get(sec, 'attach_vines').lower() == 'false':
            lines.append('attach_vines=False')
        if old.get(sec, 'char') != ' ':
            lines.append('char=%s' % old.get(sec, 'char'))
        if old.get(sec, 'color').upper() != 'WHITE':
            lines.append('color=%s' % old.get(sec, 'color'))
        out.append('\n'.join(lines) + '\n')

    out.append(NEW_HEADER)
    added = 0
    for block in sorted(_BLOCKS):
        if block in covered or block in TECHNICAL:
            continue
        name = NEW_NAMES.get(block) or title(block)
        if re.sub(r'\s+', '', name).lower() in used_names:
            sys.exit('Material name %r for %s clashes with an existing material; '
                     'add it to NEW_NAMES' % (name, block))
        used_names.add(re.sub(r'\s+', '', name).lower())
        lines = ['[%s]' % name, 'state=%s' % BlockState(block)]
        item = item_for(block, stacks)
        if item and item != block:
            lines.append('item=%s' % item)
        elif not item:
            lines.append('item=none')
        stack = stacks.get(item, 64) if item else 64
        if stack != 64:
            lines.append('maxstack=%d' % stack)
        if block in ground:
            lines.append('heightmap=True')
        short = block.split(':', 1)[1]
        if any(w in short for w in NO_VINES):
            lines.append('attach_vines=False')
        ch, color = char_and_color(block)
        lines.append('char=%s' % ch)
        if color != 'WHITE':
            lines.append('color=%s' % color)
        out.append('\n'.join(lines) + '\n')
        added += 1

    with open(CFG, 'w') as f:
        f.write('\n'.join(out))
    print('Converted %d materials and added %d new ones' % (len(old.sections()), added))


HEADER = """# Materials configuration file
#
# Each material is a Minecraft block state, named so configs and code can
# refer to it. The section name is the material's name; in code it is
# available as materials.<Name with spaces removed>.
#
# state = block state, e.g. minecraft:oak_stairs[facing=east,half=top].
#         Properties left out take the block's default values. (Required.)
# item = item id used when the material appears as loot. Defaults to the
#        block's id; "none" if the block has no item.
# maxstack = 64 (largest stack of the item)
# heightmap = False (True: natural ground for terrain height calculations)
# attach_vines = True (vines can attach to this)
# char = (space) (the ASCII character used for terminal maps)
# color = WHITE (colour used for terminal maps -- non-windows only)
#
# Colors may be one of:
#
# BLACK
# DGREY
# RED
# BRED
# GREEN
# BGREEN
# YELLOW
# BYELLOW
# BLUE
# BBLUE
# PURPLE
# BPURPLE
# CYAN
# BCYAN
# GREY
# WHITE
#
# The materials below were MCDungeon's materials for Minecraft 1.12,
# converted to the equivalent Minecraft 26.3 block states.
"""

NEW_HEADER = """
# ---------------------------------------------------------------------------
# Blocks added to Minecraft since 1.12, one material per block in its
# default state. Names follow the block ids.
# ---------------------------------------------------------------------------
"""

if __name__ == '__main__':
    main()
