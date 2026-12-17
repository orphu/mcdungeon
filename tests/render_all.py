"""Generate dungeons and treasure hunts until every room, hall, hall trap,
floor, feature, ruin, landmark and shop MCDungeon has has been rendered
at least once.

    python tests/render_all.py WORLD REPORT.json

It writes a config that offers every class (tests/test_render_all.py
documents which go in which section), then runs ``mcdungeon.py add`` and
``addth`` in this process with two changes:

* The weighted choices prefer what has not been rendered yet: of the
  items a choice is offered, those still wanted come first, the least
  picked of them first. (Items no category wants, such as mobs and loot,
  are chosen as usual.)
* Generation stops as soon as everything wanted has been rendered.

REPORT.json records, for each category, the names MCDungeon has
(``known``) and the names it rendered (``rendered``).
"""

import atexit
import collections
import importlib
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.chdir(ROOT)

from mcdungeon import cfg  # noqa: E402
from mcdungeon import features  # noqa: E402
from mcdungeon import floors  # noqa: E402
from mcdungeon import hall_traps  # noqa: E402
from mcdungeon import halls  # noqa: E402
from mcdungeon import landmarks  # noqa: E402
from mcdungeon import cli  # noqa: E402
from mcdungeon import rooms  # noqa: E402
from mcdungeon import ruins  # noqa: E402
from mcdungeon import shop  # noqa: E402
from mcdungeon import utils  # noqa: E402
from mcdungeon.dungeon import Dungeon  # noqa: E402
from mcdungeon.treasure_hunt import TreasureHunt  # noqa: E402

REGISTRIES = {
    'rooms': rooms._rooms,
    'halls': halls._halls,
    'hall_traps': hall_traps._hall_traps,
    'floors': floors._floors,
    'features': features._features,
    'ruins': ruins._ruins,
    'landmarks': landmarks._landmarks,
}

# Ruins that make a dungeon's entrance (the rest stand over other rooms):
# those named for it, and those the default config uses for it.
def _default_entrances():
    parser = cfg._Parser()
    parser.read(os.path.join(ROOT, 'src', 'mcdungeon', 'configs', 'default.cfg'), encoding='utf-8')
    return {name.lower() for s in parser.sections()
            if s == 'entrances' or s.startswith('entrances.')
            for name, _ in parser.items(s)}


ENTRANCE_RUINS = sorted(n for n in ruins._ruins
                        if 'entrance' in n or n in _default_entrances())

# Rooms other rooms place as their parts: never chosen themselves.
PART_ROOMS = ('blank', 'blankstairwell', 'cblank', 'circularpitbottom', 'circularpitmid',
              'pitbottom', 'pitmid')

rendered = collections.defaultdict(set)
shops_known = sorted({s.name for s in shop._shops} if shop._shops else set())


def config_sections():
    """The class sections of the config, every class weighted 1."""
    def names(reg, test=lambda c: True):
        return sorted(n for n, c in reg.items() if test(c))
    return {
        'rooms': names(rooms._rooms, lambda c: not (c._is_treasureroom
                                                    or c._name in PART_ROOMS)),
        'treasure rooms': names(rooms._rooms, lambda c: c._is_treasureroom),
        'halls': names(halls._halls, lambda c: c._name != 'blank'),
        'hall traps': names(hall_traps._hall_traps),
        'floors': names(floors._floors),
        'features': names(features._features,
                          lambda c: not (c._is_secret or c._is_stairwell
                                         or c._name == 'entrance')),
        'stairwells': names(features._features, lambda c: c._is_stairwell),
        'secret rooms': names(features._features, lambda c: c._is_secret),
        'ruins': [n for n in names(ruins._ruins) if n not in ENTRANCE_RUINS],
        'entrances': ENTRANCE_RUINS,
        'landmarks': names(landmarks._landmarks),
    }


def write_config(path):
    """configs/default.cfg with the class sections replaced, and the
    biome-specific entrances and landmarks removed so every biome uses
    them all. Secret rooms go wherever they fit."""
    parser = cfg._Parser()
    parser.read(os.path.join(ROOT, 'src', 'mcdungeon', 'configs', 'default.cfg'), encoding='utf-8')
    for s in parser.sections():
        if s.startswith('entrances.') or s.startswith('landmarks.'):
            parser.remove_section(s)
    for section, names in config_sections().items():
        if parser.has_section(section):
            parser.remove_section(section)
        parser.add_section(section)
        for n in names:
            parser.set(section, n, '1')
    parser.set('dungeon', 'secret_rooms', '100')
    # Written by hand: ConfigParser.write refuses keys with a colon in them
    # (item ids, as in the loot tables) from Python 3.14. _Parser reads
    # "key: value" back, splitting at the first ": ".
    with open(path, 'w', encoding='utf-8') as f:
        for section in parser.sections():
            f.write('[%s]\n' % section)
            for key in parser.options(section):
                value = parser.get(section, key, raw=True)
                f.write('%s: %s\n' % (key, value.replace('\n', '\n\t')))
            f.write('\n')


