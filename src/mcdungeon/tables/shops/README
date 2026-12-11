This folder contains the configuration files for villager shops. These are
generated in the SecretShops type secret rooms.

Shops have a single [shop] section and then one or more [tradeX] sections,
starting from [trade1], [trade2], etc. You can look in the existing trades
to help you create your own, and refer to the below information.

In the shop section, the following values should be set:

Name: This is the name of the shop, which will be displayed on signs.
      Maximum four words, which will appear one per line.
      Each shop keeper has a randomly generated name, you can use {{name}}
      (normal name) or {{name's}} (possessive version) to substitute this
      in to the shop name. e.g. "{{name's}} shop" becomes "Bob's shop"
     
profession: The shopkeeper's villager profession, e.g. minecraft:librarian.
            Also changes the colour scheme of the room:
              farmer, fisherman, shepherd, fletcher       - wood and birch
              librarian, cartographer                     - dark oak
              cleric                                      - acacia and nether brick
              armorer, weaponsmith, toolsmith             - stone brick and granite
              butcher, leatherworker                      - quartz and diorite
              nitwit, mason and others                    - sandstone
              
free_sample: Item to put in the shop sign. Also acts as a freebie for the
             discovering adventurer, e.g. minecraft:wooden_sword
            
You can have as many trade sections as you like. Trades contain the
following:

chance: Percentage chance this trade will appear. 100 will cause the trade
        to always generate
       
max_uses: The number of times this trade can be used before the villager
          restocks it.
         
input: The input item. (What the player pays.) See format below.
input2: (optional) A secondary input item. Normally used for enchanting
        items etc. See format below.
output: The output item. (What the player receives) See format below.
limited: (optional) When True, this trade will never refresh. Use for
         items that should be very rare or unique.
        
Input/Output item format:

    Item[/Item/...][,Item Count][,Enchant Levels]

Examples:
    minecraft:emerald                    # One Emerald
    minecraft:emerald,10                 # Ten Emeralds
    minecraft:emerald/minecraft:diamond  # An Emerald or A Diamond
    minecraft:wooden_sword,1,10          # An enchanted sword
    Potion of Healing                    # A potion from potions.txt

An item is anything you would put in a loot table: a game item by its id,
or a special item by its name. (See the loot tables in configs/default.cfg.)