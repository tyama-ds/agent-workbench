"""Putting shapes in line, and a look over the finished deck.

- arrange (on a canvas slide, and as a change with pptx_edit) aligns shapes, spaces them evenly and gives them one
  size, by their ids, so that a model need not work out coordinates;
- to_polish names what is not wrong but would look more finished.
"""
import sys
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import drawing, slides
from workbench.harness import HarnessError, PathHarness, ToolExecutor

MESSY = [{'type': 'rect', 'id': 'a', 'x': 100, 'y': 300, 'w': 300, 'h': 150, 'text': 'Plan'},
         {'type': 'rect', 'id': 'b', 'x': 470, 'y': 306, 'w': 296, 'h': 150, 'text': 'Build'},
         {'type': 'rect', 'id': 'c', 'x': 880, 'y': 297, 'w': 300, 'h': 154, 'text': 'Check'},
         {'type': 'ellipse', 'id': 'd', 'x': 1250, 'y': 310, 'w': 200, 'h': 130, 'text': 'Ship'},
         {'type': 'text', 'id': 't', 'x': 104, 'y': 520, 'text': 'four steps', 'size': 20},
         {'type': 'connector', 'from': 'a', 'to': 'b'}, {'type': 'connector', 'from': 'c', 'to': 'd'}]
TIDY = [{'same': 'size', 'shapes': ['a', 'b', 'c']}, {'align': 'middle', 'shapes': ['a', 'b', 'c', 'd']},
        {'distribute': 'horizontal', 'shapes': ['a', 'b', 'c', 'd']}, {'align': 'left', 'shapes': ['t'], 'to': 'a'}]


def tools_for(tmp_path):
    return ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))


def write(tools, path, deck, **more):
    return tools._execute('pptx_write', {'path': str(path), 'expected_sha256': 'missing', 'slides': deck, **more})


def places(slide):
    """{name: (x, y, w, h)} in canvas units."""
    unit = Inches(1) / 120
    return {shape.name: tuple(round(value / unit) for value in (shape.left, shape.top, shape.width, shape.height)) for shape in slide.shapes}


def test_shapes_are_put_in_line_by_their_ids(tmp_path):
    tools = tools_for(tmp_path)
    result = write(tools, tmp_path / 'deck.pptx', [{'title': 'Flow', 'shapes': MESSY, 'arrange': TIDY}], theme='paper')
    assert 'to_fix' not in result and 'to_polish' not in result
    found = places(Presentation(tmp_path / 'deck.pptx').slides[0])
    a, b, c, d, t = (found[name] for name in 'abcdt')
    assert a[2:] == b[2:] == c[2:] == (300, 150)                         # one size: that of the first
    assert a[1] + a[3] / 2 == b[1] + b[3] / 2 == c[1] + c[3] / 2 == d[1] + d[3] / 2
    gaps = [b[0] - a[0] - a[2], c[0] - b[0] - b[2], d[0] - c[0] - c[2]]
    assert max(gaps) - min(gaps) <= 1 and a[0] == 100 and d[0] + d[2] == 1450     # the outer two stay where they were
    assert t[0] == a[0]
    # The lines are drawn after the shapes were put in line: straight now.
    lines = [shape for shape in Presentation(tmp_path / 'deck.pptx').slides[0].shapes if shape.shape_type == 9 or 'Connector' in shape.name]
    assert len(lines) == 2 and all(line.height <= 1 for line in lines)


