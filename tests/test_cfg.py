"""Loading config and shop files: clear errors instead of crashes."""

import subprocess
import sys

from conftest import ROOT


def _run(code):
    proc = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True,
                          text=True, stdin=subprocess.DEVNULL, timeout=120)
    return proc.returncode, proc.stdout + proc.stderr


def test_missing_config_names_the_places_looked():
    code, out = _run('import cfg; cfg.Load("no_such_config.cfg")')
    assert code == 1
    assert 'Traceback' not in out
    assert 'Config file "no_such_config.cfg" not found. Looked for:' in out
    assert 'configs/no_such_config.cfg' in out


def test_unreadable_config_says_why(tmp_path):
    bad = tmp_path / 'bad.cfg'
    bad.write_text('this is not a config file\n')
    code, out = _run('import cfg; cfg.Load(%r)' % str(bad))
    assert code == 1
    assert 'Traceback' not in out
    assert 'Could not read config file %s: File contains no section headers' % bad in out


def test_config_by_path(tmp_path):
    import shutil
    path = tmp_path / 'mine.cfg'
    shutil.copy(str(ROOT + '/configs/default.cfg'), str(path))
    code, out = _run('import cfg; cfg.Load(%r)' % str(path))
    assert code == 0, out
    assert 'Reading config from %s ...' % path in out


def test_bad_shop_file_says_why(tmp_path):
    bad = tmp_path / 'bad.cfg'
    bad.write_text('[shop\nname = x\n')
    code, out = _run('import shop; shop.LoadShop(%r)' % str(bad))
    assert code == 1
    assert 'Traceback' not in out
    assert 'Could not read shop file %s:' % bad in out


def test_shops_load_from_the_folder_listed():
    code, out = _run('import shop; shop.Load("shops"); print(len(shop._shops))')
    assert code == 0, out
    assert int(out.split()[-1]) > 0


def test_unknown_material_says_which_setting(tmp_path):
    with open(ROOT + '/configs/default.cfg') as f:
        text = f.read().replace('\nfloor: stone\n', '\nfloor: Oak Wood Planks\n')
    path = tmp_path / 'old.cfg'
    path.write_text(text)
    code, out = _run('import cfg; cfg.Load(%r)' % str(path))
    assert code == 1
    assert 'Traceback' not in out
    assert "Unknown material 'oak wood planks' for floor" in out
    # The material's current name works
    path.write_text(text.replace('\nfloor: Oak Wood Planks\n', '\nfloor: Oak Planks\n'))
    code, out = _run('import cfg; cfg.Load(%r)' % str(path))
    assert code == 0, out
