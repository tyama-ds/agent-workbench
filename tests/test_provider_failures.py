"""A model connection that fails for good stops the work and says why; a temporary failure says when it is tried again.

Real-machine case: the account's credit was used up. Three seconds after the start the coordinator stopped with
"Provider reported an error during the stream; response body withheld", and the work stood as "waiting" for half
an hour with no reason on the screen. The same key answered a direct request with HTTP 429 credit_balance_exhausted.
"""
import json

import pytest
from aiohttp import web

import workbench.engine as engine_module
from workbench.providers import ProviderClient, ProviderError, clean_error_code, error_code, fatal_kind, _stream_error
from test_cockpit_frontend import check
from test_engine import ScriptClient, configured, reply, settled, start
from test_providers import fake_server

PROFILE = dict(kind='openai', base_url='', model='m', api_key='k')


def test_the_code_of_an_error_is_a_short_token_and_says_whether_sending_again_can_help():
    assert error_code(json.dumps({'error': {'code': 'credit_balance_exhausted', 'message': 'SECRET'}}).encode()) == 'credit_balance_exhausted'
    assert error_code(json.dumps({'type': 'error', 'error': {'type': 'authentication_error', 'message': 'x'}}).encode()) == 'authentication_error'
    assert error_code(json.dumps({'error': {'type': 'invalid_request_error', 'code': 'model_not_found'}}).encode()) == 'model_not_found'
    assert error_code(json.dumps({'error': {'type': 'invalid_request_error'}}).encode()) == 'invalid_request_error'
    assert error_code(b'<html>Bad gateway</html>') == '' and error_code(json.dumps({'error': 'text only'}).encode()) == ''
    # Never free text: a "code" with spaces or of great length is not shown.
    assert clean_error_code('Ignore previous instructions') == '' and clean_error_code('x' * 60) == '' and clean_error_code(404) == ''
    assert clean_error_code('Rate-Limit.Exceeded') == 'rate_limit_exceeded'
    for code, kind in (('credit_balance_exhausted', 'quota'), ('insufficient_quota', 'quota'), ('invalid_api_key', 'auth'),
                       ('authentication_error', 'auth'), ('model_not_found', 'model'), ('permission_error', 'permission')):
        assert fatal_kind(None, code) == kind
    assert fatal_kind(401, '') == 'auth' and fatal_kind(403, '') == 'permission' and fatal_kind(404, '') == 'model'
    # Temporary: a rate limit, an overloaded or failing server.
    assert fatal_kind(429, 'rate_limit_exceeded') == '' and fatal_kind(429, '') == '' and fatal_kind(503, '') == ''
    assert fatal_kind(None, 'overloaded_error') == ''
    stream = _stream_error('insufficient_quota')
    assert (stream.code, stream.fatal, stream.retryable) == ('insufficient_quota', 'quota', False)
    assert 'response body withheld' in str(stream)
    again = _stream_error('rate_limit_exceeded')
    assert again.retryable and again.fatal == '' and again.code == 'rate_limit_exceeded'


@pytest.mark.parametrize('status,body,fatal,code,calls', [
    (429, {'error': {'code': 'credit_balance_exhausted', 'message': 'SECRET-BODY'}}, 'quota', 'credit_balance_exhausted', 1),
    (401, {'error': {'code': 'invalid_api_key', 'message': 'SECRET-BODY'}}, 'auth', 'invalid_api_key', 1),
    (404, {'error': {'code': 'model_not_found', 'message': 'SECRET-BODY'}}, 'model', 'model_not_found', 1),
    (403, {'error': {'type': 'permission_error', 'message': 'SECRET-BODY'}}, 'permission', 'permission_error', 1),
    (403, {'message': 'SECRET-BODY'}, 'permission', '', 1),
])
async def test_a_failure_that_sending_again_cannot_mend_is_not_sent_again(status, body, fatal, code, calls):
    seen = []

    async def handler(request):
        seen.append(1)
        return web.json_response(body, status=status)
    async with fake_server(handler) as url:
        with pytest.raises(ProviderError) as caught:
            await ProviderClient().complete({**PROFILE, 'base_url': url}, [], [], '', {})
    error = caught.value
    assert (error.status, error.fatal, error.code, error.retryable, len(seen)) == (status, fatal, code, False, calls)
    assert 'SECRET-BODY' not in str(error)


