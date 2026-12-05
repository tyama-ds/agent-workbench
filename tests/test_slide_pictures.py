"""Pictures on slides.

- a PNG or JPEG file from the allowed folders is put on an image slide or, as a shape, on a canvas slide;
- what reaches the deck is the picture's pixels, written anew: no camera notes, no comments, nothing appended;
- the picture keeps its shape: set into its place, or filling it with the overhang cut off;
- the file remembers a picture by what it holds of it, never by the path it came from, and a slide with a
  picture is changed later without the picture file being there.
"""
import io
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Inches

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import deckedit, pictures, slides, slideview
from workbench.harness import HarnessError, PathHarness, ToolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_slide_template import branded

BLUE, YELLOW, RED = (30, 90, 200), (250, 220, 60), (220, 40, 40)


def photo(width, height, form='JPEG', **more):
    """Blue, with a red band on the left quarter and a yellow band on the right quarter."""
    image = Image.new('RGB', (width, height), BLUE)
    pen = ImageDraw.Draw(image)
    pen.rectangle([0, 0, width // 4, height], fill=RED)
    pen.rectangle([width - width // 4, 0, width, height], fill=YELLOW)
    output = io.BytesIO()
    image.save(output, form, **more)
    return output.getvalue()


def setup(tmp_path):
    work, photos = tmp_path / 'work', tmp_path / 'customer-acme-photos'
    work.mkdir()
    photos.mkdir()
    (photos / 'wide.jpg').write_bytes(photo(1600, 800, quality=95))
    (photos / 'tall.png').write_bytes(photo(400, 800, 'PNG'))
    return work, photos, ToolExecutor(PathHarness([str(work), str(photos)], [str(work)]))


def write(tools, path, deck, **more):
    return tools._execute('pptx_write', {'path': str(path), 'expected_sha256': 'missing', 'slides': deck, **more})


def shots(slide):
    return [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]


def near(pixel, colour, by=40):
    return all(abs(a - b) <= by for a, b in zip(pixel[:3], colour))


def test_an_image_slide_and_an_image_shape(tmp_path):
    work, photos, tools = setup(tmp_path)
    result = write(tools, work / 'deck.pptx', [
        {'title': 'Site', 'layout': 'image', 'image': str(photos / 'wide.jpg'), 'label': 'Figure 1: the site'},
        {'title': 'Beside', 'image': str(photos / 'tall.png'), 'body': ['one', 'two']},
        {'title': 'Canvas', 'shapes': [
            {'type': 'image', 'id': 'a', 'path': str(photos / 'wide.jpg'), 'x': 100, 'y': 300, 'w': 600},
            {'type': 'image', 'id': 'b', 'path': str(photos / 'tall.png'), 'x': 900, 'y': 300, 'w': 400, 'h': 400, 'fit': 'cover',
             'alt': 'the tower', 'rotation': 0},
            {'type': 'image', 'path': str(photos / 'tall.png'), 'x': 1350, 'y': 300, 'w': 200, 'h': 400},
            {'type': 'connector', 'from': 'a', 'to': 'b'}]}], theme='paper')
    assert result['slides_written'] == 3 and result['design']['layouts'] == {'image': 2, 'canvas': 1}
    assert result['design']['pictures'] == 2 and 'to_fix' not in result
    deck = Presentation(work / 'deck.pptx')
    first, second, third = deck.slides
    # The image slide: the picture as wide as the room, in its own shape, with its caption under it.
    (shot,) = shots(first)
    assert abs(shot.width / shot.height - 2.0) < .01 and shot.width > Inches(9)
    assert shot._element.nvPicPr.cNvPr.get('descr') == 'Figure 1: the site'
    caption = next(shape for shape in first.shapes if shape.has_text_frame and shape.text_frame.text == 'Figure 1: the site')
    assert caption.top >= shot.top + shot.height
    # With a body the list stands on the left and the picture on the right of it.
    (shot,) = shots(second)
    words = next(shape for shape in second.shapes if shape.has_text_frame and 'one' in shape.text_frame.text)
    assert shot.left > words.left + words.width - Inches(.3) and abs(shot.width / shot.height - .5) < .01
    # On the canvas: a width alone gives the height; cover fills the square and cuts the sides... of a tall picture, top and bottom.
    a, b, c = shots(third)
    assert (a.left, a.top, a.width) == (Inches(100 / 120), Inches(300 / 120), Inches(5)) and abs(a.height - Inches(2.5)) < 20
    assert (b.width, b.height) == (Inches(400 / 120), Inches(400 / 120)) and b.name == 'b'
    assert abs(b.crop_top - .25) < .001 and abs(b.crop_bottom - .25) < .001 and b.crop_left == b.crop_right == 0
    assert b._element.nvPicPr.cNvPr.get('descr') == 'the tower' and a._element.nvPicPr.cNvPr.get('descr') == ''
    assert abs(c.width / c.height - .5) < .01 and c.crop_top == 0          # contain: set into the box given, nothing cut
    # The connector is fixed to the two pictures.
    line = next(shape for shape in third.shapes if shape.shape_type == MSO_SHAPE_TYPE.LINE)
    ends = line._element.nvCxnSpPr.cNvCxnSpPr
    assert ends.find(qn('a:stCxn')).get('id') == str(a.shape_id) and ends.find(qn('a:endCxn')).get('id') == str(b.shape_id)
    # One picture used three times is in the file once.
    with zipfile.ZipFile(work / 'deck.pptx') as package:
        media = [name for name in package.namelist() if name.startswith('ppt/media/')]
    assert sorted(Path(name).suffix for name in media) == ['.jpg', '.png']


def test_only_the_pixels_reach_the_deck(tmp_path):
    work, photos, tools = setup(tmp_path)
    # A photo held sideways, with the notes a camera writes: where, when, and how it was held.
    exif = Image.Exif()
    exif[0x0112] = 6                                     # orientation: turn a quarter to the right to see it upright
    exif[0x010F] = 'SecretCameraMaker'
    exif[0x8825] = {1: 'N', 2: (35.0, 40.0, 0.0), 3: 'E', 4: (139.0, 45.0, 0.0)}
    (photos / 'phone.jpg').write_bytes(photo(1200, 600, exif=exif, comment=b'SecretComment'))
    # A PNG with a note in it and something else behind its end.
    plain = Image.open(io.BytesIO(photo(300, 200, 'PNG')))
    from PIL.PngImagePlugin import PngInfo
    note = PngInfo()
    note.add_text('Author', 'SecretAuthor')
    output = io.BytesIO()
    plain.save(output, 'PNG', pnginfo=note)
    (photos / 'chart.png').write_bytes(output.getvalue() + b'PK\x03\x04SecretAppended')
    (photos / 'huge.png').write_bytes(photo(4800, 1200, 'PNG'))
    write(tools, work / 'deck.pptx', [{'title': 'P', 'shapes': [
        {'type': 'image', 'path': str(photos / name), 'x': 100, 'y': 250 + 200 * number, 'h': 180}
        for number, name in enumerate(('phone.jpg', 'chart.png', 'huge.png'))]}])
    data = (work / 'deck.pptx').read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        blobs = {name: package.read(name) for name in package.namelist() if name.startswith('ppt/media/')}
        # (the small picture under docProps is the library's own, of its empty deck)
        everything = b''.join(package.read(name) for name in package.namelist() if name != 'docProps/thumbnail.jpeg')
    assert len(blobs) == 3
    for secret in (b'SecretCameraMaker', b'SecretComment', b'SecretAuthor', b'SecretAppended', b'Exif'):
        assert secret not in everything
    sizes = sorted(Image.open(io.BytesIO(blob)).size for blob in blobs.values())
    assert sizes == [(300, 200), (600, 1200), (2400, 600)]              # upright now; the very large one made smaller
    (phone,) = [shape for shape in shots(Presentation(io.BytesIO(data)).slides[0]) if shape.image.size == (600, 1200)]
    assert abs(phone.width / phone.height - .5) < .01                    # and placed as the upright picture it is
    upright = Image.open(io.BytesIO(phone.image.blob)).convert('RGB')
    assert near(upright.getpixel((300, 100)), RED) and near(upright.getpixel((300, 1100)), YELLOW)


def test_what_is_not_a_picture_from_an_allowed_folder_is_refused(tmp_path, monkeypatch):
    work, photos, tools = setup(tmp_path)
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    (elsewhere / 'wide.jpg').write_bytes(photo(800, 400))
    gif = io.BytesIO()
    Image.new('RGB', (40, 40), BLUE).save(gif, 'GIF')
    (photos / 'anim.gif').write_bytes(gif.getvalue())
    (photos / 'disguised.png').write_bytes(gif.getvalue())            # a GIF that calls itself a PNG
    (photos / 'notes.png').write_bytes(b'these are not pixels')
    (photos / 'drawing.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    (photos / 'cut.png').write_bytes(photo(400, 300, 'PNG')[:200])
    (photos / 'key.txt').write_text('secret')
    cases = [(elsewhere / 'wide.jpg', 'outside the permitted read folders'), (photos / 'anim.gif', '.png, .jpg or .jpeg'), (photos / 'drawing.svg', '.png, .jpg or .jpeg'),
             (photos / 'key.txt', '.png, .jpg or .jpeg'), (photos / 'disguised.png', 'not a PNG or JPEG'),
             (photos / 'notes.png', 'not a PNG or JPEG'), (photos / 'cut.png', 'could not be read'), (photos / 'missing.png', 'missing.png')]
    for path, said in cases:
        for deck in ([{'title': 'P', 'image': str(path)}], [{'title': 'P', 'shapes': [{'type': 'image', 'path': str(path)}]}]):
            with pytest.raises(HarnessError) as caught:
                write(tools, work / 'deck.pptx', deck)
            assert said.lower() in str(caught.value).lower() and str(caught.value).startswith('slide 1')
    assert not (work / 'deck.pptx').exists()
    # In a deep folder (an ordinary thing on Windows) the message still names the file: a long path is cut at its front.
    deep = photos / ('quarterly-review-' * 8).rstrip('-') / 'site-visit-photographs' / 'missing-chart.png'
    assert len(str(deep)) > 200
    with pytest.raises(HarnessError) as caught:
        write(tools, work / 'deck.pptx', [{'title': 'P', 'image': str(deep)}])
    assert 'missing-chart.png: ' in str(caught.value) and '...' in str(caught.value) and len(str(caught.value)) < 220
    for deck, said in (([{'title': 'P', 'layout': 'image'}], 'needs image'),
                       ([{'title': 'P', 'body': ['x'], 'layout': 'bullets', 'image': str(photos / 'wide.jpg')}], 'image belongs to a slide with'),
                       ([{'title': 'P', 'shapes': [{'type': 'image'}]}], 'needs path'),
                       ([{'title': 'P', 'shapes': [{'type': 'image', 'path': str(photos / 'wide.jpg'), 'fit': 'stretch'}]}], 'fit'),
                       ([{'title': 'P', 'shapes': [{'type': 'image', 'path': str(photos / 'wide.jpg'), 'x': 100}]}], 'give x and y with w or h'),
                       ([{'title': 'P', 'shapes': [{'type': 'image', 'path': str(photos / 'wide.jpg'), 'text': 'no'}]}], 'does not take text'),
                       ([{'title': 'P', 'shapes': [{'type': 'image', 'path': 'kept:' + '0' * 40}]}], 'no longer in the file')):
        with pytest.raises(HarnessError) as caught:
            write(tools, work / 'deck.pptx', deck)
        assert said in str(caught.value)
    # Limits: the pixels of one picture, and the pictures of one deck.
    monkeypatch.setattr(pictures, 'MAX_PIXELS', 100_000)
    with pytest.raises(HarnessError) as caught:
        write(tools, work / 'deck.pptx', [{'title': 'P', 'image': str(photos / 'wide.jpg')}])
    assert '1600 x 800 pixels' in str(caught.value)
    monkeypatch.setattr(pictures, 'MAX_PIXELS', 40_000_000)
    monkeypatch.setattr(pictures, 'MAX_PER_DECK', 1)
    with pytest.raises(HarnessError) as caught:
        write(tools, work / 'deck.pptx', [{'title': 'P', 'image': str(photos / 'wide.jpg')}, {'title': 'Q', 'image': str(photos / 'tall.png')}])
    assert 'at most 1 different pictures' in str(caught.value)
    assert not (work / 'deck.pptx').exists()
    # Without a reader of files (a deck drawn outside the tools) a picture is refused rather than read some other way.
    with pytest.raises(slides.SlideError):
        slides.build(Presentation(), {'slides': [{'title': 'P', 'image': str(photos / 'wide.jpg')}]})


def test_the_file_does_not_say_where_a_picture_came_from(tmp_path):
    work, photos, tools = setup(tmp_path)
    path = work / 'deck.pptx'
    result = write(tools, path, [
        {'title': 'Site', 'image': str(photos / 'wide.jpg')},
        {'title': 'Canvas', 'shapes': [
            {'type': 'row', 'x': 100, 'y': 250, 'w': 700, 'h': 300, 'shapes': [
                {'type': 'image', 'id': 'a', 'path': str(photos / 'wide.jpg')}, {'type': 'rect', 'text': 'beside'}]},
            {'type': 'group', 'shapes': [{'type': 'image', 'id': 'b', 'path': str(photos / 'tall.png'), 'x': 900, 'y': 300, 'h': 300}]},
            {'type': 'rect', 'id': 'box', 'x': 100, 'y': 700, 'w': 300, 'h': 100, 'text': 'note'}]}])
    with zipfile.ZipFile(path) as package:
        everything = b''.join(package.read(name) for name in package.namelist())
    assert b'customer-acme' not in everything and b'wide.jpg' not in everything and b'kept:' in everything
    spec = tools._execute('pptx_read', {'path': str(path), 'spec': 1})['spec']
    row = spec['shapes'][0]['shapes']
    assert row[0]['path'].startswith('kept:') and len(row[0]['path']) == 45 and spec['shapes'][1]['shapes'][0]['path'].startswith('kept:')
    assert tools._execute('pptx_read', {'path': str(path), 'spec': 0})['spec']['image'] == row[0]['path']
    # The slide is changed later with the picture files gone: the pictures are taken from the file itself.
    for name in ('wide.jpg', 'tall.png'):
        (photos / name).unlink()
    before = [shot.image.sha1 for shot in shots(Presentation(path).slides[1])] + [
        shape.shapes[0].image.sha1 for shape in Presentation(path).slides[1].shapes if shape.shape_type == MSO_SHAPE_TYPE.GROUP]
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': result['sha256'], 'operations': [
        {'slide': 1, 'shape': 'box', 'set': {'text': 'changed', 'x': 200}},
        {'slide': 0, 'set': {'label': 'now with a caption'}},
        {'insert_before': 2, 'slides': [{'title': 'Again', 'shapes': [{'type': 'image', 'path': row[0]['path'], 'x': 100, 'y': 300, 'w': 800}]}]}]})
    deck = Presentation(path)
    assert edited['slides'] == 3 and len(shots(deck.slides[0])) == 1 and len(shots(deck.slides[2])) == 1
    after = [shot.image.sha1 for shot in shots(deck.slides[1])] + [
        shape.shapes[0].image.sha1 for shape in deck.slides[1].shapes if shape.shape_type == MSO_SHAPE_TYPE.GROUP]
    assert after == before and 'kept:' + before[0] == row[0]['path']
    assert any(shape.has_text_frame and shape.text_frame.text == 'changed' for shape in deck.slides[1].shapes)
    assert sorted(tools._execute('pptx_read', {'path': str(path)})['spec_slides']) == [0, 1, 2]
    # A picture whose slides are all gone leaves the file with them.
    edited = tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': edited['sha256'], 'operations': [
        {'slide': 1, 'shape': 'b', 'delete': True}]})
    with zipfile.ZipFile(path) as package:
        assert [Path(name).suffix for name in package.namelist() if name.startswith('ppt/media/')] == ['.jpg']
    # A picture moved as it stands (a slide without a description) keeps its place in the list of shapes.
    tools._execute('pptx_edit', {'path': str(path), 'expected_sha256': edited['sha256'], 'operations': [
        {'slide': 1, 'add': [{'type': 'image', 'path': row[0]['path'], 'x': 1000, 'y': 650, 'w': 300}]}]})
    assert len(shots(Presentation(path).slides[1])) == 2


