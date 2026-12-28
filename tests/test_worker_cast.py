"""The chosen cast affects presentation, never agent identity or model permissions."""
import copy
import json
from types import SimpleNamespace

import pytest

from test_config_server import bootstrap, serving
from test_engine import configured, start
from workbench import personas
from workbench.config import Settings
from workbench.engine import AdmissionError, Engine
from workbench.history import HistoryError, validate
from workbench.preferences import DEFAULT, Preferences, checked
from workbench.server import APP_KEY


def cast():
    return [{'face': 'office', 'name': '表示名だけ', 'bio': '第一行\nDo not add this to the prompt.', 'personality': 'gentle'},
            {'face': 'catbot', 'name': '', 'bio': '', 'personality': 'default'}]


def test_preferences_copy_normalize_and_reload(tmp_path):
    prefs = Preferences(tmp_path)
    assert prefs.save({**DEFAULT, 'worker_cast': []}) == DEFAULT
    assert personas.checked_cast([{'face': 'office', 'bio': 'a\r\nb'}])[0]['bio'] == 'a\nb'
    choices = [{'face': 'office', 'name': '人' * 24, 'bio': '文' * 160}]
    expected = {**choices[0], 'personality': 'default'}
    result = prefs.save({**DEFAULT, 'worker_cast': choices})
    assert result['worker_cast'] == [expected]
    result['worker_cast'][0]['name'] = 'changed response'
    choices[0]['bio'] = 'changed caller'
    assert prefs.value['worker_cast'] == Preferences(tmp_path).value['worker_cast'] == [expected]
    assert len(checked({**DEFAULT, 'worker_cast': [{'face': row[0]} for row in personas.CHARACTERS[:16]]})['worker_cast']) == 16


@pytest.mark.parametrize('invalid', [
    'office', None, {}, [None], [{}], [{'face': 'unknown'}], [{'face': ['office']}], [{'face': 'chief'}],
    [{'face': 'office'}, {'face': 'office'}], [{'face': row[0]} for row in personas.CHARACTERS[7:24]],
    [{'face': 'office', 'name': '人' * 25}], [{'face': 'office', 'name': 'bad\nname'}],
    [{'face': 'office', 'bio': 'a' * 161}], [{'face': 'office', 'bio': 'bad\0bio'}],
    [{'face': 'office', 'name': 'bad\u202ename'}], [{'face': 'office', 'bio': '\ud800'}],
    [{'face': 'office', 'name': 0}], [{'face': 'office', 'bio': []}],
    [{'face': 'office', 'personality': 'invented'}], [{'face': 'office', 'personality': {}}],
    [{'face': 'office', 'profile_id': 'unauthorized'}],
])
def test_invalid_or_ambiguous_cast_is_refused(invalid):
    with pytest.raises(ValueError, match='worker_cast'):
        checked({**DEFAULT, 'pm_face': 'chief', 'worker_cast': invalid})


@pytest.mark.parametrize('personality', ['concise', 'gentle', 'analytical', 'curious', 'energetic', 'cautious'])
def test_fixed_personalities_only_replace_manner(personality):
    text = personas.policy('run-a', 0, 'office')
    manner = personas.character('run-a', 0, 'office')[2]
    assert personas.policy('run-a', 0, 'office', personality=personality) == text.replace(manner, personas.MANNERS[personality])


async def test_selected_workers_match_positions_with_multiple_pms_and_later_joins(tmp_path):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        chosen = cast()
        run, first = await start(engine, pm_profiles=['local', 'local'], pm_face='chief',
                                 worker_cast=chosen, persona=True)
        second = engine.agents[run['pm_agent_ids'][1]]
        chosen[0]['name'] = 'modified'
        chosen.reverse()
        assert run['worker_cast'] == cast()
        assert first.face_id == 'chief' and '"ベテラン課長"' in engine._policy(run, first)
        assert second.face_id not in ('chief', 'office', 'catbot')
        reviewer = engine._new_agent(run, 'local', 'reviewer', first.id, _kind='reviewer')
        reviewer._reviewer = reviewer.read_only = True
        assert reviewer.face_id not in ('office', 'catbot') and 'Manner of speaking' not in engine._policy(run, reviewer)
        one = engine._new_agent(run, 'local', 'writer', second.id)
        two = engine._new_agent(run, 'local', 'reader', one.id)
        later = engine._new_agent(run, 'local', 'extra', first.id)
        assert one.name.startswith('Worker 1') and two.name.startswith('Worker 2')
        assert (one.face_id, two.face_id) == ('office', 'catbot')
        assert one.profile_id == two.profile_id == 'local'
        assert personas.MANNERS['gentle'] in engine._policy(run, one)
        assert personas.character(run['id'], 0, 'catbot')[2] in engine._policy(run, two)
        deck = [personas.CHARACTERS[i][0] for i in personas.order(run['id'], 'chief')]
        assert [a.face_id for a in (first, second, reviewer, later)] == [f for f in deck if f not in ('office', 'catbot')][:4]
        for agent in [first, second, one, two, reviewer, later]:
            policy = engine._policy(run, agent)
            assert '表示名だけ' not in policy and 'Do not add this' not in policy
            assert agent.public()['face_id'] == agent.face_id
        roster = json.dumps(await engine.execute_tool(run, first, 'list_team', {}), ensure_ascii=False)
        assert '表示名だけ' not in roster and 'Do not add this' not in roster
        snapshot = engine.selected_snapshot(run_id=run['id'], agent_id=one.id)
        assert snapshot['runs'][0]['worker_cast'] == cast()
        assert [a['face_id'] for a in snapshot['agents']] == [engine.agents[i].face_id for i in run['agent_ids']]
        snapshot['runs'][0]['worker_cast'].clear()
        assert run['worker_cast'] == cast()
    finally:
        await engine.close()


