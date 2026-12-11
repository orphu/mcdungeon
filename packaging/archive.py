"""Packs a PyInstaller build of MCDungeon for download.

    python packaging/archive.py dist/mcdungeon NAME PLATFORM

writes dist/mcdungeon-NAME-PLATFORM.zip (Windows) or .tar.gz (macOS and
Linux, which keeps the executable's permissions), holding one folder,
mcdungeon-NAME, and prints its path.
"""

import os
import sys
import tarfile
import zipfile


def main():
    build, name, platform = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
    top = 'mcdungeon-%s' % name
    base = os.path.join(os.path.dirname(build), '%s-%s' % (top, platform))
    if platform.startswith('win'):
        path = base + '.zip'
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for folder, _, files in os.walk(build):
                for f in sorted(files):
                    full = os.path.join(folder, f)
                    z.write(full, os.path.join(top, os.path.relpath(full, build)))
    else:
        path = base + '.tar.gz'
        with tarfile.open(path, 'w:gz', compresslevel=9) as t:
            t.add(build, arcname=top)
    print(path)


if __name__ == '__main__':
    main()
