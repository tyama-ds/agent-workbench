"""Diagrams drawn from their content alone: a tree, a timeline, a matrix, a cycle, a pyramid, a funnel, a gantt chart, steps.

- a model names what the diagram says; the places are worked out by the application;
- what is drawn are ordinary shapes, so a human can still move and edit each of them;
- a diagram that cannot be drawn is refused with what it needs, and nothing is told about sizes the model did not choose.
"""
import sys
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import drawing, slides, slideview
from workbench.harness import PathHarness, ToolExecutor

UNIT = 914400 / 120
ORG = {'type': 'tree', 'nodes': [
    {'id': 'ceo', 'text': 'CEO'}, {'id': 'cto', 'text': 'CTO', 'parent': 'ceo'}, {'id': 'cfo', 'text': 'CFO', 'parent': 'ceo'},
    {'id': 'dev', 'text': 'Development', 'parent': 'cto'}, {'id': 'qa', 'text': 'Quality', 'parent': 'cto'}]}
EVERY = {
    'tree': ORG,
    'timeline': {'type': 'timeline', 'items': [{'label': '2023', 'text': 'Idea'}, {'label': '2024', 'text': 'Trial'},
                                              {'label': '2025', 'text': 'Launch'}, {'label': '2026', 'text': 'Abroad'}]},
    'matrix': {'type': 'matrix', 'x_axis': ['little work', 'much work'], 'y_axis': 'Effect',
               'cells': ['Now', {'text': 'Plan', 'fill': 'accent'}, 'Later', 'Never'], 'items': [{'text': 'Idea A', 'x': 20, 'y': 80}]},
    'cycle': {'type': 'cycle', 'items': ['Plan', 'Do', 'Check', 'Act'], 'center': 'Better'},
    'pyramid': {'type': 'pyramid', 'items': ['Vision', 'Strategy', 'Actions']},
    'funnel': {'type': 'funnel', 'items': ['Visits', 'Leads', 'Orders']},
    'gantt': {'type': 'gantt', 'periods': ['Apr', 'May', 'Jun', 'Jul'], 'tasks': [
        {'text': 'Design', 'start': 1, 'end': 2}, {'text': 'Build', 'start': 2, 'end': 4}, {'text': 'Open', 'start': 4, 'end': 4}]},
    'steps': {'type': 'steps', 'items': ['Find', 'Try', 'Buy', 'Keep']},
}


def build(shapes, **slide):
    presentation = Presentation()
    result = slides.build(presentation, {'theme': 'paper', 'slides': [{'title': 'T', 'layout': 'canvas', 'shapes': shapes, **slide}]})
    return presentation, result


def refused(shapes):
    with pytest.raises(slides.SlideError) as caught:
        build(shapes)
    return str(caught.value)


def drawn(presentation):
    return [shape for shape in presentation.slides[0].shapes if not shape.is_placeholder][1:]


def words(presentation):
    return [shape.text_frame.text for shape in drawn(presentation) if shape.has_text_frame and shape.text_frame.text]


def box(shape):
    return tuple(round(value / UNIT) for value in (shape.left, shape.top, shape.width, shape.height))


@pytest.mark.parametrize('kind', sorted(EVERY))
def test_every_diagram_is_drawn_from_its_content_inside_the_slide(kind):
    presentation, result = build([EVERY[kind]])
    # Nothing to correct, and nothing said about the sizes the diagram chose for itself.
    assert 'to_fix' not in result and 'adjusted' not in result, result
    assert kind in drawing.DIAGRAMS and kind in drawing.TYPES_TEXT and kind in slides.PPTX_WRITE_DESCRIPTION
    shapes = drawn(presentation)
    assert len(shapes) >= 3
    for shape in shapes:
        left, top, width, height = box(shape)
        if shape.rotation in (90, 270):                     # a text along the upright axis: its turned box is what counts
            left, top, width, height = left + width / 2 - height / 2, top + height / 2 - width / 2, height, width
        assert left >= -1 and top >= 200 and left + width <= 1601 and top + height <= 901, (shape.name, left, top, width, height)
    found = words(presentation)
    for item in EVERY[kind].get('items', EVERY[kind].get('nodes', EVERY[kind].get('tasks', []))):
        text = item if isinstance(item, str) else item['text']
        assert text in found
    # What was written can be drawn as a picture, with nothing left out.
    picture = slideview.render(presentation, 1)
    assert picture['png'][:8] == b'\x89PNG\r\n\x1a\n' and not picture['left_out']


