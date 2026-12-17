from aiohttp import web
import pytest
from bridge_check import check


@pytest.mark.parametrize('case, expected', [('ok', 0), ('alias', 2), ('error', 3), ('redirect', 1)])
async def test_check(case, expected, capsys):
    seen = []
    async def answer(request):
        seen.append(request.path)
        assert request.method == 'GET'
        if case == 'redirect':
            raise web.HTTPFound('/unexpected')
        return web.json_response({'/health': {'ok': True, 'version': 'fixture'},
            '/status': {'version': 'fixture', 'backend': 'edge', 'model': 'other' if case == 'alias' else 'copilot',
                        'windows': [{'id': '1', 'busy': False, 'error': 'PRIVATE' if case == 'error' else ''}]},
            '/v1/models': {'data': [{'id': 'copilot', 'owned_by': 'copilot-bridge'}]}}[request.path])
    app = web.Application()
    app.router.add_get('/{tail:.*}', answer)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, '127.0.0.1', 0).start()
        assert await check(runner.addresses[0][1], 'copilot') == expected
        assert 'PRIVATE' not in capsys.readouterr().out
        assert seen == (['/health'] if case == 'redirect' else ['/health', '/status', '/v1/models'])
    finally:
        await runner.cleanup()


@pytest.mark.parametrize('case, code, category', [
    ('duplicate', 1, 'invalid_json'), ('nan', 1, 'invalid_json'),
    ('overflow', 1, 'invalid_json'), ('utf8', 1, 'invalid_json'),
    ('large', 1, 'too_large'), ('status', 1, 'http_status'),
    ('version', 2, 'version'), ('owner', 2, 'ownership'),
    ('busy', 2, 'windows'), ('duplicate_id', 2, 'windows'),
    ('backend', 2, 'backend'), ('health', 2, 'health'),
    ('limit', 0, 'contract OK'), ('warning', 3, 'WARNING'),
])
async def test_local_responses(case, code, category, capsys):
    seen = []
    async def answer(request):
        seen.append((request.method, request.path))
        if request.path == '/health':
            if case == 'status':
                return web.Response(status=503, reason='PRIVATE', text='PRIVATE')
            if case == 'health':
                return web.json_response({'ok': 1, 'version': 'fixture'})
            value = {'duplicate': b'1,"x":2', 'nan': b'NaN', 'overflow': b'1e999',
                     'utf8': b'"\xff"'}.get(case, b'"PRIVATE"')
            body = b'{"ok":true,"version":"fixture","x":' + value + b'}'
            if case in ('limit', 'large'):
                body = body.ljust(256 * 1024 + (case == 'large'))
            return web.Response(body=body)
        if request.path == '/status':
            window = {'id': 'PRIVATE', 'busy': 1 if case == 'busy' else True,
                      'error': 'PRIVATE' if case == 'warning' else ''}
            return web.json_response({'version': 'PRIVATE' if case == 'version' else 'fixture',
                'backend': 'PRIVATE' if case == 'backend' else 'edge', 'model': 'copilot',
                'windows': [window] * (2 if case == 'duplicate_id' else 1)})
        return web.json_response({'data': [{'id': 'copilot',
            'owned_by': 'PRIVATE' if case == 'owner' else 'copilot-bridge'}]})

    app = web.Application()
    app.router.add_route('*', '/{tail:.*}', answer)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, '127.0.0.1', 0).start()
        port = runner.addresses[0][1]
        assert await check(port, 'copilot') == code
        output = capsys.readouterr()
        assert 'PRIVATE' not in output.out + output.err
        assert category in output.out
        paths = ['/health'] if code == 1 else ['/health', '/status', '/v1/models']
        assert seen == [('GET', path) for path in paths]
        if case == 'limit':
            for model in ('', '   ', 'x\t', 'x\x7f', 'x\x85', 'x' * 201):
                assert await check(port, model) == 9
            assert len(seen) == 3
    finally:
        await runner.cleanup()


def test_isolated_usage():
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run([sys.executable, '-I', '-S', '-B', str(root / 'bridge_check.py')],
                          input='65536\n', capture_output=True, text=True, timeout=5)
    assert proc.returncode == 9
    assert 'Traceback' not in proc.stderr
    launcher = (root / 'Check-Bridge.bat').read_text()
    assert '-I -S -B' in launcher and 'WARNING' in launcher
