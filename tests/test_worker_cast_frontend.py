"""Exercise the real worker picker callbacks against the synthetic cockpit DOM."""
import json

from test_cockpit_frontend import check
from test_faces_frontend import WALK
from test_task_guidance import Elements
from workbench import personas


SETUP = WALK + r'''
// Model only the select.options and button query needed by the picker.
const queryNodes=Node.prototype.querySelectorAll;
Node.prototype.querySelectorAll=function(selector){
  if(selector==='button')return queryNodes.call(this,'*').filter(node=>node.tagName==='BUTTON');
  return queryNodes.call(this,selector);
};
$('pmFaceSelect').options=$('pmFaceSelect').children;
await initialize();seedSelection();
$('personaAllow').checked=true;$('maxWorkers').value='2';
const sent=[];
api=async(path,{method,body})=>{sent.push([path,method,structuredClone(body)]);return {ok:true};};
const office={face:'office',name:'あお',bio:'調査担当',personality:'gentle'};
const prefs={face_style:'real',face_anime:false,pm_face:'chief'};
applyFacePreferences(prefs);
const click=id=>$(id).listeners.click();
const set=(id,value,event='input')=>{const node=$(id);node.value=value;node.listeners[event]({target:node});};
const tiles=()=>Array.from($('castGrid').querySelectorAll('button'));
const choose=id=>tiles().find(node=>node.dataset.face===id).listeners.click();
const option=id=>$('pmFaceSelect').options.find(node=>node.value===id);
'''


def test_worker_dialog_controls_match_the_server_catalogue():
    nodes = Elements().ids
    for dialog in ('workerCastDialog', 'workerProfileDialog'):
        assert nodes[dialog]['tag'] == 'dialog'
        assert nodes[dialog]['attrs']['aria-labelledby'] in nodes
    for button in ('openWorkerCast', 'castCancel', 'castSave', 'castToggle', 'conversationFace'):
        assert nodes[button]['tag'] == 'button' and nodes[button]['attrs']['type'] == 'button'
    for field, limit in personas.DISPLAY_LIMITS.items():
        assert nodes['cast' + field.title()]['attrs']['maxlength'] == str(limit)
    choices = json.dumps(sorted(['default', *personas.MANNERS]))
    check(SETUP + "assert.deepEqual($('castPersonality').children.map(option=>option.value).sort()," + choices + ");")


def test_selection_search_reorder_confirm_cancel_and_reset_without_pm_duplicates():
    check(SETUP + r'''
assert.ok(!Object.hasOwn(runPayload(),'worker_cast'));
click('openWorkerCast');assert.ok($('workerCastDialog').open);assert.equal(document.activeElement,$('castSearch'));
const keys=$('castGrid').listeners.keydown;
const [first,second]=tiles();first.focus();
keys({target:first,key:'ArrowRight',isComposing:true,preventDefault(){assert.fail('IME input interrupted');}});
assert.equal(document.activeElement,first);
keys({target:first,key:'ArrowRight',preventDefault(){}});
assert.equal(document.activeElement,second);
choose('chief');assert.equal($('castToggle').disabled,true);
set('castSearch','no-matching-character');assert.equal(tiles().length,0);assert.match(renderedText($('castGrid')),/該当/);
assert.ok($('castToggle').disabled);click('castToggle');assert.equal(ui.castDraft.rows.length,0);
set('castSearch','ＯＦＦＩＣＥ');assert.equal(ui.castDraft.focus,'office');assert.deepEqual(tiles().map(node=>node.dataset.face),['office']);
choose('office');assert.equal($('castToggle').disabled,false);click('castToggle');
set('castName',' あお ');set('castBio','調査担当');set('castPersonality','gentle','change');
assert.match($('castVoice').textContent,/丁寧/);
set('castSearch','');set('castFilter','robot','change');assert.ok(tiles().every(node=>castFace(node.dataset.face).kind==='robot'));
choose('catbot');click('castToggle');click('castEarlier');assert.equal($('castEarlier').disabled,true);
set('castFilter','chosen','change');assert.equal(tiles().length,2);
assert.equal(sent.length,0);assert.ok(!Object.hasOwn(runPayload(),'worker_cast'));
await click('castSave');assert.ok(!$('workerCastDialog').open);
const cast=[{face:'catbot',name:'',bio:'',personality:'default'},office];
assert.deepEqual(sent,[['/api/preferences','PUT',{...prefs,worker_cast:cast}]]);
assert.deepEqual(runPayload().worker_cast,cast);assert.equal(runPayload().pm_face,'chief');
assert.ok(option('office').disabled);set('pmFaceSelect','office','change');
assert.equal(runPayload().pm_face,'chief');assert.equal(sent.length,1);
click('openWorkerCast');set('castSearch','あお');choose('office');assert.equal($('castBio').value,office.bio);
set('castName','未保存');click('castToggle');click('castCancel');
assert.deepEqual(runPayload().worker_cast,cast);assert.equal(sent.length,1);
click('openWorkerCast');click('castReset');await click('castSave');
assert.deepEqual(sent[1],['/api/preferences','PUT',prefs]);assert.equal(option('office').disabled,false);
assert.ok(!Object.hasOwn(runPayload(),'worker_cast'));
''')


