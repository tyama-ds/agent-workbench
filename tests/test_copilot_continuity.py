"""What is sent to the Copilot bridge stays the same from call to call, and the coordinator's face can be chosen.

Real-machine case: with the Copilot bridge the work went round in a loop. The bridge continues a Copilot
conversation only while what it was sent before still stands at the head of the next request. The live budget
note, whose numbers change with every call, was written into the instructions on this route, so every call was
"another conversation": a new chat window each time, and the history sent again cut down to almost nothing.
"""
import asyncio
import json

import pytest

from workbench import personas
from workbench.copilot_protocol import request_parts
from workbench.engine import AdmissionError
from workbench.preferences import Preferences, checked
from workbench.providers import _request_payload
from test_cockpit_frontend import check
from test_engine import configured, start
from test_frontend import APP, HTML

COPILOT = {'id': 'copilot-agent', 'kind': 'local', '_copilot_agent': True, 'model': 'm'}
TOOLS = [{'name': 'list_team', 'description': 'd', 'parameters': {'type': 'object', 'properties': {}, 'required': [], 'additionalProperties': False}}]


async def test_no_value_that_changes_with_every_call_is_sent_to_the_bridge(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine)
        local = {'id': 'local', 'kind': 'local', 'model': 'm'}
        first = engine._live_note(run, local)
        run['model_calls'] += 1
        assert first and engine._live_note(run, local) != first              # other routes: the note, after the history
        assert engine._live_note(run, COPILOT) == ''                          # the bridge: none
        messages = [{'role': 'user', 'content': 'task'}]
        payloads = []
        for _ in range(2):
            run['model_calls'] += 1
            profile = {**COPILOT, '_live_note': engine._live_note(run, COPILOT)}
            payloads.append(_request_payload('local', 'm', profile, messages, TOOLS, engine._policy(run, pm), 100))
        assert payloads[0]['messages'] == payloads[1]['messages']             # byte for byte the same request
        assert payloads[0]['messages'][0]['role'] == 'system' and 'live shared budget' not in json.dumps(payloads[0])
        assert payloads[0]['messages'] == request_parts(messages, TOOLS, engine._policy(run, pm))['messages']
    finally:
        await engine.close()


def test_the_chosen_character_comes_first_and_the_others_keep_their_order():
    for run in ('run-a', 'r-3e21983ed0285f4d', '日本語の作業'):
        dealt = personas.order(run)
        for ident, _, _ in (personas.CHARACTERS[0], personas.CHARACTERS[7], personas.CHARACTERS[25]):
            chosen = next(index for index, row in enumerate(personas.CHARACTERS) if row[0] == ident)
            order = personas.order(run, ident)
            assert order[0] == chosen and order[1:] == [index for index in dealt if index != chosen]
            assert personas.character(run, 0, ident)[0] == ident and f'"{personas.CHARACTERS[chosen][1]}"' in personas.policy(run, 0, ident)
        assert personas.order(run, '') == dealt == personas.order(run, 'nobody')     # no choice, or an unknown id: as dealt
    assert personas.known('chief') and not personas.known('nobody') and not personas.known('') and not personas.known(3)
    expected = {run: {first: personas.order(run, first) for first in ('', 'chief', 'catbot')} for run in ('run-a', 'r-96249bac2abddce2')}
    check('const expected=' + json.dumps(expected, ensure_ascii=False) + r''';
for(const [run,orders] of Object.entries(expected))for(const [first,order] of Object.entries(orders))assert.deepEqual(faceOrder(run,first),order,run+'/'+first);
''')


async def test_the_work_starts_with_the_face_the_human_chose_for_its_coordinator(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, pm_face='chief', max_workers=1, persona=True)
        assert run['pm_face'] == 'chief' and '"ベテラン課長"' in engine._policy(run, pm)
        spawned = await engine.execute_tool(run, pm, 'spawn_worker', {'role': 'r', 'task': 'Read.', 'profile_id': 'local'})
        worker = engine.agents[spawned['agent_id']]
        assert '"ベテラン課長"' not in engine._policy(run, worker)                 # nobody else gets the coordinator's face
        assert personas.character(run['id'], 1, 'chief')[1] in engine._policy(run, worker)
        plain, other = await start(engine, persona=True)
        assert plain['pm_face'] == '' and personas.character(plain['id'], 0)[1] in engine._policy(plain, other)
        for bad in ('nobody', 3, ['chief']):
            with pytest.raises(AdmissionError):
                await start(engine, pm_face=bad)
    finally:
        await engine.close()


def test_the_choice_is_kept_with_the_other_screen_preferences(tmp_path):
    kept = Preferences(tmp_path)
    assert kept.save({'face_style': 'real', 'face_anime': False, 'pm_face': 'chief'}) == {'face_style': 'real', 'face_anime': False, 'pm_face': 'chief'}
    assert Preferences(tmp_path).value == {'face_style': 'real', 'face_anime': False, 'pm_face': 'chief'}
    assert checked({'face_style': 'real', 'face_anime': False, 'pm_face': ''}) == {'face_style': 'real', 'face_anime': False}
    for bad in ('Chief!', 3, 'x' * 30):
        with pytest.raises(ValueError):
            checked({'face_style': 'real', 'face_anime': False, 'pm_face': bad})


