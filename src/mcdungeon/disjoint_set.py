# A simple disjoint set ADT which uses path compression on finds
# to speed things up
#
# Borrowed from:
# http://pixelenvy.ca/wa/ca_cave.html


def _is_parent(value):
    '''Stored values are either a negative int rank (for a root) or the
    parent element. Python 2 compared any number as smaller than any object,
    so the original "value > 0" check was True for non-numeric elements such
    as Vec; keep that behaviour explicitly.'''
    if isinstance(value, (int, float)):
        return value > 0
    return True


def _less(a, b):
    '''a < b as Python 2 compared the stored values: numbers (ranks) are
    less than other objects (parents), which are not less than each
    other.'''
    a_num = isinstance(a, (int, float))
    b_num = isinstance(b, (int, float))
    if a_num and b_num:
        return a < b
    return a_num and not b_num


class DisjointSet:
    size = 0

    def __init__(self):
        self.__items = {}

    def union(self, root1, root2):
        if _less(self.__items[root2], self.__items[root1]):
            self.__items[root1] = root2
        else:
            if self.__items[root1] == self.__items[root2]:
                self.__items[root1] -= 1

            self.__items[root2] = root1

    def find(self, x):
        try:
            while _is_parent(self.__items[x]):
                x = self.__items[x]

        except KeyError:
            self.__items[x] = -1

        return x

    def split_sets(self):
        sets = {}
        j = 0

        for j in list(self.__items.keys()):
            root = self.find(j)

            if _is_parent(root):
                if root in sets:
                    members = sets[root]
                    members.append(j)

                    sets[root] = members
                else:
                    sets[root] = [j]

        return sets

    def dump(self):
        sets = self.split_sets()
        for k, v in list(sets.items()):
            print(k)
            for l in v:
                print('\t', l)