def test_worker_preferences_preserve_style_and_control_speech_per_run():
    check(SETUP + r'''
const saved={...prefs,face_style:'anime',face_anime:true,worker_cast:[{...office}]};
applyFacePreferences(saved);saved.worker_cast[0].name='modified source';
assert.equal(facesIn($('castSummary'))[0].dataset.faceStyle,'anime');
const payload=runPayload();assert.deepEqual(payload.worker_cast,[office]);assert.ok(!Object.hasOwn(payload,'persona'));
payload.worker_cast[0].bio='modified request';assert.deepEqual(ui.workerCast,[office]);
$('personaAllow').checked=false;assert.equal(runPayload().persona,false);
click('openWorkerCast');assert.match($('castVoice').textContent,/オフ/);click('castCancel');
$('faceAnimeAllow').checked=false;$('faceAnimeAllow').listeners.change({target:$('faceAnimeAllow')});await flush();
assert.deepEqual(sent,[['/api/preferences','PUT',{...prefs,face_style:'auto',worker_cast:[office]}]]);
assert.ok(!facesIn($('castSummary')).some(pic=>pic.dataset.faceStyle==='anime'));
click('openWorkerCast');assert.ok(!facesIn($('castPhoto')).some(pic=>pic.dataset.faceStyle==='anime'));
click('castCancel');set('faceStyleSelect','flat','change');await flush();
assert.equal(facesIn($('castSummary'))[0].dataset.faceStyle,'flat');
assert.deepEqual(sent[1],['/api/preferences','PUT',{...prefs,face_style:'flat',worker_cast:[office]}]);
applyFacePreferences(prefs);
assert.ok(!Object.hasOwn(runPayload(),'worker_cast'));assert.equal(ui.workerCast.length,0);
''')


def test_portrait_style_can_be_previewed_and_cancelled_or_saved_with_the_cast():
    check(SETUP + r'''
applyFacePreferences({...prefs,worker_cast:[office]});
click('openWorkerCast');assert.ok($('castAnime').disabled);
set('castStyle','flat','change');assert.equal(facesIn($('castPhoto'))[0].dataset.faceStyle,'flat');
assert.equal(facesIn($('castSummary'))[0].dataset.faceStyle,'real');
click('castCancel');assert.equal(sent.length,0);assert.equal(ui.faceStyle,'real');
click('openWorkerCast');assert.equal($('castStyle').value,'real');
set('castStyle','flat','change');await click('castSave');
assert.deepEqual(sent,[['/api/preferences','PUT',{...prefs,face_style:'flat',worker_cast:[office]}]]);
assert.equal($('faceStyleSelect').value,'flat');assert.equal(facesIn($('castSummary'))[0].dataset.faceStyle,'flat');
applyFacePreferences({...prefs,face_anime:true});
click('openWorkerCast');assert.ok(!$('castAnime').disabled);
set('castStyle','anime','change');assert.equal(facesIn($('castPhoto'))[0].dataset.faceStyle,'anime');
''')


