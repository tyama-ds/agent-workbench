"""The number of people a request names, the coordinator's part, and who watches the coordinator.

Real-machine case: "5人でしりとりして" ran with three participants, every time. The limit of workers was three;
the application told the coordinator to plan three or to ask the human, and it planned three. Which of the two
gives way, the limit or the request, is the human's decision: the application asks.
"""
import asyncio

import pytest

from workbench.turn_engine import COORDINATOR_NOTICE_AT, people_named
from test_phase7_frontend import check_settings
from test_engine import configured, start
from test_human_fetch import waiting

TASK = '5人でしりとりして。3周は回して。'
PLAN = {'shape': 'turns', 'reason': '', 'turns': {'participants': 5, 'rounds': 3, 'rule': 'shiritori'}}
SEQUENCE = {'shape': 'sequence', 'reason': '', 'assignments': [
    {'key': 'a', 'role': '調査', 'goal': '対象の資料を読んで要点を出す', 'deliverable': '要点', 'acceptance': '出典つき'},
    {'key': 'b', 'role': '整理', 'goal': '要点を表に整理して確認する', 'deliverable': '表', 'acceptance': '全件', 'depends_on': ['a']}]}


def fewer(count):
    return {**PLAN, 'turns': {**PLAN['turns'], 'participants': count}}


def test_the_people_a_request_names():
    assert people_named('5人でしりとりして', turns=True) == 5 and people_named('５人雇って、みんなでしりとり', turns=True) == 5
    assert people_named('三人で議論して', turns=True) == 3 and people_named('Play a word chain with 4 players', turns=True) == 4
    assert people_named('しりとりして', turns=True) == 0 and people_named('1人でしりとり', turns=True) == 0
    # Outside turn-taking work, "N人" is the team only where the wording says so.
    assert people_named('顧客5人のインタビューをまとめて', turns=False) == 0
    assert people_named('5人で分担して調査して', turns=False) == 5 and people_named('4人体制で進めて', turns=False) == 4
    assert people_named('20人でしりとり', turns=True) == 0            # more than the application can run


@pytest.mark.plan
async def test_the_human_is_asked_to_raise_the_limit_and_the_work_runs_with_the_number_named(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, task=TASK, max_workers=3)
        call = asyncio.create_task(engine.execute_tool(run, pm, 'plan_work', PLAN))
        asked = await waiting(pm)
        assert asked['tool'] == 'raise_workers' and len(run['agent_ids']) == 1
        assert asked['summary'].startswith('依頼文に「5人」とありますが、この作業の作業者の上限は 3 人です。')
        assert '承認: この作業に限り、上限を 5 人に上げて' in asked['summary'] and '設定は変わりません' in asked['summary']
        engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'approve'})
        accepted = await call
        assert accepted['ok'] and len(accepted['participants']) == 5 and run['max_workers'] == 5
        assert engine.settings.value['limits']['max_workers'] == 3               # the setting is not touched by this
        said = [row['text'] for row in engine.events if row['kind'] == 'plan']
        assert '人の承認により、この作業の作業者の上限を 3 人から 5 人に上げました（設定は変わりません）' in said
        assert engine._people_footer(run) == ''
    finally:
        await engine.close()


@pytest.mark.plan
async def test_a_limit_that_stays_is_said_in_the_result_and_nobody_is_asked_twice(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, task=TASK, max_workers=3)
        # The coordinator plans three from the start: the human is asked all the same.
        call = asyncio.create_task(engine.execute_tool(run, pm, 'plan_work', fewer(3)))
        asked = await waiting(pm)
        assert asked['tool'] == 'raise_workers'
        engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'reject'})
        accepted = await call
        assert accepted['ok'] and len(accepted['participants']) == 3 and run['max_workers'] == 3 and pm.approval is None
        assert engine._people_footer(run) == ('\n\n【アプリの確認】依頼文は「5人」ですが、この作業は 3 人で実施しました'
                                              '（作業者の上限は 3 人で、上限を上げる確認が却下されたため）。')
        assert any('上限を上げる確認が却下されました' in row['text'] for row in engine.events if row['kind'] == 'plan')
    finally:
        await engine.close()
    (tmp_path / 'second').mkdir()
    engine, work = configured(tmp_path / 'second', None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, task=TASK, max_workers=3)
        call = asyncio.create_task(engine.execute_tool(run, pm, 'plan_work', PLAN))
        asked = await waiting(pm)
        engine.resolve_approval(pm.id, {'approval_id': asked['id'], 'decision': 'reject'})
        with pytest.raises(ValueError, match='上限は3人のままです（人に確認しましたが、上げられませんでした）。participants を3にして'):
            await call
        accepted = await engine.execute_tool(run, pm, 'plan_work', fewer(3))        # nobody is asked again
        assert accepted['ok'] and pm.approval is None
        # Nobody answers: the same, and the result says that.
        (tmp_path / 'third').mkdir()
    finally:
        await engine.close()
    engine, work = configured(tmp_path / 'third', None)
    engine.kick = lambda agent: None
    try:
        type(engine).PEOPLE_ANSWER_SECONDS, kept = .05, type(engine).PEOPLE_ANSWER_SECONDS
        run, pm = await start(engine, task=TASK, max_workers=3)
        accepted = await engine.execute_tool(run, pm, 'plan_work', fewer(3))
        assert accepted['ok'] and '上限を上げる確認に応答がなかったため' in engine._people_footer(run)
    finally:
        type(engine).PEOPLE_ANSWER_SECONDS = kept
        await engine.close()


