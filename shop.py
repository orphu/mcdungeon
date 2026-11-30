import configparser
import os
import sys
import random
from copy import copy

import items
import loottable
from mcworld import game

_shops = []

class ShopInfo(object):
    def __init__(self, name, profession = 'minecraft:nitwit', trades = [], free_sample = 'air',
                 promotext = ''):
        self.name = str(name)
        self.profession = game.check(profession, game.VILLAGER_PROFESSIONS,
                                     'villager profession')
        self.free_sample = free_sample
        self.promotext = promotext
        self.trades = []
        for t in trades:
            self.AddTrade(t)

    def prepareShop(self):
        trades = []
        for t in self.trades:
            if random.randint(1, 100) <= t.chance:
                t.prepareTrade()
                trades.append(t)
        self.trades = trades

    def addTrade(self, trade):
        self.trades.append(trade)

    def __str__ (self):
        return 'Name: %s, Prof: %s, Trades: %s'%(
            self.name,
            self.profession,
            self.trades)
            
class TradeInfo(object):
    def __init__(self, chance, max_uses, output, input, input2 = None, limited = False):
        self.chance = int(chance)
        self.max_uses = int(max_uses)
        self.output = output
        self.input  = input
        self.input2 = input2
        self.limited = limited
        
    def prepareTrade(self):
        self.outputLoot = self.stringToLoot(self.output)
        self.inputLoot  = self.stringToLoot(self.input)
        self.input2Loot = self.stringToLoot(self.input2)

    def stringToLoot(self,inloot):
        if inloot == None:
            return None
        loot = inloot.lower().split(',')
        i = random.choice(loot[0].split('/'))
        item = items.byName(i)
        if item == None:
            sys.exit('%s not found'% i)
        if len(loot) < 2:
            count = 1
        else:
            count = int(loot[1])
        if len(loot) < 3:
            # Magic items carry their own enchantments.
            enchantments = list(item.ench)
        else:
            enchantments = list(loottable.enchant(item, int(loot[2])))
        return loottable.Loot.of(item, count, 0, enchantments)
   
    def __str__ (self):
        return 'Chance: %s, Max U: %d,\nOutput: %s\nInput: %s\nInput2: %s'%(
            self.chance,
            self.max_uses,
            self.output,
            self.input,
            self.input2)

def LoadShop(filename):
    global _shops

    temp = os.path.join(sys.path[0], 'shops', filename)
    try:
        fh = open(temp)
        fh.close
        filename = temp
    except:
        filename = os.path.join('shops', filename)

    parser = configparser.ConfigParser(strict=False)

    #print 'Reading config from', filename, '...'
    try:
        parser.read_file(open(filename))
    except Exception as e:
        print("Failed to read config file!")
        sys.exit(e.message)
    
    name = parser.get('shop', 'name')
    profession = parser.get('shop', 'profession')
    free_sample = parser.get('shop', 'free_sample')
    promotext = parser.get('shop', 'promo_text')
    shop = ShopInfo(name,profession,free_sample=free_sample,promotext=promotext)
    maxtrade = 1
    while (parser.has_section('trade%d' % maxtrade)):
        chance = parser.get('trade%d' % maxtrade, 'chance')
        max_uses = parser.get('trade%d' % maxtrade, 'max_uses')
        input = parser.get('trade%d' % maxtrade, 'input')
        if parser.has_option('trade%d' % maxtrade, 'input2'):
            input2 = parser.get('trade%d' % maxtrade, 'input2')
        else:
            input2 = None
        limited = False
        if parser.has_option('trade%d' % maxtrade, 'limited'):
            limited = parser.get('trade%d' % maxtrade, 'limited')
        output = parser.get('trade%d' % maxtrade, 'output')
        shop.addTrade(TradeInfo(chance,max_uses,output,input,input2,limited=limited))
        maxtrade += 1
    _shops.append(shop)


def Load(dir_shops):
    # Make a list of all the cfg files in the books directory
    if os.path.isdir(os.path.join(sys.path[0], dir_shops)):
        shop_path = os.path.join(sys.path[0], dir_shops)
    elif os.path.isdir(dir_shops):
        shop_path = dir_shops
    else:
        shop_path = ''
    shoplist = []
    if shop_path != '':
        for file in os.listdir(shop_path):
            if str(file.lower()).endswith(".cfg"):
                shoplist.append(file)
    for shop in shoplist:
        LoadShop(shop)
    print('Loaded', len(shoplist), 'shops.')

# A Random shop with random trades
def rollShop():
    shop = copy(random.choice(_shops))
    shop.prepareShop()
    return shop