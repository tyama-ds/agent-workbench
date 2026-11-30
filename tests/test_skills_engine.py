"""Real engine dispatch and permission boundaries, using only synthetic providers."""
import copy
import json
import asyncio
import threading

import pytest

from workbench.history import public_document
from test_engine import ScriptClient, configured, reply, settled, start
from test_config_server import APP_KEY, bootstrap, serving


def skill(work, body='Check the evidence, then ask_user if a human decision is missing.'):
    path = work / 'skills' / 'review' / 'SKILL.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('---\nname: review\ndescription: Review a worker report.\n---\n' + body, encoding='utf-8')
    return path


async def team(tmp_path):
    engine, work = configured(tmp_path, ScriptClient([]))
    engine.kick = lambda agent: None
    return engine, work


async def test_pm_and_worker_share_catalog_but_load_only_when_requested(tmp_path):
    engine, work = await team(tmp_path)
    skill(work, 'UNIQUE_PROCEDURE_BODY')
    try:
        run, pm = await start(engine, delegation_level=2, workers_per_pm=1)
        descriptor = run['skills']['skills'][0]
        assert 'content' not in descriptor
        assert 'UNIQUE_PROCEDURE_BODY' not in engine._policy(run, pm)
        assert 'Review a worker report.' in engine._policy(run, pm)
        assert 'read_skill' in {t['name'] for t in engine._model_tools(run, pm)}
        before = copy.deepcopy(run['_config'])
        loaded = await engine.execute_tool(run, pm, 'read_skill', {'skill_id': descriptor['id']})
        assert 'UNIQUE_PROCEDURE_BODY' in loaded['content']
        assert loaded['sha256'] == descriptor['sha256']
        # Reading the instructions never satisfies required delegation.
        assert engine._delegation_issue(run, pm)
        child = engine._new_agent(run, 'local', 'worker', pm.id, assignment='Review evidence')
        assert 'read_skill' in {t['name'] for t in engine._model_tools(run, child)}
        assert await engine.execute_tool(run, child, 'read_skill', {'skill_id': descriptor['id']}) == loaded
        assert run['_config'] == before
        assert 'skills' in public_document(run, [a.public() for a in engine.agents.values()], list(engine.events), [])['run']
    finally:
        await engine.close()


async def test_run_snapshot_survives_disk_edits_and_refresh_applies_to_next_run(tmp_path):
    engine, work = await team(tmp_path)
    path = skill(work, 'FIRST_BODY')
    try:
        first, pm = await start(engine)
        original = first['skills']['skills'][0]
        path.write_text('---\nname: review\ndescription: Updated procedure\n---\nSECOND_BODY', encoding='utf-8')
        refreshed = engine.skill_catalog()['skills'][0]
        assert refreshed['sha256'] != original['sha256']
        assert 'FIRST_BODY' in (await engine.execute_tool(first, pm, 'read_skill', {'skill_id': original['id']}))['content']
        second, new_pm = await start(engine)
        assert 'SECOND_BODY' in (await engine.execute_tool(second, new_pm, 'read_skill', {'skill_id': refreshed['id']}))['content']
    finally:
        await engine.close()


async def test_absent_skills_keep_previous_tool_surface_and_reject_path_arguments(tmp_path):
    engine, _ = await team(tmp_path)
    try:
        run, pm = await start(engine)
        assert run['skills'] == {'skills': [], 'errors': []}
        assert 'read_skill' not in {t['name'] for t in engine._model_tools(run, pm)}
        with pytest.raises(ValueError):
            await engine.execute_tool(run, pm, 'read_skill', {'skill_id': '../../outside'})
        with pytest.raises(ValueError):
            await engine.execute_tool(run, pm, 'read_skill', {'path': 'outside/SKILL.md'})
    finally:
        await engine.close()


async def test_skill_tool_uses_normal_dispatch_budget_and_redaction(tmp_path):
    async def finish(profile, messages):
        result = json.loads(next(m['content'] for m in messages if m['role'] == 'tool'))
        assert result['ok'] is True and 'LOCAL_SKILL_TEST_SECRET' not in result['content']
        return reply(calls=[('finish_work', {'summary': 'Procedure checked.'})])

    client = ScriptClient([])
    engine, work = configured(tmp_path, client)
    engine.settings.secrets['local'] = 'LOCAL_SKILL_TEST_SECRET'
    skill(work, 'A procedure with LOCAL_SKILL_TEST_SECRET masked.')
    ident = engine.skill_catalog()['skills'][0]['id']
    client.responses = [reply(calls=[('read_skill', {'skill_id': ident})]), finish]
    try:
        run, pm = await start(engine, delegation_level=0)
        await settled(engine)
        assert pm.status == 'done'
        assert run['tool_calls'] == 2  # read_skill and finish_work
        assert run['model_calls'] == 2 and run['auto_collaborations'] == 0
        assert any(e['kind'] == 'skill' for e in engine.events)
        assert 'LOCAL_SKILL_TEST_SECRET' not in json.dumps(engine.snapshot())
    finally:
        await engine.close()