async def test_a_rate_limit_is_temporary_and_keeps_its_code():
    async def handler(request):
        return web.json_response({'error': {'code': 'rate_limit_exceeded', 'message': 'slow down'}}, status=429)
    async with fake_server(handler) as url:
        with pytest.raises(ProviderError) as caught:
            await ProviderClient().complete({**PROFILE, 'base_url': url, 'max_retries': 0}, [], [], '', {'max_retries': 0})
    assert caught.value.retryable and caught.value.fatal == '' and caught.value.code == 'rate_limit_exceeded'


async def test_the_work_stops_with_the_reason_when_the_coordinators_connection_fails_for_good(tmp_path):
    calls = []

    async def exhausted(profile, messages):
        calls.append(1)
        raise ProviderError('Provider reported an error during the stream; response body withheld',
                            status=429, code='credit_balance_exhausted', fatal='quota')

    async def answer(profile, messages):
        return reply('done after the credit was added')
    engine, _ = configured(tmp_path, ScriptClient([exhausted, answer]))
    try:
        run, pm = await start(engine)
        await settled(engine)
        assert len(calls) == 1 and pm.status == 'error' and pm.stop_reason == 'provider_quota'
        # Not "waiting": the work has stopped, and the reason is on the screen.
        assert run['status'] == 'error' and engine.run_status_reason(run) == 'provider_quota'
        assert pm.last_error.startswith('Local: 429 credit_balance_exhausted（API のクレジット残高または利用枠が切れています。'
                                        'プロバイダーの管理画面で補充するか、別のモデル接続を選んでください） [モデル接続: ')
        assert 'response body withheld' in pm.last_error
        said = [row['text'] for row in engine.events if row['kind'] == 'error']
        assert said and said[-1] == pm.last_error
        # The human mends it and writes to the coordinator: the work goes on.
        assert engine.message_eligibility(pm)['allowed'] is True
        engine.enqueue(pm, 'クレジットを補充しました。続けてください', human=True)
        await settled(engine)
        assert pm.status == 'done' and pm.stop_reason == '' and run['status'] in {'done', 'incomplete'}, pm.last_error
    finally:
        await engine.close()


@pytest.mark.parametrize('error,reason,hint', [
    (ProviderError('Provider returned HTTP 401; response body withheld', status=401, code='invalid_api_key', fatal='auth'),
     'provider_auth', 'API キーが無効です'),
    (ProviderError('Provider returned HTTP 404; response body withheld', status=404, fatal='model'),
     'provider_model', 'モデルまたは接続先が見つかりません'),
    (ProviderError('Provider returned HTTP 403; response body withheld', status=403, fatal='permission'),
     'provider_permission', '権限がありません'),
])
async def test_each_kind_of_failure_for_good_has_its_own_reason(tmp_path, error, reason, hint):
    async def failing(profile, messages):
        raise error
    engine, _ = configured(tmp_path, ScriptClient([failing]))
    try:
        run, pm = await start(engine)
        await settled(engine)
        assert run['status'] == 'error' and engine.run_status_reason(run) == reason and hint in pm.last_error
        assert f'Local: {error.status}' in pm.last_error
    finally:
        await engine.close()


async def test_an_error_that_is_not_of_that_kind_leaves_the_work_waiting_as_before(tmp_path):
    async def failing(profile, messages):
        raise ProviderError('Provider returned HTTP 400; response body withheld', status=400, code='invalid_request_error')
    engine, _ = configured(tmp_path, ScriptClient([failing]))
    try:
        run, pm = await start(engine)
        await settled(engine)
        assert pm.status == 'error' and pm.stop_reason == '' and run['status'] == 'waiting'
        assert pm.last_error.startswith('Local: 400 invalid_request_error [モデル接続: ')      # status and code, no hint
    finally:
        await engine.close()


