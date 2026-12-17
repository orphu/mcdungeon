"""The helpers tools/gen_block_traits.py builds its tables with."""

import conftest  # noqa: F401  (puts tools/ on the path)
from gen_block_traits import by_state, terminal_colour


def _states(**props):
    import itertools
    keys = sorted(props)
    return [{'properties': dict(zip(keys, vals))}
            for vals in itertools.product(*(props[k] for k in keys))]


def test_by_state_uses_the_fewest_properties():
    states = _states(type=['top', 'bottom', 'double'], waterlogged=['true', 'false'])
    common, alts = by_state(states, lambda s: s['properties']['type'] == 'double')
    assert common is False
    assert alts == [({'type': 'double'}, True)]


def test_by_state_same_everywhere():
    states = _states(facing=['north', 'south'])
    assert by_state(states, lambda s: 'x') == ('x', [])


def test_by_state_needs_two_properties():
    states = _states(a=['0', '1'], b=['0', '1'], c=['0', '1'])
    common, alts = by_state(states, lambda s: s['properties']['a'] == s['properties']['b'] == '1')
    assert common is False
    assert alts == [({'a': '1', 'b': '1'}, True)]


def test_terminal_colour():
    assert terminal_colour(0) == 'GREY'                 # the game draws nothing
    assert terminal_colour(0x707070) == 'GREY'          # stone
    assert terminal_colour(0xffffff) == 'WHITE'
    assert terminal_colour(0x191919) == 'BLACK'
    assert terminal_colour(0xff0000) == 'BRED'
    assert terminal_colour(0x7f0000) == 'RED'
    assert terminal_colour(0x7fb238) == 'GREEN'         # grass
    assert terminal_colour(0x4040ff) == 'BBLUE'         # water
