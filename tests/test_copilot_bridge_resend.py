"""Loopback-only bridge retries. Replace the provider's clock, never the event loop's."""
import asyncio
import copy
import json
from types import SimpleNamespace

import pytest
from aiohttp import web

from test_copilot_json_protocol import TOOLS, engine_with_http, final, profile, requests, response
from test_providers import fake_server
from workbench import providers
from workbench.provider_observation import observe_provider
from workbench.providers import ProviderClient, ProviderError, ProviderTimeoutError


PRIVATE = 'private bridge message to withhold'


def failure(status, code):
    return web.json_response({'error': {'message': PRIVATE, 'code': code}},
                             status=status, headers={'Retry-After': '1'})


@pytest.fixture
def waits(monkeypatch):
    delays = []

    async def sleep(delay):
        delays.append(delay)
        assert len(delays) <= 3, 'unbounded bridge retry'

    clock = SimpleNamespace(**vars(asyncio))
    clock.sleep = sleep
    monkeypatch.setattr(providers, 'asyncio', clock)
    return delays


async def complete(client, current, *, retries=0):
    return await client.complete(current, [{'role': 'user', 'content': 'fixture 伝送'}], TOOLS, 'policy',
                                 {'local': {'max_retries': retries, 'retry_backoff_seconds': 0}},
                                 conversation_id='run/same-worker')


@pytest.mark.parametrize('bridge', [True, False])
async def test_summary_retries_stay_in_one_distinct_conversation_per_call(tmp_path, waits, bridge):
    from test_context_compaction import seeded, call_args, summary_reply

    seen = []

    async def handler(request):
        seen.append((request.headers.get('X-Conversation-Id'), request.raw_headers, await request.read()))
        if bridge and len(seen) == 1:
            return failure(422, 'reply_unconfirmed')
        return web.json_response(response(summary_reply().text))

    async with fake_server(handler) as base:
        engine, run, agent = await seeded(tmp_path, ProviderClient())
        try:
            local, tools, limits = call_args(engine, run, agent)
            current = profile(base) if bridge else {**local, 'base_url': base}
            await engine._ensure_context(run, agent, current, tools, limits)
            assert agent.compactions == run['model_calls'] == 1
            if not bridge:
                assert len(seen) == 1 and seen[0][0] is None and waits == []
                return
            main = f'{run["id"]}/{agent.id}'
            assert waits == [30] and len(seen) == 2 and seen[0] == seen[1]
            assert seen[0][0] == main + '/summary-1'
            # More context on the same worker requires a new independent summary.
            for n in range(16):
                engine._append_context(agent, {'role': 'assistant', 'content': str(n) + 'b' * 1800})
            await engine._ensure_context(run, agent, current, tools, limits)
            assert agent.compactions == run['model_calls'] == 2
            assert len(seen) == 3 and seen[-1][0] == main + '/summary-2'
            assert run['tool_calls'] == 0
        finally:
            await engine.close()


async def test_engine_recovers_identical_http_request_before_running_tool_once(tmp_path, waits):
    seen, writes = [], []

    async def handler(request):
        seen.append((request.raw_path, request.raw_headers, await request.read()))
        if len(seen) == 1:
            return failure(422, 'submission_uncertain')
        if len(seen) == 2:
            return web.json_response(response(requests(('write_text', {
                'path': 'out.txt', 'text': 'once', 'expected_sha256': 'missing'}))))
        return web.json_response(response(final()))

    async with fake_server(handler) as base:
        engine, run, pm, work = await engine_with_http(tmp_path, base)
        dispatch = engine.execute_tool

        async def traced(run, agent, name, args):
            writes.append((name, len(seen)))
            return await dispatch(run, agent, name, args)

        engine.execute_tool = traced
        try:
            run['_config']['local']['max_retries'] = 0
            await engine._agent_loop(pm)
            assert pm.status == run['status'] == 'done', pm.last_error
            assert run['model_calls'] == 2 and run['tool_calls'] == 1
            assert len(seen) == 3 and seen[0] == seen[1] and waits == [30]
            assert dict(seen[0][1])[b'X-Conversation-Id'] == f'{run["id"]}/{pm.id}'.encode()
            assert json.loads(seen[0][2])['stream'] is False
            assert writes == [('write_text', 2)] and (work / 'out.txt').read_text() == 'once'
        finally:
            await engine.close()


async def test_all_pending_codes_share_three_resends_and_report_exhaustion(waits):
    codes = ['submission_uncertain', 'reply_unconfirmed', 'conversation_unavailable', 'duplicate_in_progress']
    seen, events = [], []

    async def handler(request):
        seen.append((request.raw_headers, await request.read()))
        return failure(422, codes[len(seen) - 1])

    async with fake_server(handler) as base:
        with observe_provider(events.append), pytest.raises(ProviderError) as caught:
            await complete(ProviderClient(), profile(base))
    assert waits == [30, 60, 90] and len(seen) == 4 and len(set(seen)) == 1
    assert '3 回' in str(caught.value) and '送信結果' in str(caught.value)
    assert not caught.value.retryable
    assert PRIVATE not in str(caught.value) + json.dumps(events)
    assert [e['attempt'] for e in events if e['phase'] == 'response_wait'] == [1, 2, 3, 4]
    assert [e['retry_after_seconds'] for e in events if e['phase'] == 'retry_wait'] == waits
    assert events[-1]['terminal'] and events[-1]['attempt_limit'] == 4