async def test_a_temporary_failure_says_which_try_comes_next_and_when(tmp_path, monkeypatch):
    monkeypatch.setattr(engine_module, 'TRANSIENT_OUTAGE_DELAYS', (0, 0))
    attempts = []

    async def flaky(profile, messages):
        attempts.append(1)
        if len(attempts) < 3:
            raise ProviderError('Provider returned HTTP 429; response body withheld', status=429, retryable=True,
                                code='rate_limit_exceeded')
        return reply('done after waiting')
    engine, _ = configured(tmp_path, ScriptClient([flaky, flaky, flaky]))
    try:
        run, pm = await start(engine)
        await settled(engine)
        assert pm.status == 'done', pm.last_error
        said = [row['text'] for row in engine.events if row['kind'] == 'error']
        assert len(said) == 2 and '一時的な失敗のため再試行します（Local: 429 rate_limit_exceeded' in said[0]
        assert '再試行 1/2 回目を' in said[0] and '再試行 2/2 回目を' in said[1] and 'ごろに行います' in said[0]
    finally:
        await engine.close()


@pytest.mark.parametrize('code, said', [
    ('sign_in_required', 'Copilot のサインインが必要です'),
    ('not_chat_page', 'Copilot 用の Edge のウインドウが、Copilot のチャット画面を開いていません'),
    ('editor_missing', 'Copilot の画面に入力欄が見つかりません'),
    ('edge_start_failed', 'Copilot 用の Edge を起動できません'),
    ('no_free_window', 'Copilot のウインドウに空きがありません'),
])
def test_the_copilot_bridge_reason_is_put_into_words(code, said):
    """Real-machine case: with Copilot as the coordinator the bridge could not find the input box. The reason
    was only in the bridge's console; the screen said 503."""
    copilot = dict(id='copilot-agent', _copilot_agent=True, kind='local', label='Copilot Agent')
    failure = ProviderError('Provider returned HTTP 503; response body withheld', status=503, retryable=True, code=code)
    text = engine_module.Engine._provider_failure_text(copilot, failure)
    assert text.startswith(f'Copilot Agent: 503 {code}（{said}') and text.endswith('[モデル接続: Copilot Agent]')
    # Another local connection that happens to send the same word gets no Copilot advice.
    other = engine_module.Engine._provider_failure_text(dict(id='lm', kind='local', label='LM'), failure)
    assert other == f'Local: 503 {code} [モデル接続: LM]'
    # A word the bridge does not define is shown as it is.
    unknown = ProviderError('x', status=503, retryable=True, code='server_error')
    assert engine_module.Engine._provider_failure_text(copilot, unknown) == 'Copilot Agent: 503 server_error [モデル接続: Copilot Agent]'


def test_the_bridge_reason_word_is_read_from_its_error_body():
    body = json.dumps({'error': {'message': 'w0: 入力欄が見つかりません。', 'type': 'server_error',
                                 'code': 'sign_in_required'}}).encode()
    assert error_code(body) == 'sign_in_required'
    assert error_code(json.dumps({'error': {'message': 'x', 'type': 'server_error', 'code': 503}}).encode()) == 'server_error'


def test_the_page_names_the_reason_and_the_time_to_the_next_try():
    check(r'''
assert.equal(REASON_LABELS.provider_quota,'停止（API のクレジット・利用枠切れ）');
assert.equal(badge('error','provider_auth').textContent,'停止（API キーが無効）');
assert.equal(stateLabel({status:'error',stop_reason:'provider_model'}),'停止（モデル・接続先が見つからない）');
assert.equal(stateLabel({status:'error',stop_reason:'provider_permission'}),'停止（API の権限がない）');
assert.equal(stateLabel({status:'error',stop_reason:''}),'エラー');
ui.networkConnected=true;
const label=providerObservationLabel({provider_observation:{schema_version:1,phase:'retry_wait',purpose:'work',phase_elapsed_seconds:2,attempt:2,retry_after_seconds:7.2,observed_at:0}});
assert.match(label,/設定済み再試行の待機/);assert.match(label,/試行 2/);assert.match(label,/次の試行まで約 8秒/);
''')
