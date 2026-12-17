# Landmarks for Treasure Hunts
# These have location in voxels relative to the parent.position, and live in a single chunk
# y values reversed.  This is so they can utilise the Dungeon.Block functions

import sys
import inspect

from mcdungeon import materials
from mcdungeon import blockprops
from mcdungeon import loottable
from mcdungeon import items
from mcdungeon import cfg
import random
from mcdungeon.utils import *
from mcdungeon import perlin
from mcdungeon import mctags
from mcworld import game

# Biome groups landmarks adapt to
DESERT_BIOMES = game.biomes('desert')
# Where a big dark oak would blend in, so a spruce is planted instead
WOODED_BIOMES = game.biomes('#is_forest, #is_jungle, #is_hill, swamp, mangrove_swamp')

class Clearing(object):
    """A flattened, cleared circle of ground about 12 blocks across.

    The treasure is buried under the middle. Also the base the other
    landmarks build on: for all of them a locked chest is a shulker box, so
    breaking it doesn't spill the loot, and stone parts are weathered stone
    brick, or sandstone in deserts."""
    _name = 'clearing'

    # pos is the corner of the chunk containing the location, ground level,
    # in y-reversed voxels relative to parent.position
    def __init__ (self, parent, pos, biome=None):
        self.parent = parent
        self.pos = pos
        self.chestdesc = 'nowhere'
        self.offset = pos - parent.position
        self.offset.y = -self.offset.y
        self.biome = biome
        self.stone = materials.meta_stonedungeon
        self.stonesteps = materials.get('minecraft:cobblestone_stairs[facing=east]')
        self.stoneslab = materials.get('minecraft:smooth_stone_slab')
        # If we're in a desert biome, change to sandstone
        if biome in DESERT_BIOMES:
            self.stone = materials.get('minecraft:sandstone')
            self.stonesteps = materials.get('minecraft:sandstone_stairs[facing=east]')
            self.stoneslab = materials.get('minecraft:sandstone_slab')
        # If we're in a mesa biome, change to red clay

    def placed(self):
        return [self.pos]

    # return the chest location, so items can be added to it
    def chestplaced(self):
        return [self.chest]

    # update the blocks in the parent object
    # All renders are done relative to the location chunk origin,
    # in y-reversed voxel coordinates!
    def render (self):
        self.addclearing(self.pos+Vec(8,0,8),12)

    # return a string describing this location for use in clues
    def describe (self):
        return "a clearing"

    def placechest(self, pos, tier, name, locked, loot=[], soft=True):
        '''A chest at ``pos``. A locked one is a shulker box instead, so
        that breaking it doesn't spill the treasure: the box drops whole,
        still locked, with everything inside.'''
        if locked:
            self.parent.setblock(pos, materials.get('minecraft:brown_shulker_box[facing=down]'), {'facing': 'up'},
                                 lock=True, soft=soft)
            eid = 'shulker_box'
        else:
            self.parent.setblock(pos, materials.get('minecraft:chest'), lock=True, soft=soft)
            eid = 'chest'
        self.parent.addchest(pos, tier=tier, loot=loot, name=name, lock=locked, eid=eid)

    # Add a chest to this location, with specified loot
    # this should only be called after render()
    def addchest (self, tier=0, name='', locked=None):
        # Add a chest to the map: this is called after rendering
        # only one possible location (at varying depth) in this feature
        # position is y-reversed voxels relative to pos
        self.chest = Vec( 8, random.randint(1,3) , 8 ) + self.offset
        self.chestdesc = "in the middle"
        self.placechest(self.chest, tier, name, locked)

    # add an item to the chest, if one exists
    def addchestitem_tag ( self, item_tag ):
        if self.chest is None:
            self.addchest
        self.parent.addchestitem_tag( self.chest, item_tag )

    # return a string describing where the chest is hidden for use in clues
    def chestlocdesc (self):
        if self.chestdesc is None:
            return 'nowhere'
        return self.chestdesc

    # center is in world voxels 
    def addclearing (self, center, diam, clear_surface=True):
        # flatten a disc of ground, erase any trees
        # centre is in world coordinates
        # identify the ground material at the centre
        try:
            chunk = self.parent.world.get_chunk(center.x>>4, center.z>>4)
            mat = materials.get(chunk.get_block(center.x & 15, center.y, center.z & 15))
        except:
            print('Cannot identify central material')
            mat = materials.get('minecraft:dirt')
        # Now make sure we have something solid
        if mat is None or mat is False or not isinstance(mat, materials.Material):
            print('Center material is %s' % mat)
            mat = materials.get('minecraft:dirt')
        if materials.is_air(mat) or mat.block == materials.get('minecraft:water').block:
            mat = materials.get('minecraft:dirt')
            self.offset.y -= 1
            sel.pos.y += 1
            center.y -= 1

        p0 = Vec(center.x - diam//2 - self.parent.position.x,
                 self.parent.position.y - center.y,
                 center.z - diam//2 - self.parent.position.z ) 
        p1 = p0.trans(diam+1, 0, diam+1)
        # Iterate around the entire disc
        for p in iterate_disc(p0,p1):
            if clear_surface:
                # At least 10 clear blocks above
                # this should delete any trees; there should be nothing above anyway
                for i in range(10):
                    self.parent.setblock(p.up(i),materials.get('minecraft:air'))
            # Set the disc to the base material
            self.parent.setblock(p,mat)
            # In case ground is sloping or has gaps, add underlying blocks
            self.parent.setblock(p.down(1),mat,soft=True)
            self.parent.setblock(p.down(2),mat,soft=True)
            self.parent.setblock(p.down(3),mat,soft=True)

    def addcluechest (self, tier=0, name='', items=[], locked=None):
        # Add a chest to the map: this is called after rendering
        # only one possible location (at varying depth) in this feature
        # position is y-reversed voxels relative to pos
        self.cluechest = Vec( 8, -1 , 8 ) + self.offset
        self.placechest(self.cluechest, tier, name, locked, loot=items)

    def addcluechestitem_tag ( self, item_tag ):
        if self.cluechest is None:
            self.addcluechest
        self.parent.addchestitem_tag( self.cluechest, item_tag )
        
    def spawnerloc ( self ):
        # return offset where spawner should be placed: up is -ve y
        # Note that spawners can only spawn at their own level or 1 above/below
        # in a radius of 4.  Thus, you cannot bury them.
        return Vec(7,-1,7)


# An empty, flat circular area, with a circle of skulls on sticks
# chest can be under the centre of the circle
class CircleOfSkulls(Clearing):
    """A cleared circle ringed by skulls on fence posts.

    The ring is 6 to 10 blocks across. About a third of the posts are bare,
    a rare skull is a wither skeleton skull or a player head, and a few
    torches stand between them. The treasure is buried under the middle."""
    _name = 'circleofskulls'

    # Render relative to TreasureHunt position in y-reversed coords
    def render (self):
        center = self.pos + Vec(8,0,8)
        size = random.randint(6,10)

        # Now need to flatten the circle in case it is on a slope
        # find ground type at centre, and change all heights within circle
        # to be the same, and the same ground type
        # center is ground level.
        self.addclearing(center,size)

        # Create the circle of skulls
        p0 = Vec(center.x - size//2 + 1 - self.parent.position.x,
                 self.parent.position.y - center.y,
                 center.z - size//2 + 1 - self.parent.position.z) 
        p1 = p0.trans(size-1, 0, size-1)
        # Skull block materials. The head type and rotation are block state.
        skulls = (
            (materials.get('minecraft:skeleton_skull'), 100), # Plain Skull
            (materials.get('minecraft:wither_skeleton_skull'), 5),  # Wither Skull
            (materials.get('minecraft:player_head'), 1),  # Steve Head
        )
        counter = 0
        for p in iterate_ellipse(p0, p1):
            if( (p.x + p.z) % 2 == 0 ):
                self.parent.setblock(p.up(1), materials.get('minecraft:oak_fence'))
                # Abort if there is no skull here
                if (random.randint(0,100) < 33):
                    continue
                skull_mat = weighted_choice(skulls)
                rot = random.randint(0,15)
                # Floor-mounted skull; type and rotation are block state
                self.parent.setblock(p.up(2), skull_mat, {'rotation': str(rot)})
                # Only player heads carry data in their block entity. This
                # one has no profile, so it shows the default skin.
                if skull_mat is materials.get('minecraft:player_head'):
                    self.parent.tile_ents[p.up(2)] = get_tile_entity_tags(
                        'skull', Pos=p.up(2))
            elif( random.randint(0,100) < 10 ):
                self.parent.setblock(p.up(1), materials.get('minecraft:torch'))

    def describe (self):
        return "a circle of skulls"

# This class handles the cottage, either occupied, abandoned, or ruined        
class SmallCottage(Clearing):
    """A small, lived-in stone cottage with a spruce roof.

    Inside are a bed, a table, a crafting table, a hearth and torches, and
    a named farmer villager lives there. The treasure is hidden under the
    hearth, the bed or the doorstep, or in the rafters."""
    _name = 'smallcottage'
    _ruined = False
    _abandoned = False
    # randomise NS or EW - to be done
    
    def render (self):
        center = self.pos + Vec(8,0,8)
        size = 12
        self.addclearing(center,size)
		
        # create cottage
        # walls
        for p in iterate_four_walls(Vec(6,0,6), Vec(11,0,10),2):
            self.parent.setblock(self.offset + p, self.stone, soft=False)
        # floor - this seems to not be working?
        for p in iterate_plane(Vec(6,0,6), Vec(11,0,10)):
            self.parent.setblock(self.offset + p, self.stone, soft=False)
        # Gable ends
        self.parent.setblock(self.offset+Vec(6,-3,7),self.stone)
        self.parent.setblock(self.offset+Vec(6,-3,8),self.stone)
        self.parent.setblock(self.offset+Vec(6,-4,8),self.stone)
        self.parent.setblock(self.offset+Vec(6,-3,9),self.stone)
        self.parent.setblock(self.offset+Vec(6,-5,8),self.stone)
        self.parent.setblock(self.offset+Vec(11,-3,7),self.stone)
        self.parent.setblock(self.offset+Vec(11,-3,8),self.stone)
        self.parent.setblock(self.offset+Vec(11,-4,8),self.stone)
        self.parent.setblock(self.offset+Vec(11,-3,9),self.stone)
        # doorway
        self.parent.setblock(self.offset+Vec(9,-1,10),materials.get('minecraft:air'))
        self.parent.setblock(self.offset+Vec(9,-2,10),materials.get('minecraft:air'))
        # window
        self.parent.setblock(self.offset+Vec(7,-2,10),materials.get('minecraft:air'))
        self.parent.setblock(self.offset+Vec(9,-2,6),materials.get('minecraft:air'))
        # fireplace
        self.parent.setblock(self.offset+Vec(6,-1,8),materials.get('minecraft:air'))
        self.parent.setblock(self.offset+Vec(5,-1,8),self.stone)
        self.parent.setblock(self.offset+Vec(5,-2,8),self.stonesteps)

        # add bed
        self.parent.setblock(self.offset+Vec(9 ,-1,7),materials.get('minecraft:red_bed[facing=south]'),{'facing': blockprops.EAST, 'part': 'foot'})
        self.parent.setblock(self.offset+Vec(10,-1,7),materials.get('minecraft:red_bed[facing=south]'),{'facing': blockprops.EAST, 'part': 'head'})
		
        if self._ruined is False:
            # if not ruined, add roof, door and window
            self.parent.setblock(self.offset+Vec(10,-1,9),materials.get('minecraft:crafting_table'))
            self.parent.setblock(self.offset+Vec(7,-2,10),materials.get('minecraft:glass_pane'))
            self.parent.setblock(self.offset+Vec(9,-2,6),materials.get('minecraft:glass_pane'))
            self.parent.setblock(self.offset+Vec(9,-1,10),materials.get('minecraft:oak_door[facing=east,hinge=right]'),blockprops.door(blockprops.NORTH, upper=False, hinge='right'))
            self.parent.setblock(self.offset+Vec(9,-2,10),materials.get('minecraft:oak_door[facing=east,hinge=right]'),blockprops.door(blockprops.NORTH, upper=True, hinge='right'))
            for x in range(6):
                self.parent.setblock(self.offset+Vec(6+x,-3,10),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.NORTH))
                self.parent.setblock(self.offset+Vec(6+x,-4,9),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.NORTH))
                self.parent.setblock(self.offset+Vec(6+x,-3,6),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.SOUTH))
                self.parent.setblock(self.offset+Vec(6+x,-4,7),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.SOUTH))
                self.parent.setblock(self.offset+Vec(6+x,-5,8),materials.get('minecraft:spruce_slab'),soft=False)
            # add table
            self.parent.setblock(self.offset+Vec(8,-1,8),materials.get('minecraft:oak_fence'))
            self.parent.setblock(self.offset+Vec(8,-2,8),materials.get('minecraft:oak_pressure_plate'))

            if self._abandoned is True:
                # if abandoned, add cobwebs (parent function) voxels relative
                self.parent.cobwebs(self.offset + Vec(8,0,8) + Vec(-2,0,2), self.offset + Vec(8,0,8) + Vec(3,-4,-2))
            else:
                # if not abandoned, add torches inside
                self.parent.setblock(self.offset + Vec(8,0,8) + Vec(2,-3,0), materials.get('minecraft:wall_torch'), {'facing': blockprops.WEST})
                self.parent.setblock(self.offset + Vec(8,0,8) + Vec(-1,-3,0), materials.get('minecraft:wall_torch'), {'facing': blockprops.EAST})
                # add villager
                shopkeeper_name = self.parent.namegen.genname()
                pos = self.offset + Vec(8,-1,8)
                tags = get_entity_mob_tags('villager',
                                   Pos=pos,
                                   Profession='farmer',
                                   CustomName=shopkeeper_name)
                self.parent.addentity(tags)
                if self.parent.args.debug:
                    print("Added farmer '%s'" % ( shopkeeper_name ))
        # chimney
        self.parent.setblock(self.offset+Vec(6,-5,8),self.stone)

    def describe (self):
        return "a small cottage"

    def addchest ( self, tier=0, name='', locked=None ):
        _chestpos = [
            ('under the fireplace',Vec(6,1,8)),
            ('under the bed',Vec(10,1,7)),
            ('under the doorstep',Vec(9,1,11)),
        ]
        if self._ruined is False:
            _chestpos.append( ['in the rafters',Vec(10,-4,8)] )
        c = random.choice(_chestpos)
        self.chest = self.offset + c[1]
        self.chestdesc = c[0]
        self.placechest(self.chest, tier, name, locked, soft=False)

    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(10,-1,9)
        self.placechest(self.cluechest, tier, name, locked, loot=items)
     
    def spawnerloc ( self ):
        return Vec( 9, -1, 5 )
		
