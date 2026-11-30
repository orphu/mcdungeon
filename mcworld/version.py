"""The single Minecraft version mcworld reads and writes.

mcworld targets exactly one game version. World upgrades are one-way, so
worlds saved by other versions are refused rather than half-understood.
To move to a new version, regenerate mcworld/data/blocks.json with
tools/gen_block_data.py, update these constants, and re-run the tests
(including the server-backed ones) against the new server.
"""

from .blocks import TABLE_DATA_VERSION, TABLE_GAME_VERSION

#: Game version mcworld targets.
GAME_VERSION = '26.3'

#: Data version written into every chunk, entity chunk and level.dat.
DATA_VERSION = 5023

assert (TABLE_GAME_VERSION, TABLE_DATA_VERSION) == (GAME_VERSION, DATA_VERSION), \
    'mcworld/data/blocks.json is for %s (%d), but mcworld targets %s (%d)' % (
        TABLE_GAME_VERSION, TABLE_DATA_VERSION, GAME_VERSION, DATA_VERSION)
