"""Looking at what the work saved, from the page: every slide at a glance, documents, workbooks, texts, pictures,
and a web page the work made.

- a file is asked for by its name among the files the work saved, never by a path;
- a document, a workbook and a text reach the page as plain data (texts), never as markup;
- a web page is answered for a frame that has no origin, fetches nothing and runs no script unless asked;
- a reviewer (a read-only agent) may look at a slide too.
"""
import base64
import io
import sys
from pathlib import Path

import pytest
from PIL import Image
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from workbench import filepreview, slides, slideview
from workbench.harness import PathHarness, ToolExecutor
from workbench.server import APP_KEY
from test_config_server import bootstrap, serving
from test_engine import start

PAGE = ('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="style.css">'
        '<script src="https://cdn.example.com/lib.js"></script></head><body><h1>Counter</h1><img src="img/chart.png" alt="chart">'
        '<img src="https://example.com/pixel.png"><script src="js/app.js"></script><script src="../outside.js"></script></body></html>')


def png(width=60, height=40):
    output = io.BytesIO()
    Image.new('RGB', (width, height), (30, 90, 200)).save(output, 'PNG')
    return output.getvalue()


def test_documents_workbooks_and_texts_become_plain_data(tmp_path):
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    tools._execute('docx_write', {'path': str(tmp_path / 'r.docx'), 'expected_sha256': 'missing', 'paragraphs': ['First <b>para</b>', '', 'Second'],
                                  'tables': [[['Item', 'Value'], ['Sales', '1,200']]]})
    from docx import Document
    document = Document(tmp_path / 'r.docx')
    document.add_heading('Outlook', level=2)
    document.add_paragraph('a point', style='List Bullet')
    document.save(tmp_path / 'r.docx')
    shown = filepreview.document((tmp_path / 'r.docx').read_bytes())
    assert shown['kind'] == 'document' and not shown['truncated']
    assert [block['type'] for block in shown['blocks']] == ['paragraph', 'paragraph', 'table', 'heading', 'item']
    assert shown['blocks'][0]['text'] == 'First <b>para</b>' and shown['blocks'][2]['rows'] == [['Item', 'Value'], ['Sales', '1,200']]
    assert shown['blocks'][3] == {'type': 'heading', 'level': 2, 'text': 'Outlook'}
    tools._execute('xlsx_write', {'path': str(tmp_path / 'd.xlsx'), 'expected_sha256': 'missing', 'allow_formulas': True, 'cells': [
        {'sheet': 'Sheet', 'cell': 'A1', 'value': 'Month'}, {'sheet': 'Sheet', 'cell': 'B1', 'value': 'Sales'},
        {'sheet': 'Sheet', 'cell': 'A2', 'value': 'Jan'}, {'sheet': 'Sheet', 'cell': 'B2', 'value': 120},
        {'sheet': 'Sheet', 'cell': 'B3', 'value': '=SUM(B2:B2)'}]})
    shown = filepreview.sheets((tmp_path / 'd.xlsx').read_bytes())
    assert shown['sheets'] == [{'name': 'Sheet', 'rows': [['Month', 'Sales'], ['Jan', '120'], ['', '=SUM(B2:B2)']], 'truncated': False}]
    assert filepreview.table('名前,点数\n田中,82\n'.encode('cp932'), 't.csv') == {'kind': 'table', 'rows': [['名前', '点数'], ['田中', '82']], 'truncated': False}
    assert filepreview.table(b'a\tb\n1\t2\n', 't.tsv')['rows'] == [['a', 'b'], ['1', '2']]
    long = filepreview.text(('x' * 1000 + '\n').encode() * 400)
    assert long['kind'] == 'text' and long['truncated'] and len(long['text']) == filepreview.MAX_TEXT
    shown = filepreview.picture(png(60, 40))
    assert (shown['kind'], shown['format'], shown['width'], shown['height']) == ('picture', 'png', 60, 40) and base64.b64decode(shown['data'])[:4] == b'\x89PNG'
    for wrong, read in ((b'not a document', filepreview.document), (b'not a workbook', filepreview.sheets), (b'GIF89a', filepreview.picture)):
        with pytest.raises(filepreview.PreviewError):
            read(wrong)
    assert [filepreview.kind_of(name) for name in ('a.PPTX', 'a.docx', 'a.xlsx', 'a.md', 'a.csv', 'a.HTM', 'a.jpeg', 'a.exe', 'a.pdf', 'a.docm')] == [
        'slides', 'document', 'sheets', 'text', 'table', 'app', 'picture', None, None, None]


