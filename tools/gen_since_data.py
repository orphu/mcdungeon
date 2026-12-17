"""Generate mcworld/data/since.json: the game version each block, block
property and value, item, entity and so on first appeared in.

Pass the server jars of every version from the minimum up to the
recommended one (see mcworld.version), in any order. Only what is newer
than the oldest version is recorded, and only names the newest version
still has. See mcworld/compat.py for the format.

Usage:
    python tools/gen_since_data.py [--out FILE] JAR [JAR ...]
"""

import argparse
import json
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'src')]
from gen_game_data import names_in, run_reports, vanilla_data  # noqa: E402
from mcdungeon import pmeter  # noqa: E402

OUT = os.path.join(HERE, '..', 'src', 'mcworld', 'data', 'since.json')

# Registries whose ids NBT refers to (see mcworld.compat).
REGISTRIES = ('minecraft:item', 'minecraft:entity_type', 'minecraft:block_entity_type',
              'minecraft:mob_effect', 'minecraft:potion', 'minecraft:data_component_type')
# Data pack registries, which registries.json leaves out.
DATA_PACK = ('enchantment', 'painting_variant', 'banner_pattern')


def version_of(jar):
    with zipfile.ZipFile(jar) as z:
        v = json.loads(z.read('version.json'))
    return v['id'], v['world_version']


def contents(jar):
    """(blocks {name: {prop: [values]}}, set of other ids) for one jar."""
    with tempfile.TemporaryDirectory() as tmp:
        rep = run_reports(jar, tmp)
        with open(os.path.join(rep, 'blocks.json')) as f:
            report = json.load(f)
        with open(os.path.join(rep, 'registries.json')) as f:
            registries = json.load(f)
    blocks = {name: info.get('properties') or {} for name, info in report.items()}
    names = set(blocks)
    for r in REGISTRIES:
        names |= set(registries[r]['entries'])
    files = vanilla_data(jar)
    for folder in DATA_PACK:
        names |= set(names_in(files, folder))
    return blocks, names


def since(versions):
    """versions: [(data version, blocks, names)], oldest first."""
    newest_blocks, newest_names = versions[-1][1], versions[-1][2]
    seen_blocks, seen_names = {}, set()     # block -> {prop: set(values)}
    out = {'blocks': {}, 'block_properties': {}, 'block_values': {}, 'names': {}}
    for i, (dv, blocks, names) in enumerate(versions):
        first = i == 0
        for name, props in blocks.items():
            if name not in newest_blocks:
                continue
            known = seen_blocks.get(name)
            if known is None:
                if not first:
                    out['blocks'][name] = dv
                seen_blocks[name] = {k: set(v) for k, v in props.items()}
                continue
            for prop, values in props.items():
                if prop not in newest_blocks[name]:
                    continue
                if prop not in known:
                    out['block_properties'].setdefault(name, {})[prop] = dv
                    known[prop] = set(values)
                    continue
                for v in values:
                    if v not in known[prop] and v in newest_blocks[name][prop]:
                        out['block_values'].setdefault(name, {}).setdefault(prop, {})[v] = dv
                        known[prop].add(v)
        for name in names:
            if name in newest_names and name not in seen_names:
                if not first:
                    out['names'][name] = dv
                seen_names.add(name)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out', default=OUT)
    ap.add_argument('jars', nargs='+')
    args = ap.parse_args()
    jars = sorted(args.jars, key=lambda j: version_of(j)[1])
    names = [list(version_of(jar)) for jar in jars]
    print('Reading %s' % ', '.join('%s (data version %d)' % tuple(n) for n in names))
    versions = []
    pm = pmeter.ProgressMeter()
    pm.init(len(jars), label='Reading servers:')
    for i, (jar, (_, dv)) in enumerate(zip(jars, names)):
        blocks, ids = contents(jar)
        versions.append((dv, blocks, ids))
        pm.update(i + 1)
    pm.set_complete()
    data = {'versions': names}
    data.update(since(versions))
    with open(args.out, 'w') as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write('\n')
    print('Wrote %s: %d blocks, %d block properties, %d other names newer than %s'
          % (args.out, len(data['blocks']), len(data['block_properties']), len(data['names']),
             names[0][0]))


if __name__ == '__main__':
    main()
