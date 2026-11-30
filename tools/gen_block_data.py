"""Generate mcworld/data/blocks.json from a Minecraft server's data reports.

The table lists every block with its state properties, allowed values and
default state. mcworld uses it to fill in default properties, so that a
palette entry written as just a name ("minecraft:oak_stairs") and one written
with explicit properties compare equal.

Usage:
    python tools/gen_block_data.py [SERVER_JAR]

Runs the server's data generator (``--reports``) in a temporary directory.
"""

import json
import os
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcserver import server_jar  # noqa: E402

OUT = os.path.join(HERE, '..', 'mcworld', 'data', 'blocks.json')


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else server_jar()
    if not jar:
        sys.exit('Server jar not found; pass its path or run tools/fetch_server.py')
    with zipfile.ZipFile(jar) as z:
        version = json.loads(z.read('version.json'))
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['java', '-DbundlerMainClass=net.minecraft.data.Main', '-jar',
                        os.path.abspath(jar), '--reports', '--output', 'generated'],
                       cwd=tmp, check=True, stdout=subprocess.DEVNULL)
        with open(os.path.join(tmp, 'generated', 'reports', 'blocks.json')) as f:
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

    out = {
        'game_version': version['name'],
        'data_version': version['world_version'],
        'blocks': blocks,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w') as f:
        json.dump(out, f, separators=(',', ':'), sort_keys=True)
        f.write('\n')
    print('Wrote %d blocks for %s (data version %d) to %s'
          % (len(blocks), version['name'], version['world_version'], os.path.relpath(OUT)))


if __name__ == '__main__':
    main()