def test_history_uses_the_run_assignment_and_displays_custom_fields_as_text():
    check(SETUP + r'''
const run=getRun(),agent=namedAgent('agent-b');
const historical={...office,name:'<b>山田</b>',bio:'旅行と本\n<img src=x>'};
Object.assign(run,{read_only:true,worker_cast:[historical],pm_face:'chief',persona:true});
Object.assign(agent,{archived:true,face_id:'office'});
applyFacePreferences({...prefs,worker_cast:[office]});
ui.selectedAgent=agent.id;renderRun();
assert.equal(agentFace(agent).id,'office');assert.deepEqual(workerProfile(agent),historical);
assert.equal(workerProfile(namedAgent('agent-a')),undefined);
assert.equal(workerProfile({...agent,run_id:'run-b'}),undefined);
assert.ok(renderedText($('agentCards')).includes(historical.name));
$('agentSearch').value='山田';assert.deepEqual(filteredAgents(ui.state.agents),[agent]);$('agentSearch').value='';
assert.ok($('conversationTitle').textContent.includes(historical.name));
click('conversationFace');assert.ok($('workerProfileDialog').open);
assert.equal($('workerProfileTitle').textContent,historical.name);
assert.equal($('workerProfileBio').textContent,historical.bio);
for(const id of ['workerProfileTitle','workerProfileBio'])assert.equal($(id).children.length,0);
assert.match($('workerProfileVoice').textContent,/穏やか/);
for(const id of ['conversationFace','workerProfilePhoto']){
  const photo=facesIn($(id))[0];assert.equal(photo.dataset.face,'office');
  assert.equal(photo.dataset.faceStyle,'real');assert.match(photo.src,/^\/faces\/real\/\d{2}\.webp$/);
}
click('closeWorkerProfile');assert.ok(!$('workerProfileDialog').open);
run.persona=false;click('conversationFace');assert.match($('workerProfileVoice').textContent,/オフ/);
click('closeWorkerProfile');delete agent.face_id;delete run.worker_cast;
assert.equal(workerProfile(agent),undefined);
assert.equal(agentFace(agent).id,FACES[faceOrder(run.id,'chief')[1]].id);
assert.equal(sent.length,0);
''')


def test_selection_limit_preserves_worker_budget_and_removal_reenables_addition():
    check(SETUP + r'''
const choices=FACES.filter(face=>face.id!=='chief').slice(0,17).map(face=>face.id);
click('openWorkerCast');
for(const id of choices.slice(0,16)){choose(id);click('castToggle');}
choose(choices[16]);assert.ok($('castToggle').disabled);
assert.match($('castCount').textContent,/16 \/ 16/);
choose(choices[0]);assert.ok(!$('castToggle').disabled);click('castToggle');
choose(choices[16]);assert.ok(!$('castToggle').disabled);click('castToggle');
await click('castSave');
assert.deepEqual(runPayload().worker_cast.map(row=>row.face),choices.slice(1));
assert.equal(runPayload().max_workers,2);
''')


def test_only_masked_profile_from_preferences_is_shown_and_carried_into_new_work():
    check(SETUP + r'''
const raw={...office,name:'private',bio:'private\n調査担当'};
const masked={...office,name:'[redacted]',bio:'[redacted]\n調査担当'};
api=async(path,{method,body})=>{
  sent.push([path,method,structuredClone(body)]);
  return {ok:true,preferences:{...prefs,worker_cast:[{...masked}]}};
};
click('openWorkerCast');choose('office');click('castToggle');
set('castName',raw.name);set('castBio',raw.bio);set('castPersonality',raw.personality,'change');
await click('castSave');
assert.deepEqual(sent,[['/api/preferences','PUT',{...prefs,worker_cast:[raw]}]]);
assert.deepEqual(ui.workerCast,[masked]);assert.deepEqual(runPayload().worker_cast,[masked]);
assert.ok(renderedText($('castSummary')).includes(masked.name));
assert.ok(!renderedText($('castSummary')).includes(raw.name));
click('openWorkerCast');
assert.equal($('castName').value,masked.name);assert.equal($('castBio').value,masked.bio);
click('castCancel');await saveFacePreferences();
assert.deepEqual(sent[1],['/api/preferences','PUT',{...prefs,worker_cast:[masked]}]);
''')


def test_failed_or_pending_save_keeps_the_draft_separate_from_new_work():
    check(SETUP + r'''
applyFacePreferences({...prefs,worker_cast:[office]});
click('openWorkerCast');set('castName','次の候補');
let rejectSave,puts=0;
api=()=>{puts++;return new Promise((resolve,reject)=>{rejectSave=reject;});};
const saving=click('castSave');await click('castSave');assert.equal(puts,1);
let blocked=false;$('workerCastDialog').listeners.cancel({preventDefault(){blocked=true;}});assert.ok(blocked);
assert.deepEqual(runPayload().worker_cast,[office]);
rejectSave(new Error('offline'));await saving;
assert.match($('castStatus').textContent,/保存できません/);assert.ok($('workerCastDialog').open);
assert.equal($('castName').value,'次の候補');assert.deepEqual(runPayload().worker_cast,[office]);
click('castCancel');assert.deepEqual(ui.workerCast,[office]);
''')