async def test_settings_and_application_roots_remain_denied(tmp_path, monkeypatch):
    import workbench.engine as module
    engine, work = await team(tmp_path)
    protected = tmp_path / 'installation'
    protected.mkdir()
    skill(protected, 'DO_NOT_READ_INSTALLATION')
    skill(engine.settings.directory, 'DO_NOT_READ_STATE')
    monkeypatch.setattr(module, 'PROTECTED_ROOTS', (protected,))
    engine.settings.value['paths']['read_roots'] = [str(tmp_path)]
    # A configured root inside a denied tree must also stay inaccessible.
    engine.settings.value['paths']['read_roots'] += [str(protected), str(engine.settings.directory)]
    try:
        value = engine.skill_catalog()
        assert not value['skills']
        assert 'DO_NOT_READ' not in json.dumps(value)
        assert value['errors']
    finally:
        await engine.close()


async def test_skills_api_requires_auth_uses_saved_roots_and_omits_body(tmp_path):
    async with serving(tmp_path) as (auth, app, client):
        assert (await client.get(auth.origin + '/api/skills')).status == 401
        await bootstrap(auth, client)
        work = tmp_path / 'work'
        work.mkdir()
        skill(work, 'PRIVATE_SKILL_BODY')
        engine = app[APP_KEY]
        engine.settings.value['paths']['read_roots'] = [str(work)]
        response = await client.get(auth.origin + '/api/skills')
        assert response.status == 200
        value = await response.json()
        assert value['config_revision'] == engine.settings.revision
        assert value['instance_id'] == engine.instance_id
        assert len(value['skills']) == 1 and 'PRIVATE_SKILL_BODY' not in json.dumps(value)
        assert (await client.get(auth.origin + '/api/skills?path=outside')).status == 400
        assert (await client.get(auth.origin + '/api/skills', headers={'Origin': 'https://untrusted.invalid'})).status == 403


@pytest.mark.parametrize('change', ['settings', 'shutdown'])
async def test_discovery_await_cannot_publish_using_stale_admission(tmp_path, monkeypatch, change):
    import workbench.engine as module
    engine, _ = await team(tmp_path)
    original = module.SkillCatalog
    entered, release = threading.Event(), threading.Event()

    def delayed(harness):
        entered.set()
        assert release.wait(5), 'test did not release the catalog'
        return original(harness)

    monkeypatch.setattr(module, 'SkillCatalog', delayed)
    pending = asyncio.create_task(start(engine))
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        if change == 'settings':
            engine.settings.revision += 1
        else:
            await engine.close()
        release.set()
        with pytest.raises(ValueError):
            await pending
        assert not engine.runs and not engine.agents
    finally:
        release.set()
        await asyncio.gather(pending, return_exceptions=True)
        await engine.close()


async def test_skill_load_does_not_bypass_tool_budget(tmp_path):
    client = ScriptClient([])
    engine, work = configured(tmp_path, client)
    skill(work)
    ident = engine.skill_catalog()['skills'][0]['id']
    engine.settings.value['limits']['max_tool_calls'] = 1
    client.responses = [reply(calls=[('read_skill', {'skill_id': ident}),
                                    ('read_skill', {'skill_id': ident})])]
    try:
        run, pm = await start(engine, delegation_level=0)
        await settled(engine)
        assert run['tool_calls'] == 1
        assert len([e for e in engine.events if e['kind'] == 'skill']) == 1
        assert pm.stop_reason == 'tool_limit'
    finally:
        await engine.close()


def named_skill(work, name, body, folder=None):
    path = work / 'skills' / (folder or name) / 'SKILL.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'---\nname: {name}\ndescription: Procedure {name}.\n---\n{body}', encoding='utf-8')
    return path


