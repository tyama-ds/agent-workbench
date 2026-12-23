"""A correction is a new budgeted turn on the same chat, never an HTTP retry."""
import hashlib
import json

import pytest
from aiohttp import web

from test_copilot_json_protocol import TOOLS, engine_with_http, final, profile, requests, response
from test_copilot_agent_config_engine import FakeBridge
from test_engine import configured
from test_providers import fake_server
from workbench.providers import ProviderClient, ProviderError


BAD = json.dumps(requests(
    ('write_text', {'path': 'never.txt', 'text': 'secret payload', 'expected_sha256': 'missing'}),
    ('read_text', {'path': 'placeholder'}))).replace('placeholder', r'C:\Project-agent')


@pytest.mark.plan
@pytest.mark.parametrize('plan_first', [False, True])
async def test_weather_search_before_and_after_production_plan_gate(tmp_path, monkeypatch, plan_first):
    query = {'query': '栃木県の天気予報', 'limit': 5}
    search = ('web_search', query)
    invalid = json.dumps(requests(search, ('list_directory', {'path': 'placeholder'})),
                         ensure_ascii=False).replace('placeholder', r'C:\Project-agent')
    plan = requests(('plan_work', {'shape': 'solo', 'reason': 'One search is enough.'}))
    answers = iter([plan, invalid, requests(search), final()] if plan_first else [requests(search)])
    seen, searches = [], []

    async def handler(request):
        seen.append(await request.json())
        return web.json_response(response(next(answers, final())))

    async def execute(name, args):
        searches.append((name, args))
        return {'ok': True, 'results': []}

    async with fake_server(handler) as base:
        engine, _ = configured(tmp_path, ProviderClient())
        engine.settings.value['search'].update(enabled=True, provider='duckduckgo')
        engine.settings.value['copilot_agent'].update(enabled=True, base_url=base)
        engine.copilot_bridge = FakeBridge()
        engine.kick = lambda agent: None
        try:
            started = await engine.start_run({'task': '栃木県の天気予報', 'pm_profile': 'copilot-agent',
                                              'worker_profiles': ['copilot-agent'], 'max_workers': 0,
                                              'delegation_level': 0})
            run = engine.runs[started['run']['id']]
            pm = engine.agents[run['pm_agent_ids'][0]]
            monkeypatch.setattr(run['_web'], 'execute', execute)
            await engine._agent_loop(pm)
            assert 'request plan_work alone' in seen[0]['messages'][0]['content']
            if plan_first:
                assert 'request plan_work alone' not in seen[1]['messages'][0]['content']
                assert '[AWB JSON correction 1/2]' in seen[2]['messages'][-1]['content']
                assert len(seen) == run['model_calls'] == 4
                assert run['tool_calls'] == 2 and searches == [search]
                assert pm.status == 'done'
            else:
                assert pm.status == 'error' and '計画の受理前' in pm.last_error
                assert len(seen) == 1 and not searches and run['tool_calls'] == 0
        finally:
            await engine.close()


@pytest.mark.parametrize('budget,success,expected', [(8, True, 3), (8, False, 3), (2, False, 2), (1, False, 1)])
async def test_correction_is_bounded_and_never_runs_the_rejected_batch(tmp_path, budget, success, expected):
    seen = []

    async def handler(request):
        seen.append((request.headers['X-Conversation-Id'], await request.json()))
        return web.json_response(response(final() if success and len(seen) == 3 else BAD))

    async with fake_server(handler) as base:
        engine, run, pm, work = await engine_with_http(tmp_path, base)
        try:
            run['_config']['limits']['max_model_calls'] = budget
            await engine._agent_loop(pm)
            assert len(seen) == run['model_calls'] == expected
            assert len({key for key, _ in seen}) == 1
            assert run['tool_calls'] == 0 and not (work / 'never.txt').exists()
            assert (pm.status != 'error') == success
            if not success:
                assert '構文エラー' in pm.last_error
            for index, (_, body) in enumerate(seen[1:], 1):
                last = json.loads(body['messages'][-1]['content'])
                assert last['text'].startswith(f'[AWB JSON correction {index}/2]')
                assert 'C:/Project-agent' in last['text']
                assert 'secret payload' not in json.dumps(body)
        finally:
            await engine.close()


def measure(text):
    return {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'chars': len(text),
            'backslashes': text.count('\\')}


@pytest.mark.parametrize('after_correction', [False, True])
async def test_engine_does_not_repost_when_bridge_submission_is_uncertain(tmp_path, monkeypatch, after_correction):
    monkeypatch.setattr('workbench.engine.TRANSIENT_OUTAGE_DELAYS', (0, 0))
    seen = []

    async def handler(request):
        seen.append(await request.json())
        if after_correction and len(seen) == 1:
            return web.json_response(response(BAD))
        return web.Response(status=502, text='unknown submission status')

    async with fake_server(handler) as base:
        engine, run, pm, work = await engine_with_http(tmp_path, base)
        try:
            monkeypatch.setattr(engine, '_switch_to_fallback', lambda *args: pytest.fail('unsafe replay'))
            await engine._agent_loop(pm)
            assert len(seen) == run['model_calls'] == 1 + int(after_correction)
            assert pm.status == 'error' and '502' in pm.last_error
            assert run['tool_calls'] == 0 and not (work / 'never.txt').exists()
        finally:
            await engine.close()


@pytest.mark.parametrize('fault,reason', [
    ('read', '読み取り時と返却時'), ('response', '返却時と AWB の受信時'), ('malformed', '診断が不正')])
async def test_mismatched_or_malformed_diagnostics_block_valid_operations(tmp_path, fault, reason):
    seen = []

    async def handler(request):
        seen.append(request.headers['X-Bridge-Diagnostics'])
        body = response(requests(('write_text', {'path': 'never.txt', 'text': 'secret payload',
                                                 'expected_sha256': 'missing'})))
        content = body['choices'][0]['message']['content']
        body['bridge_diagnostics'] = {'source': 'dom', 'read': measure(content + 'x'),
                                      'response': measure(content if fault == 'read' else content + 'x')}
        if fault == 'malformed':
            body['bridge_diagnostics']['read'] = {}
        return web.json_response(body)

    async with fake_server(handler) as base:
        engine, run, pm, work = await engine_with_http(tmp_path, base)
        try:
            await engine._agent_loop(pm)
            assert seen == ['1'] and run['model_calls'] == 1
            assert run['tool_calls'] == 0 and not (work / 'never.txt').exists()
            assert pm.status == 'error' and reason in pm.last_error
            assert 'secret payload' not in pm.last_error
        finally:
            await engine.close()


async def test_changed_display_is_diagnostic_only_and_never_leaks_text():
    async def handler(request):
        body = response(BAD)
        body['bridge_diagnostics'] = {'source': 'clipboard', 'read': measure(BAD), 'response': measure(BAD),
                                      'clipboard': measure(BAD), 'dom': measure('secret display')}
        return web.json_response(body)

    async with fake_server(handler) as base:
        with pytest.raises(ProviderError) as caught:
            await ProviderClient().complete(profile(base), [{'role': 'user', 'content': 'fixture'}], TOOLS,
                                            'test policy', conversation_id='run/worker')
    assert caught.value.copilot_correctable
    assert '画面とコピー' in str(caught.value) and '回答は一致' in str(caught.value)
    assert 'secret' not in str(caught.value) and measure(BAD)['sha256'] not in str(caught.value)