def test_a_web_page_takes_in_the_files_of_the_same_work_and_nothing_else():
    asked = []
    files = {'style.css': b'h1{color:red}', 'js/app.js': b'document.title = "ran"; var s = "</script>";', 'img/chart.png': png()}

    def sibling(name):
        asked.append(name)
        return files.get(name)
    html, included, left_out = filepreview.app(PAGE.encode(), sibling)
    assert included == ['js/app.js', 'style.css', 'img/chart.png']
    assert left_out == ['https://cdn.example.com/lib.js', '../outside.js', 'https://example.com/pixel.png']
    assert asked == ['js/app.js', '../outside.js', 'style.css', 'img/chart.png']       # an address on the web is never even looked up
    assert '<style>h1{color:red}</style>' in html and 'var s = "<\\/script>";</script>' in html
    assert '<img src="data:image/png;base64,' in html and 'src="https://example.com/pixel.png"' in html
    # A file that is no picture is not put in as one, and a page too large is not shown at all.
    html, included, left_out = filepreview.app(b'<img src="a.png">', lambda name: b'<svg onload=alert(1)>')
    assert html == '<img src="a.png">' and not included and left_out == ['a.png']
    with pytest.raises(filepreview.PreviewError):
        filepreview.app(b'x' * (filepreview.MAX_APP_BYTES + 1), lambda name: None)
    off, on = filepreview.app_policy(False), filepreview.app_policy(True)
    assert off.startswith('sandbox; ') and 'script-src' not in off and "default-src 'none'" in off
    assert on.startswith('sandbox allow-scripts; ') and "script-src 'unsafe-inline'" in on
    for policy in (off, on):
        assert "form-action 'none'" in policy and "frame-ancestors 'self'" in policy and "base-uri 'none'" in policy
        assert 'allow-same-origin' not in policy and 'allow-top-navigation' not in policy and 'allow-popups' not in policy
        assert 'connect-src' not in policy and 'http' not in policy and "'self'" not in policy.replace("frame-ancestors 'self'", '')


def test_small_pictures_of_slides():
    deck = Presentation()
    slides.build(deck, {'slides': [{'title': f'Slide {number}', 'body': ['a', 'b']} for number in range(3)]})
    small, full = slideview.render(deck, 2, width=320), slideview.render(deck, 2)
    assert (small['width'], small['height']) == (320, 180) and (full['width'], full['height']) == (1280, 720)
    assert slideview.render(deck, 2, width=5000)['width'] == 1280                       # never larger than it is drawn


