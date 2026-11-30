'''TEMPORARY: 26.3 biome names as Minecraft 1.12 biome ids.

MCDungeon's configs and code still choose themes, landmarks and vegetation
by 1.12 numeric biome id. Until those move to biome names (phase 4 of the
26.3 migration), each modern biome is mapped to the 1.12 id it descends
from, or the closest 1.12 biome for newer ones.

1.12 kept one biome per column; 26.3 keeps them in 4x4x4 cells, and caves
have their own biomes. ``surface_biome_ids`` samples each column at the
surface to match what the 1.12 data described.
'''

import numpy

NAME_TO_ID = {
    'ocean': 0, 'plains': 1, 'desert': 2, 'windswept_hills': 3, 'forest': 4, 'taiga': 5,
    'swamp': 6, 'river': 7, 'nether_wastes': 8, 'the_end': 9, 'frozen_ocean': 10,
    'frozen_river': 11, 'snowy_plains': 12, 'mushroom_fields': 14, 'beach': 16,
    'jungle': 21, 'sparse_jungle': 23, 'deep_ocean': 24, 'stony_shore': 25,
    'snowy_beach': 26, 'birch_forest': 27, 'dark_forest': 29, 'snowy_taiga': 30,
    'old_growth_pine_taiga': 32, 'windswept_forest': 34, 'savanna': 35,
    'savanna_plateau': 36, 'badlands': 37, 'wooded_badlands': 38, 'the_void': 127,
    'sunflower_plains': 129, 'windswept_gravelly_hills': 131, 'flower_forest': 132,
    'ice_spikes': 140, 'old_growth_birch_forest': 155, 'old_growth_spruce_taiga': 160,
    'windswept_savanna': 163, 'eroded_badlands': 165,
    # Ocean variants added in 1.13
    'warm_ocean': 0, 'lukewarm_ocean': 0, 'cold_ocean': 0, 'deep_lukewarm_ocean': 24,
    'deep_cold_ocean': 24, 'deep_frozen_ocean': 10,
    # Newer biomes: closest 1.12 equivalent
    'bamboo_jungle': 21, 'mangrove_swamp': 6, 'meadow': 1, 'cherry_grove': 4,
    'grove': 30, 'snowy_slopes': 12, 'frozen_peaks': 12, 'jagged_peaks': 3,
    'stony_peaks': 3, 'pale_garden': 29, 'dripstone_caves': 1, 'lush_caves': 21,
    'deep_dark': 1, 'soul_sand_valley': 8, 'crimson_forest': 8, 'warped_forest': 8,
    'basalt_deltas': 8, 'small_end_islands': 9, 'end_midlands': 9, 'end_highlands': 9,
    'end_barrens': 9, 'dappled_forest': 4,
}

PLAINS = 1


def legacy_id(name):
    '''1.12 biome id for a biome name (plains if unknown).'''
    return NAME_TO_ID.get(name.split(':', 1)[-1], PLAINS)


def surface_biome_ids(chunk):
    '''A 256-entry array of 1.12 biome ids, one per column (index z*16+x
    like the 1.12 Biomes array), sampled at the surface.'''
    out = numpy.full(256, PLAINS, dtype=numpy.int32)
    try:
        hm = chunk.heightmap('WORLD_SURFACE')
    except KeyError:
        hm = None
    for z in range(16):
        for x in range(16):
            y = int(hm[z, x]) - 1 if hm is not None else chunk.max_y
            y = min(max(y, chunk.min_y), chunk.max_y)
            name = chunk.biome_at(x, y, z)
            if name is not None:
                out[z * 16 + x] = legacy_id(name)
    return out
