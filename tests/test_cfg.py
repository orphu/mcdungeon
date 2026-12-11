"""Loading config and shop files: clear errors instead of crashes."""

import subprocess
import sys

import pathlib

from conftest import ENV, PACKAGE, ROOT


def _run(code):
    proc = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=ENV, capture_output=True,
                          text=True, stdin=subprocess.DEVNULL, timeout=120)
    return proc.returncode, proc.stdout + proc.stderr


def test_missing_config_names_the_places_looked():
    code, out = _run('from mcdungeon import cfg; cfg.Load("no_such_config.cfg")')
    assert code == 1
    assert 'Traceback' not in out
    assert 'Config file "no_such_config.cfg" not found. Looked for:' in out
    assert 'configs/no_such_config.cfg' in out


def test_unreadable_config_says_why(tmp_path):
    bad = tmp_path / 'bad.cfg'
    bad.write_text('this is not a config file\n')
    code, out = _run('from mcdungeon import cfg; cfg.Load(%r)' % str(bad))
    assert code == 1
    assert 'Traceback' not in out
    assert 'Could not read config file %s: File contains no section headers' % bad in out


def test_config_by_path(tmp_path):
    import shutil
    path = tmp_path / 'mine.cfg'
    shutil.copy(str(PACKAGE + '/configs/default.cfg'), str(path))
    code, out = _run('from mcdungeon import cfg; cfg.Load(%r)' % str(path))
    assert code == 0, out
    assert 'Reading config from %s ...' % path in out


def test_bad_shop_file_says_why(tmp_path):
    bad = tmp_path / 'bad.cfg'
    bad.write_text('[shop\nname = x\n')
    code, out = _run('from mcdungeon import shop; shop.LoadShop(%r)' % str(bad))
    assert code == 1
    assert 'Traceback' not in out
    assert 'Could not read shop file %s:' % bad in out


def test_shops_load_from_the_folder_listed():
    code, out = _run('from mcdungeon import shop; shop.Load("tables/shops"); print(len(shop._shops))')
    assert code == 0, out
    assert int(out.split()[-1]) > 0


def _cfg_with(tmp_path, old, new):
    with open(PACKAGE + '/configs/default.cfg') as f:
        text = f.read()
    assert old in text
    path = tmp_path / 'test.cfg'
    path.write_text(text.replace(old, new))
    return _run('from mcdungeon import cfg; cfg.Load(%r)' % str(path))


def test_unknown_material_says_which_setting(tmp_path):
    # Materials are Minecraft block states, not the old material names.
    code, out = _cfg_with(tmp_path, '\nfloor: minecraft:stone\n', '\nfloor: Oak Planks\n')
    assert code == 1
    assert 'Traceback' not in out
    assert "Bad block 'oak planks' for floor" in out
    code, out = _cfg_with(tmp_path, '\nfloor: minecraft:stone\n',
                          '\nfloor: minecraft:oak_slab[type=sideways]\n')
    assert code == 1
    assert "Bad block 'minecraft:oak_slab[type=sideways]' for floor" in out
    code, out = _cfg_with(tmp_path, '\nwall: meta_stonedungeon\n', '\nwall: meta_marble\n')
    assert code == 1
    assert "Unknown meta material 'meta_marble' for wall" in out
    code, out = _cfg_with(tmp_path, '\nfloor: minecraft:stone\n',
                          '\nfloor: minecraft:oak_slab[type=top]\n')
    assert code == 0, out


def test_unknown_structure_block(tmp_path):
    code, out = _cfg_with(tmp_path, ' minecraft:wall_torch,', ' Wall Torch,')
    assert code == 1
    assert 'Traceback' not in out
    assert "Bad block 'wall torch' in structures" in out



FROZEN = '''import sys
sys.frozen = True
sys.executable = %r
import mcdungeon
'''


def test_frozen_build_prefers_files_next_to_the_executable(tmp_path):
    """In a PyInstaller build, configs and tables in the folder of the
    executable override the built-in ones; the rest still come from the
    bundle."""
    package = pathlib.Path(PACKAGE)
    (tmp_path / 'configs').mkdir()
    (tmp_path / 'configs' / 'default.cfg').write_text(
        (package / 'configs' / 'default.cfg').read_text())
    (tmp_path / 'configs' / 'mine.cfg').write_text('[dungeon]\n')
    (tmp_path / 'tables').mkdir()
    (tmp_path / 'tables' / 'fortunes.txt').write_text('Only this fortune.\n')
    exe = str(tmp_path / 'mcdungeon')
    code, out = _run(FROZEN % exe + '''
from mcdungeon import cfg, cli, find, utils
print('SEARCH', mcdungeon.SEARCH)
print('FORTUNE', utils.random_line_from_file('tables/fortunes.txt'))
print('ITEMS', find('tables/items.txt'))
print('CHOICES', cli.configChoices())
cfg.Load('default.cfg')
''')
    assert code == 0, out
    assert 'SEARCH (%r, %r)' % (str(tmp_path), str(package)) in out
    assert 'FORTUNE Only this fortune.' in out
    assert 'ITEMS %s' % (package / 'tables' / 'items.txt') in out
    choices = eval(out.split('CHOICES ', 1)[1].splitlines()[0])
    assert choices[0] == 'default' and 'mine' in choices and 'hard_mode' in choices
    assert 'Reading config from %s' % (tmp_path / 'configs' / 'default.cfg') in out


def test_unfrozen_search_is_the_package():
    code, out = _run('import mcdungeon; print(mcdungeon.SEARCH)')
    assert code == 0, out
    assert out.strip() == repr((str(PACKAGE),))
