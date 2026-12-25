"""Lecterns with books: mctags.lectern and Dungeon.addlectern."""

import shutil

import numpy
import pytest

from conftest import FIXTURE

from mcdungeon import materials, mctags  # noqa: E402
from mcdungeon.dungeon import Dungeon  # noqa: E402
from mcdungeon.utils import Vec  # noqa: E402
from mcserver import MinecraftServer  # noqa: E402
from mcworld import BlockState, World  # noqa: E402


def written(pages):
    return mctags.item('written_book', slot=4, components={
        'written_book_content': mctags.written_book('Title', 'Author', pages)})


def test_default_is_an_empty_book_at_the_first_page():
    tag = mctags.lectern((1, 2, 3))
    assert str(tag['id']) == 'minecraft:lectern'
    assert (int(tag['x']), int(tag['y']), int(tag['z'])) == (1, 2, 3)
    assert str(tag['Book']['id']) == 'minecraft:writable_book'
    assert int(tag['Book']['count']) == 1
    assert int(tag['Page']) == 0


def test_written_book_opens_at_the_page_given():
    book = written(['one', 'two', 'three'])
    tag = mctags.lectern((0, 0, 0), book, page=2)
    assert int(tag['Page']) == 1
    assert 'Slot' not in tag['Book']        # an item in a container has one; a lectern's not
    assert 'Slot' in book                   # the caller's tag is left as it was
    assert mctags.book_pages(tag['Book']) == 3


@pytest.mark.parametrize('page, stored', [(0, 0), (-5, 0), (3, 2), (99, 2)])
def test_page_is_kept_within_the_book(page, stored):
    assert int(mctags.lectern((0, 0, 0), written(['a', 'b', 'c']), page)['Page']) == stored


def test_only_books_go_on_a_lectern():
    with pytest.raises(ValueError):
        mctags.lectern((0, 0, 0), mctags.item('diamond'))


def _dungeon():
    d = Dungeon.__new__(Dungeon)
    d.blocks, d.tile_ents = {}, {}
    d.xsize = d.zsize = 1                   # what setblock needs for its heightmap
    d.room_size = 16
    d.heightmap = numpy.zeros((16, 16), dtype=int)
    return d


def test_addlectern_sets_has_book_on_the_lectern_already_there():
    d = _dungeon()
    loc = Vec(3, 4, 5)
    d.setblock(loc, materials.get('minecraft:lectern[facing=east]'))
    d.addlectern(loc, written(['a', 'b']), page=2)
    state = d.blocks[loc].material.with_props(d.blocks[loc].props)
    assert dict(state.properties)['facing'] == 'east'
    assert dict(state.properties)['has_book'] == 'true'
    tag = d.tile_ents[loc]
    assert str(tag['Book']['id']) == 'minecraft:written_book' and int(tag['Page']) == 1


def test_addlectern_places_a_lectern_where_there_is_none():
    d = _dungeon()
    loc = Vec(0, 1, 0)
    d.addlectern(loc, facing='west')
    state = d.blocks[loc].material.with_props(d.blocks[loc].props)
    assert state.name == 'minecraft:lectern'
    assert dict(state.properties)['facing'] == 'west'
    assert dict(state.properties)['has_book'] == 'true'
    assert str(d.tile_ents[loc]['Book']['id']) == 'minecraft:writable_book'


@pytest.mark.server
def test_game_keeps_the_book_and_page(tmp_path):
    """The game loads each lectern's book and page as written, and saves
    them back unchanged."""
    world = str(tmp_path / 'server' / 'world')
    shutil.copytree(FIXTURE, world)
    cases = {
        (0, 100, 0): mctags.lectern((0, 100, 0)),
        (2, 100, 0): mctags.lectern((2, 100, 0), written(['one', 'two', 'three']), 3),
        (4, 100, 0): mctags.lectern((4, 100, 0), written(['only']), 1),
    }
    with World(world) as w:
        for (x, y, z), tag in cases.items():
            w.set_block(x, y, z, BlockState('minecraft:lectern', {'facing': 'north',
                                                                  'has_book': 'true'}))
            w.set_block_entity(tag)
        w.save()
    with MinecraftServer(str(tmp_path / 'server'), level_name='world') as srv:
        srv.command('forceload add 0 0 4 0', timeout=300)
        srv.command('save-all flush', expect=r'Saved the game', timeout=300)
    with World(world, readonly=True) as w:
        for (x, y, z), tag in cases.items():
            assert dict(w.get_block(x, y, z).properties)['has_book'] == 'true'
            back = w.block_entity(x, y, z)
            assert back is not None, (x, y, z)
            assert str(back['Book']['id']) == str(tag['Book']['id'])
            assert int(back['Book'].get('count', 1)) == 1
            assert mctags.book_pages(back['Book']) == mctags.book_pages(tag['Book'])
            assert int(back.get('Page', 0)) == int(tag['Page']), (x, y, z, back)
