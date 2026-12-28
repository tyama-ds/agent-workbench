"""Copilot retries report only fixed reasons and the server-observed wait."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from test_compact_frontend import check_behavior
from test_copilot_json_protocol import profile, response
from workbench import providers
from workbench.provider_observation import configure_observation, observation_phase, observe_provider, observed_provider_call
from workbench.providers import ProviderClient, ProviderError, ProviderTimeoutError


@pytest.mark.parametrize('reason,label', [
    ('submission_uncertain', '送信結果が不明'),
    ('reply_unconfirmed', '回答を確認できませんでした'),
    ('conversation_unavailable', '会話を開けませんでした'),
    ('duplicate_in_progress', '先の要求を処理中'),
    ('provider_timeout', '応答待ちタイムアウト'),
])
async def test_live_retry_observation_reaches_the_browser_without_private_content(monkeypatch, reason, label):
    client, events, calls = ProviderClient(), [], []
    conversation = None if reason == 'provider_timeout' else 'private-run/private-agent'

    async def post(endpoint, payload, headers, timeout, proxy):
        calls.append((payload, headers))
        if len(calls) == 1:
            if reason == 'provider_timeout':
                raise ProviderTimeoutError('private timeout')
            raise ProviderError('private bridge details', status=422, code=reason)
        return response('done')

    async def sleep(delay):
        assert delay == 30 and events[-1]['phase'] == 'retry_wait'

    clock = SimpleNamespace(**vars(asyncio))
    clock.sleep = sleep
    monkeypatch.setattr(providers, 'asyncio', clock)
    monkeypatch.setattr(client, '_post', post)
    with observe_provider(events.append):
        await client.complete(profile(), [{'role': 'user', 'content': 'private input'}], [], 'private policy',
                              conversation_id=conversation)

    assert len(calls) == 2 and calls[0] == calls[1]
    assert 'private' not in json.dumps(events)
    wait, = [event for event in events if event['phase'] == 'retry_wait']
    sent, = [event for event in events if event['phase'] == 'response_wait' and event['attempt'] == 2]
    assert all(row['bridge_reason'] == reason and row['same_conversation'] == bool(conversation)
               for row in (wait, sent))
    assert events[-1]['phase'] == 'completed' and 'bridge_reason' not in events[-1]
    check_behavior('const [wait,sent,label]=' + json.dumps([wait, sent, label]) + r''';
ui.networkConnected=true;
const display=p=>providerObservationLabel({provider_observation:p});
assert.ok(display(wait).includes(label));assert.match(display(wait),/再送 1\/3/);
assert.match(display(sent),/再送 1\/3/);assert.doesNotMatch(display(sent),/再送まで/);
assert.ok(display(sent).includes(sent.same_conversation?'同じ会話 ID で再確認中':'同じ要求で再確認中'));
assert.doesNotMatch(display({...wait,bridge_reason:'private error'}),/private/);
assert.doesNotMatch(display({...wait,bridge_reason:'constructor'}),/function/);
''')


async def test_untrusted_observation_fields_are_not_published():
    @observed_provider_call
    async def emit():
        configure_observation(provider_kind='local', admission_kind='copilot', request_timeout_seconds=900)
        observation_phase('retry_wait', bridge_reason='private error', same_conversation='private identifier')
        return SimpleNamespace(usage={})

    events = []
    with observe_provider(events.append):
        await emit()
    assert 'private' not in json.dumps(events)
    assert 'bridge_reason' not in events[0] and 'same_conversation' not in events[0]


def test_wait_uses_observed_elapsed_only_and_never_goes_negative():
    check_behavior(r'''
ui.networkConnected=true;
const p={schema_version:1,admission_kind:'copilot',phase:'retry_wait',attempt:3,attempt_limit:4,
         retry_after_seconds:90,phase_elapsed_seconds:89.3,bridge_reason:'reply_unconfirmed',same_conversation:true};
const a={provider_observation:p},label=()=>providerObservationLabel(a);
assert.match(label(),/再送 3\/3/);assert.match(label(),/再送まで約 1秒/);
ui.networkConnected=false;assert.match(label(),/最後の観測/);assert.match(label(),/再送まで約 1秒/);
a.archived=true;assert.match(label(),/保存時点/);
const old=Date.now,before=label();Date.now=()=>9999999999999;
try{assert.equal(label(),before);}finally{Date.now=old;}
p.phase_elapsed_seconds=95;assert.match(label(),/再送まで約 0秒/);
for(const invalid of [undefined,-1,NaN,Infinity]){
  p.phase_elapsed_seconds=invalid;assert.doesNotMatch(label(),/再送まで/);
}
assert.equal(requests.length,0);
''')


def test_stop_metrics_never_claim_no_automatic_retry_for_copilot_runs():
    check_behavior(r'''
for(const profiles of [{pm_profile:'copilot-agent'},{pm_profiles:['local','copilot-agent']},
                       {worker_profiles:['copilot-agent']}]) {
  const text=runtimeStopMetrics({...profiles,stop_reasons:['provider_timeout','model_limit']})[0][1];
  assert.match(text,/タイムアウト/);assert.match(text,/モデル呼び出し回数の上限/);
  assert.doesNotMatch(text,/自動再試行なし/);
}
''')
