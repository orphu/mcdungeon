#!/usr/bin/env python3
"""MCDungeon wrapper

    python3 mcdungeon.py add WORLD 4 4 3
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'src'))

if __name__ == '__main__':
    from mcdungeon.cli import run
    run()
else:
    del sys.modules[__name__]
    import mcdungeon  # noqa: E402, the package in src/
    sys.modules[__name__] = mcdungeon
