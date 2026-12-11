#!/usr/bin/env python3
import os
import sys

# Run from anywhere: MCDungeon is in src/, next to this folder.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import random

from mcdungeon import ruins
from mcdungeon import namegenerator
from mcworld import game

print()
for x in range(50):
    n = namegenerator.namegenerator(random.choice(sorted(game.BIOMES)))
    o = n.genroyalname()
    if o.endswith("s"):
        os = o + "'"
    else:
        os = o + "'s"
    print(random.choice([
        ruins.Blank.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.RuinedFane.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.StepPyramid.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.Barrow.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.EvilRunestones.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.Oasis.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.SquareTower.nameDungeon().format(
            owner=o,
            owners=os
        ),
        ruins.MazeEntrance.nameDungeon().format(
            owner=o,
            owners=os
        ),
    ]))
