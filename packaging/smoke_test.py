"""Tries a PyInstaller build of MCDungeon on the test world.

    python packaging/smoke_test.py dist/mcdungeon

Runs a copy of the build, so the build itself is left as it was. It checks
that the executable starts and knows its version, that a config next to
the executable is used instead of the built-in one, and that it can add a
dungeon (with its HTML map) and a treasure hunt to a copy of
tests/fixtures/world-min, and list them. A missing data file or module
shows up here instead of on someone's computer.
"""

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))

from mcdungeon import __version__  # noqa: E402

FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'world-min')


def run(exe, *args):
    print('$ mcdungeon', ' '.join(args), flush=True)
    proc = subprocess.run([exe] + list(args), stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding='utf-8', errors='replace', timeout=1200)
    out = proc.stdout + proc.stderr
    print(out[-4000:], flush=True)
    if proc.returncode != 0:
        sys.exit('FAILED: exit status %d' % proc.returncode)
    return out


def expect(text, out):
    if text not in out:
        sys.exit('FAILED: expected %r in the output' % text)


def main():
    build = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix='mcd_smoke_') as tmp:
        tmp = os.path.realpath(tmp)     # as the executable reports its folder
        app = os.path.join(tmp, 'mcdungeon')
        shutil.copytree(build, app, symlinks=True)
        exe = os.path.join(app, 'mcdungeon.exe' if os.name == 'nt' else 'mcdungeon')

        out = run(exe, '--version')
        expect(__version__, out)

        if not os.path.isfile(os.path.join(app, 'docs', 'Home.md')):
            sys.exit('FAILED: docs/ is missing from the build')

        # A config next to the executable overrides the built-in one.
        builtin = os.path.join(app, '_internal', 'mcdungeon', 'configs', 'default.cfg')
        override = os.path.join(app, 'configs', 'default.cfg')
        shutil.copy2(builtin, override)

        world = os.path.join(tmp, 'world')
        html = os.path.join(tmp, 'map.html')
        shutil.copytree(FIXTURE, world)

        out = run(exe, 'add', world, '4', '4', '2', '--write', '-s', 'smoke', '--html', html)
        expect('Reading config from %s' % override, out)
        expect('Placed 1 dungeons!', out)
        if not os.path.isfile(html):
            sys.exit('FAILED: no HTML map written')

        out = run(exe, 'addth', world, '2', '3', '--write', '-s', 'smoke')
        out = run(exe, 'list', world)
        expect('Known dungeons on this map:', out)
        expect(__version__, out)
    print('Smoke test passed.')


if __name__ == '__main__':
    main()