def missing():
    out = {cat: set(reg) - rendered[cat] for cat, reg in REGISTRIES.items()}
    out['shops'] = set(shops_known) - rendered['shops']
    return out


# Classes that render others: wanted until those have been rendered too.
# (A pit only reaches down through a middle level now and then.)
PARTS = {
    'pit': ('rooms', ('pitmid', 'pitbottom')),
    'circularpit': ('rooms', ('circularpitmid', 'circularpitbottom')),
    'secretshop': ('shops', None),     # None: all of them
}


def wanted(name):
    """Whether some category still wants ``name`` rendered."""
    name = str(name).lower()
    miss = missing()
    if name in PARTS:
        category, parts = PARTS[name]
        if miss[category] if parts is None else miss[category] & set(parts):
            return True
    return any(name in names for names in miss.values())


# --- biased choices ---

_picks = collections.Counter()
_weighted_choice = utils.weighted_choice
_weighted_shuffle = utils.weighted_shuffle


def _key(items, item):
    # Count picks per list, so a name shared by two lists (the forge
    # feature and landmark) is counted for each separately.
    return (tuple(sorted(str(i).lower() for i, _ in items)), str(item).lower())


def _wanted_items(items):
    out = [i for i, w in items if int(w) > 0 and wanted(i)]
    random.shuffle(out)
    return sorted(out, key=lambda i: _picks[_key(items, i)])


def weighted_choice(items):
    items = list(items)
    want = _wanted_items(items)
    item = want[0] if want else _weighted_choice(items)
    _picks[_key(items, item)] += 1
    return item


def weighted_shuffle(items):
    """Shuffled, as utils.weighted_shuffle; the wanted items last (the
    callers pop from the end), the least picked of them last of all."""
    items = list(items)
    want = _wanted_items(items)
    rest = [i for i in _weighted_shuffle(items) if i not in want]
    return rest + list(reversed(want))


def roll_shop():
    unused = [s for s in shop._shops if s.name not in rendered['shops']]
    picked = random.choice(unused or shop._shops)
    rendered['shops'].add(picked.name)
    s = shop.copy(picked)
    s.prepareShop()
    return s


def _install_choices():
    for mod in list(sys.modules.values()):
        if getattr(mod, 'weighted_choice', None) is _weighted_choice:
            mod.weighted_choice = weighted_choice
        if getattr(mod, 'weighted_shuffle', None) is _weighted_shuffle:
            mod.weighted_shuffle = weighted_shuffle
    shop.rollShop = roll_shop


# --- recording ---

def _record(category, cls):
    original = cls.__dict__['render']

    def render(self, *args, **kwargs):
        rendered[category].add(type(self)._name)
        return original(self, *args, **kwargs)
    cls.render = render


def _install_recorders():
    for category, reg in REGISTRIES.items():
        classes = {c for c in reg.values()}
        for c in list(classes):
            for base in c.__mro__:
                if 'render' in base.__dict__:
                    classes.add(base)
        for c in classes:
            if 'render' in c.__dict__:
                _record(category, c)


def _stop_when_done(cls, categories):
    """Stop generating once ``categories`` are all rendered. Until then,
    seed each one (mcdungeon.py seeds only a single dungeon or hunt), so
    the run is the same every time."""
    original = cls.generate
    count = [0]

    def generate(self, *args, **kwargs):
        if not any(missing()[c] for c in categories):
            return False
        count[0] += 1
        self.args.seed = 'render-all-%s-%d' % (cls.__name__, count[0])
        random.seed(self.args.seed)     # for the search for a place, too
        return original(self, *args, **kwargs)
    cls.generate = generate


def main(world, report):
    shop.Load(os.path.join(utils.TABLES, 'shops'))
    global shops_known
    shops_known = sorted({s.name for s in shop._shops})
    shop._shops.clear()       # mcdungeon.py loads them again from the config

    def write_report():
        with open(report, 'w') as f:
            json.dump({'known': dict({c: sorted(r) for c, r in REGISTRIES.items()},
                                     shops=shops_known),
                       'rendered': {c: sorted(r) for c, r in rendered.items()},
                       'config': config_sections()},
                      f, indent=1, sort_keys=True)
    atexit.register(write_report)

    config = os.path.join(os.path.dirname(os.path.abspath(report)), 'render_all.cfg')
    write_config(config)
    _install_choices()
    _install_recorders()
    _stop_when_done(Dungeon, [c for c in missing() if c != 'landmarks'])
    _stop_when_done(TreasureHunt, ['landmarks'])

    runs = (
        ['add', world, '4', '4', '4', '-n', '-1'],
        ['addth', world, '2', '6', '-n', '-1'],
    )
    cli.load()
    for run in runs:
        # cfg.Load falls back on its own module's values, which the last
        # load replaced: start each run from cfg's defaults.
        importlib.reload(cfg)
        sys.argv = ['mcdungeon.py'] + run + ['-c', config, '--write', '--workers', '1']
        cli.args = cli.parseArgs()
        cli.main()


if __name__ == '__main__':
    main(*sys.argv[1:])