async def test_the_page_asks_for_saved_files_by_their_names(tmp_path):
    async with serving(tmp_path) as (auth, app, client):
        for route in ('file-preview?name=notes.md', 'app-preview?name=index.html', 'slide-overview?name=deck.pptx'):
            assert (await client.get(auth.origin + '/api/runs/x/' + route)).status == 401
        await bootstrap(auth, client)
        engine = app[APP_KEY]
        work = tmp_path / 'files'
        (work / 'js').mkdir(parents=True)
        (work / 'img').mkdir()
        engine.settings.value['providers'][0]['model'] = 'fixture'
        engine.settings.value['paths'] = {'read_roots': [str(work)], 'write_roots': [str(work)], 'deny_roots': []}
        engine.kick = lambda agent: None
        run, pm = await start(engine, max_workers=0, task='スライドとアプリを作ってください')
        await engine.execute_tool(run, pm, 'pptx_write', {'path': str(work / 'deck.pptx'), 'expected_sha256': 'missing',
                                                          'slides': [{'title': f'Slide {number}', 'body': ['a']} for number in range(11)]})
        for name, data in (('index.html', PAGE.encode()), ('style.css', b'h1{color:red}'), ('js/app.js', b'document.title = "ran";'),
                           ('img/chart.png', png()), ('notes.md', '# メモ\n<script>alert(1)</script>\n'.encode()), ('table.csv', b'a,b\n1,2\n')):
            (work / name).write_bytes(data)
            engine._outputs_saved(run, str(work / name))
        (work / 'outside.js').write_bytes(b'alert("not saved by the work")')
        (work / 'secret.md').write_text('not saved by the work')
        base = auth.origin + f'/api/runs/{run["id"]}/'
        # Texts and tables come as data.
        shown = await (await client.get(base + 'file-preview', params={'name': 'notes.md'})).json()
        assert shown['ok'] and shown['kind'] == 'text' and '<script>alert(1)</script>' in shown['text']
        assert (await (await client.get(base + 'file-preview', params={'name': 'table.csv'})).json())['rows'] == [['a', 'b'], ['1', '2']]
        assert (await (await client.get(base + 'file-preview', params={'name': 'chart.png'})).json())['kind'] == 'picture'
        shown = await (await client.get(base + 'file-preview', params={'name': 'index.html'})).json()
        assert shown['kind'] == 'app' and shown['included'] == ['js/app.js', 'style.css', 'img/chart.png'] and '../outside.js' in shown['left_out']
        for params in ({'name': 'secret.md'}, {'name': str(work / 'notes.md')}, {'name': '../files/notes.md'}, {'name': 'deck.pptx'},
                       {'name': 'notes.md', 'path': 'x'}, {'name': 'tool.exe'}, {}):
            refused = await client.get(base + 'file-preview', params=params)
            assert refused.status == 400 and 'text' not in await refused.json(), params
        # The web page: answered for a frame, with a policy of its own that shuts it off.
        frame = {'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Dest': 'iframe'}
        answer = await client.get(base + 'app-preview', params={'name': 'index.html'}, headers=frame)
        html = await answer.text()
        assert answer.status == 200 and answer.content_type == 'text/html' and '<style>h1{color:red}</style>' in html
        assert 'document.title = "ran";</script>' in html and 'not saved by the work' not in html
        policy = answer.headers['Content-Security-Policy']
        assert policy == filepreview.app_policy(False) and policy.startswith('sandbox; ') and 'script-src' not in policy
        assert answer.headers['X-Frame-Options'] == 'SAMEORIGIN' and answer.headers['X-Content-Type-Options'] == 'nosniff'
        assert 'no-store' in answer.headers['Cache-Control'] and answer.headers['Referrer-Policy'] == 'no-referrer'
        answer = await client.get(base + 'app-preview', params={'name': 'index.html', 'scripts': '1'}, headers=frame)
        assert answer.status == 200 and answer.headers['Content-Security-Policy'] == filepreview.app_policy(True)
        # A request that comes out of such a frame (another origin), or that is not for a frame, is refused.
        for headers in ({'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Dest': 'iframe'}, {'Sec-Fetch-Site': 'same-site', 'Sec-Fetch-Dest': 'iframe'},
                        {'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Dest': 'document'}, {'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Dest': 'script'}):
            refused = await client.get(base + 'app-preview', params={'name': 'index.html', 'scripts': '1'}, headers=headers)
            assert refused.status == 403 and 'Counter' not in await refused.text(), headers
        for params in ({'name': 'notes.md'}, {'name': 'missing.html'}, {'name': 'index.html', 'scripts': 'yes'}, {'name': str(work / 'index.html')}):
            refused = await client.get(base + 'app-preview', params=params, headers=frame)
            assert refused.status == 400 and 'Counter' not in await refused.text(), params
        # Every other answer of the application keeps its own policy: it may not stand in any frame.
        other = await client.get(base + 'file-preview', params={'name': 'notes.md'})
        assert other.headers['X-Frame-Options'] == 'DENY' and "frame-ancestors 'none'" in other.headers['Content-Security-Policy']
        assert "frame-src 'self'" in other.headers['Content-Security-Policy'] and 'sandbox' not in other.headers['Content-Security-Policy']
        # Small pictures of the deck, a few at a time.
        first = await (await client.get(base + 'slide-overview', params={'name': 'deck.pptx'})).json()
        assert first['slides'] == 11 and [picture['slide'] for picture in first['pictures']] == list(range(1, 9))
        assert all(base64.b64decode(picture['png'])[:4] == b'\x89PNG' for picture in first['pictures'])
        assert Image.open(io.BytesIO(base64.b64decode(first['pictures'][0]['png']))).size == (320, 180)
        rest = await (await client.get(base + 'slide-overview', params={'name': 'deck.pptx', 'start': '9'})).json()
        assert [picture['slide'] for picture in rest['pictures']] == [9, 10, 11]
        assert (await (await client.get(base + 'slide-overview', params={'name': 'deck.pptx', 'start': '12'})).json())['pictures'] == []
        for params in ({'name': 'deck.pptx', 'start': '0'}, {'name': 'deck.pptx', 'start': 'x'}, {'name': 'notes.md'}, {'name': 'other.pptx'}):
            assert (await client.get(base + 'slide-overview', params=params)).status == 400, params
        # A reviewer, who only reads, may look at a slide; a connection that turned a picture away still may not.
        pm.read_only = True
        assert engine._slide_view_ready(run, pm)
        pm._screen_refused = 'HTTP 400'
        assert not engine._slide_view_ready(run, pm)
        await engine.close()


def test_the_page_builds_previews_from_data_and_frames_a_web_page_shut_off():
    app = (ROOT / 'static/app.js').read_text(encoding='utf-8')
    page = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    assert all(f'id="{ident}"' in page for ident in ('filePreviewDialog', 'filePreviewBody', 'filePreviewScripts', 'filePreviewSource',
                                                    'slidePreviewOverview', 'slidePreviewThumbs'))
    assert '<input id="filePreviewScripts" type="checkbox">' in page                      # scripts are off until the box is ticked
    assert "$('filePreviewScripts').checked=false" in app
    assert "frame.setAttribute('sandbox',scripts?'allow-scripts':'')" in app and 'allow-same-origin' not in app
    start, end = app.index('function renderFilePreview()'), app.index('function renderCoordinationMonitor(')
    assert 'innerHTML' not in app[start:end] and 'srcdoc' not in app[start:end]           # texts are set as text; the page comes from the server's route
    assert '/slide-overview?name=' in app and '/file-preview?name=' in app and '/app-preview?name=' in app
    assert 'localStorage' not in app and 'sessionStorage' not in app
    (ROOT / 'static/styles.css').read_bytes().decode('cp1252')
