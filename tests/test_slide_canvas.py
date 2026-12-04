"""Shapes placed freely on a slide, drawings given as SVG, and the picture of a slide.

- a canvas slide takes shapes with their place and look; rows, columns, grids and flows are placed by the application;
- an SVG drawing becomes shapes of the presentation format itself (nothing is fetched, a document type is refused);
- the result names what is wrong with the placement, so a model that cannot see the slide can correct it;
- a slide can be drawn as a picture without PowerPoint: for the person at the screen, and for a model that takes pictures.
"""
import asyncio
import base64
import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import drawing, slides, slideview
from workbench.config import Settings
from workbench.engine import SLIDE_REFUSED_NOTE, SLIDE_VIEW_LIMIT, Engine
from workbench.harness import HarnessError, PathHarness, ToolExecutor
from workbench.providers import (PICTURE_TEXT, SLIDE_PICTURE_TEXT, ProviderError, _anthropic_messages, _local_messages,
                                 _openai_messages)
from workbench.server import APP_KEY
from test_config_server import bootstrap, serving
from test_engine import ScriptClient, configured, reply, settled, start

ROOT = Path(__file__).resolve().parents[1]
UNIT = 914400 / 120   # EMU per canvas unit


def build(shapes, **slide):
    presentation = Presentation()
    result = slides.build(presentation, {'theme': 'paper', 'slides': [{'title': 'T', 'layout': 'canvas', 'shapes': shapes, **slide}]})
    return presentation, result


def refused(shapes, **slide):
    with pytest.raises(slides.SlideError) as caught:
        build(shapes, **slide)
    return str(caught.value)


def units(shape):
    return tuple(round(value / UNIT) for value in (shape.left, shape.top, shape.width, shape.height))


def drawn(presentation, index=0):
    """The shapes of a slide that the canvas added: everything after the accent bar and the title."""
    return [shape for shape in presentation.slides[index].shapes if not shape.is_placeholder][1:]


def test_shapes_stand_where_they_were_put_and_look_as_asked():
    presentation, result = build([
        {'type': 'rect', 'id': 'box', 'x': 200, 'y': 300, 'w': 400, 'h': 200, 'text': 'A', 'fill': '2563EB', 'line': 'none'},
        {'type': 'ellipse', 'x': 800, 'y': 300, 'w': 300, 'h': 200, 'fill': 'accent2', 'opacity': 50, 'rotation': 30},
        {'type': 'round_rect', 'x': 200, 'y': 600, 'w': 300, 'h': 120, 'fill': {'gradient': ['FF0000', '0000FF'], 'angle': 0}, 'radius': 20},
        {'type': 'text', 'x': 800, 'y': 620, 'text': 'label', 'size': 16},
        {'type': 'line', 'x1': 100, 'y1': 850, 'x2': 700, 'y2': 850, 'arrow': 'both', 'dash': 'dash'}])
    box, ellipse, rounded, label, line = drawn(presentation)
    assert result['design']['layouts'] == {'canvas': 1} and result['design']['shapes'] == 5 and 'to_fix' not in result
    assert units(box) == (200, 300, 400, 200) and box.name == 'box' and box.text_frame.text == 'A'
    assert str(box.fill.fore_color.rgb) == '2563EB' and box._element.find(qn('p:style')) is None   # no blue fill or shadow of the template
    assert box.text_frame.paragraphs[0].runs[0].font.color.rgb is not None                          # the text has a colour of its own
    assert ellipse.rotation == 30 and ellipse._element.spPr.find(qn('a:solidFill'))[0].find(qn('a:alpha')).get('val') == '50000'
    stops = rounded._element.spPr.find(qn('a:gradFill')).find(qn('a:gsLst'))
    assert [stop[0].get('val') for stop in stops] == ['FF0000', '0000FF'] and rounded._element.spPr.find(qn('a:gradFill')).find(qn('a:lin')).get('ang') == '0'
    assert rounded.adjustments[0] == pytest.approx(20 / 120, abs=.01)
    assert units(label)[:2] == (800, 620) and label.text_frame.text == 'label' and label.text_frame.paragraphs[0].runs[0].font.size.pt == 16
    ends = line._element.spPr.find(qn('a:ln'))
    assert ends.find(qn('a:headEnd')).get('type') == ends.find(qn('a:tailEnd')).get('type') == 'triangle' and ends.find(qn('a:prstDash')) is not None


def test_a_slide_with_shapes_is_a_canvas_and_the_whole_slide_can_be_used():
    presentation = Presentation()
    result = slides.build(presentation, {'slides': [{'title': 'A drawing', 'title_shown': False,
                                                     'shapes': [{'type': 'rect', 'x': 0, 'y': 0, 'w': 1600, 'h': 900}]}]})
    slide = presentation.slides[0]
    assert result['design']['layouts'] == {'canvas': 1} and 'to_fix' not in result
    assert not [shape for shape in slide.shapes if shape.is_placeholder] and slide._element.cSld.get('name') == 'A drawing'
    assert units(slide.shapes[0]) == (0, 0, 1600, 900)
    assert 'belong to a slide with "layout": "canvas"' in str(pytest.raises(slides.SlideError, slides.build, Presentation(), {
        'slides': [{'title': 'B', 'body': ['x'], 'title_shown': False}]}).value)