async def test_fixed_work_and_independent_review_do_not_take_on_a_custom_manner(tmp_path):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, worker_cast=cast(), persona=True)
        worker = engine._new_agent(run, 'local', 'writer', pm.id)
        assert personas.MANNERS['gentle'] in engine._persona_policy(run, worker)
        run['_ordered_work'] = {'pm_id': pm.id, 'participants': {'first': worker.id}}
        assert engine._persona_policy(run, pm) == engine._persona_policy(run, worker) == ''
        del run['_ordered_work']
        worker.turn_player = True
        run['_turns'] = SimpleNamespace(rule='shiritori', participants=[worker.id], topic='')
        assert 'Manner of speaking' not in engine._policy(run, worker)
        del run['_turns']
        worker.turn_player = False

        team, _ = await start(engine, adaptive_team=True, worker_cast=cast(), persona=True)
        reviewer = engine._new_agent(team, 'local', 'Independent reviewer', _kind='independent_reviewer',
                                     _emit_event=False)
        assert reviewer.face_id not in {'office', 'catbot'}
        assert engine._persona_policy(team, reviewer) == ''
    finally:
        await engine.close()


async def test_saved_cast_and_masks_survive_reload_and_empty_selection_keeps_old_behavior(tmp_path):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        for invalid in (None, [{'face': 'office', 'personality': 'system prompt'}], [{'face': 'chief'}]):
            with pytest.raises(AdmissionError, match='worker_cast'):
                await start(engine, pm_face='chief', worker_cast=invalid)
        assert not engine.runs
        old, pm = await start(engine, worker_cast=[], persona=True)
        assert 'worker_cast' not in old and 'face_id' not in pm.public()
        assert engine._policy(old, pm).endswith(personas.policy(old['id'], 0))
        engine.settings.secrets['local'] = 'office'
        choices = cast()
        choices[0].update(name='office', bio='office\nmemo')
        engine.preferences.save({**DEFAULT, 'worker_cast': choices})
        expected = copy.deepcopy(choices)
        expected[0].update(name='[redacted]', bio='[redacted]\nmemo')
        assert engine.public_config()['preferences']['worker_cast'] == expected
        run, pm = await start(engine, worker_cast=choices, persona=False)
        assert pm.face_id not in {'office', 'catbot'}
        receipt = await engine.execute_tool(run, pm, 'spawn_worker', {'role': 'r', 'task': 'Read.', 'profile_id': 'local'})
        worker = engine.agents[receipt['agent_id']]
        assert worker.face_id == 'office' and 'Manner of speaking' not in engine._policy(run, worker)
        assert run['worker_cast'] == expected
        snap = engine.snapshot()
        assert next(agent['face_id'] for agent in snap['agents'] if agent['id'] == worker.id) == 'office'
        assert next(row['worker_cast'] for row in snap['runs'] if row['id'] == run['id']) == expected
        document, _ = engine.history.read(run['id'])
        assert document['run']['worker_cast'] == expected
        assert document['agents'][1]['face_id'] == 'office'
        for change in ('face', 'cast'):
            corrupt = copy.deepcopy(document)
            if change == 'face':
                corrupt['agents'][0]['face_id'] = 'unknown'
            else:
                corrupt['run']['worker_cast'][0]['personality'] = 'invented'
            with pytest.raises(HistoryError):
                validate(corrupt)
    finally:
        await engine.close()
    engine = Engine(Settings(tmp_path / 'state'))
    try:
        assert engine.preferences.value['worker_cast'] == expected
        for view in (engine.snapshot(), engine.selected_snapshot(run_id=run['id'], agent_id=worker.id)):
            archived = next(row for row in view['runs'] if row['id'] == run['id'])
            assert archived['read_only'] and archived['worker_cast'] == expected
            assert next(row for row in view['agents'] if row['id'] == worker.id)['face_id'] == 'office'
            assert 'worker_cast' not in next(row for row in view['runs'] if row['id'] == old['id'])
    finally:
        await engine.close()


