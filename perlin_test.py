#!/usr/bin/env python3
size = 16
factor = float(size) * 0.25
i = [' ', '.', ',', 'o', 'O', '@', '#']
import perlin
pn = perlin.SimplexNoise(256)
for y in range(size):
    for x in range(size):
        print(i[int((pn.noise3(x / factor, 0, y / factor) + 1.0) / 2 * 6)], end=' ')
    print()