@pytest.mark.parametrize('steps, expect', [
    ([{'align': 'left', 'shapes': ['a', 'b']}], {'a': (100, 100), 'b': (100, 300)}),
    ([{'align': 'right', 'shapes': ['a', 'b']}], {'a': (300, 100), 'b': (200, 300)}),
    ([{'align': 'center', 'shapes': ['a', 'b']}], {'a': (200, 100), 'b': (150, 300)}),
    ([{'align': 'top', 'shapes': ['a', 'b']}], {'a': (100, 100), 'b': (200, 100)}),
    ([{'align': 'bottom', 'shapes': ['a', 'b']}], {'a': (100, 300), 'b': (200, 300)}),
    ([{'align': 'center', 'shapes': ['a'], 'to': 'slide'}], {'a': (700, 100)}),
    ([{'align': 'middle', 'shapes': ['a', 'b'], 'to': 'slide'}], {'a': (100, 400), 'b': (200, 400)}),
    ([{'align': 'left', 'shapes': ['a'], 'to': 'b'}], {'a': (200, 100), 'b': (200, 300)}),
    ([{'distribute': 'vertical', 'shapes': ['a', 'b'], 'gap': 40}], {'a': (100, 100), 'b': (200, 240)}),
    ([{'distribute': 'horizontal', 'shapes': ['b', 'a'], 'gap': 0}], {'a': (100, 100), 'b': (300, 300)}),
])
def test_each_step(steps, expect):
    found = drawing.sheet([{'type': 'rect', 'id': 'a', 'x': 100, 'y': 100, 'w': 200, 'h': 100},
                           {'type': 'rect', 'id': 'b', 'x': 200, 'y': 300, 'w': 300, 'h': 100}],
                          slides.design({'theme': 'paper'})['colors'], 1600 / 120, 7.5, 0.0, None, steps)
    got = {prim['id']: (round(prim['x'] * 120), round(prim['y'] * 120)) for prim in found['prims']}
    assert {name: got[name] for name in expect} == expect


def test_what_moves_with_a_shape_and_what_keeps_its_size(tmp_path):
    colors = slides.design({'theme': 'paper'})['colors']
    shapes = [{'type': 'group', 'id': 'g', 'shapes': [{'type': 'rect', 'x': 100, 'y': 100, 'w': 100, 'h': 100},
                                                      {'type': 'line', 'x1': 100, 'y1': 220, 'x2': 200, 'y2': 220}]},
              {'type': 'polygon', 'id': 'p', 'points': [[400, 400], [500, 400], [450, 500]]},
              {'type': 'rect', 'id': 'r', 'x': 800, 'y': 600, 'w': 400, 'h': 200, 'text': 'A long text that needs its room to be read', 'size': 20},
              {'type': 'rect', 'id': 's', 'x': 800, 'y': 300, 'w': 120, 'h': 60}]
    found = drawing.sheet(shapes, colors, 1600 / 120, 7.5, 0.0, None, [{'align': 'left', 'shapes': ['g', 'p'], 'to': 'r'}])
    group, path = found['prims'][0], found['prims'][1]
    assert [round(child.get('x', child.get('x1')) * 120) for child in group['children']] == [800, 800]      # a group moves as one
    assert round(path['x'] * 120) == 800 and round(min(cmd[1] for cmd in path['parts'][0]['cmds']) * 120) == 800
    # A shape made smaller has its text fitted again, and what was said about the first fit is said anew.
    small = drawing.sheet(shapes, colors, 1600 / 120, 7.5, 0.0, None, [{'same': 'size', 'shapes': ['r'], 'to': 's'}])
    box = next(prim for prim in small['prims'] if prim.get('id') == 'r')
    assert (round(box['w'] * 120), round(box['h'] * 120)) == (120, 60) and box['size'] < 20
    assert len([note for note in small['adjusted'] + small['to_fix'] if 'shape 3' in note]) == 1
    with pytest.raises(drawing.DrawingError) as caught:
        drawing.sheet(shapes, colors, 1600 / 120, 7.5, 0.0, None, [{'same': 'width', 'shapes': ['r', 'p']}])
    assert 'keeps the size it has' in str(caught.value)


