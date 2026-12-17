This folder contains the data for custom spawners. The .snbt files in this
folder can be referenced as spawner types in dungeon config files. See
default.cfg for more details.

Each custom spawner is an SNBT file holding the NBT of a Minecraft 26.3
spawner block entity. You may add your own files with a text editor.

SNBT is the text form of NBT that Minecraft's commands use (as in
/give and /summon). Compound tags are written {key: value, ...} and lists
[a, b, ...]. Numbers take a suffix for their type: 1b (byte), 2s (short),
3 (int), 4L (long), 1.5f (float), 2.5 or 2.5d (double). Text goes in
quotes, and keys need quotes when they hold a colon ("minecraft:lore").
Spaces and line breaks are ignored outside quotes.

Spawners can be very simple, or potentially a very complex tree of values.
The most simple example is a SpawnData compound holding the entity to
spawn:

    {SpawnData: {entity: {id: "minecraft:zombie"}}}

SpawnPotentials lists several entities to choose from, each with a weight.
The id, x, y and z tags are unnecessary as they are added by MCDungeon, as
are any spawn timing tags you leave out.

For more information on the format of the tags see:
    * https://minecraft.wiki/w/Monster_Spawner#Block_data
    * https://minecraft.wiki/w/Entity_format

The .snbt files in this folder can be referenced in mob tables as
"file_[filename without extension]" For example, "Angrypig.snbt" would be
referenced as "file_Angrypig". See default.cfg for more details.

IMPORTANT: If you provide Minecraft with incorrect tags, it can potentially
crash it. Please use this feature with caution.

Packaged Spawners:
==================
Angrypig: A zombified piglin that has already been aggroed.
Catling: Skeletons with ocelot masks wielding tipped arrows
         with postive effects.
Chargedcreeper: Creeper with the lightning strike charge effect.
CustomKnight: Zombie with full suit of armour and strength.
Herobrine: You really don't want to meet this guy.
Multi_creeper: Spawns charged creepers 20% of the time. Normal creepers
               the rest of the time.
Multi_monster: Equal random chance of Zombie, Skeleton, Creeper or spider.
Multi_skeleton: Spawns wither skeletons 20% of the time. Normal skeletons
                the rest of the time.
Multi_zombie: Spawns zombie with strength and speed skeletons 20% of the time.
              Normal skeletons the rest of the time.
Silverfish_Swarm: A swarm of 5 silverfish.
Skeleton_Armored_Axe_Iron: Skeleton with an iron axe.
Skeleton_Armored_Sword_Iron: Skeleton with an iron sword.
Skeleton_Armored_Sword_Leather: Skeleton with an iron sword and leather armour.
Skeleton_Pumpkin: A tough skeleton with a pumpkin on his head so
                  that he can be in the sun.
Skeleton_Tipped_Arrow: Skeletons wielding various tipped arrows.
Zombie_Fast: Zombie with speed potion effect.
Zombie_Pumpkin: A strengthened zombie wearing a pumpkin on his head so
                that he can be in the sun.
Zombie_Strong: Zombie with strength potion effect.
Zombie_Sword_Helmet: A zombie with a sword and helmet.

Husks, strays and zombie villagers are ordinary mobs: use husk, stray and
zombie_villager in mob tables.
