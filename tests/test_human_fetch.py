"""A PDF that a site refuses to the application: the human saves it in their own browser and hands it over.

The human's choice for one piece of work, off by default; no setting turns it on. The application opens
nothing and looks into no folder: it shows the address as a link and takes the file the human chooses.
"""
import asyncio
import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workbench.engine import AdmissionError
from workbench.pdfdocs import PdfLibrary
from workbench.webtools import WebToolError, WebTools
from pdf_fixture import make_pdf
from test_browser_fetch import refusing, tools_with
from test_cockpit_frontend import check
from test_engine import configured, start
from test_frontend import HTML
from test_web_phase9 import http_server, pin

REPORT = make_pdf(['World Economic Outlook', 'Executive summary. Growth is 3.1 percent.'], title='WEO (test)')


def plain_tools(tmp_path):
    tools = WebTools({'search': {'enabled': True, 'provider': 'duckduckgo'}})
    tools.use_pdf_library(PdfLibrary(tmp_path / 'pdf-cache'), 50 * 1024 * 1024)
    return tools


async def test_only_a_refused_pdf_of_a_work_that_chose_it_is_one_to_ask_the_human_for(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        # Not chosen: nothing is ever pending, and the failure is what it was.
        tools = plain_tools(tmp_path)
        with pytest.raises(WebToolError, match=r'HTTP 403 \(access refused\)$'):
            await tools.execute('web_fetch', {'url': base + '/files/text.pdf'})
        assert tools.human_fetch_pending() == ''
        # Chosen: the refused PDF is the one to ask for; a refused page, a missing file and a page that answers are not.
        tools = plain_tools(tmp_path)
        tools.use_human_fetch()
        for path in ('/issue-page', '/missing', '/files/TEXT.PDF'):
            with pytest.raises(WebToolError):
                await tools.execute('web_fetch', {'url': base + path})
        await tools.execute('web_fetch', {'url': base + '/open'})
        assert tools.human_fetch_pending() == base + '/files/TEXT.PDF' and tools.human_limit() == 50 * 1024 * 1024
        # Handed over: taken in like a fetched PDF, and said to come from the human.
        result = await tools.human_saved(base + '/files/TEXT.PDF', REPORT)
        assert result['pages'] == 2 and result['pdf_id'] in tools.pdf_ids and result['fetched_with'] == "the human's own browser"
        assert 'did not check that the file is the one at this address' in result['fetched_note']
        assert tools.human_fetch_pending() == ''
        # Asked for again: what was handed over is given again; nobody is asked.
        again = await tools.execute('web_fetch', {'url': base + '/files/TEXT.PDF'})
        assert again['pdf_id'] == result['pdf_id'] and 'the human was not asked again' in again['fetched_note']
        assert tools.human_fetch_pending() == ''
        # Not handed over: that address is not asked about again; and there is an end to the asking.
        with pytest.raises(WebToolError):
            await tools.execute('web_fetch', {'url': base + '/files/other.pdf'})
        assert tools.human_fetch_pending() == base + '/files/other.pdf'
        tools.human_declined(base + '/files/other.pdf', 'the human did not hand the file over')
        assert tools.human_fetch_pending() == ''
        for index in range(tools.HUMAN_ASKS):
            with pytest.raises(WebToolError):
                await tools.execute('web_fetch', {'url': base + f'/files/{index}.pdf'})
            if tools.human_fetch_pending():
                tools.human_declined(tools.human_fetch_pending(), 'not handed over')
        assert len(tools._human_asked) == tools.HUMAN_ASKS and tools.human_fetch_pending() == ''
        # What is not a PDF is not kept.
        with pytest.raises(WebToolError, match='not a PDF'):
            await tools.human_saved(base + '/files/x.pdf', b'<html>Access Denied</html>')


async def test_where_a_window_was_allowed_the_human_is_asked_only_after_it_failed_too(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        saved = {'kind': 'download', 'file': 'shown.pdf', 'bytes': len(REPORT), 'data': REPORT}
        tools, opened = tools_with(tmp_path, {'/got.pdf': saved, '/refused.pdf': {'status': 403, 'title': 'Access Denied'}})
        tools.use_human_fetch()
        assert (await tools.execute('web_fetch', {'url': base + '/got.pdf'}))['fetched_with'] == 'browser window'
        assert tools.human_fetch_pending() == ''                        # the window brought it: nobody is asked
        with pytest.raises(WebToolError, match='also turned away'):
            await tools.execute('web_fetch', {'url': base + '/refused.pdf'})
        assert tools.human_fetch_pending() == base + '/refused.pdf' and len(opened) == 2


async def waiting(agent):
    for _ in range(300):
        await asyncio.sleep(.01)
        if agent.approval:
            return agent.approval
    raise AssertionError('The human was not asked')


def pieces(data, size):
    return [{'offset': offset, 'total': len(data), 'data': base64.b64encode(data[offset:offset + size]).decode('ascii')}
            for offset in range(0, len(data), size)]


async def test_the_human_hands_the_file_over_and_the_work_goes_on_with_it(tmp_path, monkeypatch):
    """Real-machine case: the report's own address answered HTTP 403 to the application and to a browser driven
    by it, on every try; the human's ordinary browser opened it."""
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search']['enabled'] = True
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            url = f'http://www.imf.example:{port}/files/text.pdf'
            run, pm = await start(engine, max_workers=0, human_fetch=True)
            assert run['human_fetch'] is True and 'the human agreed to fetch a refused PDF themselves' in engine._policy(run, pm)
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': url}))
            asked = await waiting(pm)
            assert asked['tool'] == 'human_fetch' and asked['link'] == url and asked['upload_limit'] > len(REPORT)
            assert '自分のブラウザーで開く' in asked['summary'] and url in asked['summary'] and 'フォルダーも探しません' in asked['summary']
            shown = pm.public()['approval']
            assert shown['link'] == url and shown['upload_limit'] == asked['upload_limit'] and not any(key.startswith('_') for key in shown)
            # There is nothing to approve without a file.
            with pytest.raises(ValueError, match='保存した PDF を選んで'):
                engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'approve'})
            # A file that is not a PDF is refused, and the request stays open for another one.
            page = b'<html>Access Denied</html>' * 10
            with pytest.raises(ValueError, match='PDF ではありません'):
                for piece in pieces(page, 100):
                    engine.approval_file(pm.id, {'approval_id': asked['id'], **piece})
            assert pm.approval is asked and not call.done()
            # Pieces out of order, or of another size than announced, start nothing.
            parts = pieces(REPORT, 400)
            assert len(parts) > 2
            assert engine.approval_file(pm.id, {'approval_id': asked['id'], **parts[0]}) == {'ok': True, 'received': 400, 'complete': False}
            with pytest.raises(ValueError, match='途中で食い違いました'):
                engine.approval_file(pm.id, {'approval_id': asked['id'], **parts[2]})
            for bad in ({'offset': 0, 'total': 0, 'data': ''}, {'offset': 0, 'total': asked['upload_limit'] + 1, 'data': 'AAAA'},
                        {'offset': 0, 'total': 4, 'data': 'not base64 !'}, {'offset': '0', 'total': 4, 'data': 'AAAA'},
                        {'offset': 0, 'total': 4, 'data': 'AAAA', 'path': 'C:\\x.pdf'}):
                with pytest.raises(ValueError):
                    engine.approval_file(pm.id, {'approval_id': asked['id'], **bad})
            with pytest.raises(ValueError, match='すでに終わっています'):
                engine.approval_file(pm.id, {'approval_id': 'ap-other', **parts[0]})
            # The file, piece by piece: the waiting call goes on with it.
            answers = [engine.approval_file(pm.id, {'approval_id': asked['id'], **piece}) for piece in parts]
            assert answers[-1] == {'ok': True, 'received': len(REPORT), 'complete': True} and not answers[0]['complete']
            result = await call
            assert result['pages'] == 2 and result['fetched_with'] == "the human's own browser" and result['pdf_id'] in run['_web'].pdf_ids
            assert pm.approval is None
            events = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch']
            assert len(events) == 1 and '人が自分のブラウザーで保存した PDF を受け取りました（2 ページ）' in events[0] and url in events[0]
            # The same address again: the file is given again and nobody is asked.
            again = await engine.execute_tool(run, pm, 'web_fetch', {'url': url})
            assert again['pdf_id'] == result['pdf_id'] and pm.approval is None
            # A request that has ended takes no file.
            with pytest.raises(ValueError, match='すでに終わっています'):
                engine.approval_file(pm.id, {'approval_id': asked['id'], **parts[0]})
            # Not handed over: the failure stands, the agent is told not to ask again, and that address is not asked about again.
            other = f'http://www.imf.example:{port}/files/april.pdf'
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': other}))
            asked = await waiting(pm)
            engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'reject'})
            with pytest.raises(ValueError) as refused:
                await call
            assert 'HTTP 403' in str(refused.value) and '重ねて依頼しないでください' in str(refused.value)
            with pytest.raises(ValueError, match=r'HTTP 403 \(access refused\)$'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': other})
            assert pm.approval is None and not run.get('_human_fetch_unanswered')
            # Nobody answers: the asking ends for this piece of work.
            monkeypatch.setattr(type(engine), 'HUMAN_FETCH_SECONDS', .05)
            with pytest.raises(ValueError, match='重ねて依頼しないでください'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': f'http://www.imf.example:{port}/files/third.pdf'})
            assert run['_human_fetch_unanswered'] is True
            with pytest.raises(ValueError, match=r'HTTP 403 \(access refused\)$'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': f'http://www.imf.example:{port}/files/fourth.pdf'})
            assert pm.approval is None
    finally:
        await engine.close()


async def test_nobody_is_asked_unless_the_work_chose_it(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search']['enabled'] = True
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            url = f'http://www.imf.example:{port}/files/text.pdf'
            run, pm = await start(engine, max_workers=0)
            assert run['human_fetch'] is False and 'fetch a refused PDF themselves' not in engine._policy(run, pm)
            with pytest.raises(ValueError, match=r'HTTP 403 \(access refused\)$'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': url})
            assert pm.approval is None
        with pytest.raises(AdmissionError) as invalid:
            await start(engine, max_workers=0, human_fetch='yes')
        assert invalid.value.code == 'invalid_human_fetch'
        # Without web search the choice means nothing, and is not kept as chosen.
        engine.settings.value['search']['enabled'] = False
        run, pm = await start(engine, max_workers=0, human_fetch=True)
        assert run['human_fetch'] is False
    finally:
        await engine.close()


def test_the_start_screen_offers_it_unticked_and_the_card_has_a_link_and_a_file():
    assert 'id="humanFetchAllow" type="checkbox" aria-describedby' in HTML and 'id="humanFetchAllow" type="checkbox" checked' not in HTML
    assert HTML.index('id="browserFetchAllow"') < HTML.index('id="humanFetchAllow"')
    assert 'id="approvalLink" class="button secondary" target="_blank" rel="noopener noreferrer"' in HTML
    assert 'id="approvalFileInput" type="file" accept=".pdf,application/pdf"' in HTML
    check(r'''
// The start screen: offered with web search, sent only when ticked.
seedSelection();ui.config=ui.config||{};ui.config.search={...(ui.config.search||{}),enabled:true};
$('taskInput').value='要約して';
const payloadOf=()=>runPayload();
$('humanFetchAllow').checked=false;assert.ok(!('human_fetch' in payloadOf()));
$('humanFetchAllow').checked=true;assert.equal(payloadOf().human_fetch,true);
ui.config.search.enabled=false;assert.ok(!('human_fetch' in payloadOf()));ui.config.search.enabled=true;
// The card of a request for a file: a link to open, a file to choose, and no "approve".
const agent=getAgent();
agent.approval={id:'ap-1',tool:'human_fetch',summary:'URL: https://www.imf.org/x/text.pdf',requested_at:1,link:'https://www.imf.org/x/text.pdf',upload_limit:1048576};
renderApproval(agent);
assert.equal($('approvalFile').hidden,false);assert.equal($('approveAction').hidden,true);
assert.equal($('approvalLink').getAttribute('href'),'https://www.imf.org/x/text.pdf');assert.equal($('approvalLink').hidden,false);
assert.equal($('approvalFileSend').disabled,true);                       // no file chosen yet
assert.ok($('approvalTool').textContent.includes('自分のブラウザーで保存して渡す'));
// An address that is not a web address is not made a link.
agent.approval={...agent.approval,id:'ap-2',link:'javascript:alert(1)'};renderApproval(agent);
assert.equal($('approvalLink').hidden,true);assert.equal($('approvalLink').getAttribute('href'),'about:blank');
// Any other request: the card is as it was.
agent.approval={id:'ap-3',tool:'python_execute',summary:'x',requested_at:1};renderApproval(agent);
assert.equal($('approvalFile').hidden,true);assert.equal($('approveAction').hidden,false);
// The file goes in pieces of the size every request may have, in order, and the last one completes it.
assert.ok(APPROVAL_FILE_PIECE*4/3<1024*1024);
assert.equal(base64Of(new Uint8Array([37,80,68,70])),'JVBERg==');
''')


async def test_the_file_reaches_the_application_only_as_requests_of_its_own_page(tmp_path):
    """The pieces are ordinary requests: signed in, same origin, this start of the application, JSON, the usual size."""
    from workbench.server import APP_KEY
    from test_config_server import bootstrap, serving
    async with serving(tmp_path / 'http') as (auth, app, client):
        engine, headers = app[APP_KEY], {'Origin': auth.origin}
        piece = {'approval_id': 'ap-none', 'offset': 0, 'total': 4, 'data': 'JVBERg=='}
        url = auth.origin + '/api/agents/a-none/approval-file'
        assert (await client.post(url, json=piece, headers=headers)).status == 401                 # not signed in
        await bootstrap(auth, client)
        instance = {**headers, 'X-Workbench-Instance': engine.instance_id}
        response = await client.post(url, json=piece, headers=instance)
        assert response.status == 400 and 'エージェントが見つかりません' in (await response.json())['error']
        assert (await client.post(url, json=piece, headers={**headers, 'X-Workbench-Instance': 'another-start'})).status == 409
        assert (await client.post(url, json=piece, headers={**instance, 'Origin': 'https://attacker.invalid'})).status == 403
        assert (await client.post(url, data=b'%PDF-1.7', headers={**instance, 'Content-Type': 'application/pdf'})).status == 415
        too_large = {**piece, 'data': 'A' * (1024 * 1024 + 16)}
        assert (await client.post(url, json=too_large, headers=instance)).status in {400, 413}       # one request is held to its size


# --- after the hand-over: no window for that file, and the report says where it came from -------------

async def test_a_file_the_human_handed_over_is_never_taken_to_a_browser_window(tmp_path, monkeypatch):
    """Real-machine case: after the hand-over the same address went to a browser window once more, and the
    window's tab crashed."""
    from workbench import webtools
    from test_browser_fetch import PAGE
    seen, calls = [], []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        file = base + '/files/Text.pdf'

        async def opener(url, max_download_bytes, person_seconds=0, check_words=(), via='', follow=False, through='', skip=()):
            calls.append((url, tuple(skip)))
            assert not url.lower().endswith('/files/text.pdf'), 'the handed-over file went to a window'
            return {'kind': 'page', 'url': url, 'status': 200, 'content_type': 'text/html', 'title': 'October issue',
                    'html': PAGE.replace('/files/weo.pdf', '/files/text.pdf'), 'truncated': False, 'file': '', 'bytes': 0,
                    'check': False, 'data': None, 'linked': {}, 'route': 'address'}

        tools = plain_tools(tmp_path)
        tools.use_human_fetch()
        tools.use_browser_fetch(opener)
        monkeypatch.setattr(webtools, 'report_address', lambda url: file.lower() if '/issue' in url else '')
        handed = await tools.human_saved(file, REPORT)
        requests = len(seen)
        # The same address, however it is written: the file, and nothing is asked of the site or of a window.
        for written in (file, file.lower(), base + '/FILES/TEXT.PDF'):
            again = await tools.execute('web_fetch', {'url': written})
            assert again['pdf_id'] == handed['pdf_id'] and 'the human was not asked again' in again['fetched_note']
        assert len(seen) == requests and calls == [] and tools.human_fetch_pending() == ''
        # A page that links to it is read in a window: the window is told not to go on to that file, and the page says the file is there.
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        assert calls == [(base + '/issue', (file.lower(),))]
        assert page['linked_pdf']['pdf_id'] == handed['pdf_id'] and 'handed over earlier in this work' in page['linked_pdf_note']
        assert 'report_address' not in page
        # The size-and-date question about it leads to the file as well, without a window.
        asked = await tools.execute('web_fetch', {'url': file, 'headers_only': True})
        assert asked['pdf_id'] == handed['pdf_id'] and len(calls) == 1
        # In the list of PDFs of the work it is marked as handed over.
        assert tools.pdf_ids[handed['pdf_id']]['handed_over'] is True


def test_the_window_does_not_go_on_to_a_report_the_work_already_has(tmp_path):
    from workbench import selenium_worker as worker
    from test_browser_fetch import fetch_job, moves, run_fetch
    page = 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026'
    full = 'https://www.imf.org/-/media/Files/Publications/WEO/2026/October/English/text.pdf'
    links = [[full, 'Full Report']]
    result, window, _ = run_fetch(tmp_path, {'links': links, 'files': {full: REPORT}}, url=page, follow=True, skip=[full.lower()])
    assert result['kind'] == 'page' and result['linked'] == {} and moves(window) == [('get', page)]
    # Another report on that page is still followed.
    other = full.replace('October', 'April')
    result, window, _ = run_fetch(tmp_path, {'links': [[other, 'Full Report']], 'files': {other: REPORT}}, url=page, follow=True, skip=[full.lower()])
    assert result['linked']['kind'] == 'download' and moves(window) == [('get', page), ('follow', other)]
    for bad in ('x', [5], ['a'] * 21, [''], ['x' * 2001]):
        with pytest.raises(ValueError):
            worker.run_fetch_job(fetch_job(skip=bad), tmp_path, driver_factory=lambda *_: pytest.fail('no window'))


async def test_the_report_of_the_work_says_that_the_human_handed_the_file_over(tmp_path, monkeypatch):
    """Real-machine case: the final report listed the file the human had handed over as "downloaded in this work"."""
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search']['enabled'] = True
    engine.kick = lambda agent: None
    long_report = make_pdf([f'Page {number}. Growth is 3.1 percent.' for number in range(1, 13)], title='WEO (test, 12 pages)')
    try:
        async with http_server(refusing(seen)) as port:
            url = f'http://www.imf.example:{port}/files/text.pdf'
            run, pm = await start(engine, max_workers=0, human_fetch=True, review=False, task='要約を summary.docx に保存して')
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': url}))
            asked = await waiting(pm)
            for piece in pieces(long_report, 4096):
                engine.approval_file(pm.id, {'approval_id': asked['id'], **piece})
            fetched = await call
            assert fetched['pages'] == 12
            await engine.execute_tool(run, pm, 'docx_write', {'path': str(work / 'summary.docx'), 'expected_sha256': 'missing', 'paragraphs': ['要約']})
            # Not one page was read: the notice and the footer name the file as handed over, not as downloaded.
            assert 'The human handed over' in (engine._main_pdf_gate(run, pm) or '')
            footer = engine._main_pdf_footer(run)
            assert 'この作業で人から受け取った PDF のうち最もページ数の多い' in footer and 'ダウンロードした' not in footer
            # Read: the list of PDFs of the work says where it came from.
            await engine.execute_tool(run, pm, 'pdf_read', {'pdf_id': fetched['pdf_id'], 'first_page': 1, 'last_page': 12})
            listed = engine._pdf_footer(run)
            assert f'- {url} — 人が自分のブラウザーで保存して渡したファイル（アプリはダウンロードしていません）' in listed
            assert 'この作業でダウンロード' not in listed and '人から受け取った PDF は、フォルダーには保存されていません' in listed
            # Saved into the folder and read by its path: still the file the human handed over.
            saved = await engine.execute_tool(run, pm, 'pdf_save', {'pdf_id': fetched['pdf_id'], 'path': str(work / 'text.pdf')})
            by_path = await engine.execute_tool(run, pm, 'pdf_read', {'path': str(work / 'text.pdf'), 'first_page': 1, 'last_page': 1})
            assert 'the human saved from' in by_path['origin'] and 'did not download it' in by_path['origin']
            listed = engine._pdf_footer(run)
            assert '人が自分のブラウザーで保存して渡したファイル' in listed and 'フォルダーに保存した PDF: ' in listed and saved
    finally:
        await engine.close()


async def test_what_the_window_did_is_recorded_before_the_human_is_asked(tmp_path, monkeypatch):
    """Real-machine case: "browser try: refused" was recorded in the second the human's file arrived, minutes after
    the window had been turned away, and read as a try made after the hand-over."""
    import workbench.engine as engine_module
    windows = []

    async def execute_fetch(*args, **kwargs):
        windows.append(args[3])
        return {'kind': 'page', 'url': args[3], 'status': 403, 'content_type': 'text/html', 'title': 'Access Denied',
                'html': '<html>Access Denied</html>', 'truncated': False, 'file': '', 'bytes': 0, 'check': False,
                'data': None, 'linked': {}, 'linked_data': None, 'route': 'address', 'records': ''}

    monkeypatch.setattr(engine_module, 'execute_fetch', execute_fetch)
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search'].update(enabled=True, browser_fetch=True)
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            url = f'http://www.imf.example:{port}/files/text.pdf'
            run, pm = await start(engine, max_workers=0, human_fetch=True)
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': url}))
            asked = await waiting(pm)
            tries = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch']
            assert asked['tool'] == 'human_fetch' and windows == [url]
            assert len(tries) == 1 and 'ブラウザで試行 → 拒否（refused (HTTP 403)' in tries[0]      # already there while the human is asked
            for piece in pieces(REPORT, 4096):
                engine.approval_file(pm.id, {'approval_id': asked['id'], **piece})
            assert (await call)['fetched_with'] == "the human's own browser"
            tries = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch']
            assert len(tries) == 2 and '人が自分のブラウザーで保存した PDF を受け取りました' in tries[1]   # nothing more of the window
            # After the hand-over no window opens for that address.
            await engine.execute_tool(run, pm, 'web_fetch', {'url': url})
            assert windows == [url] and len([row for row in engine.events if row['kind'] == 'browser_fetch']) == 2
    finally:
        await engine.close()


async def test_a_refused_page_is_one_to_ask_for_only_while_the_work_about_a_pdf_has_none(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.iea.example:{port}'
        tools = plain_tools(tmp_path)
        tools.use_human_fetch()
        for path in ('/reports/outlook', '/missing'):
            with pytest.raises(WebToolError):
                await tools.execute('web_fetch', {'url': base + path})
        # A work that is not about a PDF asks nobody for a page; one that is asks for the refused page.
        assert tools.human_fetch_pending() == '' and tools.human_fetch_pending(pages=True) == base + '/reports/outlook'
        assert tools.human_fetch_is_page(base + '/reports/outlook') and not tools.human_fetch_is_page(base + '/files/a.pdf')
        # A refused address of the file itself comes first.
        with pytest.raises(WebToolError):
            await tools.execute('web_fetch', {'url': base + '/files/a.pdf'})
        assert tools.human_fetch_pending(pages=True) == base + '/files/a.pdf'
        tools.human_declined(base + '/files/a.pdf', 'not handed over')
        assert tools.human_fetch_pending(pages=True) == base + '/reports/outlook'
        # The file the human saved from the page: said to be from that page, and given again for the page.
        result = await tools.human_saved(base + '/reports/outlook', REPORT)
        assert result['pages'] == 2 and 'saved the report\'s PDF from it' in result['fetched_note'] and 'not the page' in result['fetched_note']
        again = await tools.execute('web_fetch', {'url': base + '/reports/outlook'})
        assert again['pdf_id'] == result['pdf_id']
        # The work has a PDF now: no further page is asked about.
        with pytest.raises(WebToolError):
            await tools.execute('web_fetch', {'url': base + '/reports/another'})
        assert tools.human_fetch_pending(pages=True) == ''
        # Without a PDF: at most HUMAN_PAGE_ASKS pages in one work.
        tools = plain_tools(tmp_path)
        tools.use_human_fetch()
        for index in range(tools.HUMAN_PAGE_ASKS + 1):
            with pytest.raises(WebToolError):
                await tools.execute('web_fetch', {'url': base + f'/reports/{index}'})
            if index < tools.HUMAN_PAGE_ASKS:
                assert tools.human_fetch_pending(pages=True) == base + f'/reports/{index}'
                tools.human_declined(base + f'/reports/{index}', 'not handed over')
        assert tools.human_fetch_pending(pages=True) == ''


async def test_the_human_is_asked_to_save_the_report_from_a_refused_page(tmp_path, monkeypatch):
    """Real-machine case: the publisher's file address was gone (HTTP 404) and the report's page answered HTTP 403.
    No card appeared; the coordinator asked the human twice in words to put the PDF into a folder."""
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search']['enabled'] = True
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            page = f'http://www.iea.example:{port}/reports/world-energy-outlook'
            # A work that does not speak of a PDF: the refused page stands as it is.
            run, pm = await start(engine, max_workers=0, human_fetch=True)
            with pytest.raises(ValueError, match=r'HTTP 403 \(access refused\)$'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': page})
            assert pm.approval is None
            await engine.stop_run(run['id'])
            run, pm = await start(engine, max_workers=0, human_fetch=True,
                                  task='Read the World Energy Outlook PDF and write summary.docx')
            assert 'do not ask the human to put a PDF into a folder' in engine._policy(run, pm)
            with pytest.raises(ValueError, match='HTTP 404'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': f'http://www.iea.example:{port}/missing'})
            assert pm.approval is None                    # nothing was refused yet: nobody is asked
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': page}))
            asked = await waiting(pm)
            assert asked['tool'] == 'human_fetch' and asked['link'] == page
            assert asked['summary'].startswith('このページを自分のブラウザーで開き、報告書の PDF を保存して渡してください。')
            assert page in asked['summary'] and 'フォルダーも探しません' in asked['summary']
            for piece in pieces(REPORT, 400):
                engine.approval_file(pm.id, {'approval_id': asked['id'], **piece})
            result = await call
            assert result['pages'] == 2 and result['fetched_with'] == "the human's own browser" and result['content_type'] == 'application/pdf'
            assert 'this is that PDF, not the page' in result['fetched_note']
            events = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch' and row['run_id'] == run['id']]
            assert len(events) == 1 and '拒否されたページから人が保存' in events[0] and page in events[0]
            # The page again: the PDF again. Another refused page: the work has its PDF, nobody is asked.
            assert (await engine.execute_tool(run, pm, 'web_fetch', {'url': page}))['pdf_id'] == result['pdf_id']
            with pytest.raises(ValueError) as other:
                await engine.execute_tool(run, pm, 'web_fetch', {'url': f'http://www.iea.example:{port}/reports/other'})
            assert pm.approval is None and 'HTTP 403' in str(other.value)
            assert f"人がすでに報告書の PDF を渡しています: pdf_id {result['pdf_id']}（2 ページ、{page} から保存）" in str(other.value)
            # The same page written with a closing "/": the same file, nobody is asked.
            assert (await engine.execute_tool(run, pm, 'web_fetch', {'url': page + '/'}))['pdf_id'] == result['pdf_id']
            assert pm.approval is None
            # Not handed over: the agent is told not to ask for it in words either.
            await engine.stop_run(run['id'])
            run, pm = await start(engine, max_workers=0, human_fetch=True, task='報告書のPDFを読んで要約してください')
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': page}))
            asked = await waiting(pm)
            engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'reject'})
            with pytest.raises(ValueError) as refused:
                await call
            assert 'このページを自分のブラウザーで開いて' in str(refused.value) and 'フォルダーに置くよう頼むこともしないでください' in str(refused.value)
    finally:
        await engine.close()


async def test_two_agents_that_need_the_same_refused_page_make_one_request(tmp_path, monkeypatch):
    """Real-machine case: the coordinator and a worker each showed a card for the same report page, and the human
    handed the same 564-page PDF over twice."""
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search']['enabled'] = True
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            page = f'http://www.iea.example:{port}/reports/world-energy-outlook'
            run, pm = await start(engine, max_workers=1, human_fetch=True, task='Read the report PDF and write summary.docx')
            spawned = await engine.execute_tool(run, pm, 'spawn_worker', {'role': 'reader', 'task': 'Read the PDF.', 'profile_id': 'local'})
            worker = engine.agents[spawned['agent_id']]
            first = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': page}))
            asked = await waiting(pm)
            second = asyncio.create_task(engine.execute_tool(run, worker, 'web_fetch', {'url': page}))
            third = asyncio.create_task(engine.execute_tool(run, worker, 'web_fetch', {'url': page.replace('/world-energy-outlook', '/weo-data')}))
            await asyncio.sleep(.2)
            assert worker.approval is None and not second.done() and not third.done()       # they wait for the one answer
            for piece in pieces(REPORT, 400):
                engine.approval_file(pm.id, {'approval_id': asked['id'], **piece})
            got, same = await first, await second
            assert same['pdf_id'] == got['pdf_id'] and 'the human was not asked again' in same['fetched_note']
            # Another refused page of the site, asked for meanwhile: no card; the worker is told what the work has.
            with pytest.raises(ValueError) as other:
                await third
            assert f"pdf_id {got['pdf_id']}（2 ページ" in str(other.value) and 'ask_user でも依頼しないでください' in str(other.value)
            assert pm.approval is None and worker.approval is None
            assert len([row for row in engine.events if row['kind'] == 'browser_fetch']) == 1
            # Not handed over: the second agent gets the same refusal, and no card of its own.
            await engine.stop_run(run['id'])
            run, pm = await start(engine, max_workers=1, human_fetch=True, task='Read the report PDF and write summary.docx')
            spawned = await engine.execute_tool(run, pm, 'spawn_worker', {'role': 'reader', 'task': 'Read the PDF.', 'profile_id': 'local'})
            worker = engine.agents[spawned['agent_id']]
            first = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': page}))
            asked = await waiting(pm)
            second = asyncio.create_task(engine.execute_tool(run, worker, 'web_fetch', {'url': page}))
            await asyncio.sleep(.2)
            engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'reject'})
            for call in (first, second):
                with pytest.raises(ValueError, match='渡されませんでした'):
                    await call
            assert worker.approval is None and pm.approval is None
    finally:
        await engine.close()