def test_rows_columns_and_grids_place_their_shapes():
    presentation, result = build([
        {'type': 'row', 'x': 100, 'y': 300, 'w': 920, 'h': 100, 'gap': 10, 'shapes': [{'type': 'rect', 'text': str(n)} for n in range(3)]},
        {'type': 'column', 'x': 1100, 'y': 300, 'w': 200, 'h': 420, 'gap': 20, 'shapes': [{'type': 'rect'}, {'type': 'ellipse', 'weight': 3}]},
        {'type': 'grid', 'x': 100, 'y': 500, 'w': 620, 'h': 220, 'gap': 20, 'columns': 2,
         'shapes': [{'type': 'rect'}, {'type': 'rect'}, {'type': 'rect', 'w': 100, 'h': 50}]}])
    placed = [units(shape) for shape in drawn(presentation)]
    assert placed[:3] == [(100, 300, 300, 100), (410, 300, 300, 100), (720, 300, 300, 100)]
    assert placed[3:5] == [(1100, 300, 200, 100), (1100, 420, 200, 300)]                       # one part and three parts of the room
    assert placed[5:7] == [(100, 500, 300, 100), (420, 500, 300, 100)]
    assert placed[7] == (200, 645, 100, 50)                                                     # smaller than its cell, and in its middle
    assert 'to_fix' not in result
    assert 'not enough room for 8 shapes' in refused([{'type': 'row', 'x': 100, 'y': 300, 'w': 200, 'h': 80, 'gap': 30, 'shapes': [{'type': 'rect'}] * 8}])
    assert 'cannot stand in a row' in refused([{'type': 'row', 'shapes': [{'type': 'line', 'x1': 0, 'y1': 0, 'x2': 1, 'y2': 1}]}])


def test_a_flow_is_laid_out_from_its_relations_alone():
    nodes = [{'id': 'a', 'text': '受付'}, {'id': 'b', 'text': '審査', 'type': 'diamond'}, {'id': 'c', 'text': '承認'},
             {'id': 'd', 'text': '差戻し'}, {'id': 'e', 'text': '完了', 'type': 'ellipse'}]
    edges = [['a', 'b'], ['b', 'c', 'OK'], ['b', 'd', 'NG'], ['c', 'e'], ['d', 'a']]
    presentation, result = build([{'type': 'flow', 'nodes': nodes, 'edges': edges}])
    shapes = {shape.name: shape for shape in drawn(presentation)}
    a, b, c, d, e = (shapes[name] for name in 'abcde')
    assert a.left < b.left < c.left == d.left < e.left                       # one layer after the other, to the right
    assert a.top == b.top == e.top and c.top < b.top < d.top                 # the two that follow the check stand above and below it
    assert a.width == b.width == c.width and 'to_fix' not in result and result['design']['shapes'] == 5 + 5 + 2
    connectors = [shape for shape in drawn(presentation) if shape.shape_type == MSO_SHAPE_TYPE.LINE or shape._element.tag == qn('p:cxnSp')]
    assert len(connectors) == 4                                              # the four that go forward
    first = connectors[0]._element
    assert first.find(qn('p:nvCxnSpPr')).find(qn('p:cNvCxnSpPr')).find(qn('a:stCxn')).get('id') == str(a.shape_id)   # fixed to the boxes: it follows when one is moved
    assert first.find(qn('p:nvCxnSpPr')).find(qn('p:cNvCxnSpPr')).find(qn('a:endCxn')).get('idx') == '1'
    # The edge back to the first step goes round under the flow, as a line with an arrow.
    back = next(shape for shape in drawn(presentation) if shape._element.spPr.find(qn('a:custGeom')) is not None)
    assert back.top + back.height > d.top + d.height and back._element.spPr.find(qn('a:ln')).find(qn('a:tailEnd')) is not None
    assert {shape.text_frame.text for shape in drawn(presentation) if shape.has_text_frame} >= {'OK', 'NG', '受付', '完了'}
    down, _ = build([{'type': 'flow', 'direction': 'down', 'nodes': nodes[:3], 'edges': [['a', 'b'], ['a', 'c']]}])
    shapes = {shape.name: shape for shape in drawn(down)}
    assert shapes['a'].top < shapes['b'].top == shapes['c'].top and shapes['b'].left < shapes['c'].left
    bent = next(shape for shape in drawn(down) if shape._element.tag == qn('p:cxnSp'))._element.spPr.find(qn('a:xfrm'))
    assert bent.get('rot') == '5400000'                                      # down first, then across: the bent line turned a quarter
    assert 'needs an id of its own' in refused([{'type': 'flow', 'nodes': [{'text': 'x'}]}])
    assert 'between two different nodes' in refused([{'type': 'flow', 'nodes': [{'id': 'a'}], 'edges': [['a', 'a']]}])


def test_connectors_join_shapes_by_their_ids():
    presentation, _ = build([
        {'type': 'rect', 'id': 'p', 'x': 100, 'y': 300, 'w': 200, 'h': 100}, {'type': 'ellipse', 'id': 'q', 'x': 700, 'y': 600, 'w': 200, 'h': 100},
        {'type': 'hexagon', 'id': 'r', 'x': 700, 'y': 300, 'w': 200, 'h': 100},
        {'type': 'connector', 'from': 'p', 'to': 'q', 'kind': 'elbow', 'text': 'next'}, {'type': 'connector', 'from': 'p', 'to': 'r', 'arrow': 'none'}])
    lines = [shape for shape in drawn(presentation) if shape._element.tag == qn('p:cxnSp')]
    bent, straight = lines
    assert bent._element.spPr.find(qn('a:prstGeom')).get('prst') == 'bentConnector3'
    assert (round(bent.begin_x / UNIT), round(bent.begin_y / UNIT), round(bent.end_x / UNIT), round(bent.end_y / UNIT)) == (300, 350, 700, 650)
    glue = bent._element.find(qn('p:nvCxnSpPr')).find(qn('p:cNvCxnSpPr'))
    assert glue.find(qn('a:stCxn')).get('idx') == '3' and glue.find(qn('a:endCxn')).get('idx') == '2'      # right side of a box, left point of an ellipse
    glue = straight._element.find(qn('p:nvCxnSpPr')).find(qn('p:cNvCxnSpPr'))
    assert glue.find(qn('a:stCxn')) is not None and glue.find(qn('a:endCxn')) is None                       # a shape whose points are not known is not fixed to
    assert straight._element.spPr.find(qn('a:prstGeom')).get('prst') == 'line' and straight._element.spPr.find(qn('a:ln')).find(qn('a:tailEnd')) is None
    assert any(shape.has_text_frame and shape.text_frame.text == 'next' for shape in drawn(presentation))
    assert 'there is no shape with the id "zz" on this slide (ids: p)' in refused([
        {'type': 'rect', 'id': 'p', 'x': 100, 'y': 300, 'w': 200, 'h': 100}, {'type': 'connector', 'from': 'p', 'to': 'zz'}])
    assert 'is used twice' in refused([{'type': 'rect', 'id': 'p', 'x': 100, 'y': 300, 'w': 9, 'h': 9}, {'type': 'rect', 'id': 'p', 'x': 300, 'y': 300, 'w': 9, 'h': 9}])