def test_steps_that_cannot_be_done_say_why(tmp_path):
    tools = tools_for(tmp_path)
    for steps, said in (([{'align': 'left', 'shapes': ['a', 'zz']}], 'no shape with the id "zz"'),
                        ([{'align': 'diagonal', 'shapes': ['a', 'b']}], 'align must be one of'),
                        ([{'align': 'left', 'shapes': ['a']}], 'align needs two or more shapes'),
                        ([{'distribute': 'horizontal', 'shapes': ['a', 'b']}], 'distribute needs three or more shapes'),
                        ([{'distribute': 'horizontal', 'shapes': ['a', 'b', 'c'], 'to': 'd'}], 'takes no "to"'),
                        ([{'same': 'size', 'shapes': ['a']}], 'same needs two or more shapes'),
                        ([{'align': 'left', 'same': 'size', 'shapes': ['a', 'b']}], 'a step is one of'),
                        ([{'align': 'left', 'shapes': ['a', 'a']}], 'each once'),
                        ([{'move': 'left', 'shapes': ['a', 'b']}], 'a step is one of'),
                        ('left', 'arrange is a list')):
        with pytest.raises(HarnessError) as caught:
            write(tools, tmp_path / 'deck.pptx', [{'title': 'Flow', 'shapes': MESSY, 'arrange': steps}])
        assert said in str(caught.value) and str(caught.value).startswith('slide 1')
    with pytest.raises(HarnessError) as caught:
        write(tools, tmp_path / 'deck.pptx', [{'title': 'List', 'body': ['x'], 'arrange': TIDY}])
    assert 'belong to a slide with "layout": "canvas"' in str(caught.value)
    assert not (tmp_path / 'deck.pptx').exists()


def test_a_written_slide_is_put_in_line_later(tmp_path):
    tools = tools_for(tmp_path)
    path = tmp_path / 'deck.pptx'
    result = write(tools, path, [{'title': 'Flow', 'shapes': MESSY}], theme='paper')
    assert any('"a" and "b" are almost in line' in note and '"shapes": ["a", "b"]' in note for note in result['to_polish'])
    assert any('almost of one width' in note for note in result['to_polish'])
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': result['sha256'],
                                          'operations': [{'slide': 0, 'arrange': TIDY}]})
    assert edited['slides_arranged'] == 1 and 'to_polish' not in edited
    found = places(Presentation(path).slides[0])
    assert found['a'][1:] == found['b'][1:] == found['c'][1:]
    # The steps are part of the slide's description now: a later change is drawn with them.
    spec = tools._execute('pptx_read', {'path': str(path), 'spec': 0})['spec']
    assert spec['arrange'] == TIDY
    # A shape that is given a place of its own leaves the steps; one that is deleted leaves them too.
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': edited['sha256'], 'operations': [
        {'slide': 0, 'shape': 't', 'set': {'x': 900, 'y': 700}}]})
    assert any('"t" was taken out of the slide\'s arrange steps' in note for note in edited['notes'])
    assert places(Presentation(path).slides[0])['t'][:2] == (900, 700)
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': edited['sha256'], 'operations': [
        {'slide': 0, 'shape': 'd', 'delete': True}]})
    spec = tools._execute('pptx_read', {'path': str(path), 'spec': 0})['spec']
    assert spec['arrange'] == [{'same': 'size', 'shapes': ['a', 'b', 'c']}, {'align': 'middle', 'shapes': ['a', 'b', 'c']},
                               {'distribute': 'horizontal', 'shapes': ['a', 'b', 'c']}]
    assert 'd' not in places(Presentation(path).slides[0])


def test_a_slide_without_its_description_is_arranged_as_it_stands(tmp_path):
    tools = tools_for(tmp_path)
    path = tmp_path / 'deck.pptx'
    result = write(tools, path, [{'title': 'Flow', 'shapes': MESSY}], theme='paper')
    # Changed by other means since (a text edit): the description no longer holds.
    result = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': result['sha256'],
                                          'operations': [{'slide': 0, 'shape': 0, 'paragraph': 0, 'text': 'Flow of work'}]})
    assert 'spec_slides' not in tools._execute('pptx_read', {'path': str(path)})
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': result['sha256'], 'operations': [
        {'slide': 0, 'arrange': [{'align': 'top', 'shapes': ['a', 'b', 'c']}, {'same': 'width', 'shapes': ['a', 'b']},
                                 {'distribute': 'horizontal', 'shapes': ['a', 'b', 'c'], 'gap': 50}]}]})
    assert edited['slides_arranged'] == 1
    deck = Presentation(path)
    found = places(deck.slides[0])
    assert found['a'][1] == found['b'][1] == found['c'][1] == 297 and found['a'][2] == found['b'][2] == 300
    assert found['b'][0] == 450 and found['c'][0] == 800
    # The line that was fixed to a and b follows them.
    line = next(shape for shape in deck.slides[0].shapes if shape.shape_type == 9 or 'Connector' in shape.name)
    assert abs(line.left - Inches(400 / 120)) < 100
    with pytest.raises(HarnessError) as caught:
        tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': edited['sha256'],
                                     'operations': [{'slide': 0, 'arrange': [{'align': 'top', 'shapes': ['a', 'nobody']}]}]})
    assert 'no shape with the id "nobody"' in str(caught.value)