def test_the_start_screen_offers_the_faces_and_sends_the_choice():
    assert '<select id="pmFaceSelect" aria-describedby="pmFaceHelp"><option value="" selected>おまかせ（作業ごとに変わります）</option></select>' in HTML
    assert "payload.pm_face=$('pmFaceSelect').value" in APP
    check(r'''
// The face of the run's coordinator is the one the run carries; the others are dealt behind it.
seedSelection();const run=getRun(),agents=ui.state.agents.filter(agent=>agent.run_id===run.id);
const dealt=agents.map(agent=>agentFace(agent).id);
run.pm_face='catbot';
const chosen=agents.map(agent=>agentFace(agent).id);
assert.equal(chosen[0],'catbot');assert.equal(new Set(chosen).size,chosen.length,'nobody shares the face');
assert.deepEqual(chosen.slice(1),FACES.map((_,index)=>index).length?faceOrder(run.id,'catbot').slice(1,chosen.length).map(index=>FACES[index].id):[]);
run.pm_face='';assert.deepEqual(agents.map(agent=>agentFace(agent).id),dealt);
// What was saved is taken over, and a change is saved with the other preferences.
applyFacePreferences({face_style:'real',face_anime:false,pm_face:'chief'});assert.equal(ui.pmFace,'chief');
applyFacePreferences({face_style:'real',face_anime:false,pm_face:'nobody'});assert.equal(ui.pmFace,'');
const sent=[];api=async(path,options)=>{sent.push([path,options.method,options.body]);return {ok:true};};
ui.faceStyle='real';ui.faceAnime=false;ui.pmFace='chief';await saveFacePreferences();
ui.pmFace='';await saveFacePreferences();
assert.deepEqual(sent,[['/api/preferences','PUT',{face_style:'real',face_anime:false,pm_face:'chief'}],['/api/preferences','PUT',{face_style:'real',face_anime:false}]]);
''')


# --- the chats on Copilot's side are deleted when a work ends or is stopped, not after an error ---------------

async def settle(engine, run):
    engine._copilot_chats_settle(run)
    for _ in range(50):
        if not engine._copilot_closing:
            break
        await asyncio.sleep(.01)


async def test_a_work_that_ended_or_was_stopped_has_its_copilot_chats_deleted_but_not_after_an_error(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    asked = []

    async def close_conversations(config, prefix, keep=()):
        asked.append(prefix)
        return {'sessions': 2, 'deleted': 1, 'kept': 0, 'not_deleted': 1}
    engine.copilot_bridge.close_conversations = close_conversations
    try:
        run, pm = await start(engine)
        run['status'] = 'done'
        await settle(engine, run)
        assert asked == []                                         # no agent of this work uses Copilot
        pm.profile_id = 'copilot-agent'
        for status in ('running', 'waiting', 'error'):             # not ended: nothing is deleted
            run['status'] = status
            await settle(engine, run)
        assert asked == []
        run['status'] = 'done'
        await settle(engine, run)
        assert asked == [run['id'] + '/']
        assert any('Copilot 側の会話を片づけました: 削除 1 件、削除できず 1 件' in row['text'] for row in pm.logs if row['kind'] == 'notice')
        await settle(engine, run)
        assert len(asked) == 1                                     # once for what was said so far
        run['model_calls'] += 1                                    # the human wrote again and the work ended again
        await settle(engine, run)
        assert len(asked) == 2
        # Ended with an error: the chats are kept for the analysis of the error.
        run['model_calls'] += 1
        pm.last_error = 'Provider returned HTTP 500; response body withheld'
        for status in ('done', 'incomplete', 'stopped'):
            run['status'] = status
            await settle(engine, run)
        assert len(asked) == 2
        pm.last_error = ''
        run['status'] = 'stopped'                                  # stopped by the human: deleted
        await settle(engine, run)
        assert len(asked) == 3
    finally:
        await engine.close()


async def test_the_request_to_the_bridge_returns_counts_only_and_fails_quietly(monkeypatch):
    from aiohttp import web
    from workbench.copilot_bridge import CopilotBridgeManager
    from test_web_phase9 import http_server
    seen = []

    async def handler(request):
        if request.path != '/v1/conversations/close':
            return web.Response(status=404)
        seen.append(await request.json())
        return web.json_response({'ok': True, 'sessions': 3, 'deleted': 2, 'kept': 1,
                                  'not_deleted': [{'session': 's1', 'reason': 'SECRET TEXT OF THE BRIDGE'}]})
    import tempfile
    manager = CopilotBridgeManager(tempfile.mkdtemp())
    async with http_server(handler) as port:
        config = {'enabled': True, 'base_url': f'http://127.0.0.1:{port}/v1', 'model': 'copilot', 'startup_timeout_seconds': 600}
        result = await manager.close_conversations(config, 'r-0123456789abcdef/', keep=['r-0123456789abcdef/a-1'])
        assert result == {'sessions': 3, 'deleted': 2, 'kept': 1, 'not_deleted': 1}        # counts; never the bridge's words
        assert seen == [{'prefix': 'r-0123456789abcdef/', 'keep': ['r-0123456789abcdef/a-1']}]
        assert await manager.close_conversations({**config, 'enabled': False}, 'r-0123456789abcdef/') is None
        assert await manager.close_conversations(config, 'r-') is None and len(seen) == 1   # no prefix: nothing is asked
    async def unknown(request):
        return web.Response(status=404)
    async with http_server(unknown) as port:                                               # an older bridge
        config = {'enabled': True, 'base_url': f'http://127.0.0.1:{port}/v1', 'model': 'copilot', 'startup_timeout_seconds': 600}
        assert await manager.close_conversations(config, 'r-0123456789abcdef/') is None
    config = {'enabled': True, 'base_url': 'http://127.0.0.1:9/v1', 'model': 'copilot', 'startup_timeout_seconds': 600}
    assert await manager.close_conversations(config, 'r-0123456789abcdef/') is None       # nobody there