def test_free_forms_are_shapes_of_the_format_itself():
    presentation, _ = build([
        {'type': 'polygon', 'points': [[100, 300], [300, 300], [200, 500]], 'fill': 'accent'},
        {'type': 'polyline', 'points': [[400, 300], [500, 400], [600, 300]], 'arrow': 'end'},
        {'type': 'path', 'd': 'M 700 300 C 800 200 900 400 1000 300 L 1000 500 Q 850 600 700 500 Z', 'fill': 'none', 'line': 'text'}])
    triangle, open_line, curve = drawn(presentation)
    path = triangle._element.spPr.find(qn('a:custGeom')).find(qn('a:pathLst')).find(qn('a:path'))
    assert units(triangle) == (100, 300, 200, 200) and [child.tag.rsplit('}', 1)[1] for child in path] == ['moveTo', 'lnTo', 'lnTo', 'close']
    assert [(point.get('x'), point.get('y')) for point in path.iter(qn('a:pt'))] == [('0', '0'), (str(round(200 * UNIT)), '0'), (str(round(100 * UNIT)), str(round(200 * UNIT)))]
    open_path = open_line._element.spPr.find(qn('a:custGeom')).find(qn('a:pathLst')).find(qn('a:path'))
    assert open_path.get('fill') == 'none' and open_path.find(qn('a:close')) is None and open_line._element.spPr.find(qn('a:ln')).find(qn('a:tailEnd')) is not None
    kinds = [child.tag.rsplit('}', 1)[1] for child in curve._element.spPr.find(qn('a:custGeom')).find(qn('a:pathLst')).find(qn('a:path'))]
    assert kinds == ['moveTo', 'cubicBezTo', 'lnTo', 'cubicBezTo', 'close']   # a quadratic curve is written as the cubic it equals


def test_path_data_is_read_as_svg_writes_it():
    parts = drawing.parse_path('M10 10 h20 v20 h-20 z m40 0 l10 0 10 10')
    assert parts[0] == {'closed': True, 'cmds': [('M', 10, 10), ('L', 30, 10), ('L', 30, 30), ('L', 10, 30)]}
    assert parts[1] == {'closed': False, 'cmds': [('M', 50, 10), ('L', 60, 10), ('L', 70, 20)]}                # after z the pen is back at the start
    # An arc becomes curves that end where the arc ends; its two flags may stand without a space between them.
    arc = drawing.parse_path('M100 400a50 50 0 01100 0')[0]['cmds']
    assert arc[-1][0] == 'C' and arc[-1][-2:] == (200, 400)
    left, top, right, bottom = drawing.path_box(drawing.parse_path('M100 400 A50 50 0 0 1 200 400'))
    assert (round(left), round(right), round(bottom)) == (100, 200, 400) and round(top) == 350                # the half circle above the line
    assert drawing.path_box(drawing.parse_path('M0 0 C 0 100 100 100 100 0'))[3] == pytest.approx(75)          # where the curve turns, not its handles
    for wrong, said in (('L 1 1', 'must begin with M'), ('M 1 1 L 2 x', 'unexpected "x"'), ('M 1 1 L 2', 'needs 2 numbers'), ('M 1 1', 'draws nothing')):
        assert said in str(pytest.raises(drawing.DrawingError, drawing.parse_path, wrong).value)


SVG = '''<svg viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7dd3fc"/><stop offset="100%" stop-color="white" stop-opacity="0.5"/></linearGradient></defs>
<style>.roof { fill: #ef4444; }</style>
<rect x="0" y="0" width="400" height="300" fill="url(#sky)"/>
<circle cx="320" cy="60" r="30" fill="gold" stroke="rgb(245,158,11)" stroke-width="3"/>
<g transform="translate(100,100) scale(2)">
  <rect x="0" y="20" width="60" height="40" rx="4" fill="#f8fafc"/>
  <polygon class="roof" points="-5,20 30,-5 65,20"/>
  <rect x="5" y="30" width="10" height="10" fill="#38bdf8" transform="rotate(10 10 35)"/>
</g>
<path d="M0 280 Q 100 240 200 280 T 400 280 V300 H0 Z" style="fill:#22c55e"/>
<line x1="20" y1="20" x2="90" y2="20" stroke="black" stroke-width="2" marker-end="url(#arrow)"/>
<text x="200" y="150" font-size="20" text-anchor="middle" fill="#064e3b" font-weight="bold">House</text>
<image href="https://example.invalid/a.png" width="10" height="10"/><script>alert(1)</script>
</svg>'''


def test_an_svg_drawing_becomes_editable_shapes():
    presentation, result = build([{'type': 'svg', 'id': 'house', 'x': 200, 'y': 240, 'w': 800, 'h': 600, 'svg': SVG}])
    group, = drawn(presentation)
    assert group.shape_type == MSO_SHAPE_TYPE.GROUP and group.name == 'house' and units(group) == (200, 240, 800, 600)
    sky, sun, wall, roof, window, hill, arrow, word = group.shapes
    # The view box of 400 x 300 fits the place exactly: one unit of the drawing is two canvas units.
    assert units(sky) == (200, 240, 800, 600) and sky._element.spPr.find(qn('a:gradFill')).find(qn('a:lin')).get('ang') == '5400000'
    last = sky._element.spPr.find(qn('a:gradFill')).find(qn('a:gsLst'))[1][0]
    assert last.get('val') == 'FFFFFF' and last.find(qn('a:alpha')).get('val') == '50000'
    assert units(sun) == (780, 300, 120, 120) and str(sun.fill.fore_color.rgb) == 'FFD700' and str(sun.line.color.rgb) == 'F59E0B'
    assert sun._element.spPr.find(qn('a:prstGeom')).get('prst') == 'ellipse' and sun.line.width.pt == pytest.approx(3.6, abs=.05)
    assert units(wall) == (400, 520, 240, 160) and wall._element.spPr.find(qn('a:prstGeom')).get('prst') == 'roundRect'    # moved and doubled by its group
    assert str(roof.fill.fore_color.rgb) == 'EF4444' and units(roof) == (380, 420, 280, 100)                               # the colour of its class
    assert window._element.spPr.find(qn('a:custGeom')) is not None                                                          # turned: no longer a plain rectangle
    assert str(hill.fill.fore_color.rgb) == '22C55E' and units(hill)[2] == 800
    assert arrow._element.tag == qn('p:cxnSp') and arrow._element.spPr.find(qn('a:ln')).find(qn('a:tailEnd')) is not None
    run = word.text_frame.paragraphs[0].runs[0]
    assert word.text_frame.text == 'House' and run.font.size.pt == 24 and run.font.bold and str(run.font.color.rgb) == '064E3B'
    assert abs((word.left + word.width / 2) / UNIT - 600) < 2                                                               # anchored at its middle
    assert result['adjusted'] == ['slide 1: shape 1 "house": left out of the drawing, because it cannot be shown as shapes: <image>, <script>']
    assert result['design']['shapes'] == 8 and 'to_fix' not in result


