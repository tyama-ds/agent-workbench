"""Opt-in, ordinary-user Selenium with fixed operations and scoped publication.

The Job bounds lifetime/resources; it is NOT LPAC or a folder/network sandbox.
Only screenshots published by this module are protected by PathHarness.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import threading
import time

from .harness import HarnessError, PathHarness, _inspect, _integer, _string
from .python_runner import _runtime_path
from .selenium_worker import _validate_elements, validate_actions, validate_proxy, validate_url
from .windows_sandbox import SandboxError, _prune_private_links
from .windows_browser_job import run_browser_job

_RUN_LOCK = threading.Lock()
_MAX_SCREENSHOT = 16 * 1024 * 1024
_PNG = b'\x89PNG\r\n\x1a\n'


class _Workspace:
    """No finalizer may delete storage while native descendants might survive."""
    def __enter__(self):
        self.path = Path(tempfile.mkdtemp(prefix='awb-selenium-')).resolve(strict=True)
        self.identity = self.path.stat()
        self.preserve = False
        return self

    def __exit__(self, *args):
        if self.preserve:
            return
        try:
            info = _inspect(self.path, directory=True)
            if (not self.path.is_absolute() or not self.path.name.startswith('awb-selenium-')
                    or self.path.resolve(strict=True) != self.path
                    or (info.st_dev, info.st_ino) != (self.identity.st_dev, self.identity.st_ino)):
                raise HarnessError('Private Selenium root changed')
            _prune_private_links(self.path)
            shutil.rmtree(self.path)
        except (OSError, SandboxError, HarnessError) as exc:
            raise HarnessError(f'Private Selenium cleanup failed; storage retained at {self.path}') from exc


_RETAINED_SECONDS = 6 * 3600
_DIAGNOSTICS, _DIAGNOSTICS_KEPT = 'awb-browser-diagnostics', 10
_CREDENTIALS = re.compile(r'(://)[^/@\s:]+:[^/@\s]+@')


def _failure(workspace, result):
    """Why a browser job failed, in one line, and where its records are kept.

    Real-machine case: the report was "(Session info: MicrosoftEdge=157…)": the last line of the error, with
    the kind of error and its message cut away, and nothing left to look at. The worker's own record, its
    error output and the driver's log are copied out of the private folder (which is deleted) into a folder
    of their own under the temporary directory; the ten newest are kept.
    """
    stderr = (result.get('stderr') or '').strip()
    record = {}
    # Read like the result file: through the path checks, since the browser could write into this folder.
    local = PathHarness([str(workspace)], [], max_file_bytes=64 * 1024 * 1024)
    try:
        loaded = json.loads(local.read_bytes(str(workspace / 'error.json')))
        if isinstance(loaded, dict):
            record = {key: str(loaded.get(key, ''))[:8000] for key in ('type', 'step', 'summary', 'message', 'traceback')}
    except (OSError, ValueError):
        pass
    first = next((line.strip() for line in stderr.splitlines() if line.strip()), '')
    if record.get('type'):
        summary = f"{record['type']} at step \"{record['step']}\": {record['summary'] or 'no message'}"
    else:
        summary = first or str(result['termination_reason'] or 'the browser worker failed')
    if result['termination_reason']:
        summary += f" (stopped: {result['termination_reason']})"
    summary = _CREDENTIALS.sub(r'\1', summary)[:400]
    try:
        root = Path(tempfile.gettempdir()) / _DIAGNOSTICS
        root.mkdir(exist_ok=True)
        kept = root / (time.strftime('%Y%m%d-%H%M%S') + f'-{os.getpid()}-{threading.get_ident() % 100000}')
        kept.mkdir()
        lines = [summary, '', f"exit code: {result['exit_code']}", f"stopped: {result['termination_reason'] or '-'}",
                 '', '--- error output of the worker ---', stderr[-8000:],
                 '', '--- the worker\'s record ---', record.get('message', ''), '', record.get('traceback', '')]
        (kept / 'error.txt').write_text(_CREDENTIALS.sub(r'\1', '\n'.join(lines)), encoding='utf-8')
        try:
            text = local.read_bytes(str(workspace / 'driver.log'))[-512 * 1024:].decode('utf-8', 'replace')
            (kept / 'driver.log').write_text(_CREDENTIALS.sub(r'\1', text), encoding='utf-8')
        except (OSError, ValueError):
            pass  # the driver did not get as far as writing a log
        for old in sorted((item for item in root.iterdir() if item.is_dir()), key=lambda item: item.name)[:-_DIAGNOSTICS_KEPT]:
            shutil.rmtree(old, ignore_errors=True)
        return f'{summary}; records kept in {kept}'
    except OSError:
        return summary


def _sweep_retained(now=None):
    """Remove private folders that an earlier run had to leave behind, once they are old.

    A folder is retained when the end of every browser process could not be
    confirmed: deleting it then could pull storage from under a live process.
    Hours later nothing of that run is alive, and the folders (a whole browser
    profile each) would otherwise stay in the temporary folder for good.
    Only this application's own folders are touched, and a failure to remove
    one is not an error.
    """
    now = time.time() if now is None else now
    try:
        candidates = list(Path(tempfile.gettempdir()).glob('awb-selenium-*'))
    except OSError:
        return 0
    removed = 0
    for path in candidates[:200]:
        try:
            info = path.lstat()
            if (not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
                    or now - info.st_mtime < _RETAINED_SECONDS):
                continue
            _prune_private_links(path)
            shutil.rmtree(path)
            removed += 1
        except (OSError, SandboxError):
            continue
    return removed


@contextlib.contextmanager
def _execution_lock(cancel):
    while not _RUN_LOCK.acquire(timeout=.1):
        if cancel.is_set():
            yield False
            return
    try:
        _sweep_retained()  # only one browser job runs at a time; older leftovers are no one's
        yield True
    finally:
        _RUN_LOCK.release()


def _runtime(config, python_config, harness):
    executable = _runtime_path(python_config.get('executable', ''), harness)
    if executable.name.casefold() != 'python.exe':
        raise HarnessError('Select an existing CPython python.exe in Python settings')
    # Resolve a venv launcher without running a host-side interpreter probe.
    venv = executable.parent.parent / 'pyvenv.cfg'
    if executable.parent.name.casefold() == 'scripts' and venv.is_file():
        _inspect(venv)
        if venv.stat().st_size > 16384:
            raise HarnessError('Invalid Python virtual environment configuration')
        home = next((line.split('=', 1)[1].strip() for line in venv.read_text(encoding='utf-8').splitlines()
                     if line.partition('=')[0].strip().casefold() == 'home'), '')
        executable = _runtime_path(str(Path(home) / 'python.exe'), harness)
    _runtime_path(str(executable.parent / 'Lib'), harness, directory=True)
    libraries = []
    for settings in (config, python_config):
        values = settings.get('library_paths', [])
        if not isinstance(values, list) or len(values) > 16:
            raise HarnessError('Each library_paths setting must contain at most 16 folders')
        libraries.extend(_runtime_path(value, harness, directory=True) for value in values)
    browser = config.get('browser', 'edge')
    if not isinstance(browser, str) or browser not in {'edge', 'chrome'}:
        raise HarnessError('Selenium browser must be edge or chrome')
    browser_path = _runtime_path(config.get('browser_executable', ''), harness)
    driver_path = _runtime_path(config.get('driver_executable', ''), harness)
    for path in (browser_path, driver_path):
        if path.suffix.casefold() != '.exe' or path.is_dir():
            raise HarnessError('Select existing browser and driver .exe files')
    return executable, list(dict.fromkeys(libraries)), browser_path, driver_path


def _screenshot_request(screenshot, harness):
    if screenshot is None:
        return None
    if not isinstance(screenshot, dict) or set(screenshot) != {'path', 'expected_sha256'}:
        raise HarnessError('Screenshot requires only path and expected_sha256')
    _string(screenshot['path'], 'screenshot path', 4096)
    expected = screenshot['expected_sha256']
    if expected != 'missing' and (not isinstance(expected, str) or re.fullmatch('[0-9a-f]{64}', expected) is None):
        raise HarnessError("expected_sha256 must be the current hash or 'missing'")
    path = harness.resolve(screenshot['path'], write=True, must_exist=False)
    if path.suffix.casefold() != '.png':
        raise HarnessError('Screenshot destination must have the .png extension')
    _inspect(path.parent, directory=True)
    before = hashlib.sha256(harness._read(path)).hexdigest() if path.exists() else 'missing'
    if before != expected:
        raise HarnessError('File changed: expected_sha256 does not match')
    return {'path': str(path), 'expected_sha256': expected}


def _read_result(workspace, maximum, actions):
    local = PathHarness([str(workspace)], [], max_file_bytes=1024 * 1024)
    raw = local.read_bytes(str(workspace / 'result.json'))
    if len(raw) > maximum * 6 + 16384:
        raise HarnessError('Selenium result exceeds the output limit')
    try:
        result = json.loads(raw)
        if not isinstance(result, dict) or set(result) != {'title', 'url', 'text', 'actions', 'elements', 'truncated'}:
            raise ValueError()
        if type(result['truncated']) is not bool or not isinstance(result['actions'], list):
            raise ValueError()
        if len(result['actions']) != len(actions):
            raise ValueError()
        texts = [result['title'], result['url'], result['text']]
        result['elements'] = _validate_elements(result['elements'])
        for item in result['elements']:
            texts.extend(item.values())
        for index, item in enumerate(result['actions']):
            expected = {'index', 'action', 'text'} if actions[index]['action'] == 'read' else {'index', 'action'}
            if (not isinstance(item, dict) or set(item) != expected or type(item['index']) is not int
                    or item['index'] != index or item['action'] != actions[index]['action']):
                raise ValueError()
            if 'text' in item:
                texts.append(item['text'])
        if not all(isinstance(value, str) for value in texts) or sum(map(len, texts)) > maximum:
            raise ValueError()
        for value in texts:
            value.encode('utf-8')
    except (ValueError, TypeError, KeyError, UnicodeError) as exc:
        raise HarnessError('Selenium returned an invalid result') from exc
    return result


def _execute(config, python_config, harness, url, actions, screenshot, on_complete, cancel):
    if config.get('enabled', False) is not True:
        raise HarnessError('Selenium automation is disabled in settings')
    if python_config.get('network_enabled', False) is not True:
        raise HarnessError('Selenium requires the explicit Python network permission')
    if os.name != 'nt':
        raise HarnessError('Selenium automation currently requires Windows')
    try:
        url, actions = validate_url(url), validate_actions(actions)
        proxy = validate_proxy(config.get('proxy_url', ''))
    except (ValueError, UnicodeError) as exc:
        raise HarnessError(str(exc)) from exc
    timeout = _integer(config.get('timeout_seconds', 60), 'Selenium timeout_seconds', 10, 300)
    memory = _integer(config.get('max_memory_mb', 1024), 'Selenium max_memory_mb', 256, 8192)
    maximum = _integer(config.get('max_output_chars', 20000), 'Selenium max_output_chars', 1000, 100000)
    screenshot = _screenshot_request(screenshot, harness)
    with _execution_lock(cancel) as acquired:
        if not acquired or cancel.is_set():
            return {'exit_code': None, 'termination_reason': 'cancelled', 'outputs': [], 'stdout': '', 'stderr': ''}
        executable, libraries, browser_path, driver_path = _runtime(config, python_config, harness)
        prepared = None
        with _Workspace() as private:
            workspace = private.path
            job = {'browser': config.get('browser', 'edge'), 'browser_executable': str(browser_path),
                   'driver_executable': str(driver_path), 'library_paths': [str(path) for path in libraries],
                   'proxy_url': proxy, 'url': url, 'actions': actions, 'timeout_seconds': timeout,
                   'max_output_chars': maximum, 'screenshot_requested': screenshot is not None,
                   'max_screenshot_bytes': min(harness.max_file_bytes, _MAX_SCREENSHOT)}
            job_path, worker = workspace / 'job.json', workspace / 'worker.py'
            job_path.write_text(json.dumps(job, ensure_ascii=False), encoding='utf-8')
            worker.write_bytes(Path(__file__).with_name('selenium_worker.py').read_bytes())
            try:
                result = run_browser_job([str(executable), '-I', '-S', '-B', '-u', '-X', 'utf8',
                                          str(worker), str(job_path)], workspace,
                                         timeout=timeout, memory_mb=memory, output_limit=16384,
                                         workspace_limit=256 * 1024 * 1024, cancel=cancel)
            except SandboxError as exc:
                private.preserve = exc.preserve_private
                suffix = f'; private storage retained at {workspace}' if exc.preserve_private else ''
                raise HarnessError(str(exc) + suffix) from exc
            except Exception as exc:
                # An unexpected native-runner failure cannot establish that
                # every child stopped. Avoid all automatic recursive cleanup.
                private.preserve = True
                raise HarnessError(f'Selenium process cleanup unconfirmed; private storage retained at {workspace}') from exc
            result['outputs'] = []
            if cancel.is_set() or result['exit_code'] != 0 or result['termination_reason']:
                return result
            result.update(_read_result(workspace, maximum, actions))
            if screenshot:
                local = PathHarness([str(workspace)], [], max_file_bytes=min(harness.max_file_bytes, _MAX_SCREENSHOT))
                prepared = local.read_bytes(str(workspace / 'screenshot.png'))
                if not prepared.startswith(_PNG):
                    raise HarnessError('Selenium screenshot is not a PNG')
        # No output is published until the entire native Job has stopped AND
        # the private profile/workspace cleanup has completed successfully.
        if cancel.is_set():
            result['termination_reason'] = 'cancelled'
        elif screenshot is not None and prepared is not None:
            try:
                receipt = harness.write_bytes(screenshot['path'], prepared, screenshot['expected_sha256'])
                result['outputs'].append(receipt)
                on_complete(receipt)
            except (HarnessError, OSError) as exc:
                result['publication_error'] = str(exc)
        return result


async def execute_selenium(config, python_config, harness, url, actions=None, screenshot=None, *, on_complete=None):
    """Run one fixed action batch; cancellation waits for native cleanup.

    Ordinary-user browser access is outside PathHarness. This function confines
    only screenshot publication, with the same hash guard and receipt semantics
    as other file tools. A receipt callback runs on the caller's event loop.
    """
    cancel = threading.Event()
    loop = asyncio.get_running_loop()
    def complete(receipt):
        if on_complete:
            try:
                on_complete(receipt)
            except Exception:
                pass
    def dispatch(receipt):
        loop.call_soon_threadsafe(complete, receipt)
    task = asyncio.create_task(asyncio.to_thread(_execute, config, python_config, harness, url, actions,
                                                screenshot, dispatch, cancel))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        cancel.set()
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if task.done() and not task.cancelled():
            task.exception()
        raise


# --- browser search: one page, read-only, with the application's own profile --------

_PAGE_KEYS = {'url', 'title', 'html', 'ready', 'closed', 'truncated'}


def _execute_page(config, python_config, harness, url, ready, visible, wait_seconds, profile_dir, proxy_url, max_page_chars, cancel):
    if os.name != 'nt':
        raise HarnessError('Browser search currently requires Windows')
    try:
        url, proxy = validate_url(url), validate_proxy(proxy_url or '')
    except (ValueError, UnicodeError) as exc:
        raise HarnessError(str(exc)) from exc
    wait_seconds = _integer(wait_seconds, 'page wait', 1, 600)
    memory = _integer(config.get('max_memory_mb', 1024), 'Selenium max_memory_mb', 256, 8192)
    with _execution_lock(cancel) as acquired:
        if not acquired or cancel.is_set():
            raise HarnessError('Browser search was cancelled')
        executable, libraries, browser_path, driver_path = _runtime(config, python_config, harness)
        profile = Path(profile_dir)
        if not profile.is_absolute() or profile.is_symlink():
            raise HarnessError('The browser search profile folder is not usable')
        profile.mkdir(parents=True, exist_ok=True)
        with _Workspace() as private:
            workspace = private.path
            job = {'mode': 'page', 'browser': config.get('browser', 'edge'), 'browser_executable': str(browser_path),
                   'driver_executable': str(driver_path), 'library_paths': [str(path) for path in libraries],
                   'proxy_url': proxy, 'url': url, 'ready_selector': ready, 'visible': visible is True,
                   'wait_seconds': wait_seconds, 'profile_dir': str(profile), 'max_page_chars': max_page_chars}
            job_path, worker = workspace / 'job.json', workspace / 'worker.py'
            job_path.write_text(json.dumps(job, ensure_ascii=False), encoding='utf-8')
            worker.write_bytes(Path(__file__).with_name('selenium_worker.py').read_bytes())
            try:
                # Start-up and page load come on top of the wait for results (or for a person).
                result = run_browser_job([str(executable), '-I', '-S', '-B', '-u', '-X', 'utf8',
                                          str(worker), str(job_path)], workspace,
                                         timeout=wait_seconds + 60, memory_mb=memory, output_limit=16384,
                                         workspace_limit=256 * 1024 * 1024, cancel=cancel)
            except SandboxError as exc:
                private.preserve = exc.preserve_private
                suffix = f'; private storage retained at {workspace}' if exc.preserve_private else ''
                raise HarnessError(str(exc) + suffix) from exc
            except Exception as exc:
                private.preserve = True
                raise HarnessError(f'Browser process cleanup unconfirmed; private storage retained at {workspace}') from exc
            if cancel.is_set():
                raise HarnessError('Browser search was cancelled')
            if result['exit_code'] != 0 or result['termination_reason']:
                detail = (result.get('stderr') or '').strip().splitlines()[-1:] or [str(result['termination_reason'] or 'the browser worker failed')]
                raise HarnessError('The browser could not open the search page: ' + detail[0][:300])
            local = PathHarness([str(workspace)], [], max_file_bytes=32 * 1024 * 1024)
            try:
                page = json.loads(local.read_bytes(str(workspace / 'result.json')))
                if (not isinstance(page, dict) or set(page) != _PAGE_KEYS
                        or not all(isinstance(page[key], str) for key in ('url', 'title', 'html'))
                        or not all(type(page[key]) is bool for key in ('ready', 'closed', 'truncated'))
                        or len(page['html']) > max_page_chars):
                    raise ValueError()
            except (ValueError, TypeError, UnicodeError) as exc:
                raise HarnessError('The browser returned an invalid page result') from exc
        return page


# --- one visible try of an address that refused the ordinary request ---------------------

_FETCH_KEYS = {'kind', 'url', 'status', 'content_type', 'title', 'html', 'truncated', 'file', 'bytes', 'check', 'linked', 'route'}
_FETCH_ROUTES = {'address', 'link', 'links'}
_LINKED_KEYS = {'kind', 'url', 'status', 'file', 'bytes'}
_FETCH_KINDS = {'download', 'page', 'closed', 'timeout', 'too_large'}


def _execute_fetch(config, python_config, harness, url, wait_seconds, proxy_url, max_page_chars, max_download_bytes, cancel,
                   person_seconds=0, check_words=(), via='', follow=False, through='', skip=()):
    if os.name != 'nt':
        raise HarnessError('Opening a browser window for a refused page currently requires Windows')
    try:
        url, proxy = validate_url(url), validate_proxy(proxy_url or '')
        via = validate_url(via) if via else ''
        if not isinstance(through, str) or len(through) > 300:
            raise ValueError('Invalid pattern for the page in between')
        through = through if via else ''
        re.compile(through)
    except (ValueError, UnicodeError, re.error) as exc:
        raise HarnessError(str(exc)) from exc
    wait_seconds = _integer(wait_seconds, 'fetch wait', 5, 300)
    person_seconds = _integer(person_seconds, 'wait for a person', 0, 600)
    memory = _integer(config.get('max_memory_mb', 1024), 'Selenium max_memory_mb', 256, 8192)
    with _execution_lock(cancel) as acquired:
        if not acquired or cancel.is_set():
            raise HarnessError('The browser try was cancelled')
        executable, libraries, browser_path, driver_path = _runtime(config, python_config, harness)
        with _Workspace() as private:
            workspace = private.path
            job = {'mode': 'fetch', 'browser': config.get('browser', 'edge'), 'browser_executable': str(browser_path),
                   'driver_executable': str(driver_path), 'library_paths': [str(path) for path in libraries],
                   'proxy_url': proxy, 'url': url, 'wait_seconds': wait_seconds, 'max_page_chars': max_page_chars,
                   'max_download_bytes': max_download_bytes, 'person_seconds': person_seconds,
                   'check_words': [str(word)[:80] for word in list(check_words)[:60]], 'via': via,
                   'follow': follow is True, 'through': through,
                   'skip': [str(item)[:2000] for item in list(skip)[:20] if item]}
            job_path, worker = workspace / 'job.json', workspace / 'worker.py'
            job_path.write_text(json.dumps(job, ensure_ascii=False), encoding='utf-8')
            worker.write_bytes(Path(__file__).with_name('selenium_worker.py').read_bytes())
            try:
                # The profile and the download both live in the private folder and are deleted with it.
                result = run_browser_job([str(executable), '-I', '-S', '-B', '-u', '-X', 'utf8',
                                          str(worker), str(job_path)], workspace,
                                         timeout=(max(wait_seconds, person_seconds) + (135 if via else 75) + (70 if through else 0)
                                                  + (wait_seconds + 60 if follow is True else 0)), memory_mb=memory,
                                         output_limit=16384, workspace_limit=max_download_bytes + 512 * 1024 * 1024, cancel=cancel)
            except SandboxError as exc:
                private.preserve = exc.preserve_private
                suffix = f'; private storage retained at {workspace}' if exc.preserve_private else ''
                raise HarnessError(str(exc) + suffix) from exc
            except Exception as exc:
                private.preserve = True
                raise HarnessError(f'Browser process cleanup unconfirmed; private storage retained at {workspace}') from exc
            if cancel.is_set():
                raise HarnessError('The browser try was cancelled')
            if result['exit_code'] != 0 or result['termination_reason']:
                raise HarnessError('The browser could not be started or did not finish: ' + _failure(workspace, result))
            local = PathHarness([str(workspace)], [], max_file_bytes=max(max_download_bytes, 32 * 1024 * 1024))
            try:
                page = json.loads(local.read_bytes(str(workspace / 'result.json')))
                if (not isinstance(page, dict) or set(page) != _FETCH_KEYS or page['kind'] not in _FETCH_KINDS
                        or not all(isinstance(page[key], str) for key in ('url', 'content_type', 'title', 'html', 'file'))
                        or type(page['status']) is not int or type(page['bytes']) is not int
                        or type(page['truncated']) is not bool or type(page['check']) is not bool
                        or page['route'] not in _FETCH_ROUTES
                        or len(page['html']) > max_page_chars):
                    raise ValueError()
                def saved(name):
                    if not name or name != Path(name).name or name in {'.', '..'}:
                        raise ValueError()
                    return local.read_bytes(str(workspace / 'downloads' / name))

                linked = page['linked']
                if not isinstance(linked, dict) or (linked and (
                        set(linked) != _LINKED_KEYS or linked['kind'] not in _FETCH_KINDS
                        or not isinstance(linked['url'], str) or not isinstance(linked['file'], str)
                        or type(linked['status']) is not int or type(linked['bytes']) is not int)):
                    raise ValueError()
                if linked:
                    linked['url'] = validate_url(linked['url'])
                page['data'] = saved(page['file']) if page['kind'] == 'download' else None
                page['records'] = ''
                if page['kind'] in {'closed', 'timeout'}:
                    # Nothing came. What the window and the driver said is kept, like after a failed job.
                    kept = _failure(workspace, {'exit_code': 0, 'termination_reason': '',
                                                'stderr': f"{page['kind']}: {page['title'] or 'no reason given'}"})
                    page['records'] = kept.split('; records kept in ', 1)[1] if '; records kept in ' in kept else ''
                # The report that the page links to, which the same window opened next.
                page['linked_data'] = saved(linked['file']) if linked and linked['kind'] == 'download' else None
            except (ValueError, TypeError, UnicodeError) as exc:
                raise HarnessError('The browser returned an invalid result') from exc
        return page


async def execute_fetch(config, python_config, harness, url, *, wait_seconds=60, proxy_url='', max_page_chars=1500000,
                        max_download_bytes=50 * 1024 * 1024, person_seconds=0, check_words=(), via='', follow=False,
                        through='', skip=()):
    """Load one address once in a visible browser window; return what came, with a downloaded file's bytes in ``data``.

    With ``via`` (a page that leads to the address) that page is loaded first and the address then, in the
    same window: by the page's link to it where there is one, with ``through`` also by way of a page in
    between whose path fits that pattern (see selenium_worker.run_fetch_job). ``route`` in the result says which.

    The human turned this on for the run. Nothing is clicked or typed, the
    browser is not disguised, and the window is closed whatever happens.
    Cancellation waits for the browser Job to stop.
    """
    cancel = threading.Event()
    task = asyncio.create_task(asyncio.to_thread(_execute_fetch, config, python_config, harness, url, wait_seconds,
                                                proxy_url, max_page_chars, max_download_bytes, cancel,
                                                person_seconds, tuple(check_words), via, follow, through, tuple(skip)))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        cancel.set()
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if task.done() and not task.cancelled():
            task.exception()
        raise


async def execute_page(config, python_config, harness, url, ready, *, visible=False, wait_seconds=8, profile_dir,
                       proxy_url='', max_page_chars=1500000):
    """Open one page in the application's browser profile and return {url, title, html, ready, closed, truncated}.

    Used by browser search only. The model supplies none of these arguments
    except the words of its query, which are already encoded into ``url``.
    Cancellation waits for the browser Job to stop.
    """
    cancel = threading.Event()
    task = asyncio.create_task(asyncio.to_thread(_execute_page, config, python_config, harness, url, ready, visible,
                                                wait_seconds, profile_dir, proxy_url, max_page_chars, cancel))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        cancel.set()
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if task.done() and not task.cancelled():
            task.exception()
        raise
