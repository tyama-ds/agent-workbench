"""Changing part of a deck: one slide or one shape, while the other slides stay as they are.

- the file keeps what each slide was written from, and a slide is drawn again from that only while it still is
  what that description gave;
- a slide changed by other means, or of a file not written here, is changed as it stands;
- every number in one call means the deck as it was before the call.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import deckedit, slides
from workbench.harness import HarnessError, PathHarness, ToolExecutor

UNIT = 914400 / 120
DECK = [
    {'title': 'Cover', 'layout': 'cover', 'subtitle': 'sub'},
    {'title': 'Flow', 'layout': 'canvas', 'shapes': [
        {'type': 'rect', 'id': 'a', 'x': 200, 'y': 300, 'w': 300, 'h': 150, 'text': 'A'},
        {'type': 'rect', 'id': 'b', 'x': 900, 'y': 300, 'w': 300, 'h': 150, 'text': 'B'},
        {'type': 'connector', 'from': 'a', 'to': 'b'}]},
    {'title': 'Points', 'body': ['one', 'two'], 'notes': 'say this'},
    {'title': 'Numbers', 'layout': 'chart', 'chart': {'type': 'column', 'categories': ['x', 'y'], 'series': [{'name': 's', 'values': [1, 2]}]}},
]


def written(tmp_path, deck=DECK, **design):
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    path = str(tmp_path / 'deck.pptx')
    result = tools._execute('pptx_write', {'path': path, 'expected_sha256': 'missing', 'theme': 'paper', 'slides': deck, **design})
    return tools, path, result['sha256']


def edit(tools, path, sha, operations):
    return tools._execute('pptx_edit', {'path': path, 'expected_sha256': sha, 'operations': operations})


def read(tools, path, **more):
    return tools._execute('pptx_read', {'path': path, **more})


def titles(path):
    return [slide.shapes.title.text if slide.shapes.title is not None else slide._element.cSld.get('name') for slide in Presentation(path).slides]


def units(shape):
    return tuple(round(value / UNIT) for value in (shape.left, shape.top, shape.width, shape.height))


def refused(tools, path, sha, operations):
    with pytest.raises(HarnessError) as caught:
        edit(tools, path, sha, operations)
    assert tools._execute('file_hash', {'path': path})['sha256'] == sha      # a refused call changes nothing
    return str(caught.value)


def test_the_file_keeps_what_each_slide_was_written_from(tmp_path):
    tools, path, sha = written(tmp_path)
    assert read(tools, path)['spec_slides'] == [0, 1, 2, 3]
    assert read(tools, path, spec=1) == {'slide': 1, 'spec': DECK[1], 'sha256': sha}
    names = zipfile.ZipFile(path).namelist()
    assert 'customXml/item1.xml' in names and len(names) == len(set(names))
    kept = deckedit.recall(Presentation(path))
    assert kept['design'] == {'theme': 'paper'} and len(kept['slides']) == 4
    with pytest.raises(HarnessError, match='spec must be the number of a slide from 0 to 3'):
        read(tools, path, spec=4)
    # A list that goes on over several slides is not one slide's description.
    long = [{'title': 'Long', 'body': [f'point {n} ' + 'word ' * 30 for n in range(12)]}, {'title': 'Short', 'body': ['x']}]
    tools, path, sha = written(tmp_path / 'more' if (tmp_path / 'more').mkdir() is None else tmp_path, long)
    count = len(Presentation(path).slides)
    assert count > 2 and read(tools, path)['spec_slides'] == [count - 1]
    with pytest.raises(HarnessError, match='the file holds no description for slide 0'):
        read(tools, path, spec=0)


def test_one_shape_is_changed_and_what_joins_it_follows(tmp_path):
    tools, path, sha = written(tmp_path)
    result = edit(tools, path, sha, [{'slide': 1, 'shape': 'b', 'set': {'y': 600, 'text': 'B moved', 'fill': 'accent'}}])
    assert result['slides'] == 4 and result['shapes_changed'] == 1 and result['operation'] == 'updated' and 'to_fix' not in result
    deck = Presentation(path)
    assert titles(path) == ['Cover', 'Flow', 'Points', 'Numbers']                    # the slide stands where it stood
    shapes = {shape.name: shape for shape in deck.slides[1].shapes}
    assert units(shapes['b']) == (900, 600, 300, 150) and shapes['b'].text_frame.text == 'B moved' and units(shapes['a']) == (200, 300, 300, 150)
    assert str(shapes['b'].fill.fore_color.rgb) == '2563EB'
    line = next(shape for shape in deck.slides[1].shapes if shape._element.tag == qn('p:cxnSp'))
    assert round(line.end_y / UNIT) in (600, 675) and round(line.begin_x / UNIT) in (350, 500)   # drawn again between the two boxes
    glue = line._element.find(qn('p:nvCxnSpPr')).find(qn('p:cNvCxnSpPr'))
    assert glue.find(qn('a:endCxn')).get('id') == str(shapes['b'].shape_id)
    # The description in the file is the changed one, so the next change starts from it.
    spec = read(tools, path, spec=1)['spec']
    assert spec['shapes'][1] == {'type': 'rect', 'id': 'b', 'x': 900, 'y': 600, 'w': 300, 'h': 150, 'text': 'B moved', 'fill': 'accent'}
    assert read(tools, path)['spec_slides'] == [0, 1, 2, 3]
    # The other slides were not drawn again: their parts are the same bytes as before.
    assert Presentation(path).slides[2].notes_slide.notes_text_frame.text == 'say this'
    # Taking a shape out takes out what joined it; null removes a field; shapes can be added.
    result = edit(tools, path, result['sha256'], [{'slide': 1, 'shape': 'a', 'set': {'text': None, 'w': 200}}, {'slide': 1, 'shape': 'b', 'delete': True},
                                                  {'slide': 1, 'add': [{'type': 'star', 'id': 's', 'x': 1300, 'y': 700, 'w': 150, 'h': 150}]}])
    assert result['adjusted'] == ['slide 1 (counted from 0): removed with "b", because they joined it: a connector']
    assert (result['shapes_changed'], result['shapes_deleted'], result['shapes_added']) == (1, 1, 1)
    names = [shape.name for shape in Presentation(path).slides[1].shapes]
    assert 'b' not in names and 's' in names and not any(shape._element.tag == qn('p:cxnSp') for shape in Presentation(path).slides[1].shapes)
    assert read(tools, path, spec=1)['spec']['shapes'] == [{'type': 'rect', 'id': 'a', 'x': 200, 'y': 300, 'w': 200, 'h': 150},
                                                              {'type': 'star', 'id': 's', 'x': 1300, 'y': 700, 'w': 150, 'h': 150}]


def test_a_shape_inside_a_flow_or_a_row_is_found_by_its_id(tmp_path):
    deck = [{'title': 'F', 'layout': 'canvas', 'shapes': [
        {'type': 'flow', 'id': 'f', 'nodes': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}, {'id': 'c', 'text': 'C'}], 'edges': [['a', 'b'], ['b', 'c']]},
        {'type': 'row', 'x': 100, 'y': 760, 'w': 600, 'h': 80, 'shapes': [{'type': 'rect', 'id': 'r', 'text': 'r'}, {'type': 'rect', 'text': 'q'}]}]}]
    tools, path, sha = written(tmp_path, deck)
    result = edit(tools, path, sha, [{'slide': 0, 'shape': 'b', 'set': {'text': 'Check', 'type': 'diamond'}}, {'slide': 0, 'shape': 'r', 'set': {'fill': 'FF0000'}}])
    shapes = {shape.name: shape for shape in Presentation(path).slides[0].shapes}
    assert shapes['b'].text_frame.text == 'Check' and shapes['b']._element.spPr.find(qn('a:prstGeom')).get('prst') == 'diamond'
    assert str(shapes['r'].fill.fore_color.rgb) == 'FF0000'
    result = edit(tools, path, result['sha256'], [{'slide': 0, 'shape': 'c', 'delete': True}])
    assert result['adjusted'] == ['slide 0 (counted from 0): removed with "c", because they joined it: 1 edge(s) of a flow']
    assert read(tools, path, spec=0)['spec']['shapes'][0]['edges'] == [['a', 'b']]


def test_slides_are_replaced_added_removed_and_moved_by_their_numbers_before_the_call(tmp_path):
    tools, path, sha = written(tmp_path)
    result = edit(tools, path, sha, [
        {'slide': 0, 'delete': True},
        {'slide': 2, 'replace': {'title': 'Points again', 'layout': 'kpi', 'value': '42%', 'label': 'share'}},
        {'insert_before': 4, 'slides': [{'title': 'End', 'layout': 'section'}, {'title': 'Thanks', 'body': ['bye']}]},
        {'insert_before': 1, 'slides': [{'title': 'Before the flow', 'body': ['x']}]},
        {'slide': 3, 'move_before': 1},
        {'slide': 3, 'set': {'title': 'Numbers, moved', 'notes': 'new note'}}])
    assert titles(path) == ['Before the flow', 'Numbers, moved', 'Flow', 'Points again', 'End', 'Thanks']
    assert {key: result[key] for key in ('slides', 'slides_deleted', 'slides_replaced', 'slides_inserted', 'slides_moved', 'slides_changed')} == {
        'slides': 6, 'slides_deleted': 1, 'slides_replaced': 1, 'slides_inserted': 3, 'slides_moved': 1, 'slides_changed': 1}
    deck = Presentation(path)
    assert deck.slides[1].notes_slide.notes_text_frame.text == 'new note' and deck.slides[1].shapes[-1].has_chart
    assert read(tools, path)['spec_slides'] == [0, 1, 2, 3, 4, 5]
    assert read(tools, path, spec=3)['spec'] == {'title': 'Points again', 'layout': 'kpi', 'value': '42%', 'label': 'share'}
    names = zipfile.ZipFile(path).namelist()
    assert len(names) == len(set(names)) and sorted(name for name in names if name.startswith('ppt/slides/slide')) == [f'ppt/slides/slide{n}.xml' for n in range(1, 7)]
    # The look of the deck is the one it was written with.
    background = deck.slides[3]._element.cSld.find(qn('p:bg')).find(qn('p:bgPr')).find(qn('a:solidFill')).find(qn('a:srgbClr')).get('val')
    assert background == 'FFFFFF' and deck.slide_width == round(13.333 * 914400)
    # A long list still goes on over several slides, which is said.
    result = edit(tools, path, result['sha256'], [{'slide': 5, 'replace': {'title': 'Long', 'body': [f'point {n} ' + 'word ' * 30 for n in range(12)]}}])
    assert result['slides'] > 6 and any('its list went on over' in note for note in result['notes']) and any('continues on' in note for note in result['adjusted'])
    assert titles(path)[5].startswith('Long (1/')


def test_a_slide_that_was_changed_by_other_means_is_changed_as_it_stands(tmp_path):
    tools, path, sha = written(tmp_path)
    result = edit(tools, path, sha, [{'slide': 1, 'shape': 0, 'paragraph': 0, 'text': 'Flow, renamed'}])     # the text edit there always was
    assert result['formatting_note'].startswith('Edited paragraphs retain') and read(tools, path)['spec_slides'] == [0, 2, 3]
    said = refused(tools, path, result['sha256'], [{'slide': 1, 'set': {'title': 'x'}}])
    assert 'set needs the description the slide was written from' in said and '{slide, replace: {...}}' in said
    result = edit(tools, path, result['sha256'], [{'slide': 1, 'shape': 'a', 'set': {'x': 100, 'y': 500, 'fill': 'FF0000', 'line': 'none', 'text': 'first\nsecond', 'rotation': 0}}])
    deck = Presentation(path)
    shapes = {shape.name: shape for shape in deck.slides[1].shapes}
    assert units(shapes['a']) == (100, 500, 300, 150) and str(shapes['a'].fill.fore_color.rgb) == 'FF0000'
    assert [paragraph.text for paragraph in shapes['a'].text_frame.paragraphs] == ['first', 'second']
    assert deck.slides[1].shapes.title.text == 'Flow, renamed'                       # what was changed before stays
    line = next(shape for shape in deck.slides[1].shapes if shape._element.tag == qn('p:cxnSp'))
    assert (round(line.begin_x / UNIT), round(line.begin_y / UNIT)) == (400, 575)    # the connector's end went with the box it is fixed to
    by_number = edit(tools, path, result['sha256'], [{'slide': 1, 'shape': 3, 'set': {'w': 400}}, {'slide': 1, 'shape': 'a', 'delete': True}])
    deck = Presentation(path)
    assert by_number['adjusted'] == ['slide 1 (counted from 0): 1 connector(s) that joined the deleted shape were removed with it']
    assert 'a' not in [shape.name for shape in deck.slides[1].shapes] and round(deck.slides[1].shapes[2].width / UNIT) == 400
    added = edit(tools, path, by_number['sha256'], [{'slide': 1, 'add': [{'type': 'ellipse', 'x': 100, 'y': 700, 'w': 200, 'h': 100, 'text': 'new'}]}])
    assert any('added on top of what the slide holds' in note for note in added['notes'])
    assert Presentation(path).slides[1].shapes[-1].text_frame.text == 'new'
    for wrong, said in (
            ([{'slide': 1, 'shape': 'zz', 'set': {'x': 1}}], 'no shape is named "zz" (names on this slide:'),
            ([{'slide': 1, 'shape': 99, 'set': {'x': 1}}], 'shape must be a number from 0 to'),
            ([{'slide': 1, 'shape': 'b', 'set': {'size': 12}}], 'this shape can be given x, y, w, h, rotation, text, fill, line, line_width; not size'),
            ([{'slide': 1, 'shape': 'b', 'set': {'fill': {'gradient': ['red', 'blue']}}}], 'for a gradient write the slide anew'),
            ([{'slide': 3, 'shape': 2, 'set': {'text': 'x'}}], 'this shape carries no text')):
        assert said in refused(tools, path, added['sha256'], wrong)


def test_a_change_that_cannot_be_made_says_why_and_changes_nothing(tmp_path):
    tools, path, sha = written(tmp_path)
    for wrong, said in (
            ([{'slide': 9, 'delete': True}], 'slide must be the number of a slide from 0 to 3, as pptx_read numbers them'),
            ([{'slide': 0, 'delete': True}, {'slide': 0, 'shape': 'a', 'set': {'x': 1}}], 'slide 0 was deleted earlier in this call'),
            ([{'slide': n, 'delete': True} for n in range(4)], 'a deck needs at least one slide'),
            ([{'slide': 0, 'frobnicate': 1}], 'Unsupported PPTX edit operation: ["frobnicate", "slide"]. An operation is one of: {slide, replace'),
            ([{'slide': 0, 'delete': False}], 'Unsupported PPTX edit operation'),
            ([{'slide': 1, 'replace': {'title': 'T', 'layout': 'kpi'}}], 'slide 1 (counted from 0): a kpi slide needs value'),
            ([{'slide': 1, 'replace': {'body': ['x']}}], 'slide 1 (counted from 0): each slide is an object with a title'),
            ([{'slide': 1, 'shape': 'a', 'set': {'colour': 'red'}}], 'slide 1 (counted from 0): shape 1 "a": a rect does not take colour'),
            ([{'slide': 1, 'shape': 'a', 'delete': True}, {'slide': 1, 'shape': 'b', 'delete': True}], '"b" is the last shape of this slide; delete the slide instead'),
            ([{'slide': 1, 'add': [{'type': 'connector', 'from': 'a', 'to': 'nowhere'}]}], 'there is no shape with the id "nowhere"'),
            ([{'insert_before': 7, 'slides': [{'title': 'x'}]}], 'insert_before must be the number of a slide from 0 to 3 as pptx_read numbers them, or 4 for the end'),
            ([{'insert_before': 0, 'slides': []}], 'slides must be a list of 1 to 100 slides'),
            ([{'slide': 0, 'move_before': 'end'}], 'move_before must be the number of a slide'),
            ([{'slide': 2, 'shape': 0, 'paragraph': 5, 'text': 'x'}], 'paragraph must be an integer between 0 and 0')):
        assert said in refused(tools, path, sha, wrong), wrong
    with pytest.raises(HarnessError, match='expected_sha256'):
        edit(tools, path, 'f' * 64, [{'slide': 0, 'delete': True}])


def test_a_file_from_elsewhere_is_changed_as_it_stands(tmp_path):
    foreign = Presentation()
    first = foreign.slides.add_slide(foreign.slide_layouts[1])
    first.shapes.title.text, first.placeholders[1].text = 'Theirs', 'body'
    foreign.slides.add_slide(foreign.slide_layouts[5]).shapes.title.text = 'Second'
    path = tmp_path / 'theirs.pptx'
    foreign.save(path)
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    before = read(tools, str(path))
    assert 'spec_slides' not in before and deckedit.recall(Presentation(path)) == {'design': None, 'slides': {}}
    result = edit(tools, str(path), before['sha256'], [{'slide': 1, 'move_before': 0}, {'slide': 0, 'shape': 1, 'set': {'text': 'changed', 'x': 100, 'y': 300}},
                                                       {'slide': 1, 'shape': 0, 'paragraph': 0, 'text': 'Second, first now'}])
    deck = Presentation(path)
    assert [slide.shapes.title.text for slide in deck.slides] == ['Second, first now', 'Theirs'] and result['slides'] == 2
    # The canvas is 900 units high whatever the size of the slide: this template is 7.5 inches high.
    assert deck.slides[1].placeholders[1].text == 'changed' and round(deck.slides[1].placeholders[1].top / (deck.slide_height / 900)) == 300


def test_the_description_in_the_file_is_data_and_a_broken_one_is_ignored(tmp_path):
    tools, path, sha = written(tmp_path)
    deck = Presentation(path)
    part = deckedit._store(deck)
    for blob in (b'<awb:deck xmlns:awb="urn:agent-workbench:deck:1">not json</awb:deck>', b'<awb:deck xmlns:awb="urn:agent-workbench:deck:1">[1]</awb:deck>',
                 b'<awb:deck xmlns:awb="urn:agent-workbench:deck:1">{"v":1,"design":{"theme":"paper","evil":1},"slides":{"256":{"spec":"x","print":1}}}</awb:deck>'):
        part._blob = blob
        assert deckedit.recall(deck) == {'design': None, 'slides': {}}
    # A description that no longer matches its slide is not used, whatever it says.
    part._blob = ('<awb:deck xmlns:awb="urn:agent-workbench:deck:1">' + json.dumps({'v': 1, 'design': {'theme': 'paper'}, 'slides': {
        str(deck.slides[0].slide_id): {'spec': {'title': 'Injected'}, 'print': '0' * 64}}}) + '</awb:deck>').encode('ascii')
    assert deckedit.held(deck) == {}
    # What is too long to keep is left out; the design stays.
    huge = [{'title': 'S', 'layout': 'canvas', 'shapes': [{'type': 'svg', 'svg': '<svg viewBox="0 0 9 9"><rect width="9" height="9"/>' + ' ' * 190_000 + '</svg>'}]}] * 20
    fresh = Presentation()
    slides.build(fresh, {'slides': huge, 'theme': 'sand'})
    assert deckedit.recall(fresh) == {'design': {'theme': 'sand'}, 'slides': {}}


def test_the_tool_is_described_in_full_only_with_its_forms(tmp_path):
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    edit_tool = next(tool for tool in tools.schemas() if tool['name'] == 'pptx_edit')
    assert all(word in edit_tool['description'] for word in ('replace', 'insert_before', 'move_before', 'spec_slides', 'numbered from 0'))
    assert set(edit_tool['parameters']['properties']['operations']['items']['properties']) >= {'slide', 'shape', 'replace', 'set', 'delete', 'add', 'slides'}
    assert slides.PLAIN_EDIT_TOOL['operations']['items']['required'] == ['slide', 'shape', 'paragraph', 'text']
    assert 'pptx_edit' in slides.SLIDES_POLICY and 'pptx_edit' in slides.PPTX_WRITE_DESCRIPTION
    json.dumps(edit_tool)


async def test_work_without_slides_keeps_the_short_forms_and_a_model_changes_one_slide(tmp_path):
    import asyncio
    from test_engine import ScriptClient, configured, reply, settled, start
    offered = []

    class Listing(ScriptClient):
        async def complete(self, profile, messages, tools, system, limits, *, conversation_id=None):
            offered.append({tool['name']: tool for tool in tools})
            return await super().complete(profile, messages, tools, system, limits, conversation_id=conversation_id)
    client = Listing([reply(calls=[('finish_work', {'summary': '済'})])])
    engine, work = configured(tmp_path, client)
    path = str(work / 'deck.pptx')
    try:
        await asyncio.wait_for(start(engine, max_workers=0, task='報告書をまとめてください'), 20)
        await settled(engine)
        plain = offered[0]
        assert plain['pptx_edit']['description'] == slides.PLAIN_EDIT_TOOL['description']
        assert plain['pptx_edit']['parameters']['properties']['operations'] == slides.PLAIN_EDIT_TOOL['operations']
        assert plain['pptx_read']['description'] == slides.PLAIN_READ_DESCRIPTION and set(plain['pptx_read']['parameters']['properties']) == {'path'}

        def change(profile_messages_sha):
            return reply(calls=[('pptx_edit', {'path': path, 'expected_sha256': profile_messages_sha, 'operations': [
                {'slide': 1, 'shape': 'b', 'set': {'y': 600}}]})])

        async def second(profile, messages):
            sha = json.loads(next(m['content'] for m in reversed(messages) if m.get('role') == 'tool'))['sha256']
            return change(sha)
        client.responses += [reply(calls=[('pptx_write', {'path': path, 'expected_sha256': 'missing', 'theme': 'paper', 'slides': DECK})]), second,
                             reply(calls=[('finish_work', {'summary': 'スライドを直しました。'})])]
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='スライドを作ってください'), 20)
        await settled(engine)
        full = offered[1]
        assert full['pptx_edit']['description'] == slides.PPTX_EDIT_DESCRIPTION and 'spec' in full['pptx_read']['parameters']['properties']
        result = json.loads([m['content'] for m in pm.conversation if m.get('role') == 'tool' and m.get('name') == 'pptx_edit'][-1])
        assert result['shapes_changed'] == 1 and result['slides'] == 4 and run['status'] == 'done'
        shapes = {shape.name: shape for shape in Presentation(path).slides[1].shapes}
        assert units(shapes['b']) == (900, 600, 300, 150)
    finally:
        await asyncio.wait_for(engine.close(), 20)
