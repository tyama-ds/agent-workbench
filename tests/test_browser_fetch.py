"""One try in a visible browser window for an address that refused the ordinary request.

The human's choice, off by default: per installation (settings) and per piece of work (start screen).
No browser is started here: the worker runs against a fake driver, and the engine against a fake opener.
"""
import json
import sys
from pathlib import Path

import pytest
from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import selenium_runner, selenium_worker as worker
from workbench.config import DEFAULT, validate_settings
from workbench.engine import AdmissionError
from workbench.harness import HarnessError, PathHarness
from workbench.pdfdocs import PdfLibrary
from workbench.webtools import BrowserCheck, WebToolError, WebTools
from pdf_fixture import make_pdf
from test_engine import configured, start
from test_web_phase9 import http_server, pin

REPORT = make_pdf(['World Economic Outlook', 'Executive summary. Growth is 3.2 percent.'], title='WEO (test)')
LONG_REPORT = make_pdf([f'World Economic Outlook, page {number}. Growth is 3.2 percent.' for number in range(1, 13)], title='WEO (test, 12 pages)')
PAGE = '<html><head><title>World Economic Outlook Reports</title></head><body><h1>Reports</h1><a href="/files/weo.pdf">Full report</a></body></html>'


# --- the worker: what is done in the window ---------------------------------------------------------

class Window:
    """What the worker needs from a WebDriver. ``arrives`` writes a file into the download folder when the
    address is loaded; otherwise ``html`` stands in the window."""

    def __init__(self, downloads, *, arrives=None, html=PAGE, status=200, content_type='text/html', closes=False, never=False,
                 title='World Economic Outlook Reports', passes_after=None, clock=None, shown=b'', links=(), files=None,
                 unreadable=False, busy_until=None, busy_error=None, ready='complete', silent=()):
        self.silent = set(silent)  # addresses that bring nothing when a link to them is followed
        self.ready = ready  # what the page says of itself: 'interactive' while its images and scripts still load
        self.unreadable = unreadable  # the window stops answering when its content is asked for
        # The page does not answer questions about itself until this many seconds have passed (it is busy loading).
        self.busy_until, self.busy_error = busy_until, busy_error or TimeoutError('script timeout')
        # The page's links (or page address -> its links); address -> PDF it shows.
        self.links, self.files = links if isinstance(links, dict) else [list(row) for row in links], files or {}
        self.downloads, self.arrives, self.html, self.status = downloads, arrives, html, status
        self.content_type, self.closes, self.never = content_type, closes, never
        self.calls, self.current_url, self._title = [], 'data:,', title
        # A person passes the site's check after this many seconds: the page then turns into the real one.
        self.passes_after, self.clock = passes_after, clock
        self.shown = shown  # the bytes of a PDF the window shows in its viewer, or the page's error text

    def _passed(self):
        return self.passes_after is not None and self.clock() >= self.passes_after

    @property
    def title(self):
        return 'World Economic Outlook Reports' if self._passed() else self._title

    def set_page_load_timeout(self, value):
        self.calls.append(('load_timeout', value))

    def set_script_timeout(self, value):
        self.calls.append(('script_timeout', value))

    def implicitly_wait(self, value):
        self.calls.append(('implicit', value))

    def execute_cdp_cmd(self, name, args):
        self.calls.append((name, args))

    def get(self, url):
        self.calls.append(('get', url))
        self._load(url)

    def _load(self, url):
        if self.arrives:
            name, data = self.arrives
            (self.downloads / name).write_bytes(data)  # the window stays on its empty start page
        elif not self.never:
            self.current_url = url
            if url in self.files:  # this address shows a PDF in the viewer
                self.content_type, self.html, self.shown = 'application/pdf', '<html><body><embed></body></html>', self.files[url]

    def execute_async_script(self, script):
        # The page's own fetch of the document it shows: its session, its cache, no other address.
        assert "fetch(window.location.href, {credentials: 'include', cache: 'force-cache'})" in script and 'click' not in script
        self.calls.append(('fetch_shown',))
        return self.shown if isinstance(self.shown, str) else len(self.shown)

    def execute_script(self, script, *args):
        if '__awbPdf' in script:
            import base64
            self.calls.append(('chunk', *args))
            return base64.b64encode(self.shown[args[0]:args[1]]).decode('ascii')
        if 'querySelectorAll' in script:
            assert 'click' not in script and 'dispatchEvent' not in script  # the links are read, never used
            self.calls.append(('links',))
            return self.links.get(self.current_url, []) if isinstance(self.links, dict) else self.links
        if 'location' in script:
            # Going on to an address the page links to: the page's own navigation, and nothing else.
            assert script == 'window.location.assign(arguments[0]);' and len(args) == 1
            self.calls.append(('follow', args[0]))
            if args[0] not in self.silent:
                self._load(args[0])
            return None
        assert 'responseStatus' in script and 'click' not in script  # only reads how the page arrived
        if self.closes:
            raise RuntimeError('no such window')
        if self.busy_until is not None and self.clock() < self.busy_until:
            raise self.busy_error
        return [200 if self._passed() else self.status, self.content_type, self.ready]

    @property
    def page_source(self):
        if self.unreadable:
            raise TimeoutError('timeout: Timed out receiving message from renderer')
        return PAGE if self._passed() else self.html

    def quit(self):
        self.calls.append(('quit',))

    def __getattr__(self, name):  # click, send_keys, find_element, add_cookie ... must never be used
        raise AssertionError(f'the fetch worker must not call {name}')


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def fetch_job(**changes):
    return {'mode': 'fetch', 'url': 'https://www.imf.org/-/media/files/weo/text.pdf', 'wait_seconds': 30,
            'max_page_chars': 20000, 'max_download_bytes': 1024 * 1024,
            'browser_executable': 'C:\\edge\\msedge.exe', 'proxy_url': '', **changes}


def run_fetch(tmp_path, window_options, **job):
    clock = Clock()
    (tmp_path / 'downloads').mkdir(exist_ok=True)
    window = Window(tmp_path / 'downloads', clock=clock, **window_options)
    result = worker.run_fetch_job(fetch_job(**job), tmp_path, driver_factory=lambda *_: window, clock=clock, sleep=clock.sleep)
    return result, window, clock


def test_the_window_loads_the_address_once_saves_a_pdf_and_is_closed(tmp_path):
    result, window, _ = run_fetch(tmp_path, {'arrives': ('text.pdf', REPORT)})
    assert result['kind'] == 'download' and result['file'] == 'text.pdf' and result['bytes'] == len(REPORT)
    assert [call for call in window.calls if call[0] == 'get'] == [('get', 'https://www.imf.org/-/media/files/weo/text.pdf')]
    assert ('Browser.setDownloadBehavior', {'behavior': 'allow', 'downloadPath': str(tmp_path / 'downloads')}) in window.calls
    assert window.calls[-1] == ('quit',)


def test_a_page_a_refusal_a_closed_window_and_nothing_at_all_are_told_apart(tmp_path):
    page, window, clock = run_fetch(tmp_path / 'a', {}, url='https://www.imf.org/en/Publications/WEO') if (tmp_path / 'a').mkdir() is None else None
    assert page['kind'] == 'page' and page['status'] == 200 and page['title'] == 'World Economic Outlook Reports'
    assert page['html'] == PAGE and page['url'] == 'https://www.imf.org/en/Publications/WEO' and clock.now >= 2
    assert window.calls[-1] == ('quit',)
    (tmp_path / 'b').mkdir()
    denied, window, _ = run_fetch(tmp_path / 'b', {'html': '<html><title>Access Denied</title></html>', 'status': 403})
    assert denied['kind'] == 'page' and denied['status'] == 403 and window.calls[-1] == ('quit',)
    (tmp_path / 'c').mkdir()
    closed, window, _ = run_fetch(tmp_path / 'c', {'closes': True})
    assert closed['kind'] == 'closed' and closed['html'] == '' and window.calls[-1] == ('quit',)
    (tmp_path / 'd').mkdir()
    nothing, window, clock = run_fetch(tmp_path / 'd', {'never': True}, wait_seconds=10)
    assert nothing['kind'] == 'timeout' and 10 <= clock.now <= 11 and window.calls[-1] == ('quit',)
    # A download that is still being written is waited for; one over the limit is given up.
    (tmp_path / 'e').mkdir()
    partial, _, clock = run_fetch(tmp_path / 'e', {'arrives': ('text.pdf.crdownload', b'%PDF-1.4 half')}, wait_seconds=5)
    assert partial['kind'] == 'timeout' and clock.now >= 5
    (tmp_path / 'f').mkdir()
    large, window, _ = run_fetch(tmp_path / 'f', {'arrives': ('big.pdf', b'%PDF' + b'0' * 5000)}, max_download_bytes=2048)
    assert large['kind'] == 'too_large' and large['bytes'] == 5004 and window.calls[-1] == ('quit',)
    for bad in ({'wait_seconds': 1}, {'wait_seconds': 3000}, {'url': 'file:///C:/secret'}, {'max_download_bytes': 5}):
        with pytest.raises(ValueError):
            worker.run_fetch_job(fetch_job(**bad), tmp_path, driver_factory=lambda *_: Window(tmp_path))