def test_an_svg_is_read_as_text_and_nothing_else():
    assert 'document type or entities is not accepted' in refused([{'type': 'svg', 'svg': '<!DOCTYPE svg [<!ENTITY a "b">]><svg viewBox="0 0 1 1"><rect width="1" height="1"/></svg>'}])
    assert 'not well-formed XML' in refused([{'type': 'svg', 'svg': '<svg viewBox="0 0 9 9"><rect width="1" height="1"></svg>'}])
    assert 'needs a viewBox' in refused([{'type': 'svg', 'svg': '<svg><rect width="1" height="1"/></svg>'}])
    assert 'draws nothing that can be shown' in refused([{'type': 'svg', 'svg': '<svg viewBox="0 0 9 9"><image href="x"/></svg>'}])
    assert 'longer than' in refused([{'type': 'svg', 'svg': '<svg viewBox="0 0 9 9">' + ' ' * drawing.MAX_SVG_CHARS + '</svg>'}])
    many = '<svg viewBox="0 0 9 9">' + '<rect width="1" height="1"/>' * (drawing.MAX_SHAPES + 1) + '</svg>'
    assert f'at most {drawing.MAX_SHAPES} shapes' in refused([{'type': 'svg', 'svg': many}])
    # A drawing with only width and height, shapes reused with <use>, and colours in every way they are written.
    presentation, _ = build([{'type': 'svg', 'x': 0, 'y': 300, 'w': 400, 'h': 200, 'svg':
                              '<svg width="200" height="100"><defs><rect id="r" width="10" height="10" fill="#0f08"/></defs>'
                              '<use href="#r" x="20" y="30"/><circle r="5" fill="rgba(255,0,0,0.5)"/><ellipse rx="4" ry="2" fill="none" stroke="navy"/></svg>'}])
    used, red, ring = drawn(presentation)[0].shapes
    assert units(used) == (40, 360, 20, 20) and used._element.spPr.find(qn('a:solidFill'))[0].find(qn('a:alpha')).get('val') == '53333'
    assert red._element.spPr.find(qn('a:solidFill'))[0].find(qn('a:alpha')).get('val') == '50000'
    assert ring._element.spPr.find(qn('a:noFill')) is not None and str(ring.line.color.rgb) == '000080'


def test_what_is_wrong_with_the_placement_is_named():
    def fix(shapes, **slide):
        return build(shapes, **slide)[1].get('to_fix', [])
    assert fix([{'type': 'rect', 'x': 1500, 'y': 800, 'w': 200, 'h': 200, 'text': 'out'}]) == [
        'slide 1: shape 1 "out" reaches outside the slide (100 units past the right edge, 100 units past the bottom edge); the slide is 1600 x 900 units']
    over = fix([{'type': 'rect', 'x': 100, 'y': 50, 'w': 300, 'h': 100}])
    assert len(over) == 1 and 'lies over the slide\'s title; keep shapes below y = 210' in over[0]
    assert fix([{'type': 'rect', 'x': 100, 'y': 50, 'w': 300, 'h': 100}], title_shown=False) == []
    both = fix([{'type': 'rect', 'x': 100, 'y': 300, 'w': 300, 'h': 100, 'text': 'one'}, {'type': 'rect', 'x': 250, 'y': 340, 'w': 300, 'h': 100, 'text': 'two'}])
    assert both == ['slide 1: shape 1 "one" and shape 2 "two" overlap, and both carry text; move one of them or make them smaller']
    hidden = fix([{'type': 'text', 'x': 100, 'y': 300, 'text': 'label'}, {'type': 'rect', 'x': 50, 'y': 280, 'w': 500, 'h': 200}])
    assert len(hidden) == 1 and 'shape 1 "label" is hidden behind shape 2, which is drawn after it' in hidden[0]
    assert fix([{'type': 'rect', 'x': 50, 'y': 280, 'w': 500, 'h': 200}, {'type': 'text', 'x': 100, 'y': 300, 'text': 'label'}]) == []   # a label on a panel is meant
    assert fix([{'type': 'text', 'x': 100, 'y': 300, 'text': 'label'}, {'type': 'rect', 'x': 50, 'y': 280, 'w': 500, 'h': 200, 'opacity': 30}]) == []
    small = fix([{'type': 'rect', 'x': 100, 'y': 300, 'w': 60, 'h': 30, 'text': 'A long text that cannot fit here at all, no matter what'}])
    assert len(small) == 1 and 'the text does not fit even at 9 pt; make the shape larger or the text shorter' in small[0]
    pale = fix([{'type': 'rect', 'x': 100, 'y': 300, 'w': 300, 'h': 80, 'text': 'A', 'fill': 'FFFFFF', 'color': 'FEFEFE'}])
    assert len(pale) == 1 and 'hard to read on FFFFFF' in pale[0]


