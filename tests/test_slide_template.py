"""A deck written into a company template: its slide masters, logo, colours and fonts, in place of a theme.

- the template (.pptx or .potx) gives the layouts, the theme and the size; only what a slide says is added;
- it is read like any other file (allowed folders, no macros), or it is the one file the human set in the settings;
- the picture of a slide shows what the slide inherits: the background, the logo, the colours of the theme;
- a deck that was not written here can now take new slides too, on its own layouts.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import config, deckedit, decktheme, slides, slideview
from workbench.harness import HarnessError, PathHarness, ToolExecutor

RED, NAVY = 'C8102E', '1D4E89'
DECK = [
    {'title': 'Plan 2026', 'layout': 'cover', 'subtitle': 'Sales'},
    {'title': 'Points', 'body': ['first point', 'second point'], 'notes': 'say this'},
    {'title': 'Market', 'layout': 'section', 'subtitle': 'Part 1'},
    {'title': 'Rate', 'layout': 'kpi', 'value': '38.5%', 'label': 'better', 'body': ['source: ours']},
    {'title': 'Both sides', 'layout': 'two_column', 'left': ['a'], 'right': ['b']},
    {'title': 'Regions', 'layout': 'table', 'table': [['Region', 'Sales'], ['East', '120']]},
    {'title': 'Quarters', 'layout': 'chart', 'chart': {'type': 'column', 'categories': ['Q1', 'Q2'], 'series': [{'name': 's', 'values': [1, 2]}]}},
    {'title': 'Team', 'layout': 'canvas', 'shapes': [{'type': 'rect', 'id': 'box', 'x': 300, 'y': 400, 'w': 400, 'h': 200, 'text': 'A', 'fill': 'accent'}]},
    {'title': 'Whole slide', 'layout': 'canvas', 'title_shown': False, 'shapes': [{'type': 'steps', 'items': ['a', 'b', 'c']}]},
]


def branded(width=None, height=None):
    """A template as a company has one, made from the library's own (which PowerPoint wrote): other colours, a logo
    and a bar on the master, a footer text, and one slide of its own."""
    presentation = Presentation()
    if width:
        presentation.slide_width, presentation.slide_height = Inches(width), Inches(height)
    master = presentation.slide_master
    theme = master.part.part_related_by(RT.THEME)
    blob = theme.blob
    for old, new in ((b'<a:accent1><a:srgbClr val="4F81BD"/>', f'<a:accent1><a:srgbClr val="{RED}"/>'.encode()),
                     (b'<a:accent2><a:srgbClr val="C0504D"/>', f'<a:accent2><a:srgbClr val="{NAVY}"/>'.encode()),
                     (b'<a:dk1><a:sysClr val="windowText" lastClr="000000"/>', b'<a:dk1><a:srgbClr val="1A1A2E"/>')):
        assert old in blob
        blob = blob.replace(old, new)
    theme._blob = blob
    logo = Image.new('RGBA', (240, 80), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rectangle([0, 0, 239, 79], fill=(200, 16, 46, 255))
    data = io.BytesIO()
    logo.save(data, 'PNG')
    data.seek(0)
    # The library adds pictures and shapes to slides only: they are made on a slide and moved to the master.
    scratch = presentation.slides.add_slide(presentation.slide_layouts[6])
    picture = scratch.shapes.add_picture(data, Inches(8.3), Inches(.25), Inches(1.4), Inches(.467))
    bar = scratch.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(7.3), Inches(10), Inches(.2))
    bar.fill.solid()
    bar.fill.fore_color.rgb = RGBColor.from_string(NAVY)
    bar.line.fill.background()
    blip = picture._element.find(qn('p:blipFill')).find(qn('a:blip'))
    blip.set(qn('r:embed'), master.part.relate_to(scratch.part.related_part(blip.get(qn('r:embed'))), RT.IMAGE))
    for shape in (picture, bar):
        master.shapes._spTree.append(shape._element)
    entry = presentation.slides._sldIdLst[0]
    presentation.part.drop_rel(entry.rId)
    presentation.slides._sldIdLst.remove(entry)
    for layout in presentation.slide_layouts:
        for placeholder in layout.placeholders:
            if placeholder.placeholder_format.type.name == 'FOOTER':
                placeholder.text_frame.text = 'Example Corp. Confidential'
    presentation.slides.add_slide(presentation.slide_layouts[0]).shapes.title.text = 'TEMPLATE SAMPLE'
    out = io.BytesIO()
    presentation.save(out)
    return out.getvalue()


def as_potx(data):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as target:
        for entry in source.infolist():
            payload = source.read(entry)
            target.writestr(entry.filename, payload.replace(slides._DECK_TYPE, slides._TEMPLATE_TYPE) if entry.filename == '[Content_Types].xml' else payload)
    return out.getvalue()


def folders(tmp_path):
    work, company = tmp_path / 'work', tmp_path / 'company'
    work.mkdir()
    company.mkdir()
    return work, company


def write(tools, path, template=None, deck=DECK, **more):
    args = {'path': str(path), 'expected_sha256': 'missing', 'slides': deck, **more}
    if template is not None:
        args['template'] = str(template)
    return tools._execute('pptx_write', args)


def texts(slide):
    return [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text]


@pytest.mark.parametrize('suffix', ['.pptx', '.potx'])
def test_a_deck_takes_the_design_of_a_template(tmp_path, suffix):
    work, company = folders(tmp_path)
    template = company / f'brand{suffix}'
    template.write_bytes(branded() if suffix == '.pptx' else as_potx(branded()))
    tools = ToolExecutor(PathHarness([str(work), str(company)], [str(work)]))
    result = write(tools, work / 'deck.pptx', template, theme='midnight')
    assert result['slides_written'] == 9 and result['design']['theme'] == 'template' and result['design']['canvas'] == '1200 x 900'
    assert 'theme was not used' in result['design']['note'] and 'to_fix' not in result
    deck = Presentation(work / 'deck.pptx')
    # The size and the masters are the template's; the slide it came with is gone.
    assert (deck.slide_width, deck.slide_height) == (Inches(10), Inches(7.5))
    assert not any('TEMPLATE SAMPLE' in text for slide in deck.slides for text in texts(slide))
    assert [shape.shape_type for shape in deck.slide_master.shapes if not shape.is_placeholder] == [MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.AUTO_SHAPE]
    kinds = [slide.slide_layout._element.get('type') for slide in deck.slides]
    assert kinds == ['title', 'obj', 'secHead', 'titleOnly', 'titleOnly', 'titleOnly', 'titleOnly', 'titleOnly', 'blank']
    for slide in deck.slides:
        assert slide._element.cSld.find(qn('p:bg')) is None                # no background of our own over the template's
        footer = [shape for shape in slide.placeholders if shape.placeholder_format.type.name == 'FOOTER']
        number = [shape for shape in slide.placeholders if shape.placeholder_format.type.name == 'SLIDE_NUMBER']
        assert len(footer) == 1 and footer[0].text_frame.text == 'Example Corp. Confidential' and len(number) == 1
        assert number[0]._element.find(qn('p:spPr')).find(qn('a:xfrm')) is None    # it stands where the layout puts it
    # A title and a list go into the template's own boxes and say nothing about fonts or colours.
    points = deck.slides[1]
    assert points.shapes.title.text_frame.text == 'Points' and points.placeholders[1].text_frame.text == 'first point\nsecond point'
    assert points.notes_slide.notes_text_frame.text == 'say this'
    for shape in (points.shapes.title, points.placeholders[1]):
        assert shape._element.find(qn('p:spPr')).find(qn('a:xfrm')) is None
        for run in (run for paragraph in shape.text_frame.paragraphs for run in paragraph.runs):
            properties = run._r.find(qn('a:rPr'))
            assert properties is None or (properties.find(qn('a:latin')) is None and properties.find(qn('a:solidFill')) is None)
        assert not shape._element.findall('.//' + qn('a:buChar'))             # the bullets are the template's
    assert deck.slides[0].placeholders[1].text_frame.text == 'Sales' and deck.slides[2].placeholders[1].text_frame.text == 'Part 1'
    # What is added is drawn in the colours of the template's theme, inside the room its layout keeps for content.
    body = next(shape for shape in deck.slide_layouts[1].placeholders if shape.placeholder_format.type.name == 'OBJECT')
    table = next(shape for shape in deck.slides[5].shapes if shape.has_table)
    assert str(table.table.cell(0, 0).fill.fore_color.rgb) == RED and (table.left, table.top, table.width) == (body.left, body.top, body.width)
    chart = next(shape for shape in deck.slides[6].shapes if getattr(shape, 'has_chart', False))
    assert str(chart.chart.plots[0].series[0].format.fill.fore_color.rgb) == RED and chart.top + chart.height <= body.top + body.height + 1
    box = next(shape for shape in deck.slides[7].shapes if shape.name == 'box')
    assert str(box.fill.fore_color.rgb) == RED
    assert not [shape for shape in deck.slides[8].placeholders if shape.placeholder_format.type.name not in {'FOOTER', 'SLIDE_NUMBER'}]
    # Only the fact that a template was used is kept in the file, not where it came from.
    assert deckedit.recall(deck)['design'] == {'template': True}
    with zipfile.ZipFile(work / 'deck.pptx') as archive:
        assert not any(b'company' in archive.read(name) for name in archive.namelist())


def test_a_template_of_another_size_keeps_its_size(tmp_path):
    work, company = folders(tmp_path)
    (company / 'wide.pptx').write_bytes(branded(10, 5.625))                # the older 16:9 of PowerPoint: 10 x 5.625 inches
    tools = ToolExecutor(PathHarness([str(work), str(company)], [str(work)]))
    shapes = [{'type': 'rect', 'id': 'box', 'x': 800, 'y': 450, 'w': 400, 'h': 200, 'text': 'A', 'size': 20, 'line': '000000', 'line_width': 4}]
    result = write(tools, work / 'deck.pptx', company / 'wide.pptx', deck=[{'title': 'T', 'layout': 'canvas', 'shapes': shapes},
                                                                           {'title': 'N', 'layout': 'table', 'table': [['a', 'b'], ['c', 'd']]}])
    assert result['design']['canvas'] == '1600 x 900'                      # the canvas is 900 units high whatever the slide measures
    deck = Presentation(work / 'deck.pptx')
    assert (deck.slide_width, deck.slide_height) == (Inches(10), Inches(5.625))
    unit = deck.slide_height / 900
    box = next(shape for shape in deck.slides[0].shapes if shape.name == 'box')
    assert [round(value / unit) for value in (box.left, box.top, box.width, box.height)] == [800, 450, 400, 200]
    assert box.text_frame.paragraphs[0].runs[0].font.size.pt == 15 and round(box.line.width.pt, 2) == 3      # three quarters, like the slide
    table = next(shape for shape in deck.slides[1].shapes if shape.has_table)
    assert table.left + table.width <= deck.slide_width and table.top + table.height <= deck.slide_height
    assert sum(column.width for column in table.table.columns) == pytest.approx(table.width, abs=4)
    # The picture is of the same proportions, and a change by canvas units means the same units.
    shot = slideview.render(deck, 1, grid=True)
    assert (shot['width'], shot['height']) == (1280, 720)
    sha = tools._execute('file_hash', {'path': str(work / 'deck.pptx')})['sha256']
    tools._execute('pptx_edit', {'path': str(work / 'deck.pptx'), 'expected_sha256': sha, 'operations': [{'slide': 0, 'shape': 'box', 'set': {'x': 100}}]})
    moved = next(shape for shape in Presentation(work / 'deck.pptx').slides[0].shapes if shape.name == 'box')
    assert [round(value / unit) for value in (moved.left, moved.top, moved.width, moved.height)] == [100, 450, 400, 200]


def test_a_template_is_read_like_any_other_file(tmp_path):
    work, company = folders(tmp_path)
    (company / 'brand.pptx').write_bytes(branded())
    tools = ToolExecutor(PathHarness([str(work)], [str(work)]))             # the template's folder is not allowed
    with pytest.raises(HarnessError):
        write(tools, work / 'deck.pptx', company / 'brand.pptx')
    assert not (work / 'deck.pptx').exists()
    tools = ToolExecutor(PathHarness([str(work), str(company)], [str(work)]))
    for name in ('brand.potm', 'brand.pptm', 'brand.ppt', 'brand.txt'):
        (company / name).write_bytes(branded())
        with pytest.raises(HarnessError) as caught:
            write(tools, work / 'deck.pptx', company / name)
        assert '.pptx or .potx' in str(caught.value)
    # A template with a macro inside, whatever its name says.
    macro = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(branded())) as source, zipfile.ZipFile(macro, 'w') as target:
        for entry in source.infolist():
            target.writestr(entry.filename, source.read(entry))
        target.writestr('ppt/vbaProject.bin', b'x')
    (company / 'macro.potx').write_bytes(macro.getvalue())
    with pytest.raises(HarnessError) as caught:
        write(tools, work / 'deck.pptx', company / 'macro.potx')
    assert 'Macros' in str(caught.value)
    (company / 'broken.potx').write_bytes(b'not a zip')
    with pytest.raises(HarnessError):
        write(tools, work / 'deck.pptx', company / 'broken.potx')
    # A portrait template is not what slides are laid out for here.
    (company / 'tall.pptx').write_bytes(branded(7.5, 10))
    with pytest.raises(HarnessError) as caught:
        write(tools, work / 'deck.pptx', company / 'tall.pptx')
    assert 'landscape' in str(caught.value) and not (work / 'deck.pptx').exists()


def test_the_template_of_the_settings_is_used_without_being_named(tmp_path):
    work, company = folders(tmp_path)
    (company / 'brand.potx').write_bytes(as_potx(branded()))
    # The human set this one file; it need not lie in a folder the agents may read.
    tools = ToolExecutor(PathHarness([str(work)], [str(work)]), str(company / 'brand.potx'))
    result = write(tools, work / 'deck.pptx', deck=DECK[:2])
    assert result['design']['theme'] == 'template' and 'template_note' not in result
    assert Presentation(work / 'deck.pptx').slides[0].slide_layout._element.get('type') == 'title'
    # When it cannot be used the deck is written all the same, and the result says how.
    (company / 'brand.potx').unlink()
    result = write(tools, work / 'second.pptx', deck=DECK[:2])
    assert result['design']['theme'] == 'midnight' and 'could not be used' in result['template_note']
    # The setting takes one existing .pptx or .potx file by its absolute path.
    (company / 'brand.potx').write_bytes(as_potx(branded()))
    saved = config.validate_settings({'slides': {'template': str(company / 'brand.potx')}})
    assert saved['slides']['template'] == str(company / 'brand.potx') and config.validate_settings({})['slides']['template'] == ''
    (company / 'brand.potm').write_bytes(b'x')
    for bad in (str(company / 'brand.potm'), str(company / 'missing.potx'), 'brand.potx', str(company), 7):
        with pytest.raises(ValueError):
            config.validate_settings({'slides': {'template': bad}})
    gone = config.missing_settings_paths({**saved, 'slides': {'template': str(company / 'gone.potx')}})
    assert any(note.startswith('slides.template') for note in gone) and not config.missing_settings_paths(saved)
    assert 'template' in slides.TEMPLATE_POLICY and 'template' in slides.PPTX_WRITE_DESCRIPTION and 'template' in slides.DESIGN_PROPERTIES


def test_the_picture_of_a_slide_shows_what_it_inherits(tmp_path):
    work, company = folders(tmp_path)
    (company / 'brand.pptx').write_bytes(branded())
    tools = ToolExecutor(PathHarness([str(work), str(company)], [str(work)]))
    write(tools, work / 'deck.pptx', company / 'brand.pptx', deck=DECK[:2])
    deck = Presentation(work / 'deck.pptx')
    shot = slideview.render(deck, 2)
    image = Image.open(io.BytesIO(shot['png'])).convert('RGB')
    assert not shot['left_out'] and image.size == (1280, 960)

    def near(pixel, colour):
        return all(abs(a - b) <= 12 for a, b in zip(pixel, tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))))

    assert near(image.getpixel((round(9.0 * 128), round(.48 * 128))), RED)             # the logo of the master, decoded
    assert near(image.getpixel((640, round(7.4 * 128))), NAVY)                         # the bar of the master
    assert near(image.getpixel((40, 500)), 'FFFFFF')
    # The title is drawn where the layout puts it and in the template's text colour (1A1A2E), not in black.
    title = decktheme.place(deck.slides[1].shapes.title)
    assert title == decktheme.place(deck.slides[1].slide_layout.placeholders[0])
    region = image.crop(tuple(round(value / 914400 * 128) for value in (title[0], title[1], title[0] + title[2], title[1] + title[3])))
    colours = {pixel for _, pixel in region.getcolors(100000)}
    assert (0x1A, 0x1A, 0x2E) in colours and (0, 0, 0) not in colours
    # A picture that is no picture, or of a kind that is not decoded here, stays a grey box and costs nothing else.
    painter = slideview.Painter(9144000, 6858000, 'FFFFFF')
    corners = ((10, 10), (200, 10), (10, 100))
    assert painter.picture(b'not a picture', corners) is False and painter.picture(b'', corners) is False
    huge = io.BytesIO()
    Image.new('1', (9000, 9000)).save(huge, 'PNG')
    assert painter.picture(huge.getvalue(), corners) is False                          # more pixels than are decoded


def test_colours_and_places_are_read_from_the_design(tmp_path):
    deck = Presentation(io.BytesIO(branded()))
    scheme = decktheme.scheme_of(deck.slide_master)
    assert (scheme['accent1'], scheme['accent2'], scheme['tx1'], scheme['bg1']) == (RED, NAVY, '1A1A2E', 'FFFFFF')
    assert decktheme.scheme_of(None)['accent1'] == '4F81BD'                            # a file without a readable theme
    from pptx.oxml import parse_xml
    space = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    fill = parse_xml(f'<a:solidFill {space}><a:schemeClr val="accent1"><a:lumMod val="50000"/><a:alpha val="40000"/></a:schemeClr></a:solidFill>')
    value, alpha = decktheme.colour(fill, scheme)
    assert alpha == .4 and int(value[:2], 16) < 0xC8 and value != RED                  # half as light
    tint = parse_xml(f'<a:solidFill {space}><a:srgbClr val="000000"><a:tint val="50000"/></a:srgbClr></a:solidFill>')
    assert decktheme.colour(tint, scheme)[0] == '808080'
    # A slide's box that does not say which box of the layout it is (some programs write such files) is matched by its kind.
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    body, layout_body = slide.placeholders[1], deck.slide_layouts[1].placeholders[1]
    for shape in (body, layout_body):
        del decktheme._mark(shape._element).attrib['idx']
    assert decktheme.base_of(body)._element is layout_body._element and decktheme.place(body) == decktheme.place(layout_body)
    assert decktheme.place(body) != decktheme.place(slide.shapes.title)
    styles, _ = decktheme.text_chain(slide.shapes.title, deck)
    assert decktheme.inherited(styles, 0, scheme)['size'] == 44                        # the master's size for titles


def test_a_deck_from_elsewhere_takes_new_slides_on_its_own_layouts(tmp_path):
    work, company = folders(tmp_path)
    theirs = Presentation(io.BytesIO(branded()))
    theirs.slides.add_slide(theirs.slide_layouts[1]).shapes.title.text = 'Second'
    theirs.save(work / 'theirs.pptx')
    tools = ToolExecutor(PathHarness([str(work)], [str(work)]))
    sha = tools._execute('file_hash', {'path': str(work / 'theirs.pptx')})['sha256']
    result = tools._execute('pptx_edit', {'path': str(work / 'theirs.pptx'), 'expected_sha256': sha, 'operations': [
        {'slide': 0, 'replace': {'title': 'Opening', 'layout': 'cover', 'subtitle': 'new'}},
        {'insert_before': 2, 'slides': [{'title': 'Numbers', 'layout': 'kpi', 'value': '12%'}]}]})
    assert result['slides'] == 3 and result['slides_replaced'] == 1 and result['slides_inserted'] == 1
    deck = Presentation(work / 'theirs.pptx')
    assert [slide.shapes.title.text_frame.text for slide in deck.slides] == ['Opening', 'Second', 'Numbers']
    assert deck.slides[0].slide_layout._element.get('type') == 'title' and deck.slides[2].slide_layout._element.get('type') == 'titleOnly'
    figure = next(shape for shape in deck.slides[2].shapes if shape.has_text_frame and shape.text_frame.text == '12%')
    assert str(figure.text_frame.paragraphs[0].runs[0].font.color.rgb) == RED          # the accent of the file's own theme
    # The new slides can be changed again from their description; the untouched one has none.
    assert tools._execute('pptx_read', {'path': str(work / 'theirs.pptx')})['spec_slides'] == [0, 2]
    # A deck written from a template is changed in the template's design, too.
    (company / 'brand.pptx').write_bytes(branded())
    tools = ToolExecutor(PathHarness([str(work), str(company)], [str(work)]))
    made = write(tools, work / 'deck.pptx', company / 'brand.pptx', deck=DECK[:2])
    tools._execute('pptx_edit', {'path': str(work / 'deck.pptx'), 'expected_sha256': made['sha256'], 'operations': [
        {'slide': 1, 'set': {'body': ['only point']}}]})
    changed = Presentation(work / 'deck.pptx').slides[1]
    assert changed.slide_layout._element.get('type') == 'obj' and changed.placeholders[1].text_frame.text == 'only point'
    assert changed._element.cSld.find(qn('p:bg')) is None


def test_slides_named_by_sections_and_shows_are_forgotten_with_the_slide(tmp_path):
    deck = Presentation()
    for name in ('one', 'two'):
        deck.slides.add_slide(deck.slide_layouts[5]).shapes.title.text = name
    first = deck.slides._sldIdLst[0]
    from pptx.oxml import parse_xml
    root = deck.part._element
    root.append(parse_xml('<p:custShowLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                          f'<p:custShow name="s" id="0"><p:sldLst><p:sld r:id="{first.rId}"/></p:sldLst></p:custShow></p:custShowLst>'))
    root.append(parse_xml('<p:extLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:ext uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}">'
                          '<p14:sectionLst xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main"><p14:section name="a" id="{00000000-0000-0000-0000-000000000001}">'
                          f'<p14:sldIdLst><p14:sldId id="{first.id}"/></p14:sldIdLst></p14:section></p14:sectionLst></p:ext></p:extLst>'))
    data = io.BytesIO()
    deck.save(data)
    (tmp_path / 'deck.pptx').write_bytes(data.getvalue())
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    sha = tools._execute('file_hash', {'path': str(tmp_path / 'deck.pptx')})['sha256']
    tools._execute('pptx_edit', {'path': str(tmp_path / 'deck.pptx'), 'expected_sha256': sha, 'operations': [{'slide': 0, 'delete': True}]})
    with zipfile.ZipFile(tmp_path / 'deck.pptx') as archive:
        names, text = archive.namelist(), archive.read('ppt/presentation.xml').decode()
    assert len([name for name in names if name.startswith('ppt/slides/slide')]) == 1          # the slide's part is gone, not only its entry
    assert '<p:sld ' not in text and '<p14:sldId ' not in text
    # A template that came with such lists: they are dropped with its slides.
    template = Presentation(io.BytesIO(data.getvalue()))
    slides.empty_template(template)
    out = io.BytesIO()
    template.save(out)
    with zipfile.ZipFile(out) as archive:
        assert not [name for name in archive.namelist() if name.startswith('ppt/slides/')] and 'sectionLst' not in archive.read('ppt/presentation.xml').decode()


async def test_agents_are_told_of_the_template_of_the_settings_only_when_one_is_set(tmp_path):
    import asyncio
    from test_engine import ScriptClient, configured, reply, settled, start
    systems = []

    class Listing(ScriptClient):
        async def complete(self, profile, messages, tools, system, limits, *, conversation_id=None):
            systems.append(system)
            return await super().complete(profile, messages, tools, system, limits, conversation_id=conversation_id)

    company = tmp_path / 'company'
    company.mkdir()
    (company / 'brand.potx').write_bytes(as_potx(branded()))
    client = Listing([])
    engine, work = configured(tmp_path, client)
    try:
        for number, template in enumerate(('', str(company / 'brand.potx'))):
            engine.settings.value['slides'] = {'template': template}
            path = str(work / f'deck{number}.pptx')
            client.responses += [reply(calls=[('pptx_write', {'path': path, 'expected_sha256': 'missing', 'slides': DECK[:2]})]),
                                 reply(calls=[('finish_work', {'summary': 'スライドを作りました。'})])]
            run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='スライドを作ってください'), 20)
            await settled(engine)
            assert run['status'] == 'done'
            assert (slides.TEMPLATE_POLICY in str(systems[-1])) == bool(template) and slides.SLIDES_POLICY.strip()[:40] in str(systems[-1])
            # The deck is in the template's design without the model having named it.
            assert (Presentation(path).slides[0].slide_layout._element.get('type') == 'title') == bool(template)
    finally:
        await asyncio.wait_for(engine.close(), 20)