def test_a_look_over_the_finished_deck(tmp_path):
    tools = tools_for(tmp_path)
    sentence = 'This line is a whole sentence that goes on and on about one single matter of the plan'
    deck = [{'title': 'Status', 'body': [f'point {number}' for number in range(8)]},
            {'title': 'Status', 'body': [sentence, sentence + ' again']},
            {'title': 'Row', 'shapes': [{'type': 'rect', 'id': f'r{number}', 'x': x, 'y': 300, 'w': 200, 'h': 120, 'text': 'x'}
                                        for number, x in enumerate((100, 340, 640, 880))]},
            {'title': 'Small', 'shapes': [{'type': 'rect', 'id': 'tiny', 'x': 100, 'y': 300, 'w': 260, 'h': 60, 'size': 9,
                                           'text': 'small print that is set at nine points'},
                                          {'type': 'rect', 'id': 'edge', 'x': 1390, 'y': 500, 'w': 200, 'h': 120}]},
            {'title': 'Fine', 'shapes': [{'type': 'grid', 'columns': 3, 'shapes': [{'type': 'rect', 'text': str(number)} for number in range(6)]}]},
            {'title': 'Tree', 'shapes': [{'type': 'tree', 'nodes': [{'id': 'root', 'text': 'Root'}, {'id': 'k', 'text': 'Kid', 'parent': 'root'}]}]}]
    result = write(tools, tmp_path / 'deck.pptx', deck, theme='paper')
    notes = result['to_polish']
    assert any(note.startswith('slide 1: 8 lines in one list') for note in notes)
    assert any(note.startswith('slide 2: 2 lines of the list are whole sentences') for note in notes)
    assert any(note.startswith('slides 1, 2 have the same title') for note in notes)
    assert any(note.startswith('slide 3: "r0" to "r3" stand in a line with uneven gaps (40, 100, 40 units)') for note in notes)
    assert any(note.startswith('slide 4: 1 text(s) are set below 11 pt (for example "tiny" at 9 pt)') for note in notes)
    assert any(note.startswith('slide 4: "edge" stands 10 units from the edge of the slide') for note in notes)
    assert any(note.startswith('the deck opens without a cover slide') for note in notes)
    # What is placed for the model (a grid, a diagram) gives nothing to polish.
    assert not any(note.startswith(('slide 5', 'slide 6')) for note in notes)
    # A deck that is in order says nothing.
    fine = write(tools, tmp_path / 'fine.pptx', [{'title': 'Plan', 'layout': 'cover'}, {'title': 'Points', 'body': ['one', 'two']}])
    assert 'to_polish' not in fine


def test_a_picture_shown_larger_than_its_pixels_allow(tmp_path):
    import io
    from PIL import Image
    output = io.BytesIO()
    Image.new('RGB', (200, 100), (30, 90, 200)).save(output, 'PNG')
    (tmp_path / 'small.png').write_bytes(output.getvalue())
    result = write(tools_for(tmp_path), tmp_path / 'deck.pptx', [{'title': 'P', 'shapes': [
        {'type': 'image', 'id': 'pic', 'path': str(tmp_path / 'small.png'), 'x': 100, 'y': 250, 'w': 1200}]}])
    assert any('"pic" is shown larger than its pixels allow (20 to the inch)' in note for note in result['to_polish'])


def test_the_tools_say_how_to_arrange():
    assert '{align: left|center|right|top|middle|bottom, shapes: [ids]' in slides.PPTX_WRITE_DESCRIPTION
    assert '{slide, arrange: [steps]}' in slides.PPTX_EDIT_DESCRIPTION and 'to_polish' in slides.PPTX_WRITE_DESCRIPTION
    assert 'arrange' in slides.SLIDE_SCHEMA['properties'] and 'arrange' in slides.EDIT_OPERATION['properties']
    assert 'arrange' in slides.SLIDES_POLICY and 'to_polish' in slides.SLIDES_POLICY