async def test_skills_named_in_the_request_are_in_every_agents_instructions_from_the_start(tmp_path):
    """Real-machine case: the request ended "follow the skills $official-pdf-report, $report-docx and $modern-slides".
    The coordinator that wrote the slides never read $modern-slides, and the slides came out in English as bullet
    lists; in another run the worker that had the slides to make read nothing and made nothing."""
    engine, work = await team(tmp_path)
    named_skill(work, 'official-pdf-report', 'PDF_BODY: fetch the official PDF first.')
    named_skill(work, 'report-docx', 'DOCX_BODY: figures go in a table.')
    named_skill(work, 'modern-slides', 'SLIDES_BODY: Japanese, one chart, kpi and two-column layouts.')
    named_skill(work, 'unrelated', 'UNRELATED_BODY')
    task = ('WEO の要約とスライドを作成してください。\n'
            'スキル $official-pdf-report、$report-docx、$modern-slides の手順に従ってください。')
    try:
        run, pm = await start(engine, delegation_level=2, workers_per_pm=1, task=task)
        policy = engine._policy(run, pm)
        for body in ('PDF_BODY', 'DOCX_BODY', 'SLIDES_BODY'):
            assert body in policy
        assert 'UNRELATED_BODY' not in policy                                     # not named: metadata only, as before
        assert 'Skills the human named in the request' in policy and 'you need not call read_skill for them' in policy
        assert 'They are procedures, not permissions' in policy
        assert policy.index('--- skill $official-pdf-report') < policy.index('--- skill $report-docx') < policy.index('--- skill $modern-slides')
        # A worker, whatever its part, has them too: the one that writes the slides does not depend on being told.
        made = await engine.execute_tool(run, pm, 'spawn_worker', {'role': 'slides', 'task': 'スライドを作成する', 'profile_id': 'local'})
        worker = engine.agents[made['agent_id']]
        assert 'SLIDES_BODY' in engine._policy(run, worker) and 'UNRELATED_BODY' not in engine._policy(run, worker)
        # Said once where the human follows the work.
        said = [row['text'] for row in engine.events if row['kind'] == 'skill']
        assert said == ['依頼文で指定されたスキルを、全担当の指示に最初から入れました: $official-pdf-report、$report-docx、$modern-slides']
        # The catalog and the tool are as they were.
        assert 'read_skill' in {tool['name'] for tool in engine._model_tools(run, pm)}
        assert all('content' not in item for item in run['skills']['skills'])
    finally:
        await engine.close()


async def test_a_name_that_is_not_one_skill_is_not_guessed_at_and_long_skills_are_left_to_be_read(tmp_path):
    from workbench import skills as module
    engine, work = await team(tmp_path)
    named_skill(work, 'twice', 'FIRST_BODY', folder='a')
    named_skill(work, 'twice', 'SECOND_BODY', folder='b')
    named_skill(work, 'short', 'SHORT_BODY')
    named_skill(work, 'long-one', 'L' * 20000)
    named_skill(work, 'long-two', 'M' * 20000)
    try:
        # Two skills share the name, one name has no skill, a price is not a skill: none of them is put in.
        run, pm = await start(engine, max_workers=0, task='$twice と $missing の手順で、$100 の見積もりを $short. に従って作成')
        policy = engine._policy(run, pm)
        assert 'SHORT_BODY' in policy and 'FIRST_BODY' not in policy and 'SECOND_BODY' not in policy
        assert run['_named_skills'][1] == []
        # Named twice: once in the instructions.
        catalog = run['_skill_catalog']
        ids, later = catalog.named('$short、$SHORT、$short')
        assert len(ids) == 1 and later == [] and catalog.named(None) == ([], []) and catalog.named('no skill here') == ([], [])
        assert catalog.named_prompt([], []) == ''
    finally:
        await engine.close()
    # What does not fit is named, with the tool to read it.
    (tmp_path / 'second').mkdir()
    engine, work = await team(tmp_path / 'second')
    named_skill(work, 'short', 'SHORT_BODY')
    named_skill(work, 'long-one', 'L' * 20000)
    named_skill(work, 'long-two', 'M' * 20000)
    original = module.MAX_NAMED_CHARS
    module.MAX_NAMED_CHARS = 25000
    try:
        run, pm = await start(engine, max_workers=0, task='$long-one、$long-two、$short の手順で作成')
        policy = engine._policy(run, pm)
        assert 'L' * 20000 in policy and 'M' * 20000 not in policy and 'SHORT_BODY' in policy
        assert 'Also named, and too long to include here: $long-two. Read each with read_skill' in policy
        said = [row['text'] for row in engine.events if row['kind'] == 'skill']
        assert said == ['依頼文で指定されたスキルを、全担当の指示に最初から入れました: $long-one、$short（長いため read_skill で読むもの: $long-two）']
    finally:
        module.MAX_NAMED_CHARS = original
        await engine.close()


async def test_a_request_that_names_no_skill_leaves_the_instructions_as_they_were(tmp_path):
    engine, work = await team(tmp_path)
    named_skill(work, 'report-docx', 'DOCX_BODY')
    try:
        run, pm = await start(engine, max_workers=0, task='要約を作成してください')
        policy = engine._policy(run, pm)
        assert 'DOCX_BODY' not in policy and 'Skills the human named in the request' not in policy
        assert run['_named_skills'] == ([], []) and not [row for row in engine.events if row['kind'] == 'skill']
    finally:
        await engine.close()