@pytest.mark.parametrize('code', ['reply_unconfirmed', 'conversation_unavailable', 'duplicate_in_progress'])
async def test_each_pending_code_can_recover_after_timeout_on_the_same_budget(monkeypatch, waits, code):
    calls, events = [], []
    client = ProviderClient()

    async def post(*args):
        calls.append(copy.deepcopy(args))
        if len(calls) in (1, 3):
            raise ProviderTimeoutError('fixture timeout')
        if len(calls) == 2:
            raise ProviderError('fixture error', status=422, code=code)
        return response(final('recovered'))

    monkeypatch.setattr(client, '_post', post)
    with observe_provider(events.append):
        reply = await complete(client, profile())
    assert reply.text == 'recovered' and calls == [calls[0]] * 4
    assert calls[0][1]['stream'] is False and waits == [30, 60, 90]
    assert [e['retry_after_seconds'] for e in events if e['phase'] == 'retry_wait'] == waits
    assert events[-1]['phase'] == 'completed' and events[-1]['attempt'] == 4


@pytest.mark.parametrize(('status', 'code'), [
    (403, 'security_check_required'), (400, 'submission_uncertain'), (422, 'invalid_reply_format'),
    (422, 'idempotency_conflict'), (422, 'unknown_failure'), (429, 'usage_limit'),
])
async def test_bridge_rejects_other_failures_without_posting_again(tmp_path, waits, status, code):
    seen = []

    async def handler(request):
        seen.append(await request.read())
        return failure(status, code)

    async with fake_server(handler) as base:
        engine, run, pm, _ = await engine_with_http(tmp_path, base)
        try:
            run['_config']['local']['max_retries'] = 3
            await engine._agent_loop(pm)
            assert pm.status == 'error' and PRIVATE not in pm.last_error
            assert len(seen) == 1 and not waits and run['tool_calls'] == 0
            if code == 'usage_limit':
                assert '利用上限' in pm.last_error and 'model_fallbacks' in pm.last_error
        finally:
            await engine.close()


@pytest.mark.parametrize(('status', 'body'), [
    (422, '{"error":{"type":"submission_uncertain"}}'),
    (422, '{"code":"reply_unconfirmed"}'),
    (422, '{"error":{"code":"idempotency_conflict","code":"submission_uncertain"}}'),
    (422, '{"error":{"code":"submission_uncertain"}}' + ' ' * providers.ERROR_BODY_PEEK_BYTES),
    (429, '{"error":{"type":"usage_limit"}}'),
])
async def test_only_unambiguous_nested_bridge_error_code_changes_policy(waits, status, body):
    async def handler(request):
        return web.Response(status=status, text=body, content_type='application/json')

    async with fake_server(handler) as base:
        with pytest.raises(ProviderError) as caught:
            await complete(ProviderClient(), profile(base))
    assert caught.value.status == status and not caught.value.code
    assert not waits and 'model_fallbacks' not in str(caught.value)


@pytest.mark.parametrize('status', [422, 429])
async def test_local_http_keeps_its_own_policy_for_bridge_codes(waits, status):
    seen = []

    async def handler(request):
        seen.append(await request.read())
        if len(seen) == 1:
            return failure(status, 'usage_limit' if status == 429 else 'reply_unconfirmed')
        return web.json_response(response('local response'))

    async with fake_server(handler) as base:
        local = {'id': 'local', 'kind': 'local', 'model': 'fixture', 'base_url': base}
        if status == 422:
            with pytest.raises(ProviderError):
                await complete(ProviderClient(), local, retries=1)
            assert len(seen) == 1 and not waits
        else:
            reply = await complete(ProviderClient(), local, retries=1)
            assert reply.text == 'local response' and len(seen) == 2 and waits == [1]


async def test_nonstream_timeout_is_not_replayed_for_other_local_models(monkeypatch, waits):
    client, seen = ProviderClient(), []

    async def post(*args):
        seen.append(args)
        # A local server can start a JSON response even if a stream was requested.
        raise ProviderTimeoutError('non-streamed reply timed out', streamed=False)

    monkeypatch.setattr(client, '_post', post)
    with pytest.raises(ProviderTimeoutError):
        await complete(client, {'kind': 'local', 'model': 'fixture'}, retries=3)
    assert len(seen) == 1 and not waits


async def test_stop_run_cancels_pending_bridge_wait_and_releases_capacity(tmp_path, waits):
    entered, hold, seen = asyncio.Event(), asyncio.Event(), []

    async def sleep(delay):
        entered.set()
        await hold.wait()

    async def handler(request):
        seen.append(await request.read())
        return failure(422, 'reply_unconfirmed')

    providers.asyncio.sleep = sleep
    async with fake_server(handler) as base:
        engine, run, pm, _ = await engine_with_http(tmp_path, base)
        try:
            pm.task = asyncio.create_task(engine._agent_loop(pm))
            await asyncio.wait_for(entered.wait(), 5)
            assert engine.client.copilot_resource_snapshot()['active'] == 0
            await asyncio.wait_for(engine.stop_run(run['id']), 5)
            assert run['status'] == pm.status == 'stopped'
            assert len(seen) == 1 and run['tool_calls'] == 0
        finally:
            hold.set()
            await engine.close()
