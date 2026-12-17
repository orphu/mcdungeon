# PyInstaller spec for MCDungeon. From the repository root:
#
#     pyinstaller --noconfirm --clean packaging/mcdungeon.spec
#
# builds dist/mcdungeon/: the mcdungeon executable, its _internal/ folder
# (Python, numpy, and MCDungeon with its configs, tables and game data),
# and, next to the executable, the files people read and edit (see
# packaging/README.md).

import os
import shutil
import sys

from PyInstaller.utils.hooks import collect_data_files

ROOT = os.path.dirname(SPECPATH)
SRC = os.path.join(ROOT, 'src')
sys.path.insert(0, SRC)

# Everything in the packages that isn't Python: configs/, tables/, the name
# generator's files and mcworld/data/.
datas = collect_data_files('mcdungeon') + collect_data_files('mcworld')

a = Analysis(
    [os.path.join(SPECPATH, 'entry.py')],
    pathex=[SRC],
    datas=datas,
    excludes=['tkinter', 'pytest', 'setuptools', 'pip'],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='mcdungeon',
    console=True,
    icon=os.path.join(SPECPATH, 'mcdungeon.ico'),
)
coll = COLLECT(exe, a.binaries, a.datas, name='mcdungeon')

# The files next to the executable.
dest = os.path.join(DISTPATH, 'mcdungeon')
for name in ('README.md', 'LICENSE', 'CHANGELOG'):
    shutil.copy2(os.path.join(ROOT, name), dest)
shutil.copytree(os.path.join(ROOT, 'example_configs'), os.path.join(dest, 'example_configs'),
                ignore=shutil.ignore_patterns('__pycache__'))
shutil.copytree(os.path.join(ROOT, 'docs'), os.path.join(dest, 'docs'))
os.makedirs(os.path.join(dest, 'configs'), exist_ok=True)
shutil.copy2(os.path.join(SPECPATH, 'configs-README'), os.path.join(dest, 'configs', 'README'))
if sys.platform == 'win32':
    shutil.copy2(os.path.join(SPECPATH, 'launcher.bat'), dest)
elif sys.platform == 'darwin':
    shutil.copy2(os.path.join(SPECPATH, 'launcher.command'), dest)
