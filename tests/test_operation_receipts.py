"""Real loopback admission and idempotent confirmations, with a scheduled test model."""
import asyncio
import uuid

import pytest
from aiohttp import ClientConnectionError

from test_config_server import bootstrap, serving
from test_session_transitions import response, session
from workbench import operation_receipts
from workbench.history import HistoryError
from workbench.server import APP_KEY


HEADER = 'X-Workbench-Operation'
INSTANCE = 'X-Workbench-Instance'
TASK = {'task': 'Private test request', 'pm_profile': 'local', 'max_workers': 0}


def key():
    return str(uuid.uuid4())


async def post(case, ident, body=TASK, *, agent=None, status=200):
    path = '/api/runs' if agent is None else f'/api/agents/{agent}/message'
    async with case.client.post(case.auth.origin + path, json=body,
                                headers={'Origin': case.auth.origin, HEADER: ident}) as result:
        data = await result.json()
        assert result.status == status, data
        return data


async def receipt(case, ident, status, **fields):
    async with case.client.get(f'{case.auth.origin}/api/operations/{ident}') as result:
        assert result.status == 200 and result.headers['Cache-Control'] == 'no-store'
        assert await result.json() == {'ok': True, 'instance_id': case.engine.instance_id,
                                       'operation_id': ident, 'status': status, **fields}


async def test_real_start_replay_keeps_one_run_and_never_restarts_a_stopped_team(tmp_path):
    async with session(tmp_path) as case:
        ident = key()
        await receipt(case, ident, 'unknown')
        first = await post(case, ident)
        assert first['ok'] is True and first['run']['task'] == TASK['task']
        run = case.engine.runs[first['run']['id']]
        pm = case.engine.agents[run['pm_agent_ids'][0]]
        initial = await case.take(pm)
        await receipt(case, ident, 'accepted', kind='start', run_id=run['id'])
        ack = {'ok': True, 'run_id': run['id']}
        assert await post(case, ident, dict(reversed(list(TASK.items())))) == ack
        assert (await post(case, ident, {**TASK, 'task': 'different'}, status=409))['code'] == 'operation_conflict'
        assert (await post(case, ident, TASK, agent=pm.id, status=409))['code'] == 'operation_conflict'
        await case.stop(run)
        assert initial.cancelled.is_set()
        assert await post(case, ident) == ack
        assert len(case.engine.runs) == run['model_calls'] == 1 and run['status'] == 'stopped'
        assert not pm.pending


async def test_question_replay_after_resumption_cannot_answer_the_next_question(tmp_path):
    async with session(tmp_path) as case:
        run, agent, initial = await case.start()
        await case.finish(agent, initial, response(('ask_user', {'question': 'Which?', 'recommendation': 'A'})))
        first = agent.question_state['question_id']
        ident = key()
        body = {'question_id': first, 'text': ' First answer '}
        assert (await post(case, ident, {'text': body['text']}, agent=agent.id, status=409))['code'] == 'question_conflict'
        await receipt(case, ident, 'unknown')
        assert await post(case, ident, body, agent=agent.id) == {'ok': True}
        resumed = await case.take(agent)
        assert resumed.messages[-1]['content'] == body['text']
        await case.finish(agent, resumed, response(('ask_user', {'question': 'Next?', 'recommendation': 'B'})))
        second = agent.question_state['question_id']
        revision = agent.result_revision
        assert second != first
        await receipt(case, ident, 'accepted', kind='message', run_id=run['id'], agent_id=agent.id)
        assert await post(case, ident, body, agent=agent.id) == {'ok': True}
        for altered in ({**body, 'question_id': second}, {**body, 'text': body['text'].strip()}):
            assert (await post(case, ident, altered, agent=agent.id, status=409))['code'] == 'operation_conflict'
        assert agent.question == 'Next?' and agent.result_revision == revision and not agent.pending
        assert case.provider.requested.empty()


async def test_message_identity_includes_agent_and_does_not_refill_budget(tmp_path):
    async with session(tmp_path) as case:
        run, agent, _ = await case.start()
        _, other, _ = await case.start()
        ident, body = key(), {'text': 'private queue item'}
        assert await post(case, ident, body, agent=agent.id) == {'ok': True}
        revision = agent.result_revision
        run['model_calls'] = run['_config']['limits']['max_model_calls']
        assert (await post(case, ident, body, agent=other.id, status=409))['code'] == 'operation_conflict'
        assert await post(case, ident, body, agent=agent.id) == {'ok': True}
        rejected = key()
        await post(case, rejected, body, agent=agent.id, status=400)
        await receipt(case, rejected, 'unknown')
        assert agent.result_revision == revision and list(agent.pending) == [(body['text'], True)]
        assert not other.pending and run['model_calls'] == run['_config']['limits']['max_model_calls']