def test_text_is_fitted_and_readable_without_being_asked():
    presentation, result = build([
        {'type': 'rect', 'x': 100, 'y': 300, 'w': 300, 'h': 80, 'text': 'A rather long text for this box', 'size': 28},
        {'type': 'rect', 'x': 500, 'y': 300, 'w': 300, 'h': 200, 'text': 'dark', 'fill': '111827'},
        {'type': 'rect', 'x': 900, 'y': 300, 'w': 400, 'h': 200, 'text': 'internationalisation'}])
    shrunk, dark, word = drawn(presentation)
    assert result['adjusted'] == ['slide 1: shape 1 "A rather long text for t": the text was set at 16 pt to fit the shape (asked for 28 pt)']
    assert shrunk.text_frame.paragraphs[0].runs[0].font.size.pt == 16
    assert str(dark.text_frame.paragraphs[0].runs[0].font.color.rgb) == 'FFFFFF'           # white on a dark fill, though the theme's text is dark
    size = word.text_frame.paragraphs[0].runs[0].font.size.pt
    assert size < 28 and drawing._WORD.findall('internationalisation 日本語 abc') == ['internationalisation', 'abc']   # a word is kept whole
    assert slides._units('internationalisation') * size / 72 * 1.12 <= 400 / 120 - .16


@pytest.mark.parametrize('shapes, said', [
    ([{'type': 'blob'}], 'unknown type "blob". Types are: shapes: rect'),
    ([{'type': 'rect', 'text': 'a'}], 'needs x, y, w and h (canvas units; the slide is 1600 x 900'),
    ([{'type': 'rect', 'x': 1, 'y': 1, 'w': 9, 'h': 9, 'colour': 'red'}], 'a rect does not take colour. It takes: align, bold, color'),
    ([{'type': 'rect', 'x': 1, 'y': 1, 'w': 9, 'h': 9, 'fill': 'sunny'}], '"sunny" is not a colour'),
    ([{'type': 'rect', 'x': 1, 'y': 1, 'w': 9, 'h': 9, 'fill': {'gradient': ['red']}}], 'a gradient is {"gradient": [colour, colour, ...]'),
    ([{'type': 'text', 'x': 1, 'y': 1}], 'a text shape needs text'),
    ([{'type': 'polygon', 'points': [[1, 2]]}], 'points must be a list of at least 3 [x, y] pairs'),
    ([{'type': 'connector', 'from': 'a'}], 'a connector needs from and to'),
    ([], 'a canvas slide needs shapes'),
    ([{'type': 'rect', 'x': 1, 'y': 1, 'w': 9, 'h': 9}] * (drawing.MAX_SHAPES + 1), f'a canvas holds at most {drawing.MAX_SHAPES} shapes'),
])
def test_a_canvas_that_cannot_be_drawn_says_what_it_needs(shapes, said):
    assert said in refused(shapes)


def test_the_tool_describes_the_canvas_only_as_far_as_it_is_built():
    described = slides.PPTX_WRITE_DESCRIPTION
    assert all(name in described for name in drawing.PRESETS) and all(name in described for name in ('row', 'grid', 'flow', 'svg', 'connector', 'to_fix'))
    assert slides.SLIDE_SCHEMA['properties']['layout']['enum'][-1] == 'canvas' and slides.SLIDE_SCHEMA['properties']['shapes']['items']['required'] == ['type']
    assert 'canvas' in slides.SLIDES_POLICY and 'to_fix' in slides.SLIDES_POLICY
    json.dumps(slides.SLIDE_SCHEMA)


# --- the picture of a slide ---------------------------------------------------------------------

def picture(presentation, number=1, **options):
    shot = slideview.render(presentation, number, **options)
    return shot, Image.open(io.BytesIO(shot['png'])).convert('RGB')


def test_a_slide_is_drawn_as_a_picture_from_the_file():
    presentation, _ = build([
        {'type': 'rect', 'x': 200, 'y': 300, 'w': 400, 'h': 200, 'fill': 'FF0000', 'line': 'none'},
        {'type': 'ellipse', 'x': 800, 'y': 300, 'w': 400, 'h': 400, 'fill': '0000FF', 'line': 'none'},
        {'type': 'polygon', 'points': [[200, 600], [600, 600], [400, 800]], 'fill': '00FF00', 'line': 'none'},
        {'type': 'rect', 'x': 1300, 'y': 300, 'w': 200, 'h': 200, 'fill': {'gradient': ['000000', 'FFFFFF'], 'angle': 0}, 'line': 'none'},
        {'type': 'rect', 'x': 1300, 'y': 600, 'w': 200, 'h': 200, 'fill': '000000', 'line': 'none', 'opacity': 50},
        {'type': 'line', 'x1': 100, 'y1': 870, 'x2': 1500, 'y2': 870, 'line': 'FF00FF', 'line_width': 6}], title_shown=False)
    saved = io.BytesIO()
    presentation.save(saved)
    shot, image = picture(Presentation(io.BytesIO(saved.getvalue())))      # from the file, as a reader of it would
    assert (shot['width'], shot['height'], shot['slides'], shot['left_out']) == (1280, 720, 1, 0) and image.size == (1280, 720)

    def at(x, y):   # the colour at a place given in canvas units
        return image.getpixel((round(x * .8), round(y * .8)))
    assert at(400, 400) == (255, 0, 0) and at(1000, 500) == (0, 0, 255) and at(400, 650) == (0, 255, 0)
    assert at(810, 310) == (255, 255, 255) and at(100, 100) == (255, 255, 255)        # the corner of the ellipse's frame, and the empty slide
    dark, light = at(1310, 400), at(1490, 400)
    assert dark[0] < 40 and light[0] > 215                                            # the gradient runs from left to right
    assert all(118 <= channel <= 138 for channel in at(1400, 700))                    # half see-through black on white
    assert at(800, 870) == (255, 0, 255)
    with pytest.raises(slideview.ViewError, match='slide must be a number from 1 to 1'):
        slideview.render(presentation, 2)
    _, lined = picture(presentation, grid=True)
    assert lined.getpixel((round(400 * .8), 80)) != (255, 255, 255) and image.getpixel((round(400 * .8), 80)) == (255, 255, 255)   # the line at 400 units


