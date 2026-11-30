This folder contains the data for customised items. YAML files in this
folder can be referenced in loot tables as file_[filename without extension]
For example, head_notch.yaml would be referenced as file_head_notch.
See default.cfg for more details.

Each custom item is a YAML file containing the NBT of a Minecraft 26.3
item stack. You may add your own files by editing the defaults with a text
editor, taking care to match nbt2yaml's format.
https://pypi.org/project/nbt2yaml/

Items can be very simple, or potentially a very complex tree of values.
The most simple example is a single string tag, called id, holding the
item id:

    ? ''
    : - id: minecraft:diamond

Everything else about the item goes in a "components" compound, keyed by
data component (minecraft:custom_name, minecraft:enchantments,
minecraft:lore, minecraft:profile, minecraft:fireworks and so on). Leave out
count and Slot: MCDungeon sets them. The largest stack MCDungeon makes is
the item's maximum stack size in the game.

For more information on the format of the tags see:
    * https://minecraft.wiki/w/Item_format
    * https://minecraft.wiki/w/Data_component_format

MCDungeon checks each file's item id when it starts and skips files with
unknown ids.

IMPORTANT: If you provide Minecraft with incorrect tags, it can potentially
crash it. Please use this feature with caution.

Packaged Items:
===============
- Items starting with "head_" are the heads of some famous (and not so
  famous) minecrafters.
- Items starting with "firework_" are various pre-created fireworks,
  some using rare crafting materials.
- Items starting "spellbook_" are spellbooks. These are somewhat overpowered,
  so think before adding them.

Hopefully more to come!
