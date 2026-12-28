"""AWB corrects a malformed request in one real HTTP Bridge chat. No live browser."""
import json
import os
import sys
import threading
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

from workbench.providers import ProviderClient
from test_copilot_agent_config_engine import FakeBridge
from test_engine import configured


@pytest.fixture
def correction_bridge(monkeypatch):
    """Use the selected Bridge checkout without sharing its modules with other tests."""
    adjacent = Path(__file__).resolve().parents[2]
    explicit = os.environ.get('AWB_TEST_COPILOT_BRIDGE')
    candidates = [Path(explicit)] if explicit else [
        adjacent / 'copilot-bridge', adjacent / 'for_eigyo' / 'copilot-bridge',
        adjacent / 'for-eigyo' / 'copilot-bridge']
    root = next((p for p in candidates if (p / 'server.py').is_file() and
                 (p / 'bridge' / 'fake.py').is_file()), None)
    if root is None:
        pytest.skip('Set AWB_TEST_COPILOT_BRIDGE to the copilot-bridge directory')

    def modules():
        return [name for name in sys.modules if name in ('server', 'bridge') or name.startswith('bridge.')]

    # server.py also prepends its own directory. Restore the entire import path.
    monkeypatch.syspath_prepend(str(root.resolve()))
    saved = {name: sys.modules.pop(name) for name in modules()}
    try:
        # The Bridge configures console error handling when imported.
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            import server
        from bridge.config import Config
        from bridge.fake import FakeWorker

        bridge = server.Bridge(Config(backend='fake', windows=1, max_windows=1, port=0,
                                      log_dir='', max_message_chars=0))
        bridge.start()
        try:
            with server.ThreadingHTTPServer(('127.0.0.1', 0), server.make_handler(bridge)) as httpd:
                thread = threading.Thread(target=httpd.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
                thread.start()
                try:
                    yield bridge, FakeWorker, f'http://127.0.0.1:{httpd.server_port}/v1'
                finally:
                    httpd.shutdown()
                    thread.join()
        finally:
            bridge.close()
    finally:
        for name in modules():
            sys.modules.pop(name)
        sys.modules.update(saved)


async def test_recheck_recovers_the_late_reply_without_another_ui_post(monkeypatch, correction_bridge):
    from bridge.pool import BridgeError
    from test_copilot_json_protocol import profile, TOOLS, final

    bridge, worker_type, base = correction_bridge
    if not hasattr(bridge.cfg, 'pending_hold_sec'):
        pytest.skip('Needs copilot-bridge 0.1.10 or later')
    bridge.cfg.stall_retries = 0
    monkeypatch.setattr('workbench.providers.COPILOT_RETRY_DELAYS', (0, 0, 0))

    def stalled(text, worker):
        if worker.turns == 1:
            return 'OK'  # The initial warmup only.
        error = BridgeError('synthetic delayed answer', code='submission_uncertain')
        error.submitted = True
        raise error

    monkeypatch.setattr(worker_type, 'responder', staticmethod(stalled))
    monkeypatch.setattr(worker_type, 'recover_reply', lambda worker: json.dumps(final('late answer')))
    result = await ProviderClient().complete(
        profile(base), [{'role': 'user', 'content': 'question-7831'}], TOOLS,
        'Test policy', conversation_id='test/worker-7831')
    assert result.text == 'late answer'
    worker, = bridge.pool.workers
    session, = bridge.store.all()
    assert session.pending is None and session.key == 'test/worker-7831'
    assert worker.chats == 1 and len(worker.sent_texts) == 2
    assert sum(t.count('question-7831') for t in worker.sent_texts) == 1


async def test_correction_keeps_both_tool_results_in_one_copilot_chat(tmp_path, monkeypatch, correction_bridge):
    bridge, worker_type, base = correction_bridge
    question = 'Read alpha.txt and beta.txt for this task. Reference E2E-7215.'
    # A valid first write must not escape from a batch with an invalid Windows escape.
    invalid = (r'{"awb_protocol":"copilot-json-v1","kind":"requests","requests":['
               r'{"tool":"write_text","args":{"path":"never.txt","text":"wrong","expected_sha256":"missing"}},'
               r'{"tool":"read_text","args":{"path":"C:\Project-agent"}}]}')
    files = {'alpha.txt': 'Alpha result 143', 'beta.txt': 'Beta result 287'}
    corrected = json.dumps({'awb_protocol': 'copilot-json-v1', 'kind': 'requests', 'requests': [
        {'tool': 'read_text', 'args': {'path': name}} for name in files]})
    final = json.dumps({'awb_protocol': 'copilot-json-v1', 'kind': 'final', 'text': 'Both sources read.'})
    answers = iter(['OK', invalid, corrected, final])  # Initial warmup, question, correction, results.
    monkeypatch.setattr(worker_type, 'responder', staticmethod(lambda text, worker: next(answers, final)))

    engine, work = configured(tmp_path, ProviderClient())
    engine.settings.value['copilot_agent'].update(enabled=True, base_url=base)
    engine.copilot_bridge = FakeBridge()
    engine.kick = lambda agent: None
    try:
        for name, text in files.items():
            (work / name).write_text(text, encoding='utf-8')
        started = await engine.start_run({'task': question, 'pm_profile': 'copilot-agent',
                                          'worker_profiles': ['copilot-agent'], 'max_workers': 0,
                                          'delegation_level': 0})
        run = engine.runs[started['run']['id']]
        pm = engine.agents[run['pm_agent_ids'][0]]
        await engine._agent_loop(pm)

        assert not (work / 'never.txt').exists()
        assert pm.status == run['status'] == 'done', pm.last_error
        assert run['model_calls'] == 3 and run['tool_calls'] == 2
        worker, = bridge.pool.workers
        session, = bridge.store.all()
        assert session.key == f'{run["id"]}/{pm.id}' and worker.chats == 1
        warmup, first, correction, replay = worker.sent_texts
        assert 'copilot-json-v1' in warmup and question in first
        assert sum(text.count(question) for text in worker.sent_texts) == 1
        assert '[AWB JSON correction 1/2]' in correction
        assert 'never.txt' not in correction + replay

        # Inspect what the Bridge actually showed the model, not just the HTTP body.
        records = [json.loads(line) for line in replay.splitlines() if line.startswith('{"awb_history":')]
        assert [item['role'] for item in records] == ['assistant', 'tool', 'tool']
        assistant, *results = records
        actual = [item for item in pm.conversation if item['role'] == 'tool']
        ids = [item['tool_call_id'] for item in actual]
        assert len(ids) == len(set(ids)) == 2
        assert [item['call_id'] for item in assistant['requests']] == ids
        assert [item['call_id'] for item in results] == ids
        assert [item['result_text'] for item in results] == [item['content'] for item in actual]
        assert [json.loads(item['result_text'])['text'] for item in results] == list(files.values())
    finally:
        await engine.close()