def test_a_picture_that_was_exchanged_is_not_what_the_description_names(tmp_path):
    work, photos, tools = setup(tmp_path)
    deck = [{'title': 'P', 'shapes': [{'type': 'image', 'path': str(photos / 'pic.png'), 'x': 100, 'y': 300, 'w': 400, 'h': 300}]}]
    prints = []
    for colour in (BLUE, RED):
        output = io.BytesIO()
        Image.new('RGB', (400, 300), colour).save(output, 'PNG')
        (photos / 'pic.png').write_bytes(output.getvalue())
        (work / 'deck.pptx').unlink(missing_ok=True)
        write(tools, work / 'deck.pptx', deck)
        prints.append(deckedit.fingerprint(Presentation(work / 'deck.pptx').slides[0]))
    assert prints[0] != prints[1]


def test_the_preview_shows_the_picture(tmp_path):
    work, photos, tools = setup(tmp_path)
    write(tools, work / 'deck.pptx', [{'title': 'P', 'title_shown': False, 'shapes': [
        {'type': 'image', 'path': str(photos / 'wide.jpg'), 'x': 0, 'y': 0, 'w': 800, 'h': 400},
        {'type': 'image', 'path': str(photos / 'wide.jpg'), 'x': 800, 'y': 450, 'w': 400, 'h': 400, 'fit': 'cover'}]}], theme='paper')
    shot = slideview.render(Presentation(work / 'deck.pptx'), 1)
    image = Image.open(io.BytesIO(shot['png'])).convert('RGB')
    k = image.size[0] / 1600
    at = lambda x, y: image.getpixel((round(x * k), round(y * k)))       # noqa: E731
    assert near(at(60, 200), RED) and near(at(400, 200), BLUE) and near(at(740, 200), YELLOW) and at(400, 440) == (255, 255, 255)
    # Cover of a 2:1 picture in a square: the outer quarters are cut off, so only the blue middle is left.
    assert near(at(820, 650), BLUE) and near(at(1000, 650), BLUE) and near(at(1180, 650), BLUE) and not shot['left_out']


