"""Convert the painting maps in paintings/ to Minecraft 26.3 map files.

One-time conversion, kept as a record. The 1.12 files held the same colours
(map colours 0-51 mean the same in 26.3), with a numeric dimension and no
DataVersion. Each is rewritten as a locked 26.3 map, as mapstore writes it.

Usage:
    python tools/convert_paintings.py [PAINTINGS_DIR]
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))

import mapstore  # noqa: E402
from mcworld import nbt  # noqa: E402


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'paintings')
    n = 0
    for name in sorted(os.listdir(folder)):
        if name.endswith('.dat'):
            path = os.path.join(folder, name)
            nbt.save(mapstore.painting_map(nbt.load(path)), path)
            n += 1
    print('Converted %d paintings in %s' % (n, folder))


if __name__ == '__main__':
    main()