def test_a_tree_stands_in_levels_and_its_lines_hold_on_to_the_boxes():
    presentation, _ = build([ORG])
    named = {shape.name: shape for shape in drawn(presentation)}
    ceo, cto, cfo, dev, qa = (box(named[name]) for name in ('ceo', 'cto', 'cfo', 'dev', 'qa'))
    assert ceo[1] < cto[1] == cfo[1] < dev[1] == qa[1]                       # three levels
    assert dev[0] < qa[0] < cfo[0] and cto[0] < cfo[0]                       # children under their parent, in their order
    assert abs((cto[0] + cto[2] / 2) - (dev[0] + dev[2] / 2 + qa[0] + qa[2] / 2) / 2) <= 1      # a parent over the middle of its children
    assert len({(item[2], item[3]) for item in (ceo, cto, cfo, dev, qa)}) == 1                  # all boxes alike
    lines = [shape for shape in drawn(presentation) if shape.shape_type == MSO_SHAPE_TYPE.LINE or shape._element.tag == qn('p:cxnSp')]
    assert len(lines) == 4
    for line in lines:
        ends = line._element.find(qn('p:nvCxnSpPr')).find(qn('p:cNvCxnSpPr'))
        assert ends.find(qn('a:stCxn')) is not None and ends.find(qn('a:endCxn')) is not None   # moved boxes take their lines along
    # The top is marked by its fill; the others are outlined.
    assert str(named['ceo'].fill.fore_color.rgb) == slides.THEMES['paper']['accent']

    sideways, _ = build([{**ORG, 'direction': 'right'}])
    named = {shape.name: box(shape) for shape in drawn(sideways) if shape.name in {'ceo', 'cto', 'dev'}}
    assert named['ceo'][0] < named['cto'][0] < named['dev'][0]

    # A shape beside the tree can be joined to one of its boxes by the box's id.
    joined, result = build([{**ORG, 'x': 100, 'y': 230, 'w': 1000, 'h': 600}, {'type': 'rect', 'id': 'note', 'x': 1250, 'y': 400, 'w': 250, 'h': 120, 'text': 'New'},
                            {'type': 'connector', 'from': 'cfo', 'to': 'note'}])
    assert 'to_fix' not in result


def test_a_diagram_that_cannot_be_drawn_says_what_it_needs():
    assert 'not another node of this tree' in refused([{'type': 'tree', 'nodes': [{'id': 'a', 'text': 'A', 'parent': 'zz'}]}])
    circle = refused([{'type': 'tree', 'nodes': [{'id': 'a', 'text': 'A', 'parent': 'b'}, {'id': 'b', 'text': 'B', 'parent': 'a'}]}])
    assert 'without a parent' in circle
    knot = refused([{'type': 'tree', 'nodes': [{'id': 'top', 'text': 'T'}, {'id': 'a', 'text': 'A', 'parent': 'b'}, {'id': 'b', 'text': 'B', 'parent': 'a'}]}])
    assert 'circle' in knot
    assert 'an id of its own' in refused([{'type': 'tree', 'nodes': [{'id': 'a', 'text': 'A'}, {'id': 'a', 'text': 'B'}]}])
    assert 'does not take x' in refused([{'type': 'tree', 'nodes': [{'id': 'a', 'text': 'A', 'x': 3}]}])
    assert 'the four texts' in refused([{'type': 'matrix', 'cells': ['a', 'b', 'c']}])
    assert 'x must be a number from 0 to 100' in refused([{'type': 'matrix', 'cells': list('abcd'), 'items': [{'text': 'p', 'x': 140, 'y': 3}]}])
    assert 'ends before it starts' in refused([{'type': 'gantt', 'periods': ['a', 'b', 'c'], 'tasks': [{'text': 't', 'start': 3, 'end': 1}]}])
    assert 'end must be a number from 0 to 3' in refused([{'type': 'gantt', 'periods': ['a', 'b', 'c'], 'tasks': [{'text': 't', 'start': 1, 'end': 9}]}])
    assert '"type": "timeline"' in refused([{'type': 'timeline', 'items': ['2024', '2025']}])       # the answer shows the form to use
    assert 'a list of 2 to 8 texts' in refused([{'type': 'cycle', 'items': ['only one']}])
    assert 'a steps does not take nodes' in refused([{'type': 'steps', 'items': ['a', 'b'], 'nodes': []}])
    assert 'does not fit' in refused([{'type': 'gantt', 'x': 100, 'y': 300, 'w': 300, 'h': 80, 'periods': list('abcdefghijkl'), 'tasks': [{'text': 't', 'start': 1, 'end': 2}]}])
    # A diagram counts toward the shapes a slide may hold like the shapes it is made of.
    large = {'type': 'gantt', 'periods': [str(number) for number in range(24)],
             'tasks': [{'text': 't', 'start': 1, 'end': 2} for _ in range(15)]}
    assert 'to_fix' not in build([large])[1]
    assert f'at most {drawing.MAX_SHAPES} shapes' in refused([large] * 6)