@pytest.mark.plan
async def test_a_plan_with_fewer_people_than_the_request_names_is_sent_back_once(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        engine.settings.value['limits']['max_workers'] = 6
        run, pm = await start(engine, task=TASK, max_workers=6)
        with pytest.raises(ValueError, match='依頼文は「5人」です。participants を 5 にしてください'):
            await engine.execute_tool(run, pm, 'plan_work', fewer(3))
        assert pm.approval is None and pm.plan is None and len(run['agent_ids']) == 1
        # Said once: a coordinator that plans three again (with its reason) is taken at its word, and the result says so.
        accepted = await engine.execute_tool(run, pm, 'plan_work', fewer(3))
        assert accepted['ok'] and 'この作業は 3 人で実施しました（PM の計画による' in engine._people_footer(run)
    finally:
        await engine.close()
    (tmp_path / 'second').mkdir()
    engine, work = configured(tmp_path / 'second', None)
    engine.kick = lambda agent: None
    try:
        engine.settings.value['limits']['max_workers'] = 6
        run, pm = await start(engine, task=TASK, max_workers=6)
        accepted = await engine.execute_tool(run, pm, 'plan_work', PLAN)
        assert accepted['ok'] and len(accepted['participants']) == 5 and engine._people_footer(run) == '' and pm.approval is None
    finally:
        await engine.close()


@pytest.mark.plan
async def test_where_delegation_is_required_the_application_creates_the_workers_of_the_plan(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, task='資料を調べて表にまとめて', max_workers=3, delegation_level=2, workers_per_pm=3)
        with pytest.raises(ValueError, match='solo は選べません'):
            await engine.execute_tool(run, pm, 'plan_work', {'shape': 'solo', 'reason': '自分でやる'})
        accepted = await engine.execute_tool(run, pm, 'plan_work', SEQUENCE)
        assert accepted['ok'] and [row['key'] for row in accepted['workers']] == ['a', 'b'] and 'not_created' not in accepted
        assert 'The application created one worker per assignment' in accepted['next']
        first, second = (engine.agents[row['agent_id']] for row in accepted['workers'])
        assert first.parent_id == pm.id and list(second.depends_on) == [first.id]
        assert 'Role: 調査' in first.assignment and 'Goal: 対象の資料を読んで要点を出す' in first.assignment
        assert 'Deliverable: 要点' in first.assignment and 'Acceptance: 出典つき' in first.assignment
        assert any(row['text'] == '計画どおりに、アプリが作業者 2 人を配置しました' for row in engine.events if row['kind'] == 'plan')
        # Two assignments are the plan: the coordinator is not told to hire a third, and waits for the reports.
        issue = engine._delegation_issue(run, pm)
        assert issue and issue[0] == 'workers_pending'
        policy = engine._policy(run, pm)
        assert 'Your accepted plan divides this work among 2 workers' in policy and '- a (調査): 対象の資料を読んで要点を出す' in policy
        assert 'Not your part: the research, reading, calculation or drafting' in policy
        assert 'The application created the workers from this plan.' in policy
        with pytest.raises(ValueError, match='作り直せません'):
            await engine.execute_tool(run, pm, 'plan_work', SEQUENCE)
    finally:
        await engine.close()


@pytest.mark.plan
async def test_a_coordinator_that_works_in_its_workers_place_is_told_once_and_the_human_sees_it(tmp_path):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, task='資料を調べて表にまとめて', max_workers=3)
        assert engine._coordinator_watch(run, pm, 'web_search') == ''             # no plan yet
        accepted = await engine.execute_tool(run, pm, 'plan_work', SEQUENCE)
        assert accepted['ok'] and 'workers' not in accepted and len(run['agent_ids']) == 1     # delegation optional: the coordinator hires
        policy = engine._policy(run, pm)
        assert 'Your part as coordinator' in policy and 'A step that belongs to no assignment you may do yourself.' in policy
        for name in ('wait_for_workers', 'send_message', 'read_text', 'pdf_read', 'list_team'):
            assert engine._coordinator_watch(run, pm, name) == ''                 # coordinating and reading are its part
        for _ in range(COORDINATOR_NOTICE_AT - 1):
            assert engine._coordinator_watch(run, pm, 'web_search') == ''
        notice = engine._coordinator_watch(run, pm, 'docx_write')
        assert notice.startswith('[application notice] Your plan gave this work to 2 workers, 2 of them not created yet')
        assert "Do not do an assignment in a worker's place" in notice
        said = [row['text'] for row in engine.events if row['kind'] == 'plan' and row['text'].startswith('PM の監視')]
        assert said == [f'PM の監視: 計画では 2 人に分担しましたが、2 人分の作業者がまだ作られておらず、PM 自身が作業用のツールを '
                        f'{COORDINATOR_NOTICE_AT} 回使っています。分担した作業は担当に任せるよう、PM に伝えました（1 回）']
        assert engine._coordinator_watch(run, pm, 'web_search') == ''             # once
    finally:
        await engine.close()


def test_the_card_names_what_is_asked_and_the_start_screen_says_that_it_will_be():
    check_settings(r'''
await setup();
assert.equal(APPROVAL_TOOL_LABELS.raise_workers,'依頼の人数に合わせて、この作業の作業者の上限を上げる');
ui.config.limits.max_workers=3;renderProfileChoices(false);$('maxWorkers').value='3';
$('taskInput').value='5人でしりとりして';renderTaskOrchestration();
assert.match($('delegationStatus').textContent,/この作業の作業者の上限は 3 人です。.*このまま始めた場合は、計画の時点で、この作業に限って上限を上げるかを確認します。/);
''')
