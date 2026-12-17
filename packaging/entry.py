"""The entry point of the PyInstaller build (see mcdungeon.spec)."""

import multiprocessing

from mcdungeon.cli import run

if __name__ == '__main__':
    # MCDungeon's workers fork, which doesn't start the executable again,
    # but this keeps any other start method from rerunning the program.
    multiprocessing.freeze_support()
    run()