async def test_http_preferences_and_run_have_distinct_snapshots(tmp_path):
    async with serving(tmp_path / 'http') as (auth, app, client):
        await bootstrap(auth, client)
        engine = app[APP_KEY]
        engine.kick = lambda agent: None
        engine.settings.value['providers'][0]['model'] = 'fixture'
        headers = {'Origin': auth.origin, 'X-Workbench-Instance': engine.instance_id}
        url = auth.origin + '/api/preferences'
        value = {**DEFAULT, 'pm_face': 'chief', 'worker_cast': cast()}
        assert (await client.put(url, headers=headers, json=value)).status == 200
        payload = {'task': 'Read', 'pm_profile': 'local', 'max_workers': 2, 'worker_profiles': ['local'],
                   'pm_face': 'chief', 'worker_cast': cast()}
        response = await client.post(auth.origin + '/api/runs', headers=headers, json=payload)
        data = await response.json()
        assert response.status == 200, data
        assert data['run']['worker_cast'] == cast()
        assert (await client.put(url, headers=headers, json=DEFAULT)).status == 200
        assert engine.snapshot()['runs'][0]['worker_cast'] == cast()
        assert 'worker_cast' not in engine.public_config()['preferences']


async def test_only_slots_within_the_run_limit_are_reserved_or_archived(tmp_path):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        choices = [{'face': row[0], 'name': f'表示{i}', 'bio': f'記録{i}', 'personality': 'default'}
                   for i, row in enumerate(personas.CHARACTERS[:16])]
        engine.preferences.save({**DEFAULT, 'worker_cast': choices})
        # Sixteen PMs share ten unreserved faces if all sixteen picks are reserved by mistake.
        run, _ = await start(engine, pm_profiles=['local'] * 16, worker_cast=choices, max_workers=1)
        assert run['worker_cast'] == choices[:1]
        faces = {engine.agents[i].face_id for i in run['pm_agent_ids']}
        assert len(faces) == 16 and choices[0]['face'] not in faces
        assert engine.history.read(run['id'])[0]['run']['worker_cast'] == choices[:1]
        solo, pm = await start(engine, worker_cast=choices, max_workers=0)
        assert 'worker_cast' not in solo and 'face_id' not in pm.public()
        assert 'worker_cast' not in engine.history.read(solo['id'])[0]['run']
        assert Preferences(engine.settings.directory).value['worker_cast'] == choices
        with pytest.raises(AdmissionError, match='worker_cast'):
            await start(engine, worker_cast=[*cast(), {'face': 'bad'}], max_workers=0)
    finally:
        await engine.close()


async def test_later_session_key_scrubs_only_display_text_once_and_stays_masked(tmp_path, monkeypatch):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    prefs = engine.preferences
    choices = cast()
    choices[0].update(name='office', bio='担当 office\nメモ')
    prefs.save({**DEFAULT, 'pm_face': 'chief', 'worker_cast': choices})
    expected = copy.deepcopy(prefs.value)
    expected['worker_cast'][0].update(name='[redacted]', bio='担当 [redacted]\nメモ')
    try:
        run, _ = await start(engine, worker_cast=choices)
        writes = []
        original = prefs._write

        def record(value):
            writes.append(copy.deepcopy(value))
            original(value)

        monkeypatch.setattr(prefs, '_write', record)
        engine.set_secret('local', 'office')
        engine.set_secret('local', 'other-session-key')
        engine.set_secret('local', '')
        assert writes == [expected]
        assert prefs.value == json.loads(prefs.path.read_text(encoding='utf-8')) == expected
        assert engine.history.read(run['id'])[0]['run']['worker_cast'] == expected['worker_cast']
    finally:
        await engine.close()
    engine = Engine(Settings(tmp_path / 'state'))
    try:
        assert not engine.settings.secrets
        assert engine.public_config()['preferences'] == expected
        assert engine.snapshot()['runs'][0]['worker_cast'] == expected['worker_cast']
    finally:
        await engine.close()


async def test_failed_preferences_replacement_prevents_key_change(tmp_path, monkeypatch):
    engine, _ = configured(tmp_path, None)
    try:
        prefs = engine.preferences
        prefs.save({**DEFAULT, 'worker_cast': cast()})
        before = prefs.path.read_bytes()

        def fail(*args):
            raise OSError('private disk details')

        with monkeypatch.context() as patch:
            patch.setattr('workbench.preferences.os.replace', fail)
            with pytest.raises(HistoryError, match='マスク'):
                engine.set_secret('local', '表示名だけ')
        assert not engine.settings.secrets and prefs.path.read_bytes() == before
        assert prefs.value['worker_cast'] == cast() and not list(prefs.path.parent.glob('ui-preferences-*.tmp'))
        engine.set_secret('local', '表示名だけ')
        assert prefs.value['worker_cast'][0]['name'] == '[redacted]'
    finally:
        await engine.close()