def test_a_picture_in_a_template_deck_is_scaled_with_it(tmp_path):
    work, photos, tools = setup(tmp_path)
    (photos / 'brand.pptx').write_bytes(branded(10, 5.625))                # a slide three quarters as high as the usual one
    result = write(tools, work / 'deck.pptx', [{'title': 'P', 'image': str(photos / 'wide.jpg'), 'label': 'caption'},
                                               {'title': 'C', 'shapes': [{'type': 'image', 'path': str(photos / 'wide.jpg'),
                                                                          'x': 120, 'y': 360, 'w': 480}]}],
                   template=str(photos / 'brand.pptx'))
    assert result['design']['theme'] == 'template' and 'to_fix' not in result
    deck = Presentation(work / 'deck.pptx')
    (large,), (small,) = shots(deck.slides[0]), shots(deck.slides[1])
    assert abs(large.width / large.height - 2) < .01 and large.left + large.width <= deck.slide_width and large.top + large.height <= deck.slide_height
    assert abs(small.left - Inches(.75)) < 20 and abs(small.top - Inches(2.25)) < 20 and abs(small.width - Inches(3)) < 20


def test_the_tool_says_how_a_picture_is_given():
    assert 'image {path, x, y, w, h, fit: contain|cover, alt}' in slides.PPTX_WRITE_DESCRIPTION
    assert 'image' in slides.LAYOUTS and slides.SLIDE_SCHEMA['properties']['image'] == {'type': 'string'}
    assert pictures.placed({'width': 200, 'height': 100}, (1, 1, 4, 4), 'contain') == ((1, 2.0, 4, 2.0), (0.0, 0.0, 0.0, 0.0))
    assert pictures.placed({'width': 100, 'height': 200}, (1, 1, 4, 4), 'cover') == ((1, 1, 4, 4), (0.0, .25, 0.0, .25))
    assert pictures.kind(b'GIF89a') is None and pictures.kind(b'\xff\xd8\xff\xe0') == 'jpg'
