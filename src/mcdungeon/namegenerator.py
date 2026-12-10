import os
import sys
import random
from mcdungeon import HOME
from mcdungeon.utils import TABLES, weighted_choice
from mcdungeon.namegen import namegen
from mcworld import game

# Name themes for biomes, first match wins
_THEMES = [
    (game.biomes('desert, #is_savanna, #is_badlands'),
     [('egyptian', 50), ('greek', 10), ('roman', 10)]),
    (game.biomes('#is_taiga, snowy_plains, ice_spikes, frozen_ocean, '
                 'deep_frozen_ocean, snowy_beach, grove, snowy_slopes, '
                 'frozen_peaks, jagged_peaks'),
     [('norse', 50), ('elven', 10), ('saxon', 10)]),
    (game.biomes('plains, sunflower_plains, meadow, #is_hill, stony_peaks, '
                 'swamp, mangrove_swamp, stony_shore'),
     [('saxon', 20), ('roman', 10), ('greek', 10)]),
    (game.biomes('#is_forest, cherry_grove'),
     [('elven', 50), ('roman', 10), ('norse', 10)]),
    (game.biomes('#is_jungle'),
     [('mayan', 60), ('elven', 10)]),
    (game.biomes('mushroom_fields'),
     [('welsh', 1)]),
]


class namegenerator:

    def __init__(self, biome, theme=''):
        if theme == '':
            # Get theme from the biome name
            self.theme = self.gettheme(biome)
        else:
            self.theme = theme
        # Choose DICT based on theme
        if (self.theme == 'egyptian'):
            dict = 'egyptian.txt'
            self.titles = ['Pharaoh', 'High Priest', 'Vizier']
        elif (self.theme == 'norse'):
            dict = 'norse.txt'
            self.titles = ['King', 'Queen', 'Jarl', 'Hojfruen']
        elif (self.theme == 'saxon'):
            dict = 'saxon.txt'
            self.titles = ['King', 'Queen', 'Elder']
        elif (self.theme == 'elven'):
            dict = 'elven.txt'
            self.titles = ['King', 'Queen', 'Lord', 'Lady']
        elif (self.theme == 'mayan'):
            dict = 'mayan.txt'
            self.titles = ['Tepal', 'Ajaw']
        elif (self.theme == 'welsh'):
            dict = 'welsh.txt'
            self.titles = ['Y Brenin', 'Y Frenhines']
        elif (self.theme == 'greek'):
            dict = 'greek.txt'
            self.titles = ['King', 'Queen', 'Strategos',
                           'Tyrant', 'Archon']
        elif (self.theme == 'pirate'):
            dict = 'pirate.txt'
            self.titles = ['Captain', 'Captain', 'Commander', 'Black', 
                           'Dread Pirate', 'Mighty Pirate' ]
        elif (self.theme == 'roman'):
            dict = 'roman.txt'
            self.titles = ['Emperor', 'Empress', 'Praetor',
                           'Prefect', 'Consul', 'Magister']

        # Find name dictionaries
        names_dir = os.path.join(TABLES, 'names')
        if os.path.isdir(os.path.join(HOME, names_dir)):
            names_path = os.path.join(HOME, names_dir)
        elif os.path.isdir(names_dir):
            names_path = names_dir
        else:
            sys.exit("Error: Could not find the names folder!")

        # Set up name generator
        self.generator = namegen.NameGen(os.path.join(names_path, dict))

    def gettheme(self, biome):
        # Choose DICT based on biome
        theme_weights = None
        for biomes, weights in _THEMES:
            if biome in biomes:
                theme_weights = weights
                break
        if theme_weights is None:   # The rest. Including rivers, oceans etc
            theme_weights = [('saxon', 10),
                             ('roman', 10),
                             ('greek', 10),
                             ('norse', 10),
                             ('elven', 10)]
        return weighted_choice(theme_weights)

    def genname(self):
        name = self.generator.gen_word(True)    # True indicates a unqiue name
        return name

    def genroyalname(self):
        name = random.choice(self.titles) + ' ' + self.genname()
        return name
