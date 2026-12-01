This folder contains the data for custom paintings. Whenever MCDungeon
creates a custom painting as loot, a random painting will be selected from
this folder. If there are no files, a blank map will be substituted.

You can add them to your loot tables with the special item "Custom Painting"

The default paintings provided are public domain works sourced from
Wikipedia (http://en.wikipedia.org/)

There are also two custom made guides, one for brewing and one for building
circles.

You may add your own paintings using the following guide:

    * Paintings consist of two files: A "txt" file containg the painting's
      title and lore text; and a "dat" file containing the actual image.

    * In the txt file, the first line is the title and then one line per
      line of lore text.
      
    * The dat file contains the map data in Minecraft's format. You can
      copy dat files directly from a world's data/minecraft/maps folder
      (one per map, named <map number>.dat). MCDungeon copies each
      painting into the world's map folder once, under the next free map
      number, as a locked map, so the game never redraws it.

The paintings here were converted from Minecraft 1.12 map files by
tools/convert_paintings.py.
