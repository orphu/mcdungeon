#!/usr/bin/env python3
import os
import sys

# Run from anywhere: MCDungeon is in src/, next to this folder.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
size = 16
factor = float(size) * 0.25
i = [' ', '.', ',', 'o', 'O', '@', '#']
from mcdungeon import perlin
pn = perlin.SimplexNoise(256)
for y in range(size):
    for x in range(size):
        print(i[int((pn.noise3(x / factor, 0, y / factor) + 1.0) / 2 * 6)], end=' ')
    print()