def test_a_pdf_that_the_window_shows_instead_of_saving_is_read_from_the_page_and_saved(tmp_path, monkeypatch):
    """Real-machine case (Edge 141): five tries, each 'the PDF was shown in the window but not saved'. The
    preference to download PDFs did not take; the window had the document all the same."""
    for name in 'abcd':
        (tmp_path / name).mkdir()
    viewer = {'content_type': 'application/pdf', 'html': '<html><body><embed type="application/pdf"></body></html>'}
    monkeypatch.setattr(worker, '_SHOWN_STEP', 2048)  # several pieces
    large = REPORT + b'%' * 5000
    shown, window, _ = run_fetch(tmp_path / 'a', {**viewer, 'shown': large})
    assert shown['kind'] == 'download' and shown['file'] == 'shown.pdf' and shown['bytes'] == len(large)
    assert (tmp_path / 'a' / 'downloads' / 'shown.pdf').read_bytes() == large
    chunks = [call for call in window.calls if call[0] == 'chunk']
    assert len(chunks) == -(-len(large) // 2048) and chunks[0] == ('chunk', 0, 2048) and window.calls[-1] == ('quit',)
    assert ('script_timeout', 120) in window.calls and window.calls.count(('get', fetch_job()['url'])) == 1
    # Too large for the limit, or the page cannot give the data: said, and nothing is saved.
    big, _, _ = run_fetch(tmp_path / 'b', {**viewer, 'shown': b'%PDF' + b'0' * 5000}, max_download_bytes=2048)
    assert big['kind'] == 'too_large' and big['bytes'] == 5004 and not list((tmp_path / 'b' / 'downloads').iterdir())
    failed, window, _ = run_fetch(tmp_path / 'c', {**viewer, 'shown': 'error: TypeError: Failed to fetch'})
    assert failed['kind'] == 'page' and failed['content_type'] == 'application/pdf'
    assert failed['title'] == 'The PDF was shown but could not be read from the page: error: TypeError: Failed to fetch'
    assert window.calls[-1] == ('quit',)
    # An ordinary page is not fetched again.
    page, window, _ = run_fetch(tmp_path / 'd', {})
    assert page['kind'] == 'page' and ('fetch_shown',) not in window.calls


CHECK = {'html': '<html><title>Just a moment...</title><body>Verify you are human</body></html>', 'title': 'Just a moment...', 'status': 403}
WORDS = ['just a moment', 'verify you are human']


def moves(window):
    """Where the window went, in order: an address typed ('get') or a link of the page followed ('follow')."""
    return [call for call in window.calls if call[0] in ('get', 'follow')]


def test_a_file_is_opened_from_the_page_that_links_to_it_in_the_same_window(tmp_path):
    """The page a window read before is loaded first; the file is then asked for in that window and session."""
    page, file = 'https://www.imf.org/en/publications/weo/issues/2026/10/13/outlook', 'https://www.imf.org/-/media/files/weo/text.pdf'
    result, window, _ = run_fetch(tmp_path, {'content_type': 'application/pdf', 'html': '<html><body><embed></body></html>',
                                             'title': 'text.pdf', 'shown': REPORT}, url=file, via=page)
    assert result['kind'] == 'download' and (tmp_path / 'downloads' / result['file']).read_bytes() == REPORT
    assert [call for call in window.calls if call[0] == 'get'] == [('get', page), ('get', file)]   # one window, in this order
    assert window.calls[-1] == ('quit',) and result['route'] == 'address'       # the page has no link to it: the address is typed
    with pytest.raises(ValueError):
        worker.run_fetch_job(fetch_job(via='file:///C:/Users'), tmp_path, driver_factory=lambda *_: pytest.fail('no window'))
    for pattern in ('(', 'x' * 301, 5):
        with pytest.raises(ValueError):
            worker.run_fetch_job(fetch_job(via=page, through=pattern), tmp_path, driver_factory=lambda *_: pytest.fail('no window'))


def test_a_link_that_is_on_the_page_is_followed_and_an_address_that_is_not_is_typed(tmp_path):
    """Real-machine case: a report's address, opened on its own in a window, was given on one try and refused
    (HTTP 403) on another. Where a page leads to the file, the window goes the way a reader goes: it follows
    the links that are there, and asks for the file once."""
    series = 'https://www.imf.org/en/Publications/WEO'
    issue = 'https://www.imf.org/en/Publications/WEO/Issues/2026/10/13/world-economic-outlook-october-2026'
    older = 'https://www.imf.org/en/Publications/WEO/Issues/2026/04/14/world-economic-outlook-april-2026'
    file = 'https://www.imf.org/-/media/files/publications/weo/2026/october/english/text.pdf'
    written = 'https://www.imf.org/-/media/Files/Publications/WEO/2026/October/English/text.pdf?rev=4'   # as the page writes it
    between = r'^/en/publications/weo/issues/2026/10/\d{2}/[^/]+/?$'
    shown = {'files': {file: REPORT, written: REPORT}}
    # The page links to the file: that link is followed, as written; the address is not typed as well.
    result, window, _ = run_fetch(tmp_path, {'links': {issue: [[older, 'April'], [written, 'Full Report']]}, **shown}, url=file, via=issue)
    assert result['kind'] == 'download' and result['route'] == 'link' and result['url'] == file
    assert (tmp_path / 'downloads' / result['file']).read_bytes() == REPORT
    assert moves(window) == [('get', issue), ('follow', written)] and window.calls[-1] == ('quit',)
    # The series' page links to the issue, and the issue to the file: both links are followed.
    pages = {series: [[older, 'April 2026'], [issue + '#top', 'October 2026'], ['https://elsewhere.example/en/Publications/WEO/Issues/2026/10/13/x', 'Mirror']],
             issue: [['javascript:void(0)', 'Share'], [written, 'Full Report']]}
    result, window, _ = run_fetch(tmp_path, {'links': pages, **shown}, url=file, via=series, through=between)
    assert result['kind'] == 'download' and result['route'] == 'links'
    assert moves(window) == [('get', series), ('follow', issue), ('follow', written)]
    # No link to the issue there, or none to the file on the issue's page: the address is typed, once, in that window.
    result, window, _ = run_fetch(tmp_path, {'links': {series: [[older, 'April 2026']]}, **shown}, url=file, via=series, through=between)
    assert result['kind'] == 'download' and result['route'] == 'address' and moves(window) == [('get', series), ('get', file)]
    result, window, _ = run_fetch(tmp_path, {'links': {**pages, issue: [[older, 'April']]}, **shown}, url=file, via=series, through=between)
    assert result['kind'] == 'download' and result['route'] == 'address'
    assert moves(window) == [('get', series), ('follow', issue), ('get', file)]
    # Without a pattern for a page in between, only the first page's own link counts.
    result, window, _ = run_fetch(tmp_path, {'links': pages, **shown}, url=file, via=series)
    assert result['route'] == 'address' and moves(window) == [('get', series), ('get', file)]
    # The followed link brings nothing: said so, and the address is not asked for a second time.
    result, window, _ = run_fetch(tmp_path, {'links': {issue: [[written, 'Full Report']]}, 'silent': [written]}, url=file, via=issue)
    assert result['kind'] == 'timeout' and result['route'] == 'link' and 'Nothing arrived after the link' in result['title']
    assert moves(window) == [('get', issue), ('follow', written)]
    # A refusal after the link was followed is what the window reports; nothing more is tried.
    result, window, _ = run_fetch(tmp_path, {'links': {issue: [[written, 'Full Report']]}, 'status': 403, 'title': 'Access Denied',
                                             'html': '<html>Access Denied</html>'}, url=file, via=issue)
    assert result['kind'] == 'page' and result['status'] == 403 and result['route'] == 'link'
    assert moves(window) == [('get', issue), ('follow', written)]
    # Which link leads to an address: the same site and path (letter case aside); a query only where the address has none.
    find = worker.link_to
    assert find([[written, 'Full Report']], file) == written and find([[file + '#page=2', 'x']], file) == file
    assert find([['https://elsewhere.example/-/media/files/publications/weo/2026/october/english/text.pdf', 'x']], file) == ''
    assert find([['http://www.imf.org/-/media/files/publications/weo/2026/october/english/text.pdf', 'x']], file) == ''
    assert find([[file.replace('text.pdf', 'ch1.pdf'), 'x']], file) == '' and find('x', file) == '' and find([[5, 'x'], ['x']], file) == ''
    assert find([['https://example.org/get?id=6', 'x']], 'https://example.org/get?id=5') == ''
    assert find([['https://example.org/get?id=5', 'x']], 'https://example.org/get?id=5') == 'https://example.org/get?id=5'


def test_a_read_page_is_followed_by_its_full_report_in_the_same_window(tmp_path):
    """Real-machine case: the issue's page was read in the window, and the report it links to was never opened."""
    page = 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026'
    full = 'https://www.imf.org/-/media/files/publications/weo/2026/october/english/text.pdf'
    links = [[full, 'Full Report'], ['https://www.imf.org/-/media/files/publications/weo/2026/october/english/ch1.pdf', 'Chapter 1'],
             ['https://www.imf.org/-/media/files/publications/weo/2026/october/english/execsum.pdf', 'Executive Summary'],
             ['https://www.imf.org/en/publications', 'All publications'], ['https://elsewhere.example/text.pdf', 'Full Report (mirror)']]
    result, window, _ = run_fetch(tmp_path, {'links': links, 'files': {full: REPORT}}, url=page, follow=True)
    assert result['kind'] == 'page' and result['html'] == PAGE and result['url'] == page     # the page is still what came
    assert result['linked'] == {'kind': 'download', 'url': full, 'status': 200, 'file': 'shown.pdf', 'bytes': len(REPORT)}
    assert (tmp_path / 'downloads' / 'shown.pdf').read_bytes() == REPORT
    assert moves(window) == [('get', page), ('follow', full)] and window.calls[-1] == ('quit',)   # the link is followed, not typed
    # Which link: the one that says it is the full report, or is named so; the only one; never one of another site.
    pick = worker.main_pdf_link
    assert pick(links, page) == full
    assert pick([[full.replace('text.pdf', 'report.pdf'), 'Download']], page) == full.replace('text.pdf', 'report.pdf')
    assert pick(links[1:], page) == '' and pick([links[4]], page) == '' and pick([], page) == '' and pick('x', page) == ''
    assert pick([['javascript:void(0)', 'Full Report'], ['file:///C:/x.pdf', 'Full Report']], page) == ''
    # Not asked to follow, a check on the page, or a refusal: the window does nothing more.
    for options, job in (({'links': links, 'files': {full: REPORT}}, {}),
                         ({'links': links, 'title': 'Just a moment...'}, {'follow': True, 'check_words': ['just a moment']}),
                         ({'links': links, 'status': 403}, {'follow': True})):
        other, window, _ = run_fetch(tmp_path, options, url=page, **job)
        assert other['linked'] == {} and moves(window) == [('get', page)]
    # The followed link brings nothing: the page that was left is not taken for the report, and nothing is typed.
    (tmp_path / 'silent').mkdir()   # its own folder: nothing saved by the tries above lies in it
    other, window, _ = run_fetch(tmp_path / 'silent', {'links': links, 'silent': [full]}, url=page, follow=True)
    assert other['kind'] == 'page' and other['linked'] == {'kind': 'timeout', 'url': full, 'status': 0, 'file': '', 'bytes': 0}
    assert moves(window) == [('get', page), ('follow', full)]


def test_a_window_that_does_not_answer_for_a_moment_is_not_a_closed_window(tmp_path):
    """Real-machine case: "the window was closed before anything arrived" for an issue's page, right after a window had
    read the list of issues. Every error while asking the window how the page arrived was taken for a closed window."""
    # A page that is busy for a while and then answers: it is read.
    result, window, clock = run_fetch(tmp_path, {'busy_until': 8})
    assert result['kind'] == 'page' and result['html'] == PAGE and 8 <= clock.now < 12 and window.calls[-1] == ('quit',)
    # A page that never answers: the wait ends, and the last thing the window said is kept. It was not "closed".
    result, window, clock = run_fetch(tmp_path, {'busy_until': 10 ** 6}, wait_seconds=20)
    assert result['kind'] == 'timeout' and result['title'] == 'The window did not answer: TimeoutError: script timeout'
    assert 20 <= clock.now < 23
    # A window that is really gone says so, with what the browser reported.
    result, _, clock = run_fetch(tmp_path, {'closes': True})
    assert result['kind'] == 'closed' and result['title'] == 'The window was closed: RuntimeError: no such window' and clock.now < 2
    # Real-machine case: an issue's page with many heavy parts ("Timed out receiving message from renderer"). Its
    # document is taken without waiting for all of them; one that never answers is stopped, and what arrived is read.
    result, window, clock = run_fetch(tmp_path, {'ready': 'interactive'})
    assert result['kind'] == 'page' and result['html'] == PAGE and 10 <= clock.now < 13
    long_page = '<html><body>' + '<p>Outlook, October 2026</p>' * 40 + '<a href="/files/weo.pdf">Full report</a></body></html>'
    result, window, clock = run_fetch(tmp_path, {'busy_until': 10 ** 6, 'html': long_page}, wait_seconds=30)
    assert result['kind'] == 'page' and result['html'] == long_page and result['status'] == 0
    assert ('Page.stopLoading', {}) in window.calls and 'click' not in str(window.calls)
    assert worker.window_gone(RuntimeError('Message: invalid session id\n  (Session info: MicrosoftEdge=157)'))
    assert not worker.window_gone(RuntimeError('Message: javascript error: Execution context was destroyed'))
    assert worker.error_words(RuntimeError('Message: \n  tab crashed\n  (Session info: MicrosoftEdge=157)')) == 'RuntimeError: tab crashed'


def test_a_failed_browser_job_says_what_failed_and_keeps_its_records(tmp_path, monkeypatch):
    """Real-machine case: the report of a failed try was "(Session info: MicrosoftEdge=157.0.4341.60)", the last line
    of the error; the kind of error and its message were cut away and the private folder was deleted."""
    # The worker: the kind of error, the step, and the first words of the message, in one record.
    try:
        raise RuntimeError('Message: session not created: probably user data directory is already in use\n'
                           '  (Session info: MicrosoftEdge=157.0.4341.60)\nStacktrace:\n\tGetHandleVerifier [0x1]')
    except RuntimeError as exc:
        record = worker.failure_record(exc, 'start browser')
    assert record['type'] == 'RuntimeError' and record['step'] == 'start browser'
    assert record['summary'] == 'session not created: probably user data directory is already in use'
    assert 'Session info: MicrosoftEdge=157.0.4341.60' in record['message'] and 'RuntimeError' in record['traceback']
    # A window that stops answering when its page is asked for: the try still ends with an answer.
    result, window, _ = run_fetch(tmp_path, {'unreadable': True})
    assert result['kind'] == 'page' and result['html'] == '' and window.calls[-1] == ('quit',)
    # The application: one line for the history, and the records copied out before the private folder goes.
    private = tmp_path / 'awb-selenium-x'
    private.mkdir()
    (private / 'error.json').write_text(json.dumps(record), encoding='utf-8')
    (private / 'driver.log').write_text('[INFO] Starting Microsoft Edge WebDriver\n--proxy-server=http://user:secret@proxy.example:8080\n',
                                        encoding='utf-8')
    monkeypatch.setattr(selenium_runner.tempfile, 'gettempdir', lambda: str(tmp_path))
    stderr = ('Selenium RuntimeError at step "start browser": session not created\nMessage: session not created\n'
              '  (Session info: MicrosoftEdge=157.0.4341.60)')
    text = selenium_runner._failure(private, {'exit_code': 1, 'termination_reason': '', 'stderr': stderr})
    assert text.startswith('RuntimeError at step "start browser": session not created: probably user data directory is already in use')
    kept = Path(text.split('; records kept in ')[1])
    assert kept.parent == tmp_path / 'awb-browser-diagnostics'
    error = (kept / 'error.txt').read_text(encoding='utf-8')
    assert 'Session info: MicrosoftEdge=157.0.4341.60' in error and 'GetHandleVerifier' in error and 'exit code: 1' in error
    log = (kept / 'driver.log').read_text(encoding='utf-8')
    assert 'Starting Microsoft Edge WebDriver' in log and 'secret' not in log and 'http://proxy.example:8080' in log
    # Without the worker's record (it was stopped): the first line of its error output, and why it was stopped.
    (private / 'error.json').unlink()
    text = selenium_runner._failure(private, {'exit_code': -1, 'termination_reason': 'timeout', 'stderr': stderr})
    assert text.startswith('Selenium RuntimeError at step "start browser": session not created (stopped: timeout)')
    # Only the newest records are kept.
    for _ in range(12):
        selenium_runner._failure(private, {'exit_code': 1, 'termination_reason': '', 'stderr': 'x'})
    assert len(list((tmp_path / 'awb-browser-diagnostics').iterdir())) <= 10


def test_a_check_meant_for_a_person_is_reported_at_once_or_waited_through_when_a_person_agreed(tmp_path):
    """Real-machine case: the IEA's report page shows a Turnstile box even in a person's own browser."""
    for name in 'abcd':
        (tmp_path / name).mkdir()
    # The first try: the check is recognised and the window is closed; nothing is clicked.
    first, window, clock = run_fetch(tmp_path / 'a', dict(CHECK), check_words=WORDS)
    assert first['kind'] == 'page' and first['check'] is True and first['status'] == 403 and clock.now < 5
    assert window.calls[-1] == ('quit',)
    # A person agreed to pass it: the window stays open, and what follows the check is returned.
    passed, window, clock = run_fetch(tmp_path / 'b', {**CHECK, 'passes_after': 40}, check_words=WORDS, person_seconds=300)
    assert passed['kind'] == 'page' and passed['check'] is False and passed['status'] == 200 and passed['html'] == PAGE
    assert 40 <= clock.now <= 45 and window.calls[-1] == ('quit',)
    assert [call for call in window.calls if call[0] == 'get'] == [('get', fetch_job()['url'])]  # loaded once, never reloaded
    # Nobody passes it: the window closes when the time is over, still a check.
    waited, window, clock = run_fetch(tmp_path / 'c', dict(CHECK), check_words=WORDS, person_seconds=60)
    assert waited['kind'] == 'page' and waited['check'] is True and 60 <= clock.now <= 63 and window.calls[-1] == ('quit',)
    # The person closes the window instead.
    closed, _, _ = run_fetch(tmp_path / 'd', {**CHECK, 'closes': True}, check_words=WORDS, person_seconds=60)
    assert closed['kind'] == 'closed'
    for bad in ({'person_seconds': 5000}, {'check_words': 'captcha'}, {'check_words': ['x' * 200]}):
        with pytest.raises(ValueError):
            worker.run_fetch_job(fetch_job(**bad), tmp_path, driver_factory=lambda *_: Window(tmp_path))


def test_the_window_is_an_ordinary_one_and_nothing_disguises_the_browser(tmp_path):
    class Options:
        def __init__(self):
            self.arguments, self.experimental, self.binary_location = [], {}, ''

        def add_argument(self, value):
            self.arguments.append(value)

        def add_experimental_option(self, name, value):
            self.experimental[name] = value

    options = worker._fetch_options(Options(), fetch_job(), tmp_path)
    assert options.page_load_strategy == 'eager'  # the document, not every image and script
    text = ' '.join(options.arguments).lower()
    assert '--window-position=60,40' in text and f'--user-data-dir={tmp_path / "profile"}'.lower() in text
    for hidden in ('headless', 'user-agent', 'automationcontrolled', 'disable-blink-features', 'excludeswitches', '-2400'):
        assert hidden not in text and hidden not in json.dumps(options.experimental).lower()
    assert set(options.experimental) == {'prefs'}  # no "excludeSwitches", no "useAutomationExtension"
    prefs = options.experimental['prefs']
    assert prefs['download.default_directory'] == str(tmp_path / 'downloads') and prefs['plugins.always_open_pdf_externally'] is True
    assert prefs['download.prompt_for_download'] is False and prefs['credentials_enable_service'] is False


# --- the runner: why a window cannot be opened --------------------------------------------------------

def test_without_windows_or_without_a_browser_or_driver_the_reason_is_returned(tmp_path, monkeypatch):
    import threading
    harness = PathHarness([str(tmp_path)], [])
    arguments = ({}, {}, harness, 'https://www.imf.org/x.pdf', 60, '', 1500000, 1024 * 1024, threading.Event())
    if selenium_runner.os.name != 'nt':
        with pytest.raises(HarnessError, match='requires Windows'):
            selenium_runner._execute_fetch(*arguments)
    # On Windows the configured files are checked before anything is started.
    # Only this module is told it runs on Windows: changing os.name itself would change what every Path() is.
    class WindowsOs:
        name = 'nt'

        def __getattr__(self, attribute):
            return getattr(real_os, attribute)

    real_os = selenium_runner.os
    monkeypatch.setattr(selenium_runner, 'os', WindowsOs())
    started = []
    monkeypatch.setattr(selenium_runner, 'run_browser_job', lambda *args, **kwargs: started.append(args))
    for config, python_config in (({}, {}),                                                        # no python.exe
                                  ({'browser_executable': '', 'driver_executable': ''}, {'executable': str(tmp_path / 'python.exe')})):
        with pytest.raises(HarnessError):
            selenium_runner._execute_fetch(config, python_config, *arguments[2:])
    with pytest.raises(HarnessError, match='HTTP'):
        selenium_runner._execute_fetch({}, {}, harness, 'file:///C:/secret.pdf', 60, '', 1500000, 1024 * 1024, threading.Event())
    assert started == []


# --- web_fetch: when the window is opened, and what comes of it ---------------------------------------

def refusing(seen):
    async def handler(request):
        seen.append(request.path)
        if request.path == '/missing':
            return web.Response(status=404, text='not here')
        if request.path == '/open':
            return web.Response(text='<html><body>Public page</body></html>', content_type='text/html')
        return web.Response(status=403, text='<html>Access Denied</html>', content_type='text/html')
    return handler


def tools_with(tmp_path, answers):
    """WebTools whose browser opener answers from ``answers`` (url suffix -> result or exception) and counts its calls."""
    opened = []

    async def opener(url, max_download_bytes, person_seconds=0, check_words=(), via='', follow=False, through=''):
        assert follow is True  # a PDF library is attached: the window may go on to the page's full report
        opened.append((url, person_seconds) if person_seconds else (url, 'from', via, 'through', through) if through
                      else (url, 'from', via) if via else url)
        answer = next(value for key, value in answers.items() if url.endswith(key))
        if isinstance(answer, dict) and 'person' in answer:  # what the window shows once a person is there
            answer = answer['person'] if person_seconds else {key: value for key, value in answer.items() if key != 'person'}
        if isinstance(answer, Exception):
            raise answer
        assert 'just a moment' in check_words and 'access denied' not in check_words
        return {'kind': 'page', 'url': url, 'status': 200, 'content_type': 'text/html', 'title': '', 'html': '',
                'truncated': False, 'file': '', 'bytes': 0, 'check': False, 'data': None, **answer}

    tools = WebTools({'search': {'enabled': True, 'provider': 'duckduckgo'}})
    tools.use_pdf_library(PdfLibrary(tmp_path / 'pdf-cache'), 50 * 1024 * 1024)
    tools.use_browser_fetch(opener)
    return tools, opened


async def test_a_refused_pdf_and_page_come_from_one_try_each_in_the_window(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        tools, opened = tools_with(tmp_path, {
            '/text.pdf': {'kind': 'download', 'file': 'text.pdf', 'bytes': len(REPORT), 'data': REPORT},
            '/WEO': {'title': 'World Economic Outlook Reports', 'html': PAGE}})
        report = await tools.execute('web_fetch', {'url': base + '/files/text.pdf'})
        assert report['pages'] == 2 and report['pdf_id'] in tools.pdf_ids and report['fetched_with'] == 'browser window'
        assert 'allowed one try in a visible browser window' in report['fetched_note']
        page = await tools.execute('web_fetch', {'url': base + '/en/Publications/WEO'})
        assert 'Reports' in page['text'] and page['fetched_with'] == 'browser window'
        assert page['pdf_links'] == [{'url': base + '/files/weo.pdf', 'text': 'Full report'}]
        assert opened == [base + '/files/text.pdf', base + '/en/Publications/WEO']
        assert [(row['outcome'], row['detail']) for row in tools.browser_log] == [('success', 'PDF saved, 2 pages'), ('success', 'page read')]
        # What the site answers itself needs no window; a missing page is not a refusal.
        assert 'fetched_with' not in await tools.execute('web_fetch', {'url': base + '/open'})
        with pytest.raises(WebToolError, match=r'HTTP 404 \(not found\)$'):
            await tools.execute('web_fetch', {'url': base + '/missing'})
        assert len(opened) == 2


async def test_a_refused_question_about_a_file_goes_on_to_the_file_and_a_link_is_opened_from_its_page(tmp_path, monkeypatch):
    """Real-machine case: the issue page was read in the window; the worker then asked only for the size and date
    of the report it links to (headers_only), got HTTP 403, and took a two-page summary from elsewhere instead."""
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        saved = {'kind': 'download', 'file': 'shown.pdf', 'bytes': len(REPORT), 'data': REPORT}
        tools, opened = tools_with(tmp_path, {'/files/weo.pdf': saved, '/other.pdf': saved, '/issue': {'title': 'October issue', 'html': PAGE}})
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        assert page['pdf_links'] == [{'url': base + '/files/weo.pdf', 'text': 'Full report'}]
        assert 'does not count as a new window' in page['pdf_links_note']
        # The refused question is not a try: the file itself is fetched, from the page that links to it.
        report = await tools.execute('web_fetch', {'url': base + '/files/weo.pdf', 'headers_only': True})
        assert report['pages'] == 2 and report['fetched_with'] == 'browser window' and 'HTTP 403' in report['headers_only_note']
        assert opened == [base + '/issue', (base + '/files/weo.pdf', 'from', base + '/issue')]
        assert tools.browser_log[-1] == {'url': base + '/files/weo.pdf', 'outcome': 'success',
                                         'detail': 'PDF saved, 2 pages, after the page that leads to it was opened in the same window'}
        # The link's window is the continuation of the page's: four more windows may still be opened.
        for index in range(4):
            await tools.execute('web_fetch', {'url': base + f'/{index}/other.pdf'})
        with pytest.raises(WebToolError, match='opened 5 times'):
            await tools.execute('web_fetch', {'url': base + '/9/other.pdf'})
        # Each address still once: asked for again, what the window brought is given again and no window opens.
        count = len(opened)
        again = await tools.execute('web_fetch', {'url': base + '/files/weo.pdf'})
        assert again['pdf_id'] == report['pdf_id'] and 'not opened again' in again['fetched_note'] and len(opened) == count
    # Without the window, a refused question still leads to the file itself, and that answer is what is reported.
    seen.clear()
    async with http_server(refusing(seen)) as port:
        plain = WebTools({'search': {'enabled': True, 'provider': 'duckduckgo'}})
        result = await plain.execute('web_fetch', {'url': f'http://www.reports.example:{port}/open', 'headers_only': True})
        assert result['headers_only'] is True                       # answered: nothing else is fetched
        with pytest.raises(WebToolError, match=r'HTTP 403 \(access refused\)$'):
            await plain.execute('web_fetch', {'url': f'http://www.reports.example:{port}/files/text.pdf', 'headers_only': True})
        assert seen == ['/open', '/files/text.pdf', '/files/text.pdf']  # the question, then the file


async def test_what_a_window_read_is_given_again_and_the_report_it_opened_next_comes_with_it(tmp_path, monkeypatch):
    """Real-machine case: "browser try -> success (page read)", and the next web_fetch of that address answered
    "already tried ... Do not fetch this address again": the page never reached the agent that needed it."""
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        linked = {'kind': 'download', 'url': base + '/files/weo.pdf', 'status': 200, 'file': 'shown.pdf', 'bytes': len(LONG_REPORT)}
        tools, opened = tools_with(tmp_path, {'/issue': {'title': 'October issue', 'html': PAGE, 'linked': linked, 'linked_data': LONG_REPORT},
                                              '/other': {'title': 'April issue', 'html': PAGE,
                                                         'linked': {**linked, 'kind': 'page', 'status': 403, 'file': '', 'bytes': 0}}})
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        # The page, its links, and the report the same window opened next.
        assert 'Reports' in page['text'] and page['pdf_links'] == [{'url': base + '/files/weo.pdf', 'text': 'Full report'}]
        assert page['linked_pdf']['pages'] == 12 and page['linked_pdf']['pdf_id'] in tools.pdf_ids and 'pdf_read' in page['linked_pdf_note']
        assert 'This page links to its full report' in page['linked_pdf_note']
        assert tools.browser_log == [{'url': base + '/issue', 'outcome': 'success',
                                      'detail': 'page read; the report it links to was saved in the same window (12 pages)'}]
        # Asked for again, by this agent or another: the same snapshot, and no second window.
        again = await tools.execute('web_fetch', {'url': base + '/issue'})
        assert again['text'] == page['text'] and again['snapshot_id'] == page['snapshot_id'] and 'not opened again' in again['fetched_note']
        report = await tools.execute('web_fetch', {'url': base + '/files/weo.pdf'})
        assert report['pdf_id'] == page['linked_pdf']['pdf_id'] and report['fetched_with'] == 'browser window'
        assert opened == [base + '/issue']
        # The link was refused in the window: said with the page, and that address is not tried again.
        tools, opened = tools_with(tmp_path, {'/other': {'title': 'April issue', 'html': PAGE,
                                                         'linked': {**linked, 'kind': 'page', 'status': 403, 'file': '', 'bytes': 0}}})
        page = await tools.execute('web_fetch', {'url': base + '/other'})
        assert 'linked_pdf' not in page and 'did not get the file (HTTP 403)' in page['linked_pdf_note']
        with pytest.raises(WebToolError, match='already tried this address once'):
            await tools.execute('web_fetch', {'url': base + '/files/weo.pdf'})
        # A report of another site is not taken in without being asked for.
        tools, opened = tools_with(tmp_path, {'/issue': {'title': 'October issue', 'html': PAGE, 'linked_data': REPORT,
                                                         'linked': {**linked, 'url': 'http://elsewhere.example/weo.pdf'}}})
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        assert 'linked_pdf' not in page and 'linked_pdf_note' not in page and not tools.pdf_ids


def test_the_dated_entries_of_a_list_page_come_with_their_addresses():
    """Real-machine case: the list of issues was read and the newest issue named, and its page was never opened: the
    page's text does not say where its entries lead."""
    from workbench.webtools import _TextHTML
    parser = _TextHTML()
    parser.feed('<a href="/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026">World Economic Outlook, October 2026</a>'
                '<a href="/en/publications/weo/issues/2026/04/14/world-economic-outlook-april-2026">World Economic Outlook, April 2026</a>'
                '<a href="/en/publications/weo">World Economic Outlook</a><a href="/en/about">About (since 1944, in short)</a>'
                '<a href="https://elsewhere.example/2026">Mirror 2026</a><a href="/files/2026/text.pdf">Full Report 2026</a>')
    parser.close()
    base = 'https://www.imf.org/en/publications/weo'
    assert parser.dated_links(base) == [
        {'url': 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026', 'text': 'World Economic Outlook, October 2026'},
        {'url': 'https://www.imf.org/en/publications/weo/issues/2026/04/14/world-economic-outlook-april-2026', 'text': 'World Economic Outlook, April 2026'},
        {'url': 'https://www.imf.org/en/about', 'text': 'About (since 1944, in short)'}]
    assert [row['url'] for row in parser.pdf_links(base)[0]] == ['https://www.imf.org/files/2026/text.pdf']


def test_links_that_lead_to_a_pdf_are_found_in_the_forms_sites_use():
    from workbench.webtools import _TextHTML
    parser = _TextHTML()
    parser.feed('<a href="/-/media/files/weo/2026/october/english/text.pdf">Full Report</a>'
                '<a href="/-/media/Files/WEO/2026/October/English/text.ashx">Full Report PDF</a>'
                '<a href="#" data-href="/files/annex.pdf">Statistical annex</a>'
                '<a href="javascript:void(0)" data-url="chapters/ch1.pdf?download=1">Chapter 1</a>'
                '<a href="/doc" type="application/pdf">Summary</a>'
                '<a href="/en/publications">All publications</a><a href="mailto:x@example.org">PDF by mail</a>')
    parser.close()
    rows, left_out = parser.pdf_links('https://www.imf.org/en/publications/weo/issues/2026/10/13/outlook')
    assert left_out == 0 and [row['url'] for row in rows] == [
        'https://www.imf.org/-/media/files/weo/2026/october/english/text.pdf',
        'https://www.imf.org/-/media/Files/WEO/2026/October/English/text.ashx',
        'https://www.imf.org/files/annex.pdf',
        'https://www.imf.org/en/publications/weo/issues/2026/10/13/chapters/ch1.pdf?download=1',
        'https://www.imf.org/doc']


async def test_a_report_asked_for_on_its_own_is_come_to_from_the_page_of_its_series(tmp_path, monkeypatch):
    """Real-machine case: the same report address, opened on its own in a window, was given on one try and refused
    (HTTP 403) on another. The window starts where a reader of the site starts and follows the links; the file is
    still asked for once, in one window, and a refusal stays final."""
    from workbench import webtools
    file = 'https://www.imf.org/-/media/Files/Publications/WEO/2026/October/English/text.pdf'
    assert webtools.entry_page(file) == ('https://www.imf.org/en/Publications/WEO', r'^/en/publications/weo/issues/2026/10/\d{2}/[^/]+/?$')
    assert webtools.entry_page(webtools.report_address('https://www.imf.org/en/publications/weo/issues/2026/04/14/x'))[1].startswith(
        '^/en/publications/weo/issues/2026/04/')
    import re
    assert re.compile(webtools.entry_page(file)[1], re.I).search('/en/Publications/WEO/Issues/2026/10/13/world-economic-outlook-october-2026')
    for other in (file.replace('www.imf.org', 'example.org'), file.replace('October', 'Smarch'), file.replace('text.pdf', 'ch1.pdf'),
                  file + '?x=1', 'https://www.imf.org/en/Publications/WEO', 'not a url'):
        assert webtools.entry_page(other) == ('', '')
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        # In the test the series' page and the pattern of the issue's page are those of the test site.
        monkeypatch.setattr(webtools, 'entry_page', lambda url: (base + '/series', r'^/issues/') if url.endswith('/text.pdf') else ('', ''))
        saved = {'kind': 'download', 'file': 'shown.pdf', 'bytes': len(REPORT), 'data': REPORT}
        for route, words in (('links', "PDF saved, 2 pages, by the links from the series' page through the issue's page"),
                             ('link', 'PDF saved, 2 pages, by the link on the page that leads to it'),
                             ('address', 'PDF saved, 2 pages, after the page that leads to it was opened in the same window')):
            tools, opened = tools_with(tmp_path, {'/text.pdf': {**saved, 'route': route}, '/other.pdf': saved})
            report = await tools.execute('web_fetch', {'url': base + '/files/text.pdf'})
            assert report['pages'] == 2 and report['fetched_with'] == 'browser window'
            assert opened == [(base + '/files/text.pdf', 'from', base + '/series', 'through', r'^/issues/')]
            assert tools.browser_log == [{'url': base + '/files/text.pdf', 'outcome': 'success', 'detail': words}]
            # It is a window like any other: four more may be opened, and the address is not opened again.
            for index in range(4):
                await tools.execute('web_fetch', {'url': base + f'/{index}/other.pdf'})
            with pytest.raises(WebToolError, match='opened 5 times'):
                await tools.execute('web_fetch', {'url': base + '/9/other.pdf'})
            assert 'not opened again' in (await tools.execute('web_fetch', {'url': base + '/files/text.pdf'}))['fetched_note'] and len(opened) == 5
        # Refused that way as well: final, said with the way that was taken, and never a second request.
        tools, opened = tools_with(tmp_path, {'/text.pdf': {'status': 403, 'title': 'Access Denied', 'route': 'links'}})
        with pytest.raises(WebToolError) as caught:
            await tools.execute('web_fetch', {'url': base + '/files/text.pdf'})
        assert "refused (HTTP 403), by the links from the series' page through the issue's page" in str(caught.value)
        with pytest.raises(WebToolError, match='already tried this address once in this work'):
            await tools.execute('web_fetch', {'url': base + '/files/text.pdf'})
        assert len(opened) == 1 and tools.browser_log[0]['outcome'] == 'refused'
        # A page that a window read and that links to the file comes first: the file is opened from that page.
        tools, opened = tools_with(tmp_path, {'/text.pdf': {**saved, 'route': 'link'},
                                              '/issue': {'title': 'October issue', 'html': PAGE.replace('/files/weo.pdf', '/files/text.pdf')}})
        await tools.execute('web_fetch', {'url': base + '/issue'})
        await tools.execute('web_fetch', {'url': base + '/files/text.pdf'})
        assert opened == [base + '/issue', (base + '/files/text.pdf', 'from', base + '/issue')]


async def test_a_refusal_or_a_check_in_the_window_is_final_and_the_human_is_asked(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.closed.example:{port}'
        tools, opened = tools_with(tmp_path, {'/denied.pdf': {'status': 403, 'title': 'Access Denied', 'html': '<html>Access Denied</html>'},
                                              '/other.pdf': {'kind': 'download', 'data': REPORT}})
        with pytest.raises(WebToolError) as caught:
            await tools.execute('web_fetch', {'url': base + '/denied.pdf'})
        text = str(caught.value)
        assert 'HTTP 403 (access refused)' in text and 'A browser window tried once and was also turned away: refused (HTTP 403)' in text
        assert 'does not solve checks or disguise the browser' in text and 'Ask the human with ask_user' in text
        # The same address again: no window.
        with pytest.raises(WebToolError, match='already tried this address once in this work'):
            await tools.execute('web_fetch', {'url': base + '/denied.pdf'})
        assert opened == [base + '/denied.pdf'] and tools.browser_log[0]['outcome'] == 'refused'
        # Real-machine case: an older issue's file was refused, and the current issue's file was then never tried.
        # A refusal is that address's; another address of the site is its own try.
        assert (await tools.execute('web_fetch', {'url': base + '/other.pdf'}))['pages'] == 2
        assert opened == [base + '/denied.pdf', base + '/other.pdf']
        # A check meant for a person arrives with status 200: it is recognised and not waited on.
        check = f'http://www.check.example:{port}'
        tmp_path = tmp_path / 'second'
        tools, opened = tools_with(tmp_path, {'/doc.pdf': {'title': 'Just a moment...', 'html': '<html>Verify you are human</html>'},
                                              '/gone.pdf': {'kind': 'closed'},
                                              '/slow.pdf': {'kind': 'timeout', 'title': 'The window did not answer: TimeoutException: script timeout',
                                                            'records': 'C:\\Temp\\awb-browser-diagnostics\\20261117-2'},
                                              '/big.pdf': {'kind': 'too_large', 'bytes': 80 * 1024 * 1024},
                                              '/shown.pdf': {'content_type': 'application/pdf', 'html': '<html><embed></html>'}})
        with pytest.raises(BrowserCheck, match='the site showed a check meant for a person') as caught:
            await tools.execute('web_fetch', {'url': check + '/doc.pdf'})
        assert caught.value.url == check + '/doc.pdf' and 'does not solve it' in str(caught.value)
        other = f'http://files.example:{port}'
        for path, problem in (('/gone.pdf', r'the window was closed before anything arrived\. Another address of this site can still be tried'),
                              ('/slow.pdf', r'nothing arrived in time \(The window did not answer: TimeoutException: script timeout\)'),
                              ('/big.pdf', r'larger than the limit in the settings \(80\.0 MB; limit 50\.0 MB\)'),
                              ('/shown.pdf', r'showed the PDF but did not save it \(the PDF was shown in the window but not saved\)')):
            with pytest.raises(WebToolError, match=problem):
                await tools.execute('web_fetch', {'url': other + path})
        assert len(opened) == 5 and not (tmp_path / 'pdf-cache').exists()
        # The most one piece of work may open.
        with pytest.raises(WebToolError, match='opened 5 times in this work'):
            await tools.execute('web_fetch', {'url': other + '/sixth.pdf'})
        assert len(opened) == 5
        # A saved file that is not a PDF is not kept.
        tools, opened = tools_with(tmp_path, {'/zip.pdf': {'kind': 'download', 'data': b'PK\x03\x04'}})
        with pytest.raises(WebToolError, match='is not a PDF; nothing was kept'):
            await tools.execute('web_fetch', {'url': other + '/zip.pdf'})
        assert not (tmp_path / 'pdf-cache').exists()


async def test_one_try_in_which_the_browser_did_not_run_does_not_end_the_tries(tmp_path, monkeypatch):
    """Real-machine case: the browser failed once, after it had updated itself, and the whole piece of work was then
    left without a window: the report was written from a two-page summary."""
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        failed = ValueError('The browser could not be started or did not finish: SessionNotCreatedException at step '
                            '"start browser": session not created; records kept in C:\\Temp\\awb-browser-diagnostics\\20261117-1')
        answers = {'/first.pdf': failed, '/second.pdf': {'kind': 'download', 'data': REPORT}}
        tools, opened = tools_with(tmp_path, answers)
        with pytest.raises(WebToolError) as caught:
            await tools.execute('web_fetch', {'url': base + '/first.pdf'})
        text = str(caught.value)
        assert 'the browser did not run: The browser could not be started or did not finish: SessionNotCreatedException' in text
        assert 'another address may still be tried in a window' in text and 'records kept in' not in text   # the path is for the human
        assert 'records kept in C:' in tools.browser_log[0]['detail'] and tools.browser_log[0]['outcome'] == 'failed'
        # Another address is still tried; and the first one, which was never loaded, may be tried again.
        assert (await tools.execute('web_fetch', {'url': base + '/second.pdf'}))['pages'] == 2
        answers['/first.pdf'] = {'kind': 'download', 'data': REPORT}
        assert (await tools.execute('web_fetch', {'url': base + '/first.pdf'}))['pages'] == 2
        assert opened == [base + '/first.pdf', base + '/second.pdf', base + '/first.pdf']
        # A window whose content could not be read is a failed try of that address, not an empty page.
        tools, opened = tools_with(tmp_path, {'/hung': {'title': 'The page could not be read from the window (TimeoutException)'}})
        with pytest.raises(WebToolError, match=r'its content could not be read \(The page could not be read from the window'):
            await tools.execute('web_fetch', {'url': base + '/hung'})
        assert tools.browser_log[-1]['outcome'] == 'failed'
        # Twice in one piece of work: the window is not tried again.
        tools, opened = tools_with(tmp_path, {'.pdf': failed})
        for name in ('/a.pdf', '/b.pdf'):
            with pytest.raises(WebToolError, match='the browser did not run'):
                await tools.execute('web_fetch', {'url': base + name})
        with pytest.raises(WebToolError, match='A browser window cannot be opened here'):
            await tools.execute('web_fetch', {'url': base + '/c.pdf'})
        assert opened == [base + '/a.pdf', base + '/b.pdf']


async def test_when_the_page_of_an_issue_fails_its_report_is_asked_for_at_its_own_address(tmp_path, monkeypatch):
    """Real-machine case: the newest issue's page could not be read three runs in a row ("closed", "nothing arrived",
    a renderer that did not answer), and the report itself was never asked for."""
    from workbench import webtools
    issue = 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026'
    assert webtools.report_address(issue) == 'https://www.imf.org/-/media/files/publications/weo/2026/october/english/text.pdf'
    assert webtools.report_address(issue.replace('/10/13/', '/04/14/')).endswith('/weo/2026/april/english/text.pdf')
    for other in ('https://www.imf.org/en/publications/weo', 'https://www.imf.org/en/publications/weo/issues/2026/13/01/x',
                  'https://www.iea.org/reports/world-energy-outlook-2025', 'https://example.org/en/publications/weo/issues/2026/10/13/x', 'not a url'):
        assert webtools.report_address(other) == ''
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        # In the test the report's address follows from the issue's page on the test site.
        monkeypatch.setattr(webtools, 'report_address', lambda url: base + '/files/text.pdf' if '/issues/' in url else '')
        saved = {'kind': 'download', 'file': 'shown.pdf', 'bytes': len(REPORT), 'data': REPORT}
        for failure in ({'kind': 'timeout', 'title': 'The window did not answer: TimeoutException: timeout'}, {'kind': 'closed'},
                        {'status': 403, 'title': 'Access Denied'}, {'title': 'The page could not be read from the window (TimeoutException)'}):
            tools, opened = tools_with(tmp_path, {'/issues/october': failure, '/files/text.pdf': saved})
            report = await tools.execute('web_fetch', {'url': base + '/issues/october'})
            # What comes back is the report, and it says how it was come by.
            assert report['pages'] == 2 and report['pdf_id'] in tools.pdf_ids and report['instead_of'] == base + '/issues/october'
            assert "asked for the issue's full report at its own address instead" in report['instead_note']
            assert opened == [base + '/issues/october', base + '/files/text.pdf']
            assert [row['outcome'] for row in tools.browser_log] == ['refused' if failure.get('status') else 'failed', 'success']
        # The report fails as well: one error tells of both, and neither address is tried again.
        tools, opened = tools_with(tmp_path, {'/issues/october': {'kind': 'closed'}, '/files/text.pdf': {'status': 403, 'title': 'Access Denied'}})
        with pytest.raises(WebToolError) as caught:
            await tools.execute('web_fetch', {'url': base + '/issues/october'})
        text = str(caught.value)
        assert 'the window was closed before anything arrived' in text and f"The report's own address ({base}/files/text.pdf) was tried as well" in text
        assert 'also turned away: refused (HTTP 403)' in text and len(opened) == 2
        # A page that is read without bringing its report says where the report is.
        tools, opened = tools_with(tmp_path, {'/issues/october': {'title': 'October issue', 'html': '<html><body>Outlook</body></html>'}})
        page = await tools.execute('web_fetch', {'url': base + '/issues/october'})
        assert page['report_address'] == base + '/files/text.pdf' and 'Fetch this address with web_fetch next' in page['report_address_note']
        # Any other page that fails stays a failure.
        tools, opened = tools_with(tmp_path, {'/other': {'kind': 'closed'}})
        with pytest.raises(WebToolError, match='the window was closed before anything arrived'):
            await tools.execute('web_fetch', {'url': base + '/other'})
        assert opened == [base + '/other']


async def test_a_window_that_cannot_be_opened_says_why_once_and_is_not_tried_again(tmp_path, monkeypatch):
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        tools, opened = tools_with(tmp_path, {'.pdf': ValueError('Select existing browser and driver .exe files')})
        with pytest.raises(WebToolError) as caught:
            await tools.execute('web_fetch', {'url': base + '/a.pdf'})
        assert 'could not be opened: Select existing browser and driver .exe files' in str(caught.value)
        with pytest.raises(WebToolError, match=r'cannot be opened here \(Select existing browser and driver'):
            await tools.execute('web_fetch', {'url': base + '/b.pdf'})
        assert opened == [base + '/a.pdf'] and tools.browser_log[0]['outcome'] == 'failed'
        # Without the human's choice nothing is opened: the refusal is the answer.
        plain = WebTools({'search': {'enabled': True, 'provider': 'duckduckgo'}})
        with pytest.raises(WebToolError, match=r'HTTP 403 \(access refused\)$'):
            await plain.execute('web_fetch', {'url': base + '/a.pdf'})
        assert plain.browser_log == []


# --- the engine: chosen per installation and per piece of work, off unless chosen ----------------------

async def test_the_window_is_off_unless_the_human_chose_it_for_the_setting_or_the_work(tmp_path, monkeypatch):
    import workbench.engine as engine_module
    started = []

    async def execute_fetch(*args, **kwargs):
        started.append(args[3])
        return {'kind': 'download', 'url': args[3], 'status': 0, 'content_type': '', 'title': '', 'html': '',
                'truncated': False, 'file': 'text.pdf', 'bytes': len(REPORT), 'check': False, 'data': REPORT}

    monkeypatch.setattr(engine_module, 'execute_fetch', execute_fetch)
    seen = []
    pin(monkeypatch)
    assert DEFAULT['search']['browser_fetch'] is False
    engine, work = configured(tmp_path, None)
    engine.settings.value['search']['enabled'] = True
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            url = f'http://www.imf.example:{port}/files/text.pdf'
            # Off (the default): the refusal is reported and no browser is started.
            run, pm = await start(engine, max_workers=0)
            assert run['browser_fetch'] is False and 'one try in a visible browser window' not in engine._policy(run, pm)
            with pytest.raises(ValueError, match=r'HTTP 403 \(access refused\)$'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': url})
            assert started == [] and not [row for row in engine.events if row['kind'] == 'browser_fetch']
            # Chosen for one piece of work on the start screen, with the setting still off.
            run, pm = await start(engine, max_workers=0, browser_fetch=True)
            assert run['browser_fetch'] is True and 'the human allowed one try in a visible browser window' in engine._policy(run, pm)
            result = await engine.execute_tool(run, pm, 'web_fetch', {'url': url})
            assert result['pages'] == 2 and result['fetched_with'] == 'browser window' and started == [url]
            events = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch' and row['run_id'] == run['id']]
            assert len(events) == 1 and 'ブラウザで試行 → 成功（PDF saved, 2 pages）' in events[0] and 'text.pdf' in events[0]
            assert any('ブラウザで試行 → 成功' in row['text'] for row in pm.logs if row['kind'] == 'notice')
            saved = engine.history.load(run['id']) if hasattr(engine.history, 'load') else None
            # The setting on, and one piece of work turned off at start.
            engine.settings.value['search']['browser_fetch'] = True
            run, pm = await start(engine, max_workers=0, browser_fetch=False)
            assert run['browser_fetch'] is False
            with pytest.raises(ValueError, match=r'HTTP 403'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': url})
            run, pm = await start(engine, max_workers=0)
            assert run['browser_fetch'] is True and len(started) == 1
            with pytest.raises(AdmissionError):
                await start(engine, max_workers=0, browser_fetch='yes')
    finally:
        await engine.close()


async def test_a_refusal_in_the_window_is_recorded_for_the_human(tmp_path, monkeypatch):
    import workbench.engine as engine_module

    async def execute_fetch(*args, **kwargs):
        raise HarnessError('Select existing browser and driver .exe files')

    monkeypatch.setattr(engine_module, 'execute_fetch', execute_fetch)
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search'].update(enabled=True, browser_fetch=True)
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            run, pm = await start(engine, max_workers=0)
            with pytest.raises(ValueError, match='could not be opened: Select existing browser and driver'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': f'http://www.imf.example:{port}/files/text.pdf'})
            events = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch']
            assert len(events) == 1 and 'ブラウザで試行 → 失敗（the browser could not be opened' in events[0]
    finally:
        await engine.close()


@pytest.mark.approvals
async def test_the_human_is_asked_to_pass_a_check_and_the_work_goes_on_with_what_the_window_then_shows(tmp_path, monkeypatch):
    import asyncio
    import workbench.engine as engine_module
    windows = []

    async def execute_fetch(*args, **kwargs):
        windows.append(kwargs.get('person_seconds', 0))
        base = {'kind': 'page', 'url': args[3], 'status': 403, 'content_type': 'text/html', 'title': 'Just a moment...',
                'html': '<html>Verify you are human</html>', 'truncated': False, 'file': '', 'bytes': 0, 'check': True, 'data': None}
        if kwargs.get('person_seconds'):
            assert kwargs['person_seconds'] == 300 and 'captcha' in kwargs['check_words']
            return {**base, 'status': 200, 'title': 'World Energy Outlook 2025', 'check': False,
                    'html': '<html><body><h1>World Energy Outlook 2025</h1><a href="https://iea.blob.core.windows.net/assets/1438d3a5/WorldEnergyOutlook2025.pdf">Download</a></body></html>'}
        return base

    monkeypatch.setattr(engine_module, 'execute_fetch', execute_fetch)
    seen = []
    pin(monkeypatch)
    engine, work = configured(tmp_path, None)
    engine.settings.value['search'].update(enabled=True, browser_fetch=True)
    engine.kick = lambda agent: None
    try:
        async with http_server(refusing(seen)) as port:
            run, pm = await start(engine, max_workers=0)
            url = f'http://www.iea.example:{port}/reports/world-energy-outlook-2025'
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': url}))
            for _ in range(200):
                await asyncio.sleep(.01)
                if pm.approval:
                    break
            assert pm.approval['tool'] == 'fetch_human_check' and windows == [0]   # the first window is closed; the human is asked
            assert '人による確認' in pm.approval['summary'] and 'アプリは自動では解きません' in pm.approval['summary'] and url in pm.approval['summary']
            assert pm.approval['expires_at'] > 0
            engine.resolve_approval(pm.id, {'approval_id': pm.approval['id'], 'decision': 'approve'})
            result = await call
            assert windows == [0, 300] and 'World Energy Outlook 2025' in result['text'] and result['fetched_with'] == 'browser window'
            assert result['pdf_links'][0]['url'] == 'https://iea.blob.core.windows.net/assets/1438d3a5/WorldEnergyOutlook2025.pdf'
            events = [row['text'] for row in engine.events if row['kind'] == 'browser_fetch']
            assert len(events) == 1 and 'ブラウザで試行 → 成功（page read after a person passed the check）' in events[0]
            # Declined: said once, the site is left alone, and the human is not asked again in this work.
            other = f'http://www.iea.example:{port}/reports/other'
            call = asyncio.create_task(engine.execute_tool(run, pm, 'web_fetch', {'url': other}))
            for _ in range(200):
                await asyncio.sleep(.01)
                if pm.approval:
                    break
            engine.resolve_approval(pm.id, {'approval_id': pm.approval['id'], 'decision': 'reject'})
            with pytest.raises(ValueError, match='確認は行われませんでした'):
                await call
            assert windows == [0, 300, 0] and run['_fetch_check_declined'] is True
            with pytest.raises(ValueError, match='asked for a check by a person earlier in this work, and it was not passed'):
                await engine.execute_tool(run, pm, 'web_fetch', {'url': f'http://www.iea.example:{port}/reports/third'})
            assert windows == [0, 300, 0]
            assert any('ブラウザで試行 → 拒否' in row['text'] for row in engine.events if row['kind'] == 'browser_fetch')
    finally:
        await engine.close()


def test_the_setting_is_off_by_default_and_must_be_true_or_false():
    raw = json.loads(json.dumps(DEFAULT))
    del raw['search']['browser_fetch']  # settings saved before this version
    assert validate_settings(raw, check_paths=False)['search']['browser_fetch'] is False
    raw['search']['browser_fetch'] = True
    assert validate_settings(raw, check_paths=False)['search']['browser_fetch'] is True
    raw['search']['browser_fetch'] = 'on'
    with pytest.raises(ValueError):
        validate_settings(raw, check_paths=False)
    page = (Path(__file__).resolve().parents[1] / 'static' / 'index.html').read_text(encoding='utf-8')
    assert 'id="browserFetchAllow" type="checkbox"' in page and 'この作業でブラウザ操作を許可' in page
    assert 'id="browserFetchAllow" type="checkbox" checked' not in page


def test_old_folders_that_a_run_had_to_leave_behind_are_removed_later(tmp_path, monkeypatch):
    """Real-machine case: after "Browser process history is incomplete" a whole browser profile stayed in
    the temporary folder (awb-selenium-...), and nothing ever removed it."""
    import os
    import time
    monkeypatch.setattr(selenium_runner.tempfile, 'gettempdir', lambda: str(tmp_path))
    old, fresh, other, plain = tmp_path / 'awb-selenium-old', tmp_path / 'awb-selenium-fresh', tmp_path / 'someone-elses', tmp_path / 'awb-selenium-file'
    for folder in (old, fresh, other):
        (folder / 'profile' / 'Default').mkdir(parents=True)
        (folder / 'profile' / 'Default' / 'Cookies').write_bytes(b'x')
    plain.write_bytes(b'not a folder')
    long_ago = time.time() - 7 * 3600
    for path in (old, other, plain):
        os.utime(path, (long_ago, long_ago))
    assert selenium_runner._sweep_retained() == 1
    assert not old.exists() and fresh.exists() and other.exists() and plain.exists()
    assert selenium_runner._sweep_retained() == 0


def test_of_several_language_versions_the_one_in_the_pages_own_language_is_the_report(tmp_path):
    """Real-machine case: the page of an issue listed ".../october/thai/text.pdf" before ".../october/english/text.pdf";
    the Thai summary (five pages) was saved as "the report", and the work was written from two pages of content."""
    page = 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026'
    base = 'https://www.imf.org/-/media/files/publications/weo/2026/october/'
    thai, french, english = base + 'thai/text.pdf', base + 'french/text.pdf', base + 'english/text.pdf'
    pick, language = worker.main_pdf_link, worker.address_language
    assert pick([[thai, 'Thai'], [french, 'French'], [english, 'English']], page) == english
    assert pick([[thai, 'Full Report'], [english, 'English']], page) == english            # also against the words of the link
    assert pick([[thai, 'Thai'], [base + 'text.pdf', 'Report']], page) == base + 'text.pdf'   # no language named: the page's own
    assert pick([[thai, 'Thai'], [french, 'French']], page) == thai                         # only translations: the first, as before
    # A page that is itself in another language takes that language's file.
    japanese_page = 'https://www.imf.org/ja/publications/weo/issues/2026/10/13/outlook'
    assert pick([[english, 'English'], [base + 'japanese/text.pdf', '日本語'], [base + 'ja/text.pdf', '日本語']], japanese_page) == english
    assert pick([[thai, 'Thai'], [base + 'ja/text.pdf', '全文']], japanese_page) == base + 'ja/text.pdf'
    assert language(thai) == 'thai' and language(english) == '' and language(japanese_page) == 'ja'
    assert language('https://example.org/thailand/report.pdf') == '' and language('https://example.org/ES/x.pdf') == 'es'
    # In the window: the English file is the one that is followed.
    result, window, _ = run_fetch(tmp_path, {'links': [[thai, 'Thai'], [english, 'English']], 'files': {thai: REPORT, english: REPORT}},
                                  url=page, follow=True)
    assert result['linked']['url'] == english and moves(window) == [('get', page), ('follow', english)]


async def test_a_file_too_short_to_be_the_report_is_said_to_be_in_doubt(tmp_path, monkeypatch):
    from workbench import webtools
    seen = []
    pin(monkeypatch)
    async with http_server(refusing(seen)) as port:
        base = f'http://www.reports.example:{port}'
        short = {'kind': 'download', 'url': base + '/files/thai/weo.pdf', 'status': 200, 'file': 'shown.pdf', 'bytes': len(REPORT)}
        monkeypatch.setattr(webtools, 'report_address', lambda url: base + '/files/english/text.pdf' if '/issue' in url else '')
        tools, opened = tools_with(tmp_path, {'/issue': {'title': 'October issue', 'html': PAGE, 'linked': short, 'linked_data': REPORT}})
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        # It is kept and can be read, but it is not called the full report, and the report's own address is named.
        assert page['linked_pdf']['pages'] == 2 and page['linked_pdf']['pdf_id'] in tools.pdf_ids
        assert 'It has only 2 pages: it may be a summary or a translation and not the full report' in page['linked_pdf_note']
        assert page['report_address'] == base + '/files/english/text.pdf' and 'Fetch it with web_fetch next' in page['report_address_note']
        assert tools.browser_log == [{'url': base + '/issue', 'outcome': 'success', 'detail':
                                      'page read; the file it links to was saved in the same window (2 pages: perhaps a summary or a '
                                      'translation, not the full report)'}]
        # The short file is at the report's own address: no other address is named.
        same = {**short, 'url': base + '/files/english/text.pdf'}
        tools, opened = tools_with(tmp_path, {'/issue': {'title': 'October issue', 'html': PAGE, 'linked': same, 'linked_data': REPORT}})
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        assert 'It has only 2 pages' in page['linked_pdf_note'] and 'report_address' not in page
        # The link was refused in the window, and the human agreed to hand files over: the agent is told to fetch it next.
        refused = {**short, 'kind': 'page', 'status': 403, 'file': '', 'bytes': 0}
        tools, opened = tools_with(tmp_path, {'/issue': {'title': 'October issue', 'html': PAGE, 'linked': refused}})
        tools.use_human_fetch()
        page = await tools.execute('web_fetch', {'url': base + '/issue'})
        assert 'Fetch it with web_fetch next' in page['linked_pdf_note'] and 'will be asked' in page['linked_pdf_note']
        with pytest.raises(WebToolError, match='already tried this address once'):
            await tools.execute('web_fetch', {'url': base + '/files/thai/weo.pdf'})
        assert tools.human_fetch_pending() == base + '/files/thai/weo.pdf'      # the human is the next to be asked