def test_every_layout_and_a_drawing_can_be_pictured():
    presentation = Presentation()
    slides.build(presentation, {'slides': [
        {'title': '表紙', 'layout': 'cover', 'subtitle': '副題'}, {'title': '章', 'layout': 'section'},
        {'title': '数字', 'layout': 'kpi', 'value': '3.1%', 'label': '成長率'}, {'title': '要点', 'body': ['一つ目', '二つ目']},
        {'title': '比較', 'layout': 'two_column', 'left': ['a'], 'right': ['b']},
        {'title': '表', 'layout': 'table', 'table': [['国', '値'], ['日本', '1.1']]},
        *[{'title': kind, 'layout': 'chart', 'chart': {'type': kind, 'categories': ['a', 'b'], 'series': [{'name': 's', 'values': [1, 2]}]}}
          for kind in slides.CHARTS],
        {'title': '絵', 'layout': 'canvas', 'shapes': [{'type': 'svg', 'svg': SVG}, {'type': 'grid', 'x': 1100, 'y': 300, 'w': 400, 'h': 400,
                                                                                      'shapes': [{'type': kind, 'text': 'x'} for kind in drawing.PRESETS]}]},
        {'title': '流れ', 'layout': 'canvas', 'shapes': [{'type': 'flow', 'direction': 'down', 'nodes': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}, {'id': 'c', 'text': 'C'}],
                                                           'edges': [['a', 'b'], ['a', 'c', 'x'], ['c', 'a']]}]}]})
    background = (15, 23, 42)   # the default theme's
    for number in range(1, len(presentation.slides) + 1):
        shot, image = picture(presentation, number)
        assert shot['left_out'] == 0 and image.size == (1280, 720)
        colours = image.getcolors(1 << 20)
        assert len(colours) > 3, number                                               # something is drawn on every slide
        if number != 2:                                                               # a section slide is filled with the accent colour
            assert background in {colour for _, colour in colours}, number
    # Every named shape has an outline of its own; a name this does not know is drawn as its frame.
    for kind, (_, _, _, name) in drawing.PRESETS.items():
        outline = slideview.preset(name, 200, 100)
        assert outline and all(len(points) >= 2 for points, _ in outline), kind
        if kind not in {'rect', 'callout'}:
            assert outline != slideview.preset('unknownShape', 200, 100), kind
        for points, _ in outline:
            assert all(-1 <= x <= 201 and -1 <= y <= 126 for x, y in points), kind


def executor(tmp_path):
    return ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))


async def test_the_file_tool_draws_a_slide_and_keeps_the_picture_for_its_caller(tmp_path):
    tools = executor(tmp_path)
    assert 'pptx_view' in {tool['name'] for tool in tools.schemas()}
    path = str(tmp_path / 'deck.pptx')
    written = await tools.execute('pptx_write', {'path': path, 'expected_sha256': 'missing', 'slides': [
        {'title': 'T', 'layout': 'canvas', 'shapes': [{'type': 'rect', 'x': 200, 'y': 300, 'w': 400, 'h': 200, 'text': 'A'}]}, {'title': 'B', 'body': ['x']}]})
    result = await tools.execute('pptx_view', {'path': path, 'slide': 2, 'grid': True})
    assert {key: result[key] for key in ('slide', 'slides', 'width', 'height', 'sha256')} == {
        'slide': 2, 'slides': 2, 'width': 1280, 'height': 720, 'sha256': written['sha256']}
    assert tools.pictures[result['picture_id']][:8] == b'\x89PNG\r\n\x1a\n' and 'png' not in json.dumps(result)   # the result itself is text
    for wrong, said in (({'path': path, 'slide': 3}, 'slide must be a number from 1 to 2'), ({'path': path, 'slide': '1'}, 'slide must be a number'),
                        ({'path': path, 'slide': 1, 'grid': 'yes'}, 'grid must be true or false'), ({'path': path}, 'required argument slide is missing')):
        with pytest.raises(HarnessError, match=said):
            await tools.execute('pptx_view', wrong)
    for _ in range(12):                                                               # pictures nobody takes do not pile up
        await tools.execute('pptx_view', {'path': path, 'slide': 1})
    assert len(tools.pictures) == 8
    read = await tools.execute('pptx_read', {'path': path})
    assert read['slides'][0]['shapes'][-1]['paragraphs'] == ['A']
    # The words inside a drawing are read too, so a model that takes no picture can check what it drew.
    nested = '<svg viewBox="0 0 100 100"><rect width="100" height="100"/><text x="10" y="20">sun</text><g><text x="10" y="60">hill</text></g></svg>'
    await tools.execute('pptx_write', {'path': str(tmp_path / 'drawn.pptx'), 'expected_sha256': 'missing', 'slides': [
        {'title': 'D', 'layout': 'canvas', 'shapes': [{'type': 'svg', 'svg': SVG}, {'type': 'group', 'shapes': [
            {'type': 'rect', 'x': 1200, 'y': 300, 'w': 200, 'h': 100, 'text': 'box'}, {'type': 'svg', 'x': 1200, 'y': 500, 'w': 200, 'h': 200, 'svg': nested}]},
            {'type': 'svg', 'x': 0, 'y': 700, 'w': 100, 'h': 100, 'svg': '<svg viewBox="0 0 9 9"><rect width="9" height="9"/></svg>'}]}]})
    drawn_shapes = (await tools.execute('pptx_read', {'path': str(tmp_path / 'drawn.pptx')}))['slides'][0]['shapes']
    assert [row['group'] for row in drawn_shapes if 'group' in row] == [['House'], ['box', 'sun', 'hill']]      # a drawing without words is not listed
    with pytest.raises(HarnessError, match='Selected shape has no text frame'):
        await tools.execute('pptx_edit', {'path': str(tmp_path / 'drawn.pptx'), 'expected_sha256': (await tools.execute('pptx_read', {'path': str(tmp_path / 'drawn.pptx')}))['sha256'],
                                          'operations': [{'slide': 0, 'shape': next(row['shape'] for row in drawn_shapes if 'group' in row), 'paragraph': 0, 'text': 'x'}]})


