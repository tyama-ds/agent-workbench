import asyncio
import pytest
from test_engine import configured, start
from test_plan_people import SEQUENCE

pytestmark = pytest.mark.plan


async def test_no_impossible_single_slot(tmp_path):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        with pytest.raises(ValueError, match='2人'):
            await start(engine, delegation_level=2, max_workers=1, workers_per_pm=1)
        assert not engine.runs
    finally:
        await engine.close()


SOLO = {'shape': 'solo', 'reason': '自分で処理'}


async def test_team_request(tmp_path):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, task='2人で分担して調査して。要点を表に整理して。', delegation_level=1)
        with pytest.raises(ValueError, match='solo'):
            await engine.execute_tool(run, pm, 'plan_work', SOLO)
        assert pm.plan is None
        assert 'solo' not in engine._model_tools(run, pm)[0]['parameters']['properties']['shape']['enum']
        assert 'spawn them together' not in engine._policy(run, pm)
        result = await engine.execute_tool(run, pm, 'plan_work', SEQUENCE)
        ids = [w['agent_id'] for w in result['workers']]
        assert len(set(ids)) == 2 and list(engine.agents[ids[1]].depends_on) == [ids[0]]
        with pytest.raises(ValueError):
            await asyncio.wait_for(engine.execute_tool(run, pm, 'plan_work', SEQUENCE), 1)
        assert len(run['agent_ids']) == 3
        other, agent = await start(engine, task='顧客2人の意見を整理して', delegation_level=1)
        assert 'solo' in engine._model_tools(other, agent)[0]['parameters']['properties']['shape']['enum']
        assert (await engine.execute_tool(other, agent, 'plan_work', SOLO))['ok']
    finally:
        await engine.close()


TEAM = '2人で分担して調査して。要点を表に整理して。'


@pytest.mark.parametrize('changes, promoted', [
    ({}, True),
    ({'task': '２人で分担して、確認して'}, True),
    ({'task': '二人で分担して：確認して'}, True),
    ({'task': '顧客2人の意見を整理して'}, False),
    ({'task': '例：' + TEAM}, False),
    ({'task': '2人で分担してはいけない'}, False),
    ({'task': '3人で分担して調査して'}, False),
    ({'delegation_level': 0}, False),
    ({'delegation_level': 2}, False),
    ({'max_workers': 1}, False),
    ({'max_workers': 3}, False),
    ({'pm_profiles': ['local', 'local']}, False),
    ({'adaptive_team': True}, False),
    ({'ordered_reference': {'schema_version': 1, 'label': 'fixture', 'source_note': 'test',
                            'entries': [{'id': 'a', 'value': '猫', 'meaning': 'cat'}]}}, False),
    ({'worker_profiles': ['other']}, False),
    ({'worker_profiles': ['local', 'other']}, False),
    ({'pm_profiles': ['remote'], 'worker_profiles': ['remote']}, False),
    ({'worker_profiles': ['remote']}, False),
])
async def test_team_trigger_isolation(tmp_path, changes, promoted):
    engine, _ = configured(tmp_path, None)
    engine.kick = lambda agent: None
    engine.settings.key = lambda profile: 'fixture-key'
    providers = engine.settings.value['providers']
    providers.extend([dict(providers[0], id='other', base_url='http://127.0.0.1:9123/v1'),
                      dict(providers[0], id='remote', kind='openai', base_url='https://example.invalid/v1')])
    payload = {'task': TEAM, 'pm_profiles': ['local'], 'worker_profiles': ['local'],
               'max_workers': 2, 'delegation_level': 1, 'workers_per_pm': 1,
               'max_delegation_depth': 1, **changes}
    try:
        preview = engine.preflight(payload)
        assert preview['can_start'] and not engine.runs
        result = await engine.start_run(payload)
        run = engine.runs[result['run']['id']]
        expected = {key: payload[key] for key in ('delegation_level', 'workers_per_pm', 'max_delegation_depth')}
        if promoted:
            expected.update(delegation_level=2, workers_per_pm=2)
        assert {key: run[key] for key in expected} == expected
        assert preview['orchestration'] == expected
        assert run['pm_profiles'] == payload['pm_profiles']
        assert run['worker_profiles'] == payload['worker_profiles']
        assert {d['profile_id'] for d in preview['destinations']} == set(run['pm_profiles'] + run['worker_profiles'])
    finally:
        await engine.close()


async def test_promoted_team_finishes_with_two_approved_reports(tmp_path):
    from test_engine import reply, settled

    class Client:
        async def complete(self, profile, messages, tools, system, limits, *, conversation_id=None):
            agent = engine.agents[conversation_id.split('/')[-1]]
            if agent.parent_id:
                summary = 'Table: A=7' if agent.depends_on else 'Source: A=7'
                return reply(calls=[('finish_work', {'summary': summary})])
            if agent.plan is None:
                return reply(calls=[('plan_work', SEQUENCE)])
            calls = [('review_worker_report', {'worker_id': ident, 'result_revision': revision,
                      'decision': 'accept', 'feedback': 'Checked the assigned evidence for A=7.'})
                     for ident, revision in agent.worker_report_consumed.items()
                     if ident not in agent.worker_report_reviews]
            if len(agent.worker_report_consumed) == 2:
                calls.append(('finish_work', {'summary': 'Integrated: source and table agree on A=7'}))
            else:
                calls.append(('wait_for_workers', {}))
            return reply(calls=calls)

    engine, _ = configured(tmp_path, Client())
    try:
        run, pm = await start(engine, task=TEAM, delegation_level=1, workers_per_pm=1)
        await settled(engine)
        assert (run['delegation_level'], run['workers_per_pm']) == (2, 2)
        children = [a for a in engine.agents.values() if a.parent_id == pm.id]
        assert len(children) == 2 and all(a.status == 'done' for a in children)
        assert {a.results[-1]['text'] for a in children} == {'Source: A=7', 'Table: A=7'}
        revisions = {a.id: a.result_revision for a in children}
        assert pm.worker_report_consumed == revisions == {a.id: a.finished_revision for a in children}
        assert pm.worker_report_reviews == {
            ident: {'result_revision': rev, 'decision': 'accept'} for ident, rev in revisions.items()}
        assert run['status'] == pm.status == 'done'
        assert pm.results[-1]['source'] == 'finish_work'
        assert pm.results[-1]['text'] == 'Integrated: source and table agree on A=7'
    finally:
        await engine.close()
