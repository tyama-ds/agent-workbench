"""Read-only loopback bridge diagnostic. No AWB or site packages required."""
import asyncio
from contextlib import closing, suppress
from http.client import HTTPConnection, HTTPException
import json
import math
import socket
import sys
from threading import Timer
import unicodedata


MAX_BYTES = 256 * 1024
TIMEOUT = 5


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _finite(text):
    number = float(text)
    if not math.isfinite(number):
        raise ValueError
    return number


def _interrupt(sock):
    # A socket inactivity timeout alone cannot stop a trickling response.
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def _get(port, path):
    with closing(HTTPConnection('127.0.0.1', port, timeout=TIMEOUT)) as conn:
        conn.connect()
        timer = Timer(TIMEOUT, _interrupt, (conn.sock,))
        timer.start()
        try:
            conn.request('GET', path)
            with conn.getresponse() as response:
                if response.status != 200:
                    return 'http_status', None
                length = response.length
                if length is not None and length > MAX_BYTES:
                    return 'too_large', None
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    return 'too_large', None
                if length is not None and len(body) != length:
                    return 'incomplete_response', None
        finally:
            timer.cancel()
    try:
        return None, json.loads(body.decode('utf-8'), object_pairs_hook=_unique,
                                parse_constant=_finite, parse_float=_finite)
    except (ValueError, RecursionError):
        return 'invalid_json', None


def _contract(model, health, state, models):
    """Mirror workbench.copilot_bridge._contract; return only fixed categories."""
    if not (isinstance(health, dict) and health.get('ok') is True
            and isinstance(health.get('version'), str) and 0 < len(health['version']) <= 50):
        return 'health'
    if not isinstance(state, dict):
        return 'status'
    if state.get('version') != health['version']:
        return 'version'
    if state.get('backend') != 'edge':
        return 'backend'
    if state.get('model') != model:
        return 'primary_model'
    if not isinstance(models, dict) or not isinstance(models.get('data'), list):
        return 'models'
    listed = [m for m in models['data'] if isinstance(m, dict) and m.get('id') == model]
    if not listed:
        return 'model_not_listed'
    if not any(m.get('owned_by') == 'copilot-bridge' for m in listed):
        return 'ownership'
    windows = state.get('windows')
    if not (isinstance(windows, list) and 1 <= len(windows) <= 32
            and all(isinstance(w, dict) and isinstance(w.get('id'), str)
                    and type(w.get('busy')) is bool and isinstance(w.get('error'), str)
                    for w in windows)
            and len({w['id'] for w in windows}) == len(windows)):
        return 'windows'
    return None


def _port(value):
    if isinstance(value, str) and 1 <= len(value) <= 5 and value.isascii() and value.isdigit():
        value = int(value)
    return value if type(value) is int and 1 <= value <= 65535 else None


async def check(port, model):
    port = _port(port)
    if port is None:
        print('Invalid port')
        return 9
    if not (isinstance(model, str) and len(model) <= 200 and model.strip()
            and all(unicodedata.category(c) not in ('Cc', 'Cf', 'Cs') for c in model)):
        print('Invalid model')
        return 9
    replies = []
    for path in ('/health', '/status', '/v1/models'):
        try:
            failure, reply = await asyncio.to_thread(_get, port, path)
        except TimeoutError:
            failure = 'timeout'
        except (OSError, HTTPException, ValueError, OverflowError):
            failure = 'connection_or_protocol'
        if failure:
            print('FAIL', path, failure)
            return 1
        replies.append(reply)
        print('GET', path, 'JSON OK')
    failure = _contract(model, *replies)
    if failure:
        print('FAIL contract:', failure)
        return 2
    windows = replies[1]['windows']
    errors = sum(bool(w['error']) for w in windows)
    print('HTTP contract OK. Inference NOT tested. Windows:', len(windows),
          'busy:', sum(w['busy'] for w in windows), 'last error:', errors)
    if errors:
        print('WARNING: previous window errors')
        return 3
    return 0


def main():
    try:
        port = _port(input('Bridge port [8800]: ').strip() or '8800')
        if port is None:
            print('Invalid port')
            return 9
        model = input('AWB model name [copilot]: ') or 'copilot'
        return asyncio.run(check(port, model))
    except (Exception, KeyboardInterrupt):
        print('Diagnostic startup or input failed')
        return 9


if __name__ == '__main__':
    batch = sys.argv[1:] == ['--batch']
    if sys.argv[1:] and not batch:
        raise SystemExit(9)
    result = main()
    # Reserve ordinary Python startup codes 1 and 2 for the launcher.
    raise SystemExit(result + 10 if batch and result != 9 else result)
