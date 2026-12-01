"""The parts of the main screen are fixed or free, a rail can be put away, and the lines between agents are not
drawn all the time.

The human's words: everything is held within one screen, and from a small screen it is hard to see; each window
should switch between a free and a fixed size; the arrows that stay in the team diagram are unsightly: moving
while there is communication, and something better to look at afterwards.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workbench.preferences import LAYOUT_DEFAULT, ScreenLayout, checked_layout
from workbench.server import APP_KEY
from test_cockpit_frontend import check
from test_config_server import bootstrap, serving
from test_frontend import APP, HTML

FIXED = {part: {'free': False, 'size': None, 'collapsed': False} for part in ('left', 'right', 'team', 'feed', 'monitor')}


def test_the_layout_is_checked_and_kept_across_starts(tmp_path):
    kept = ScreenLayout(tmp_path)
    assert kept.value == LAYOUT_DEFAULT == FIXED                                    # as designed until the human changes it
    wanted = {**FIXED, 'left': {'free': True, 'size': 320, 'collapsed': False}, 'right': {'free': False, 'size': None, 'collapsed': True},
              'team': {'free': True, 'size': 640, 'collapsed': False}}
    assert kept.save(wanted) == wanted and ScreenLayout(tmp_path).value == wanted
    # Only a rail can be put away.
    assert checked_layout({**FIXED, 'team': {'free': False, 'size': None, 'collapsed': True}})['team']['collapsed'] is False
    for bad in ({}, {**FIXED, 'more': {}}, {**FIXED, 'left': {'free': True}}, {**FIXED, 'left': {'free': 1, 'size': None, 'collapsed': False}},
                {**FIXED, 'left': {'free': True, 'size': 79, 'collapsed': False}}, {**FIXED, 'left': {'free': True, 'size': 4001, 'collapsed': False}},
                {**FIXED, 'left': {'free': True, 'size': 3.5, 'collapsed': False}}, {**FIXED, 'left': {'free': True, 'size': '320', 'collapsed': False}},
                {**FIXED, 'left': {'free': True, 'size': 320, 'collapsed': False, 'path': 'x'}}, [], None):
        with pytest.raises(ValueError):
            kept.save(bad)
    assert ScreenLayout(tmp_path).value == wanted                                    # a refused value changes nothing
    (tmp_path / 'ui-layout.json').write_text('{"left": "wide"}', encoding='utf-8')
    assert ScreenLayout(tmp_path).value == FIXED                                     # a file that is no layout is not trusted


async def test_the_page_reads_the_layout_with_the_configuration_and_saves_it(tmp_path):
    async with serving(tmp_path / 'http') as (auth, app, client):
        url, headers = auth.origin + '/api/layout', {'Origin': auth.origin}
        assert (await client.put(url, json=FIXED, headers=headers)).status == 401     # not signed in
        await bootstrap(auth, client)
        engine = app[APP_KEY]
        assert (await (await client.get(auth.origin + '/api/config')).json())['layout'] == FIXED
        instance = {**headers, 'X-Workbench-Instance': engine.instance_id}
        wanted = {**FIXED, 'right': {'free': True, 'size': 420, 'collapsed': False}}
        response = await client.put(url, json=wanted, headers=instance)
        assert response.status == 200 and await response.json() == {'ok': True, 'layout': wanted}
        assert (await (await client.get(auth.origin + '/api/config')).json())['layout'] == wanted
        assert json.loads((engine.settings.directory / 'ui-layout.json').read_text(encoding='utf-8')) == wanted
        assert (await client.put(url, json={**FIXED, 'left': {'free': True, 'size': 9, 'collapsed': False}}, headers=instance)).status == 400
        assert (await client.put(url, json=FIXED, headers={**instance, 'Origin': 'https://attacker.invalid'})).status == 403
        assert engine.layout.value == wanted and 'layout' not in json.dumps(engine.settings.value)


def test_nothing_of_it_is_kept_in_the_browser_and_every_part_has_its_switch():
    assert 'localStorage' not in APP and 'sessionStorage' not in APP
    assert APP.count('applyLayoutPreference(response.layout)') == 3
    for ident, part in (('sidebarSize', 'left'), ('inspectorSize', 'right'), ('teamSize', 'team'), ('feedSize', 'feed'), ('monitorSize', 'monitor')):
        assert f'<button id="{ident}" class="size-toggle" type="button" aria-pressed="false" data-layout-part="{part}">固定</button>' in HTML
    for ident in ('toggleSidebar', 'toggleInspector', 'layoutRoomy', 'networkMailRecord', 'networkMailReplay'):
        assert f'id="{ident}"' in HTML


def test_a_part_is_set_free_sized_put_away_and_saved():
    check(r'''
const sent=[];api=async(path,options)=>{sent.push([path,options.method,JSON.parse(JSON.stringify(options.body))]);return {ok:true};};
const jobs=[];globalThis.setTimeout=callback=>{jobs.push(callback);return jobs.length;};globalThis.clearTimeout=()=>{};
const flush=async()=>{while(jobs.length)await jobs.shift()();};
const shell=document.querySelector('.app-shell');
// What was saved is taken over; anything that is no layout is "fixed, as designed".
assert.deepEqual(readLayout({left:{free:true,size:320,collapsed:false},team:{free:true,size:'tall',collapsed:true},more:{free:true}}),
  {left:{free:true,size:320,collapsed:false},right:{free:false,size:null,collapsed:false},team:{free:true,size:null,collapsed:false},feed:{free:false,size:null,collapsed:false},monitor:{free:false,size:null,collapsed:false}});
initializeLayout();
assert.equal($('teamSize').textContent,'固定');assert.equal($('teamSize').getAttribute('aria-pressed'),'false');
assert.equal(shell.dataset.leftRail,'fixed');assert.equal(shell.dataset.rightRail,'fixed');assert.equal(shell.dataset.freeTeam,undefined);
// The team diagram is set free: it has a height of its own, and the choice is saved a moment later.
$('teamSize').listeners.click();
assert.equal($('teamSize').textContent,'可変');assert.equal($('teamSize').getAttribute('aria-pressed'),'true');
assert.equal(shell.dataset.freeTeam,'true');assert.equal(ui.layout.team.size>=640,true);
assert.match($('teamSize').title,/下の端をドラッグ/);
assert.deepEqual(sent,[]);await flush();
assert.equal(sent.length,1);assert.deepEqual(sent[0].slice(0,2),['/api/layout','PUT']);assert.equal(sent[0][2].team.free,true);
// Its size by the keyboard, within its limits.
const before=ui.layout.team.size;
$('teamSize').listeners.keydown({key:'ArrowDown',preventDefault(){}});assert.equal(ui.layout.team.size,before+32);
setLayoutSize('team',10);assert.equal(ui.layout.team.size,260);setLayoutSize('team',99999);assert.equal(ui.layout.team.size,2400);
// Fixed again: the designed size, and the size that was chosen is remembered for the next time.
$('teamSize').listeners.click();assert.equal(shell.dataset.freeTeam,undefined);assert.equal($('teamSize').textContent,'固定');assert.equal(ui.layout.team.size,2400);
// A rail is put away and brought back.
$('toggleInspector').listeners.click();assert.equal(shell.dataset.rightRail,'collapsed');assert.equal($('toggleInspector').getAttribute('aria-pressed'),'false');
$('toggleInspector').listeners.click();assert.equal(shell.dataset.rightRail,'fixed');assert.equal($('toggleInspector').getAttribute('aria-pressed'),'true');
$('sidebarSize').listeners.click();assert.equal(shell.dataset.leftRail,'free');assert.match($('sidebarSize').title,/内側の端をドラッグ/);
// "Roomy": the panels of the centre are free at once, and fixed again at once.
$('layoutRoomy').listeners.click();
assert.deepEqual(['team','feed','monitor'].map(part=>ui.layout[part].free),[true,true,true]);assert.equal($('layoutRoomy').getAttribute('aria-pressed'),'true');
assert.equal(ui.layout.monitor.size,null,'the monitor is as tall as what it holds until it is dragged');
$('layoutRoomy').listeners.click();assert.deepEqual(['team','feed','monitor'].map(part=>ui.layout[part].free),[false,false,false]);
// An answer of the server that is older than a change of this page does not take the change back.
ui.layoutSaveTimer=1;applyLayoutPreference(null);assert.equal(ui.layout.left.free,true);
ui.layoutSaveTimer=null;applyLayoutPreference(null);assert.equal(ui.layout.left.free,false);assert.equal(shell.dataset.leftRail,'fixed');
''')


def test_lines_between_agents_show_while_new_while_pointed_at_and_in_the_record():
    check(r'''
seedSelection();ui.state.events=[mail(1)];renderRun();
const map=$('teamMap'),entry=ui.networkMailLines[0],run=getRun();
assert.equal(ui.networkSvg.children.length,2,'a hit line and its track, as before');
// While the team works the view is live: no line is marked, so none is drawn (the stylesheet shows marked ones only).
// (The message arrived after the diagram was first drawn, so its line is marked as new: that is looked at below.)
assert.equal(entry.track.classList.contains('is-live'),true);ui.networkMailLive.clear();
run.status='running';paintNetworkMailView();
assert.equal(map.dataset.mailView,'live');assert.equal(entry.track.classList.contains('is-live'),false);assert.equal($('networkMailReplay').hidden,true);
// A message that is new marks its line for a while; a repaint after that time takes the mark away.
flashNetworkMail({from_agent_id:entry.from,to_agent_id:entry.to});paintNetworkMailView();
assert.equal(entry.track.classList.contains('is-live'),true);assert.equal(entry.line.classList.contains('is-live'),true);
ui.networkMailLive.set(JSON.stringify([entry.from,entry.to]),Date.now()-1);paintNetworkMailView();
assert.equal(entry.track.classList.contains('is-live'),false);assert.equal(ui.networkMailLive.size,0);
// The agent pointed at shows its lines.
ui.networkHoverAgent=entry.from;paintNetworkMailView();assert.equal(entry.track.classList.contains('is-related'),true);
ui.networkHoverAgent=null;paintNetworkMailView();assert.equal(entry.track.classList.contains('is-related'),false);
// Looked at afterwards, the record is shown; the button turns either way.
run.status='done';paintNetworkMailView();assert.equal(map.dataset.mailView,'record');assert.equal($('networkMailRecord').getAttribute('aria-pressed'),'true');
assert.equal($('networkMailReplay').hidden,false);
ui.networkMailRecord=false;paintNetworkMailView();assert.equal(map.dataset.mailView,'live');
run.status='running';ui.networkMailRecord=true;paintNetworkMailView();assert.equal(map.dataset.mailView,'record');
// The ribbon: its own colour run, its weight by the number of messages, the number on a chip.
assert.equal(entry.track.dataset.mailWeight,'1');assert.equal(entry.track.getAttribute('style'),null,'no style attribute: the content security policy refuses them');
assert.equal(entry.gradient.getAttribute('gradientUnits'),'userSpaceOnUse');assert.equal(entry.chip.children[1].textContent,'1');
// Replay: one step per message in the order sent, who to whom and when, never the text.
const jobs=[];globalThis.setTimeout=callback=>{jobs.push(callback);return jobs.length;};globalThis.clearTimeout=()=>{};
assert.equal(networkReplaySteps().length,1);
toggleNetworkReplay();
assert.equal(map.classList.contains('is-replaying'),true);assert.equal(entry.track.classList.contains('is-replay'),true);
assert.match($('networkMailCaption').textContent,/^1 \/ 1 · /);assert.match($('networkMailCaption').textContent,/→/);
assert.equal($('networkMailCaption').textContent.includes(ui.state.events[0].text),false);
assert.equal($('networkMailReplay').textContent,'■ 再生を止める');
jobs.shift()();   // after the last step it ends by itself
assert.equal(ui.networkReplay,null);assert.equal(map.classList.contains('is-replaying'),false);assert.equal($('networkMailCaption').hidden,true);
assert.equal($('networkMailReplay').textContent,'▶ 連絡を再生');
// Leaving the record view ends a replay.
toggleNetworkReplay();ui.networkMailRecord=false;paintNetworkMailView();assert.equal(ui.networkReplay,null);
''')


async def test_workers_are_told_to_pass_what_they_notice_to_a_colleague_directly(tmp_path):
    from test_engine import configured, start
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    try:
        run, pm = await start(engine, max_workers=2)
        spawned = await engine.execute_tool(run, pm, 'spawn_worker', {'role': 'reader', 'task': 'Read the report.', 'profile_id': 'local'})
        for agent in (pm, engine.agents[spawned['agent_id']]):
            policy = engine._policy(run, agent)
            assert 'Any PM or worker may contact any other PM or worker in this run' in policy
            assert "When you notice something that matters to a colleague's part" in policy
            assert 'tell that colleague directly and at once, with the evidence' in policy
            assert 'add the coordinator only if it changes the plan' in policy
    finally:
        await engine.close()