@pytest.mark.parametrize('message', [False, True])
async def test_concurrent_request_stays_pending_until_first_finishes(tmp_path, monkeypatch, message):
    async with session(tmp_path) as case:
        ident, entered, release = key(), asyncio.Event(), asyncio.Event()
        method = 'human_message' if message else 'start_run'
        original = getattr(case.engine, method)
        target = (await case.start())[1] if message else None
        agent = target.id if target else None
        body = {'text': 'queue once'} if message else TASK

        async def blocked(*args, **kwargs):
            assert not entered.is_set()
            entered.set()
            await release.wait()
            return await original(*args, **kwargs)

        monkeypatch.setattr(case.engine, method, blocked)
        task = asyncio.create_task(post(case, ident, body, agent=agent))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            await receipt(case, ident, 'pending', kind='message' if message else 'start')
            retry = await post(case, ident, body, agent=agent, status=409)
            assert retry['code'] == 'operation_pending'
            assert (await post(case, ident, {}, agent=agent, status=409))['code'] == 'operation_conflict'
        finally:
            release.set()
            first = await task
        assert first['ok'] is True
        assert (await post(case, ident, body, agent=agent))['ok'] is True
        assert len(case.engine.runs) == 1
        if message:
            assert list(target.pending) == [('queue once', True)]


@pytest.mark.parametrize('failure,status', [(ValueError, 400), (HistoryError, 409), (OSError, 503),
                                            (RuntimeError, 409), (asyncio.CancelledError, None)])
async def test_failure_after_start_never_reopens_the_operation(tmp_path, monkeypatch, failure, status):
    async with session(tmp_path) as case:
        original, ident = case.engine.start_run, key()

        async def lose_result(value):
            await original(value)
            raise failure('fixture')

        monkeypatch.setattr(case.engine, 'start_run', lose_result)
        if status is None:
            with pytest.raises(ClientConnectionError):
                await post(case, ident)
        else:
            error = await post(case, ident, status=status)
            assert error['operation_status'] == 'uncertain'
            if failure is HistoryError:
                assert error['code'] == 'history_storage_error'
        await receipt(case, ident, 'uncertain', kind='start')
        assert (await post(case, ident, status=409))['code'] == 'operation_uncertain'
        assert len(case.engine.runs) == 1


async def test_error_after_human_enqueue_preserves_original_error_and_blocks_duplicate(tmp_path, monkeypatch):
    async with session(tmp_path) as case:
        _, agent, _ = await case.start()
        ident, body = key(), {'text': 'only once'}
        original = case.engine.human_message

        async def lose_result(*args, **kwargs):
            await original(*args, **kwargs)
            raise ValueError('fixture error')

        monkeypatch.setattr(case.engine, 'human_message', lose_result)
        error = await post(case, ident, body, agent=agent.id, status=400)
        assert error['operation_status'] == 'uncertain' and error['error'] == 'fixture error'
        await receipt(case, ident, 'uncertain', kind='message')
        assert (await post(case, ident, body, agent=agent.id, status=409))['code'] == 'operation_uncertain'
        assert list(agent.pending) == [('only once', True)]


async def test_bounded_memory_does_not_evict_accepted_operations(tmp_path, monkeypatch):
    monkeypatch.setattr(operation_receipts, 'MAX_RECEIPTS', 1)
    async with session(tmp_path) as case:
        first, second = key(), key()
        await post(case, first, {'task': ''}, status=400)
        await receipt(case, first, 'unknown')
        run = (await post(case, first))['run']
        assert (await post(case, second, status=409))['code'] == 'operation_capacity'
        await receipt(case, second, 'unknown')
        assert await post(case, first) == {'ok': True, 'run_id': run['id']}
        assert len(case.engine.runs) == 1


async def test_uuid_and_instance_checks_before_execution_and_lookup(tmp_path):
    async with session(tmp_path) as case:
        ident = key()
        for bad in ('', 'malformed', 'F0000000-0000-4000-9000-000000000000', str(uuid.uuid1()), 'a' * 32):
            assert (await post(case, bad, status=400))['code'] == 'invalid_operation_id'
        url = case.auth.origin + '/api/runs'
        headers = [('Origin', case.auth.origin), (HEADER, ident), (HEADER, key())]
        assert (await case.client.post(url, json=TASK, headers=headers)).status == 400
        assert not case.engine.runs
        await receipt(case, ident, 'unknown')
        await post(case, ident)
        old_instance = case.engine.instance_id
    # Keep the state directory, but not the in-memory receipts.
    async with serving(tmp_path) as (auth, app, client):
        url = auth.origin + '/api/operations/' + ident
        assert (await client.get(url, headers={INSTANCE: old_instance})).status == 401
        await bootstrap(auth, client)
        current = client.headers.pop(INSTANCE)
        assert current != old_instance
        for headers in ({}, {INSTANCE: old_instance}):
            result = await client.get(url, headers=headers)
            assert result.status == 409 and (await result.json())['code'] == 'instance_changed'
        result = await client.post(auth.origin + '/api/runs', json=TASK, headers={
            'Origin': auth.origin, INSTANCE: old_instance, HEADER: ident})
        assert result.status == 409 and not app[APP_KEY].runs
        assert (await client.get(url, headers={INSTANCE: current, 'Origin': 'https://other.invalid'})).status == 403
        assert (await client.get(url, headers={INSTANCE: current})).status == 200
        assert await (await client.get(url, headers={INSTANCE: current})).json() == {
            'ok': True, 'operation_id': ident, 'status': 'unknown', 'instance_id': current}
        invalid = await client.get(auth.origin + '/api/operations/invalid', headers={INSTANCE: current})
        assert invalid.status == 400 and (await invalid.json())['code'] == 'invalid_operation_id'
