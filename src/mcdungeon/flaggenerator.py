"""Random banner designs for dungeon flags: a base colour and two or three
layers of (colour, banner pattern id), avoiding colours and patterns that
clash."""

import random

clash = (['pink','blue'],
         ['pink','cyan'],
         ['pink','light_blue'],
         ['pink','green'],
         ['pink','lime'],
         ['pink','orange'],
         ['pink','brown'],
         ['magenta','cyan'],
         ['magenta','light_blue'],
         ['magenta','green'],
         ['magenta','lime'],
         ['magenta','orange'],
         ['cyan','green'],
         ['cyan','lime'],
         ['cyan','orange'],
         ['cyan','purple'],
         ['brown','red'],
         ['yellow','purple'],
         ['purple','green'],
         ['purple','lime'],
         ['purple','red'],
         ['light_blue','lime'],
         ['brown','gray'],
         ['brown','light_gray'])

pattern_clash = (['half_horizontal','half_horizontal_bottom'],
                 ['half_vertical','half_vertical_right'],
                 ['diagonal_left','diagonal_up_right'],
                 ['diagonal_right','diagonal_up_left'],
                 ['flower','creeper'],
                 ['flower','skull'],
                 ['flower','mojang'],
                 ['creeper','skull'],
                 ['creeper','mojang'],
                 ['skull','mojang'],
                 ['straight_cross','stripe_center'],
                 ['straight_cross','stripe_middle'],
                 ['cross','stripe_downleft'],
                 ['cross','stripe_downright'],
                 ['stripe_left','square_top_left'],
                 ['stripe_left','square_bottom_left'],
                 ['stripe_right','square_top_right'],
                 ['stripe_right','square_bottom_right'])

def generateflag():
    colors = ['black','red','green','brown','blue','purple','cyan','light_gray',
              'gray','pink','lime','yellow','light_blue','magenta','orange','white']
              
    # (gradient and gradient_up are left out)
    patterns = ['half_horizontal', 'half_horizontal_bottom', 'half_vertical',
                'half_vertical_right', 'stripe_top', 'stripe_bottom', 'stripe_left',
                'stripe_right', 'diagonal_left', 'diagonal_right', 'diagonal_up_left',
                'diagonal_up_right', 'cross', 'stripe_downleft', 'stripe_downright',
                'straight_cross', 'stripe_center', 'stripe_middle', 'square_top_left',
                'square_bottom_left', 'square_top_right', 'square_bottom_right',
                'triangle_top', 'triangle_bottom', 'rhombus', 'circle', 'triangles_bottom',
                'triangles_top', 'small_stripes', 'border', 'curly_border', 'flower',
                'creeper', 'skull', 'mojang', 'bricks']

    def saferemove(list,item):
        if item in list:
            list.remove(item)

    # Prevent this item, or clashing items from being selected    
    def removeclash(item,list,clashlist,remove_self=True):
        if remove_self:
            saferemove(list,item)
        for c in clashlist:
            if c[0] == item:
                saferemove(list,c[1])
            elif c[1] == item:
                saferemove(list,c[0])

    # Base color of banner
    basecol = random.choice(colors)
    # Prevent this colour, or clashing colours from being selected
    removeclash(basecol,colors,clash)

    # Select first pattern and colour
    patt1 = random.choice(patterns)
    col1 = random.choice(colors)
    # Prevent the next color or pattern from clashing with the last layer
    removeclash(patt1,patterns,pattern_clash)
    removeclash(col1,colors,clash,False)
    # Special case, remove bricks pattern. (Looks bad as upper layers)
    saferemove(patterns,'bricks')
    
    # Select second pattern and colour
    patt2 = random.choice(patterns)
    col2 = random.choice(colors)
    
    # 33% chance of a 3rd patten
    if random.randint(0,2) == 0:
        # Remove clashes from layer 2
        removeclash(patt2,patterns,pattern_clash)
        removeclash(col2,colors,clash,False)
        patt3 = random.choice(patterns)
        col3 = random.choice(colors)
        # Create setttings for pattern flag
        patterns = ([col1,patt1],[col2,patt2],[col3,patt3])
    else:
        patterns = ([col1,patt1],[col2,patt2])
    
    flag = {'base': basecol,
            'patterns': patterns}
    return flag
