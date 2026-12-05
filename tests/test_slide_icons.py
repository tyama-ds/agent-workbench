"""The built-in line icons.

An icon is named, not fetched: it is drawn from a small set that is part of the program, as shapes of the deck
(lines and outlines a person can recolour in PowerPoint), in the colour asked for. No picture and no file from
anywhere is involved.
"""
import sys
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches, Pt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import drawing, icons, slides
from workbench.harness import HarnessError, PathHarness, ToolExecutor

UNIT = Inches(1) / 120
GROUP = 6


def tools_for(tmp_path):
    return ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))


def write(tools, path, shapes, **more):
    return tools._execute('pptx_write', {'path': str(path), 'expected_sha256': 'missing', 'theme': 'paper',
                                         'slides': [{'title': 'Icons', 'title_shown': False, 'shapes': shapes}], **more})


def named(slide):
    return {shape.name: shape for shape in slide.shapes}


def place(shape):
    return tuple(round(value / UNIT) for value in (shape.left, shape.top, shape.width, shape.height))


def line_colours(group):
    return {str(shape.line.color.rgb) for shape in group.shapes if shape.line.fill.type is not None}


def test_every_icon_is_drawn_as_shapes_and_nothing_is_fetched(tmp_path):
    assert len(icons.NAMES) == len(set(icons.NAMES)) >= 60 and all(name == name.lower() and ' ' not in name for name in icons.NAMES)
    for name in icons.NAMES:
        source = icons.svg(name, '2563EB')
        # What an icon is made of is in the program: no address, no reference, no picture, no script, no text.
        assert not any(word in source.lower() for word in ('http', 'href', '<image', '<script', '<use', '<text', 'url(', '<!')), name
    half = len(icons.NAMES) // 2
    shapes = [{'type': 'grid', 'x': 40, 'y': top, 'w': 1520, 'h': 400, 'columns': 11,
               'shapes': [{'type': 'icon', 'id': name, 'name': name} for name in names]}
              for top, names in ((40, icons.NAMES[:half]), (460, icons.NAMES[half:]))]
    result = write(tools_for(tmp_path), tmp_path / 'deck.pptx', shapes)
    assert 'to_fix' not in result
    deck = Presentation(tmp_path / 'deck.pptx')
    found = named(deck.slides[0])
    for name in icons.NAMES:
        group = found[name]
        assert group.shape_type == GROUP and len(group.shapes) >= 1, name
        assert all(shape.shape_type != 13 for shape in group.shapes), name                   # no picture among them
        assert group.width > 0 and group.height > 0, name
    # The deck holds no picture at all: an icon is lines, not an image.
    assert not [part for part in deck.part.package.iter_parts() if '/media/' in str(part.partname)]


def test_an_icon_is_square_where_it_is_put_and_has_the_colour_asked_for(tmp_path):
    shapes = [{'type': 'icon', 'id': 'plain', 'name': 'target', 'x': 100, 'y': 200, 'w': 120},
              {'type': 'icon', 'id': 'red', 'name': 'target', 'x': 400, 'y': 200, 'h': 240, 'color': 'DC2626'},
              {'type': 'icon', 'id': 'second', 'name': 'target', 'x': 800, 'y': 200, 'w': 120, 'h': 120, 'color': 'accent2'},
              {'type': 'icon', 'id': 'wide', 'name': 'target', 'x': 1000, 'y': 500, 'w': 400, 'h': 120}]
    result = write(tools_for(tmp_path), tmp_path / 'deck.pptx', shapes)
    assert 'to_fix' not in result
    found = named(Presentation(tmp_path / 'deck.pptx').slides[0])
    palette = slides.THEMES['paper']
    assert line_colours(found['plain']) == {palette['accent'].upper()}                       # left out: the theme's accent
    assert line_colours(found['red']) == {'DC2626'}
    assert line_colours(found['second']) == {palette['accent2'].upper()}
    # "target" is three rings in the middle three quarters of its square.
    assert place(found['plain']) == (115, 215, 90, 90)
    assert place(found['red']) == (430, 230, 180, 180)                                       # a height alone: that large
    assert place(found['wide']) == (1155, 515, 90, 90)                                       # in a wider place: in its middle
    # The rings are lines with nothing inside; the dot in the middle is filled, in the same colour.
    rings = sorted(found['red'].shapes, key=lambda shape: -shape.width)
    assert [shape.fill.type for shape in rings] == [5, 5, 1] and str(rings[2].fill.fore_color.rgb) == 'DC2626'


def test_the_lines_grow_with_the_icon_unless_a_width_is_given(tmp_path):
    shapes = [{'type': 'icon', 'id': 'small', 'name': 'clock', 'x': 100, 'y': 200, 'w': 96},
              {'type': 'icon', 'id': 'large', 'name': 'clock', 'x': 400, 'y': 200, 'w': 384},
              {'type': 'icon', 'id': 'thin', 'name': 'clock', 'x': 900, 'y': 200, 'w': 384, 'line_width': 1.5}]
    write(tools_for(tmp_path), tmp_path / 'deck.pptx', shapes)
    found = named(Presentation(tmp_path / 'deck.pptx').slides[0])
    width = {name: {shape.line.width for shape in found[name].shapes} for name in ('small', 'large', 'thin')}
    assert all(len(found) == 1 for found in width.values())
    small, large, thin = (next(iter(width[name])) for name in ('small', 'large', 'thin'))
    assert abs(large - 4 * small) <= 8                                                       # four times the icon, four times the line
    assert abs(small - Pt(1.8 * 96 / 24 * 72 / 120)) <= 8                                    # 1.8 of the 24 the icon is drawn on
    assert abs(thin - Pt(1.5)) <= 8