def test_diagrams_take_a_place_stand_in_a_row_and_keep_their_own_look():
    presentation, result = build([{'type': 'row', 'x': 60, 'y': 240, 'w': 1480, 'h': 600, 'shapes': [
        {'type': 'pyramid', 'items': ['A', 'B', 'C']}, {'type': 'funnel', 'items': [{'text': 'D', 'fill': 'FF0000'}, 'E']}]}])
    assert 'to_fix' not in result
    shapes = {shape.text_frame.text: shape for shape in drawn(presentation)}
    assert box(shapes['A'])[0] + box(shapes['A'])[2] < 800 < box(shapes['D'])[0]            # the pyramid left, the funnel right
    assert box(shapes['A'])[2] < box(shapes['C'])[2] and box(shapes['D'])[2] > box(shapes['E'])[2]
    assert str(shapes['D'].fill.fore_color.rgb) == 'FF0000'

    # A task of a gantt chart lies under its periods: from the start of the first to the end of the last.
    presentation, _ = build([{'type': 'gantt', 'x': 100, 'y': 300, 'w': 1400, 'h': 400, 'periods': ['1', '2', '3', '4'],
                              'tasks': [{'text': 'Build', 'start': 2, 'end': 3}]}])
    boxes = [shape for shape in drawn(presentation) if shape.has_text_frame]
    bars = [shape for shape in boxes if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and not shape.text_frame.text and box(shape)[3] < 60]
    heads = {shape.text_frame.text: box(shape) for shape in boxes if shape.text_frame.text in {'2', '3'}}
    bar = box(bars[-1])
    assert abs(bar[0] - heads['2'][0]) <= 4 and abs(bar[0] + bar[2] - (heads['3'][0] + heads['3'][2])) <= 4

    # The arrows of a cycle run round the ring, one to each next item.
    presentation, _ = build([EVERY['cycle']])
    arcs = [shape for shape in drawn(presentation) if shape.shape_type == MSO_SHAPE_TYPE.FREEFORM]
    assert len(arcs) == 4 and all(arc._element.spPr.find(qn('a:ln')).find(qn('a:tailEnd')) is not None for arc in arcs)


def test_a_turned_text_takes_the_room_of_its_turned_box():
    # An upright text along the left edge: its box before turning would reach outside the slide, the text itself does not.
    presentation, result = build([{'type': 'text', 'x': -180, 'y': 500, 'w': 480, 'h': 40, 'text': 'Effect', 'rotation': 270}])
    assert 'to_fix' not in result
    _, result = build([{'type': 'text', 'x': -180, 'y': 500, 'w': 480, 'h': 40, 'text': 'Effect'}])
    assert 'outside the slide' in result['to_fix'][0]


def test_one_box_of_a_written_diagram_is_changed_without_writing_the_deck_again(tmp_path):
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    path = str(tmp_path / 'org.pptx')
    made = tools._execute('pptx_write', {'path': path, 'expected_sha256': 'missing', 'theme': 'paper',
                                         'slides': [{'title': 'Org', 'layout': 'canvas', 'shapes': [ORG]}]})
    result = tools._execute('pptx_edit', {'path': path, 'expected_sha256': made['sha256'], 'operations': [
        {'slide': 0, 'shape': 'cfo', 'set': {'text': 'Finance', 'fill': 'accent2'}}]})
    assert result['shapes_changed'] == 1 and 'to_fix' not in result
    named = {shape.name: shape for shape in Presentation(path).slides[0].shapes}
    assert named['cfo'].text_frame.text == 'Finance' and named['ceo'].text_frame.text == 'CEO'
    # A box of a tree has no place of its own to set: the answer names what it takes.
    with pytest.raises(Exception) as caught:
        tools._execute('pptx_edit', {'path': path, 'expected_sha256': result['sha256'], 'operations': [{'slide': 0, 'shape': 'cfo', 'set': {'x': 10}}]})
    assert 'does not take x' in str(caught.value)


def test_the_tool_describes_the_diagrams_and_their_fields():
    properties = slides.SHAPE_SCHEMA['properties']
    for key in ('items', 'cells', 'x_axis', 'y_axis', 'periods', 'tasks', 'center', 'direction', 'nodes'):
        assert key in properties
    for value in properties.values():
        assert value.get('type') != 'array' or 'items' in value
    assert {key for keys in drawing.DIAGRAMS.values() for key in keys} <= set(properties)
    assert 'tree' in slides.SLIDES_POLICY and 'gantt' in slides.SLIDES_POLICY