class AbandonedCottage(SmallCottage):
    """Like SmallCottage, but abandoned and full of cobwebs.

    There is no villager and there are no torches."""
    _name = 'abandonedcottage'
    _abandoned = True

    def spawnerloc ( self ):
        return Vec( 7, -1, 9 )

class RuinedCottage(SmallCottage):
    """Like SmallCottage, but roofless: only the walls, bed and chimney remain.

    The treasure can't be in the rafters."""
    _name = 'ruinedcottage'
    _abandoned = True
    _ruined = True

    def spawnerloc ( self ):
        return Vec( 7, -1, 9 )

class SignPost(Clearing):
    """A lone sign from the dungeon's owner: "- was here - Keep away!"

    The treasure is buried nearby, usually a few steps away in directions
    the clue spells out, occasionally right below the sign."""
    _name = 'signpost'
    
    def render (self):
        # add a signpost at groundlevel
        try:
            chunk = self.parent.world.get_chunk(self.pos.x>>4, self.pos.z>>4)
            mat = materials.get(chunk.get_block(8, self.pos.y, 8))
            if mat is not None and materials.is_air(mat):
                self.parent.setblock(self.offset + Vec(8, 0, 8), self.stone)
        except:
            print('Cannot identify central material')
        self.parent.setblock(self.offset + Vec(8, -1, 8), materials.get('minecraft:oak_sign[rotation=0]'), {'rotation': str(random.randint(0,7))})
        self.parent.addsign(self.offset + Vec(8,-1,8), "", 
            self.parent.owner, 
            '- was here -', 
            'Keep away!')
		
    def describe (self):
        return "a signpost"

    def addchest ( self, tier=0, name='', locked=None ):
        # Add a chest to the map: this is called after rendering
        # only one possible location (at varying depth) in this feature
        # position is y-reversed voxels relative to pos
        if random.randint(0,100) < 5:
            self.chest = self.offset + Vec( 8, random.randint(1,2) , 8 )
            self.chestdesc = "right below"
        else:
            xoff = random.randint(1,6)
            zoff = random.randint(1,6)
            if random.randint(0,1) < 1:
                ew = 'East'
            else:
                ew = 'West'
                xoff = -xoff
            if random.randint(0,1) < 1:
                ns = 'South'
            else:
                ns = 'North'
                zoff = -zoff
            self.chest = self.offset + Vec( 8 + xoff, random.randint(1,2), 8 + zoff )
            self.chestdesc = "%d steps to the %s, then %d steps to the %s" % ( abs(xoff), ew, abs(zoff), ns )
        self.placechest(self.chest, tier, name, locked, soft=False)
    
    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(9,-1,9)
        self.placechest(self.cluechest, tier, name, locked, loot=items, soft=False)

