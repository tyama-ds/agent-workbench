"""A lost POST acknowledgement can be checked without repeating the action."""
import pytest

from test_questions_frontend import check


READY = r'''
await wire();
if(!globalThis.crypto)globalThis.crypto=require('node:crypto');
ui.instanceId='boot-1';
const key=i=>requests[i].options.headers['X-Workbench-Operation'];
const lost=()=>Object.assign(new Error('no receipt'),{outcomeUnknown:true});
const lookupStart=()=>$('checkStartReceipt').listeners.click();
const lookupMessage=()=>$('checkMessageReceipt').listeners.click();
const accepted=(id,kind,extra={})=>({ok:true,instance_id:'boot-1',kind,operation_id:id,
  status:'accepted',run_id:kind==='start'?'created-run':'run-a',...extra});
const previousState=stateFor;
stateFor=request=>({...previousState(request),instance_id:ui.instanceId});
'''


def test_storage_failure_after_submit_retains_the_original_operation():
    from test_message_receipt_frontend import check as check_http

    check_http(r'''
await wireHttp();ui.instanceId='live';
if(!globalThis.crypto)globalThis.crypto=require('node:crypto');
editReply('retained after a storage error');
const pending=send(),id=httpRequests[0].options.headers['X-Workbench-Operation'];
assert.ok(id);
respond(0,409,JSON.stringify({ok:false,error:'storage error',operation_status:'uncertain'}));await pending;
assert.equal($('checkMessageReceipt').hidden,false);
assert.match($('messageStatus').textContent,/storage error/);
assert.equal($('messageInput').value,'retained after a storage error');
const retry=send();assert.equal(httpRequests[1].options.headers['X-Workbench-Operation'],id);
respond(1,409,JSON.stringify({ok:false,code:'operation_uncertain',error:'unknown'}));await retry;
assert.equal($('checkMessageReceipt').hidden,false);
''')


def test_missing_start_receipt_is_checked_with_get_and_adopts_the_exact_run():
    check(READY + r'''
const pending=submit();const id=key(0);assert.match(id,/^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/);
reject(0,lost());await pending;
assert.equal($('checkStartReceipt').hidden,false);
const lookup=lookupStart();await lookupStart();await submit();assert.equal(requests.length,2);
assert.equal(requests[1].path,'/api/operations/'+id);
assert.deepEqual(requests[1].options,{headers:{'X-Workbench-Instance':'boot-1'}});
addCreated();resolve(1,accepted(id,'start'));await flush();await drainStates();await lookup;
assert.equal(ui.selectedRun,'created-run');assert.equal(ui.startingRun,false);
assert.equal(requests.filter(item=>item.options.method==='POST').length,1);
assert.equal($('checkStartReceipt').hidden,true);
''')


def test_unchanged_start_uses_same_operation_after_loss_but_edits_create_new_operations():
    check(READY + r'''
let pending=submit();const id=key(0);resolve(0,{});await pending;
pending=submit();assert.equal(id,key(1));assert.deepEqual(requests[0].options.body,requests[1].options.body);
reject(1,lost());await pending;
const lookup=lookupStart();editTask('Changed during lookup');syncStartControl();
resolve(2,accepted(id,'start'));await lookup;
assert.equal(ui.selectedRun,'run-a');assert.equal($('taskInput').value,'Changed during lookup');
assert.equal($('checkStartReceipt').hidden,true);
pending=submit();assert.notEqual(key(3),id);reject(3,new Error('rejection'));await pending;
assert.equal($('checkStartReceipt').hidden,true);
''')


def test_receipts_are_per_agent_and_never_contain_the_human_message():
    check(READY + r'''
setBriefOpen(false);editReply('original-message');const pending=send(),id=key(0);
reject(0,lost());await pending;
assert(!JSON.stringify([...ui.unconfirmed.values()]).includes('original-message'));
assert.equal($('checkMessageReceipt').hidden,false);
const lookup=lookupMessage();await lookupMessage();await send();assert.equal(requests.length,2);
changeSelection('run-a','agent-b');renderConversation(getAgent());assert.equal($('checkMessageReceipt').hidden,true);
editReply('a different draft');changeSelection('run-a','agent-a');renderConversation(getAgent());
resolve(1,accepted(id,'message',{agent_id:'agent-a'}));await lookup;
assert.equal($('messageInput').value,'original-message');assert.equal(ui.drafts.get('agent-b'),'a different draft');
const again=lookupMessage();resolve(2,accepted(id,'message',{agent_id:'agent-a'}));
await flush();await drainStates();await again;
assert.equal($('messageInput').value,'');assert.equal(ui.drafts.get('agent-b'),'a different draft');
assert.match($('messageStatus').textContent,/受付済み/);assert.equal($('checkMessageReceipt').hidden,true);
assert.equal(requests.filter(item=>item.options.method==='POST').length,1);
''')


@pytest.mark.parametrize('patch', [
    "{ok:1}", "{status:'unknown'}", "{status:'pending'}", "{status:'uncertain'}",
    "{instance_id:'retired'}", "{kind:'start'}", "{agent_id:'agent-b'}",
    "{run_id:'run-b'}", "{operation_id:'wrong'}",
])
def test_only_matching_receipt_can_clear_text_and_explicit_retry_reuses_id(patch):
    check(READY + r'''
setBriefOpen(false);editReply('same');
const pending=send(),id=key(0);resolve(0,{});await pending;
const lookup=lookupMessage();resolve(1,accepted(id,'message',{agent_id:'agent-a',...PATCH}));await lookup;
assert.equal($('messageInput').value,'same');assert.equal($('checkMessageReceipt').hidden,false);
assert.equal(requests.length,2);const retry=send();assert.equal(key(2),id);
assert.deepEqual(requests[0].options.body,requests[2].options.body);reject(2,lost());await retry;
editReply('changed');assert.equal($('checkMessageReceipt').hidden,true);
const changed=send();assert.notEqual(key(3),id);reject(3,lost());await changed;
'''.replace('PATCH',patch))


def test_changed_question_and_changed_server_never_clear_a_draft():
    check(READY + r'''
setBriefOpen(false);editReply('answer to old question');
const pending=send(),id=key(0);reject(0,lost());await pending;
const lookup=lookupMessage();Object.assign(getAgent(),{question:'A new question',status:'waiting',question_state:{
  question_id:'q-'+'a'.repeat(32),kind:'consultation',recommendation:'',asked_at:1,deadline_at:null,
  resolution:'pending',resolved_at:null,reason:''}});
resolve(1,accepted(id,'message',{agent_id:'agent-a'}));await lookup;
assert.equal($('messageInput').value,'answer to old question');
const again=lookupMessage();ui.instanceId='boot-2';
resolve(2,accepted(id,'message',{agent_id:'agent-a'}));await again;
assert.equal($('messageInput').value,'answer to old question');assert.equal($('checkMessageReceipt').hidden,true);
''')