def test_each_kind_of_model_connection_is_told_that_the_picture_is_a_slide():
    messages = [{'role': 'user', 'content': 'look'},
                {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'c0', 'name': 'pptx_view', 'arguments': {}}]},
                {'role': 'tool', 'tool_call_id': 'c0', 'name': 'pptx_view', 'content': '{"slide": 1}'}]
    slide = {'c0': {'media_type': 'image/png', 'data': 'QUJD', 'kind': 'slide'}}
    screen = {'c0': {'media_type': 'image/png', 'data': 'QUJD'}}
    assert SLIDE_PICTURE_TEXT in json.dumps(_openai_messages(messages, slide)) and PICTURE_TEXT not in json.dumps(_openai_messages(messages, slide))
    assert SLIDE_PICTURE_TEXT in json.dumps(_local_messages(messages, '', slide)) and PICTURE_TEXT in json.dumps(_local_messages(messages, '', screen))
    assert '"type": "image"' in json.dumps(_anthropic_messages(messages, slide)) and 'pptx_view' in SLIDE_PICTURE_TEXT


CANVAS = {'title': '図', 'layout': 'canvas', 'shapes': [{'type': 'rect', 'x': 200, 'y': 300, 'w': 400, 'h': 200, 'text': 'A'}]}


async def test_a_model_looks_at_the_slide_it_made_and_the_person_at_the_screen_can_too(tmp_path):
    seen = []

    def step(answer):
        async def respond(profile, messages):
            seen.append((dict(profile.get('_images') or {}), json.dumps(messages, default=str)))
            return answer(messages) if callable(answer) else answer
        return respond
    client = ScriptClient([])
    engine, work = configured(tmp_path, client)
    path = str(work / 'deck.pptx')
    client.responses += [step(reply(calls=[('pptx_write', {'path': path, 'expected_sha256': 'missing', 'slides': [CANVAS]})])),
                         step(reply(calls=[('pptx_view', {'path': path, 'slide': 1})])), step(reply(text='The box stands on the left.')),
                         step(reply(calls=[('finish_work', {'summary': 'スライドを作りました。'})]))]
    try:
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='図のスライドを 1 枚作ってください'), 20)
        await settled(engine)
        engine.enqueue(pm, '終えてください')
        await settled(engine)
        assert len(seen) == 4 and seen[0][0] == {} and seen[1][0] == {}
        (ident, shot), = seen[2][0].items()
        assert shot['kind'] == 'slide' and shot['media_type'] == 'image/png' and base64.b64decode(shot['data'])[:4] == b'\x89PNG'
        assert seen[3][0] == seen[2][0]                                              # while its result is among the messages
        assert all(shot['data'] not in text for _, text in seen)                     # beside the conversation, not in it
        assert shot['data'] not in json.dumps(pm.conversation, default=str) and shot['data'] not in json.dumps(pm.logs, default=str)
        result = json.loads(next(m['content'] for m in pm.conversation if m.get('role') == 'tool' and m.get('name') == 'pptx_view'))
        assert result['picture'] == 'attached to this result' and result['slides'] == 1 and 'picture_id' not in result
        assert run['_slide_views'] == 1 and not run['_executor'].pictures
        assert any('スライドの絵を 1 枚作り' in row['text'] and 'deck.pptx の 1 枚目' in row['text'] for row in engine.events if row['kind'] == 'screen')
        # The person at the screen: a picture of a file this work saved, asked for by its name.
        shown = await engine.slide_picture(run['id'], 'deck.pptx', 1)
        assert (shown['name'], shown['slide'], shown['slides'], shown['width'], shown['height']) == ('deck.pptx', 1, 1, 1280, 720)
        assert base64.b64decode(shown['png'])[:4] == b'\x89PNG'
        assert base64.b64decode((await engine.slide_picture(run['id'], 'deck.pptx', 1, grid=True))['png']) != base64.b64decode(shown['png'])
        (work / 'other.pptx').write_bytes((work / 'deck.pptx').read_bytes())
        for name, number, said in (('other.pptx', 1, '保存したファイルの一覧にありません'), ('deck.pptx', 5, 'プレビューを作れません: slide must be a number from 1 to 1'),
                                   ('notes.txt', 1, '.pptx ファイルです'), (path, 1, '保存したファイルの一覧にありません')):
            with pytest.raises(ValueError, match=said):
                await engine.slide_picture(run['id'], name, number)
        with pytest.raises(ValueError, match='見つかりません'):
            await engine.slide_picture('nowhere', 'deck.pptx', 1)
        run['_slide_views'] = SLIDE_VIEW_LIMIT
        with pytest.raises(ValueError, match=f'{SLIDE_VIEW_LIMIT} 回まで'):
            await engine.execute_tool(run, pm, 'pptx_view', {'path': path, 'slide': 1})
    finally:
        await asyncio.wait_for(engine.close(), 20)


async def test_the_picture_of_a_slide_is_offered_only_where_it_can_be_seen(tmp_path):
    offered = []

    class Listing(ScriptClient):
        async def complete(self, profile, messages, tools, system, limits, *, conversation_id=None):
            offered.append({tool['name'] for tool in tools})
            return await super().complete(profile, messages, tools, system, limits, conversation_id=conversation_id)
    engine, work = configured(tmp_path, Listing([reply(calls=[('finish_work', {'summary': '済'})]), reply(calls=[('finish_work', {'summary': '済'})])]))
    try:
        await asyncio.wait_for(start(engine, max_workers=0, task='報告書をまとめてください'), 20)
        await settled(engine)
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='スライドを作ってください'), 20)
        await settled(engine)
        assert 'pptx_view' not in offered[0] and 'pptx_write' in offered[0]          # other work does not carry it
        assert 'pptx_view' in offered[1]
        pm._screen_refused = 'HTTP 400'                                              # a connection that turned a picture away
        assert not engine._slide_view_ready(run, pm)
        with pytest.raises(ValueError, match='pptx_view はもう呼ばず'):
            await engine.execute_tool(run, pm, 'pptx_view', {'path': str(work / 'deck.pptx'), 'slide': 1})
    finally:
        await asyncio.wait_for(engine.close(), 20)