class Monolith(Clearing):
    """A single stone pillar, 8 to 15 blocks tall, on a stepped base.

    Topped with a cobblestone wall post. The treasure is buried below it or
    two blocks to one side."""
    _name = 'monolith'
    
    def render (self):
        # add a monolith
        center = self.pos + Vec(8,0,8)
        size = 3
        self.addclearing(center,size)

        self.parent.setblock(self.offset + Vec(8, -1, 8), self.stone)
        for p in iterate_plane(Vec(7,-1,7), Vec(9,-1,9)):
            self.parent.setblock(self.offset + p, self.stone)
        h = -random.randint(7,14)
        for p in iterate_plane(Vec(8,-2,8), Vec(8,h,8)):
            self.parent.setblock(self.offset + p, self.stone)
        self.parent.setblock(self.offset + Vec(8,-2,7), self.stonesteps,blockprops.stairs(blockprops.SOUTH))
        self.parent.setblock(self.offset + Vec(9,-2,7), self.stonesteps,blockprops.stairs(blockprops.SOUTH))
        self.parent.setblock(self.offset + Vec(7,-2,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(8,-2,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(9,-2,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(7,-2,8), self.stonesteps)
        self.parent.setblock(self.offset + Vec(9,-2,8), self.stonesteps,blockprops.stairs(blockprops.WEST))
        self.parent.setblock(self.offset + Vec(7,-2,7), self.stonesteps,blockprops.stairs(blockprops.SOUTH))
        self.parent.setblock(self.offset + Vec(8,h-1,8), materials.get('minecraft:cobblestone_wall[up=false]'))

    def describe (self):
        return "a monolith"

    def addchest ( self, tier=0, name='', locked=None ):
        # Add a chest to the map: this is called after rendering
        # position is y-reversed voxels relative to pos
        _position = (
            ( 'below', Vec(0,random.randint(1,3),0)),
            ( 'buried to the North', Vec(0,random.randint(1,3),-2)),
            ( 'buried to the South', Vec(0,random.randint(1,3),2)),
            ( 'buried to the East', Vec(2,random.randint(1,3),0)),
            ( 'buried to the West', Vec(-2,random.randint(1,3),0)),
        )
        p = random.choice(_position)
        self.chest = self.offset + Vec( 8, 0 , 8 ) + p[1]
        self.chestdesc = p[0]
        self.placechest(self.chest, tier, name, locked, soft=False)
    
    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(8,-1,6)
        self.placechest(self.cluechest, tier, name, locked, loot=items)
        
    def spawnerloc ( self ):
        return Vec( 8, -1, 6 )


class Memorial(Clearing):
    """A small stone memorial with a framed picture and an "In memory of" sign.

    The picture is one of the custom map paintings, and the sign names it
    and the dungeon's owner. The treasure is buried behind, in front of, or
    to one side of it."""
    _name = 'memorial'
    description = 'a memorial'

    def render (self):
        # add a memorial
        center = self.pos + Vec(8,0,8)
        size = 3
        self.addclearing(center,size)

        self.parent.setblock(self.offset + Vec(8, -4, 8), self.stone)
        for p in iterate_plane(Vec(7,-1,8), Vec(9,-3,8)):
            self.parent.setblock(self.offset + p, self.stone)
        self.parent.setblock(self.offset + Vec(7,-4,8), self.stonesteps)
        self.parent.setblock(self.offset + Vec(9,-4,8), self.stonesteps,blockprops.stairs(blockprops.WEST))
        self.parent.setblock(self.offset + Vec(6,-1,8), self.stonesteps)
        self.parent.setblock(self.offset + Vec(10,-1,8), self.stonesteps,blockprops.stairs(blockprops.WEST))
        self.parent.setblock(self.offset + Vec(6,-1,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(7,-1,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(8,-1,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(9,-1,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset + Vec(10,-1,9), self.stonesteps,blockprops.stairs(blockprops.NORTH))

        picof = 'a picture'
        painting = self.parent.inventory.mapstore.add_painting(random.choice(self.parent.inventory.paintlist))
        picof = painting['components']['minecraft:custom_name']
        # A text component: a plain string or a compound with 'text'.
        picof = str(picof['text']) if isinstance(picof, mctags.Compound) else str(picof)
        self.description = 'a memorial to %s' % ( picof )
        framed_painting = get_entity_other_tags("item_frame",
                                         Pos=self.offset + Vec(8.0,-3,8), # block frame is IN
                                         Facing="S", # 0=south
                                         ItemRotation=0,
                                         ItemTags=painting)
        # Place the item frame.
        self.parent.addentity(framed_painting)

        self.parent.setblock(self.offset + Vec(8,-2,9), materials.get('minecraft:oak_wall_sign'), {'facing': blockprops.SOUTH})
        self.parent.addsign(self.offset + Vec(8,-2,9), 
            'In memory of', 
            picof, 
            '',
            self.parent.owner)

    def describe (self):
        return self.description

    def addchest ( self, tier=0, name='', locked=None ):
        # Add a chest to the map: this is called after rendering
        # position is y-reversed voxels relative to pos
        _position = (
            ( 'buried behind', Vec(0,random.randint(1,3),-1)),
            ( 'buried in front', Vec(0,random.randint(1,3),2)),
            ( 'buried to the right', Vec(3,random.randint(1,3),0)),
            ( 'buried to the left', Vec(-3,random.randint(1,3),0)),
        )
        p = random.choice(_position)
        self.chest = self.offset + Vec( 8, 0 , 8 ) + p[1]
        self.chestdesc = p[0]
        self.placechest(self.chest, tier, name, locked)
    
    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(8,-1,7)
        self.placechest(self.cluechest, tier, name, locked, loot=items)

    def spawnerloc ( self ):
        return Vec( 7, -1, 7 )

# An empty, flat circular area, with a circle of mushrooms
# chest can be under the centre of the circle
class FairyRing(Clearing):
    """A cleared circle ringed by red and brown mushrooms.

    The ring is 6 to 10 blocks across, with a few gaps. The treasure is
    buried under the middle."""
    _name = 'fairyring'

    # Render relative to TreasureHunt position in y-reversed coords
    def render (self):
        center = self.pos + Vec(8,0,8)
        size = random.randint(6,10)
        # Now need to flatten the circle in case it is on a slope
        self.addclearing(center,size)
                
        # Create the circle of shrooms
        p0 = Vec(center.x - size//2 + 1 - self.parent.position.x,
                 self.parent.position.y - center.y,
                 center.z - size//2 + 1 - self.parent.position.z) 
        p1 = p0.trans(size-1, 0, size-1)
        _mush = (
            (materials.get('minecraft:red_mushroom'), 5),
            (materials.get('minecraft:brown_mushroom'), 1),
        )
        for p in iterate_ellipse(p0, p1):
            # Abort if there is no shroom here
            if (random.randint(0,100) < 20):
                continue
            Shroom = weighted_choice(_mush)
            self.parent.setblock(p.up(1), Shroom)
                
    def describe (self):
        return "a fairy ring"

class FlowerGarden(Clearing):
    """A round garden, 10 to 14 blocks across, thick with flowers.

    Mostly tall flowers (sunflowers, lilacs, rose bushes and peonies), with
    dandelions, poppies, tulips and the odd mushroom. The treasure is
    buried under the middle."""
    _name = 'flowergarden'

    # Render relative to TreasureHunt position in y-reversed coords
    def render (self):
        center = self.pos + Vec(8,0,8)
        size = random.randint(10,14)
        # Now need to flatten the circle in case it is on a slope
        self.addclearing(center,size)

        # Create the flower garden
        p0 = Vec(center.x - size//2 + 1 - self.parent.position.x,
                 self.parent.position.y - center.y,
                 center.z - size//2 + 1 - self.parent.position.z) 
        p1 = p0.trans(size-1, 0, size-1)
        _flowers = (
            (materials.get('minecraft:sunflower'), 20),
            (materials.get('minecraft:lilac'), 10),
            (materials.get('minecraft:rose_bush'), 10),
            (materials.get('minecraft:peony'), 10),
            (materials.get('minecraft:dandelion'), 5),
            (materials.get('minecraft:poppy'), 5),
            (materials.get('minecraft:red_tulip'), 2),
            (materials.get('minecraft:orange_tulip'), 2),
            (materials.get('minecraft:white_tulip'), 2),
            (materials.get('minecraft:pink_tulip'), 2),
            (materials.get('minecraft:red_mushroom'), 1),
        )
        for p in iterate_disc(p0, p1):
            self.parent.setblock(p,materials.get('minecraft:dirt'),lock=True)
            # Abort if there is no flower here
            if (random.randint(0,100) < 10):
                continue
            flower = weighted_choice(_flowers)
            self.parent.setblock(p.up(1), flower)
            # Double-height plants need their upper half too
            if 'half' in flower.state.props:
                self.parent.setblock(p.up(2), flower, {'half': 'upper'})

    def describe (self):
        return "a flower garden"

class Well(Clearing):
    """A stone well with a little spruce roof, hiding a secret room.

    Partway down the water-filled shaft, wall signs hold back the water
    from a small torch-lit chamber beside it. The treasure may be in that
    room, in the roof, at the bottom of the well, or buried nearby."""
    _name = 'well'	
    _description = "a well"    
    # The well has a hidden secret room down under the water, using wallsigns 
    # to hold the water back.  Chest may be in room, or in roof, or at
    # bottom of well, or buried nearby.  Should we put something interesting
    # into the room, like a horde of silverfish or a zombie, or a spawner?
    def render (self):
        center = self.pos + Vec(8,0,8)
        size = 6
        self.addclearing(center,size)
		
        # well - remember +ve Y is down
        for i in range(-1,7):
          for x in range(7,10):
            for z in range(7,10):
              self.parent.setblock(self.offset+Vec(x,i,z),self.stone, soft=False)
        for i in range(0,6):
          self.parent.setblock(self.offset+Vec(8,i,8),materials.get('minecraft:water'), soft=False)
        # mouth
        self.parent.setblock(self.offset+Vec(8,-1,8),materials.get('minecraft:air'))
        # secret room
        for p in iterate_hollow_cube(self.offset+Vec(4,5,6),self.offset+Vec(7,2,9)):
          self.parent.setblock(p,self.stone)
        for p in iterate_cube(self.offset+Vec(5,4,7),self.offset+Vec(6,3,8)):
          self.parent.setblock(p,materials.get('minecraft:air'))
        self.parent.setblock(self.offset + Vec(5,4,8), materials.get('minecraft:torch'))
                
        # secret door
        self.parent.setblock(self.offset+Vec(7,3,8),materials.get('minecraft:oak_wall_sign'),{'facing': blockprops.NORTH})
        self.parent.setblock(self.offset+Vec(7,4,8),materials.get('minecraft:oak_wall_sign'),{'facing': blockprops.NORTH})
        self.parent.addsign(self.offset+Vec(7,3,8), "", 
            self.parent.owner, 
            "- was here -", 
            "Keep away!")
        self.parent.addsign(self.offset+Vec(7,4,8), "", 
            "Secret", 
            "Treasure", 
            "Room")
        # roof
        self.parent.setblock(self.offset+Vec(7,-2,8),materials.get('minecraft:oak_fence'))
        self.parent.setblock(self.offset+Vec(9,-2,8),materials.get('minecraft:oak_fence'))
        for x in range(7,10):
            self.parent.setblock(self.offset+Vec(x,-3,7),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.SOUTH))
            self.parent.setblock(self.offset+Vec(x,-3,9),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.NORTH))
            self.parent.setblock(self.offset+Vec(x,-4,8),materials.get('minecraft:spruce_slab'))
        self.parent.setblock(self.offset+Vec(7,-3,8),materials.get('minecraft:spruce_planks'))
        self.parent.setblock(self.offset+Vec(9,-3,8),materials.get('minecraft:spruce_planks'))
        
        _descs = ( 
            'a well',
            'a well',
            'an old well',
            'a deep well',
            'a source of water',
            'Jack and Jill\'s bane',
        )
        self._description = random.choice(_descs)
    
    def describe (self):
        return self._description

    def addchest ( self, tier=0, name='', locked=None ):
        _chestpos = (
            ('in the roof',Vec(0,-3,0)),
            ('at the bottom of the well',Vec(0,6,0)),
            ('buried to the east',Vec(2,1,0)),
            ('down the well',Vec(-3,3,-1)),
            ('in a hidden room down the well',Vec(-3,3,-1)),
            ('in my secret room',Vec(-3,3,-1)),
        )
        c = random.choice(_chestpos)
        self.chest = self.offset + c[1] + Vec(8,0,8)
        self.chestdesc = c[0]
        self.placechest(self.chest, tier, name, locked, soft=False)

    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(6,-1,8)
        self.placechest(self.cluechest, tier, name, locked, loot=items, soft=False)

    def spawnerloc ( self ):
        return Vec( 6, -1, 6 )

        
class Forge(Clearing):
    """A blacksmith's stone forge with a spruce roof and a fenced yard.

    It has a lava-filled forge, an anvil, a crafting table and torches, and
    a named armorer villager works there. The treasure is hidden under the
    anvil, the forge or the crafting table, or in the rafters."""
    # This is similar to the Cottage
    _name = 'forge'
    _ruined = False
    _abandoned = False
    
    def render (self):
        center = self.pos + Vec(8,0,8)
        size = 12
        self.addclearing(center,size)
		
        # create forge
        # walls
        for p in iterate_plane(Vec(6,-1,6), Vec(6,-3,10)):
            self.parent.setblock(self.offset + p, self.stone, soft=False)
        for p in iterate_plane(Vec(11,-1,6), Vec(11,-3,10)):
            self.parent.setblock(self.offset + p, self.stone, soft=False)
        for p in iterate_plane(Vec(7,-1,6), Vec(10,-3,6)):
            self.parent.setblock(self.offset + p, self.stone, soft=False)
        # doorway
        self.parent.setblock(self.offset+Vec(11,-1,8),materials.get('minecraft:air'))
        self.parent.setblock(self.offset+Vec(11,-2,8),materials.get('minecraft:air'))
        # floor 
        for p in iterate_plane(Vec(6,0,6), Vec(11,0,10)):
            self.parent.setblock(self.offset + p, self.stone, soft=False)
        # forge
        self.parent.setblock(self.offset+Vec(8,-1,7),self.stonesteps,blockprops.stairs(blockprops.WEST))
        self.parent.setblock(self.offset+Vec(8,-1,8),self.stonesteps,blockprops.stairs(blockprops.NORTH))
        self.parent.setblock(self.offset+Vec(7,-1,8),self.stonesteps,blockprops.stairs(blockprops.NORTH))
		
        if self._ruined is False:
            # if not ruined, add table and roof
            self.parent.setblock(self.offset+Vec(10,-1,10),materials.get('minecraft:crafting_table'))
            for x in range(6):
                self.parent.setblock(self.offset+Vec(6+x,-4,10),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.NORTH))
                self.parent.setblock(self.offset+Vec(6+x,-4,6),materials.get('minecraft:spruce_stairs[facing=east]'),blockprops.stairs(blockprops.SOUTH))
                for i in range(3):
                    self.parent.setblock(self.offset+Vec(6+x,-5,7+i),materials.get('minecraft:spruce_slab'),soft=False)
            for i in range(3):
                self.parent.setblock(self.offset+Vec(6,-4,7+i),materials.get('minecraft:spruce_planks'),soft=False)
                self.parent.setblock(self.offset+Vec(11,-4,7+i),materials.get('minecraft:spruce_planks'),soft=False)
            # add table
            self.parent.setblock(self.offset+Vec(7,-1,10),materials.get('minecraft:oak_fence'))
            self.parent.setblock(self.offset+Vec(7,-2,10),materials.get('minecraft:oak_pressure_plate'))
            # add door
            self.parent.setblock(self.offset+Vec(11,-1,8),materials.get('minecraft:oak_door[facing=east,hinge=right]'),blockprops.door(blockprops.WEST, upper=False, hinge='left'))
            self.parent.setblock(self.offset+Vec(11,-2,8),materials.get('minecraft:oak_door[facing=east,hinge=right]'),blockprops.door(blockprops.WEST, upper=True, hinge='left'))
            # Add fence
            self.parent.setblock(self.offset+Vec(6,-1,11),materials.get('minecraft:oak_fence'))
            self.parent.setblock(self.offset+Vec(11,-1,11),materials.get('minecraft:oak_fence'))
            for i in range(6,12):
                self.parent.setblock(self.offset+Vec(i,-1,12),materials.get('minecraft:oak_fence'))
            self.parent.setblock(self.offset+Vec(9,-1,12),materials.get('minecraft:oak_fence_gate[facing=south]'))

            if self._abandoned is True:
                # if abandoned, add cobwebs (parent function) voxels relative
                self.parent.cobwebs(self.offset + Vec(7,-1,7), self.offset + Vec(10,-4,10))
                # obsidian in forge
                self.parent.setblock(self.offset+Vec(7,-1,7),materials.get('minecraft:obsidian'))
                # anvil
                self.parent.setblock(self.offset+Vec(9,-1,7),materials.get('minecraft:chipped_anvil'),{'facing': blockprops.WEST})
            else:
                # if not abandoned, add torches inside
                self.parent.setblock(self.offset + Vec(10,-3,10), materials.get('minecraft:wall_torch'), {'facing': blockprops.WEST})
                self.parent.setblock(self.offset + Vec(7,-3,10), materials.get('minecraft:wall_torch'), {'facing': blockprops.EAST})
                # lava in forge
                self.parent.setblock(self.offset+Vec(7,-1,7),materials.get('minecraft:lava'))
                # anvil
                self.parent.setblock(self.offset+Vec(9,-1,7),materials.get('minecraft:anvil[facing=south]'),{'facing': blockprops.WEST})
                # add villager
                villager_name = self.parent.namegen.genname()
                pos = self.offset + Vec(9,-1,9)
                tags = get_entity_mob_tags('villager',
                                   Pos=pos,
                                   Profession='armorer',
                                   CustomName=villager_name)
                self.parent.addentity(tags)
                if self.parent.args.debug:
                    print("Added blacksmith '%s'" % ( villager_name ))
        else:
            # obsidian in forge
            self.parent.setblock(self.offset+Vec(7,-1,7),materials.get('minecraft:obsidian'))
            # anvil
            self.parent.setblock(self.offset+Vec(9,-1,7),materials.get('minecraft:damaged_anvil'),{'facing': blockprops.WEST})

    def describe (self):
        return "a blacksmith's forge"

    def addchest ( self, tier=0, name='', locked=None ):
        _chestpos = [
            ('under the anvil',Vec(9,1,7)),
            ('under the crafting table',Vec(10,1,10)),
            ('under the forge',Vec(7,1,7)),
        ]
        if self._ruined is False:
            _chestpos.append( ['in the rafters',Vec(10,-4,9)] )
        c = random.choice(_chestpos)
        self.chest = self.offset + c[1]
        self.chestdesc = c[0]
        self.placechest(self.chest, tier, name, locked, soft=False)

    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(10,-1,7)
        self.placechest(self.cluechest, tier, name, locked, loot=items)

    def spawnerloc ( self ):
        return Vec( 9, -1, 5 )

class AbandonedForge(Forge):
    """Like Forge, but abandoned: no villager or torches, and cobwebs inside.

    The forge holds obsidian instead of lava, and the anvil is chipped."""
    _name = 'abandonedforge'
    _ruined = False
    _abandoned = True

    def spawnerloc ( self ):
        return Vec( 7, -1, 9 )

class RuinedForge(Forge):
    """Like Forge, but roofless and stripped bare.

    Only the walls, a cold obsidian forge and a damaged anvil remain, so
    the treasure can't be in the rafters."""
    _name = 'ruinedforge'
    _ruined = True
    _abandoned = True

    def spawnerloc ( self ):
        return Vec( 7, -1, 9 )

class Graveyard(Clearing):
    """A fenced graveyard of about ten graves.

    Each grave has a headstone of stone, quartz, obsidian or wood, a coffin
    under gravel (red sand in deserts) and often a potted flower; most have
    a "Here lies" sign with a name. A few plots are empty or dug open. The
    treasure lies in one of the named graves."""
    _name = 'graveyard'
    _graves = []
    # We build several graves.  Use the 1.8 json-style sign labels to
    # make a grave marker show the current player's name.
    # Each grave fits in a 3x3 block, with the sign facing East
    # Only add to the _graves array if we can hide a chest here
    def add_grave( self, pos ):
        # 10% chance of a vacant plot
        if random.randint(0,100) < 10:
            return
        # Randomise name of grave
        _grave_name = [
            (self.parent.namegen.genname(), 100), 
            ("unknown miner", 5),  
            ("Steve", 1),  
            ("Herobrine", 1),  
        ]
        grave_name = weighted_choice(_grave_name)
        # Different materials: red sandstone is 1.8 only
        mtype = random.randint(1,4)
        if mtype==0:
            stone = materials.get('minecraft:red_sandstone')
            steps = materials.get('minecraft:red_sandstone_stairs[facing=east]')
            slab  = materials.get('minecraft:red_sandstone_slab')
        elif mtype==1:
            stone = materials.get('minecraft:chiseled_quartz_block')
            steps = materials.get('minecraft:quartz_stairs[facing=east]')
            slab  = materials.get('minecraft:quartz_slab')  
        elif mtype==2:
            stone = materials.get('minecraft:obsidian')
            steps = self.stonesteps
            slab  = self.stoneslab
        elif mtype==3:
            stone = materials.get('minecraft:oak_planks')
            steps = materials.get('minecraft:oak_stairs[facing=east]')
            slab  = materials.get('minecraft:oak_slab')
        else:
            stone = self.stone
            steps = self.stonesteps
            slab  = self.stoneslab

        # What material do we fill the grave with?
        if self.biome in DESERT_BIOMES:
            dirt = materials.get('minecraft:red_sand')
        else:
            dirt = materials.get('minecraft:gravel')

        # Different gravestone designs
        gtype = random.randint(0,4)
        if gtype==0:
            self.parent.setblock(self.offset + pos + Vec(0,-1,1), steps)
        elif gtype==1:
            self.parent.setblock(self.offset + pos + Vec(0,-1,1), stone)
            self.parent.setblock(self.offset + pos + Vec(0,-2,1), stone)
        elif gtype==2:
            self.parent.setblock(self.offset + pos + Vec(0,-1,1), stone)
            self.parent.setblock(self.offset + pos + Vec(0,-2,1), materials.get('minecraft:oak_fence'))                  
        elif gtype==3:
            self.parent.setblock(self.offset + pos + Vec(0,-1,1), stone)
            self.parent.setblock(self.offset + pos + Vec(0,-2,1), slab)
        else:
            self.parent.setblock(self.offset + pos + Vec(0,-1,1), stone)
    
        # Grave itself
        if random.randint(0,100) < 5:
            # open grave
            self.parent.setblock(self.offset + pos + Vec(1,0,1), materials.get('minecraft:air'), soft=False)
            self.parent.setblock(self.offset + pos + Vec(1,1,1), materials.get('minecraft:air'), soft=False)
            self.parent.setblock(self.offset + pos + Vec(2,0,1), materials.get('minecraft:air'), soft=False)
            self.parent.setblock(self.offset + pos + Vec(2,1,1), materials.get('minecraft:air'), soft=False)
        else:
            # dirt
            self.parent.setblock(self.offset + pos + Vec(1,0,1), dirt, soft=False)
            self.parent.setblock(self.offset + pos + Vec(2,0,1), dirt, soft=False)
            # coffin
            self.parent.setblock(self.offset + pos + Vec(1,1,1), materials.get('minecraft:oak_planks'), soft=False)
            self.parent.setblock(self.offset + pos + Vec(2,1,1), materials.get('minecraft:oak_planks'), soft=False)
            # flower on grave
            if random.randint(0,100) < 50:
                flowers = ("minecraft:poppy", "minecraft:blue_orchid", "minecraft:allium", "minecraft:azure_bluet",
                           "minecraft:red_tulip", "minecraft:orange_tulip", "minecraft:white_tulip", "minecraft:pink_tulip",
                           "minecraft:oxeye_daisy", "minecraft:dandelion", "minecraft:dead_bush", "minecraft:air")
                self.parent.setblock(self.offset + pos + Vec(2,-1,1), materials.get('minecraft:flower_pot'))
                self.parent.addflowerpot(self.offset + pos + Vec(2,-1,1),
                                         plant=random.choice(flowers))

        # marker: same graves are unmarked
        if random.randint(0,100)>5:
            self._graves.append( [ grave_name, pos + Vec(0,1,1) ] )
            self.parent.setblock(self.offset + pos + Vec(1,-1,1), materials.get('minecraft:oak_wall_sign'), {'facing': blockprops.EAST})
            self.parent.addsign(self.offset + pos + Vec(1,-1,1), 
			    'Here lies', 
			    grave_name, 
			    "R.I.P.",
			    '')
        
    def render (self):
        # add a graveyard
        center = self.pos + Vec(8,0,8)
        size = 14
        self.addclearing(center,size)
        
        for x in range(5,13,4):
            for z in range(4,14,2):
                self.add_grave(Vec(x,0,z))
        for p in iterate_four_walls(self.offset + Vec(3,-1,3), self.offset + Vec(13,-1,14), 0):
            self.parent.setblock(p, materials.get('minecraft:oak_fence'))
        self.parent.setblock(self.offset+Vec(13,-1,9), materials.get('minecraft:oak_fence_gate[facing=south]'),{'facing': blockprops.EAST})

    def describe (self):
        return "a graveyard"

    def addchest ( self, tier=0, name='', locked=None ):
        # position is y-reversed voxels relative to pos
        if self._graves == []:
            # unlikely, but there may be no (named) graves
            self.chest = self.offset + Vec(8,1,8)
            self.chestdesc = "buried in the middle of the graveyard"
        else:
            p = random.choice(self._graves)
            self.chest = self.offset + p[1]
            self.chestdesc = "sleeping with the body of %s" % ( p[0] )
        self.placechest(self.chest, tier, name, locked)
    
    def addcluechest ( self, tier=0, name='', items=[], locked=None ):
        self.cluechest = self.offset + Vec(12,-1,8)
        self.placechest(self.cluechest, tier, name, locked, loot=items)

    def spawnerloc ( self ):
        return Vec( 8, -1, 8 )
        
class BigTree(Clearing):
    """Open ground planted with four saplings that grow into a giant tree.

    The tree is a dark oak, or a spruce in forests, jungles, hills and
    swamps so that it stands out. The treasure is buried among the roots."""
    _name = 'bigtree'
    _treetype = ""
    
    # Render relative to TreasureHunt position in y-reversed coords
    def render (self):
        # We set 4 spaces of earth in the middle.  Clear the sky above,
        # and plant 4 saplings there to grow.
        # Only DarkOak, JungleTree and Spruce can make a big tree this way
        sapling = materials.get('minecraft:dark_oak_sapling')
        self._treetype = "dark oak "
        # Should select a different tree if necessary to make it NOT
        # match the biome.
        if self.biome in WOODED_BIOMES:
            # in jungle, or oak forest
            sapling = materials.get('minecraft:spruce_sapling')
            self._treetype = "spruce "

        for x in range(-1,3):
            for z in range(-1,3):
                self.parent.setblock(self.offset+Vec(8+x,0,8+z), materials.get('minecraft:dirt'), lock=True)
                self.parent.setblock(self.offset+Vec(8+x,-1,8+z), materials.get('minecraft:air'))
        
        # Set the growth stage to 1 so it grows very soon: when the other
        # conditions are met (space above and to the side, light level) the
        # tree will grow.
        for x in range(0,2):
            for z in range(0,2):
                self.parent.setblock(self.offset+Vec(8+x,-1,8+z), sapling, {'stage': '1'}, lock=True, soft=False)

        # Need to clear a 4x4 space, 16 spaces above the ground.
        for i in range(2,17):
            for x in range(-1,3):
                for z in range(-1,3):
                    self.parent.setblock(self.offset+Vec(8+x,-i,8+z), materials.get('minecraft:air'))

    def addchest (self, tier=0, name='', locked=None):
        # Add a chest to the map: this is called after rendering
        # only one possible location (at varying depth) in this feature
        # position is y-reversed voxels relative to pos
        self.chest = Vec(random.randint(7,10),random.randint(1,3),random.randint(7,10)) + self.offset
        self.chestdesc = "in the roots"
        self.placechest(self.chest, tier, name, locked)

    def addcluechest (self, tier=0, name='', items=[], locked=None):
        # Add a chest to the map: this is called after rendering
        # only one possible location in this feature
        # position is y-reversed voxels relative to pos
        # Not too close to the tree or it will not grow
        self.cluechest = Vec( 6, -1 , 7 ) + self.offset
        self.placechest(self.cluechest, tier, name, locked, loot=items)
                
    def describe (self):
        return "a large "+self._treetype+"tree"

    def spawnerloc ( self ):
        return Vec( 6, -1, 9 )
        
# ----------------------------------------------------------------------------

# Catalog the features we know about. 
_landmarks = {}
# List of classes in this module.
for name, obj in inspect.getmembers(sys.modules[__name__], inspect.isclass):
    # Only count the ones that are subclasses of landmarks.Blank
    if issubclass(obj, Clearing):
        _landmarks[obj._name] = obj

def new (name, parent, pos, biome=None):
    '''Return a new instance of the feature of a given name. Supply the parent
    treasurehunt object.'''
    if name in list(_landmarks.keys()):
        return _landmarks[name](parent,pos,biome)
    return Clearing(parent,pos,biome)

def pickLandmark(thunt, pos,
             landmark_list=None,
             default='clearing'):
    '''Returns a pointer to a landmark instance given the current set. Landmarks
    will be chosen from a weighted list based on cfg.master_landmarks, with a
    fall back to Basic. Pass the location position as a parameter'''
    landmarks = thunt.landmarks
    if (landmark_list is None):
        # Identify biome of this chunk
        # print 'identify biome for %d, %d' % ( thunt.position.x + pos.x, thunt.position.z + pos.z )
        biome = thunt.world.read_chunk(pos.x >> 4, pos.z >> 4).surface_biome()
        # do we have a special landmark list for this biome, or take default list?
        try:
            landmark_list = weighted_shuffle(cfg.master_landmarks[biome])
        except KeyError:
            landmark_list = weighted_shuffle(cfg.default_landmarks)
        if thunt.args.debug:
            print("\nLandmark biome is %s" % biome)
    else:
        biome = None
        landmark_list = weighted_shuffle(landmark_list)
    name = ''
    # Cycle through the weighted shuffled list of names.
    # Some landmarks are not valid in certain biomes
    # take the first valid one we find
    while (len(landmark_list) and name == ''):
        newlm = landmark_list.pop()
        # If the name doesn't really exist, ignore it.
        if newlm not in _landmarks:
            continue
        name = newlm

    # If we didn't find a candidate, fall back to basic.
    if name == '':
        name = default
    # print 'picked:', name
    # Return the landmark instance 
    return new(name, thunt, pos, biome)
