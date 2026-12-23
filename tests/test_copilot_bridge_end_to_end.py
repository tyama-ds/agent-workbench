"""The engine against the real copilot-bridge code, with a stand-in for the Copilot window.

Real-machine case: with Copilot as the coordinator and two Copilot workers, nearly every exchange began a new
Copilot chat, and the instructions (about 25,000 characters) were sent again in full whenever one line of them
changed. The talk was not carried over. Two causes, both in the bridge: two windows for three conversations, and
"the instructions changed" answered by sending all of them.

This test needs the bridge's folder beside this repository (for_eigyo/copilot-bridge, where the application
itself looks for it). Where it is absent (the CI of this repository), the test is skipped; the bridge's own
tests cover both mechanisms there.
"""
import asyncio
import json
import os
import sys
import threading
from pathlib import Path

import pytest

from workbench.providers import ProviderClient
from test_copilot_agent_config_engine import FakeBridge
from test_engine import configured

ROOT = Path(__file__).resolve().parents[1]
EXPLICIT_BRIDGE = os.environ.get('AWB_TEST_COPILOT_BRIDGE')
CANDIDATES = [Path(EXPLICIT_BRIDGE)] if EXPLICIT_BRIDGE else [
    ROOT.parent / 'copilot-bridge', ROOT.parent / 'for_eigyo' / 'copilot-bridge',
    ROOT.parent / 'for-eigyo' / 'copilot-bridge']
BRIDGE = next((path for path in CANDIDATES
               if (path / 'server.py').is_file() and (path / 'bridge' / 'instdiff.py').is_file()), None)
pytestmark = pytest.mark.skipif(BRIDGE is None, reason='copilot-bridge 0.1.2 or later is not beside this repository')


def request(tool, **args):
    return json.dumps({'awb_protocol': 'copilot-json-v1', 'kind': 'requests', 'requests': [{'tool': tool, 'args': args}]})


def final(text):
    return json.dumps({'awb_protocol': 'copilot-json-v1', 'kind': 'final', 'text': text})


async def test_three_copilot_conversations_keep_their_chats_and_their_instructions_are_not_sent_again(tmp_path):
    sys.path.insert(0, str(BRIDGE))
    try:
        import server as bridge_server
        from bridge.config import Config
        from bridge.fake import FakeWorker, default_responder
    finally:
        sys.path.remove(str(BRIDGE))
    bridge = bridge_server.Bridge(Config(backend='fake', windows=2, max_windows=6, port=0, log_dir=''))
    bridge.start()
    records = []
    bridge._log = lambda record, session=None: records.append({**record, 'key': session.key if session else None})
    httpd = bridge_server.ThreadingHTTPServer(('127.0.0.1', 0), bridge_server.make_handler(bridge))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    turns, order = {}, []

    def copilot(text, worker):
        """The first conversation is the coordinator: two workers, a wait, then looks at the team. Workers look and finish."""
        conversation = worker.session_id
        if conversation not in order:
            order.append(conversation)
        if not text.lstrip().startswith('<assistant>') and 'awb_history' not in text[-3000:]:
            return 'OK'                                   # the rules sent first, or one part of a long message
        turns[conversation] = turn = turns.get(conversation, 0) + 1
        if conversation == order[0] and turn <= 2:
            return request('spawn_worker', task=f'Say hello {turn}', role='researcher', profile_id='copilot-agent')
        if conversation == order[0] and turn == 3:
            return request('wait_for_workers')
        return request('list_team') if turn <= 6 else final('done')

    FakeWorker.responder = staticmethod(copilot)
    engine, _ = configured(tmp_path, ProviderClient())
    engine.settings.value['copilot_agent']['enabled'] = True
    engine.settings.value['copilot_agent']['base_url'] = f'http://127.0.0.1:{httpd.server_address[1]}/v1'
    engine.copilot_bridge = FakeBridge(ready=True)
    try:
        started = await engine.start_run({'task': 'Perform assigned work', 'pm_profile': 'copilot-agent',
                                          'worker_profiles': ['copilot-agent'], 'max_workers': 2})
        run = engine.runs[started['run']['id']]
        for _ in range(600):
            await asyncio.sleep(.05)
            if run['status'] != 'running' and not any(a.task and not a.task.done() for a in engine.agents.values()):
                break
        assert run['status'] == 'done', [(agent.name, agent.status, agent.last_error) for agent in engine.agents.values()]
        conversations = {record['key'] for record in records}
        assert len(conversations) == 3 and len(records) >= 15
        # One Copilot chat for each conversation, from its first request to its last: none was begun again.
        assert [record['fresh_reason'] for record in records if record['fresh']] == ['最初の要求'] * 3
        assert sorted(worker.chats for worker in bridge.pool.workers) == [1, 1, 1]      # two windows grew to three
        # The instructions changed on the way (a worker joined, an operation left the list): only that was sent.
        changed = [record for record in records if record.get('instructions_updated')]
        assert changed and all('【指示の一部が変わりました】' in record['sent'] for record in changed)
        assert max(len(record['sent']) for record in records if not record['fresh']) < 6000
    finally:
        await engine.close()
        httpd.shutdown()
        httpd.server_close()
        FakeWorker.responder = staticmethod(default_responder)
        for name in [name for name in sys.modules if name == 'server' or name == 'bridge' or name.startswith('bridge.')]:
            sys.modules.pop(name, None)