async def test_a_model_connection_that_cannot_take_the_picture_goes_on_by_the_text(tmp_path):
    seen = []
    client = ScriptClient([])
    engine, work = configured(tmp_path, client)
    path = str(work / 'deck.pptx')

    async def answers(profile, messages):
        seen.append((bool(profile.get('_images')), profile.get('_live_note') or ''))
        if profile.get('_images'):
            raise ProviderError('Provider returned HTTP 400; response body withheld', status=400)
        return reply(calls=[('finish_work', {'summary': '絵は見られませんでした。'})])
    client.responses += [reply(calls=[('pptx_write', {'path': path, 'expected_sha256': 'missing', 'slides': [CANVAS]})]),
                         reply(calls=[('pptx_view', {'path': path, 'slide': 1})]), answers, answers]
    try:
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='スライドを作ってください'), 20)
        await settled(engine)
        assert [with_picture for with_picture, _ in seen] == [True, False]
        assert SLIDE_REFUSED_NOTE not in seen[0][1] and SLIDE_REFUSED_NOTE in seen[1][1]
        assert pm._screen is None and pm._screen_refused == 'HTTP 400' and pm._picture_refused == 'slide' and pm.status == 'done'
        assert any('スライドの絵を受け取れませんでした（HTTP 400）' in row['text'] for row in engine.events if row['kind'] == 'screen')
    finally:
        await asyncio.wait_for(engine.close(), 20)


async def test_a_deck_of_finished_work_can_still_be_looked_at_from_the_history(tmp_path):
    engine, work = configured(tmp_path, ScriptClient([]))
    path = str(work / 'deck.pptx')
    engine.client.responses += [reply(calls=[('pptx_write', {'path': path, 'expected_sha256': 'missing', 'slides': [CANVAS]})]),
                                reply(calls=[('finish_work', {'summary': 'スライドを作りました。'})])]
    try:
        run, _ = await asyncio.wait_for(start(engine, max_workers=0, task='deck.pptx に図のスライドを作ってください'), 20)
        await settled(engine)
        assert run['status'] == 'done'
    finally:
        await asyncio.wait_for(engine.close(), 20)
    settings = Settings(tmp_path / 'state')
    restored = Engine(settings, ScriptClient([]))
    try:
        assert run['id'] in restored._archives and not restored.runs
        # The folders that are allowed now decide, not those of the time the work ran.
        with pytest.raises(ValueError, match='プレビューを作れません'):
            await restored.slide_picture(run['id'], 'deck.pptx', 1)
        settings.value['paths'] = {'read_roots': [str(work)], 'write_roots': [], 'deny_roots': []}
        shown = await restored.slide_picture(run['id'], 'deck.pptx', 1)
        assert shown['slides'] == 1 and base64.b64decode(shown['png'])[:4] == b'\x89PNG'
        with pytest.raises(ValueError, match='保存したファイルの一覧にありません'):
            await restored.slide_picture(run['id'], 'other.pptx', 1)
    finally:
        await asyncio.wait_for(restored.close(), 20)


async def test_the_page_asks_for_the_picture_by_the_name_of_a_saved_file(tmp_path):
    async with serving(tmp_path) as (auth, app, client):
        assert (await client.get(auth.origin + '/api/runs/x/slide-picture?name=deck.pptx&slide=1')).status == 401
        await bootstrap(auth, client)
        engine = app[APP_KEY]
        work = tmp_path / 'files'
        work.mkdir()
        engine.settings.value['providers'][0]['model'] = 'fixture'
        engine.settings.value['paths'] = {'read_roots': [str(work)], 'write_roots': [str(work)], 'deny_roots': []}
        engine.kick = lambda agent: None
        run, pm = await start(engine, max_workers=0, task='スライドを作ってください')
        await engine.execute_tool(run, pm, 'pptx_write', {'path': str(work / 'deck.pptx'), 'expected_sha256': 'missing', 'slides': [CANVAS, CANVAS]})
        endpoint = auth.origin + f'/api/runs/{run["id"]}/slide-picture'
        answer = await client.get(endpoint, params={'name': 'deck.pptx', 'slide': '2', 'grid': '1'})
        shown = await answer.json()
        assert answer.status == 200 and shown['ok'] is True and (shown['slide'], shown['slides'], shown['width']) == (2, 2, 1280)
        assert base64.b64decode(shown['png'])[:4] == b'\x89PNG' and 'no-store' in answer.headers.get('Cache-Control', '')
        for params in ({'name': 'deck.pptx', 'slide': '3'}, {'name': 'deck.pptx', 'slide': 'x'}, {'name': 'deck.pptx', 'slide': '1', 'path': 'x'},
                       {'name': str(work / 'deck.pptx'), 'slide': '1'}, {'name': '../files/deck.pptx', 'slide': '1'}, {'slide': '1'},
                       {'name': 'deck.pptx', 'slide': '1', 'grid': 'yes'}):
            refused = await client.get(endpoint, params=params)
            assert refused.status == 400 and 'png' not in await refused.json(), params
        await engine.close()


def test_the_page_shows_a_saved_deck_slide_by_slide():
    app = (ROOT / 'static/app.js').read_text(encoding='utf-8')
    page = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    server = (ROOT / 'workbench/server.py').read_text(encoding='utf-8')
    assert "/slide-picture?name=${encodeURIComponent(view.name)}" in app and "add_get('/api/runs/{id}/slide-picture', slide_picture)" in server
    assert 'deliverable-preview' in app and 'openSlidePreview(run.id,text(file.name))' in app
    assert all(f'id="{ident}"' in page for ident in ('slidePreviewDialog', 'slidePreviewImage', 'slidePreviewPrev', 'slidePreviewNext', 'slidePreviewGrid'))
    assert 'image.src=`data:image/png;base64,${result.png}`' in app            # the picture is shown from the answer; nothing is kept
    assert 'localStorage' not in app and 'sessionStorage' not in app
    (ROOT / 'static/styles.css').read_bytes().decode('cp1252')