def test_icons_stand_in_rows_and_take_lines_and_arranging_like_other_shapes(tmp_path):
    shapes = [{'type': 'row', 'x': 100, 'y': 100, 'w': 900, 'h': 200, 'gap': 0,
               'shapes': [{'type': 'icon', 'id': 'one', 'name': 'target'}, {'type': 'icon', 'id': 'two', 'name': 'target'},
                          {'type': 'rect', 'id': 'box', 'text': 'Goal'}]},
              {'type': 'icon', 'id': 'a', 'name': 'target', 'x': 100, 'y': 500, 'w': 120},
              {'type': 'icon', 'id': 'b', 'name': 'target', 'x': 500, 'y': 530, 'w': 120},
              {'type': 'connector', 'from': 'a', 'to': 'b'}]
    result = write(tools_for(tmp_path), tmp_path / 'deck.pptx', shapes)
    assert 'to_fix' not in result
    found = named(Presentation(tmp_path / 'deck.pptx').slides[0])
    one, two = place(found['one']), place(found['two'])
    assert one[2:] == two[2:] == (150, 150) and one[1] == two[1] == 125                      # square, in the middle of a 300 x 200 cell
    assert one[0] == 100 + 75 and two[0] == 400 + 75
    # With arrange the two loose icons come into one line, and the connector between them is straight.
    path = tmp_path / 'lined.pptx'
    tools = tools_for(tmp_path)
    result = tools._execute('pptx_write', {'path': str(path), 'expected_sha256': 'missing', 'theme': 'paper', 'slides': [
        {'title': 'Icons', 'title_shown': False, 'shapes': shapes[1:], 'arrange': [{'align': 'middle', 'shapes': ['a', 'b']}]}]})
    assert 'to_fix' not in result
    slide = Presentation(path).slides[0]
    found = named(slide)
    a, b = place(found['a']), place(found['b'])
    assert a[1] == b[1] and a[0] == 115 and b[0] == 515
    lines = [shape for shape in slide.shapes if shape.shape_type == 9]
    assert len(lines) == 1 and lines[0].height <= 1
    assert round(lines[0].left / UNIT) == a[0] + a[2] and round((lines[0].left + lines[0].width) / UNIT) == b[0]


@pytest.mark.parametrize('shape, said', [
    ({'type': 'icon', 'name': 'unicorn', 'x': 0, 'y': 0, 'w': 100}, 'one of: user, users, building'),
    ({'type': 'icon', 'x': 0, 'y': 0, 'w': 100}, 'an icon needs name'),
    ({'type': 'icon', 'name': 'http://example.com/a.svg', 'x': 0, 'y': 0, 'w': 100}, 'an icon needs name'),
    ({'type': 'icon', 'name': 'user'}, 'needs x, y and w'),
    ({'type': 'icon', 'name': 'user', 'x': 0, 'y': 0, 'w': 100, 'color': 'none'}, 'an icon needs a colour'),
    ({'type': 'icon', 'name': 'user', 'x': 0, 'y': 0, 'w': 100, 'text': 'Me'}, 'text'),
    ({'type': 'icon', 'name': 'user', 'x': 0, 'y': 0, 'w': 100, 'line_width': 0}, 'line_width'),
])
def test_what_is_not_an_icon_is_refused_with_what_would_be(tmp_path, shape, said):
    with pytest.raises(HarnessError) as caught:
        write(tools_for(tmp_path), tmp_path / 'deck.pptx', [shape])
    assert said in str(caught.value)
    assert not (tmp_path / 'deck.pptx').exists()


def test_the_model_is_told_the_names(tmp_path):
    assert 'icon {name, x, y, w, color}' in slides.PPTX_WRITE_DESCRIPTION
    assert all(name in slides.PPTX_WRITE_DESCRIPTION for name in icons.NAMES)
    assert 'icon' in drawing.TYPES_TEXT and 'a set of line icons is built in' in slides.SLIDES_POLICY
    assert '  ' not in slides.SLIDES_POLICY                                                  # the sentences still join cleanly


def test_an_icon_is_changed_and_taken_away_by_its_id(tmp_path):
    tools, path = tools_for(tmp_path), tmp_path / 'deck.pptx'
    result = write(tools, path, [{'type': 'icon', 'id': 'mark', 'name': 'target', 'x': 100, 'y': 200, 'w': 120},
                                 {'type': 'icon', 'id': 'gone', 'name': 'rocket', 'x': 400, 'y': 200, 'w': 120},
                                 {'type': 'text', 'id': 'words', 'x': 100, 'y': 400, 'w': 600, 'h': 80, 'text': 'One goal'}])
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': result['sha256'], 'operations': [
        {'slide': 0, 'shape': 'mark', 'set': {'name': 'flag', 'color': 'DC2626', 'x': 700}},
        {'slide': 0, 'shape': 'gone', 'delete': True},
        {'slide': 0, 'add': [{'type': 'icon', 'id': 'new', 'name': 'check', 'x': 1000, 'y': 200, 'w': 120, 'color': '16A34A'}]}]})
    assert 'to_fix' not in edited
    found = named(Presentation(path).slides[0])
    assert 'gone' not in found and {'mark', 'new', 'words'} <= set(found)
    assert line_colours(found['mark']) == {'DC2626'} and line_colours(found['new']) == {'16A34A'}
    assert 700 <= place(found['mark'])[0] <= 730                                             # the flag, where it was moved to
    # An icon that does not exist is refused in a change as well, and the file stays as it was.
    before = path.read_bytes()
    with pytest.raises(HarnessError, match='an icon needs name'):
        tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': edited['sha256'], 'operations': [
            {'slide': 0, 'shape': 'mark', 'set': {'name': 'unicorn'}}]})
    assert path.read_bytes() == before
