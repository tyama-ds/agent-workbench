'use strict';

const DUCKDUCKGO_SEARCH_ENDPOINT='https://html.duckduckgo.com/html/';
const BRAVE_SEARCH_ENDPOINT='https://api.search.brave.com/res/v1/web/search';
const BROWSER_SEARCH_ENDPOINT='https://duckduckgo.com';
const FIELD_GROUPS = {
  work_board: [['enabled','新しい作業で共有掲示板を使う','checkbox']],
  copilot_agent: [
    ['enabled','Copilot-agent mode を有効にする','checkbox'],
    ['bridge_directory','既存の copilot-bridge フォルダー、またはその中の start.bat','text','例：C:\\Tools\\copilot-bridge\\start.bat'],
    ['python_executable','Bridge 用 python.exe の絶対パス（start.bat を指定したときは使いません）','text','例：C:\\Python312\\python.exe'],
    ['base_url','Bridge の API ベース URL','url','http://127.0.0.1:8800/v1'],
    ['model','Bridge のモデル名','text','copilot'],
    ['startup_timeout_seconds','Bridge 起動の待機上限（秒）','number',5,'1','Edge の準備とサインインを待つ時間です。',1200],
    ['request_timeout_seconds','Copilot の応答待ち上限（秒）','number',5,'any','1回のリクエストごとに適用します。既定は900秒（15分）です。ローカル LLM の待ち時間は別に設定できます。',1800],
    ['max_concurrent_requests','Copilot の同時リクエスト上限','range',1,'1','作業者数とは別です。実際の並行処理は Bridge のウィンドウ数・サーバー容量にも制限されます。',16],
  ],
  orchestration: [
    ['delegation_level','新しい作業の PM 分担方針','range',0,'1','PM中心／委任優先／委任必須。人数・権限・呼び出し予算は別の上限です。',2],
    ['workers_per_pm','PM1人あたりの委任人数（既定値）','range',1,'1','委任優先では目標人数、委任必須では各 PM が満たす人数です。PM中心では使用しません。',16],
    ['max_delegation_depth','委任の最大深さ（上限・既定値）','range',1,'1','PMを深さ0として、1＝子、2＝孫、3＝ひ孫まで。全階層で作業者数と予算を共有します。',3],
  ],
  paths: [
    ['read_roots','読み取りを許可する場所','paths','例：C:\\Projects\\research'],
    ['write_roots','書き込みを許可する場所','paths','例：C:\\Projects\\output'],
    ['deny_roots','アクセスを拒否する場所','paths','例：C:\\Users\\you\\.ssh'],
  ],
  python: [
    ['enabled','Python スクリプト実行を有効にする','checkbox'],
    ['network_enabled','Python のネットワーク接続を許可','checkbox'],
    ['executable','既存の python.exe の絶対パス','text','例：C:\\Python312\\python.exe'],
    ['library_paths','既存ライブラリの場所（1行1パス）','paths','例：C:\\Python312\\Lib\\site-packages'],
    ['timeout_seconds','1回の実行時間上限（秒）','number',1],
    ['max_memory_mb','実行メモリ上限（MB）','number',128],
    ['max_output_bytes','標準出力・エラーの上限（byte）','number',1024],
  ],
  selenium: [
    ['enabled','Selenium のブラウザー操作を許可','checkbox'],
    ['browser','使用するブラウザー','select',[['edge','Microsoft Edge'],['chrome','Google Chrome']]],
    ['browser_executable','既存のブラウザー実行ファイルの絶対パス','text','例：C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'],
    ['driver_executable','既存の WebDriver の絶対パス','text','例：C:\\Tools\\msedgedriver.exe'],
    ['library_paths','Selenium の既存ライブラリの場所（1行1パス）','paths','例：C:\\Python312\\Lib\\site-packages'],
    ['proxy_url','Selenium 専用プロキシ URL（空欄は直接接続）','url'],
    ['timeout_seconds','1回のブラウザー操作の時間上限（秒）','number',10],
    ['max_memory_mb','ブラウザー実行メモリ上限（MB）','number',256],
    ['max_output_chars','取得テキストの上限（文字）','number',1000],
  ],
  search: [
    ['enabled','Web 検索・ページ取得を使う','checkbox'],
    ['provider','検索エンジン','select',[['duckduckgo','DuckDuckGo（API キー不要）'],['browser','ブラウザー検索（キー不要・Edge などを使う）'],['brave','Brave Search（自分の API キーを使う）'],['searxng','SearXNG（自分の検索サーバー）']],undefined,'DuckDuckGo は、短時間に検索が続くと、しばらく検索を受け付けなくなることがあります（ボット確認）。続く場合は「ブラウザー検索」を選んでください。設定の Python と Selenium にある実行ファイル（python.exe、ブラウザー、ドライバー）を使い、アプリ専用のプロファイルで DuckDuckGo、Bing の順に検索します。Selenium 自体を有効にする必要はありません。検索サービスが人による確認を求めたときは、承認の画面でお知らせします。API キーがある場合は Brave Search、自分の検索サーバーがある場合は SearXNG も使えます。'],
    ['endpoint','検索の接続先 URL（SearXNG 以外は固定）','url'],
    ['proxy_url','検索用プロキシ URL（任意）','url'],
    ['timeout_seconds','検索タイムアウト（秒）','number',1],
    ['max_response_bytes','検索応答の最大サイズ（byte）','number',1024],
    ['hourly_limit','1時間あたりの検索回数の上限（0 は方式ごとの既定）','number',0,undefined,'この PC から検索サービスへ送る検索の回数です。0 のときは方式ごとの既定を使います（ブラウザー検索 120、DuckDuckGo 60、Brave Search 120、SearXNG は上限なし）。手元にある結果の使い回しは数えません。1つの作業が使えるのは上限の半分までです。検索サービスにボット確認を出されたあとの1時間は、自動的に半分に下げます。'],
    ['run_guide','1つの作業の検索回数の目安（0 は目安なし）','number',0,undefined,'1つの作業（担当者全員の合計）で使う検索の目安です。上限ではありません。作業の初めにモデルへ伝え、半分を超えると「すでに得た結果とページ取得で進める」よう促します。国別の統計（人口・GDP・物価・失業率など）は、検索を使わずに世界銀行の公開データから直接取得します。'],
    ['browser_bing','ブラウザー検索の予備に Bing も使う','checkbox',undefined,undefined,'検索エンジンに「ブラウザー検索」を選んだときだけ使います。オフ（既定）では DuckDuckGo だけで検索します。オンにすると、DuckDuckGo で検索できないときに Bing の検索結果ページも開きます。Bing は、検索を続けると人による確認を求めることが多いサービスです。'],
    ['browser_fetch','取得が拒否されたとき、ブラウザを画面に表示して1回だけ試す','checkbox',undefined,undefined,'オフ（既定）では、ブラウザは開きません。オンにすると、ページや PDF の取得をサイトが拒否したとき（HTTP 403 など）、設定済みのブラウザ（Selenium の欄の実行ファイル）を画面に見える通常のウィンドウで開き、同じ URL を1回だけ読み込みます。PDF は一時フォルダーに保存してから読み取ります。ウィンドウは結果にかかわらず閉じます。ブラウザを自動操作していることは隠しません。人による確認（CAPTCHA など）は解かず、出たときはあなたに保存を依頼します。1つの URL につき1回、1つの作業で5回までです。作業の開始画面で、作業ごとにオン／オフを選べます。Windows だけで動きます。'],
  ],
  local: [
    ['max_concurrent_requests','Local の同時リクエスト上限','range',1,'1','同じモデルの作業者が複数いても、この上限に従って順番待ちします。Copilot の上限とは別です。',16],
    ['queue_timeout_seconds','キューの待機上限（秒）','number',1],
    ['request_timeout_seconds','リクエスト上限（秒）','number',1],
    ['min_interval_seconds','開始間隔の下限（秒）','number',0,'any'],
    ['max_retries','再試行回数','number',0],
    ['retry_backoff_seconds','再試行の待機時間（秒）','number',0,'any'],
    ['gpu_guard_enabled','GPU の状態を確認してから開始','checkbox'],
    ['gpu_guard_fail_closed','GPU の状態を取得できない場合は開始しない','checkbox'],
    ['gpu_index','確認する GPU の番号','number',0],
    ['max_vram_mb','使用 VRAM のしきい値（MB）','number',0,'any','0 はこの条件を無効にします'],
    ['max_gpu_utilization_percent','GPU 使用率のしきい値（%）','number',0,'any','0 はこの条件を無効にします',100],
    ['gpu_wait_timeout_seconds','GPU の待機上限（秒）','number',0],
    ['gpu_poll_interval_seconds','GPU の確認間隔（秒）','number',0.1,'any'],
  ],
  approvals: [
    ['mode','確認するかどうか','radio',[['ask','実行前に確認する'],['always_allow','確認せずに実行する（常に許可）']]],
    ['python','Python の実行','checkbox'],
    ['selenium','ブラウザ操作','checkbox'],
    ['overwrite','既存ファイルの上書き・編集','checkbox'],
  ],
  memo: [['proposals_enabled','PM がメモへの追加を提案できる','checkbox']],
  history_search: [['pm_enabled','PM が過去の作業を検索できる','checkbox']],
  limits: [
    ['max_workers','作業者数の最大値','number',0],
    ['max_auto_collaborations','自動連携回数の上限','number',0,'1','初期値24回。委任・メール・完了通知の合計。0 は自動連携なし。',1000],
    ['max_model_calls','モデル呼び出し上限','number',1],
    ['max_tool_calls','ツール呼び出し上限','number',1],
    ['max_turns_per_agent','1エージェントのターン上限','number',1],
    ['max_run_seconds','1つの作業の制限時間（秒）','number',1],
    ['max_context_chars','リクエスト文脈の上限（文字）','number',1000,'1','システム方針・ツール定義・会話を含みます。実モデルの窓サイズとは別の上限です。'],
    ['auto_compact','古い会話を自動で要約する','checkbox'],
    ['context_trigger_percent','要約を始める文脈使用率（%）','number',50],
    ['context_recent_groups','そのまま残す直近のやり取り数','number',2,'1','ツール呼び出しと結果の組は分割しません。元の依頼と直近2件の人の発言も保持します。'],
    ['context_summary_chars','1つの要約の上限（文字）','number',512],
    ['context_reserve_tokens','モデル文脈予算の追加余白（推定 token）','number',256],
    ['max_history_chars','元の履歴のメモリ上限（文字／担当者）','number',4000,'1','上限超過は古い記録から削除。最大2000件。自動保存・再起動後の復元はしません。'],
    ['max_output_tokens','1回の出力上限（token）','number',1],
    ['max_file_bytes','1ファイルのサイズ上限（byte）','number',1],
    ['max_pdf_bytes','PDF 1件のサイズ上限（byte）','number',1048576,undefined,'Web から取得する PDF と、読み取りを許可したフォルダーにある PDF の両方に使います。既定は 52428800（50MB）、最大は 209715200（200MB）です。これより大きい PDF は取得も読み取りもしません。'],
  ],
};
const PROFILE_FIELDS = [
  ['id','プロファイル ID','text','local-model'], ['label','表示名','text','Local LLM'],
  ['kind','接続方式','select',[['local','Local / Chat Completions'],['openai','OpenAI / Responses'],['anthropic','Anthropic / Messages']]],
  ['base_url','API の接続先 URL','url','http://127.0.0.1:11434/v1'],
  ['model','モデル名','text','サーバー上のモデル名をそのまま入力'],
  ['api_key_env','API キーの環境変数名','text','OPENAI_API_KEY'],
  ['proxy_url','クラウド用プロキシ URL（任意）','url'],
  ['request_timeout_seconds','リクエスト上限（秒）','number',1,'1','Local は共通設定の上限も適用されます'],
  ['context_window_tokens','モデル文脈予算（推定 token、0 は無効）','number',0,'1','モデルに合わせて指定。UTF-8 byte 数を保守的な推定に使用し、出力上限と追加余白も確保します。正確な token 数・収容の保証ではありません。'],
  ['fallback_profile_id','障害時の代替モデル','select',[['','なし']],undefined,'このモデルが応答しないときに、代わりに使うモデルです。'],
];
const STATUS_LABELS = {queued:'順番待ち',working:'作業中',running:'実行中',waiting:'待機',incomplete:'未完了（成果物なし）',waiting_human:'回答待ち',needs_input:'回答待ち',done:'完了',completed:'完了',error:'エラー',failed:'エラー',stopping:'停止処理中',stopped:'停止',idle:'待機',interrupted:'中断'};
const NUMBER_BOUNDS={search:{timeout_seconds:[1,60],max_response_bytes:[1024,4194304],hourly_limit:[0,5000],run_guide:[0,1000]},local:{max_concurrent_requests:[1,16],queue_timeout_seconds:[1,3600],request_timeout_seconds:[5,1800],min_interval_seconds:[0,120],max_retries:[0,3],retry_backoff_seconds:[0,60],gpu_index:[0,31],max_vram_mb:[0,1048576],max_gpu_utilization_percent:[0,100],gpu_wait_timeout_seconds:[1,3600],gpu_poll_interval_seconds:[.1,60]},limits:{max_workers:[0,16],max_auto_collaborations:[0,1000],max_model_calls:[1,1000],max_tool_calls:[1,5000],max_turns_per_agent:[1,100],max_run_seconds:[10,86400],max_context_chars:[4000,2000000],context_trigger_percent:[50,90],context_recent_groups:[2,32],context_summary_chars:[512,16000],context_reserve_tokens:[256,65536],max_history_chars:[4000,4000000],max_output_tokens:[128,65536],max_file_bytes:[1024,52428800]},search:{timeout_seconds:[1,60],max_response_bytes:[1024,4194304]}};
const ACTIVE_STATUSES = new Set(['queued','working','running','waiting','waiting_human','needs_input','idle','stopping']);
const ui = {config:null,secretStatus:{},state:{runs:[],agents:[],events:[],resources:{}},selectedRun:null,selectedAgent:null,selectionGeneration:0,compactState:false,loadedDetail:null,loadedEventsRun:null,detailError:false,settingsDirty:false,settingsLocked:false,authenticated:false,polling:false,pollAgain:false,drafts:new Map(),conversationViews:new Map(),logContext:'',logSignature:'',busyMessage:false,outputSelections:new Map(),outputContext:'',outputRequest:0,outputSignature:'',settingsRevision:0,preflightRequest:0,preflightTimer:null,preflightKey:'',startPointerActive:false,startPointerWaiters:[]};
Object.assign(ui,{navigationGeneration:0,taskDialogGeneration:0,taskDraftGeneration:0,taskDraftKey:'',workspaceGeneration:0,noticeGeneration:0,startOperation:null,stoppingRuns:new Map(),stoppingAgents:new Map(),restoringReceipt:null});
Object.assign(ui,{configRevision:null,configStale:false,settingsReloading:false,credentialGeneration:0,credentialOperations:new Map(),secretSources:{},credentialStorage:null,credentialRecoveryControls:[]});
Object.assign(ui,{settingsDraftGeneration:0,settingsSaveOperation:null});
Object.assign(ui,{skillsOperation:null,skillsCatalog:null,skillsGeneration:0});
Object.assign(ui,{settingsStorage:null,settingsTransferOperation:null,historyStorage:null,instanceId:null,retiredInstances:new Set(),messageOperation:null,unconfirmed:new Map()});
Object.assign(ui,{workBoards:new Map(),boardOwner:null,boardComposingRun:null,boardRedactionRevision:null});
const WORK_BOARD_DEFAULTS={enabled:false};
Object.assign(ui,{draftRevisions:new Map(),questionSearch:'',crewSearch:''});
Object.assign(ui,{draftQuestions:new Map(),composerQuestion:null,questionNotified:new Set(),questionNotifications:new Map(),approvalNotified:new Set(),approvalNotifications:new Map(),notificationPermissionRequest:null,notificationError:''});
Object.assign(ui,{taskReuseCandidate:null,taskReuseSource:null});
Object.assign(ui,{additionalPMSequence:0,taskOrchestrationInitialized:false});
Object.assign(ui,{cockpitView:'progress',networkNodes:new Map(),networkLayoutKey:'',networkMailKey:'',activityFilter:'all'});
// A separate tab/window that shows only the mission network (?view=network&run=ID).
// It is the same page and session cookie; no new server route or credential.
const NETWORK_POPOUT=(()=>{const query=new URLSearchParams(globalThis.location?.search||'');return query.get('view')==='network'?{run:query.get('run')||''}:null;})();
function networkPopoutHref(runId) { const query=new URLSearchParams({view:'network'});if(runId)query.set('run',runId);return '/?'+query.toString(); }
function openNetworkWindow() {
  const name='awb-network-'+String(ui.selectedRun||'latest').replace(/[^A-Za-z0-9_-]/g,'');
  const opened=window.open(networkPopoutHref(ui.selectedRun),name,'popup,width=1440,height=900');
  if(opened)opened.opener=null;else notice('別ウィンドウを開けませんでした。ブラウザーのポップアップ設定を確認するか「別タブ」を使ってください。',true);
}
Object.assign(ui,{networkViews:new Map(),networkGesture:null,networkSuppressClick:null,networkParentLines:[],networkMailLines:[],networkMailLive:new Map(),networkMailRecord:null,networkReplay:null});
Object.assign(ui,{networkHoverAgent:null,networkFocusAgent:null,networkPreviewHovered:false,networkPreviewDismissTimer:null,networkPreviewReady:false,networkPulses:new Map(),networkPulseSequence:0,networkMotionEnabled:true,networkConnected:false,networkReducedMotion:false});
const NETWORK_NODE_SIZE=112,NETWORK_NODE_RADIUS=56,NETWORK_MAIL_SEEN_LIMIT=200,NETWORK_PULSE_LIMIT=16,NETWORK_PULSE_MS=1200,NETWORK_PREVIEW_DISMISS_MS=240;
Object.assign(ui,{effectiveProviders:null,copilotAgentStatus:null,copilotDefaultsPending:false,modelChoicesTouched:false,copilotReconnectOperation:null});
const COPILOT_AGENT_DEFAULTS={enabled:false,bridge_directory:'',python_executable:'',base_url:'http://127.0.0.1:8800/v1',model:'copilot',startup_timeout_seconds:600,request_timeout_seconds:900,max_concurrent_requests:1};
const ORCHESTRATION_DEFAULTS={delegation_level:1,workers_per_pm:2,max_delegation_depth:3};
const DELEGATION_LABELS=['PM中心','委任優先','委任必須'];
const APPROVAL_DEFAULTS={mode:'ask',python:true,selenium:true,overwrite:true},MEMO_DEFAULTS={proposals_enabled:true},HISTORY_SEARCH_DEFAULTS={pm_enabled:false};
const GROUP_DEFAULTS={copilot_agent:COPILOT_AGENT_DEFAULTS,orchestration:ORCHESTRATION_DEFAULTS,work_board:WORK_BOARD_DEFAULTS,approvals:APPROVAL_DEFAULTS,memo:MEMO_DEFAULTS,history_search:HISTORY_SEARCH_DEFAULTS};
const SETTINGS_CONTAINERS={work_board:'workBoardFields',copilot_agent:'copilotAgentFields',orchestration:'orchestrationFields',approvals:'approvalFields',memo:'memoFields',history_search:'historySearchFields',paths:'pathFields',python:'pythonFields',selenium:'seleniumFields',search:'searchFields',local:'localFields',limits:'budgetFields'};
Object.assign(ui,{approvalOperation:null,approvalContext:'',approvalChoiceTouched:false,browserFetchTouched:false,pythonTouched:false,browserOperationTouched:false,memoOperation:null,memoLoaded:false,memoBaseline:'',memoProposalOperation:null,memoProposalSignature:'',historySearchOperation:null});
NUMBER_BOUNDS.copilot_agent={startup_timeout_seconds:[5,1200],request_timeout_seconds:[5,1800],max_concurrent_requests:[1,16]};
NUMBER_BOUNDS.orchestration={delegation_level:[0,2],workers_per_pm:[1,16],max_delegation_depth:[1,3]};
NUMBER_BOUNDS.python={timeout_seconds:[1,600],max_memory_mb:[128,8192],max_output_bytes:[1024,1048576]};
NUMBER_BOUNDS.selenium={timeout_seconds:[10,300],max_memory_mb:[256,8192],max_output_chars:[1000,100000]};
const $ = id => document.getElementById(id);

function element(tag, className, text) {
  const node=document.createElement(tag);
  if(className)node.className=className;
  if(text!==undefined)node.textContent=String(text);
  return node;
}
function availableProfiles() {
  return (Array.isArray(ui.effectiveProviders)?ui.effectiveProviders:(ui.config?.providers||[])).filter(profile=>profile.enabled!==false&&profile.model&&profile.base_url);
}
function acceptConnectionSettings(response) {
  acceptServerInstance(response,true);acceptSettingsStorage(response);acceptHistoryStorage(response);acceptCredentialMetadata(response);
  invalidateSkillsCatalog('保存済み設定のスキル一覧は未確認です。ボタンで再読込してください。');
  ui.effectiveProviders=Array.isArray(response.effective_providers)?response.effective_providers:null;
  if(ui.config?.copilot_agent?.enabled===true&&availableProfiles().some(profile=>profile.id==='copilot-agent'))ui.copilotDefaultsPending=true;
  else ui.copilotDefaultsPending=false;
  ui.copilotAgentStatus=response.copilot_agent_status||null;renderCopilotStatus();
}
function renderCopilotStatus() {
  const status=ui.copilotAgentStatus,enabled=ui.config?.copilot_agent?.enabled===true;
  const labels={disabled:'オフ',stopped:'未起動',starting:'起動中',ready:'接続可能',error:'起動・接続エラー',stopping:'停止中'};
  const confirmed=status&&status.enabled===enabled;
  const state=confirmed?status.state:(enabled?'unknown':'disabled');
  let text=`Copilot Agent: ${labels[state]||'状態未確認'}`;
  if(confirmed&&typeof status.message==='string'&&status.message)text+=` — ${status.message}`;
  if(enabled&&state==='starting')text+=' Edge が開いた場合は、必要に応じてサインインしてください。準備完了を待っています。';
  if(enabled&&state==='ready'&&status.ready!==true)text='Copilot Agent: 状態未確認';
  for(const id of ['copilotAgentStatus','taskCopilotAgentStatus']){const node=$(id);if(!node)continue;node.hidden=id==='taskCopilotAgentStatus'&&!enabled;inlineStatus(node,text,state==='error');}
  const reconnect=$('reconnectCopilotAgent');if(reconnect)reconnect.disabled=!canReconnectCopilot();
}
function canReconnectCopilot() {
  return ui.authenticated&&ui.config?.copilot_agent?.enabled===true&&!ui.settingsLocked&&!ui.settingsDirty&&!ui.settingsSaving&&!ui.settingsReloading&&!ui.configStale&&!ui.copilotReconnectOperation&&!ui.credentialOperations.size&&Number.isSafeInteger(ui.configRevision)&&!['ready','starting','pending','stopping'].includes(ui.copilotAgentStatus?.state);
}
async function reconnectCopilotAgent() {
  if(!canReconnectCopilot())return;
  const action={revision:ui.configRevision,workspace:ui.workspaceGeneration};ui.copilotReconnectOperation=action;renderCopilotStatus();
  inlineStatus($('copilotReconnectStatus'),'再接続を要求しています…');
  const current=()=>ui.copilotReconnectOperation===action&&ui.configRevision===action.revision&&ui.workspaceGeneration===action.workspace;
  try{
    const response=await api('/api/copilot-agent-start',{method:'POST',body:{config_revision:action.revision}});
    if(!current())return;
    if(!validSavedSettings(response,action.revision)||JSON.stringify(response.config)!==JSON.stringify(ui.config)||!response.copilot_agent_status){const failure=new Error('再接続の応答を確認できませんでした。');failure.outcomeUnknown=true;throw failure;}
    ui.copilotAgentStatus=response.copilot_agent_status;renderCopilotStatus();
    inlineStatus($('copilotReconnectStatus'),'再接続の要求を受け付けました。接続状態は上の表示で確認できます。');
  }catch(error){
    if(!current())return;
    if(error.code==='settings_changed')ui.configStale=true;
    inlineStatus($('copilotReconnectStatus'),errorText(error)+(error.outcomeUnknown?' 自動で再送信しません。接続状態を確認してください。':''),true);
  }finally{
    if(ui.copilotReconnectOperation===action)ui.copilotReconnectOperation=null;
    renderCopilotStatus();setSettingsLock(true);ui.preflightKey='';schedulePreflight();
  }
}
function acceptServerInstance(response,configuration=false) {
  if(!Object.hasOwn(response,'instance_id')) {
    if(ui.instanceId!==null)throw new Error('サーバー起動の識別情報を確認できませんでした。画面を開き直してください。');
    return false;
  }
  const id=response.instance_id;
  if(typeof id!=='string'||!id||id.length>200||ui.retiredInstances.has(id))throw new Error('以前のサーバーの応答、または識別情報が不正な応答です。');
  if(ui.instanceId===id)return false;
  const changed=ui.instanceId!==null;if(changed)ui.retiredInstances.add(ui.instanceId);ui.instanceId=id;
  if(!changed)return false;
  ui.selectionGeneration++;ui.navigationGeneration++;ui.workspaceGeneration++;ui.credentialGeneration++;
  ui.selectedRun=null;ui.selectedAgent=null;ui.loadedDetail=null;ui.loadedEventsRun=null;ui.detailError=false;
  ui.unconfirmed.clear();ui.drafts.clear();ui.draftRevisions.clear();ui.draftQuestions.clear();ui.composerQuestion=null;closeQuestionNotifications();closeApprovalNotifications();ui.conversationViews.clear();ui.outputSelections.clear();
  invalidateWorkBoardContent();ui.workBoards.clear();ui.boardOwner=null;ui.boardComposingRun=null;ui.boardRedactionRevision=null;
  stopNetworkMotion();clearNetworkPreview();ui.networkNodes.clear();ui.networkViews.clear();ui.networkGesture=null;ui.networkSuppressClick=null;ui.networkLayoutKey='';ui.networkMailKey='';ui.activitySignature='';ui.runsSignature='';ui.rosterSignature='';
  $('teamMap').classList.remove('is-dragging');
  ui.logSignature='';ui.outputSignature='';ui.taskReuseCandidate=null;ui.startOperation=null;ui.startingRun=false;ui.stoppingRuns.clear();ui.stoppingAgents.clear();ui.restoringReceipt=null;ui.busyMessage=false;ui.messageOperation=null;
  ui.credentialOperations.clear();ui.secretSources={};ui.credentialStorage=null;ui.credentialRecoveryControls=[];renderCredentialStorage();ui.copilotAgentStatus=null;ui.copilotReconnectOperation=null;ui.historyStorage=null;
  ui.configStale=!configuration;clearCredentialInputs();
  invalidateSkillsCatalog('サーバーが変わりました。保存済み設定を確認してから一覧を再読込してください。');
  $('messageInput').value='';$('workBoardInput').value='';$('conversationLog').replaceChildren();$('resultText').textContent='';$('resultText').hidden=true;
  $('activityFeed').replaceChildren();$('taskReuseConfirm').hidden=true;$('taskReusePreview').textContent='';
  ui.state={runs:[],agents:[],events:[],resources:{}};renderState();renderHistoryStorage();
  notice('サーバーの再起動を確認しました。前の表示と送信状態を破棄し、保存履歴を読み直します。'+(configuration?'':' 新しい作業の前に設定を読み直してください。'));
  return true;
}
function archivedRun(run) { return run?.archived===true||run?.read_only===true; }
function archivedAgent(agent) { return archivedRun(agent)||Boolean(agent&&archivedRun(ui.state.runs.find(run=>run.id===agent.run_id))); }
function displayStatus(item) { return (archivedRun(item)||archivedAgent(item))&&ACTIVE_STATUSES.has(item?.status)?'interrupted':item?.status; }
function acceptHistoryStorage(response) {
  if(Object.hasOwn(response,'history_storage'))ui.historyStorage=response.history_storage;
  renderHistoryStorage();
}
function renderHistoryStorage() {
  const storage=ui.historyStorage,known=storage?.enabled===true&&['ready','error'].includes(storage.status);
  const failed=known&&storage.status==='error';
  $('historyRetention').textContent=failed?'履歴を保存・読み込みできません。必要な報告は .txt 保存してください。':known?'表示用の会話・作業履歴を自動保存します。再起動後は閲覧専用です。':'履歴の保存状態を確認中です。必要な報告は .txt 保存できます。';
  $('historyStoragePath').textContent=known&&typeof storage.path==='string'?storage.path:'保存先は未確認です';
  const limits=[['max_runs','作業'],['max_run_bytes','バイト／作業'],['max_total_bytes','バイト合計']].filter(([key])=>Number.isSafeInteger(storage?.[key])&&storage[key]>0).map(([key,label])=>`${storage[key].toLocaleString('ja-JP')} ${label}`);
  $('historyStorageLimits').textContent=limits.length?'保存上限: '+limits.join(' · '):'';
  const message=failed?'履歴の保存・読み込みで問題があります。'+(typeof storage.error==='string'&&storage.error?` ${storage.error}`:' 保存先を確認してください。')+' 保存済みであると判断せず、必要な報告を .txt 保存してください。':'';
  $('historyStorageError').hidden=!failed;
  if($('historyStorageError').textContent!==message)$('historyStorageError').textContent=message;
}
function renderArchiveNotice(run) {
  const archived=archivedRun(run);$('archiveNotice').hidden=!archived;
  const saved=Number.isFinite(run?.history_saved_at)?localTime(run.history_saved_at):'';
  $('archiveNotice').textContent=archived?`保存した履歴を表示しています（閲覧専用）${saved?` · 保存時刻 ${saved}`:''}。${displayStatus(run)==='interrupted'?`終了時に未完了だった作業です${run.original_status?`（終了前: ${statusLabel(run.original_status)}）`:''}。`:''}自動再開はしません。続ける場合は「この依頼を新しい下書きに使う」から、新しい作業として開始してください。`:'';
  $('workspaceMode').textContent=archived?'保存履歴（閲覧のみ）':'';
}
function statusLabel(value) { return STATUS_LABELS[value]||String(value||'待機'); }
function profileLabel(profile) { return profile ? `${profile.label||profile.id}${profile.model?' · '+profile.model:''}` : '未設定'; }
const PROFILE_KINDS={local:'Local / Chat Completions',openai:'OpenAI / Responses',anthropic:'Anthropic / Messages'};
function configuredProfile(agent) {
  const profile=agent?.configured_profile;
  return profile&&['id','label','kind','model'].every(key=>typeof profile[key]==='string')&&profile.id===agent.profile_id&&Object.hasOwn(PROFILE_KINDS,profile.kind)?profile:null;
}
function configuredProfileLabel(agent) {
  const profile=configuredProfile(agent);
  const replaced=Array.isArray(agent?.recovery?.history)&&agent.recovery.history.some(item=>item?.action==='handoff');
  return profile?`${replaced?'現在の担当設定（開始時に許可）':'開始時の設定'}: ${profileLabel(profile)} · ${PROFILE_KINDS[profile.kind]}`:'開始時の設定情報なし';
}
function lines(value) { return String(value||'').split(/\r?\n/).map(s=>s.trim()).filter(Boolean); }
function localTime(value) {
  if(!value)return '';
  const date=new Date(typeof value==='number'?(value<1e12?value*1000:value):value);
  return Number.isNaN(date.getTime())?'':date.toLocaleTimeString('ja-JP',{hour:'2-digit',minute:'2-digit'});
}
function getRun() { return ui.state.runs.find(run=>run.id===ui.selectedRun)||null; }
function getAgent() { return ui.state.agents.find(agent=>agent.id===ui.selectedAgent&&agent.run_id===ui.selectedRun)||null; }
function errorText(error) { return error&&error.message?error.message:String(error||'処理に失敗しました'); }
function notice(text,error=false) { ui.noticeGeneration++;$('globalNotice').hidden=!text;$('globalNotice').textContent=text;$('globalNotice').classList.toggle('error',error); }
function actionNotice(action,text,error=false) {
  if(action.noticeGeneration!==ui.noticeGeneration)return;
  notice(text,error);action.noticeGeneration=ui.noticeGeneration;
}
function inlineStatus(node,text,error=false) { node.textContent=text;node.classList.toggle('error',error); }
function setConnection(online,text) { ui.networkConnected=online===true;if(!online){ui.networkPreviewReady=false;stopNetworkMotion();clearNetworkHover();}paintNetworkMotionState();renderNetworkPreview();$('connectionDot').classList.toggle('online',online);$('connectionDot').classList.toggle('error',!online);$('connectionStatus').textContent=text;preserveControlFocus(()=>{renderCoordinationMonitor(getRun(),ui.state.agents.filter(a=>a.run_id===ui.selectedRun));renderFormation(getRun());});renderInspector(getAgent());renderQuestionNotice(questionEntries()); }

async function api(path,options={}) {
  const requestInstance=ui.instanceId,method=String(options.method||'GET').toUpperCase();
  const mutation=!['GET','HEAD','OPTIONS'].includes(method),bootstrap=path==='/api/bootstrap';
  const headers={'Accept':'application/json',...(options.headers||{})};
  if(mutation&&!bootstrap&&requestInstance!==null)headers['X-Workbench-Instance']=requestInstance;
  if(options.body!==undefined)headers['Content-Type']='application/json';
  let response;
  try { response=await fetch(path,{cache:'no-store',credentials:'same-origin',signal:AbortSignal.timeout(30000),...options,headers,body:options.body===undefined?undefined:JSON.stringify(options.body)}); }
  catch (error) { const failure=new Error(error.name==='TimeoutError'?'応答を確認できませんでした。再送信する前に、実行一覧と作業の状態を確認してください。':'接続できません。Agent Workbench のサーバーが起動しているか確認してください。');failure.outcomeUnknown=true;throw failure; }
  let data;try { data=await response.json(); } catch (_) { /* report the HTTP status below */ }
  if(!data||typeof data!=='object'||Array.isArray(data)){
    if(response.ok){const failure=new Error('応答の形式を確認できませんでした。');failure.outcomeUnknown=true;throw failure;}
    data={};
  }
  if((requestInstance!==null&&requestInstance!==ui.instanceId)||ui.retiredInstances.has(data.instance_id)){const failure=new Error('以前のサーバーの応答は適用しません。最新の状態を確認してください。');failure.outcomeUnknown=Boolean(options.method&&options.method!=='GET');throw failure;}
  if(!response.ok||data.ok===false) {
    if(response.status===409&&data.code==='instance_changed') {
      acceptServerInstance(data);ui.configStale=true;clearCredentialInputs();setSettingsLock(true);
      await pollState(true);
      const failure=new Error('サーバーが再起動したため、この処理は実行されませんでした。最新の作業と保存済み設定を確認してから、必要な操作を行ってください。自動再送信はしません。');
      failure.code='instance_changed';failure.outcomeUnknown=false;notice(failure.message,true);throw failure;
    }
    if(response.status===401) { ui.authenticated=false;setConnection(false,'認証が必要です');throw new Error('起動時に表示された専用リンクから開き直してください。'); }
    const failure=new Error(String(data.error||`リクエストに失敗しました（${response.status}）`));failure.outcomeUnknown=response.status>=500||data.operation_status==='uncertain';failure.code=data.code;throw failure;
  }
  return data;
}

function delegationLabel(value) { return Number.isInteger(value)&&value>=0&&value<=2?DELEGATION_LABELS[value]:'未記録'; }
function delegationDepthLabel(value) { return Number.isInteger(value)&&value>=1&&value<=3?`${value}（${['','子','孫','ひ孫'][value]}まで）`:'未記録'; }
function savedDelegationDepth() { const policy=ui.config?.orchestration,value=policy&&Object.hasOwn(policy,'max_delegation_depth')?policy.max_delegation_depth:3;return Number.isInteger(value)&&value>=1&&value<=3?value:null; }
function rangeLabel(key,value) { return key==='delegation_level'?delegationLabel(Number(value)):key==='workers_per_pm'?`${value} 人`:key==='max_delegation_depth'?delegationDepthLabel(Number(value)):`${value} リクエスト`; }
function makeField(spec,value,prefix) {
  const [key,label,type,extra,step,help,max]=spec,id=`${prefix}-${key}`;
  if(type==='radio'){
    const group=element('fieldset','field radio-field');group.appendChild(element('legend','',label));
    for(const [choice,text] of extra){const row=element('label','choice'),input=element('input');input.type='radio';input.name=id;input.value=choice;input.id=`${id}-${choice}`;input.dataset.key=key;input.checked=value===choice;row.htmlFor=input.id;row.append(input,element('span','',text));group.appendChild(row);}
    if(help)group.appendChild(element('small','',help));
    return group;
  }
  const wrap=element('div','field'+(type==='checkbox'?' checkbox-field':''));
  const name=element('label','',label);name.htmlFor=id;
  let input;
  if(type==='select') { input=element('select');for(const [v,t] of extra){const option=element('option','',t);option.value=v;input.appendChild(option);} }
  else if(type==='paths') { input=element('textarea','path-input');input.rows=4;input.placeholder=extra||''; }
  else { input=element('input');input.type=type;if(['text','url'].includes(type))input.placeholder=extra||''; }
  input.id=id;input.dataset.key=key;input.autocomplete='off';
  if(type==='number'||type==='range'){const bounds=prefix.startsWith('profile-')?(key==='context_window_tokens'?[0,2000000]:[5,1800]):NUMBER_BOUNDS[prefix]?.[key];input.min=String(bounds?.[0]??extra??0);input.step=step||'1';input.required=true;if(bounds||max!==undefined)input.max=String(bounds?.[1]??max);if(key==='max_vram_mb')input.step='1';}
  if(type==='checkbox'){input.checked=value===true;wrap.append(input,name);}
  else {input.value=type==='paths'?(Array.isArray(value)?value.join('\n'):''):String(value??'');wrap.append(name,input);}
  if(type==='range'){
    const output=element('output','range-value');output.setAttribute('for',id);output.id=`${id}-value`;wrap.append(output);
    const update=()=>{output.textContent=rangeLabel(key,input.value);input.setAttribute('aria-valuetext',output.textContent);};
    input.addEventListener('input',update);input.addEventListener('change',update);update();
  }
  if(help)wrap.appendChild(element('small','',help));
  return wrap;
}
function inputValue(input) {
  if(input.type==='checkbox')return input.checked;
  if(input.type==='number'||input.type==='range'){const n=Number(input.value);if(!Number.isFinite(n)||input.value==='')throw new Error('数値の設定を確認してください。');return n;}
  if(input.classList.contains('path-input'))return lines(input.value);
  return input.value.trim();
}
function invalidateDiagnostics() { ui.settingsRevision++;document.querySelectorAll('[data-probe-result]').forEach(node=>{node.textContent='設定または画面が変わりました。必要ならモデル一覧を再確認してください。';node.classList.remove('error');}); }
function markSettingsDirty() { ui.settingsDraftGeneration++;invalidateDiagnostics();ui.credentialGeneration++;ui.settingsDirty=true;clearCredentialInputs();setSettingsLock(true);inlineStatus($('settingsStatus'),'未保存の変更があります。キーの入力前に設定を保存するか、変更を破棄してください。'); }
function secretStatusText(configured,info) {
  const labels={session:'今回の起動中のキー',saved:'このPCのWindowsユーザーに暗号化保存したキー',environment:'環境変数のキー',none:'キー未設定'};
  if(info&&Object.hasOwn(labels,info.source)&&typeof info.saved==='boolean')return `${labels[info.source]}${info.saved?' · 暗号化保存あり':''}。値は取得・再表示しません。`;
  return configured?'キー設定あり（保存方法は未確認）。値は画面に取得しません。':'キー未設定。必要ならキーを入力するか、環境変数の参照先を確認してください。';
}
function canSaveCredential() { return ui.credentialStorage?.supported===true&&ui.credentialStorage?.available===true; }
function affectedCredentialIds() { return ui.credentialStorage?.status==='identity_mismatch'&&Array.isArray(ui.credentialStorage?.affected_ids)?[...new Set(ui.credentialStorage.affected_ids.filter(id=>typeof id==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(id)))]:[]; }
function acceptCredentialMetadata(response) {
  ui.secretSources=response.secret_sources&&typeof response.secret_sources==='object'&&!Array.isArray(response.secret_sources)?response.secret_sources:{};
  ui.credentialStorage=response.credential_storage&&typeof response.credential_storage==='object'&&!Array.isArray(response.credential_storage)?response.credential_storage:null;
  renderCredentialStorage();
}
function renderCredentialStorage() {
  const storage=ui.credentialStorage,known=storage&&typeof storage.supported==='boolean'&&typeof storage.available==='boolean';
  const text=!known?'暗号化保存の利用状態は未確認です。':canSaveCredential()?'このPC・このWindowsユーザーで暗号化保存できます。同じ保存先からの再起動・更新後に使えます。':storage.supported?'暗号化保存を利用できません。'+(typeof storage.error==='string'&&storage.error?` ${storage.error}`:' 保存先を確認してください。'):'この環境では暗号化保存に対応していません。この起動中のみの入力、または環境変数を使ってください。';
  inlineStatus($('credentialStorageStatus'),text,Boolean(known&&storage.supported&&!storage.available));
  $('credentialStoragePath').textContent=known&&typeof storage.path==='string'&&storage.path?`暗号化キーの保存先: ${storage.path}`:'';
  const recovery=$('credentialRecovery');recovery.replaceChildren();ui.credentialRecoveryControls=[];
  for(const id of affectedCredentialIds()){
    const row=element('div','credential-recovery-row'),label=element('p','',`保存済み接続先と一致しないキー: ${id}`),button=element('button','button secondary','この入力・保存したキーを削除'),result=element('p','inline-status');
    button.type='button';button.dataset.credential='true';button.dataset.credentialAction='clear';button.dataset.credentialProfile=id;result.setAttribute('role','status');
    const control={id,orphan:true,input:{value:''},button,clear:button,storage:{value:'session'},status:result,result,target:null};
    button.addEventListener('click',()=>setCredential(control,true));ui.credentialRecoveryControls.push(control);row.append(label,button,result);recovery.appendChild(row);
  }
  recovery.hidden=!ui.credentialRecoveryControls.length;refreshCredentialControls();
}
function refreshSecretStatus(status) {
  ui.secretStatus=status||{};
  $('profilesEditor').querySelectorAll('.profile-editor').forEach(card=>{const id=card.querySelector('[data-key="id"]').value.trim();card.querySelector('.secret-status').textContent=secretStatusText(ui.secretStatus[id],ui.secretSources[id]);});
  const search=$('searchFields')._credential;if(search)search.status.textContent=secretStatusText(ui.secretStatus.search,ui.secretSources.search);
}

function savedCredentialTarget(id) {
  // The search key exists only for Brave Search, and only for its fixed endpoint.
  if(id==='search')return ui.config?.search?.provider==='brave'?{id,kind:'Brave Search',endpoint:BRAVE_SEARCH_ENDPOINT,proxy:ui.config.search.proxy_url||''}:null;
  const profile=ui.config?.providers?.find(item=>item.id===id);
  return profile?{id,kind:PROFILE_KINDS[profile.kind],endpoint:profile.base_url,proxy:profile.proxy_url||''}:null;
}
function credentialTargetText(id) {
  const target=savedCredentialTarget(id);
  if(target)return `保存済み接続先: ${target.id} · ${target.kind} · ${target.endpoint} · プロキシ: ${target.proxy||'なし'}`;
  return '新しいプロファイルは、接続先の設定を保存してからキーを入力してください。';
}
function credentialControls() {
  const search=$('searchFields')._credential;
  return [...[...$('profilesEditor').querySelectorAll('.profile-editor')].flatMap(card=>card._credential?[card._credential]:[]),...(search?[search]:[])];
}
// The Brave Search key uses the same set / encrypt / delete controls as a model
// key. They exist only while the saved search engine is Brave Search.
function syncSearchKeyControl() {
  const container=$('searchFields'),wanted=ui.config?.search?.provider==='brave';
  if(!wanted){if(container._credential){container._credential.row.remove();container._credential=null;}return;}
  if(container._credential)return;
  const row=element('div','field full search-key'),secretRow=element('div','profile-secret'),secretField=element('div','field'),secretLabel=element('label','','Brave Search の API キー');
  const storageField=element('div','field credential-storage-field'),storageLabel=element('label','','キーの保存方法'),storage=element('select'),modeHelp=element('small');
  storage.id='searchKeyStorage';storageLabel.htmlFor=storage.id;storage.dataset.credential='true';
  const sessionOption=element('option','','この起動中のみ'),savedOption=element('option','','このWindowsユーザーに暗号化保存');sessionOption.value='session';savedOption.value='saved';
  storage.append(sessionOption,savedOption);storage.value='session';storageField.append(storageLabel,storage,modeHelp);
  const secret=element('input');secret.type='password';secret.autocomplete='new-password';secret.id='searchKeyInput';secretLabel.htmlFor=secret.id;secret.dataset.credential='true';
  secret.placeholder='空欄では現在のキー設定を変更しません';secretField.append(secretLabel,secret);
  const save=element('button','button secondary','キーをセット');save.type='button';save.id='searchKeySet';save.dataset.credential='true';save.dataset.credentialAction='set';save.dataset.credentialProfile='search';
  const clear=element('button','button minor credential-clear','入力・保存したキーを削除');clear.type='button';clear.id='searchKeyClear';clear.dataset.credential='true';clear.dataset.credentialAction='clear';clear.dataset.credentialProfile='search';
  const status=element('p','secret-status',secretStatusText(ui.secretStatus.search,ui.secretSources.search));
  const target=element('p','credential-target muted small'),result=element('p','inline-status credential-result');result.setAttribute('role','status');
  const help=element('p','muted small','キーは Brave Search の接続先（固定）にだけ送ります。設定ファイル・履歴・環境変数には保存しません。キーは Brave Search API のページで取得できます。');
  secretRow.append(storageField,secretField,save,clear,status);row.append(secretRow,target,help,result);container.appendChild(row);
  const control=container._credential={id:'search',row,input:secret,button:save,clear,storage,savedOption,modeHelp,status,result,target};
  storage.addEventListener('change',()=>refreshCredentialControls());clear.addEventListener('click',()=>setCredential(control,true));
  save.addEventListener('click',()=>setCredential(control));
  secret.addEventListener('keydown',event=>{if(event.isComposing||event.keyCode===229)return;if(event.key==='Enter'){event.preventDefault();setCredential(control);}});
}
function clearCredentialInputs() { credentialControls().forEach(control=>{control.input.value='';}); }
function canSetCredential(id) {
  return ui.authenticated&&Number.isInteger(ui.configRevision)&&!ui.configStale&&!ui.settingsDirty&&!ui.settingsSaving&&!ui.settingsReloading&&
    !ui.credentialOperations.has(id)&&Boolean(savedCredentialTarget(id));
}
function canClearCredential(id) {
  return ui.authenticated&&Number.isInteger(ui.configRevision)&&!ui.configStale&&!ui.settingsDirty&&!ui.settingsSaving&&!ui.settingsReloading&&
    !ui.credentialOperations.has(id)&&(Boolean(savedCredentialTarget(id))||affectedCredentialIds().includes(id));
}
function refreshCredentialControls() {
  syncSearchKeyControl();
  for(const control of credentialControls()){
    const allowed=canSetCredential(control.id),mode=control.storage?.value||'session';
    control.input.disabled=!allowed;control.button.disabled=!allowed||(mode==='saved'&&!canSaveCredential());
    if(control.storage){control.storage.disabled=!allowed;control.savedOption.disabled=!canSaveCredential();}
    if(control.clear)control.clear.disabled=!canClearCredential(control.id);
    if(control.modeHelp)control.modeHelp.textContent=mode==='saved'?'このPC・このWindowsユーザーに暗号化保存します。別PCや別ユーザーへのコピーでは使えません。':'新しいキーをセットすると、以前に暗号化保存したキーは削除され、この起動中だけ使います。';
    control.button.textContent=mode==='saved'?'キーを暗号化保存':'キーをセット';
    if(control.target)control.target.textContent=credentialTargetText(control.id);
  }
  for(const control of ui.credentialRecoveryControls)control.button.disabled=!canClearCredential(control.id);
}
function validCredentialReceipt(response,id,action,clearing) {
  if(!response||response.ok!==true||response.id!==id||response.config_revision!==action.revision||response.storage!==action.storage||typeof response.configured!=='boolean'||typeof response.saved!=='boolean')return false;
  const source=response.source,storage=response.credential_storage;
  if(!['session','saved','environment','none'].includes(source)||response.configured!==(source!=='none')||response.saved!==(source==='saved'))return false;
  if(!storage||typeof storage.supported!=='boolean'||typeof storage.available!=='boolean')return false;
  return clearing?['environment','none'].includes(source):source===action.storage&&(action.storage!=='saved'||storage.supported===true&&storage.available===true);
}
async function setCredential(control,clearing=false) {
  const id=control.id,storage=control.storage?.value||'session';
  if(clearing?!canClearCredential(id):!canSetCredential(id))return;
  if(!['session','saved'].includes(storage))return;
  if(!clearing&&storage==='saved'&&!canSaveCredential()){inlineStatus(control.result,'暗号化保存を利用できません。保存状態を確認してください。',true);return;}
  if(!clearing&&!control.input.value){inlineStatus(control.result,'セットする API キーを入力してください。',true);return;}
  const key=clearing?'':control.input.value;control.input.value='';
  const action={revision:ui.configRevision,generation:ui.credentialGeneration,workspace:ui.workspaceGeneration,instance:ui.instanceId,storage};
  const current=()=>ui.credentialOperations.get(id)===action&&action.revision===ui.configRevision&&action.generation===ui.credentialGeneration&&
    action.workspace===ui.workspaceGeneration&&action.instance===ui.instanceId&&$('settingsDialog').open&&control.id===id&&!ui.settingsDirty;
  ui.credentialOperations.set(id,action);invalidateWorkBoardContent();invalidateDiagnostics();setSettingsLock(true);
  inlineStatus(control.result,clearing?'入力・暗号化保存したキーを削除しています…':storage==='saved'?'保存済み接続先のキーを暗号化保存しています…':'保存済み接続先のキーをセットしています…');
  try {
    const response=await api('/api/secrets',{method:'POST',body:{id,key,storage,config_revision:action.revision}});
    if(!validCredentialReceipt(response,id,action,clearing)){
      const failure=new Error('キーの更新応答を確認できませんでした。');failure.outcomeUnknown=true;throw failure;
    }
    if(!current())return;
    ui.secretStatus[id]=response.configured;ui.secretSources[id]={source:response.source,saved:response.saved};ui.credentialStorage=response.credential_storage;
    refreshSecretStatus(ui.secretStatus);renderCredentialStorage();
    const message=clearing?'入力・保存したキーを削除しました。'+(response.source==='environment'?'環境変数のキーは引き続き使用します。':'キーは未設定です。'):storage==='saved'?'キーを暗号化保存しました。同じPC・Windowsユーザーの次回起動でも使えます。有効性は未確認です。':'キーをセットしました。以前の暗号化保存は削除し、この起動中だけ使います。有効性は未確認です。';
    inlineStatus(control.orphan?$('credentialStorageActionStatus'):control.result,message+(clearing?'':' 接続確認・自動再試行は行いません。待機中の作業には、必要なら明示的な指示を送って再試行してください。'));
  } catch(error) {
    if(!current())return;
    if(error.code==='settings_changed'){ui.configStale=true;clearCredentialInputs();}
    inlineStatus(control.result,errorText(error)+(error.outcomeUnknown?' 更新されたかどうかは未確認です。自動再送信はしません。キー設定の有無だけでは今回の更新を確認できません。':''),true);
  } finally {
    if(ui.credentialOperations.get(id)===action)ui.credentialOperations.delete(id);
    invalidateWorkBoardContent();renderWorkBoard(getRun());
    invalidateDiagnostics();setSettingsLock(true);schedulePreflight();
  }
}
async function discardSettings() {
  if(ui.settingsSaving||ui.settingsReloading||ui.credentialOperations.size)return;
  const workspace=ui.workspaceGeneration;ui.settingsReloading=true;ui.credentialGeneration++;clearCredentialInputs();setSettingsLock(true);
  inlineStatus($('settingsStatus'),'保存済み設定を読み直しています…');
  try {
    const response=await api('/api/config');
    if(workspace!==ui.workspaceGeneration||!$('settingsDialog').open)return;
    if(!validSavedSettings(response,response.config_revision))throw new Error('保存済み設定を確認できませんでした。');
    ui.config=response.config;applyFacePreferences(response.preferences);applyLayoutPreference(response.layout);ui.configRevision=response.config_revision;ui.configStale=false;ui.secretStatus=response.secret_status||{};acceptConnectionSettings(response);
    renderSettings();invalidateDiagnostics();renderProfileChoices(true);inlineStatus($('settingsStatus'),'未保存の変更を破棄し、保存済み設定を読み直しました。');
  } catch(error){if(workspace===ui.workspaceGeneration&&$('settingsDialog').open)inlineStatus($('settingsStatus'),errorText(error),true);}
  finally{ui.settingsReloading=false;setSettingsLock(true);schedulePreflight();}
}

function validSavedSettings(response,revision) {
  const record=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
  if(!record(response)||!Number.isSafeInteger(response.config_revision)||response.config_revision<0||response.config_revision!==revision)return false;
  const config=response.config,status=response.secret_status;
  if(!record(config)||config.version!==1||typeof config.system_policy!=='string'||!record(status)||typeof status.search!=='boolean')return false;
  if(!Array.isArray(config.providers)||!config.providers.length||new Set(config.providers.map(p=>p?.id)).size!==config.providers.length)return false;
  if(!config.providers.every(p=>record(p)&&PROFILE_FIELDS.every(([key,,type])=>type==='number'?Number.isFinite(p[key]):typeof p[key]==='string'||key==='fallback_profile_id'&&p[key]===undefined)&&
    p.id&&Object.hasOwn(PROFILE_KINDS,p.kind)&&typeof p.enabled==='boolean'&&typeof status[p.id]==='boolean'))return false;
  return Object.entries(FIELD_GROUPS).every(([group,specs])=>['copilot_agent','orchestration','approvals','memo','history_search'].includes(group)&&config[group]===undefined||record(config[group])&&specs.every(([key,,type])=>{
    const value=config[group][key];
    if(group==='copilot_agent'&&key==='request_timeout_seconds')return !Object.hasOwn(config[group],key)||(Number.isFinite(value)&&value>=5&&value<=1800);
    if(group==='orchestration'&&key==='max_delegation_depth')return !Object.hasOwn(config[group],key)||(Number.isInteger(value)&&value>=1&&value<=3);
    if(type==='paths')return Array.isArray(value)&&value.every(path=>typeof path==='string');
    if(type==='checkbox')return typeof value==='boolean';
    return type==='number'||type==='range'?Number.isFinite(value):typeof value==='string';
  }));
}
function acceptSettingsStorage(response) {
  if(response.settings_storage&&typeof response.settings_storage.path==='string')ui.settingsStorage=response.settings_storage;
  $('settingsStorage').textContent=ui.settingsStorage?.path?'保存先: '+ui.settingsStorage.path:'保存先は通常 %LOCALAPPDATA%\\AgentWorkbench\\settings.json です。';
  const warnings=ui.settingsStorage?.warnings;
  inlineStatus($('settingsRecovery'),Array.isArray(warnings)&&warnings.length?'保存済み設定を保持しています。見つからない場所を修正して保存するまで作業を開始できません。 '+warnings.join(' '):'',Boolean(warnings?.length));
}
function settingsTransferBlocked() {
  return !ui.authenticated||ui.settingsLocked||ui.settingsSaving||ui.settingsReloading||ui.credentialOperations.size>0||ui.configStale||!Number.isSafeInteger(ui.configRevision);
}
async function exportSettings() {
  if(settingsTransferBlocked())return;
  const workspace=ui.workspaceGeneration;
  try {
    const backup=await api('/api/config/export');
    if(workspace!==ui.workspaceGeneration||!$('settingsDialog').open)return;
    if(backup.format!=='agent-workbench-settings'||backup.format_version!==1||!backup.config)throw new Error('設定のバックアップ応答を確認できませんでした。');
    // Only the server's saved public configuration is downloaded, never form/key inputs.
    downloadSettingsJson(JSON.stringify(backup,null,2)+'\n','AgentWorkbench-settings.json');
    inlineStatus($('settingsTransferStatus'),'保存済み設定のダウンロードを開始しました。未保存の編集は含みません。');
  } catch(error){if(workspace===ui.workspaceGeneration&&$('settingsDialog').open)inlineStatus($('settingsTransferStatus'),errorText(error),true);}
}
async function importSettingsFile(file) {
  if(!file||settingsTransferBlocked())return;
  if(file.size>512*1024){inlineStatus($('settingsTransferStatus'),'設定ファイルは512 KB以内にしてください。',true);return;}
  const action={workspace:ui.workspaceGeneration,revision:ui.configRevision,draft:ui.settingsDraftGeneration};
  const owns=()=>ui.settingsTransferOperation===action&&action.workspace===ui.workspaceGeneration&&action.revision===ui.configRevision&&action.draft===ui.settingsDraftGeneration&&$('settingsDialog').open&&!ui.settingsLocked&&!ui.configStale;
  ui.settingsTransferOperation=action;ui.settingsReloading=true;clearCredentialInputs();setSettingsLock(true);
  inlineStatus($('settingsTransferStatus'),'設定ファイルを確認しています…');
  try {
    const contents=await file.text();if(!owns())return;
    let backup;try{backup=JSON.parse(contents.replace(/^\uFEFF/,''));}catch(_){throw new Error('JSON形式の設定ファイルを選んでください。');}
    const response=await api('/api/config/import-preview',{method:'POST',body:{config_revision:action.revision,backup}});
    if(!owns())return;
    const status={...Object.fromEntries((response.config?.providers||[]).map(profile=>[profile.id,false])),search:false};
    if(!validSavedSettings({...response,secret_status:status},action.revision)||!Array.isArray(response.warnings)||!response.warnings.every(w=>typeof w==='string'))throw new Error('読み込んだ設定を確認できませんでした。');
    // Keep the saved baseline and task drafts intact until the normal Save succeeds.
    renderSettings(response.config);markSettingsDirty();
    inlineStatus($('settingsTransferStatus'),'設定を編集欄へ読み込みました。内容を確認して「設定を保存」を押してください。 '+response.warnings.join(' '));
  } catch(error){if(owns()){if(error.code==='settings_changed')ui.configStale=true;inlineStatus($('settingsTransferStatus'),errorText(error),true);}}
  finally{if(ui.settingsTransferOperation===action){ui.settingsTransferOperation=null;ui.settingsReloading=false;setSettingsLock(true);schedulePreflight();}}
}
async function saveSettings(event) {
  event.preventDefault();if(ui.settingsLocked||ui.settingsSaving||ui.settingsReloading||ui.credentialOperations.size||ui.configStale)return;
  let config;
  try{config=collectConfig();}catch(error){inlineStatus($('settingsStatus'),errorText(error),true);return;}
  if(!Number.isSafeInteger(ui.configRevision)||ui.configRevision<0){ui.configStale=true;setSettingsLock(true);return;}
  const action={config,revision:ui.configRevision,draft:ui.settingsDraftGeneration,workspace:ui.workspaceGeneration};
  const owns=()=>ui.settingsSaveOperation===action&&action.workspace===ui.workspaceGeneration&&action.draft===ui.settingsDraftGeneration&&$('settingsDialog').open;
  ui.settingsSaveOperation=action;ui.settingsSaving=true;clearCredentialInputs();setSettingsLock(true);inlineStatus($('settingsStatus'),'保存しています…');
  try {
    const response=await api('/api/config',{method:'PUT',body:{config_revision:action.revision,config:action.config}});
    if(!validSavedSettings(response,action.revision+1)){const failure=new Error('設定の保存応答を確認できませんでした。');failure.outcomeUnknown=true;throw failure;}
    if(ui.settingsSaveOperation!==action||ui.configRevision!==action.revision)return;
    // Acceptance updates the saved baseline even after close. It never submits,
    // discards, defaults or clamps the separate current task/settings drafts.
    let sameDraft=false;try{sameDraft=action.draft===ui.settingsDraftGeneration&&JSON.stringify(collectConfig())===JSON.stringify(action.config);}catch(_){}
    ui.config=response.config;applyFacePreferences(response.preferences);applyLayoutPreference(response.layout);ui.configRevision=response.config_revision;ui.configStale=false;ui.secretStatus=response.secret_status;ui.credentialGeneration++;acceptConnectionSettings(response);
    ui.settingsDirty=!sameDraft;
    if(sameDraft){
      $('profilesEditor').querySelectorAll('.profile-editor').forEach(card=>{card._credential.id=inputValue(card.querySelector('[data-key="id"]'));});
      if(JSON.stringify(action.config.search)!==JSON.stringify(response.config.search))$('searchFields')._syncSavedSearch(response.config.search);
    }
    if(owns())invalidateDiagnostics();else ui.settingsRevision++;
    preserveControlFocus(()=>renderProfileChoices(true),()=>$('pmProfile'));
    if(owns()&&sameDraft){refreshSecretStatus(response.secret_status);inlineStatus($('settingsStatus'),'設定を保存しました。');}
  } catch(error) {
    if(ui.settingsSaveOperation!==action)return;
    if(error.outcomeUnknown||error.code==='settings_changed'){ui.configStale=true;if(owns()){clearCredentialInputs();invalidateDiagnostics();}else ui.settingsRevision++;}
    if(owns())inlineStatus($('settingsStatus'),errorText(error)+(error.outcomeUnknown?' 保存されたかどうかは未確認です。自動再送信はしません。変更内容を控えてから、保存済み設定を読み直してください。':error.code==='settings_changed'?' この下書きは保存していません。変更内容を控えてから、保存済み設定を読み直してください。':error.code==='saved_credential_identity_change'?' この下書きは保存していません。変更内容を控え、保存済み設定を読み直して該当のキーを削除してから、接続先の変更をやり直してください。':''),true);
  } finally {
    if(ui.settingsSaveOperation===action){ui.settingsSaveOperation=null;ui.settingsSaving=false;}
    setSettingsLock(true);schedulePreflight();
  }
}

function appendProfile(profile,index,expanded=true,saved=true) {
  const card=element('section','profile-editor');card.dataset.index=String(index);card._original={...profile};
  const toolbar=element('div','profile-toolbar'),heading=element('div','profile-heading-group');
  const title=element('h3','profile-title',profile.label||profile.id||'新しいプロファイル');
  const enabled=makeField(['enabled','使用する','checkbox'],profile.enabled!==false,`profile-${index}`);enabled.classList.add('choice');
  heading.append(title,enabled);toolbar.appendChild(heading);
  const actions=element('div','profile-actions'),toggle=element('button','button minor',expanded?'閉じる':'編集'),probe=element('button','button minor','モデル一覧を確認'),remove=element('button','button minor remove','削除');
  toggle.type='button';toggle.dataset.readonly='true';toggle.setAttribute('aria-expanded',String(expanded));probe.type='button';probe.dataset.probe='true';remove.type='button';actions.append(toggle,probe,remove);toolbar.appendChild(actions);card.appendChild(toolbar);
  const content=element('div','profile-content');content.hidden=!expanded;card.classList.toggle('collapsed',!expanded);content.id=`profile-content-${index}`;toggle.setAttribute('aria-controls',content.id);
  toggle.addEventListener('click',()=>{content.hidden=!content.hidden;card.classList.toggle('collapsed',content.hidden);toggle.textContent=content.hidden?'編集':'閉じる';toggle.setAttribute('aria-expanded',String(!content.hidden));});
  const fields=element('div','profile-fields');PROFILE_FIELDS.forEach(spec=>fields.appendChild(makeField(spec,profile[spec[0]],`profile-${index}`)));content.appendChild(fields);card.appendChild(content);
  card.querySelector('[data-key="id"]').required=true;card.querySelector('[data-key="id"]').pattern='[A-Za-z][A-Za-z0-9_\\-]{0,63}';
  card.querySelector('[data-key="id"]').title='英字で始まる64文字以内の半角英数字・ハイフン・アンダースコア';
  card.querySelector('[data-key="base_url"]').required=true;
  card.querySelector('[data-key="label"]').addEventListener('input',event=>{title.textContent=event.target.value||'新しいプロファイル';refreshFallbackChoices();});
  card.querySelector('[data-key="id"]').addEventListener('input',()=>refreshFallbackChoices());
  const fallback=card.querySelector('[data-key="fallback_profile_id"]');fallback.dataset.value=String(profile.fallback_profile_id||'');
  fallback.addEventListener('change',()=>{fallback.dataset.value=fallback.value;});
  const secretRow=element('div','profile-secret'),secretField=element('div','field'),secretLabel=element('label','', 'API キー（任意）');
  const storageField=element('div','field credential-storage-field'),storageLabel=element('label','','キーの保存方法'),storage=element('select'),modeHelp=element('small');
  storage.id=`profile-${index}-secret-storage`;storageLabel.htmlFor=storage.id;storage.dataset.credential='true';
  const sessionOption=element('option','','この起動中のみ'),savedOption=element('option','','このWindowsユーザーに暗号化保存');sessionOption.value='session';savedOption.value='saved';
  storage.append(sessionOption,savedOption);storage.value='session';storageField.append(storageLabel,storage,modeHelp);secretRow.appendChild(storageField);
  const secret=element('input');secret.type='password';secret.autocomplete='new-password';secret.id=`profile-${index}-secret`;secretLabel.htmlFor=secret.id;
  secret.dataset.credential='true';
  secret.placeholder='空欄では現在のキー設定を変更しません';secretField.append(secretLabel,secret);
  const saveSecret=element('button','button secondary','キーをセット');saveSecret.type='button';
  saveSecret.dataset.credential='true';saveSecret.dataset.credentialAction='set';saveSecret.dataset.credentialProfile=profile.id;
  const secretState=element('p','secret-status',secretStatusText(ui.secretStatus[profile.id],ui.secretSources[profile.id]));
  const clearSecret=element('button','button minor credential-clear','入力・保存したキーを削除');clearSecret.type='button';clearSecret.dataset.credential='true';clearSecret.dataset.credentialAction='clear';clearSecret.dataset.credentialProfile=profile.id;
  secretRow.append(secretField,saveSecret,clearSecret,secretState);content.appendChild(secretRow);
  const target=element('p','credential-target muted small');content.appendChild(target);
  const result=element('p','inline-status');result.dataset.probeResult='true';result.setAttribute('role','status');card.appendChild(result);
  const secretResult=element('p','inline-status credential-result');secretResult.setAttribute('role','status');content.appendChild(secretResult);
  const kind=card.querySelector('[data-key="kind"]'),proxy=card.querySelector('[data-key="proxy_url"]');
  const updateKind=()=>{proxy.disabled=ui.settingsLocked||kind.value==='local';proxy.title=kind.value==='local'?'Local はプロキシを使わず直接接続します':'';};
  kind.addEventListener('change',()=>{if(kind.value==='local')proxy.value='';updateKind();});updateKind();
  remove.addEventListener('click',()=>{card.remove();refreshFallbackChoices();markSettingsDirty();});
  probe.addEventListener('click',async()=>{
    if(ui.settingsDirty||ui.configStale){inlineStatus(result,ui.configStale?'モデル一覧の確認前に、保存済み設定を読み直してください。':'モデル一覧の確認前に、設定を保存してください。',true);return;}
    const revision=ui.settingsRevision,profileId=card.querySelector('[data-key="id"]').value;
    const current=()=>revision===ui.settingsRevision&&card.isConnected&&$('settingsDialog').open&&card.querySelector('[data-key="id"]').value===profileId;
    probe.disabled=true;inlineStatus(result,'保存済み接続先のモデル一覧を確認しています。推論は実行しません…');
    try {
      const response=await api('/api/provider-test',{method:'POST',body:{provider_id:profileId}});
      if(!current())return;
      const models=Array.isArray(response.models)?response.models.slice(0,8).join(', '):'';
      const observed=response.selected_model==='observed'?'指定モデルが一覧にあります。':'指定モデルの利用可否は一覧だけでは判断できません。手入力の別名も使用できます。';
      inlineStatus(result,`モデル一覧を取得しました。${models?' モデル: '+models:' 一覧は空です。'} ${observed}${response.list_incomplete?' 一覧には続き・省略がある可能性があります。':''} 推論・ツール動作は未確認です。`);
    } catch(error){if(current())inlineStatus(result,errorText(error)+' 推論・ツール動作は未確認です。',true);}
    finally{probe.disabled=Boolean(ui.settingsLocked||ui.settingsSaving||ui.settingsReloading||ui.configStale||ui.credentialOperations.size);}
  });
  card._credential={id:saved?profile.id:null,input:secret,button:saveSecret,clear:clearSecret,storage,savedOption,modeHelp,status:secretState,result:secretResult,target};
  storage.addEventListener('change',()=>refreshCredentialControls());clearSecret.addEventListener('click',()=>setCredential(card._credential,true));
  saveSecret.addEventListener('click',()=>setCredential(card._credential));
  secret.addEventListener('keydown',event=>{if(event.isComposing||event.keyCode===229)return;if(event.key==='Enter'){event.preventDefault();setCredential(card._credential);}});
  $('profilesEditor').appendChild(card);
}
// Each profile may name another profile as its fallback. Choices follow the
// current (unsaved) profile list; a missing saved choice stays visible, not reset.
function refreshFallbackChoices() {
  const cards=[...$('profilesEditor').querySelectorAll('.profile-editor')];
  const profiles=cards.map(card=>({id:card.querySelector('[data-key="id"]').value.trim(),label:card.querySelector('[data-key="label"]').value.trim()}));
  cards.forEach((card,index)=>{
    const select=card.querySelector('[data-key="fallback_profile_id"]');if(!select)return;
    const wanted=select.dataset.value??select.value,none=element('option','','なし');none.value='';select.replaceChildren(none);
    for(const profile of profiles)if(profile.id&&profile.id!==profiles[index].id){const option=element('option','',profile.label&&profile.label!==profile.id?`${profile.label}（${profile.id}）`:profile.id);option.value=profile.id;select.appendChild(option);}
    if(wanted&&!profiles.some((profile,other)=>other!==index&&profile.id===wanted)){const option=element('option','',`${wanted}（見つかりません）`);option.value=wanted;select.appendChild(option);}
    select.value=wanted;
  });
}
function configureSearchFields(search) {
  const container=$('searchFields'),provider=container.querySelector('[data-key="provider"]'),endpoint=container.querySelector('[data-key="endpoint"]');
  let previous=provider.value,searxngEndpoint=search.provider==='searxng'?search.endpoint:'';
  const update=()=>{
    if(previous==='searxng')searxngEndpoint=endpoint.value;
    endpoint.readOnly=provider.value!=='searxng';
    endpoint.value=provider.value==='brave'?BRAVE_SEARCH_ENDPOINT:provider.value==='browser'?BROWSER_SEARCH_ENDPOINT:endpoint.readOnly?DUCKDUCKGO_SEARCH_ENDPOINT:searxngEndpoint;
    previous=provider.value;
  };
  container._syncSavedSearch=saved=>{
    for(const [key,,type] of FIELD_GROUPS.search){
      const input=container.querySelector(`[data-key="${key}"]`);
      if(type==='checkbox')input.checked=saved[key];
      else if(input.value!==String(saved[key]??''))input.value=String(saved[key]??'');
    }
    previous=provider.value;searxngEndpoint=saved.provider==='searxng'?saved.endpoint:'';update();
  };
  provider.addEventListener('change',update);update();
}
function renderSettings(config=ui.config) {
  ui.settingsDraftGeneration++;
  ui.credentialGeneration++;
  $('profilesEditor').replaceChildren();(config.providers||[]).forEach((profile,index)=>appendProfile(profile,index,index===0));
  for(const [group,specs] of Object.entries(FIELD_GROUPS)){const container=$(SETTINGS_CONTAINERS[group]),defaults=GROUP_DEFAULTS[group]||{};container.replaceChildren();specs.forEach(spec=>container.appendChild(makeField(spec,({...defaults,...config[group]})[spec[0]],group)));}
  configureSearchFields(config.search);refreshFallbackChoices();
  $('workBoardFields').querySelector('[data-key="enabled"]').setAttribute('aria-describedby','workBoardSettingsHelp');
  $('copilotAgentFields').querySelector('[data-key="enabled"]').setAttribute('aria-describedby','copilotAgentHelp');renderCopilotStatus();
  $('pythonFields').querySelector('[data-key="network_enabled"]').setAttribute('aria-describedby','pythonNetworkHelp');
  $('seleniumFields').querySelector('[data-key="enabled"]').setAttribute('aria-describedby','seleniumRuntimeHelp seleniumBoundaryHelp');
  $('systemPolicy').value=config.system_policy||'';ui.settingsDirty=false;inlineStatus($('settingsStatus'),'');refreshSecretStatus(ui.secretStatus);setSettingsLock(true);
}
function renderSkillControls() {
  $('reloadSkills').disabled=Boolean(ui.skillsOperation||!ui.authenticated||!ui.config||ui.configStale||ui.settingsSaving||ui.settingsReloading);
  $('skillsList').setAttribute('aria-busy',String(Boolean(ui.skillsOperation)));
}
function invalidateSkillsCatalog(message) {
  ui.skillsGeneration++;ui.skillsOperation=null;ui.skillsCatalog=null;
  $('skillsList').replaceChildren();$('skillsErrors').replaceChildren();
  inlineStatus($('skillsStatus'),message||'一覧は未確認です。ボタンで読み込みます。');
  renderSkillControls();
}
function validSkillsCatalog(value,action) {
  const record=item=>item!==null&&typeof item==='object'&&!Array.isArray(item);
  const strings=(item,keys)=>record(item)&&keys.every(key=>typeof item[key]==='string');
  return record(value)&&value.config_revision===action.revision&&value.instance_id===action.instance&&
    Array.isArray(value.skills)&&Array.isArray(value.errors)&&
    value.skills.every(item=>strings(item,['id','name','description','path','base_directory','sha256'])&&item.id&&item.name&&/^[a-f0-9]{64}$/.test(item.sha256))&&
    new Set(value.skills.map(item=>item.id)).size===value.skills.length&&
    value.errors.every(item=>strings(item,['path','error']));
}
function displaySkillsCatalog(value) {
  const list=$('skillsList'),errors=$('skillsErrors');list.replaceChildren();errors.replaceChildren();
  for(const skill of value.skills){
    const row=element('li');row.append(element('strong','',skill.name),element('p','small',skill.description));
    const details=element('details');details.append(element('summary','','場所と読み込んだ版を確認'),
      element('p','field-help',`スキル ID: ${skill.id}`),
      element('p','field-help',skill.path),element('p','field-help',`参照ファイルの基準: ${skill.base_directory}`),
      element('p','field-help',`SHA-256: ${skill.sha256}`));row.append(details);list.append(row);
  }
  for(const issue of value.errors){
    const row=element('li','error');row.append(element('strong','',issue.path||'スキルの探索'),element('p','small',issue.error));errors.append(row);
  }
  const message=value.skills.length?`${value.skills.length} 件のスキルを確認しました。`:'読み込めるスキルはありません。';
  inlineStatus($('skillsStatus'),message+(value.errors.length?` 読込エラー ${value.errors.length} 件を確認してください。`:'')+
    ' 保存済み設定での確認です。実行中の作業には反映しません。',value.errors.length>0);
}
async function reloadSkills() {
  if(ui.skillsOperation||!$('settingsDialog').open||!ui.authenticated||!ui.config||ui.configStale||ui.settingsSaving||ui.settingsReloading)return;
  if(!Number.isSafeInteger(ui.configRevision)||ui.configRevision<0||typeof ui.instanceId!=='string'||!ui.instanceId){
    inlineStatus($('skillsStatus'),'保存済み設定とサーバーの識別情報を確認してください。',true);return;
  }
  const action={generation:++ui.skillsGeneration,revision:ui.configRevision,instance:ui.instanceId,workspace:ui.workspaceGeneration};
  const owns=()=>ui.skillsOperation===action&&action.generation===ui.skillsGeneration&&action.revision===ui.configRevision&&
    action.instance===ui.instanceId&&action.workspace===ui.workspaceGeneration&&$('settingsDialog').open&&!ui.configStale;
  ui.skillsOperation=action;ui.skillsCatalog=null;$('skillsList').replaceChildren();$('skillsErrors').replaceChildren();renderSkillControls();
  inlineStatus($('skillsStatus'),'保存済みの読み取り許可フォルダーからスキルを確認しています…');
  try{
    const value=await api('/api/skills');if(!owns())return;
    if(!validSkillsCatalog(value,action))throw new Error('スキル一覧の応答を確認できませんでした。保存済み設定を読み直してください。');
    ui.skillsCatalog=value;displaySkillsCatalog(value);
  }catch(error){
    if(owns()){
      if(error.code==='settings_changed'){ui.configStale=true;setSettingsLock(true);}
      inlineStatus($('skillsStatus'),errorText(error)+' 一覧は未確認です。必要ならボタンで再読込してください。',true);
    }
  }finally{if(ui.skillsOperation===action)ui.skillsOperation=null;renderSkillControls();}
}
function collectConfig() {
  const config=structuredClone(ui.config);
  config.providers=[...$('profilesEditor').querySelectorAll('.profile-editor')].map(card=>{
    const profile={...card._original};card.querySelectorAll('[data-key]').forEach(input=>{profile[input.dataset.key]=inputValue(input);});return profile;
  });
  const ids=config.providers.map(profile=>profile.id);
  if(new Set(ids).size!==ids.length)throw new Error('プロファイル ID が重複しています。別の ID を指定してください。');
  if(!config.providers.length)throw new Error('プロファイルを1つ以上追加してください。');
  for(const [group,id] of Object.entries(SETTINGS_CONTAINERS)){config[group]={...config[group]};$(id).querySelectorAll('[data-key]').forEach(input=>{if(input.type!=='radio'||input.checked)config[group][input.dataset.key]=inputValue(input);});}
  for(const group of ['approvals','memo','history_search'])if(ui.config[group]===undefined&&JSON.stringify(config[group])===JSON.stringify(GROUP_DEFAULTS[group]))delete config[group];
  config.search.api_key_env='';
  if(config.search.provider==='duckduckgo')config.search.endpoint=DUCKDUCKGO_SEARCH_ENDPOINT;
  if(config.search.provider==='brave')config.search.endpoint=BRAVE_SEARCH_ENDPOINT;
  if(config.search.provider==='browser')config.search.endpoint=BROWSER_SEARCH_ENDPOINT;
  if(ui.config.copilot_agent===undefined&&JSON.stringify(config.copilot_agent)===JSON.stringify(COPILOT_AGENT_DEFAULTS))delete config.copilot_agent;
  if(ui.config.orchestration===undefined&&JSON.stringify(config.orchestration)===JSON.stringify(ORCHESTRATION_DEFAULTS))delete config.orchestration;
  if(ui.config.work_board===undefined&&JSON.stringify(config.work_board)===JSON.stringify(WORK_BOARD_DEFAULTS))delete config.work_board;
  config.system_policy=$('systemPolicy').value;
  return config;
}
function setSettingsLock(force=false) {
  const locked=ui.state.runs.some(run=>!archivedRun(run)&&ACTIVE_STATUSES.has(run.status));ui.settingsLocked=locked;
  const disabled=locked||ui.settingsSaving===true||ui.settingsReloading||ui.credentialOperations.size>0;
  $('settingsForm').querySelectorAll('input,textarea,select,button').forEach(node=>{if(node.dataset.credential!=='true'&&node.dataset.memo!=='true')node.disabled=disabled&&node.dataset.readonly!=='true'||ui.configStale&&(node.type==='submit'||node.dataset.probe==='true');});$('saveSettings').disabled=disabled||ui.configStale;
  if(!disabled)$('profilesEditor').querySelectorAll('.profile-editor').forEach(card=>{card.querySelector('[data-key="proxy_url"]').disabled=card.querySelector('[data-key="kind"]').value==='local';});
  refreshCredentialControls();$('discardSettings').disabled=Boolean(ui.settingsSaving||ui.settingsReloading||ui.credentialOperations.size);
  for(const id of ['exportSettings','importSettings','settingsImportFile'])$(id).disabled=Boolean(disabled||ui.configStale);
  const lockText=(locked?'作業の実行中は接続先・モデル・権限を変更できません。保存済み接続先のキーだけ変更できます。':'')+(ui.configStale?' 保存済み設定が変わったか、保存結果が未確認です。変更内容を控えてから「変更を破棄・保存済み設定を読み直す」で確認してください。保存・キー更新・モデル確認はそれまで行いません。':'');
  if($('settingsLockStatus').textContent!==lockText)$('settingsLockStatus').textContent=lockText;
  renderCopilotStatus();
  renderSkillControls();
}
function renderProfileChoices(preserveDraft=false,preferDefault=false) {
  if(!ui.taskOrchestrationInitialized){applyTaskOrchestrationDefaults();ui.taskOrchestrationInitialized=true;}
  if(!ui.approvalChoiceTouched&&$('approvalAlwaysAllow'))$('approvalAlwaysAllow').checked=ui.config?.approvals?.mode==='always_allow';
  // The browser try is offered where pages can be fetched at all; it starts as the saved setting says (off unless the human turned it on).
  // Python is offered where a python.exe is set in the settings; it starts as the saved setting says (off unless the human turned it on).
  if($('pythonChoice'))$('pythonChoice').hidden=!ui.config?.python?.executable;
  if(!ui.pythonTouched&&$('pythonAllow'))$('pythonAllow').checked=ui.config?.python?.enabled===true;
  // Operating pages in the browser is offered where a browser and its driver are set; it starts as the saved setting says.
  if($('browserOperationChoice'))$('browserOperationChoice').hidden=!(ui.config?.selenium?.browser_executable&&ui.config?.selenium?.driver_executable);
  if(!ui.browserOperationTouched&&$('browserOperationAllow'))$('browserOperationAllow').checked=ui.config?.selenium?.enabled===true;
  if($('browserFetchChoice'))$('browserFetchChoice').hidden=ui.config?.search?.enabled!==true;
  if($('humanFetchChoice'))$('humanFetchChoice').hidden=ui.config?.search?.enabled!==true;
  if(!ui.browserFetchTouched&&$('browserFetchAllow'))$('browserFetchAllow').checked=ui.config?.search?.browser_fetch===true;
  let previous=$('pmProfile').value,checked=new Set([...$('workerProfiles').querySelectorAll('input:checked')].map(input=>input.value));
  const profiles=availableProfiles();
  if((!preserveDraft||preferDefault)&&ui.copilotDefaultsPending&&!ui.modelChoicesTouched&&!$('taskInput').value.trim()&&!$('additionalPMs').children.length&&profiles.some(profile=>profile.id==='copilot-agent')){
    previous='copilot-agent';checked=new Set(['copilot-agent']);ui.copilotDefaultsPending=false;
  }
  $('pmProfile').replaceChildren();$('workerProfiles').replaceChildren();
  if(!profiles.length){const empty=element('option','','設定でモデル名を指定してください');empty.value='';$('pmProfile').appendChild(empty);$('workerProfiles').appendChild(element('span','muted small','設定でプロファイルを完成させると選択できます。'));}
  profiles.forEach(profile=>{const option=element('option','',profileLabel(profile));option.value=profile.id;$('pmProfile').appendChild(option);});
  if(preserveDraft&&previous&&!profiles.some(profile=>profile.id===previous)){const option=element('option','',`${previous}（保存済み設定では利用不可）`);option.value=previous;$('pmProfile').appendChild(option);}
  if(preserveDraft||profiles.some(profile=>profile.id===previous))$('pmProfile').value=previous;
  else if(profiles.length)$('pmProfile').value=profiles[0].id;
  $('additionalPMs').querySelectorAll('select').forEach(select=>fillAdditionalPMChoice(select,select.value));
  syncAdditionalPMControls();
  const choices=[...profiles,...(preserveDraft?[...checked].filter(id=>!profiles.some(profile=>profile.id===id)).map(id=>({id,label:`${id}（保存済み設定では利用不可）` })):[])];
  choices.forEach(profile=>{const label=element('label','choice'),input=element('input');input.type='checkbox';input.value=profile.id;input.dataset.focusKey=`task-worker:${profile.id}`;input.checked=preserveDraft||checked.size?checked.has(profile.id):profile.id===$('pmProfile').value;label.append(input,element('span','',profile.label||profile.id));$('workerProfiles').appendChild(label);});
  // The field starts at the saved cap ("5人雇って" should not silently shrink to 3). A value the user typed is kept.
  const limit=Number(ui.config.limits?.max_workers??3),untouched=$('maxWorkers').value===(ui.maxWorkersAuto??'3');$('maxWorkers').max=String(limit);if(!preserveDraft){$('maxWorkers').value=String(untouched?limit:Math.min(Number($('maxWorkers').value),limit));if(untouched)ui.maxWorkersAuto=$('maxWorkers').value;}
  $('policyPreview').textContent=ui.config.system_policy||'設定された共通方針はありません。';trackTaskDraft();syncStartControl();
}
function fillAdditionalPMChoice(select,previous) {
  const profiles=availableProfiles();
  select.replaceChildren();
  profiles.forEach(profile=>{const option=element('option','',profileLabel(profile));option.value=profile.id;select.appendChild(option);});
  if(!profiles.some(profile=>profile.id===previous)){
    const option=element('option','',previous?`${previous}（保存済み設定では利用不可）`:'設定でモデル名を指定してください');
    option.value=previous;select.appendChild(option);
  }
  select.value=previous;
}
function syncAdditionalPMControls() {
  const rows=[...$('additionalPMs').children];
  rows.forEach((row,index)=>{row.querySelector('label').textContent=`PM ${index+2} のプロファイル`;row.querySelector('button').setAttribute('aria-label',`PM ${index+2} を取り除く`);});
  $('additionalPMCount').textContent=`PM ${rows.length+1} 人`;
  $('addPM').disabled=rows.length>=15||!availableProfiles().length;
}
function addPM() {
  if($('additionalPMs').children.length>=15||$('addPM').disabled)return;
  const row=element('div','additional-pm-row'),field=element('div','field');
  const label=element('label'),select=element('select'),remove=element('button','button minor','削除');
  select.id=`additional-pm-${++ui.additionalPMSequence}`;select.dataset.focusKey=select.id;select.required=true;label.htmlFor=select.id;
  fillAdditionalPMChoice(select,$('pmProfile').value);field.append(label,select);remove.type='button';row.append(field,remove);
  remove.addEventListener('click',()=>{
    const rows=[...$('additionalPMs').children],index=rows.indexOf(row);row.remove();syncAdditionalPMControls();
    trackTaskDraft({type:'change'});syncStartControl();schedulePreflight();
    ($('additionalPMs').children[index]?.querySelector('select')||$('addPM')).focus();
  });
  $('additionalPMs').appendChild(row);$('additionalPMSettings').open=true;syncAdditionalPMControls();
  trackTaskDraft({type:'change'});syncStartControl();schedulePreflight();select.focus();
}
function showView(view) {
  if(view==='settings') { if(!$('settingsDialog').open){ui.workspaceGeneration++;$('settingsDialog').showModal();} }
  else { if($('settingsDialog').open){ui.workspaceGeneration++;$('settingsDialog').close();} }
  if(view==='settings'){clearNetworkHover();stopNetworkMotion();}
  paintNetworkMotionState();reconcileTaskReuse();
}
function runPayload() {
  const payload={task:$('taskInput').value,pm_profile:$('pmProfile').value,worker_profiles:[...$('workerProfiles').querySelectorAll('input:checked')].map(input=>input.value),max_workers:Number($('maxWorkers').value),delegation_level:Number($('delegationLevel').value),workers_per_pm:Number($('workersPerPM').value),max_delegation_depth:Number($('maxDelegationDepth').value)};
  const extra=[...($('additionalPMs')?.querySelectorAll('select')||[])].map(select=>select.value);
  if(extra.length)payload.pm_profiles=[payload.pm_profile,...extra];
  if($('adaptiveTeam')?.checked===true)payload.adaptive_team=true;
  // Sent only when this run differs from the saved setting (the server's default).
  const approvalMode=$('approvalAlwaysAllow')?.checked===true?'always_allow':'ask';
  if(approvalMode!==(ui.config?.approvals?.mode==='always_allow'?'always_allow':'ask'))payload.approval_mode=approvalMode;
  // The review before completion is on unless the human unticks it for this piece of work.
  if($('reviewAllow')&&$('reviewAllow').checked!==true)payload.review=false;
  if($('screenViewAllow')?.checked===true)payload.screen_view=true;
  // Off unless ticked for this piece of work; no setting turns it on.
  if(ui.config?.search?.enabled===true&&$('humanFetchAllow')?.checked===true)payload.human_fetch=true;
  // Agents speak like the faces the screen gives them unless the human unticks it for this piece of work.
  if($('personaAllow')&&$('personaAllow').checked!==true)payload.persona=false;
  // The face the human chose for the coordinator; without a choice the faces are dealt as before.
  if(FACES.some(face=>face.id===$('pmFaceSelect')?.value))payload.pm_face=$('pmFaceSelect').value;
  if(ui.workerCast?.length)payload.worker_cast=ui.workerCast.map(row=>({...row}));
  if(ui.config?.python?.executable&&$('pythonAllow')){
    const python=$('pythonAllow').checked===true;
    if(python!==(ui.config?.python?.enabled===true))payload.python=python;
  }
  if(ui.config?.selenium?.browser_executable&&ui.config?.selenium?.driver_executable&&$('browserOperationAllow')){
    const operate=$('browserOperationAllow').checked===true;
    if(operate!==(ui.config?.selenium?.enabled===true))payload.browser_operation=operate;
  }
  if(ui.config?.search?.enabled===true&&$('browserFetchAllow')){
    const browserFetch=$('browserFetchAllow').checked===true;
    if(browserFetch!==(ui.config?.search?.browser_fetch===true))payload.browser_fetch=browserFetch;
  }
  return payload;
}
function trackTaskDraft(event) {
  if(['input','change'].includes(event?.type)&&[ $('delegationLevel'),$('workersPerPM'),$('maxDelegationDepth') ].includes(event.target))ui.taskOrchestrationInitialized=true;
  if(['input','change'].includes(event?.type)&&event.target===$('approvalAlwaysAllow'))ui.approvalChoiceTouched=true;
  if(['input','change'].includes(event?.type)&&event.target===$('browserFetchAllow'))ui.browserFetchTouched=true;
  if(['input','change'].includes(event?.type)&&event.target===$('pythonAllow'))ui.pythonTouched=true;
  if(['input','change'].includes(event?.type)&&event.target===$('browserOperationAllow'))ui.browserOperationTouched=true;
  if(['input','change'].includes(event?.type)&&(event.target===$('pmProfile')||event.target?.dataset?.focusKey?.startsWith('task-worker:')||event.target?.id?.startsWith('additional-pm-')))ui.modelChoicesTouched=true;
  // An actual edit also invalidates a choice when numeric parsing would hide
  // it (0 → blank, 1 → 01), or when the user re-enters the same value.
  if(ui.taskReuseCandidate&&['input','change'].includes(event?.type))clearTaskReuse('入力を変更したため、置き換えを取り消しました。現在の入力は残しています。');
  const key=JSON.stringify(runPayload());
  if(key!==ui.taskDraftKey){ui.taskDraftKey=key;ui.taskDraftGeneration++;ui.unconfirmed.delete(null);}
  reconcileTaskReuse();
  if(ui.taskReuseSource&&$('taskInput').value!==ui.taskReuseSource.text){ui.taskReuseSource=null;$('taskReuseProvenance').hidden=true;}
  showPendingStart();
}
function applyTaskOrchestrationDefaults() {
  const defaults=ui.config?.orchestration||ORCHESTRATION_DEFAULTS;
  $('delegationLevel').value=String(defaults.delegation_level);$('workersPerPM').value=String(defaults.workers_per_pm);
  $('maxDelegationDepth').max=String(savedDelegationDepth()??3);$('maxDelegationDepth').value=String(savedDelegationDepth()??'');
}
function requestedPeopleHint() {
  // Non-blocking: the request names more people than this run may create.
  const text=String($('taskInput')?.value||'').normalize('NFKC'),total=Number($('maxWorkers').value),kanji='二三四五六七八九十';
  const counts=[...[...text.matchAll(/(\d{1,2})\s*人/g)].map(match=>Number(match[1])),...[...text.matchAll(/([二三四五六七八九十])人/g)].map(match=>kanji.indexOf(match[1])+2)].filter(count=>count>=2&&count<=16);
  const wanted=Math.max(0,...counts),limit=Number(ui.config?.limits?.max_workers??3);
  if(!Number.isInteger(total)||wanted<=total)return '';
  return `依頼文に「${wanted}人」とあります。この作業の作業者の上限は ${total} 人です。${wanted}人で進めるには上限を ${wanted} 以上にしてください`+(wanted>limit?`（設定の「作業の上限」は ${limit} 人です）。`:'。')+'このまま始めた場合は、計画の時点で、この作業に限って上限を上げるかを確認します。';
}
function taskOrchestrationIssue() {
  const level=Number($('delegationLevel').value),count=Number($('workersPerPM').value),total=Number($('maxWorkers').value);
  if($('delegationLevel').value===''||!Number.isInteger(level)||level<0||level>2||$('workersPerPM').value===''||!Number.isInteger(count)||count<1||count>16)return 'PMの分担方針と委任人数を確認してください。';
  const depth=Number($('maxDelegationDepth').value),cap=savedDelegationDepth();
  if(cap===null||$('maxDelegationDepth').value===''||!Number.isInteger(depth)||depth<1||depth>cap)return `この作業の委任深さを1〜${cap??3}の整数で指定してください。保存済み上限を超える入力は開始できません。`;
  const pms=1+($('additionalPMs')?.querySelectorAll('select')||[]).length,required=pms*count;
  if($('adaptiveTeam')?.checked===true){
    if(pms!==1)return '自動編成はPM 1人で使います。追加したPMを取り除くか、自動編成を解除してください。';
    if(!Number.isInteger(total)||total<2)return '自動編成には作業者1人と独立レビュワー1人、計2人以上の作業者枠が必要です。';
    return '';
  }
  return level===2&&(!Number.isInteger(total)||total<required)?`委任必須には PM ${pms} 人 × ${count} 人 = ${required} 人分の作業者上限が必要です。現在の上限は ${total} 人です。人数または方針を変更してください。`:'';
}
function renderTaskOrchestration() {
  const adaptive=$('adaptiveTeam')?.checked===true;
  const level=Number($('delegationLevel').value),label=delegationLabel(level)+(adaptive?'（自動編成では未使用）':''),count=$('workersPerPM').value;
  $('delegationLevel').disabled=adaptive;$('workersPerPM').disabled=adaptive;
  $('delegationLevelValue').textContent=label;$('delegationLevel').setAttribute('aria-valuetext',label);
  $('workersPerPMValue').textContent=`${count} 人${adaptive?'（自動編成では未使用）':level===0?'（PM中心では未使用）':''}`;$('workersPerPM').setAttribute('aria-valuetext',$('workersPerPMValue').textContent);
  const depth=$('maxDelegationDepth');
  // Updating a range's max can silently clamp a live draft in the browser. This
  // number input retains an out-of-range draft for explicit correction instead.
  depth.max=String(savedDelegationDepth()??3);$('maxDelegationDepthValue').textContent=delegationDepthLabel(Number(depth.value));depth.setAttribute('aria-valuetext',$('maxDelegationDepthValue').textContent);
  const issue=taskOrchestrationIssue(),people=requestedPeopleHint();inlineStatus($('delegationStatus'),issue||(people?people+' ':'')+(adaptive?'PMが難易度と理由を申告し、低1人・中2人・高3人の作業者と独立レビュワー1人を編成します。計画に必要な枠が足りなければ編成できず、自動で人数を減らしません。':level===0?'PM中心では、この委任人数を使用しません。':level===1?'目標人数です。PMが必要に応じて委任し、全体の作業者上限と予算を守ります。':'各PMの委任手順が必須です。成果の品質・成功を保証する設定ではなく、全体の権限・予算も増えません。'),Boolean(issue));
  return issue;
}
function syncStartControl() { renderReceiptButton();const issue=renderTaskOrchestration();$('startRun').disabled=Boolean(ui.startingRun||ui.taskReuseCandidate||issue)||!$('pmProfile').value||[...($('additionalPMs')?.querySelectorAll('select')||[])].some(select=>!select.value);syncTaskReuseControl(); }
function taskEditorText(text) { return text.replace(/\r\n?/g,'\n'); }
function taskReuseDraftKey() { return JSON.stringify([runPayload(),$('maxWorkers').value]); }
function taskReuseIssue(run) {
  if(typeof run?.task!=='string'||!run.task.trim()||run.task.includes('\0'))return '表示用の依頼文を取得できないため、下書きには使えません。';
  if(taskEditorText(run.task).length>16000)return '表示用の依頼文が入力欄の上限（16,000文字・UTF-16）を超えています。省略せずに移せないため、内容を確認して入力してください。';
  return '';
}
function syncTaskReuseControl() {
  const issue=taskReuseIssue(getRun()),pending=Boolean(ui.startingRun||ui.startOperation);
  $('reuseTask').disabled=Boolean(issue)||pending;
  $('taskReuseAvailability').hidden=!issue&&!pending;
  $('taskReuseAvailability').textContent=pending?'開始要求の結果を確認中です。確認できるまで、別の依頼文は下書きに移せません。':issue;
}
function ownsTaskReuse(candidate) {
  const run=getRun();
  return ui.taskReuseCandidate===candidate&&$('taskDialog').open&&!$('settingsDialog').open&&!ui.startingRun&&!ui.startOperation&&
    candidate.run===run?.id&&candidate.rawText===run.task&&candidate.navigation===ui.navigationGeneration&&
    candidate.selection===ui.selectionGeneration&&candidate.dialog===ui.taskDialogGeneration&&candidate.draft===ui.taskDraftGeneration&&
    candidate.workspace===ui.workspaceGeneration&&candidate.payload===taskReuseDraftKey()&&!taskReuseIssue(run);
}
function clearTaskReuse(message='') {
  const pending=Boolean(ui.taskReuseCandidate),focused=[$('keepTaskDraft'),$('replaceTaskDraft'),$('taskReusePreview')].includes(document.activeElement);
  ui.taskReuseCandidate=null;$('taskReuseConfirm').hidden=true;$('taskReusePreview').textContent='';
  if(message&&$('taskDialog').open&&!$('settingsDialog').open)inlineStatus($('taskReuseStatus'),message);
  else if(pending)inlineStatus($('taskReuseStatus'),'');
  syncStartControl();
  if(focused&&$('taskDialog').open&&!$('settingsDialog').open)$('taskInput').focus({preventScroll:true});
}
function reconcileTaskReuse() {
  if(ui.taskReuseCandidate&&!ownsTaskReuse(ui.taskReuseCandidate)){
    clearTaskReuse('入力または表示が変わったため、置き換えを取り消しました。現在の入力は残しています。');
    if($('taskDialog').open&&!$('settingsDialog').open)schedulePreflight();
  }
}
function adoptTaskReuse(source) {
  clearTaskReuse();
  if($('taskInput').value!==source.text){$('taskInput').value=source.text;trackTaskDraft();}
  ui.taskReuseSource={run:source.run,text:source.text};
  $('taskReuseProvenance').textContent=`依頼文の元：チーム ${String(source.run).slice(-8)}（最後に取得した表示用の内容）`;
  $('taskReuseProvenance').hidden=false;$('taskReuseHelp').hidden=false;
  inlineStatus($('taskReuseStatus'),'表示用の依頼文を下書きに入れました。まだ開始していません。');
  setBriefOpen(true);$('taskInput').focus();
}
function beginTaskReuse() {
  const run=getRun();if(ui.startingRun||ui.startOperation||taskReuseIssue(run))return;
  // Preserve the raw display source for freshness checks; only native textarea
  // newline normalization is applied to the candidate, never trimming.
  const source={run:run.id,rawText:run.task,text:taskEditorText(run.task)};
  if($('taskInput').value===''||$('taskInput').value===source.text){adoptTaskReuse(source);return;}
  clearTaskReuse();setBriefOpen(true,false);trackTaskDraft();
  ui.taskReuseCandidate={...source,navigation:ui.navigationGeneration,selection:ui.selectionGeneration,dialog:ui.taskDialogGeneration,
    draft:ui.taskDraftGeneration,workspace:ui.workspaceGeneration,payload:taskReuseDraftKey()};
  // A pending replacement must never preview the candidate as if adopted.
  ++ui.preflightRequest;clearTimeout(ui.preflightTimer);ui.preflightKey='';
  $('preflightStatus').setAttribute('aria-busy','false');$('preflightPending').textContent='';
  inlineStatus($('preflightStatus'),'依頼文を選んだ後に、保存済み設定を確認します。');$('preflightDetails').replaceChildren();
  $('taskReuseConfirm').hidden=false;$('taskReusePreview').textContent=source.text;$('taskReusePreview').scrollTop=0;
  $('taskReuseCandidateSource').textContent=`チーム ${shortRunId(run)} の表示用の依頼文`;
  $('taskReuseHelp').hidden=false;inlineStatus($('taskReuseStatus'),'現在の入力を残しています。置き換えるか選んでください。');
  syncStartControl();$('keepTaskDraft').focus();
}
function replaceTaskDraft() {
  const candidate=ui.taskReuseCandidate;
  if(!candidate)return;
  if(!ownsTaskReuse(candidate)){reconcileTaskReuse();return;}
  adoptTaskReuse(candidate);
}
function keepTaskDraft() {
  if(!ui.taskReuseCandidate)return;
  clearTaskReuse('現在の入力を残しました。');schedulePreflight();$('taskInput').focus();
}
function scrollTaskReusePreview(event) {
  const preview=$('taskReusePreview');
  if(event.target!==preview||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey||!['Home','End'].includes(event.key))return;
  // At a scroll boundary Edge otherwise passes End to the surrounding dialog,
  // moving its still-focused reading region entirely out of view. Tab and all
  // modified shortcuts keep their native behavior.
  event.preventDefault();preview.scrollTop=event.key==='Home'?0:Math.max(0,preview.scrollHeight-preview.clientHeight);
}
function ownsTaskDialog(action) {
  return $('taskDialog').open&&!$('settingsDialog').open&&action.dialogGeneration===ui.taskDialogGeneration&&
    action.draftGeneration===ui.taskDraftGeneration&&action.navigationGeneration===ui.navigationGeneration&&action.workspaceGeneration===ui.workspaceGeneration;
}
function acceptedStartText(action) { return `作業 ${action.runId} の開始は受け付けられました。実行一覧への表示を確認しています。再送信は不要です。`; }
function showPendingStart() {
  const action=ui.startOperation;if(!action||!$('taskDialog').open)return;
  inlineStatus($('runFormStatus'),(action.runId?acceptedStartText(action):'送信済みの開始要求の応答を待っています。')+(ownsTaskDialog(action)?'':' 現在の下書きは送信していません。'));
}
function reconcileStartedRun() {
  const action=ui.startOperation;
  if(!action?.runId||!ui.state.runs.some(run=>run.id===action.runId))return;
  const owned=ownsTaskDialog(action);
  ui.startOperation=null;ui.startingRun=false;syncStartControl();
  if(owned){inlineStatus($('runFormStatus'),'チームを開始しました。');selectRun(action.runId);}
  else if($('taskDialog').open)inlineStatus($('runFormStatus'),`作業 ${action.runId} を開始しました。実行一覧から確認できます。現在の下書きは送信していません。`);
  actionNotice(action,`作業 ${action.runId} を開始しました。実行一覧から確認できます。`);
}
function canStopRun(run) { return Boolean(run)&&!archivedRun(run)&&ACTIVE_STATUSES.has(run.status)&&run.status!=='stopping'&&!ui.stoppingRuns.has(run.id); }
function schedulePreflight() {
  if(!$('taskDialog').open||ui.taskReuseCandidate)return;
  const key=JSON.stringify([runPayload(),ui.settingsRevision,ui.settingsDirty]);
  if(key===ui.preflightKey)return;
  ui.preflightKey=key;
  if(!ui.startingRun)inlineStatus($('runFormStatus'),'');
  const request=++ui.preflightRequest;clearTimeout(ui.preflightTimer);
  // A textarea change event also fires on blur. Do not rebuild the preview or
  // move Start between pointer-down and pointer-up for an unchanged payload.
  $('preflightStatus').setAttribute('aria-busy','true');$('preflightPending').textContent='更新中';
  if(!$('preflightStatus').textContent)inlineStatus($('preflightStatus'),'保存済み設定を確認しています…');
  ui.preflightTimer=setTimeout(()=>refreshPreflight(request),180);
}
async function settleStartPointer() {
  // Keep preview layout stable through the native pointer click/default submit.
  // Releasing this wait only renders guidance; it never submits a form.
  while(ui.startPointerActive)await new Promise(resolve=>ui.startPointerWaiters.push(resolve));
}
function releaseStartPointer() {
  if(!ui.startPointerActive)return;
  window.setTimeout(()=>{ui.startPointerActive=false;ui.startPointerWaiters.splice(0).forEach(resolve=>resolve());},0);
}
async function refreshPreflight(request) {
  const revision=ui.settingsRevision;
  const current=()=>request===ui.preflightRequest&&revision===ui.settingsRevision&&$('taskDialog').open&&!ui.taskReuseCandidate;
  try {
    const response=await api('/api/run-preflight',{method:'POST',body:runPayload()});await settleStartPointer();if(!current())return;
    const parts=[];
    parts.push(ui.settingsDirty?'未保存の変更は含みません。開始には保存済み設定を使います。':'保存済み設定の確認です。外部通信・推論テストは行っていません。');
    for(const issue of [...(response.blockers||[]),...(response.warnings||[])])parts.push(issue.message);
    inlineStatus($('preflightStatus'),(response.can_start?'開始に必要な設定を確認しました。推論・ツール動作は未確認です。':'開始前に修正が必要です。')+' '+parts.join(' '),!response.can_start);
    const target=$('preflightDetails'),scopeOpen=Boolean(target.querySelector('.readiness-scope')?.open);target.replaceChildren();
    if(response.adaptive_team===true){
      target.append(element('p','small','確認した編成方式: 自動編成 · PM 1人 · PM申告の難易度に応じて低1人・中2人・高3人の作業者と独立レビュワー1人。手動の分担方針・人数は使用しません。'));
      target.append(element('p','small',`独立レビュワーを含めて既存の作業者上限を守ります。枠不足なら人数を減らさず編成を拒否します。委任深さ ${delegationDepthLabel(response.orchestration?.max_delegation_depth)}`));
    }else if(response.orchestration){const policy=response.orchestration;target.append(element('p','small',`確認した分担方針: ${delegationLabel(policy.delegation_level)} · PM1人あたり ${Number.isInteger(policy.workers_per_pm)?policy.workers_per_pm:'未記録'} 人${policy.delegation_level===0?'（未使用）':''} · 委任深さ ${delegationDepthLabel(policy.max_delegation_depth)}`));}
    if(response.destinations){
      target.append(element('p','small','送信される可能性のある接続先（実際の呼び出し記録ではありません）'));
      for(const p of response.destinations)target.append(element('p','readiness-destination',`${p.pm_count?`PM ${p.pm_count} 人${p.worker_available?' / 作業者候補':''}`:p.role} · ${p.label} · ${p.model} — ${p.endpoint}${p.proxy?' · proxy: '+p.proxy:''}`));
      const scope=response.scope||{};
      const details=element('details','readiness-scope');details.open=scopeOpen;details.append(element('summary','','許可・拒否するフォルダーを確認'));
      for(const [key,label] of [['read_roots','読み取り'],['write_roots','書き込み'],['deny_roots','拒否（アプリ・設定保存先の自動保護を含む）']])details.append(element('p','small',`${label}: ${(scope[key]||[]).join(' / ')||'なし'}`));
      details.append(element('p','small','拒否が優先されます。読み取りと書き込みは独立した権限です。各ファイルの操作時にも確認します。'));target.append(details);
      const web=response.web||{};
      target.append(element('p','small',`Web 検索: ${web.search_configured?'設定あり（未接続確認）':'使用不可'} · 公開ページ取得: ${web.fetch_enabled?'有効':'無効'}${web.enabled?' · 検索先: '+web.search_endpoint+' · ページ取得先: モデルが選ぶ公開 HTTP(S) サイト'+(web.proxy?' · proxy: '+web.proxy:''):''}`));
      if(Number.isInteger(web.search_blocked_minutes))target.append(element('p','small warning-text',`検索サービス（DuckDuckGo）が、このPCからの検索を一時的に止めています（ボット確認）。あと約${web.search_blocked_minutes}分は検索できません。ページの取得（URL を指定した読み込み）は使えます。すぐに検索を使いたいときは、設定の「Web 検索・ページ取得」で検索エンジンを「ブラウザー検索（キー不要）」に切り替えて保存してください。API キーがあれば Brave Search、自分の検索サーバーがあれば SearXNG も使えます。`));
      target.append(element('p','small','依頼・会話・作業方針・許可パスと、必要に応じたファイル内容やツール結果は、選択したモデル接続先へ送られます。Web 有効時は検索語・取得 URL も各接続先へ送られます。'));
      target.append(element('p','small','「この PC で実行」はアプリの実行場所です。Local はこの PC またはプライベート LAN の API に接続し、別の PC の場合もあります。チーム内の連絡で内容が別のモデル接続先へ共有される場合があります。PM・作業者すべての接続先・プロキシと、保存・再転送・学習利用の条件が社内の承認範囲に収まるか確認してください。アプリは会社の承認状況や接続先でのデータの取り扱いを判定しません。'));
    }
  }catch(error){await settleStartPointer();if(current())inlineStatus($('preflightStatus'),errorText(error)+' 開始時にも設定を再確認します。',true);}
  finally{if(current()){$('preflightStatus').setAttribute('aria-busy','false');$('preflightPending').textContent='';}}
}
function setBriefOpen(open,preview=true) {
  if(open) { if(!$('taskDialog').open){ui.taskDialogGeneration++;if(ui.copilotDefaultsPending)renderProfileChoices(true,true);$('taskDialog').showModal();}showPendingStart();syncStartControl();if(preview)schedulePreflight(); }
  else if($('taskDialog').open)$('taskDialog').close();
  if(open){clearNetworkHover();stopNetworkMotion();}paintNetworkMotionState();
}
function needsHuman(agent) { return !archivedAgent(agent)&&(agent.status_reason==='human_input'||(Boolean(agent.question)&&['waiting','waiting_human','needs_input'].includes(agent.status))); }
function filteredAgents(agents) {
  const query=$('agentSearch').value.trim().toLocaleLowerCase();
  return agents.filter(agent=>(!ui.needsOnly||needsHuman(agent))&&(!query||[workerDisplayName(agent),agent.id,agent.assignment,agent.profile_id].join(' ').toLocaleLowerCase().includes(query)));
}
const FORMATION_PHASES={unplanned:'編成前',working:'作成中',reviewing:'独立レビュー中',accepted:'独立レビュー承認済み・PM完了待ち',revise:'修正依頼',stale:'前提変更・再提出待ち',blocked:'確認待ち・未完了',complete:'独立レビューとPM完了を確認'};
function formationView(run) {
  if(run?.adaptive_team!==true)return null;
  const value=run.formation,ident=id=>typeof id==='string'&&id.length>0&&id.length<=128;
  if(!value||typeof value!=='object'||Array.isArray(value)||value.version!==1||!Object.hasOwn(FORMATION_PHASES,value.phase)||
    ![null,'low','medium','high'].includes(value.difficulty)||typeof value.reason!=='string'||value.reason.length>2000||
    typeof value.stale_reason!=='string'||value.stale_reason.length>1000||value.reviewer_slots!==1||
    !Number.isSafeInteger(value.candidate_count)||value.candidate_count<0||value.candidate_count>3||
    !Array.isArray(value.worker_ids)||value.worker_ids.length>3||!value.worker_ids.every(ident)||new Set(value.worker_ids).size!==value.worker_ids.length||
    !(value.reviewer_id===null||ident(value.reviewer_id))||value.worker_ids.includes(value.reviewer_id))return null;
  const candidate=value.candidate;
  if(candidate!==null){
    if(!candidate||typeof candidate!=='object'||Array.isArray(candidate)||typeof candidate.id!=='string'||!/^c-[0-9a-f]{32}$/.test(candidate.id)||
      !Number.isInteger(candidate.round)||candidate.round<1||candidate.round>value.candidate_count||
      !['summary_sha256','manifest_sha256'].every(key=>typeof candidate[key]==='string'&&/^[0-9a-f]{64}$/.test(candidate[key]))||
      !['artifact_count','read_count','consumed_read_count'].every(key=>Number.isSafeInteger(candidate[key])&&candidate[key]>=0&&candidate[key]<=32)||
      candidate.consumed_read_count>candidate.read_count||candidate.read_count>candidate.artifact_count||
      typeof candidate.summary_only!=='boolean'||candidate.summary_only!==(candidate.artifact_count===0)||
      ![null,'accept','revise'].includes(candidate.decision)||typeof candidate.feedback!=='string'||candidate.feedback.length>4000||
      value.reviewer_id===null)return null;
  }
  if(['reviewing','accepted','revise','complete'].includes(value.phase)&&!candidate)return null;
  if(['accepted','complete'].includes(value.phase)&&candidate.decision!=='accept'||value.phase==='revise'&&candidate.decision!=='revise')return null;
  return value;
}
function renderFormation(run) {
  const panel=$('formationPanel');if(!panel)return;
  panel.hidden=run?.adaptive_team!==true;
  if(panel.hidden){$('formationSummary').textContent='';$('formationContent').replaceChildren();ui.formationSignature=null;return;}
  const value=formationView(run),freshness=archivedRun(run)?'保存時点':!ui.networkConnected?'接続が切れています（最後に取得した内容）':'';
  const signature=JSON.stringify([run.id,run.archived,run.read_only,ui.networkConnected,value]);
  if(signature===ui.formationSignature)return;ui.formationSignature=signature;
  const content=$('formationContent'),scroll=content.scrollTop;content.replaceChildren();
  if(!value){$('formationSummary').textContent=`${freshness}: 編成・レビュー情報を確認できません。`;return;}
  const difficulty={low:'低',medium:'中',high:'高'}[value.difficulty]||'未申告';
  $('formationSummary').textContent=`${freshness}: ${FORMATION_PHASES[value.phase]} · PM申告の難易度 ${difficulty} · 直属作業者 ${value.worker_ids.length} 人 · 独立レビュワー ${value.reviewer_id?'1人':'1枠予約'} · 提出 ${value.candidate_count} / 3`;
  const row=(label,text)=>content.appendChild(element('p','small formation-line',`${label}: ${text}`));
  row('編成理由',value.reason||'未申告');row('直属作業者',value.worker_ids.join(' / ')||'未編成');row('独立レビュワー',value.reviewer_id||'未編成');
  if(value.stale_reason)row('現在の確認事項',value.stale_reason);
  const candidate=value.candidate;
  if(candidate){
    row('レビュー対象',`${candidate.id} · 第${candidate.round}回 · ${candidate.summary_only?'本文のみ（ファイル成果物なし）':`ファイル ${candidate.artifact_count} 件`}`);
    row('読取記録',`本文読取 ${candidate.read_count} 件 / 次のモデル要求へ取込 ${candidate.consumed_read_count} 件`);
    row('判定',candidate.decision==='accept'?'承認':candidate.decision==='revise'?'修正依頼':'未提出');
    if(candidate.feedback)row('レビューコメント',candidate.feedback);
    row('要約 SHA-256',candidate.summary_sha256);row('成果物一覧 SHA-256',candidate.manifest_sha256);
  }
  content.appendChild(element('p','small muted','独立レビューは作成者と別の担当による確認です。読取記録は内容が渡った範囲の証拠で、全セル・全ページの確認や判定の正しさの保証ではありません。'));
  content.scrollTop=scroll;
}
function agentHierarchy(agent) {
  if(independentReviewer(agent))return null;
  const value=agent?.hierarchy,run=agent&&ui.state.runs.find(item=>item.id===agent.run_id);
  const ident=id=>typeof id==='string'&&id.length>0;
  if(!run||!value||typeof value!=='object'||Array.isArray(value)||!Number.isInteger(value.depth)||value.depth<0||value.depth>3||
    !ident(value.root_pm_id)||!ident(value.unit_id)||typeof value.can_delegate!=='boolean'||!Array.isArray(value.direct_children)||
    value.direct_children.length>16||!value.direct_children.every(ident)||new Set(value.direct_children).size!==value.direct_children.length)return null;
  const members=ui.state.agents.filter(item=>item.run_id===agent.run_id),ids=new Map();
  for(const member of members){if(ids.has(member.id))return null;ids.set(member.id,member);}
  if(ids.get(agent.id)!==agent||Array.isArray(run.agent_ids)&&!run.agent_ids.includes(agent.id))return null;
  const seen=new Set();let root=agent,depth=0;
  while(root.parent_id){
    if(seen.has(root.id)||depth>=3)return null;seen.add(root.id);root=ids.get(root.parent_id);if(!root)return null;depth++;
  }
  if(value.depth!==depth||value.root_pm_id!==root.id||value.unit_id!==(agent.parent_id||agent.id))return null;
  const children=members.filter(item=>item.parent_id===agent.id).map(item=>item.id);
  if(children.length!==value.direct_children.length||children.some(id=>!value.direct_children.includes(id)))return null;
  return value;
}
function hierarchyPeerLabel(agent,id) {
  const peer=ui.state.agents.find(item=>item.id===id&&item.run_id===agent.run_id);
  return peer?`${peer.name||peer.id} [${id}]`:`担当未取得 [${id}]`;
}
function independentReviewer(agent) { return agent?.kind==='independent_reviewer'; }
function rootPMAgent(agent) { return Boolean(agent)&&!independentReviewer(agent)&&!agent.parent_id; }
function agentRoleLabel(agent) {
  if(!agent)return '';
  if(independentReviewer(agent))return '独立レビュワー';
  if(!agent.parent_id)return 'PM';
  return agentHierarchy(agent)?.direct_children.length?'作業者（配下あり）':'作業者';
}
function agentRoleTag(agent) {
  if(independentReviewer(agent))return 'レビュー';
  if(!agent?.parent_id)return 'PM';
  const hierarchy=agentHierarchy(agent),label=hierarchy?.direct_children.length?'まとめ役':'作業者';
  return hierarchy?.depth>=2?`${label} · ${hierarchy.depth}層目`:label;
}
function agentHierarchyLabel(agent) {
  if(independentReviewer(agent))return `${archivedAgent(agent)?'保存時点の担当':!ui.networkConnected?'最後に取得した担当':'担当'}: 独立レビュワー · 作成者とは別の系統\n許可された内容の読取りとレビュー専用。PM・作業者への指示や成果物の編集は行いません。`;
  if(!agent||!Object.hasOwn(agent,'hierarchy'))return '';
  const value=agentHierarchy(agent),prefix=archivedAgent(agent)?'保存時点の役割':!ui.networkConnected?'役割（最後に取得した内容）':'役割';
  if(!value)return `${prefix}: 詳細を確認できません。`;
  const parts=[`${prefix}: ${agentRoleLabel(agent)}${value.depth>=2?`（PM から ${value.depth} 層目）`:''}`];
  if(agent.parent_id)parts.push(`報告先: ${hierarchyPeerLabel(agent,agent.parent_id)}`);
  if(value.direct_children.length)parts.push(`配下: ${value.direct_children.length} 人`);
  if(agent.parent_id)parts.push(`さらに委任: ${value.can_delegate?'できる':'できない'}`);
  return parts.join('\n');
}
function openHierarchyRelation(owner,id,mail=false) {
  const agent=getAgent(),value=agentHierarchy(agent);
  if(owner.instance!==ui.instanceId||!agent||agent.id!==owner.agent||agent.run_id!==owner.run||!value||![agent.parent_id,...value.direct_children].includes(id))return;
  if(mail)selectMailPair(agent.id,id);else selectAgent(id);
}
function renderHierarchyRelations(agent) {
  const value=agentHierarchy(agent),panel=$('hierarchyRelations'),items=value?[...(agent.parent_id?[{id:agent.parent_id,label:'報告先'}]:[]),...value.direct_children.map(id=>({id,label:'直属の子'}))]:[];
  const signature=JSON.stringify([agent?.run_id,agent?.id,items.map(item=>[item.id,item.label,hierarchyPeerLabel(agent,item.id)])]);
  if(signature===ui.hierarchyRelationsSignature)return;ui.hierarchyRelationsSignature=signature;
  const scroll=panel.scrollTop;
  preserveControlFocus(()=>{
    panel.replaceChildren();panel.hidden=!items.length;
    for(const item of items){
      const row=element('div','hierarchy-relation'),label=hierarchyPeerLabel(agent,item.id),owner={run:agent.run_id,agent:agent.id,instance:ui.instanceId};
      const select=element('button','button minor',`${item.label}: ${label}`),mail=element('button','button minor','この親子の通信を見る');
      select.type='button';mail.type='button';select.dataset.focusKey=`hierarchy:${agent.id}:${item.id}:select`;mail.dataset.focusKey=`hierarchy:${agent.id}:${item.id}:mail`;
      select.addEventListener('click',()=>openHierarchyRelation(owner,item.id));mail.addEventListener('click',()=>openHierarchyRelation(owner,item.id,true));
      row.append(select,mail);panel.appendChild(row);
    }
    panel.scrollTop=scroll;
  },()=>$('conversationHeading'));
}
function hasMessageInput(agent) {
  const run=agent&&ui.state.runs.find(run=>run.id===agent.run_id);
  if(!run||archivedRun(run)||archivedAgent(agent)||(Array.isArray(run.agent_ids)&&!run.agent_ids.includes(agent.id)))return false;
  const value=ui.selectedRun===agent.run_id&&ui.selectedAgent===agent.id?$('messageInput').value:ui.drafts.get(agent.id);
  return typeof value==='string'&&value.length>0;
}
function messageInputEntries() {
  // Presence is not a send outcome. Retained text can already have been accepted.
  const agents=new Map(ui.state.agents.map(agent=>[agent.id,agent])),seen=new Set();
  return [...ui.state.runs].reverse().flatMap(run=>{
    const members=Array.isArray(run.agent_ids)?run.agent_ids.map(id=>agents.get(id)):ui.state.agents.filter(agent=>agent.run_id===run.id);
    return members.filter(agent=>{
      if(!agent||agent.run_id!==run.id||seen.has(agent.id)||!hasMessageInput(agent))return false;
      seen.add(agent.id);return true;
    }).map(agent=>({run,agent}));
  });
}
function messageInputBadge(agent) {
  return hasMessageInput(agent)?element('span','input-presence-badge','入力中'):null;
}
function renderMessageInputSummary() {
  const count=messageInputEntries().length,button=$('nextMessageInput'),focused=document.activeElement===button;
  if($('messageInputCount').textContent!==String(count))$('messageInputCount').textContent=String(count);
  const label=`入力欄に文が残っている担当へ移動。該当 ${count}人`;
  if(button.getAttribute('aria-label')!==label)button.setAttribute('aria-label',label);
  if(button.disabled!==(count===0))button.disabled=count===0;
  const status=`入力欄に文が残っている担当 ${count}人。送信済みの文の場合もあります。`;
  if($('messageInputNavigationStatus').textContent!==status)$('messageInputNavigationStatus').textContent=status;
  if(focused&&button.disabled){$('agentSearch').focus({preventScroll:true});$('agentSearch').scrollIntoView({block:'nearest',inline:'nearest'});}
}
function renderMessageInputPresence() {
  preserveControlFocus(()=>{
    renderRunList();renderMessageInputSummary();
    if(ui.needsOnly)renderQuestions(questionEntries());
    else renderAgents(ui.state.agents.filter(agent=>agent.run_id===ui.selectedRun));
  });
}
function openNextMessageInput() {
  if($('taskDialog').open||$('settingsDialog').open)return;
  saveAgentDraft();
  const entries=messageInputEntries(),index=entries.findIndex(({run,agent})=>run.id===ui.selectedRun&&agent.id===ui.selectedAgent);
  if(!entries.length){renderMessageInputPresence();return;}
  const {run,agent}=entries[(index+1)%entries.length],changed=changeSelection(run.id,agent.id);
  if(changed)ui.navigationGeneration++;
  revealInspector();
  renderState();
  // Focus belongs to this explicit action, never to a later detail response.
  ($('messageInput').disabled?$('conversationHeading'):$('messageInput')).focus();
  if(changed)void pollState();
}
function revealAgentCardAfterTab(event) {
  if(event.key!=='Tab'||event.altKey||event.ctrlKey||event.metaKey||event.defaultPrevented||$('taskDialog').open||$('settingsDialog').open)return;
  // Native Tab can reveal only a card or session link's center in a horizontal list.
  // Reveal the actual current keyboard target; polls and delayed detail never
  // schedule this, and a newer focus/modal choice wins before the frame runs.
  window.requestAnimationFrame(()=>{
    if($('taskDialog').open||$('settingsDialog').open)return;
    const card=document.activeElement;
    if([...$('agentCards').querySelectorAll('[data-focus-key]'),...$('runList').querySelectorAll('.run-link[data-focus-key]')].includes(card))card.scrollIntoView({block:'nearest',inline:'nearest'});
  });
}
function questionEntries() {
  // Current runtime pauses, not unread messages or an inferred priority queue.
  const agents=new Map(ui.state.agents.map(agent=>[agent.id,agent]));
  return [...ui.state.runs].sort((a,b)=>(Number(a.created_at)||0)-(Number(b.created_at)||0)).flatMap(run=>{
    if(archivedRun(run)||['stopping','stopped'].includes(run.status))return [];
    const members=Array.isArray(run.agent_ids)?run.agent_ids.map(id=>agents.get(id)):ui.state.agents.filter(agent=>agent.run_id===run.id);
    return members.filter(agent=>agent&&agent.run_id===run.id&&agent.status==='waiting'&&
      typeof agent.question==='string'&&agent.question.trim()&&agent.status_reason==='human_input')
      .map(agent=>({run,agent}));
  });
}
function questionState(agent) {
  const value=agent?.question_state;
  if(!value||typeof value!=='object'||Array.isArray(value)||typeof value.question_id!=='string'||!/^q-[a-f0-9]{32}$/.test(value.question_id)||
    !['consultation','permission'].includes(value.kind)||typeof value.recommendation!=='string'||
    !Number.isFinite(value.asked_at)||value.asked_at<=0||
    !(value.deadline_at===null||(Number.isFinite(value.deadline_at)&&value.deadline_at>=value.asked_at))||
    !['pending','answered','fallback','blocked','cancelled'].includes(value.resolution)||
    !(value.resolved_at===null||Number.isFinite(value.resolved_at))||typeof value.reason!=='string')return null;
  return value;
}
function questionReplyTarget(agent) {
  if(!agent||!needsHuman(agent))return null;
  // Old archived/fixture schemas retain ordinary message semantics. A present,
  // invalid identity must never be silently treated as a fresh ordinary message.
  if(!Object.hasOwn(agent,'question_state'))return null;
  const state=questionState(agent);
  return state&&['pending','blocked'].includes(state.resolution)?state.question_id:undefined;
}
function questionTimingLabel(agent) {
  const state=questionState(agent);
  if(!state)return agent&&Object.hasOwn(agent,'question_state')?'質問の期限・推奨回答を確認できません。':'自動回答の期限は設定されていません。';
  if(state.resolution==='fallback')return `サーバーが推奨回答を適用しました: ${state.recommendation}`;
  if(state.resolution==='answered')return '回答を受け付けました。';
  if(state.resolution==='cancelled')return '質問は取り消されました。';
  if(state.resolution==='blocked')return '推奨回答の自動適用は停止しました。同じ質問への人の回答を待ちます。送信可否は作業の現在状態を確認してください。';
  if(state.kind==='permission')return '権限・承認の確認です。自動回答せず、人の回答を待ちます。';
  if(state.deadline_at===null||!state.recommendation.trim())return '自動回答は設定されていません。人の回答を待ちます。';
  const deadline=new Date(state.deadline_at*1000).toLocaleTimeString(),elapsed=Date.now()>=state.deadline_at*1000;
  return `推奨回答: ${state.recommendation}\n回答期限 ${deadline}（質問から約90秒）。未回答ならサーバーが推奨回答を使います。${elapsed?' 期限を過ぎました。サーバーの確定を確認中です。':''}ブラウザーを閉じてもサーバー側の期限は進みます。`;
}
function questionNotificationKey(run,agent,state) { return JSON.stringify([ui.instanceId,run.id,agent.id,state.question_id]); }
function closeQuestionNotifications() {
  for(const notification of ui.questionNotifications.values()){try{notification.close();}catch(_){}}
  ui.questionNotifications.clear();
}
function notificationCapability() {
  if(typeof globalThis.Notification!=='function'||window.isSecureContext===false)return 'unavailable';
  return ['default','granted','denied'].includes(Notification.permission)?Notification.permission:'unavailable';
}
async function requestQuestionNotificationPermission() {
  if(ui.notificationPermissionRequest||notificationCapability()!=='default')return;
  const action={};ui.notificationPermissionRequest=action;ui.notificationError='';renderQuestionNotice(questionEntries());
  try{await Notification.requestPermission();}
  catch(_){ui.notificationError='ブラウザー通知の許可を取得できませんでした。画面内の質問通知を確認してください。';}
  finally{if(ui.notificationPermissionRequest===action)ui.notificationPermissionRequest=null;renderQuestionNotice(questionEntries());}
}
async function openNotifiedQuestion(owner) {
  if(ui.instanceId!==owner.instance||!ui.authenticated||$('taskDialog').open||$('settingsDialog').open)return;
  const navigation=ui.navigationGeneration,workspace=ui.workspaceGeneration;
  await pollState(true);
  if(ui.instanceId!==owner.instance||ui.navigationGeneration!==navigation||ui.workspaceGeneration!==workspace||
    !ui.networkConnected||ui.detailError||$('taskDialog').open||$('settingsDialog').open)return;
  const entry=questionEntries().find(({run,agent})=>run.id===owner.run&&agent.id===owner.agent&&questionState(agent)?.question_id===owner.question&&questionState(agent)?.resolution==='pending');
  if(entry){window.focus?.();openQuestion(entry.agent.id);}
}
function syncQuestionNotifications(entries) {
  const pending=new Map();
  for(const {run,agent} of entries){const state=questionState(agent);if(state?.resolution==='pending')pending.set(questionNotificationKey(run,agent,state),{run,agent,state});}
  for(const [key,notification] of ui.questionNotifications){if(!pending.has(key)||!ui.networkConnected){try{notification.close();}catch(_){}ui.questionNotifications.delete(key);}}
  if(!ui.authenticated||!ui.networkConnected||ui.detailError||!ui.instanceId||notificationCapability()!=='granted')return;
  for(const [key,{run,agent,state}] of pending){
    if(ui.questionNotified.has(key))continue;
    // One attempt per question in this page session; never replay after failure.
    ui.questionNotified.add(key);
    try{
      const notification=new Notification('Workbench: 回答待ちの質問があります',{body:'アプリを開いて質問と回答期限を確認してください。',tag:key});
      ui.questionNotifications.set(key,notification);
      const owner={instance:ui.instanceId,run:run.id,agent:agent.id,question:state.question_id};
      notification.onclick=()=>{try{notification.close();}catch(_){}void openNotifiedQuestion(owner);};
      notification.onerror=()=>{ui.notificationError='ブラウザー通知を表示できませんでした。画面内の質問通知を確認してください。';renderQuestionNotice(questionEntries());};
    }catch(_){ui.notificationError='ブラウザー通知を表示できませんでした。画面内の質問通知を確認してください。';}
  }
}
// An operation that waits for the human's approval is announced like a question: some of them (a look at the
// screen, a site's check) count as refused when nobody answers in time. The announcement says nothing of what
// is asked; one attempt per request in this page session.
function approvalNotificationKey(run,agent,approval) { return JSON.stringify([ui.instanceId,run.id,agent.id,approval.id]); }
function closeApprovalNotifications() {
  for(const notification of ui.approvalNotifications.values()){try{notification.close();}catch(_){}}
  ui.approvalNotifications.clear();
}
async function openNotifiedApproval(owner) {
  if(ui.instanceId!==owner.instance||!ui.authenticated||$('taskDialog').open||$('settingsDialog').open)return;
  const navigation=ui.navigationGeneration,workspace=ui.workspaceGeneration;
  await pollState(true);
  if(ui.instanceId!==owner.instance||ui.navigationGeneration!==navigation||ui.workspaceGeneration!==workspace||
    !ui.networkConnected||ui.detailError||$('taskDialog').open||$('settingsDialog').open)return;
  const entry=approvalEntries().find(({run,agent})=>run.id===owner.run&&agent.id===owner.agent&&pendingApproval(agent)?.id===owner.approval);
  if(!entry)return;
  window.focus?.();ui.navigationGeneration++;const changed=changeSelection(entry.run.id,entry.agent.id);revealInspector();renderState();
  $('approvalCard').focus();if(changed)void pollState();
}
function syncApprovalNotifications(entries) {
  const pending=new Map();
  for(const {run,agent} of entries){const approval=pendingApproval(agent);if(approval)pending.set(approvalNotificationKey(run,agent,approval),{run,agent,approval});}
  for(const [key,notification] of ui.approvalNotifications){if(!pending.has(key)||!ui.networkConnected){try{notification.close();}catch(_){}ui.approvalNotifications.delete(key);}}
  if(!ui.authenticated||!ui.networkConnected||ui.detailError||!ui.instanceId||notificationCapability()!=='granted')return;
  for(const [key,{run,agent,approval}] of pending){
    if(ui.approvalNotified.has(key))continue;
    ui.approvalNotified.add(key);
    try{
      const timed=Number(approval.expires_at)>0;
      const notification=new Notification('Workbench: 承認待ちの操作があります',{body:timed?'アプリを開いて内容を確認してください。期限までに応答がないと、却下として扱われます。':'アプリを開いて内容を確認してください。',tag:key});
      ui.approvalNotifications.set(key,notification);
      const owner={instance:ui.instanceId,run:run.id,agent:agent.id,approval:approval.id};
      notification.onclick=()=>{try{notification.close();}catch(_){}void openNotifiedApproval(owner);};
      notification.onerror=()=>{ui.notificationError='ブラウザー通知を表示できませんでした。画面内の承認待ちを確認してください。';renderQuestionNotice(questionEntries());};
    }catch(_){ui.notificationError='ブラウザー通知を表示できませんでした。画面内の承認待ちを確認してください。';}
  }
}
function renderQuestionNotice(entries) {
  syncQuestionNotifications(entries);
  const capability=notificationCapability(),button=$('enableQuestionNotifications');
  button.disabled=capability!=='default'||Boolean(ui.notificationPermissionRequest);
  button.textContent=ui.notificationPermissionRequest?'通知の許可を確認中…':'ブラウザー通知を有効にする';
  const status=ui.notificationError||({unavailable:'この環境ではブラウザー通知を利用できません。画面内で確認してください。',denied:'ブラウザー通知は拒否されています。変更する場合はブラウザーの設定を確認してください。',granted:'ブラウザー通知は許可済みです。この画面を開いている間に通知します。OS側の表示は保証されません。',default:'ブラウザー通知は未許可です。ボタンを押したときだけ許可を確認します。'})[capability];
  if($('questionNotificationStatus').textContent!==status)$('questionNotificationStatus').textContent=status;
  const lostNoticeFocus=!entries.length&&$('questionNotice').contains(document.activeElement);
  $('questionNotice').hidden=!entries.length;
  if(lostNoticeFocus)$('needsYou').focus({preventScroll:true});
  const title=ui.networkConnected?`質問 ${entries.length}件`:`最後に取得 ${entries.length}件（接続未確認）`;
  if($('questionNoticeTitle').textContent!==title)$('questionNoticeTitle').textContent=title;
  const entry=entries[0],body=entry?`チーム ${shortRunId(entry.run)} · ${entry.agent.name||entry.agent.id}\n${questionTimingLabel(entry.agent)}`:'';
  if($('questionNoticeBody').textContent!==body)$('questionNoticeBody').textContent=body;
}
function staleQuestionDraft(agent) {
  return Boolean(agent&&hasMessageInput(agent)&&ui.draftQuestions.has(agent.id)&&ui.draftQuestions.get(agent.id)!==questionReplyTarget(agent));
}
function questionAvailability(agent) {
  const eligibility=agent.message_eligibility;
  if(eligibility?.allowed===true)return {label:'回答可能',message:eligibility.message||''};
  if(eligibility?.allowed===false)return {label:'回答不可',message:eligibility.message||'現在は送信できません。作業ログで状態を確認してください。'};
  return {label:'送信可否未確認',message:'作業ログで最新の状態を確認してください。'};
}
function shortRunId(run) { return String(run.id).slice(-8); }
function questionMatches(entry) {
  const query=$('agentSearch').value.trim().toLocaleLowerCase(),{run,agent}=entry;
  return !query||[run.task,run.id,workerDisplayName(agent),agent.id,agent.assignment,agent.profile_id,agent.question].join(' ').toLocaleLowerCase().includes(query);
}
function renderQuestionSummary(entries) {
  const count=entries.length,allowed=entries.filter(({agent})=>agent.message_eligibility?.allowed===true).length,
    blocked=entries.filter(({agent})=>agent.message_eligibility?.allowed===false).length,unknown=count-allowed-blocked;
  $('questionCount').textContent=String(count);
  const status=`全チームの質問 ${count}件。回答可能 ${allowed}件、回答不可 ${blocked}件${unknown?`、送信可否未確認 ${unknown}件`:''}。`;
  if($('questionQueueStatus').textContent!==status)$('questionQueueStatus').textContent=status;
  renderQuestionNotice(entries);
}
function toggleQuestionView() {
  if(ui.needsOnly)ui.questionSearch=$('agentSearch').value;else ui.crewSearch=$('agentSearch').value;
  ui.needsOnly=!ui.needsOnly;$('needsYou').setAttribute('aria-pressed',String(ui.needsOnly));
  $('agentSearch').value=ui.needsOnly?ui.questionSearch:ui.crewSearch;renderRun();
}
function openQuestion(id) {
  const entry=questionEntries().find(item=>item.agent.id===id);
  if(!entry){renderState();return;}
  ui.navigationGeneration++;
  const changed=changeSelection(entry.run.id,id);
  revealInspector();
  renderState();
  // This explicit navigation has current summary text immediately. Polling never
  // performs this focus move, including when a late detail response arrives.
  $('humanQuestion').focus();
  if(changed)void pollState();
}
function questionFocusFallback() {
  const cards=[...$('agentCards').querySelectorAll('[data-focus-key]')],index=cards.indexOf(document.activeElement);
  if(index<0||!cards[index].dataset.focusKey.startsWith('question:'))return null;
  const keys=[...cards.slice(index+1),...cards.slice(0,index).reverse()].map(card=>card.dataset.focusKey);
  return ()=>{
    const current=[...$('agentCards').querySelectorAll('[data-focus-key]')];
    const target=keys.map(key=>current.find(card=>card.dataset.focusKey===key)).find(Boolean)||current[0]||$('needsYou');
    target.scrollIntoView({block:'nearest',inline:'nearest'});return target;
  };
}
function renderQuestions(entries) {
  const filtered=entries.filter(questionMatches),signature=JSON.stringify(['questions',ui.selectedRun,ui.selectedAgent,$('agentSearch').value,entries.length,
    filtered.map(({run,agent})=>[run.id,run.task,run.created_at,agent.id,agent.name,agent.parent_id,agent.hierarchy,agent.profile_id,agent.configured_profile,agent.question,agent.question_state,agent.message_eligibility,hasMessageInput(agent)])]);
  if(signature===ui.rosterSignature)return;ui.rosterSignature=signature;
  const fallback=questionFocusFallback(),focusedKey=document.activeElement?.dataset.focusKey;
  preserveControlFocus(()=>{
    $('agentCount').textContent=`${filtered.length} / ${entries.length}`;$('agentCards').replaceChildren();
    $('rosterEmpty').hidden=filtered.length>0;$('rosterEmpty').textContent=entries.length?'検索条件に一致する質問はありません。':'現在、人への質問で待っているエージェントはいません。';
    for(const {run,agent} of filtered){
      const card=element('button','agent-card question-card'+(agent.id===ui.selectedAgent&&run.id===ui.selectedRun?' selected':''));
      card.type='button';card.dataset.agentId=agent.id;card.dataset.focusKey=`question:${agent.id}`;
      card.setAttribute('aria-pressed',String(agent.id===ui.selectedAgent&&run.id===ui.selectedRun));
      const availability=questionAvailability(agent),profile=configuredProfile(agent);
      const source=element('span','question-run'),sourceLine=element('span','question-run-line'),inputBadge=messageInputBadge(agent);
      sourceLine.append(element('span','question-run-id',`チーム ${shortRunId(run)}`));if(inputBadge)sourceLine.append(inputBadge);
      source.append(sourceLine,element('span','question-run-title',String(run.task||'作業').split('\n')[0]));
      card.append(source,
        element('span','agent-name',`${agentRoleLabel(agent)} · ${workerDisplayName(agent)}`),
        element('span','question-preview',agent.question.length>180?agent.question.slice(0,180)+'…':agent.question),
        element('span','question-timing',questionTimingLabel(agent)),
        element('span','question-availability',availability.label+(availability.message?' · '+availability.message:'')));
      const model=element('span','agent-model',profile?profileLabel(profile):'開始時の設定情報なし');
      model.title=configuredProfileLabel(agent)+'（応答モデル未確認）';card.append(model,element('span','question-open','質問と作業ログを開く'));
      card.addEventListener('click',()=>openQuestion(agent.id));$('agentCards').appendChild(card);
    }
  },fallback);
  if(focusedKey?.startsWith('question:')&&document.activeElement?.dataset.focusKey===focusedKey)
    document.activeElement.scrollIntoView({block:'nearest',inline:'nearest'});
}
function workBoardState(runId) {
  if(!ui.workBoards.has(runId))ui.workBoards.set(runId,{posts:new Map(),nodes:new Map(),cursor:0,lastSeq:0,loaded:false,loading:null,error:'',status:'',canPost:false,remaining:200,epoch:0,seenSeq:0,draft:{body:'',reply_to:null,revision:0},operation:null,view:{scroll:0,atBottom:true}});
  return ui.workBoards.get(runId);
}
function workBoardEnabled(run) { return run?.work_board?.enabled===true; }
function workBoardActive(run) { return Boolean(run&&!archivedRun(run)&&ACTIVE_STATUSES.has(run.status)&&run.status!=='stopping'); }
function saveWorkBoardDraft(event) {
  if(!ui.boardOwner)return;
  const draft=workBoardState(ui.boardOwner).draft,value=$('workBoardInput').value;
  if(draft.body!==value||event?.type==='input'){draft.body=value;draft.revision++;}
}
function rememberWorkBoardView() {
  if(ui.cockpitView!=='board'||!ui.boardOwner)return;
  const board=workBoardState(ui.boardOwner),feed=$('workBoardFeed');
  board.view.scroll=feed.scrollTop;board.view.atBottom=feed.scrollHeight-feed.clientHeight-feed.scrollTop<=40;
  if(board.view.atBottom&&board.loaded)board.seenSeq=Math.max(board.seenSeq,board.cursor);
}
function invalidateWorkBoardContent() {
  ui.networkPreviewReady=false;
  clearNetworkPreview();stopNetworkMotion();
  // Public history is re-read after a redaction change; old quotes must disappear too.
  for(const board of ui.workBoards.values()){
    board.epoch++;board.loading=null;board.posts.clear();board.nodes.clear();board.cursor=0;board.loaded=false;board.error='';board.canPost=false;
    if(board.operation)board.operation.hidePreview=true;
  }
  $('workBoardFeed').replaceChildren();$('workBoardReplyBody').textContent='';$('workBoardUncertainBody').textContent='';
  $('workBoardStatus').textContent='公開内容を更新しています。再取得できるまで以前の投稿・引用は表示しません。';
}
function hideWorkBoardAfterRedactionFailure() {
  invalidateWorkBoardContent();
  for(const board of ui.workBoards.values())board.error='秘密情報を安全に伏せた表示を取得できませんでした。以前の投稿・引用は表示しません。再取得してください。';
  if(currentRunBoard(ui.selectedRun))renderWorkBoard(getRun());
}
function workBoardPostValid(post,runId) {
  return post&&post.run_id===runId&&Number.isSafeInteger(post.seq)&&post.seq>=1&&post.seq<=200&&
    ['human','agent'].includes(post.author_kind)&&typeof post.author_name==='string'&&typeof post.body==='string'&&
    (post.author_kind==='human'?post.author_id===null:typeof post.author_id==='string')&&
    (post.reply_to===null||Number.isSafeInteger(post.reply_to)&&post.reply_to>0&&post.reply_to<post.seq)&&
    typeof post.created_at==='number'&&Number.isFinite(post.created_at);
}
function workBoardQuote(board,seq) {
  const parent=board.posts.get(seq);
  return parent?`${parent.author_name}: ${parent.body}`:`参照 #${seq}（本文はまだ取得できていません）`;
}
function createWorkBoardPost(post,runId) {
  const row=element('article',`board-post ${post.author_kind==='human'?'human':'agent'}`);
  row.tabIndex=-1;row.dataset.focusKey=`board:${runId}:${post.seq}`;
  const avatar=element('div','board-avatar',post.author_kind==='human'?'YOU':'A');avatar.setAttribute('aria-hidden','true');
  const content=element('div','board-post-content'),bubble=element('div','board-bubble'),header=element('div','board-author');
  const author=element('strong','',post.author_name),role=element('span',''),time=element('time','',localTime(post.created_at));
  header.append(author,role,time);
  const quote=element('button','board-quote');quote.type='button';quote.hidden=post.reply_to===null;
  quote.addEventListener('click',()=>{
    if(ui.boardOwner!==runId||ui.selectedRun!==runId)return;
    const target=workBoardState(runId).nodes.get(post.reply_to)?.row;
    if(target){target.scrollIntoView({block:'center',behavior:'auto'});target.focus({preventScroll:true});}
  });
  const body=element('p','board-body',post.body),footer=element('div','board-post-footer'),reply=element('button','button minor','返信');
  reply.type='button';reply.dataset.focusKey=`board-reply:${runId}:${post.seq}`;
  reply.addEventListener('click',()=>{
    const run=getRun(),board=workBoardState(runId);
    if(ui.boardOwner!==runId||run?.id!==runId||!workBoardActive(run)||!board.canPost)return;
    board.draft.reply_to=post.seq;board.draft.revision++;renderWorkBoardControls(run);$('workBoardInput').focus();
  });
  footer.append(element('span','',`#${post.seq}`),reply);bubble.append(quote,body);content.append(header,bubble,footer);row.append(avatar,content);
  return {row,quote,reply,role,avatar};
}
function renderWorkBoardUnread(run) {
  const board=run?workBoardState(run.id):null,last=Math.max(run?.work_board?.last_seq||0,board?.lastSeq||0);
  const count=workBoardEnabled(run)?Math.max(0,last-(board?.seenSeq||0)):0;
  $('workBoardBadge').hidden=count===0;$('workBoardBadge').textContent=count?`未表示 ${count}`:'';
  $('workBoardNew').hidden=!count||!board||board.view.atBottom||ui.cockpitView!=='board';
  $('workBoardNew').textContent=`新しい投稿 ${count}件 · 下へ`;
}
function renderWorkBoardControls(run) {
  if(!run||ui.boardOwner!==run.id)return;
  const board=workBoardState(run.id),enabled=workBoardEnabled(run),active=workBoardActive(run),draft=board.draft,operation=board.operation;
  const canPost=enabled&&active&&board.loaded&&board.canPost&&board.remaining>0;
  $('workBoardForm').hidden=!enabled||!active;
  $('workBoardInput').disabled=!enabled||!active;
  $('workBoardSend').disabled=!canPost||Boolean(operation)||ui.boardComposingRun===run.id||!draft.body.trim()||[...draft.body].length>2000;
  $('workBoardCharacters').textContent=`${[...draft.body].length} / 2000 文字`;
  $('workBoardReply').hidden=draft.reply_to===null||!enabled;
  $('workBoardReplyTitle').textContent=draft.reply_to===null?'':`投稿 #${draft.reply_to} への返信`;
  $('workBoardReplyBody').textContent=draft.reply_to===null?'':workBoardQuote(board,draft.reply_to);
  $('workBoardUncertain').hidden=archivedRun(run)||!enabled||!operation||operation.status!=='unknown';
  $('workBoardUncertainBody').textContent=operation?.status==='unknown'?(operation.hidePreview?'秘密情報の更新後のため、以前の送信本文は表示しません。確認時は元の投稿IDと本文をそのまま使用します。':operation.body):'';
  $('workBoardRetry').disabled=archivedRun(run)||!enabled||operation?.status!=='unknown';
  $('workBoardMode').textContent=archivedRun(run)?(enabled?'保存した掲示板を表示しています。閲覧専用のため投稿・返信・再送はできません。':'この保存履歴では掲示板がオフです。'):!enabled?'この作業では掲示板がオフです。設定で有効にして、新しい作業を開始してください。':!active?'この作業は終了しています。投稿は閲覧のみです。':board.loaded&&!board.canPost?'投稿上限に達しました。過去の投稿は閲覧できます。':'この作業の全員へ共有 · 投稿受付は、閲覧・理解・正式報告の証明ではありません。';
  $('workBoardReload').hidden=!enabled;$('workBoardReload').disabled=Boolean(board.loading);
  $('workBoardCount').textContent=enabled?`${board.posts.size} / ${Math.max(run.work_board.post_count||0,board.lastSeq)} 件取得 · 最大200件`:'';
  inlineStatus($('workBoardStatus'),board.error||board.status,Boolean(board.error));
  for(const node of board.nodes.values())node.reply.disabled=!canPost;
}
function renderWorkBoard(run) {
  const visible=Boolean(run&&ui.cockpitView==='board');$('workBoardPanel').hidden=!visible;
  if(!run){renderWorkBoardUnread(null);return;}
  const board=workBoardState(run.id),enabled=workBoardEnabled(run),feed=$('workBoardFeed');
  if(visible&&ui.boardOwner!==run.id){
    ui.boardOwner=run.id;ui.boardComposingRun=null;feed.replaceChildren();board.nodes.clear();$('workBoardInput').value=board.draft.body;
  }
  renderWorkBoardUnread(run);
  if(!visible)return;
  feed.hidden=!enabled;$('workBoardEmpty').hidden=!enabled||!board.loaded||board.posts.size>0;
  if(!enabled){feed.replaceChildren();board.nodes.clear();renderWorkBoardControls(run);return;}
  for(const post of [...board.posts.values()].sort((a,b)=>a.seq-b.seq)){
    let node=board.nodes.get(post.seq);
    if(!node){node=createWorkBoardPost(post,run.id);board.nodes.set(post.seq,node);feed.appendChild(node.row);}
    node.quote.textContent=post.reply_to===null?'':workBoardQuote(board,post.reply_to);
    node.quote.disabled=!board.posts.has(post.reply_to);
    const agent=ui.state.agents.find(agent=>agent.run_id===run.id&&agent.id===post.author_id);
    node.role.textContent=post.author_kind==='human'?'あなた':agent?`${agentRoleLabel(agent)} · ${stateLabel(agent)}`:'担当者';
    node.avatar.textContent=post.author_kind==='human'?'YOU':independentReviewer(agent)?'R':rootPMAgent(agent)?'PM':'W';
  }
  if(board.view.atBottom){feed.scrollTop=feed.scrollHeight;if(board.loaded)board.seenSeq=Math.max(board.seenSeq,board.cursor);}
  else feed.scrollTop=board.view.scroll;
  renderWorkBoardControls(run);renderWorkBoardUnread(run);
  if(!board.loading&&!board.error&&(!board.loaded||board.cursor<Math.max(run.work_board.last_seq||0,board.lastSeq)))void loadWorkBoard(run);
}
async function loadWorkBoard(run,force=false) {
  if(!workBoardEnabled(run)||run.id!==ui.selectedRun||ui.cockpitView!=='board'||ui.credentialOperations.size)return;
  const board=workBoardState(run.id);
  if(board.loading)return board.loading.promise;
  if(board.error&&!force)return;
  board.error='';
  const action={generation:ui.selectionGeneration,epoch:board.epoch,promise:null};board.loading=action;
  const current=()=>board.loading===action&&board.epoch===action.epoch&&ui.selectedRun===run.id&&ui.selectionGeneration===action.generation;
  action.promise=(async()=>{
    try{
      for(let page=0;page<201;page++){
        const cursor=board.cursor,response=await api(`/api/runs/${encodeURIComponent(run.id)}/work-board?after_seq=${cursor}&limit=50`);
        if(!current())return;
        if(acceptServerInstance(response))throw new Error('サーバーが再起動したため、保存履歴を読み直します。');
        if(!Number.isSafeInteger(response?.redaction_revision)||response.redaction_revision<0||ui.boardRedactionRevision!==null&&response.redaction_revision<ui.boardRedactionRevision)throw new Error('掲示板の秘密情報更新を確認できませんでした。');
        if(response.redaction_revision!==ui.boardRedactionRevision){
          invalidateWorkBoardContent();ui.boardRedactionRevision=response.redaction_revision;action.epoch=board.epoch;board.loading=action;
          if(cursor>0)continue; // Re-fetch the entire public feed, never mix masking revisions.
        }
        if(response?.enabled!==true||response.run_id!==run.id||!Array.isArray(response.posts)||response.posts.length>50||
          typeof response.has_more!=='boolean'||typeof response.can_post!=='boolean'||!Number.isSafeInteger(response.last_seq)||response.last_seq<cursor||response.last_seq>200||
          !Number.isSafeInteger(response.next_after_seq)||!Number.isSafeInteger(response.remaining_posts)||response.remaining_posts<0||response.remaining_posts>200)throw new Error('掲示板の取得応答を確認できませんでした。');
        let next=cursor;
        for(const post of response.posts){if(!workBoardPostValid(post,run.id)||post.seq!==next+1)throw new Error('投稿の順番を確認できませんでした。');next=post.seq;}
        if(response.next_after_seq!==next||next>response.last_seq||response.has_more!==(next<response.last_seq)||response.has_more&&next===cursor)throw new Error('掲示板の続きの位置を確認できませんでした。');
        for(const post of response.posts)board.posts.set(post.seq,post);
        board.cursor=next;board.lastSeq=Math.max(board.lastSeq,response.last_seq);board.canPost=response.can_post;board.remaining=response.remaining_posts;board.loaded=true;
        renderWorkBoard(run);
        if(!response.has_more)return;
      }
      throw new Error('掲示板の取得上限に達しました。');
    }catch(error){if(current()){if(error.code==='redaction_capacity')hideWorkBoardAfterRedactionFailure();else board.error=errorText(error);}}
    finally{if(board.loading===action){board.loading=null;if(currentRunBoard(run.id))renderWorkBoard(getRun());}}
  })();
  renderWorkBoardControls(run);return action.promise;
}
function currentRunBoard(runId) { return ui.selectedRun===runId&&ui.boardOwner===runId&&ui.cockpitView==='board'; }
async function submitWorkBoardPost(retry=false) {
  const run=getRun();if(!run||archivedRun(run)||ui.boardOwner!==run.id||!workBoardEnabled(run))return;
  const board=workBoardState(run.id);saveWorkBoardDraft();
  let action=board.operation;
  if(retry){if(action?.status!=='unknown')return;}
  else{
    if(action||!workBoardActive(run)||!board.loaded||!board.canPost||board.remaining<=0||ui.boardComposingRun===run.id||!board.draft.body.trim()||[...board.draft.body].length>2000)return;
    action={id:crypto.randomUUID(),body:board.draft.body,reply_to:board.draft.reply_to,revision:board.draft.revision,status:'pending',hidePreview:false};board.operation=action;
  }
  action.status='pending';board.error='';board.status=retry?'前回の投稿の受付結果を確認しています…':'投稿を送信しています…';renderWorkBoardControls(run);
  const epoch=board.epoch,instance=ui.instanceId,body={body:action.body,client_post_id:action.id};if(action.reply_to!==null)body.reply_to=action.reply_to;
  try{
    const response=await api(`/api/runs/${encodeURIComponent(run.id)}/work-board`,{method:'POST',body});
    if(response?.ok!==true||typeof response.duplicate!=='boolean'||!workBoardPostValid(response.post,run.id)||response.post.author_kind!=='human'){
      const error=new Error('投稿の受付応答を確認できませんでした。');error.outcomeUnknown=true;throw error;
    }
    if(instance!==ui.instanceId||ui.workBoards.get(run.id)!==board||board.operation!==action)return;
    board.lastSeq=Math.max(board.lastSeq,response.post.seq);
    // A concurrent redaction change invalidates this body; the next GET supplies freshly masked text.
    board.status=`投稿 #${response.post.seq} ${response.duplicate?'の受付を確認しました':'を受け付けました'}。閲覧・理解は未確認です。`;
    if(board.epoch!==epoch)board.status+=' 公開本文を再取得します。';
    if(board.draft.revision===action.revision&&board.draft.body===action.body&&board.draft.reply_to===action.reply_to&&ui.boardComposingRun!==run.id){
      board.draft={body:'',reply_to:null,revision:board.draft.revision+1};if(ui.boardOwner===run.id)$('workBoardInput').value='';
    }
    board.operation=null;
  }catch(error){
    if(instance!==ui.instanceId||ui.workBoards.get(run.id)!==board||board.operation!==action)return;
    if(error.outcomeUnknown||error.code==='redaction_capacity'){action.status='unknown';board.status='送信結果は未確認です。自動再送信はしません。';}
    else{board.operation=null;board.status='投稿は確認できませんでした。下書きは保持しています。';}
    board.error=board.epoch===epoch?errorText(error):'公開内容の更新中に投稿結果を取得できませんでした。';
    if(error.code==='redaction_capacity')hideWorkBoardAfterRedactionFailure();
  }finally{if(instance===ui.instanceId&&ui.workBoards.get(run.id)===board&&currentRunBoard(run.id)){renderWorkBoard(getRun());if(!board.operation)void loadWorkBoard(getRun(),true);}}
}
// --- the sizes of the screen's parts: fixed as designed, or free -------------------------------------------
// Everything was held within one screen, each part with a share of it; on a small screen every part was small.
// Each part can be set "free": its edge can then be dragged (the rails' width, a centre panel's height), and the
// centre scrolls where its panels are taller than the screen. A rail can also be put away. "Fixed" is the designed
// size. The choice is kept by the application (like the faces), not by the browser: it is read with the
// configuration and saved a moment after a change.
const LAYOUT_PARTS={left:{rail:true,min:180,label:'担当一覧の幅'},right:{rail:true,min:260,label:'担当の詳細の幅'},
  team:{min:260,start:640,label:'チーム図の高さ'},feed:{min:220,start:600,label:'メッセージと進捗の高さ'},monitor:{min:140,label:'担当ごとの状況の高さ'}};   // the monitor, free, is as tall as what it holds until it is dragged
function readLayout(saved) {
  // What was saved, as far as it is a layout; anything else is "fixed, as designed".
  const layout=Object.fromEntries(Object.keys(LAYOUT_PARTS).map(part=>[part,{free:false,size:null,collapsed:false}]));
  for(const part of Object.keys(layout)){
    const row=saved&&typeof saved==='object'?saved[part]:null;if(!row||typeof row!=='object')continue;
    layout[part].free=row.free===true;layout[part].collapsed=LAYOUT_PARTS[part].rail===true&&row.collapsed===true;
    if(Number.isSafeInteger(row.size)&&row.size>=80&&row.size<=4000)layout[part].size=row.size;
  }
  return layout;
}
function applyLayoutPreference(saved) {
  if(ui.layoutDrag||ui.layoutSaveTimer)return;   // a change of this page is on its way: it is not taken back by an older answer
  ui.layout=readLayout(saved);applyLayout();
}
function saveLayout() {
  // A moment after the last change, so that a drag is one request.
  clearTimeout(ui.layoutSaveTimer);
  ui.layoutSaveTimer=setTimeout(async()=>{
    ui.layoutSaveTimer=null;
    try{await api('/api/layout',{method:'PUT',body:ui.layout});}catch(_){/* kept for this page as long as it is open */}
  },400);
}
function layoutElement(part) {
  return part==='left'?document.querySelector('.app-shell>.sidebar'):part==='right'?$('agentInspector'):part==='team'?document.querySelector('.network-panel')
    :part==='feed'?document.querySelector('.activity-panel'):$('coordinationMonitor');
}
function layoutShown(node) { return Boolean(node)&&typeof getComputedStyle==='function'&&getComputedStyle(node).display!=='none'; }
function paintLayoutControls() {
  for(const [id,part] of [['sidebarSize','left'],['inspectorSize','right'],['teamSize','team'],['feedSize','feed'],['monitorSize','monitor']]){
    const button=$(id),row=ui.layout?.[part];if(!button||!row)continue;
    button.textContent=row.free?'可変':'固定';button.setAttribute('aria-pressed',String(row.free));
    button.setAttribute('aria-label',`${LAYOUT_PARTS[part].label}: ${row.free?'可変':'固定'}`);
    button.title=row.free?`可変: ${LAYOUT_PARTS[part].rail?'内側の端':'下の端'}をドラッグして大きさを変えられます（このボタンにフォーカスして矢印キーでも変えられます）。押すと固定に戻します`:'固定: 決まった大きさで表示しています。押すと、端をドラッグして大きさを変えられるようになります';
  }
  for(const [id,part] of [['toggleSidebar','left'],['toggleInspector','right']]){const button=$(id);if(button&&ui.layout)button.setAttribute('aria-pressed',String(!ui.layout[part].collapsed));}
  const roomy=$('layoutRoomy');if(roomy&&ui.layout)roomy.setAttribute('aria-pressed',String(['team','feed','monitor'].every(part=>ui.layout[part].free)));
}
function applyLayout() {
  const shell=document.querySelector('.app-shell'),layout=ui.layout;if(!shell||!layout)return;
  for(const part of ['team','feed','monitor']){
    const row=layout[part],key='free'+part[0].toUpperCase()+part.slice(1);
    const height=row.size||LAYOUT_PARTS[part].start;
    if(row.free)shell.dataset[key]='true';else delete shell.dataset[key];
    if(row.free&&height)shell.style?.setProperty?.(`--${part}-height`,`${height}px`);else shell.style?.removeProperty?.(`--${part}-height`);
  }
  for(const part of Object.keys(LAYOUT_PARTS))layoutElement(part)?.classList.toggle('size-free',layout[part].free&&!layout[part].collapsed);
  // The rails. Untouched, the stylesheet's own columns stand; only a rail that is put away or was dragged sets them.
  shell.dataset.leftRail=layout.left.collapsed?'collapsed':layout.left.free?'free':'fixed';
  shell.dataset.rightRail=layout.right.collapsed?'collapsed':layout.right.free?'free':'fixed';
  if(shell.style)shell.style.gridTemplateColumns='';
  paintLayoutControls();
  if(!Object.values(layout).some(row=>row.free)&&document.documentElement?.dataset)delete document.documentElement.dataset.resizeEdge;
  const custom=part=>layout[part].collapsed||(layout[part].free&&layout[part].size);
  if(!shell.style||typeof getComputedStyle!=='function'||!(custom('left')||custom('right')))return;
  const tracks=String(getComputedStyle(shell).gridTemplateColumns||'').split(' ').filter(Boolean).map(parseFloat);
  if(tracks.length<2||tracks.some(value=>!Number.isFinite(value)))return;   // one column (a phone): nothing to arrange
  const width=shell.clientWidth||0,limit=part=>Math.max(LAYOUT_PARTS[part].min,Math.min(layout[part].size,Math.round(width*.6)||layout[part].size));
  const main=layoutShown($('main')),columns=[];
  if(layoutShown(layoutElement('left')))columns.push(`${layout.left.free&&layout.left.size?limit('left'):tracks[0]}px`);
  if(main)columns.push('minmax(0,1fr)');
  if(layoutShown(layoutElement('right')))columns.push(main?`${layout.right.free&&layout.right.size?limit('right'):tracks[tracks.length-1]}px`:'minmax(0,1fr)');
  if(columns.length)shell.style.gridTemplateColumns=columns.join(' ');
}
function layoutSize(part) {
  // The size a part has now, as the start of a change.
  const row=ui.layout[part],box=layoutElement(part)?.getBoundingClientRect?.();
  return row.size||Math.round((LAYOUT_PARTS[part].rail?box?.width:box?.height)||LAYOUT_PARTS[part].start||LAYOUT_PARTS[part].min);
}
function setLayoutSize(part,size) {
  const shell=document.querySelector('.app-shell'),most=LAYOUT_PARTS[part].rail?Math.round((shell?.clientWidth||1600)*.6):2400;
  ui.layout[part].size=Math.max(LAYOUT_PARTS[part].min,Math.min(most,Math.round(size)));applyLayout();
}
function toggleLayoutFree(part) {
  const row=ui.layout[part];row.free=!row.free;
  if(row.free&&!row.size&&LAYOUT_PARTS[part].start)row.size=Math.max(LAYOUT_PARTS[part].start,layoutSize(part));
  applyLayout();saveLayout();refitNetworkAfterLayout();
}
function refitNetworkAfterLayout() {
  // The diagram has another space now: it is fitted to it again (as after the window's own size changes).
  if(ui.cockpitView==='network'&&ui.selectedRun&&ui.networkLayout&&ui.networkCanvas)globalThis.requestAnimationFrame?.(()=>fitNetwork());
}
function layoutEdgeAt(event) {
  // The free part whose edge lies under the pointer: a rail's inner edge, a centre panel's lower edge.
  if(!ui.layout||event.target?.closest?.('dialog'))return null;
  for(const part of Object.keys(LAYOUT_PARTS)){
    const row=ui.layout[part];if(!row.free||row.collapsed)continue;
    const node=layoutElement(part);if(!layoutShown(node))continue;
    const box=node.getBoundingClientRect();if(!box.width||!box.height)continue;
    const within=LAYOUT_PARTS[part].rail?event.clientY>=box.top&&event.clientY<=box.bottom:event.clientX>=box.left&&event.clientX<=box.right;
    const edge=part==='left'?box.right:part==='right'?box.left:box.bottom,at=LAYOUT_PARTS[part].rail?event.clientX:event.clientY;
    if(within&&Math.abs(at-edge)<=5)return part;
  }
  return null;
}
function initializeLayout() {
  ui.layout=ui.layout||readLayout(null);ui.layoutDrag=null;ui.layoutSaveTimer=ui.layoutSaveTimer||null;
  const root=document.documentElement;
  for(const [id,part] of [['sidebarSize','left'],['inspectorSize','right'],['teamSize','team'],['feedSize','feed'],['monitorSize','monitor']]){
    const button=$(id);if(!button)continue;
    button.addEventListener('click',()=>toggleLayoutFree(part));
    button.addEventListener('keydown',event=>{
      const step={ArrowLeft:part==='left'?-24:part==='right'?24:0,ArrowRight:part==='left'?24:part==='right'?-24:0,ArrowUp:LAYOUT_PARTS[part].rail?0:-32,ArrowDown:LAYOUT_PARTS[part].rail?0:32}[event.key];
      if(!step||!ui.layout[part].free)return;
      event.preventDefault();setLayoutSize(part,layoutSize(part)+step);saveLayout();
    });
  }
  for(const [id,part] of [['toggleSidebar','left'],['toggleInspector','right']])$(id)?.addEventListener('click',()=>{ui.layout[part].collapsed=!ui.layout[part].collapsed;applyLayout();saveLayout();refitNetworkAfterLayout();});
  $('layoutRoomy')?.addEventListener('click',()=>{
    const free=!['team','feed','monitor'].every(part=>ui.layout[part].free);
    for(const part of ['team','feed','monitor']){ui.layout[part].free=free;if(free&&!ui.layout[part].size&&LAYOUT_PARTS[part].start)ui.layout[part].size=LAYOUT_PARTS[part].start;}
    applyLayout();saveLayout();refitNetworkAfterLayout();
  });
  document.addEventListener('pointermove',event=>{
    const drag=ui.layoutDrag;
    if(drag){
      const delta=LAYOUT_PARTS[drag.part].rail?(event.clientX-drag.at)*(drag.part==='left'?1:-1):event.clientY-drag.at;
      setLayoutSize(drag.part,drag.size+delta);event.preventDefault();return;
    }
    if(!Object.values(ui.layout).some(row=>row.free))return;
    const part=layoutEdgeAt(event);
    if(part)root.dataset.resizeEdge=LAYOUT_PARTS[part].rail?'column':'row';else delete root.dataset.resizeEdge;
  });
  document.addEventListener('pointerdown',event=>{
    if(event.button!==0)return;
    const part=layoutEdgeAt(event);if(!part)return;
    ui.layoutDrag={part,at:LAYOUT_PARTS[part].rail?event.clientX:event.clientY,size:layoutSize(part)};
    root.dataset.resizing='true';event.preventDefault();event.stopPropagation();
  },true);
  const end=()=>{if(!ui.layoutDrag)return;ui.layoutDrag=null;delete root.dataset.resizing;saveLayout();refitNetworkAfterLayout();};
  document.addEventListener('pointerup',end);document.addEventListener('pointercancel',end);
  globalThis.addEventListener?.('resize',applyLayout);
  applyLayout();
}
function setCockpitView(view) {
  // The centre shows one thing at a time: progress (who is doing what, and the messages), the team diagram, or the board.
  if(!['progress','network','board','inspector'].includes(view))return;
  rememberWorkBoardView();
  ui.cockpitView=view;document.querySelector('.app-shell').dataset.cockpitView=view;applyLayout();
  for(const [id,mode] of [['progressView','progress'],['networkView','network'],['boardView','board'],['inspectorView','inspector']])$(id).setAttribute('aria-pressed',String(view===mode));
  if(view!=='network'){clearNetworkHover();stopNetworkMotion();}
  // A diagram that was laid out while it was not on the screen is fitted to the space it now has.
  else if(ui.selectedRun&&ui.networkLayout&&networkViewState().fitPending)fitNetwork();
  renderWorkBoard(getRun());renderNetworkPreview();paintNetworkMotionState();
}
function revealInspector() { if(window.matchMedia?.('(max-width: 1100px)').matches)setCockpitView('inspector'); }
function svgElement(tag,attributes={}) {
  const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [key,value] of Object.entries(attributes))node.setAttribute(key,String(value));
  return node;
}
// --- Faces: every agent is shown with a face, and each piece of work deals them out afresh ----------------
// 26 characters (kind: human or robot), each in three manners (FACE_STYLES): an illustration drawn here from a
// few shapes, and two sets of pictures kept under static/faces (real and anime; fictional, made with an image
// model and supplied by the project's owner). The anime set is used only where the human ticked it.
// hair: [style, colour]; wear: [kind, main colour, second colour, third colour]; extra: things worn or grown.
const FACE_SKINS=['#f3cfae','#e9b991','#d8a276','#c18a61','#f7dcc4','#a8734f'];
const FACE_STYLES=['flat','real','anime'],FACE_STYLE_LABELS={flat:'イラスト',real:'リアル',anime:'アニメ'};
const FACES=[
  {id:'shades',name:'黒スーツとサングラス',kind:'human',bg:'#3c4654',skin:1,hair:['slick','#141518'],eyes:'none',mouth:'flat',wear:['suit','#15161a','#eeeeea','#0d0e10'],extra:['shades']},
  {id:'office',name:'ふつうの会社員',kind:'human',bg:'#3f5870',skin:0,hair:['short','#2e221b'],eyes:'normal',mouth:'smile',wear:['suit','#27405f','#f2f4f6','#b9413c'],extra:[]},
  {id:'languid',name:'気だるそうなお姉さん',kind:'human',bg:'#6a5568',skin:4,hair:['long','#5b3a2c'],eyes:'sleepy',mouth:'pout',wear:['cardigan','#c9b79a','#f4efe6',''],extra:['mole']},
  {id:'ledger',name:'眼鏡の経理さん',kind:'human',bg:'#4d5a52',skin:0,hair:['side','#22201f'],eyes:'normal',mouth:'flat',wear:['suit','#6b7078','#f2f4f6','#3d5a80'],extra:['glasses']},
  {id:'rookie',name:'元気な新人',kind:'human',bg:'#3d6a74',skin:1,hair:['spiky','#3a2a1e'],eyes:'wide',mouth:'grin',wear:['shirt','#f2f4f6','#dfe5ea','#d9534a'],extra:['blush']},
  {id:'chief',name:'ベテラン課長',kind:'human',bg:'#5c5346',skin:2,hair:['bald','#8d8f93'],eyes:'smile',mouth:'smile',wear:['suit','#5a4635','#f0ece2','#7c2f2f'],extra:['mustache']},
  {id:'planner',name:'ポニーテールの企画さん',kind:'human',bg:'#3f6b58',skin:0,hair:['pony','#3b2a22'],eyes:'smile',mouth:'smile',wear:['coat','#2f7d63','#f4efe6',''],extra:['blush']},
  {id:'labcoat',name:'ボブの研究員',kind:'human',bg:'#51607c',skin:4,hair:['bob','#1f1d22'],eyes:'normal',mouth:'flat',wear:['coat','#f1f3f5','#8fb3d9',''],extra:['glasses']},
  {id:'beard',name:'ひげのエンジニア',kind:'human',bg:'#3d4f45',skin:2,hair:['beanie','#b3523f'],eyes:'normal',mouth:'smile',wear:['hoodie','#3f5a48','#cfd8d2',''],extra:['beard']},
  {id:'operator',name:'ヘッドセットのオペレーター',kind:'human',bg:'#3a5f7d',skin:1,hair:['short','#4a3324'],eyes:'smile',mouth:'smile',wear:['shirt','#5d87b8','#eef2f6',''],extra:['headset']},
  {id:'secretary',name:'お団子の秘書さん',kind:'human',bg:'#6d4450',skin:0,hair:['bun','#231a18'],eyes:'sharp',mouth:'smirk',wear:['suit','#7a2f45','#f6f1ea','#f6f1ea'],extra:['earring']},
  {id:'advisor',name:'白髪の顧問',kind:'human',bg:'#474a52',skin:1,hair:['slick','#d9dadd'],eyes:'sharp',mouth:'flat',wear:['suit','#33363d','#f2f4f6','#8a6d2f'],extra:['brows']},
  {id:'nightowl',name:'パーカーの夜型',kind:'human',bg:'#463f63',skin:4,hair:['curly','#2a2430'],eyes:'sleepy',mouth:'flat',wear:['hoodie','#5b4a86','#d9d3ea',''],extra:['bags']},
  {id:'foreman',name:'現場の職人',kind:'human',bg:'#6a5a3c',skin:3,hair:['helmet','#e6b422'],eyes:'normal',mouth:'grin',wear:['work','#d2691e','#f0e6c8',''],extra:['stubble']},
  {id:'courier',name:'キャップの配達員',kind:'human',bg:'#3c5f6a',skin:2,hair:['cap','#2b6f9e'],eyes:'smile',mouth:'grin',wear:['shirt','#2b6f9e','#e8eef2',''],extra:[]},
  {id:'designer',name:'カーリーヘアのデザイナー',kind:'human',bg:'#6b5a3a',skin:3,hair:['curly','#3b2418'],eyes:'normal',mouth:'smile',wear:['knit','#c9962e','#e0b24f',''],extra:['roundglasses']},
  {id:'detective',name:'トレンチコートの調査役',kind:'human',bg:'#55503f',skin:1,hair:['side','#3a3027'],eyes:'sharp',mouth:'smirk',wear:['coat','#b79b6c','#3b3f48',''],extra:['stubble']},
  {id:'athlete',name:'短髪の体育会系',kind:'human',bg:'#3f6a4b',skin:3,hair:['buzz','#1c1a19'],eyes:'wide',mouth:'grin',wear:['knit','#2f8f5b','#f2f4f6',''],extra:['brows']},
  {id:'boxbot',name:'四角いロボ',kind:'robot',bg:'#2f4856',shape:'box',metal:'#9fb4c2',dark:'#4f6472',led:'#6fe3f2'},
  {id:'visorbot',name:'バイザーロボ',kind:'robot',bg:'#3a3550',shape:'visor',metal:'#c9cbd6',dark:'#5a5d73',led:'#ff6b6b'},
  {id:'eyebot',name:'一つ目ロボ',kind:'robot',bg:'#35523f',shape:'cyclops',metal:'#b9c7a8',dark:'#5c6f55',led:'#ffd166'},
  {id:'retrobot',name:'レトロロボ',kind:'robot',bg:'#5a4634',shape:'retro',metal:'#d0b48a',dark:'#7a6248',led:'#7bdc8a'},
  {id:'tvbot',name:'モニターロボ',kind:'robot',bg:'#2d3f5c',shape:'tv',metal:'#8fa3bf',dark:'#3f4d66',led:'#8ef0c0'},
  {id:'sitebot',name:'工事ロボ',kind:'robot',bg:'#4c4a36',shape:'dome',metal:'#e3b62e',dark:'#3a3a36',led:'#ff9f43'},
  {id:'bugbot',name:'まるいロボ',kind:'robot',bg:'#4a3d5e',shape:'bug',metal:'#e6e2ee',dark:'#7c7396',led:'#b79cff'},
  {id:'catbot',name:'ねこ耳ロボ',kind:'robot',bg:'#5a3f4a',shape:'cat',metal:'#f0c7cf',dark:'#9a6b78',led:'#ff8fb1'}
];
const FACE_INK='#1d1d22';
// A lighter (amount > 0) or darker (amount < 0) shade of a #rrggbb colour.
function faceTone(hex,amount) {
  const value=parseInt(hex.slice(1,7),16),toward=amount<0?0:255,share=Math.abs(amount);
  return '#'+[value>>16,(value>>8)&255,value&255].map(part=>Math.round(part+(toward-part)*share).toString(16).padStart(2,'0')).join('');
}
function facePen(add) {
  return {shape:(d,fill,more={})=>add('path',{d,fill,...more}),
    line:(d,stroke,width,more={})=>add('path',{d,fill:'none',stroke,'stroke-width':width,'stroke-linecap':'round','stroke-linejoin':'round',...more})};
}
// Hair that falls behind the head.
function faceHairBack(add,hair,fill) {
  const {shape}=facePen(add);
  if(hair==='long')shape('M15 27Q14 7 32 7Q50 7 49 27L50 51Q42 48 41 36L23 36Q22 48 14 51Z',fill);
  if(hair==='bob')shape('M16 27Q15 8 32 8Q49 8 48 27L48 39Q44 42 42 36L22 36Q20 42 16 39Z',fill);
  if(hair==='pony')shape('M43 14Q57 14 55 31Q54 38 50 40Q52 30 46 24Z',fill);
  if(hair==='bun')add('circle',{cx:32,cy:7.5,r:5.5,fill});
}
// Shoulders and what is worn. fill: the main colour, or a shading of it.
function faceWear(add,face,fill) {
  const [wear,,second,third]=face.wear,{shape,line}=facePen(add);
  shape('M6 64Q8 47 23 44L41 44Q56 47 58 64Z',fill);
  if(wear==='suit'){shape('M25 44L32 56L39 44Z',second);shape('M30.6 46.5L33.4 46.5L34.6 55L32 58.5L29.4 55Z',third);line('M25 44L29.5 57M39 44L34.5 57','#00000055',1);}
  if(wear==='shirt'){shape('M25 44L32 51L28 54Z',second);shape('M39 44L32 51L36 54Z',second);if(third)shape('M31 50.5L33 50.5L34 58L32 60.5L30 58Z',third);}
  if(wear==='hoodie'){line('M21.5 45.5Q32 56 42.5 45.5',second,2.2);line('M29.5 52L29 60M34.5 52L35 60',second,1.1);}
  if(wear==='knit')add('rect',{x:25.5,y:40.5,width:13,height:6.5,rx:2.5,fill:second});
  if(wear==='coat'){shape('M26 44L32 58L38 44Z',second);line('M26 44L21.5 52L27 55M38 44L42.5 52L37 55','#00000040',1);}
  if(wear==='cardigan'){shape('M24 44L32 61L40 44Z',second);line('M24 44L32 61L40 44','#00000030',.9);}
  if(wear==='work'){add('rect',{x:9,y:55,width:46,height:3,fill:second});shape('M27 44L32 50L37 44Z','#00000033');}
}
// Hair in front of the head, or what is worn on it. fill: the hair's colour or a shading of it; tint: its plain colour.
function faceHairFront(add,hair,fill,tint) {
  const {shape,line}=facePen(add);
  if(hair==='slick'){shape('M20 25Q19 10 32 10Q45 10 44 25Q42 17 32 16.5Q22 17 20 25Z',fill);line('M25 13.2Q32 11.4 39 13.2M27 15.4Q32 14.2 37 15.4','#ffffff30',.8);}
  if(hair==='short')shape('M20 26Q18 10 32 10Q46 10 44 26Q43 20 38 18Q30 21 23 18Q21 21 20 26Z',fill);
  if(hair==='side')shape('M20 27Q17 10 33 10Q46 10 44 27Q43 19 36 17Q27 16 23 21Q21 23 20 27Z',fill);
  if(hair==='long')shape('M20 26Q21 13 32 13Q43 13 44 26Q40 18.5 33 19Q25 18.5 20 26Z',fill);
  if(hair==='bob')shape('M20 25Q20 12 32 12Q44 12 44 25Q38 21 32 22Q26 21 20 25Z',fill);
  if(hair==='pony'||hair==='bun')shape('M20 25Q19 10 32 10Q45 10 44 25Q41 17 32 17Q23 17 20 25Z',fill);
  if(hair==='spiky')shape('M19 26L20 14L24.5 18L27 9L31.5 16L36 9L38.5 17L44 13L45 26Q40 18 32 18Q24 18 19 26Z',fill);
  if(hair==='curly')for(const [cx,cy,r] of [[21,22.5,4],[22.5,17,5],[27,12.5,5.5],[33.5,11.5,5.5],[39.5,13.5,5.5],[43.5,19,4.6]])add('circle',{cx,cy,r,fill});
  if(hair==='buzz')shape('M20.5 24Q20 11.5 32 11.5Q44 11.5 43.5 24Q40 15.5 32 15.5Q24 15.5 20.5 24Z',fill,{'fill-opacity':.85});
  if(hair==='bald'){shape('M19.8 28Q18.8 20 22.4 16.5Q21.2 22.5 21.4 28Z',fill);shape('M44.2 28Q45.2 20 41.6 16.5Q42.8 22.5 42.6 28Z',fill);line('M27 15Q30 13.4 33 14','#ffffff40',1);}
  if(hair==='cap'){shape('M19.5 23Q20 9 32 9Q44 9 44.5 23Z',fill);shape('M18 22.5L49 22.5Q52.5 23 51.5 25.6L18 25.6Z',faceTone(tint,-.35));}
  if(hair==='helmet'){shape('M18.5 24Q19 8 32 8Q45 8 45.5 24Z',fill);add('rect',{x:16.5,y:22.6,width:31,height:3.2,rx:1.4,fill:tint});line('M32 8.4L32 22.4','#00000030',1.4);}
  if(hair==='beanie'){shape('M19.5 24Q19 9 32 9Q45 9 44.5 24Z',fill);add('rect',{x:19,y:20.5,width:26,height:5,rx:1.6,fill:faceTone(tint,.22)});}
}
// Things worn on the face and head, the same in every manner.
function faceWorn(add,face) {
  const extra=new Set(face.extra),{shape,line}=facePen(add);
  if(extra.has('shades')){shape('M21.5 25.5L30.6 25.5L30 30.6Q26 32.2 22.4 30.6Z','#0b0c0f');shape('M33.4 25.5L42.5 25.5L41.6 30.6Q38 32.2 34 30.6Z','#0b0c0f');line('M30.4 26.6L33.6 26.6M21.6 26.4L19.6 27.4M42.4 26.4L44.4 27.4','#0b0c0f',1.3);line('M23.2 27L25.6 27M35.2 27L37.6 27','#ffffff55',.8);}
  if(extra.has('glasses')||extra.has('roundglasses')){const rim=extra.has('roundglasses')?'#b8892b':'#262a33';for(const cx of [26.6,37.4])add('circle',{cx,cy:28.6,r:4.3,fill:'#ffffff','fill-opacity':.14,stroke:rim,'stroke-width':1.2});line('M30.9 28.2L33.1 28.2M22.3 28L20 27.4M41.7 28L44 27.4',rim,1.1);}
  if(extra.has('earring'))add('circle',{cx:19.4,cy:33.2,r:1.35,fill:'#e6c15a'});
  if(extra.has('headset')){line('M18.6 27Q18.6 8.2 32 8.2Q45.4 8.2 45.4 27','#24272d',2.4);add('rect',{x:15.6,y:24,width:5.2,height:9.4,rx:2.2,fill:'#24272d'});add('rect',{x:43.2,y:24,width:5.2,height:9.4,rx:2.2,fill:'#24272d'});line('M18.4 33Q19.6 39.6 27 38.8','#24272d',1.4);add('circle',{cx:27.6,cy:38.7,r:1.5,fill:'#24272d'});}
}
// The flat illustration.
function drawHumanFace(add,face) {
  const skin=FACE_SKINS[face.skin]||FACE_SKINS[0],[hair,tint]=face.hair,wear=face.wear[0],extra=new Set(face.extra),{shape,line}=facePen(add);
  faceHairBack(add,hair,tint);faceWear(add,face,face.wear[1]);
  if(wear!=='knit')add('rect',{x:27.5,y:37,width:9,height:9,fill:skin});
  add('rect',{x:27.5,y:39.5,width:9,height:3,fill:'#00000018'});
  add('circle',{cx:19.6,cy:29,r:2.6,fill:skin});add('circle',{cx:44.4,cy:29,r:2.6,fill:skin});
  shape('M20 26Q20 12 32 12Q44 12 44 26Q44 40 32 42Q20 40 20 26Z',skin);
  if(extra.has('stubble'))shape('M21.5 31Q22 42 32 43.2Q42 42 42.5 31Q40 36.5 32 37Q24 36.5 21.5 31Z',hair==='helmet'?'#3a2f28':tint,{'fill-opacity':.28});
  if(extra.has('beard'))shape('M21.2 30Q21.5 42.5 32 44Q42.5 42.5 42.8 30Q40.5 36 32 36.6Q23.5 36 21.2 30Z','#4a3324');
  if(extra.has('blush')){add('circle',{cx:24.3,cy:33,r:2.5,fill:'#f08a7a','fill-opacity':.38});add('circle',{cx:39.7,cy:33,r:2.5,fill:'#f08a7a','fill-opacity':.38});}
  faceHairFront(add,hair,tint,tint);
  if(extra.has('brows'))line('M24 24.6L29.8 25.4M40 24.6L34.2 25.4',FACE_INK,1.6);
  if(face.eyes==='normal'){add('circle',{cx:27,cy:28.5,r:1.7,fill:FACE_INK});add('circle',{cx:37,cy:28.5,r:1.7,fill:FACE_INK});}
  if(face.eyes==='wide')for(const cx of [27,37]){add('circle',{cx,cy:28.4,r:3,fill:'#ffffff'});add('circle',{cx,cy:28.6,r:1.6,fill:FACE_INK});}
  if(face.eyes==='smile')line('M24.6 29Q27 26.2 29.4 29M34.6 29Q37 26.2 39.4 29',FACE_INK,1.5);
  if(face.eyes==='sleepy'){shape('M25.2 28.2Q27 31 28.8 28.2ZM35.2 28.2Q37 31 38.8 28.2Z',FACE_INK);line('M24.2 28L29.8 28M34.2 28L39.8 28',FACE_INK,1.6);}
  if(face.eyes==='sharp'){add('circle',{cx:27.4,cy:29.2,r:1.25,fill:FACE_INK});add('circle',{cx:36.6,cy:29.2,r:1.25,fill:FACE_INK});line('M24.4 27.2L29.8 28.4M39.6 27.2L34.2 28.4',FACE_INK,1.3);}
  if(extra.has('bags'))line('M24.8 31.2Q27 32.4 29.2 31.2M34.8 31.2Q37 32.4 39.2 31.2','#00000045',.9);
  if(extra.has('mustache'))shape('M26.6 33.8Q29.4 31.6 32 33.4Q34.6 31.6 37.4 33.8Q34.6 35.4 32 34.3Q29.4 35.4 26.6 33.8Z',tint);
  if(face.mouth==='smile')line('M27.5 35Q32 38.6 36.5 35','#7a3b2e',1.5);
  if(face.mouth==='grin')shape('M27 34.4Q32 40.4 37 34.4Z','#ffffff',{stroke:'#7a3b2e','stroke-width':.9,'stroke-linejoin':'round'});
  if(face.mouth==='flat')line('M28.6 35.8L35.4 35.8','#7a3b2e',1.5);
  if(face.mouth==='smirk')line('M28 36Q33 37 36.6 34','#7a3b2e',1.5);
  if(face.mouth==='pout'){line('M29.6 35.8Q32 34.6 34.4 35.8','#a3473f',1.6);line('M30.4 37.4Q32 38 33.6 37.4','#a3473f',1);}
  if(extra.has('mole'))add('circle',{cx:36.9,cy:33.4,r:.75,fill:'#4a2f28'});
  faceWorn(add,face);
}
function drawRobotFace(add,face) {
  const {metal,dark,led}=face,screen='#10161d',{shape,line}=facePen(add);
  const box=(x,y,width,height,rx,fill,more={})=>add('rect',{x,y,width,height,rx,fill,...more}),dot=(cx,cy,r,fill,more={})=>add('circle',{cx,cy,r,fill,...more});
  shape('M9 64Q11 50 24 48L40 48Q53 50 55 64Z',dark);box(27.5,41,9,8,1.5,dark);line('M27.5 44.5L36.5 44.5','#00000040',1);
  if(face.shape==='box'){line('M32 14L32 7.5',dark,1.6);dot(32,6,2.6,led);box(11.5,23.5,4.5,9,1.5,dark);box(48,23.5,4.5,9,1.5,dark);box(16,14,32,28,6,metal);
    for(const cx of [25,39]){dot(cx,26,4.4,screen);dot(cx,26,2.2,led);}box(24,34.2,16,4.2,1.2,screen);line('M28 34.6L28 38M32 34.6L32 38M36 34.6L36 38',metal,.9);}
  if(face.shape==='visor'){box(16,12.5,32,29.5,12,metal);box(19,21.5,26,8.5,4.2,screen);line('M23.5 25.8L40.5 25.8',led,2.4);dot(32,35.6,1.2,dark);dot(27.6,35.6,1.2,dark);dot(36.4,35.6,1.2,dark);box(13,24,3.2,7,1.2,dark);box(47.8,24,3.2,7,1.2,dark);}
  if(face.shape==='cyclops'){line('M26 14L22.5 7M38 14L41.5 7',dark,1.5);dot(22.2,6.4,1.9,led);dot(41.8,6.4,1.9,led);dot(32,27,15,metal);dot(32,26,7.4,screen);dot(32,26,3.6,led);dot(33.6,24.4,1,'#ffffff');line('M26 36.4Q32 39.4 38 36.4',dark,1.5);}
  if(face.shape==='retro'){line('M24 16L21 8M40 16L43 8',dark,1.5);dot(20.8,7.4,2,led);dot(43.2,7.4,2,led);shape('M17 16L47 16L45 42L19 42Z',metal);box(21.5,21.5,7,6.5,1,screen);box(35.5,21.5,7,6.5,1,screen);box(23.6,23.4,2.8,2.8,.4,led);box(37.6,23.4,2.8,2.8,.4,led);
    line('M24 33.4L40 33.4M24 36L40 36M24 38.6L40 38.6',dark,1.1);dot(19.6,18.6,.9,dark);dot(44.4,18.6,.9,dark);}
  if(face.shape==='tv'){line('M32 13L26.5 6.5M32 13L37.5 6.5',dark,1.5);box(14,13,36,29,4.5,dark);box(17,16,30,22.5,2.5,screen);for(const x of [22.5,37.5])box(x,21,4,5.5,.6,led);
    shape('M24 31L26.5 31L26.5 33.4L37.5 33.4L37.5 31L40 31L40 35.8L24 35.8Z',led);dot(45.6,40,.9,led);}
  if(face.shape==='dome'){box(29.6,5.6,4.8,6,1.6,led);shape('M17 41L17 27Q17 12 32 12Q47 12 47 27L47 41Z',metal);shape('M17 30L47 30L47 34.5L17 34.5Z',dark);shape('M20 30L24 30L21 34.5L17 34.5ZM28 30L32 30L29 34.5L25 34.5ZM36 30L40 30L37 34.5L33 34.5ZM44 30L47 30L47 31L45 34.5L41 34.5Z',metal);
    add('ellipse',{cx:26,cy:22.6,rx:3.4,ry:4,fill:screen});add('ellipse',{cx:38,cy:22.6,rx:3.4,ry:4,fill:screen});dot(26,22.6,1.5,led);dot(38,22.6,1.5,led);line('M27.5 38L36.5 38',dark,1.4);}
  if(face.shape==='bug'){dot(32,27,15.5,metal);dot(25.4,25.6,6,screen);dot(38.6,25.6,6,screen);dot(25.4,25.6,3,led);dot(38.6,25.6,3,led);dot(26.6,24.2,.9,'#ffffff');dot(39.8,24.2,.9,'#ffffff');line('M28.4 35.6Q32 38 35.6 35.6',dark,1.4);line('M32 11.5L32 7',dark,1.4);dot(32,6,1.8,led);}
  if(face.shape==='cat'){shape('M17.5 20L19.5 7.5L28.5 14.5Z',metal);shape('M46.5 20L44.5 7.5L35.5 14.5Z',metal);shape('M19.8 16.6L20.8 11L25 14.4Z',led);shape('M44.2 16.6L43.2 11L39 14.4Z',led);box(16,13.5,32,28,11,metal);
    box(19.5,20.5,25,10.5,5,screen);line('M23.6 27Q26 24 28.4 27M35.6 27Q38 24 40.4 27',led,1.7);shape('M30.8 34.4L33.2 34.4L32 36Z',dark);line('M32 36L32 37.4M29.6 38Q32 39.6 34.4 38',dark,1);line('M21 35L16.5 34M21 37L16.5 38M43 35L47.5 34M43 37L47.5 38',dark,.8);}
}
// The illustration of a face, drawn here.
function faceSvg(face) {
  const svg=svgElement('svg',{viewBox:'6 2 52 52',class:'face','aria-hidden':'true',focusable:'false'});svg.dataset.face=face.id;svg.dataset.faceStyle='flat';
  const add=(tag,attributes)=>{const node=svgElement(tag,Object.fromEntries(Object.entries(attributes).filter(([,value])=>value!=='')));svg.appendChild(node);return node;};
  add('rect',{x:0,y:0,width:64,height:64,fill:face.bg});
  (face.kind==='robot'?drawRobotFace:drawHumanFace)(add,face);
  return svg;
}
// The picture of a face in the real or the anime manner: one of the files under /faces. A picture that cannot be
// loaded gives way to the illustration of the same face.
function facePicture(face,style) {
  const image=document.createElement('img');image.className='face';image.alt='';image.setAttribute('aria-hidden','true');
  image.decoding='async';image.draggable=false;image.width=256;image.height=256;image.dataset.face=face.id;image.dataset.faceStyle=style;
  image.addEventListener('error',()=>{if(image.parentNode){const drawn=faceSvg(face);drawn.setAttribute('class',image.className);image.replaceWith(drawn);}},{once:true});
  image.src=`/faces/${style}/${String(FACES.indexOf(face)+1).padStart(2,'0')}.webp`;
  return image;
}
function faceElement(face,style) { return style==='real'||style==='anime'?facePicture(face,style):faceSvg(face); }
// Which face an agent has: the faces are shuffled by the piece of work, and dealt in the order its agents joined.
// The same work always shows the same faces; another piece of work has another cast.
function faceSeed(text) { let seed=2166136261;for(const char of String(text)){seed^=char.codePointAt(0);seed=Math.imul(seed,16777619)>>>0;}return seed; }
// first: the character the human chose for the coordinator of that work (the run's pm_face). It comes first, and the
// others keep their shuffled order behind it. The server deals the same way (workbench/personas.py).
function faceOrder(runId,first='') {
  if(!ui.faceOrders)ui.faceOrders=new Map();
  const key=first?`${runId}\n${first}`:runId;
  let order=ui.faceOrders.get(key);if(order)return order;
  let seed=faceSeed(runId);
  order=FACES.map((_,index)=>index);
  for(let index=order.length-1;index>0;index--){seed=(Math.imul(seed,1664525)+1013904223)>>>0;const other=seed%(index+1);[order[index],order[other]]=[order[other],order[index]];}
  const chosen=first?FACES.findIndex(face=>face.id===first):-1;
  if(chosen>=0)order=[chosen,...order.filter(index=>index!==chosen)];
  ui.faceOrders.set(key,order);while(ui.faceOrders.size>64)ui.faceOrders.delete(ui.faceOrders.keys().next().value);
  return order;
}
function runPmFace(runId) { const chosen=(ui.state?.runs||[]).find(run=>run.id===runId)?.pm_face;return typeof chosen==='string'?chosen:''; }
function agentFace(agent) {
  const assigned=agent.face_id&&FACES.find(face=>face.id===agent.face_id);
  if(assigned)return assigned;
  const place=Math.max(0,(ui.state?.agents||[]).filter(item=>item.run_id===agent.run_id).findIndex(item=>item.id===agent.id));
  return FACES[faceOrder(agent.run_id,runPmFace(agent.run_id))[place%FACES.length]];
}
// The start screen's choice of the coordinator's face: the characters by name, "おまかせ" first.
function fillPmFaceChoices() {
  const select=$('pmFaceSelect');if(!select||!select.appendChild)return;
  if((select.children?.length||0)<=1)for(const face of FACES){const option=element('option','',`${face.name}（${face.kind==='robot'?'ロボット':'人'}）`);option.value=face.id;select.appendChild(option);}
  select.value=ui.pmFace||'';
  for(const option of Array.from(select.options||[]))option.disabled=Boolean(ui.workerCast?.some(row=>row.face===option.value));
}
// The manners in use: the illustration and the real pictures, and the anime pictures only where the human ticked them.
function faceStyles() { return ui.faceAnime===true?FACE_STYLES:FACE_STYLES.filter(style=>style!=='anime'); }
// The manner of a piece of work: the one chosen on the screen, else one that goes with the work.
function faceStyle(runId) { const styles=faceStyles();return styles.includes(ui.faceStyle)?ui.faceStyle:styles[faceSeed('style:'+runId)%styles.length]; }
// The manner of the faces and the tick for the anime pictures are kept by the application (not by the browser):
// what was saved is taken over when the configuration is read, and a change is saved at once.
function applyFacePreferences(value) {
  const anime=value?.face_anime===true,style=['flat','real','anime'].includes(value?.face_style)&&(value.face_style!=='anime'||anime)?value.face_style:'';
  ui.faceAnime=anime;ui.faceStyle=style;ui.pmFace=FACES.some(face=>face.id===value?.pm_face)?value.pm_face:'';
  ui.workerCast=Array.isArray(value?.worker_cast)?value.worker_cast.map(row=>({...row})):[];
  fillPmFaceChoices();renderCastSummary();
  const select=$('faceStyleSelect'),box=$('faceAnimeAllow');if(!select||!box)return;
  box.checked=anime;select.value=style||'auto';
  const option=select.querySelector?.('option[value="anime"]');if(option)option.disabled=!anime;
}
async function saveFacePreferences(cast=ui.workerCast,style=ui.faceStyle) {
  const wanted={face_style:style||'auto',face_anime:ui.faceAnime===true,...(ui.pmFace?{pm_face:ui.pmFace}:{}),
    ...(cast?.length?{worker_cast:cast.map(row=>({...row}))}:{})},status=$('facePreferenceStatus');
  // The style, coordinator and worker choices share one file. Keep the writes in order.
  const before=ui.savingFaces;
  const save=async()=>{if(before)await before.catch(()=>{});return api('/api/preferences',{method:'PUT',body:wanted});};
  const pending=ui.savingFaces=save();
  try{const result=await pending;if(status)status.textContent='';return result?.preferences||true;}
  catch(_){if(status)status.textContent='顔とプロフィールの選択を保存できませんでした。';return false;}
  finally{if(ui.savingFaces===pending)ui.savingFaces=null;}
}
function agentFaceSvg(agent) { return faceElement(agentFace(agent),faceStyle(agent.run_id)); }
// Worker choices are a draft until saved. Jobs always use their own snapshot,
// including when preferences later change or the job is opened from history.
const CAST_VOICES={
  default:['本人らしく','選んだキャラクターの元の口調で話します。'],
  concise:['簡潔','要点を短く、結論から伝えます。'],
  gentle:['穏やか','やわらかく丁寧な言い方で伝えます。'],
  analytical:['論理的','根拠と結論を整理して説明します。'],
  curious:['好奇心旺盛','気づきや疑問をわかりやすく伝えます。'],
  energetic:['快活','明るく、はきはきと話します。'],
  cautious:['慎重','確かなことと未確認のことを区別して話します。']
};
function workerProfile(agent) {
  if(!agent?.face_id)return;
  const run=ui.state?.runs?.find(row=>row.id===agent.run_id);
  return run?.worker_cast?.find(item=>item.face===agent.face_id);
}
function workerDisplayName(agent) {
  const name=workerProfile(agent)?.name;
  return (name?name+' · ':'')+(agent.name||agent.id);
}
function castFace(id) { return FACES.find(face=>face.id===id); }
function castPortrait(face,style=ui.castDraft?.style??ui.faceStyle) { return faceElement(face,faceStyles().includes(style)?style:'real'); }
function renderCastSummary() {
  const area=$('castSummary');
  if(!area?.replaceChildren)return;
  area.replaceChildren();
  const rows=ui.workerCast||[];
  if(!rows.length){area.textContent='おまかせ　·　写真、性格、プロフィールを選べます';return;}
  for(const [index,row] of rows.entries()){
    const face=castFace(row.face);
    if(!face)continue;
    const chip=element('span','cast-chip');
    chip.append(castPortrait(face,ui.faceStyle),element('span','',String(index+1)+'　'+(row.name||face.name)));
    area.appendChild(chip);
  }
}
function openWorkerProfile() {
  const agent=getAgent(),run=getRun();if(!agent)return;
  const profile=workerProfile(agent),face=agentFace(agent);
  $('workerProfilePhoto').replaceChildren(agentFaceSvg(agent));
  $('workerProfileTitle').textContent=profile?.name||face.name;
  $('workerProfileRole').textContent=[agent.name,profile?.name?face.name:'',agent.profile_id].filter(Boolean).join(' · ');
  const voice=CAST_VOICES[profile?.personality]||CAST_VOICES.default;
  const neutral=agent.kind==='independent_reviewer'||agent.role==='reviewer'||agent.coordination?.kind==='ordered_work';
  $('workerProfileVoice').textContent=run?.persona===false?'担当の口調はオフ':neutral?'通常の口調':('性格　'+voice[0]);
  $('workerProfileBio').textContent=profile?.bio||agent.assignment||'';
  $('workerProfileDialog').showModal();
}
function castMatches(face) {
  const filter=$('castFilter').value,term=$('castSearch').value.trim().normalize('NFKC').toLowerCase();
  const row=ui.castDraft.rows.find(item=>item.face===face.id);
  if(filter==='chosen'?!row:filter&&filter!==face.kind)return false;
  return [face.name,face.id,row?.name||''].some(s=>s.normalize('NFKC').toLowerCase().includes(term));
}
function renderCastGrid() {
  const {rows}=ui.castDraft,grid=$('castGrid');
  const found=FACES.filter(castMatches);
  if(!found.some(face=>face.id===ui.castDraft.focus))ui.castDraft.focus=found[0]?.id;
  const {focus}=ui.castDraft;
  grid.replaceChildren();
  if(!found.length)grid.appendChild(element('p','cast-empty','該当する人物がいません。名前や絞り込みを変えてください。'));
  for(const face of found){
    const index=rows.findIndex(row=>row.face===face.id);
    const button=element('button','cast-tile');button.type='button';button.dataset.face=face.id;
    button.setAttribute('aria-pressed',String(face.id===focus));
    const title=rows[index]?.name||face.name;
    button.title=title;
    button.append(castPortrait(face),element('span','cast-caption',title));
    if(index>=0||face.id===ui.pmFace)button.appendChild(element('span','cast-marker',index>=0?String(index+1):'PM'));
    button.addEventListener('click',()=>selectCastFace(face.id));
    grid.appendChild(button);
  }
}
function filterCast() {
  renderCastGrid();renderCastEditor();renderCastOrder();
  $('castGrid').scrollTop=0;
}
function selectCastFace(id) {
  if(!ui.castDraft||ui.castDraft.busy)return;
  ui.castDraft.focus=id;
  if(!castMatches(castFace(id))){
    $('castSearch').value='';$('castFilter').value='';
    renderCastGrid();
  }
  for(const button of $('castGrid').querySelectorAll('button'))button.setAttribute('aria-pressed',String(button.dataset.face===id));
  renderCastEditor();renderCastOrder();
}
function renderCastVoice() {
  const voice=CAST_VOICES[$('castPersonality').value]||CAST_VOICES.default;
  $('castVoice').textContent=$('personaAllow')?.checked===false?'この作業では「担当の口調」がオフです。':voice[1];
}
function renderCastEditor() {
  const {focus,rows}=ui.castDraft,face=castFace(focus),index=rows.findIndex(row=>row.face===focus),row=rows[index];
  const pm=ui.pmFace===focus;
  $('castPhoto').replaceChildren(...(face?[castPortrait(face)]:[]));
  $('castCharacter').textContent=face?.name||'人物を選んでください';
  $('castDetails').textContent=!face?'':pm?'この人物は PM に選ばれています':row?'ワーカー '+(index+1)+' として選択中':face.kind==='robot'?'ロボット':'人物';
  const toggle=$('castToggle');
  toggle.textContent=pm?'PM として選択中':row?'選択から外す':rows.length>=16?'選択上限に達しました':'＋ ワーカーに追加';
  toggle.disabled=!face||pm||(!row&&rows.length>=16);
  toggle.className='button '+(row?'secondary':'primary');
  $('castFields').disabled=!row;
  $('castName').value=row?.name||'';$('castName').placeholder=face?.name||'';
  $('castBio').value=row?.bio||'';$('castRemaining').textContent=$('castBio').value.length+' / 160';
  $('castPersonality').value=row?.personality||'default';
  renderCastVoice();
}
function renderCastOrder() {
  const {focus,rows}=ui.castDraft,index=rows.findIndex(row=>row.face===focus);
  const order=$('castOrder'),max=Number($('maxWorkers').value);
  $('castCount').textContent='割り当て順　'+rows.length+' / 16';
  $('castEarlier').disabled=index<=0;$('castLater').disabled=index<0||index===rows.length-1;
  $('castReset').disabled=!rows.length;
  order.replaceChildren();
  if(!rows.length)order.textContent='全員おまかせ';
  for(const [i,item] of rows.entries()){
    const face=castFace(item.face),chip=element('button','cast-chip');chip.type='button';
    chip.dataset.face=item.face;
    chip.setAttribute('aria-pressed',String(item.face===focus));
    chip.append(castPortrait(face),element('span','',(i+1)+'　'+(item.name||face.name)));
    chip.addEventListener('click',()=>selectCastFace(item.face));
    order.appendChild(chip);
    if(item.face===focus&&chip.offsetLeft+chip.offsetWidth>order.scrollLeft+order.clientWidth)
      order.scrollLeft=chip.offsetLeft+chip.offsetWidth-order.clientWidth;
    if(item.face===focus&&chip.offsetLeft<order.scrollLeft)order.scrollLeft=chip.offsetLeft;
  }
  $('castStatus').textContent=max===0?'上限が0人のため、この作業は PM のみです。':rows.length>max?
    '現在の上限は'+max+'人です。選択は次回の作業にも残ります。':'追加した人を選ぶと、性格やプロフィールを編集できます。';
}
function changeCast(action) {
  const draft=ui.castDraft;if(!draft||draft.busy)return;
  const {focus,rows}=draft,index=rows.findIndex(row=>row.face===focus);
  if(action==='toggle'){
    if(index>=0)rows.splice(index,1);
    else if(focus&&focus!==ui.pmFace&&rows.length<16)rows.push({face:focus,name:'',bio:'',personality:'default'});
  }else if(action==='reset')rows.splice(0);
  else if(index>=0&&index+action>=0&&index+action<rows.length){
    rows.splice(index+action,0,rows.splice(index,1)[0]);
  }
  renderCastGrid();renderCastEditor();renderCastOrder();
}
function editCastField(field,value) {
  const {rows,focus,busy}=ui.castDraft;
  const row=rows.find(item=>item.face===focus);if(!row||busy)return;
  row[field]=value;
  if(field==='personality')renderCastVoice();
  if(field==='bio')$('castRemaining').textContent=value.length+' / 160';
  if(field==='name'){
    const tile=Array.from($('castGrid').querySelectorAll('button')).find(button=>button.dataset.face===focus);
    if(tile)tile.title=tile.children[1].textContent=value||castFace(focus).name;
    renderCastOrder();
  }
}
function openWorkerCast() {
  const rows=(ui.workerCast||[]).map(row=>({...row}));
  ui.castDraft={rows,style:ui.faceStyle||'',focus:rows[0]?.face||FACES.find(face=>face.id!==ui.pmFace).id};
  $('castStyle').value=ui.faceStyle||'auto';$('castAnime').disabled=ui.faceAnime!==true;
  $('castSearch').value='';$('castFilter').value='';
  renderCastGrid();renderCastEditor();renderCastOrder();
  $('workerCastDialog').showModal();
  $('castGrid').scrollTop=0;$('castSearch').focus();
}
async function commitWorkerCast() {
  const draft=ui.castDraft;if(!draft||draft.busy)return;
  draft.busy=true;
  const rows=draft.rows.map(row=>({...row,name:row.name.trim(),bio:row.bio.trim()}));
  const dialog=$('workerCastDialog');
  for(const node of dialog.querySelectorAll('section,header,footer'))node.inert=true;
  $('castStatus').textContent='保存しています…';
  const saved=await saveFacePreferences(rows,draft.style);
  for(const node of dialog.querySelectorAll('section,header,footer'))node.inert=false;
  draft.busy=false;
  if(!saved){$('castStatus').textContent='保存できませんでした。入力内容と接続を確認してください。';$('castSave').focus();return;}
  const styleChanged=ui.faceStyle!==draft.style;
  ui.faceStyle=draft.style;$('faceStyleSelect').value=ui.faceStyle||'auto';
  ui.workerCast=Array.isArray(saved.worker_cast)?saved.worker_cast:rows;fillPmFaceChoices();renderCastSummary();
  if(styleChanged)renderRun();
  dialog.close();trackTaskDraft();syncStartControl();schedulePreflight();
}
function bindWorkerCast() {
  const dialog=$('workerCastDialog');
  if(!dialog?.showModal||!$('openWorkerCast'))return;
  $('openWorkerCast').addEventListener('click',openWorkerCast);
  $('castPersonality').replaceChildren();
  for(const [value,[name]] of Object.entries(CAST_VOICES)){
    const option=element('option','',name);option.value=value;$('castPersonality').appendChild(option);
  }
  $('castStyle').addEventListener('change',event=>{
    ui.castDraft.style=faceStyles().includes(event.target.value)?event.target.value:'';
    renderCastGrid();renderCastEditor();renderCastOrder();
  });
  $('castSearch').addEventListener('input',filterCast);
  $('castFilter').addEventListener('change',filterCast);
  $('castGrid').addEventListener('keydown',event=>{
    if(event.isComposing||!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.key))return;
    const cells=Array.from($('castGrid').querySelectorAll('button')),index=cells.indexOf(event.target);
    if(index<0)return;
    const columns=cells.filter(node=>node.offsetTop===cells[0].offsetTop).length;
    const move={ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns,ArrowDown:columns}[event.key];
    event.preventDefault();cells[index+move]?.focus();
  });
  $('castName').addEventListener('input',event=>editCastField('name',event.target.value));
  $('castBio').addEventListener('input',event=>editCastField('bio',event.target.value));
  $('castPersonality').addEventListener('change',event=>editCastField('personality',event.target.value));
  $('castToggle').addEventListener('click',()=>changeCast('toggle'));
  $('castEarlier').addEventListener('click',()=>changeCast(-1));
  $('castLater').addEventListener('click',()=>changeCast(1));
  $('castReset').addEventListener('click',()=>changeCast('reset'));
  $('castSave').addEventListener('click',commitWorkerCast);
  $('castCancel').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('cancel',event=>{if(ui.castDraft?.busy)event.preventDefault();});
  dialog.addEventListener('close',()=>{ui.castDraft=null;});
  $('conversationFace').addEventListener('click',openWorkerProfile);
  $('closeWorkerProfile').addEventListener('click',()=>$('workerProfileDialog').close());
}

function retainedTeamEvents(run) {
  if(!run||(ui.compactState&&ui.loadedEventsRun!==run.id))return [];
  return ui.state.events.filter(event=>event.run_id===run.id).slice(-100);
}
function networkLayout(agents) {
  const ids=new Set(agents.map(agent=>agent.id)),placed=new Map();let top=32;
  const roots=agents.filter(agent=>!agent.parent_id||!ids.has(agent.parent_id));
  for(const root of [...roots,...agents]) {
    if(placed.has(root.id))continue;
    placed.set(root.id,{x:304,y:top});const levels=[];
    // Parent identity, not a model-written role label, defines the hierarchy.
    const pending=agents.filter(agent=>agent.parent_id===root.id).map(agent=>({agent,depth:1}));
    while(pending.length) {
      const {agent,depth}=pending.shift();if(placed.has(agent.id))continue;
      placed.set(agent.id,null);(levels[depth-1]??=[]).push(agent.id);
      pending.push(...agents.filter(child=>child.parent_id===agent.id&&!placed.has(child.id)).map(agent=>({agent,depth:depth+1})));
    }
    // Keep the original one-level coordinates. Grandchildren occupy later rows;
    // the existing per-run cache still owns all positions already shown/dragged.
    let y=top+176;
    for(const level of levels){
      for(let i=0;i<level.length;i++){const rowCount=Math.min(3,level.length-Math.floor(i/3)*3);placed.set(level[i],{x:92+(i%3)*212+(3-rowCount)*106,y:y+Math.floor(i/3)*164});}
      y+=Math.ceil(level.length/3)*164;
    }
    top=y+40;
  }
  return {positions:placed,width:720,height:Math.max(360,top)};
}
function currentMailLinks(agents,events) {
  const ids=new Set(agents.map(agent=>agent.id)),pairs=new Map();
  for(const event of events) {
    if(!['mail','mail_consumed'].includes(event.kind)||!ids.has(event.from_agent_id)||!ids.has(event.to_agent_id)||event.from_agent_id===event.to_agent_id)continue;
    const key=JSON.stringify([event.from_agent_id,event.to_agent_id]);
    const stage=networkMailStage(event),previous=pairs.get(key);
    pairs.delete(key);pairs.set(key,{from:event.from_agent_id,to:event.to_agent_id,stage,
      queued:(previous?.queued||0)+(stage==='queued'?1:0),consumed:(previous?.consumed||0)+(stage==='consumed'?1:0)});
  }
  return [...pairs.values()].slice(-12);
}
function selectMailPair(from,to) {
  ui.activityPair={from,to};ui.activityFilter='pair';setCockpitView('progress');renderActivity(getRun());$('activityTitle').focus({preventScroll:true});
}
function networkMailPath(from,to,index) {
  return networkLinkGeometry(from,to,index).path;
}
// The lines between two agents are not drawn all the time (a diagram of five people had seven dashed arrows across
// it, for good). A line shows while its message is new ("live"), while its agent is pointed at, and in the record
// view, where it is a ribbon: as wide as the messages are many, running from the sender's colour to the receiver's.
const NETWORK_MAIL_LIVE_MS=6000,NETWORK_REPLAY_STEP_MS=1100,NETWORK_REPLAY_LIMIT=40;
function paintMailLink(entry,positions) {
  const geometry=networkLinkGeometry(positions.get(entry.from),positions.get(entry.to),entry.index);
  entry.line.setAttribute('d',geometry.path);entry.track.setAttribute('d',geometry.path);
  if(entry.gradient)for(const [key,value] of [['x1',geometry.start.x],['y1',geometry.start.y],['x2',geometry.end.x],['y2',geometry.end.y]])entry.gradient.setAttribute(key,String(value));
  if(entry.chip)entry.chip.setAttribute('transform',`translate(${(geometry.start.x+3*geometry.control1.x+3*geometry.control2.x+geometry.end.x)/8} ${(geometry.start.y+3*geometry.control1.y+3*geometry.control2.y+geometry.end.y)/8})`);
}
function networkMailView(run=getRun()) {
  // While the team works, the lines are live. Looked at afterwards, the record is shown. The button overrides either.
  if(typeof ui.networkMailRecord==='boolean')return ui.networkMailRecord?'record':'live';
  return run&&!archivedRun(run)&&['running','working','queued','waiting'].includes(run.status)?'live':'record';
}
function paintNetworkMailView() {
  const map=$('teamMap'),view=networkMailView(),button=$('networkMailRecord'),replay=$('networkMailReplay');if(!map)return;
  map.dataset.mailView=view;
  if(view!=='record'&&ui.networkReplay)stopNetworkReplay();
  if(button){button.setAttribute('aria-pressed',String(view==='record'));button.title=view==='record'?'連絡の記録を表示中です。押すと、通信があったときだけ線を出す表示に戻します':'これまでの連絡を、太さと色の帯でまとめて表示します';}
  if(replay){replay.hidden=view!=='record'||!ui.networkMailLines.length;replay.textContent=ui.networkReplay?'■ 再生を止める':'▶ 連絡を再生';replay.setAttribute('aria-pressed',String(Boolean(ui.networkReplay)));}
  // No timer of its own: a line that was live goes out at the first repaint after its time (the page repaints with every poll).
  const now=Date.now(),hover=ui.networkHoverAgent||ui.networkFocusAgent||null;
  for(const [key,until] of ui.networkMailLive)if(until<=now)ui.networkMailLive.delete(key);
  for(const entry of ui.networkMailLines){
    const live=ui.networkMailLive.has(JSON.stringify([entry.from,entry.to])),related=Boolean(hover)&&(entry.from===hover||entry.to===hover),replaying=ui.networkReplay?.current===entry;
    for(const node of [entry.line,entry.track,entry.chip]){if(!node)continue;node.classList.toggle('is-live',live);node.classList.toggle('is-related',related);node.classList.toggle('is-replay',replaying);}
  }
  map.classList.toggle('is-replaying',Boolean(ui.networkReplay));map.classList.toggle('motion-off',ui.networkMotionEnabled===false);
}
function flashNetworkMail(event) {
  ui.networkMailLive.set(JSON.stringify([event.from_agent_id,event.to_agent_id]),Date.now()+NETWORK_MAIL_LIVE_MS);
}
function stopNetworkReplay() {
  if(!ui.networkReplay)return;
  clearTimeout(ui.networkReplay.timer);ui.networkReplay=null;
  const caption=$('networkMailCaption');if(caption){caption.textContent='';caption.hidden=true;}
  paintNetworkMailView();
}
function networkReplaySteps(run=getRun()) {
  // One step per message, in the order they were sent: who wrote to whom, and when. Never the text of a message.
  const seen=new Set(),steps=[];
  for(const event of retainedTeamEvents(run)){
    if(!['mail','mail_consumed'].includes(event.kind)||typeof event.from_agent_id!=='string'||typeof event.to_agent_id!=='string'||event.from_agent_id===event.to_agent_id)continue;
    const key=typeof event.mail_id==='string'&&event.mail_id?event.mail_id:`event:${event.id}`;if(seen.has(key))continue;seen.add(key);steps.push(event);
  }
  return steps.slice(-NETWORK_REPLAY_LIMIT);
}
function stepNetworkReplay() {
  const replay=ui.networkReplay;if(!replay)return;
  if(replay.index>=replay.steps.length){stopNetworkReplay();return;}
  const event=replay.steps[replay.index],name=id=>ui.state.agents.find(agent=>agent.id===id&&agent.run_id===ui.selectedRun)?.name||id;
  replay.current=ui.networkMailLines.find(entry=>entry.from===event.from_agent_id&&entry.to===event.to_agent_id)||null;
  const caption=$('networkMailCaption');
  if(caption){caption.hidden=false;caption.textContent=`${replay.index+1} / ${replay.steps.length} · ${typeof event.at==='number'?localTime(event.at)+' · ':''}${name(event.from_agent_id)} → ${name(event.to_agent_id)}`;}
  replay.index+=1;paintNetworkMailView();
  replay.timer=setTimeout(stepNetworkReplay,NETWORK_REPLAY_STEP_MS);
}
function toggleNetworkReplay() {
  if(ui.networkReplay){stopNetworkReplay();return;}
  const steps=networkReplaySteps();if(!steps.length)return;
  ui.networkReplay={steps,index:0,current:null,timer:null};stepNetworkReplay();
}
function networkNodeCenter(point) { return {x:point.x+NETWORK_NODE_RADIUS,y:point.y+NETWORK_NODE_RADIUS}; }
function networkLinkGeometry(from,to,index=0,parent=false) {
  const a=networkNodeCenter(from),b=networkNodeCenter(to),dx=b.x-a.x,dy=b.y-a.y,length=Math.hypot(dx,dy)||1;
  // Reciprocal directions bend to opposite sides; endpoints follow circle tangents.
  const bend=parent?0:Math.min(120,48+length*.14+(index%3)*8),nx=-dy/length,ny=dx/length;
  const control1={x:a.x+dx/3+nx*bend,y:a.y+dy/3+ny*bend},control2={x:a.x+dx*2/3+nx*bend,y:a.y+dy*2/3+ny*bend};
  const clip=(center,toward)=>{const vx=toward.x-center.x,vy=toward.y-center.y,scale=NETWORK_NODE_RADIUS/(Math.hypot(vx,vy)||1);return {x:center.x+vx*scale,y:center.y+vy*scale};};
  const start=clip(a,control1),end=clip(b,control2);
  return {start,end,control1,control2,path:`M ${start.x} ${start.y} C ${control1.x} ${control1.y}, ${control2.x} ${control2.y}, ${end.x} ${end.y}`};
}
function networkViewState(runId=ui.selectedRun) {
  const view=ui.networkViews.get(runId)||{positions:new Map(),camera:null,selectedAgent:null,pinnedAgent:null,mailSeen:new Set(),mailCursor:-1,mailReady:false};
  ui.networkViews.delete(runId);ui.networkViews.set(runId,view);
  // Only IDs, geometry and bounded event identities; never cache public text.
  while(ui.networkViews.size>64)ui.networkViews.delete(ui.networkViews.keys().next().value);
  return view;
}
function networkPreviewAgent() {
  if(!ui.networkPreviewReady||!ui.selectedRun||ui.cockpitView!=='network'||document.hidden||$('settingsDialog')?.open||$('taskDialog')?.open)return null;
  const id=networkViewState().pinnedAgent||ui.networkFocusAgent||ui.networkHoverAgent;
  return ui.state.agents.find(agent=>agent.id===id&&agent.run_id===ui.selectedRun)||null;
}
function cancelNetworkPreviewDismiss() { clearTimeout(ui.networkPreviewDismissTimer);ui.networkPreviewDismissTimer=null; }
function scheduleNetworkPreviewDismiss(relatedTarget=null) {
  cancelNetworkPreviewDismiss();
  if($('networkPreview')?.contains(relatedTarget)||relatedTarget?.closest?.('.network-node'))return;
  const runId=ui.selectedRun;
  ui.networkPreviewDismissTimer=setTimeout(()=>{
    ui.networkPreviewDismissTimer=null;
    if(runId!==ui.selectedRun||ui.networkPreviewHovered||$('networkPreview')?.contains(document.activeElement)||document.activeElement?.closest?.('.network-node'))return;
    ui.networkHoverAgent=null;ui.networkFocusAgent=null;renderNetworkPreview();
  },NETWORK_PREVIEW_DISMISS_MS);
}
function clearNetworkHover() { cancelNetworkPreviewDismiss();ui.networkPreviewHovered=false;ui.networkHoverAgent=null;ui.networkFocusAgent=null;renderNetworkPreview(); }
function clearNetworkPreview() {
  cancelNetworkPreviewDismiss();ui.networkPreviewHovered=false;ui.networkHoverAgent=null;ui.networkFocusAgent=null;
  for(const view of ui.networkViews.values())view.pinnedAgent=null;
  renderNetworkPreview();
}
function toggleNetworkPin(id) {
  cancelNetworkPreviewDismiss();
  if(!ui.state.agents.some(agent=>agent.id===id&&agent.run_id===ui.selectedRun))return;
  const view=networkViewState();view.pinnedAgent=view.pinnedAgent===id?null:id;
  if(!view.pinnedAgent){ui.networkHoverAgent=null;ui.networkFocusAgent=null;}
  renderNetworkPreview();
}
function closeNetworkPreview() {
  const id=networkPreviewAgent()?.id||(ui.selectedRun?networkViewState().pinnedAgent:null);
  if(ui.selectedRun)networkViewState().pinnedAgent=null;
  clearNetworkHover();
  if(id)ui.networkNodes.get(id)?.button.focus({preventScroll:true});
  // Restoring keyboard focus must not reopen the dismissed preview.
  ui.networkFocusAgent=null;renderNetworkPreview();
}
function renderNetworkPreview() {
  const panel=$('networkPreview');if(!panel)return;
  const agent=networkPreviewAgent(),pinned=ui.selectedRun?networkViewState().pinnedAgent:null;
  for(const [id,node] of ui.networkNodes){node.button.classList.toggle('pinned',id===pinned);node.button.setAttribute('aria-pressed',String(id===pinned));node.button.setAttribute('aria-expanded',String(id===agent?.id));}
  panel.hidden=!agent;
  paintNetworkMailView();   // the lines of the agent pointed at
  if($('networkPreviewMonitor'))$('networkPreviewMonitor').textContent=agentMonitorText(agent);
  if(!agent){for(const id of ['networkPreviewTitle','networkPreviewState','networkPreviewRole','networkPreviewAssignment','networkPreviewLatest','networkPreviewCounts','networkPreviewError','networkPreviewMode'])$(id).textContent='';$('networkPreviewError').hidden=true;return;}
  const activity=agent.activity||{},latest=activity.latest_log,count=value=>Number.isSafeInteger(value)&&value>=0?String(value):'未取得';
  $('networkPreviewTitle').textContent=workerDisplayName(agent);
  $('networkPreviewState').textContent=stateLabel(agent);
  if($('networkPreviewState').dataset)$('networkPreviewState').dataset.crewState=crewStateKey(agent);
  $('networkPreviewRole').textContent=`${independentReviewer(agent)||agentHierarchy(agent)?agentRoleLabel(agent):agent.parent_id?'作業者':'PM'}${agent.role?` · ${agent.role}`:''}${archivedAgent(agent)?' · 保存履歴':''}`;
  $('networkPreviewAssignment').textContent=agent.assignment||'担当内容は未記録';
  $('networkPreviewLatest').textContent=latest?`${localTime(latest.at)} · ${String(latest.text||'')}`:'最新ログは未取得';
  $('networkPreviewCounts').textContent=`未処理の入力 ${count(activity.pending_count)} · 結果 ${count(activity.result_count)} · 保存記録 ${count(activity.output_receipt_count)}`;
  $('networkPreviewError').textContent=agent.last_error||'';$('networkPreviewError').hidden=!agent.last_error;
  $('networkPreviewMode').textContent=pinned===agent.id?'詳細を固定中 · 解除は閉じる / Escape':'一時表示 · ノードをクリック / Enter で固定';
}
function networkMailStage(event) {
  if(event.kind==='mail'&&event.delivery_state==='queued')return 'queued';
  if(event.kind==='mail_consumed'&&event.delivery_state==='context_consumed')return 'consumed';
  return 'unknown';
}
function networkDeliveryLabel(stage) { return stage==='queued'?'送信キューに受理':stage==='consumed'?'会話へ取り込み済み':'配送状態は未記録'; }
function networkMotionAllowed(run=getRun()) {
  return Boolean(run&&run.id===ui.selectedRun&&!archivedRun(run)&&['running','working','queued','waiting'].includes(run.status)
    &&ui.networkMotionEnabled&&ui.networkConnected&&ui.networkPreviewReady&&!ui.networkReducedMotion&&!document.hidden&&ui.cockpitView==='network'&&ui.networkCanvas
    &&!$('settingsDialog')?.open&&!$('taskDialog')?.open);
}
function finishNetworkPulse(id) {
  const pulse=ui.networkPulses.get(id);if(!pulse)return;
  clearTimeout(pulse.timer);pulse.node.remove();ui.networkPulses.delete(id);
}
function stopNetworkMotion({rebase=true}={}) {
  for(const id of [...ui.networkPulses.keys()])finishNetworkPulse(id);
  for(const node of ui.networkNodes.values())node.button.classList.remove('is-live');
  if(rebase&&ui.selectedRun&&ui.networkViews.has(ui.selectedRun))ui.networkViews.get(ui.selectedRun).mailReady=false;
}
function paintNetworkMotionState() {
  const allowed=networkMotionAllowed();
  if(!allowed)stopNetworkMotion();
  for(const [id,node] of ui.networkNodes){const agent=ui.state.agents.find(item=>item.id===id&&item.run_id===ui.selectedRun);node.button.classList.toggle('is-live',allowed&&!archivedAgent(agent)&&['working','running'].includes(agent?.status));}
  const button=$('networkMotion');if(button){button.setAttribute('aria-pressed',String(ui.networkMotionEnabled));button.textContent=ui.networkMotionEnabled?'動きを停止':'動きを表示';button.title=ui.networkReducedMotion?'端末の「動きを減らす」設定により静止表示です':'新しく確認できた通信記録だけを短く表示します';}
}
function paintNetworkPulse(pulse) {
  const positions=ui.networkLayout?.positions,from=positions?.get(pulse.from),to=positions?.get(pulse.to);if(!from||!to)return;
  if(pulse.stage==='queued')pulse.motion.setAttribute('path',networkMailPath(from,to,pulse.index));
  else {const center=networkNodeCenter(to);pulse.node.setAttribute('cx',center.x);pulse.node.setAttribute('cy',center.y);}
}
function startNetworkMailPulse(event) {
  if(!networkMotionAllowed()||!ui.networkPulseLayer)return;
  const index=ui.networkMailLines.findIndex(link=>link.from===event.from_agent_id&&link.to===event.to_agent_id);if(index<0)return;
  while(ui.networkPulses.size>=NETWORK_PULSE_LIMIT)finishNetworkPulse(ui.networkPulses.keys().next().value);
  const stage=networkMailStage(event),id=++ui.networkPulseSequence;
  const node=svgElement('circle',{r:stage==='queued'?4:NETWORK_NODE_RADIUS+5,class:`network-mail-pulse ${stage}`,'aria-hidden':'true'});
  node.dataset.stage=stage;node.dataset.eventId=String(event.id);
  // New nodes join an already-running SVG timeline: start once explicitly,
  // never at implicit document time zero (whose end event can remove them).
  const motion=stage==='queued'?svgElement('animateMotion',{begin:'indefinite',dur:`${NETWORK_PULSE_MS}ms`,repeatCount:1,fill:'remove'}):svgElement('animate',{begin:'indefinite',attributeName:'r',values:`${NETWORK_NODE_RADIUS+3};${NETWORK_NODE_RADIUS+17}`,dur:`${NETWORK_PULSE_MS}ms`,repeatCount:1,fill:'remove'});
  const pulse={node,motion,stage,from:event.from_agent_id,to:event.to_agent_id,index,runId:ui.selectedRun,timer:null};
  paintNetworkPulse(pulse);node.appendChild(motion);ui.networkPulseLayer.appendChild(node);ui.networkPulses.set(id,pulse);
  motion.addEventListener('endEvent',()=>finishNetworkPulse(id),{once:true});
  pulse.timer=setTimeout(()=>finishNetworkPulse(id),NETWORK_PULSE_MS+100);
  motion.beginElement?.();
}
function observeNetworkMail(agents,events) {
  const run=getRun();if(!run||!ui.selectedRun)return;
  const view=networkViewState(),loaded=!ui.compactState||ui.loadedEventsRun===run.id;
  if(!loaded){view.mailReady=false;stopNetworkMotion();return;}
  const allowed=networkMotionAllowed(),previous=view.mailCursor,animate=allowed&&view.mailReady,ids=new Set(agents.map(agent=>agent.id)),fresh=[];
  for(const event of events){
    if(event.run_id!==run.id||!Number.isSafeInteger(event.id)||event.id<0)continue;
    view.mailCursor=Math.max(view.mailCursor,event.id);
    const stage=networkMailStage(event);
    if(event.run_id!==run.id||stage==='unknown'||typeof event.mail_id!=='string'||!event.mail_id||event.mail_id.length>256
      ||!ids.has(event.from_agent_id)||!ids.has(event.to_agent_id)||event.from_agent_id===event.to_agent_id)continue;
    const key=JSON.stringify([event.id,event.mail_id,stage]);
    if(view.mailPrimed&&event.id>previous&&!view.mailSeen.has(key))flashNetworkMail(event);   // new since the last look: its line shows for a while
    if(animate&&event.id>previous&&!view.mailSeen.has(key))fresh.push(event);
    view.mailSeen.delete(key);view.mailSeen.add(key);
    while(view.mailSeen.size>NETWORK_MAIL_SEEN_LIMIT)view.mailSeen.delete(view.mailSeen.values().next().value);
  }
  view.mailReady=allowed;view.mailPrimed=true;
  if(!allowed)stopNetworkMotion();
  else for(const event of fresh.slice(-NETWORK_PULSE_LIMIT))startNetworkMailPulse(event);
  paintNetworkMotionState();
}
function networkViewport() {
  const map=$('teamMap');return {width:map.clientWidth||840,height:map.clientHeight||390};
}
function pruneNetworkViews() {
  for(const [id,view] of ui.networkViews){
    if(!ui.state.runs.some(run=>run.id===id)){ui.networkViews.delete(id);continue;}
    const ids=new Set(ui.state.agents.filter(agent=>agent.run_id===id).map(agent=>agent.id));
    for(const agentId of view.positions.keys())if(!ids.has(agentId))view.positions.delete(agentId);
    if(view.selectedAgent&&!ids.has(view.selectedAgent))view.selectedAgent=null;
    if(view.pinnedAgent&&!ids.has(view.pinnedAgent))view.pinnedAgent=null;
  }
  const ids=new Set(ui.state.agents.filter(agent=>agent.run_id===ui.selectedRun).map(agent=>agent.id));
  if((ui.networkHoverAgent&&!ids.has(ui.networkHoverAgent))||(ui.networkFocusAgent&&!ids.has(ui.networkFocusAgent)))cancelNetworkPreviewDismiss();
  if(!ids.has(ui.networkHoverAgent))ui.networkHoverAgent=null;
  if(!ids.has(ui.networkFocusAgent))ui.networkFocusAgent=null;
  for(const [id,pulse] of ui.networkPulses)if(!ids.has(pulse.from)||!ids.has(pulse.to))finishNetworkPulse(id);
}
function networkBounds() {
  const points=[...(ui.networkLayout?.positions.values()||[])];
  if(!points.length)return {x:0,y:0,width:840,height:390};
  const x=Math.min(...points.map(p=>p.x))-24,y=Math.min(...points.map(p=>p.y))-32;
  return {x,y,width:Math.max(...points.map(p=>p.x+NETWORK_NODE_SIZE+32))-x,height:Math.max(...points.map(p=>p.y+NETWORK_NODE_SIZE+32))-y};
}
function paintNetworkCamera() {
  if(!ui.networkCanvas||!ui.selectedRun)return;
  const camera=networkViewState().camera;if(!camera)return;
  ui.networkCanvas.style.transform=`translate(${camera.x}px, ${camera.y}px) scale(${camera.scale})`;
  // Far zoom: show medallion, glyph and name only; role/state text is disclosed by the preview (hover/focus).
  $('teamMap').classList.toggle('is-compact',camera.scale<.66);
  $('networkZoomValue').textContent=`${Math.round(camera.scale*100)}%`;
  $('networkZoomOut').disabled=camera.scale<=.01;$('networkZoomIn').disabled=camera.scale>=2;
}
function fitNetwork() {
  if(!ui.networkLayout||!ui.selectedRun)return;
  const bounds=networkBounds(),viewport=networkViewport(),scale=Math.min(1,Math.max(.01,Math.min(viewport.width/bounds.width,viewport.height/bounds.height)));
  networkViewState().camera={scale,x:(viewport.width-bounds.width*scale)/2-bounds.x*scale,y:(viewport.height-bounds.height*scale)/2-bounds.y*scale};
  networkViewState().fitPending=!$('teamMap').clientWidth;  // not on the screen now: its size was a guess
  paintNetworkCamera();
}
function zoomNetwork(factor,anchor) {
  if(!Number.isFinite(factor)||factor<=0||!ui.networkCanvas)return;
  const view=networkViewState();if(!view.camera)fitNetwork();
  const camera=view.camera,viewport=networkViewport(),point=anchor||{x:viewport.width/2,y:viewport.height/2};
  const scale=Math.min(2,Math.max(.01,camera.scale*factor)),ratio=scale/camera.scale;
  view.camera={scale,x:point.x-(point.x-camera.x)*ratio,y:point.y-(point.y-camera.y)*ratio};paintNetworkCamera();
}
function panNetwork(dx,dy) {
  if(!ui.networkCanvas||!Number.isFinite(dx)||!Number.isFinite(dy))return;
  const view=networkViewState();if(!view.camera)fitNetwork();
  view.camera.x+=dx;view.camera.y+=dy;paintNetworkCamera();
}
function repaintNetworkGeometry() {
  const positions=ui.networkLayout?.positions;if(!positions)return;
  for(const [id,node] of ui.networkNodes){const point=positions.get(id);node.button.style.left=`${point.x}px`;node.button.style.top=`${point.y}px`;}
  for(const {line,id,parentId} of ui.networkParentLines)line.setAttribute('d',networkLinkGeometry(positions.get(parentId),positions.get(id),0,true).path);
  for(const entry of ui.networkMailLines)paintMailLink(entry,positions);
  for(const pulse of ui.networkPulses.values())paintNetworkPulse(pulse);
}
function moveNetworkNode(id,x,y) {
  const point=ui.networkLayout?.positions.get(id);if(!point||!Number.isFinite(x)||!Number.isFinite(y))return;
  // Local view coordinates only; no task, assignment, status or server mutation.
  point.x=Math.max(0,Math.min(10000,x));point.y=Math.max(32,Math.min(10000,y));
  networkViewState().positions.set(id,{...point});repaintNetworkGeometry();
}
function resetNetworkLayout() {
  if(!ui.networkCanvas)return;
  const agents=ui.state.agents.filter(agent=>agent.run_id===ui.selectedRun),layout=networkLayout(agents),view=networkViewState();
  view.positions=new Map([...layout.positions].map(([id,point])=>[id,{...point}]));ui.networkLayout.positions=view.positions;
  repaintNetworkGeometry();fitNetwork();
}
function startNetworkGesture(event,nodeId=null) {
  if(!ui.networkCanvas||event.isPrimary===false||(event.button!=null&&event.button!==0)||ui.networkGesture)return;
  if(!nodeId&&event.target?.closest?.('.network-node,.network-mail-line'))return;
  const camera=networkViewState().camera,point=nodeId?ui.networkLayout.positions.get(nodeId):camera;if(!point)return;
  ui.networkSuppressClick=null;
  clearNetworkHover();
  const capture=nodeId?ui.networkNodes.get(nodeId).button:$('teamMap');
  ui.networkGesture={runId:ui.selectedRun,pointerId:event.pointerId,nodeId,startX:event.clientX,startY:event.clientY,origin:{x:point.x,y:point.y},scale:camera.scale,moved:false,capture};
  capture.setPointerCapture?.(event.pointerId);event.stopPropagation?.();
}
function updateNetworkGesture(event) {
  const gesture=ui.networkGesture;if(!gesture||gesture.runId!==ui.selectedRun||gesture.pointerId!==event.pointerId)return;
  const dx=event.clientX-gesture.startX,dy=event.clientY-gesture.startY;
  if(!gesture.moved&&Math.hypot(dx,dy)<5)return;
  gesture.moved=true;event.preventDefault?.();
  if(gesture.nodeId)moveNetworkNode(gesture.nodeId,gesture.origin.x+dx/gesture.scale,gesture.origin.y+dy/gesture.scale);
  else {const camera=networkViewState().camera;camera.x=gesture.origin.x+dx;camera.y=gesture.origin.y+dy;paintNetworkCamera();}
  $('teamMap').classList.add('is-dragging');
}
function endNetworkGesture(event,cancel=false) {
  const gesture=ui.networkGesture;if(!gesture||gesture.pointerId!==event.pointerId)return;
  ui.networkGesture=null;$('teamMap').classList.remove('is-dragging');
  if(gesture.runId===ui.selectedRun&&gesture.moved){
    if(cancel){if(gesture.nodeId)moveNetworkNode(gesture.nodeId,gesture.origin.x,gesture.origin.y);else Object.assign(networkViewState().camera,gesture.origin);paintNetworkCamera();}
    ui.networkSuppressClick=gesture.nodeId;
  }
  if(gesture.capture.hasPointerCapture?.(event.pointerId))gesture.capture.releasePointerCapture(event.pointerId);
}
function networkNodeClick(event={},id) {
  if(event.detail!==0&&ui.networkSuppressClick===id){ui.networkSuppressClick=null;event.preventDefault?.();return;}
  ui.networkSuppressClick=null;toggleNetworkPin(id);
}
function networkNodeKey(event,id) {
  if(event.key==='Escape'){event.preventDefault();event.stopPropagation?.();closeNetworkPreview();return;}
  if(event.key==='F2'&&networkPreviewAgent()?.id===id){event.preventDefault();event.stopPropagation?.();cancelNetworkPreviewDismiss();$('networkPreviewOpen').focus({preventScroll:true});return;}
  if(!event.altKey||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;
  event.preventDefault();event.stopPropagation?.();const point=ui.networkLayout.positions.get(id),step=event.shiftKey?40:10;
  moveNetworkNode(id,point.x+(event.key==='ArrowRight'?step:event.key==='ArrowLeft'?-step:0),point.y+(event.key==='ArrowDown'?step:event.key==='ArrowUp'?-step:0));
}
function networkKey(event) {
  if(event.key==='Escape'){event.preventDefault();closeNetworkPreview();return;}
  if(event.target!==$('teamMap'))return;
  if(['+','=','-','Home','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))event.preventDefault();
  if(['+','='].includes(event.key))zoomNetwork(1.2);else if(event.key==='-')zoomNetwork(1/1.2);else if(event.key==='Home')fitNetwork();
  else if(event.key.startsWith('Arrow'))panNetwork(event.key==='ArrowRight'?-40:event.key==='ArrowLeft'?40:0,event.key==='ArrowDown'?-40:event.key==='ArrowUp'?40:0);
}
function initializeNetworkControls() {
  const map=$('teamMap');
  map.addEventListener('pointerdown',event=>startNetworkGesture(event));map.addEventListener('pointermove',updateNetworkGesture);
  map.addEventListener('pointerup',event=>endNetworkGesture(event));map.addEventListener('pointercancel',event=>endNetworkGesture(event,true));
  map.addEventListener('lostpointercapture',event=>endNetworkGesture(event,true));map.addEventListener('keydown',networkKey);
  map.addEventListener('wheel',event=>{if(!ui.networkCanvas)return;event.preventDefault();if(event.ctrlKey||event.metaKey){const rect=map.getBoundingClientRect();zoomNetwork(Math.exp(-Math.max(-100,Math.min(100,event.deltaY))*.005),{x:event.clientX-rect.left,y:event.clientY-rect.top});}else panNetwork(-event.deltaX,-event.deltaY);},{passive:false});
  $('networkZoomIn').addEventListener('click',()=>zoomNetwork(1.2));$('networkZoomOut').addEventListener('click',()=>zoomNetwork(1/1.2));
  $('networkFit').addEventListener('click',fitNetwork);$('networkReset').addEventListener('click',resetNetworkLayout);
  $('networkPreviewClose').addEventListener('click',closeNetworkPreview);
  $('networkPreviewOpen').addEventListener('click',()=>{const agent=networkPreviewAgent();if(agent)selectAgent(agent.id);});
  $('networkPreview').addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();closeNetworkPreview();}});
  $('networkPreview').addEventListener('pointerenter',()=>{ui.networkPreviewHovered=true;cancelNetworkPreviewDismiss();});
  $('networkPreview').addEventListener('pointerleave',event=>{ui.networkPreviewHovered=false;scheduleNetworkPreviewDismiss(event.relatedTarget);});
  $('networkPreview').addEventListener('focusin',cancelNetworkPreviewDismiss);
  $('networkPreview').addEventListener('focusout',event=>scheduleNetworkPreviewDismiss(event.relatedTarget));
  $('networkMotion').addEventListener('click',()=>{ui.networkMotionEnabled=!ui.networkMotionEnabled;stopNetworkMotion();paintNetworkMotionState();paintNetworkMailView();});
  $('networkMailRecord')?.addEventListener('click',()=>{ui.networkMailRecord=networkMailView()!=='record';paintNetworkMailView();});
  $('networkMailReplay')?.addEventListener('click',toggleNetworkReplay);
  const preference=window.matchMedia?.('(prefers-reduced-motion: reduce)');
  const updateMotionPreference=()=>{ui.networkReducedMotion=preference?.matches===true;stopNetworkMotion();paintNetworkMotionState();};
  updateMotionPreference();preference?.addEventListener?.('change',updateMotionPreference);
  document.addEventListener('visibilitychange',()=>{clearNetworkHover();stopNetworkMotion();paintNetworkMotionState();});
}
function renderTeamMap(agents) {
  pruneNetworkViews();
  const map=$('teamMap'),layoutKey=JSON.stringify([ui.selectedRun,faceStyle(ui.selectedRun||''),agents.map(agent=>[agent.id,agent.parent_id,agent.kind])]);
  $('teamMapMeta').textContent=`${agents.length} 人`;
  const counts=[['作業中',agents.filter(a=>!archivedAgent(a)&&['working','running'].includes(a.status)).length],['待機',agents.filter(a=>!archivedAgent(a)&&['queued','waiting','idle'].includes(a.status)&&!needsHuman(a)).length],['要回答',agents.filter(needsHuman).length]];
  $('networkCounts').textContent=archivedRun(getRun())?'保存時点の担当と通信 · 現在は実行していません':counts.map(([label,count])=>`${label} ${count}`).join('  /  ');
  if(layoutKey!==ui.networkLayoutKey) {
    stopNetworkMotion();ui.networkLayoutKey=layoutKey;ui.networkMailKey='';ui.networkNodes=new Map();ui.networkGesture=null;ui.networkParentLines=[];ui.networkMailLines=[];map.classList.remove('is-dragging');map.replaceChildren();
    if(!agents.length){map.appendChild(element('p','network-empty','チームを開始すると、担当と連絡がここに並びます。'));ui.networkSvg=null;ui.networkCanvas=null;ui.networkPulseLayer=null;renderNetworkPreview();return;}
    const layout=networkLayout(agents),canvas=element('div','network-canvas');ui.networkLayout=layout;
    const view=networkViewState();for(const id of view.positions.keys())if(!layout.positions.has(id))view.positions.delete(id);
    for(const [id,point] of layout.positions)if(view.positions.has(id))layout.positions.set(id,{...view.positions.get(id)});else view.positions.set(id,{...point});
    if(view.selectedAgent&&!layout.positions.has(view.selectedAgent))view.selectedAgent=null;
    ui.networkCanvas=canvas;
    canvas.style.width=`${layout.width}px`;canvas.style.height=`${layout.height}px`;
    const svg=svgElement('svg',{viewBox:`0 0 ${layout.width} ${layout.height}`,width:layout.width,height:layout.height,role:'group','aria-label':'親子関係とメールの方向',class:'network-lines'});
    const defs=svgElement('defs'),marker=svgElement('marker',{id:'mailArrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto-start-reverse'});
    marker.appendChild(svgElement('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:'currentColor'}));defs.appendChild(marker);svg.appendChild(defs);
    for(const agent of agents) {
      const here=layout.positions.get(agent.id),parent=layout.positions.get(agent.parent_id);
      if(parent){const line=svgElement('path',{d:networkLinkGeometry(parent,here,0,true).path,class:'network-parent-line','aria-hidden':'true'});svg.appendChild(line);ui.networkParentLines.push({line,id:agent.id,parentId:agent.parent_id});}
    }
    ui.networkMailFlows=svgElement('defs');svg.appendChild(ui.networkMailFlows);ui.networkSvg=svgElement('g',{class:'network-mail-lines'});svg.appendChild(ui.networkSvg);ui.networkMailChips=svgElement('g',{class:'network-mail-counts','aria-hidden':'true'});svg.appendChild(ui.networkMailChips);ui.networkPulseLayer=svgElement('g',{class:'network-mail-pulses','aria-hidden':'true'});svg.appendChild(ui.networkPulseLayer);canvas.appendChild(svg);
    for(const agent of agents) {
      const place=layout.positions.get(agent.id),button=element('button','network-node');button.type='button';button.dataset.agentId=agent.id;button.dataset.networkRole=independentReviewer(agent)?'reviewer':agent.parent_id?'worker':'pm';button.dataset.focusKey=`map:${agent.id}`;
      button.style.left=`${place.x}px`;button.style.top=`${place.y}px`;
      const glyph=element('span','network-glyph'),inner=element('span','network-orb-inner'),monogram=element('span','network-monogram'),role=element('span','network-role',agentRoleTag(agent)),name=element('strong','network-name'),state=element('span','network-state');
      glyph.setAttribute('aria-hidden','true');const face=agentFaceSvg(agent);face.classList.add('network-face');inner.append(face,monogram,role);button.append(glyph,inner,name,state);button.addEventListener('click',event=>networkNodeClick(event,agent.id));button.addEventListener('pointerdown',event=>startNetworkGesture(event,agent.id));button.addEventListener('keydown',event=>networkNodeKey(event,agent.id));
      button.addEventListener('pointerenter',()=>{cancelNetworkPreviewDismiss();if(!ui.networkGesture){ui.networkHoverAgent=agent.id;renderNetworkPreview();}});
      button.addEventListener('pointerleave',event=>scheduleNetworkPreviewDismiss(event.relatedTarget));
      button.addEventListener('focus',()=>{cancelNetworkPreviewDismiss();ui.networkFocusAgent=agent.id;renderNetworkPreview();});
      button.addEventListener('blur',event=>scheduleNetworkPreviewDismiss(event.relatedTarget));
      button.setAttribute('aria-controls','networkPreview');button.setAttribute('aria-describedby','networkInteractionHelp');canvas.appendChild(button);
      ui.networkNodes.set(agent.id,{button,name,state,monogram,role,glyph});
    }
    map.appendChild(canvas);
    if(!view.camera)fitNetwork();else paintNetworkCamera();
  }
  let workerOrdinal=0;
  for(const agent of agents) {
    const monogram=independentReviewer(agent)?'R':agent.parent_id?`W${++workerOrdinal}`:'PM';
    const node=ui.networkNodes.get(agent.id);if(!node)continue;
    const displayed=displayStatus(agent),status=Object.hasOwn(STATUS_LABELS,displayed)?displayed:'unknown',hierarchy=agentHierarchy(agent);
    node.button.className=`network-node ${status}${needsHuman(agent)?' human-input':''}${agent.id===ui.selectedAgent?' selected':''}`;
    node.button.setAttribute('aria-label',`${workerDisplayName(agent)} · ${stateLabel(agent)}${independentReviewer(agent)?' · 独立レビュワー':hierarchy?` · ${agentRoleLabel(agent)} · 深さ ${hierarchy.depth}`:''} · クリックまたは Enter で詳細を固定`);
    node.name.textContent=workerDisplayName(agent);node.state.textContent=stateLabel(agent);
    const crew=crewStateKey(agent);node.button.dataset.crewState=crew;if(node.glyph)node.glyph.textContent=CREW_STATES[crew].glyph;
    node.monogram.textContent=monogram;
    node.role.textContent=agentRoleTag(agent);
    node.button.title=agentHierarchyLabel(agent);
  }
  const links=currentMailLinks(agents,retainedTeamEvents(getRun())),mailKey=JSON.stringify(links);
  if(ui.networkSvg&&mailKey!==ui.networkMailKey) {
    ui.networkMailKey=mailKey;ui.networkMailLines=[];ui.networkSvg.replaceChildren();
    if(ui.networkReplay)stopNetworkReplay();   // the lines it points at are drawn anew
    const flows=ui.networkMailFlows,chips=ui.networkMailChips;flows?.replaceChildren();chips?.replaceChildren();
    links.forEach((link,index)=>{const from=ui.networkLayout.positions.get(link.from),to=ui.networkLayout.positions.get(link.to);
      const path=networkMailPath(from,to,index),count=Math.max(1,link.queued||0,link.consumed||0);
      // One continuous screen-space hit target; visual dashes are decorative.
      const line=svgElement('path',{d:path,class:`network-mail-line ${link.stage}`,role:'button',tabindex:0,'aria-label':`${agents.find(a=>a.id===link.from)?.name||link.from} → ${agents.find(a=>a.id===link.to)?.name||link.to} · ${networkDeliveryLabel(link.stage)} · 理解や完了の確認ではありません · 通信を見る`});
      const track=svgElement('path',{d:path,class:`network-mail-track ${link.stage}`,'marker-end':'url(#mailArrow)','aria-hidden':'true'});
      line.dataset.deliveryStage=link.stage;
      line.dataset.focusKey=`mail-line:${JSON.stringify([link.from,link.to])}`;line.addEventListener('click',()=>selectMailPair(link.from,link.to));
      line.addEventListener('keydown',event=>{if(['Enter',' '].includes(event.key)){event.preventDefault();selectMailPair(link.from,link.to);}});ui.networkSvg.appendChild(line);ui.networkSvg.appendChild(track);
      // For the record view: the sender's colour runs into the receiver's, the width says how many messages, the chip the number.
      const gradient=svgElement('linearGradient',{id:`mailFlow${index}`,gradientUnits:'userSpaceOnUse'});
      gradient.append(svgElement('stop',{offset:'0','stop-color':'#f6cf86'}),svgElement('stop',{offset:'1','stop-color':'#5fd6ec'}));flows?.appendChild(gradient);
      // Through the style object, not a style attribute: the page's content security policy refuses inline style attributes.
      track.dataset.mailWeight=String(Math.min(6,count));track.style?.setProperty?.('--mail-weight',track.dataset.mailWeight);track.style?.setProperty?.('--mail-stroke',`url(#mailFlow${index})`);
      const chip=svgElement('g',{class:'network-mail-count'+(count>1?'':' single'),'aria-hidden':'true'}),label=svgElement('text',{'text-anchor':'middle',dy:'3.6'});
      label.textContent=String(count);chip.append(svgElement('circle',{r:9}),label);chips?.appendChild(chip);
      const entry={line,track,gradient,chip,from:link.from,to:link.to,index,count};ui.networkMailLines.push(entry);paintMailLink(entry,ui.networkLayout.positions);
    });
  }
  $('networkMailMeta').textContent=`最新100イベント内 · 通信 ${links.length} 方向（最大12） · キュー受理と会話取込を区別（理解・完了ではありません）`;
  renderNetworkPreview();observeNetworkMail(agents,retainedTeamEvents(getRun()));paintNetworkMailView();
}
function renderAgentTabs(agents) {
  const signature=JSON.stringify([ui.selectedAgent,agents.map(agent=>[agent.id,agent.name,agent.role,agent.parent_id,agent.kind])]);if(signature===ui.tabsSignature)return;ui.tabsSignature=signature;
  const tabs=$('agentTabs');tabs.replaceChildren();
  agents.forEach(agent=>{const button=element('button','agent-tab'+(agent.id===ui.selectedAgent?' active':''),`${independentReviewer(agent)?'◇':!agent.parent_id?'◉':'○'} ${workerDisplayName(agent)}`);button.type='button';button.dataset.focusKey=`tab:${agent.id}`;button.setAttribute('aria-pressed',String(agent.id===ui.selectedAgent));button.addEventListener('click',()=>selectAgent(agent.id));tabs.appendChild(button);});
}
function saveAgentDraft(event) {
  if(!ui.selectedAgent)return;
  const value=$('messageInput').value,previous=ui.drafts.get(ui.selectedAgent),hadInput=typeof previous==='string'&&previous.length>0;
  if(!value.length)ui.draftQuestions.delete(ui.selectedAgent);
  else if(!ui.draftQuestions.has(ui.selectedAgent))ui.draftQuestions.set(ui.selectedAgent,ui.composerQuestion);
  if(event?.type==='input'||previous!==value){
    ui.draftRevisions.set(ui.selectedAgent,(ui.draftRevisions.get(ui.selectedAgent)||0)+1);
    ui.unconfirmed.delete(ui.selectedAgent);
  }
  ui.drafts.set(ui.selectedAgent,value);
  if(event?.type==='input'&&hadInput!==(value.length>0))renderMessageInputPresence();
  if(event?.type==='input')renderConversation(getAgent());
}
function rememberConversationView() {
  if(!ui.logContext)return;
  const container=$('conversationLog');
  ui.conversationViews.set(ui.logContext,{scroll:container.scrollTop,atBottom:container.scrollHeight-container.scrollTop-container.clientHeight<70,expanded:new Set([...container.querySelectorAll('details[open]')].map(node=>node.dataset.logId))});
}
function changeSelection(runId,id) {
  if(ui.selectedRun===runId&&ui.selectedAgent===id)return false;
  if(ui.selectedRun)networkViewState().selectedAgent=ui.selectedAgent;
  if(ui.selectedRun!==runId&&ui.activityFilter==='pair'){ui.activityFilter='all';ui.activityPair=null;}
  if(ui.selectedRun!==runId){clearNetworkHover();stopNetworkMotion();saveWorkBoardDraft();rememberWorkBoardView();}
  saveAgentDraft();rememberConversationView();ui.selectedRun=runId;ui.selectedAgent=id;
  ui.composerQuestion=questionReplyTarget(getAgent());
  if(runId)networkViewState(runId).selectedAgent=id;
  // An epoch, rather than an ID comparison, also rejects an old A response after A → B → A.
  ui.selectionGeneration++;ui.loadedDetail=null;ui.detailError=false;ui.logContext='';ui.logSignature='';ui.outputRequest++;
  if(ui.polling)ui.pollAgain=true;
  $('messageInput').value=ui.drafts.get(id)||'';inlineStatus($('messageStatus'),'');inlineStatus($('resultActionStatus'),'');
  return true;
}
function selectAgent(id) { if(!ui.state.agents.some(agent=>agent.id===id&&agent.run_id===ui.selectedRun))return;ui.navigationGeneration++;const changed=changeSelection(ui.selectedRun,id);revealInspector();renderRun();if(changed)void pollState(); }
function selectRun(id) { if(!ui.state.runs.some(run=>run.id===id))return;ui.navigationGeneration++;const agents=ui.state.agents.filter(agent=>agent.run_id===id),saved=networkViewState(id).selectedAgent,changed=changeSelection(id,agents.find(agent=>agent.id===saved)?.id||agents.find(rootPMAgent)?.id||agents[0]?.id||null);inlineStatus($('messageStatus'),'');showView('work');setBriefOpen(false);renderState();if(changed)void pollState(); }

function renderRunList() {
  const counts=new Map();for(const {run} of questionEntries())counts.set(run.id,(counts.get(run.id)||0)+1);
  const inputs=new Map();for(const {run} of messageInputEntries())inputs.set(run.id,(inputs.get(run.id)||0)+1);
  const approvals=new Map();for(const {run} of approvalEntries())approvals.set(run.id,(approvals.get(run.id)||0)+1);
  const signature=JSON.stringify([ui.selectedRun,ui.state.runs.map(run=>[run.id,run.task,run.status,run.status_reason,run.archived,run.read_only,run.created_at,counts.get(run.id)||0,inputs.get(run.id)||0,approvals.get(run.id)||0])]);if(signature===ui.runsSignature)return;ui.runsSignature=signature;
  const live=ui.state.runs.filter(run=>!archivedRun(run)).length,archived=ui.state.runs.length-live;
  $('runCount').textContent=`${live} / 20${archived?` · 保存 ${archived}`:''}`;$('runCount').setAttribute('aria-label',`この起動中の作業 ${live}件・上限20件、保存履歴 ${archived}件`);$('runList').replaceChildren();
  if(!ui.state.runs.length){$('runList').appendChild(element('p','sidebar-empty','ここにチームの作業が並びます'));return;}
  [...ui.state.runs].reverse().forEach(run=>{const button=element('button','run-link'+(run.id===ui.selectedRun?' selected':'')+(archivedRun(run)?' archived':''));button.type='button';button.dataset.focusKey=`run:${run.id}`;button.append(element('span','run-link-title',String(run.task||'作業').split('\n')[0]),element('span','run-link-meta',`${stateLabel(run)} · ${localTime(run.created_at)} · ${shortRunId(run)}${counts.get(run.id)?` · 質問 ${counts.get(run.id)}件`:''}${approvals.get(run.id)?` · 承認待ち ${approvals.get(run.id)}件`:''}${inputs.get(run.id)?` · 入力 ${inputs.get(run.id)}人`:''}`));button.addEventListener('click',()=>selectRun(run.id));$('runList').appendChild(button);});
}
const REASON_LABELS = {approval:'承認待ち',peer_message:'チーム連絡待ち',human_input:'回答待ち',teammates:'作業者待ち',teammate_error:'作業者エラー',delegation_incomplete:'委任手順が未完了',dependency_wait:'前工程の承認待ち',dependency_stale:'前工程変更・PM再依頼待ち',unit_stale:'単位内の成果が失効・親の再依頼待ち',collaboration_limit:'連携上限',needs_attention:'要確認',error:'エラー',review_unaddressed:'未完了（レビューの指摘が未対応）',provider_quota:'停止（API のクレジット・利用枠切れ）',provider_auth:'停止（API キーが無効）',provider_model:'停止（モデル・接続先が見つからない）',provider_permission:'停止（API の権限がない）'};
// A model connection that refuses every call until the human mends it: the agent's own label says which kind.
const PROVIDER_STOP_REASONS=['provider_quota','provider_auth','provider_model','provider_permission'];
// A saved work that ended with the reviewer's findings left as they were, and with every requested file there.
function reviewLeftOpen(item) { return item?.status==='incomplete'&&item?.deliverables?.unaddressed===true&&!(Array.isArray(item?.output_check?.missing)&&item.output_check.missing.length); }
function stateLabel(item) { const human=item?.stop_reason==='human_stop'?'人が停止':'';return archivedRun(item)||archivedAgent(item)?`保存履歴 · ${human||(reviewLeftOpen(item)?REASON_LABELS.review_unaddressed:statusLabel(displayStatus(item)))}`:human||(item?.status==='error'&&item?.stop_reason==='provider_output_limit'?'モデル出力上限':item?.status==='error'&&PROVIDER_STOP_REASONS.includes(item?.stop_reason)?REASON_LABELS[item.stop_reason]:item?.status_reason==='dependency_stale'&&agentHierarchy(item)?.depth>=2?'前工程変更・直属親の再依頼待ち':REASON_LABELS[item?.status_reason]||statusLabel(item?.status)); }
function badge(status,reason,agent=null) { return element('span','status-badge '+(Object.hasOwn(STATUS_LABELS,status)?status:''),agent?stateLabel(agent):REASON_LABELS[reason]||statusLabel(status)); }
// Crew state vocabulary: icon + label + motion, never color alone. The label stays stateLabel().
const CREW_STATES={working:{glyph:'▶',label:'作業中'},human:{glyph:'⏎',label:'回答待ち'},queued:{glyph:'⋯',label:'順番待ち'},waiting:{glyph:'Ⅱ',label:'待機'},
  done:{glyph:'✓',label:'完了'},error:{glyph:'!',label:'エラー'},stopped:{glyph:'■',label:'停止・中断'},archived:{glyph:'◇',label:'保存履歴'}};
const CREW_STATE_ORDER=['human','error','working','queued','waiting','done','stopped','archived'];
function crewStateKey(agent) {
  if(!agent)return 'waiting';
  if(archivedAgent(agent))return 'archived';
  const status=displayStatus(agent);
  if(needsHuman(agent)||['waiting_human','needs_input'].includes(status))return 'human';
  if(['working','running'].includes(status))return 'working';
  if(status==='queued')return 'queued';
  if(['done','completed'].includes(status))return 'done';
  if(['error','failed'].includes(status))return 'error';
  if(['stopping','stopped','interrupted'].includes(status))return 'stopped';
  return 'waiting';
}
function crewDepth(agent,agents) {
  const ids=new Map(agents.map(item=>[item.id,item]));let depth=0,current=agent;const seen=new Set();
  while(current?.parent_id&&ids.has(current.parent_id)&&!seen.has(current.id)&&depth<4){seen.add(current.id);current=ids.get(current.parent_id);depth++;}
  return depth;
}
function crewOrder(agents) {
  // Parent → child reading order (stable; cycles and orphans keep their original position).
  const ids=new Set(agents.map(agent=>agent.id)),placed=new Set(),order=[];
  const visit=agent=>{if(placed.has(agent.id))return;placed.add(agent.id);order.push(agent);for(const child of agents)if(child.parent_id===agent.id)visit(child);};
  for(const agent of agents)if(!agent.parent_id||!ids.has(agent.parent_id))visit(agent);
  for(const agent of agents)visit(agent);
  return order;
}
function crewTokens(agent) {
  const memory=agent?.context_memory,tokens=memory?.estimated_input_tokens,parts=[];
  if(Number.isSafeInteger(tokens)&&tokens>0)parts.push(`文脈 約${tokens>=1000?`${Math.round(tokens/1000)}k`:tokens}`);
  if(Number.isSafeInteger(agent?.turns))parts.push(`応答 ${agent.turns} 回`);
  const results=agent?.activity?.result_count;if(Number.isSafeInteger(results)&&results>0)parts.push(`報告 ${results}`);
  return parts.join(' · ');
}
function renderCrewSummary(agents) {
  const panel=$('crewSummary');if(!panel)return;
  const counts=new Map(CREW_STATE_ORDER.map(key=>[key,0]));for(const agent of agents)counts.set(crewStateKey(agent),counts.get(crewStateKey(agent))+1);
  const signature=JSON.stringify([ui.needsOnly,agents.length,[...counts]]);if(signature===ui.crewSummarySignature)return;ui.crewSummarySignature=signature;
  panel.hidden=Boolean(ui.needsOnly)||!agents.length;panel.replaceChildren();if(panel.hidden)return;
  const bar=element('span','crew-meter'),chips=element('span','crew-chips'),finished=counts.get('done');
  for(const key of CREW_STATE_ORDER){
    const count=counts.get(key);if(!count)continue;
    const segment=element('span','crew-meter-segment');segment.dataset.crewState=key;segment.style.flexGrow=String(count);bar.appendChild(segment);
    const chip=element('span','crew-chip');chip.dataset.crewState=key;
    chip.append(element('span','crew-glyph',CREW_STATES[key].glyph),element('span','crew-chip-label',CREW_STATES[key].label),element('strong','crew-chip-count',count));chips.appendChild(chip);
  }
  bar.setAttribute('aria-hidden','true');
  const total=element('span','crew-total',`完了 ${finished} / ${agents.length}`);
  panel.setAttribute('aria-label',`担当の状態: ${CREW_STATE_ORDER.filter(key=>counts.get(key)).map(key=>`${CREW_STATES[key].label} ${counts.get(key)}人`).join('、')}`);
  panel.append(total,bar,chips);
}
function renderAgents(agents) {
  const signature=JSON.stringify([faceStyle(ui.selectedRun||''),ui.selectedAgent,ui.needsOnly,$('agentSearch').value,agents.map(agent=>[agent.id,agent.parent_id,agent.name,agent.profile_id,agent.configured_profile,agent.status,agent.status_reason,agent.stop_reason,agent.archived,agent.read_only,agent.read_only_worker,agent.assignment,agent.question,agent.last_error,workerDependencyLabel(agent),agentHierarchyLabel(agent),hasMessageInput(agent)])]);if(signature===ui.rosterSignature)return;ui.rosterSignature=signature;
  $('agentCount').textContent=String(agents.length);$('agentCards').replaceChildren();$('rosterEmpty').hidden=filteredAgents(agents).length>0;$('rosterEmpty').textContent=agents.length?'条件に一致するエージェントはいません。':'チームを開始すると、ここに担当者が並びます。';
  crewOrder(filteredAgents(agents)).forEach((agent,index)=>{
    const card=element('button','agent-card'+(agent.id===ui.selectedAgent?' selected':''));card.type='button';card.dataset.agentId=agent.id;card.dataset.focusKey=`agent:${agent.id}`;card.setAttribute('aria-pressed',String(agent.id===ui.selectedAgent));
    const crew=crewStateKey(agent),depth=crewDepth(agent,agents);card.dataset.crewState=crew;card.dataset.depth=String(Math.min(depth,3));
    const top=element('div','agent-card-top'),stateLine=element('span','agent-state-line'),inputBadge=messageInputBadge(agent);
    const glyph=element('span','crew-glyph',CREW_STATES[crew].glyph);glyph.setAttribute('aria-hidden','true');
    stateLine.append(archivedAgent(agent)?element('span','status-badge archived',stateLabel(agent)):badge(agent.status,agent.status_reason,agent));if(inputBadge)stateLine.append(inputBadge);
    const avatar=element('span','agent-avatar has-face');avatar.append(agentFaceSvg(agent),element('span','agent-avatar-ring'),glyph,element('span','agent-avatar-mark',independentReviewer(agent)?'R':!agent.parent_id?'PM':`W${agents.filter(item=>item.parent_id).findIndex(item=>item.id===agent.id)+1}`));avatar.setAttribute('aria-hidden','true');
    top.append(avatar,stateLine);
    const profile=configuredProfile(agent),model=element('span','agent-model',profile?profileLabel(profile):'開始時の設定情報なし');
    model.title=configuredProfileLabel(agent)+'（応答モデル未確認）';
    const chips=element('span','agent-chips'),role=element('span','agent-role-chip',agentRoleTag(agent));
    chips.append(role,model);if(agent.read_only_worker===true&&!archivedAgent(agent))chips.append(readOnlyChip());
    const focus=needsHuman(agent)&&agent.question?agent.question:crew==='error'&&agent.last_error?agent.last_error:'';
    const task=element('span','agent-task',agent.assignment||agent.question||agent.last_error||(independentReviewer(agent)?'独立した成果レビューを担当':!agent.parent_id?'チームの作業を管理':'割り当てられた作業を担当'));
    card.append(top,element('span','agent-name',workerDisplayName(agent)),chips,task);
    if(focus&&focus!==agent.assignment&&agent.assignment){const alert=element('span','agent-alert');alert.dataset.crewState=crew;alert.textContent=focus;card.appendChild(alert);}
    const telemetry=crewTokens(agent);if(telemetry)card.appendChild(element('span','agent-telemetry',telemetry));
    const dependency=workerDependencyLabel(agent);if(dependency){const node=element('span','agent-dependencies',dependency);node.title=dependency;card.appendChild(node);}
    const hierarchy=agentHierarchyLabel(agent);if(hierarchy){const node=element('span','agent-hierarchy',hierarchy);node.title=hierarchy;card.appendChild(node);}
    card.addEventListener('click',()=>selectAgent(agent.id));$('agentCards').appendChild(card);
  });
}
function outputRecords(agent) {
  const reports=Array.isArray(agent?.results)?agent.results:[],receipts=Array.isArray(agent?.output_receipts)?agent.output_receipts:[];
  return [...reports.slice().reverse().map(record=>({key:`result:${record.id}`,kind:'result',record})),...receipts.slice().reverse().map(record=>({key:`receipt:${record.id}`,kind:'receipt',record}))];
}
const READ_ONLY_HELP='読み取りだけを許可された担当です。ファイルの書き込み・コード実行・ブラウザー操作はできません。';
function readOnlyChip() { const chip=element('span','readonly-chip','読み取り専用');chip.title=READ_ONLY_HELP;return chip; }
function receiptToolLabel(receipt) { return receipt?.tool==='human_restore'?'人が元に戻した':String(receipt?.tool??''); }
function agentDetailLoaded(agent) {
  return Boolean(agent)&&(!ui.compactState||(ui.loadedDetail?.generation===ui.selectionGeneration&&ui.loadedDetail.run===ui.selectedRun&&ui.loadedDetail.agent===agent.id));
}
function outputOwner() { return JSON.stringify([ui.selectedRun,ui.selectedAgent]); }
function selectedOutput() { const agent=getAgent();return agentDetailLoaded(agent)?outputRecords(agent).find(item=>item.key===ui.outputSelections.get(outputOwner()))||null:null; }
function historicalResult(agent,result) {
  return result.revision!==agent.result_revision||result.turn!==agent.turns||['queued','working','running','waiting','waiting_human','needs_input','stopping'].includes(agent.status);
}
function resultSource(result) { return result.source==='finish_work'?'完了報告':'最終応答'; }
function resultSourceTag(result) { return result.source==='finish_work'?'finish_work':'assistant_response'; }
function resultPosition(agent,result) { return historicalResult(agent,result)?'過去の報告':'このターンの報告'; }
function outputTimestamp(value) {
  const date=new Date(typeof value==='number'?(value<1e12?value*1000:value):value);
  return value===undefined||value===null||Number.isNaN(date.getTime())?'時刻なし':date.toISOString();
}
function receiptText(receipt) {
  return [`パス: ${receipt.path??''}`,`保存操作: ${receipt.operation==='updated'?'更新':'新規作成'}`,`ツール: ${receiptToolLabel(receipt)}`,`保存時のサイズ: ${receipt.bytes??'不明'} bytes`,`保存時の SHA-256: ${receipt.sha256??'不明'}`].join('\n');
}
function exportOutputText(agent,item) {
  const record=item.record,heading=item.kind==='result'?'モデルの報告':'ファイル保存記録',profile=configuredProfile(agent);
  const meta=[heading,`作業 ID: ${agent.run_id??'不明'}`,`担当: ${JSON.stringify(agent.name||agent.id||'不明')}`,
    `エージェント ID: ${agent.id??'不明'}`,`プロファイル ID: ${agent.profile_id??'不明'}`];
  if(profile)meta.push(`開始時の表示名: ${JSON.stringify(profile.label)}`,`開始時の接続方式: ${PROFILE_KINDS[profile.kind]}`,
    `開始時のモデル設定: ${JSON.stringify(profile.model)}`);
  else meta.push('開始時の設定情報なし');
  meta.push('モデル名は開始時の設定値です。接続先が実際に使ったモデルの確認ではありません。',
    `時刻: ${outputTimestamp(record.at)}`,`ターン: ${record.turn??'不明'}`);
  if(item.kind==='result')meta.push(`出典: ${resultSource(record)}（${resultSourceTag(record)}）`,`状態: ${resultPosition(agent,record)}`,`本文の省略: ${record.truncated?'あり（保持された範囲のみ）':'なし'}`,'モデルによる報告です。内容の正しさや作業の完了を検証したものではありません。');
  else meta.push('保存時点の記録です。現在のファイルの存在・内容は未確認です。ファイル本体は含みません。');
  return meta.join('\n')+'\n\n'+(item.kind==='result'?String(record.text??''):receiptText(record))+'\n';
}
function syncOutputContext(item) {
  const context=JSON.stringify([ui.selectedRun,ui.selectedAgent,ui.selectionGeneration,item?.key??null]);
  if(context!==ui.outputContext){ui.outputContext=context;ui.outputRequest++;inlineStatus($('resultActionStatus'),'');}
}
function renderResults(agent) {
  if(agent&&!agentDetailLoaded(agent)) {
    syncOutputContext(null);$('resultsPanel').hidden=false;
    const signature=JSON.stringify([outputOwner(),ui.selectionGeneration,'loading']);if(signature===ui.outputSignature)return;ui.outputSignature=signature;
    $('resultsCount').textContent='読み込み中';const option=element('option','','成果・保存記録を読み込み中…');option.value='';$('resultSelection').replaceChildren(option);$('resultSelection').disabled=true;
    $('copyResult').disabled=true;$('exportResult').disabled=true;$('resultMeta').textContent='';$('resultText').textContent='';$('resultText').hidden=true;$('resultsOmitted').textContent='';$('resultsOmitted').hidden=true;
    $('resultNotice').textContent='選択したエージェントの成果・保存記録を取得しています。';return;
  }
  const records=outputRecords(agent),owner=outputOwner();
  if(!records.some(item=>item.key===ui.outputSelections.get(owner)))ui.outputSelections.set(owner,records[0]?.key??null);
  const selected=records.find(item=>item.key===ui.outputSelections.get(owner))||null;
  const previousContext=ui.outputContext;syncOutputContext(selected);
  $('resultsPanel').hidden=!agent;
  const signature=JSON.stringify([owner,selected?.key,agent?.result_revision,agent?.turns,agent?.status,records,agent?.results_omitted,agent?.receipts_omitted]);
  if(signature===ui.outputSignature)return;ui.outputSignature=signature;
  const results=records.filter(item=>item.kind==='result'),receipts=records.filter(item=>item.kind==='receipt');
  $('resultsCount').textContent=`報告 ${results.length} · 保存 ${receipts.length}`;
  const select=$('resultSelection'),scroll=previousContext===ui.outputContext?$('resultText').scrollTop:0,panelScroll=$('resultsPanel').scrollTop;
  select.replaceChildren();
  for(const [label,items] of [['モデルの報告（新しい順）',results],['ファイル保存記録（新しい順）',receipts]]) {
    if(!items.length)continue;
    const group=element('optgroup');group.label=label;
    for(const item of items){const record=item.record,title=item.kind==='result'?`${resultPosition(agent,record)} · ${resultSource(record)}${record.truncated?' · 本文省略あり':''}`:`${record.tool==='human_restore'?'人が元に戻した':'保存時の記録'} · ${record.path??''}${record.restorable===true?' · 元に戻せる':''}`;const option=element('option','',`${title} · turn ${record.turn??'?'}${localTime(record.at)?' · '+localTime(record.at):''}`);option.value=item.key;group.appendChild(option);}
    select.appendChild(group);
  }
  if(!selected){const option=element('option','','まだ報告・保存記録はありません');option.value='';select.appendChild(option);}
  select.value=selected?.key??'';select.disabled=!selected;$('copyResult').disabled=!selected;$('exportResult').disabled=!selected;
  $('copyResult').textContent=selected?.kind==='receipt'?'パスをコピー':'本文をコピー';
  $('exportResult').textContent=selected?.kind==='receipt'?'記録を .txt 保存':'報告を .txt 保存';
  const omissions=[];
  if(Number(agent?.results_omitted)>0)omissions.push(`古い報告 ${agent.results_omitted} 件`);
  if(Number(agent?.receipts_omitted)>0)omissions.push(`古い保存記録 ${agent.receipts_omitted} 件`);
  $('resultsOmitted').textContent=omissions.length?`保持上限により省略: ${omissions.join('、')}`:'';$('resultsOmitted').hidden=!omissions.length;
  const record=selected?.record;
  $('resultMeta').textContent=!selected?'':selected.kind==='result'?`${resultPosition(agent,record)} · ${resultSource(record)}（${resultSourceTag(record)}） · turn ${record.turn??'?'} · ${outputTimestamp(record.at)}${record.truncated?' · 本文省略あり（保持された範囲のみ）':''}`:`保存時の記録 · turn ${record.turn??'?'} · ${outputTimestamp(record.at)}`;
  $('resultNotice').textContent=!selected?'報告や対応ツールによる保存記録が届くと、ここで確認できます。':selected.kind==='result'?'モデルによる報告です。内容の正しさや作業の完了を検証したものではありません。':'保存時点の記録です。現在のファイルの存在・内容は未確認です。ファイル本体のダウンロードはできません。';
  $('resultText').textContent=!selected?'':selected.kind==='result'?String(record.text??''):receiptText(record);
  $('resultText').hidden=!selected;
  $('resultText').scrollTop=scroll;$('resultsPanel').scrollTop=panelScroll;
}
function beginOutputAction(item) {
  return {run:ui.selectedRun,agent:ui.selectedAgent,generation:ui.selectionGeneration,key:item.key,request:++ui.outputRequest};
}
function outputActionCurrent(action) {
  return action.request===ui.outputRequest&&action.generation===ui.selectionGeneration&&action.run===ui.selectedRun&&action.agent===ui.selectedAgent&&action.key===selectedOutput()?.key;
}
function outputFeedback(action,text,error=false) { if(outputActionCurrent(action))inlineStatus($('resultActionStatus'),text,error); }
async function copySelectedOutput() {
  const item=selectedOutput();if(!item)return;const action=beginOutputAction(item),path=item.kind==='receipt';
  outputFeedback(action,'コピーしています…');
  try {
    if(!navigator.clipboard?.writeText)throw new Error('Clipboard API unavailable');
    await navigator.clipboard.writeText(String(path?item.record.path??'':item.record.text??''));
    outputFeedback(action,path?'パスをコピーしました。':'本文をコピーしました。');
  }catch(_){outputFeedback(action,'コピーできませんでした。表示されたテキストを選択してコピーするか、.txt 保存を使ってください。',true);}
}
function downloadSettingsJson(text,filename) {
  const blob=new Blob([text],{type:'application/json;charset=utf-8'}),url=URL.createObjectURL(blob);let link;
  try {link=element('a');link.href=url;link.download=filename;link.hidden=true;document.body.appendChild(link);link.click();}
  finally {link?.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000);}
}
function downloadPlainText(text,filename) {
  const blob=new Blob([text],{type:'text/plain;charset=utf-8'}),url=URL.createObjectURL(blob);let link;
  try {link=element('a');link.href=url;link.download=filename;link.hidden=true;document.body.appendChild(link);link.click();}
  finally {link?.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000);}
}
function exportSelectedOutput() {
  const item=selectedOutput(),agent=getAgent();if(!item||!agent)return;const action=beginOutputAction(item);
  try {downloadPlainText(exportOutputText(agent,item),item.kind==='receipt'?'workbench-save-receipt.txt':'workbench-result.txt');outputFeedback(action,'選択した記録の .txt ダウンロードを開始しました（UTF-8）。');}
  catch(_){outputFeedback(action,'.txt ダウンロードを開始できませんでした。表示されたテキストを選択してコピーしてください。',true);}
}
// Restore is a human action on a live run between turns; the server re-checks every condition.
function receiptRestoreState(agent,item) {
  const run=agent&&ui.state.runs.find(entry=>entry.id===agent.run_id);
  if(item?.kind!=='receipt'||item.record?.restorable!==true||!run||archivedRun(run)||archivedAgent(agent))return 'hidden';
  return ['running','stopping'].includes(run.status)?'running':'ready';
}
function renderRestoreControl(agent) {
  const button=$('restoreReceipt'),state=agentDetailLoaded(agent)?receiptRestoreState(agent,selectedOutput()):'hidden';
  button.hidden=state==='hidden';button.disabled=state!=='ready'||ui.restoringReceipt!==null;
  const title=state==='running'?'実行中は戻せません。待機・完了・停止後に使えます':'';if(button.title!==title)button.title=title;
}
async function restoreSelectedReceipt() {
  const agent=getAgent(),item=selectedOutput();if(!agent||ui.restoringReceipt||receiptRestoreState(agent,item)!=='ready')return;
  const record=item.record,path=String(record.path??'');
  if(!window.confirm(`${path} をこの保存の前の内容に戻しますか？この保存の後に変更されている場合は戻せません。`))return;
  const action={...beginOutputAction(item),noticeGeneration:ui.noticeGeneration};
  const report=(text,error=false)=>outputActionCurrent(action)?inlineStatus($('resultActionStatus'),text,error):actionNotice(action,text,error);
  ui.restoringReceipt=action;renderRestoreControl(agent);report('元に戻しています…');
  try{const response=await api(`/api/runs/${encodeURIComponent(agent.run_id)}/restore`,{method:'POST',body:{receipt_id:record.id}});await pollState(true);report(`${typeof response?.path==='string'?response.path:path} を保存前の内容に戻しました。`);}
  catch(error){report(`元に戻せませんでした: ${errorText(error)}${error.outcomeUnknown?' 結果は未確認です。保存記録を確認してから再実行してください。':''}`,true);}
  finally{if(ui.restoringReceipt===action)ui.restoringReceipt=null;renderRestoreControl(getAgent());}
}
const STOPPABLE_AGENT_STATUSES=new Set(['idle','queued','working','waiting']);
function agentStopKey(agent) { return JSON.stringify([agent?.run_id,agent?.id]); }
function canStopAgent(agent) {
  const run=agent&&ui.state.runs.find(entry=>entry.id===agent.run_id);
  return Boolean(agent?.parent_id)&&Boolean(run)&&!archivedRun(run)&&!archivedAgent(agent)&&!['stopping','stopped'].includes(run.status)&&run.adaptive_team!==true&&!independentReviewer(agent)&&STOPPABLE_AGENT_STATUSES.has(agent.status);
}
function renderAgentControls(agent) {
  const allowed=canStopAgent(agent);$('agentControls').hidden=!allowed;$('stopAgent').disabled=!allowed||ui.stoppingAgents.has(agentStopKey(agent));
}
async function stopSelectedAgent() {
  const agent=getAgent();if(!canStopAgent(agent)||ui.stoppingAgents.has(agentStopKey(agent)))return;
  if(!window.confirm('この担当を停止しますか？保存済みのファイルは残ります。PM に停止が伝わります。'))return;
  notice('');const action={noticeGeneration:ui.noticeGeneration},key=agentStopKey(agent),name=agent.name||agent.id;
  ui.stoppingAgents.set(key,action);renderAgentControls(agent);
  try{const response=await api(`/api/agents/${encodeURIComponent(agent.id)}/stop`,{method:'POST',body:{}});await pollState(true);const count=Array.isArray(response?.stopped)?response.stopped.length:0;actionNotice(action,`担当 ${name} の停止を受け付けました${count>1?`（配下を含む ${count} 人）`:''}。保存済みのファイルは残ります。`);}
  catch(error){actionNotice(action,`担当 ${name} の停止要求: ${errorText(error)}`,true);}
  finally{if(ui.stoppingAgents.get(key)===action)ui.stoppingAgents.delete(key);renderAgentControls(getAgent());}
}
// Phase 7: tool-call approval, the team memo and its proposals, and history search.
// Every model/state string below is untrusted and is placed with textContent only.
const APPROVAL_MODE_LABELS={ask:'毎回確認',always_allow:'常に許可'};
const APPROVAL_TOOL_LABELS={python_execute:'Python の実行',run_tests:'テストの実行',selenium_browse:'ブラウザ操作',search_human_check:'検索の「人による確認」（ブラウザーで操作が必要）',fetch_human_check:'ページ取得の「人による確認」',human_fetch:'取得できない PDF を、自分のブラウザーで保存して渡す',raise_workers:'依頼の人数に合わせて、この作業の作業者の上限を上げる',screen_view:'画面の閲覧（1 枚撮って、モデルに送る）'};
const TEST_CHECK_LABELS={passed:'成功',failed:'失敗あり',missing:'未実行'};
function searchUseLabel(use){
  const count=key=>Number.isSafeInteger(use?.[key])&&use[key]>0?use[key]:0;
  const parts=[['sent','検索 '],['reused','結果の使い回し '],['similar','似た質問への再利用 '],['lookups','統計データの直接取得 ']]
    .filter(([key])=>count(key)).map(([key,label])=>`${label}${count(key)} 件`);
  return parts.join(' · ');
}
function approvalDeadlineLabel(approval){
  const at=Number(approval?.expires_at);
  return Number.isFinite(at)&&at>0?` · 回答期限 ${new Date(at*1000).toLocaleTimeString('ja-JP')}（過ぎると却下の扱いで続行）`:'';
}
function outputCheckLabel(check){
  const names=list=>Array.isArray(list)?list.filter(name=>typeof name==='string').slice(0,5).map(name=>name.slice(0,60)):[];
  const expected=names(check?.expected),missing=names(check?.missing);
  if(!expected.length)return '';
  return missing.length?`未保存: ${missing.join('、')}`:`保存済み（${expected.join('、')}）`;
}
function testCheckLabel(check){
  if(!check||!Object.hasOwn(TEST_CHECK_LABELS,check.state))return '';
  const summary=typeof check.summary==='string'&&check.summary?` · ${check.summary.slice(0,80)}`:'';
  return check.state==='missing'?(check.requested===true?'未実行（依頼あり・成果物は未検証）':'未実行'):`${TEST_CHECK_LABELS[check.state]}${summary}`;
}
const APPROVAL_FILE_TOOLS=new Set(['write_text','patch_text','docx_edit','docx_write','xlsx_write','pptx_edit','pptx_write']);
const HISTORY_MATCH_LABELS={task:'依頼',result:'報告',log:'ログ'};
function approvalToolLabel(tool) { return APPROVAL_TOOL_LABELS[tool]||(APPROVAL_FILE_TOOLS.has(tool)?'既存ファイルの変更':'ツールの実行'); }
function pendingApproval(agent) {
  const approval=agent?.approval;
  return approval&&typeof approval==='object'&&!Array.isArray(approval)&&typeof approval.id==='string'&&approval.id&&!archivedAgent(agent)?approval:null;
}
function approvalEntries() {
  return [...ui.state.runs].sort((a,b)=>(Number(a.created_at)||0)-(Number(b.created_at)||0)).flatMap(run=>
    archivedRun(run)||['stopping','stopped'].includes(run.status)?[]:ui.state.agents.filter(agent=>agent.run_id===run.id&&pendingApproval(agent)).map(agent=>({run,agent})));
}
function renderApprovalSummary() {
  const entries=approvalEntries(),count=entries.length;$('approvalQueue').hidden=!count;setVisibleText($('approvalCount'),String(count));
  syncApprovalNotifications(entries);
}
function openNextApproval() {
  if($('taskDialog').open||$('settingsDialog').open)return;
  const entries=approvalEntries();if(!entries.length){renderState();return;}
  const index=entries.findIndex(({run,agent})=>run.id===ui.selectedRun&&agent.id===ui.selectedAgent),{run,agent}=entries[(index+1)%entries.length];
  ui.navigationGeneration++;const changed=changeSelection(run.id,agent.id);revealInspector();renderState();
  $('approvalCard').focus();if(changed)void pollState();
}
function renderApproval(agent) {
  const approval=pendingApproval(agent),card=$('approvalCard'),key=approval?JSON.stringify([agent.run_id,agent.id,approval.id]):'';
  if(!approval&&card.contains(document.activeElement))$('conversationHeading').focus({preventScroll:true});
  card.hidden=!approval;
  if(ui.approvalContext!==key){ui.approvalContext=key;$('approvalNote').value='';inlineStatus($('approvalStatus'),'');$('approvalSummary').scrollTop=0;}
  setVisibleText($('approvalTool'),approval?`操作: ${approvalToolLabel(approval.tool)}${approvalDeadlineLabel(approval)}`:'');
  setVisibleText($('approvalSummary'),approval?String(approval.summary??''):'');
  const run=agent&&ui.state.runs.find(item=>item.id===agent.run_id),blocked=!approval||Boolean(ui.approvalOperation)||['stopping','stopped'].includes(run?.status);
  $('approveAction').disabled=blocked;$('rejectAction').disabled=blocked;
  // A request for a file: the human opens the link themselves, saves the PDF and hands it over. There is nothing to
  // approve without a file, so that button is not offered.
  const wantsFile=Boolean(approval)&&approval.tool==='human_fetch',link=wantsFile&&/^https?:\/\//i.test(String(approval.link||''))?String(approval.link):'';
  $('approvalFile').hidden=!wantsFile;$('approveAction').hidden=wantsFile;
  $('approvalLink').setAttribute('href',link||'about:blank');   // shown only with an address to open
  $('approvalLink').hidden=!link;
  if(!wantsFile||ui.approvalFileContext!==key){ui.approvalFileContext=wantsFile?key:'';$('approvalFileInput').value='';}
  $('approvalFileInput').disabled=blocked||!wantsFile;
  $('approvalFileSend').disabled=blocked||!wantsFile||!($('approvalFileInput').files&&$('approvalFileInput').files.length);
}
// The file goes to the application in pieces, each an ordinary request of this page (same size limit as any other).
const APPROVAL_FILE_PIECE=512*1024;
function base64Of(bytes) { let text='';for(let index=0;index<bytes.length;index+=32768)text+=String.fromCharCode.apply(null,bytes.subarray(index,index+32768));return btoa(text); }
async function sendApprovalFile() {
  const agent=getAgent(),approval=pendingApproval(agent),file=$('approvalFileInput').files&&$('approvalFileInput').files[0];
  if(!approval||approval.tool!=='human_fetch'||!file||ui.approvalOperation)return;
  const limit=Number.isSafeInteger(approval.upload_limit)?approval.upload_limit:0,name=agent.name||agent.id;
  if(!file.size||(limit&&file.size>limit)){inlineStatus($('approvalStatus'),file.size?`ファイルが大きすぎます（上限 ${Math.floor(limit/1048576)} MB）。`:'空のファイルです。',true);return;}
  notice('');const action={noticeGeneration:ui.noticeGeneration,key:ui.approvalContext};ui.approvalOperation=action;renderApproval(agent);
  try{
    for(let offset=0;offset<file.size;offset+=APPROVAL_FILE_PIECE){
      if(ui.approvalContext===action.key)inlineStatus($('approvalStatus'),`渡しています… ${Math.floor(offset*100/file.size)}%`);
      const piece=new Uint8Array(await file.slice(offset,offset+APPROVAL_FILE_PIECE).arrayBuffer());
      await api(`/api/agents/${encodeURIComponent(agent.id)}/approval-file`,{method:'POST',body:{approval_id:approval.id,offset,total:file.size,data:base64Of(piece)}});
    }
    actionNotice(action,`${name} に、保存した PDF を渡しました。`);
    if(ui.approvalContext===action.key)inlineStatus($('approvalStatus'),'');
    await pollState(true);
  }catch(error){
    if(ui.approvalContext===action.key)inlineStatus($('approvalStatus'),`渡せませんでした: ${errorText(error)}`,true);
    else actionNotice(action,`${name} へのファイルの受け渡し: ${errorText(error)}`,true);
  }finally{if(ui.approvalOperation===action)ui.approvalOperation=null;renderApproval(getAgent());}
}
async function decideApproval(decision) {
  const agent=getAgent(),approval=pendingApproval(agent);
  if(!approval||ui.approvalOperation||$('approveAction').disabled)return;
  const note=$('approvalNote').value.trim().slice(0,1000),name=agent.name||agent.id;
  notice('');const action={noticeGeneration:ui.noticeGeneration,key:ui.approvalContext};ui.approvalOperation=action;renderApproval(agent);
  inlineStatus($('approvalStatus'),'送信しています…');
  try{
    const body={approval_id:approval.id,decision};if(note)body.note=note;
    await api(`/api/agents/${encodeURIComponent(agent.id)}/approval`,{method:'POST',body});
    actionNotice(action,decision==='approve'?`${name} の操作を承認しました。`:`${name} の操作を却下しました。`);
    if(ui.approvalContext===action.key)inlineStatus($('approvalStatus'),'');
    await pollState(true);
  }catch(error){
    if(ui.approvalContext===action.key)inlineStatus($('approvalStatus'),`送信できませんでした: ${errorText(error)}`,true);
    else actionNotice(action,`${name} の操作の承認: ${errorText(error)}`,true);
  }finally{if(ui.approvalOperation===action)ui.approvalOperation=null;renderApproval(getAgent());}
}
function openSettings() { const opening=!$('settingsDialog').open;showView('settings');if(opening)void loadMemo(); }
function renderMemoControls() {
  const busy=Boolean(ui.memoOperation);$('teamMemo').disabled=!ui.memoLoaded||busy;
  $('saveMemo').disabled=!ui.memoLoaded||busy||$('teamMemo').value===ui.memoBaseline;
}
function acceptMemo(memo) {
  if(!memo||typeof memo!=='object'||typeof memo.text!=='string')throw new Error('メモの応答を確認できませんでした。');
  ui.memoBaseline=memo.text;ui.memoLoaded=true;$('teamMemo').value=memo.text;
  $('teamMemo').maxLength=Number.isInteger(memo.max_chars)&&memo.max_chars>0?memo.max_chars:4000;
}
function acceptMemoProposals(response) {
  if(Array.isArray(response?.proposals)){ui.state.memo_proposals=response.proposals;renderMemoProposals();}
}
async function loadMemo() {
  if(!ui.authenticated||ui.memoOperation)return;
  const action={workspace:ui.workspaceGeneration};ui.memoOperation=action;ui.memoLoaded=false;renderMemoControls();
  inlineStatus($('memoStatus'),'メモを読み込んでいます…');
  try{
    const response=await api('/api/memo');
    if(action.workspace!==ui.workspaceGeneration||!$('settingsDialog').open)return;
    acceptMemo(response.memo);inlineStatus($('memoStatus'),'');
  }catch(error){if(action.workspace===ui.workspaceGeneration)inlineStatus($('memoStatus'),`メモを読み込めませんでした: ${errorText(error)}`,true);}
  finally{if(ui.memoOperation===action)ui.memoOperation=null;renderMemoControls();}
}
async function saveMemo() {
  if(!ui.memoLoaded||ui.memoOperation)return;
  const text=$('teamMemo').value,action={workspace:ui.workspaceGeneration};ui.memoOperation=action;renderMemoControls();
  inlineStatus($('memoStatus'),'保存しています…');
  try{
    const response=await api('/api/memo',{method:'POST',body:{text}});
    acceptMemoProposals(response);
    if(action.workspace!==ui.workspaceGeneration)return;
    // Keep any edit typed while the save was in flight.
    if($('teamMemo').value===text)acceptMemo(response.memo);else ui.memoBaseline=String(response.memo?.text??text);
    inlineStatus($('memoStatus'),'メモを保存しました。');
  }catch(error){if(action.workspace===ui.workspaceGeneration)inlineStatus($('memoStatus'),`保存できませんでした: ${errorText(error)}`,true);}
  finally{if(ui.memoOperation===action)ui.memoOperation=null;renderMemoControls();}
}
function memoProposals() { return Array.isArray(ui.state.memo_proposals)?ui.state.memo_proposals.filter(item=>item&&typeof item.id==='string'&&item.id):[]; }
function openMemoProposals() {
  if($('taskDialog').open||$('settingsDialog').open)return;
  inlineStatus($('memoProposalStatus'),'');ui.memoProposalSignature='';renderMemoProposals();
  if(!$('memoProposalDialog').open)$('memoProposalDialog').showModal();
}
function renderMemoProposals() {
  const proposals=memoProposals(),busy=ui.memoProposalOperation;
  $('memoProposalNotice').hidden=!proposals.length;setVisibleText($('memoProposalCount'),String(proposals.length));
  const signature=JSON.stringify([proposals,busy?.id||'']);if(signature===ui.memoProposalSignature)return;ui.memoProposalSignature=signature;
  preserveControlFocus(()=>{
    const list=$('memoProposalList');list.replaceChildren();
    if(!proposals.length){list.appendChild(element('p','empty-small','確認を待っている提案はありません。'));return;}
    for(const proposal of proposals){
      const item=element('article','memo-proposal'),actions=element('div','memo-proposal-actions');
      item.append(element('p','memo-proposal-from',`${proposal.agent_name||proposal.agent_id||'担当'} からの提案${proposal.run_id?` · チーム ${String(proposal.run_id).slice(-8)}`:''}`),
        element('pre','memo-proposal-text',String(proposal.text??'')));
      if(proposal.reason)item.appendChild(element('p','memo-proposal-reason',`理由: ${proposal.reason}`));
      for(const [decision,label,style] of [['approve','メモに追加','button primary'],['reject','却下','button minor']]){
        const button=element('button',style,label);button.type='button';button.disabled=Boolean(busy);button.dataset.focusKey=`memo-proposal:${proposal.id}:${decision}`;
        button.addEventListener('click',()=>decideMemoProposal(proposal.id,decision));actions.appendChild(button);
      }
      item.appendChild(actions);list.appendChild(item);
    }
  },()=>$('closeMemoProposals'));
}
async function decideMemoProposal(id,decision) {
  if(ui.memoProposalOperation||!memoProposals().some(item=>item.id===id))return;
  const action={id};ui.memoProposalOperation=action;renderMemoProposals();inlineStatus($('memoProposalStatus'),'送信しています…');
  try{
    const response=await api(`/api/memo/proposals/${encodeURIComponent(id)}`,{method:'POST',body:{decision}});
    if($('settingsDialog').open&&ui.memoLoaded&&$('teamMemo').value===ui.memoBaseline&&typeof response.memo?.text==='string')acceptMemo(response.memo);
    ui.memoProposalOperation=null;acceptMemoProposals(response);
    inlineStatus($('memoProposalStatus'),decision==='approve'?'メモに追加しました。':'提案を却下しました。');
    await pollState(true);
  }catch(error){inlineStatus($('memoProposalStatus'),`送信できませんでした: ${errorText(error)}`,true);}
  finally{if(ui.memoProposalOperation===action)ui.memoProposalOperation=null;renderMemoProposals();}
}
function localDate(value) {
  const date=new Date(typeof value==='number'?(value<1e12?value*1000:value):value);
  return value&&!Number.isNaN(date.getTime())?date.toLocaleDateString('ja-JP'):'';
}
async function searchHistory(event) {
  event?.preventDefault();if(ui.historySearchOperation)return;
  const query=$('historySearchInput').value.trim(),status=$('historySearchStatus'),results=$('historySearchResults');
  if(!query||query.length>200){inlineStatus(status,query?'検索する言葉は200文字以内にしてください。':'検索する言葉を入力してください。',true);return;}
  const action={};ui.historySearchOperation=action;$('historySearchButton').disabled=true;inlineStatus(status,'検索しています…');
  try{
    const response=await api(`/api/history/search?q=${encodeURIComponent(query)}`);
    const runs=Array.isArray(response.runs)?response.runs.filter(run=>run&&typeof run.run_id==='string'):[];
    results.replaceChildren();
    for(const run of runs){
      const button=element('button','run-link history-result');button.type='button';button.dataset.focusKey=`history-result:${run.run_id}`;
      button.append(element('span','run-link-title',String(run.task||'作業').split('\n')[0]),element('span','run-link-meta',[localDate(run.saved_at),run.status?statusLabel(run.status):'',shortRunId({id:run.run_id})].filter(Boolean).join(' · ')));
      for(const match of (Array.isArray(run.matches)?run.matches:[]).slice(0,2))
        button.appendChild(element('span','history-match',`${HISTORY_MATCH_LABELS[match?.source]||'記録'}${match?.agent?` · ${match.agent}`:''}: ${String(match?.text??'')}`));
      button.addEventListener('click',()=>openHistoryResult(run.run_id));results.appendChild(button);
    }
    inlineStatus(status,runs.length?`${runs.length}件見つかりました。`:'見つかりませんでした');
  }catch(error){inlineStatus(status,`検索できませんでした: ${errorText(error)}`,true);}
  finally{if(ui.historySearchOperation===action)ui.historySearchOperation=null;$('historySearchButton').disabled=false;}
}
function openHistoryResult(id) {
  if(ui.state.runs.some(run=>run.id===id)){inlineStatus($('historySearchStatus'),'');selectRun(id);return;}
  inlineStatus($('historySearchStatus'),'この作業は今の作業履歴にありません。少し待ってから、もう一度お試しください。',true);
}
function setVisibleText(node,text) { const value=String(text??'');if(node.textContent!==value)node.textContent=value; }
function renderWorkerRecovery(agent) {
  const recovery=agent?.recovery,limited=agent?.stop_reason==='provider_output_limit';
  const valid=Number.isInteger(recovery?.attempts)&&recovery.attempts>=0&&Number.isInteger(recovery?.max_attempts)&&recovery.max_attempts>0;
  const panel=$('inspectorRecovery');
  if(!panel)return;
  if(!valid||(!recovery.attempts&&!limited)){panel.hidden=true;return;}
  panel.hidden=false;
  const run=ui.state.runs.find(item=>item.id===agent.run_id),runUsed=run?.worker_recoveries;
  const runKnown=Number.isInteger(runUsed)&&runUsed>=0&&runUsed<=4,runLimited=runKnown&&runUsed===4;
  setVisibleText(panel.children[0],`出力上限からの復旧 ${recovery.attempts} / ${recovery.max_attempts} 回${runKnown?` · 仕事全体 ${runUsed} / 4 回（残り ${4-runUsed} 回）`:''}${archivedAgent(agent)?'（保存時点）':''}`);
  const history=Array.isArray(recovery.history)?recovery.history:[];
  const lines=[`直属親が小さい作業への分割や許可済み別モデルへの担当交代を判断します。同じ担当IDと予算を引き継ぎます。`];
  if(limited)lines.push(runLimited?'この仕事全体の自動復旧回数を使い切りました。未完了の内容を確認してください。':recovery.remaining===0?'この担当の自動復旧回数を使い切りました。未完了の内容を確認してください。':'この応答のツールは実行されていません。再開には直属親の復旧判断が必要です。');
  for(const item of history){
    if(!item||typeof item!=='object')continue;
    const action=item.action==='split'?'作業を分割':item.action==='handoff'?'担当モデルを交代':'復旧';
    lines.push(`${item.at?localTime(item.at)+' · ':''}${item.attempt}回目 · ${action} · ${item.from_profile_id} → ${item.to_profile_id}\n${String(item.task??'')}`);
  }
  setVisibleText(panel.children[1],lines.join('\n\n'));
}
function renderInspector(agent) {
  if($('inspectorMonitor'))$('inspectorMonitor').textContent=agentMonitorText(agent);
  renderHierarchyRelations(agent);
  const activity=agent?.activity,latest=activity?.latest_log;
  setVisibleText($('inspectorAssignment'),agent?.assignment||'担当内容は未記録です。');
  setVisibleText($('inspectorLatest'),latest?`${localTime(latest.at)} · ${latest.kind||'ログ'}\n${latest.text||''}`:'ログはまだありません。');
  const count=value=>Number.isInteger(value)&&value>=0?value:'未取得';
  setVisibleText($('inspectorCounts'),`未処理の入力 ${count(activity?.pending_count)} · 報告 ${count(activity?.result_count)} · 保存 ${count(activity?.output_receipt_count)}`);
  renderWorkerRecovery(agent);
  $('inspectorError').hidden=!agent?.last_error;setVisibleText($('inspectorError'),agent?.last_error||'');
  $('inspectAgentMail').disabled=!agent;
}
function renderConversation(agent) {
  renderInspector(agent);renderApproval(agent);
  renderResults(agent);renderRestoreControl(agent);renderAgentControls(agent);
  $('conversationReadOnly').hidden=!(agent?.read_only_worker===true&&!archivedAgent(agent));
  const available=Boolean(agent),run=getRun();$('messageForm').hidden=!available;
  const loaded=agentDetailLoaded(agent),loading=available&&!loaded,detailStatus=$('detailStatus');
  detailStatus.hidden=!loading;
  const detailMessage=loading?(ui.detailError?'詳細を取得できませんでした。接続を確認しながら再試行しています。':'選択したエージェントのログと成果を読み込み中…'):'';
  if(detailStatus.textContent!==detailMessage)detailStatus.textContent=detailMessage;
  $('conversationLog').setAttribute('aria-busy',String(loading));$('resultsPanel').setAttribute('aria-busy',String(loading));
  $('conversationTitle').textContent=agent?workerDisplayName(agent):'作業ログ';
  const faceHolder=$('conversationFace'),faceKey=agent?`${agent.run_id}:${agent.id}:${faceStyle(agent.run_id)}`:'';
  if(faceHolder.dataset.agent!==faceKey){const face=agent?agentFace(agent):null;faceHolder.dataset.agent=faceKey;faceHolder.replaceChildren(...(face?[agentFaceSvg(agent)]:[]));faceHolder.title=face?face.name:'';faceHolder.hidden=!face;}
  $('conversationMeta').textContent=agent?`${agentRoleLabel(agent)} · ${agent.profile_id} · 応答 ${agent.turns||0} 回`:'';
  const memory=agent?.context_memory;
  $('contextMemoryStatus').hidden=!memory;
  $('contextMemoryStatus').textContent=memory?`${memory.compacting&&!archivedAgent(agent)?'会話を要約中 · ':''}文脈圧縮 ${memory.compactions} 回${memory.fallback_compactions>0?`（うち自動抜粋 ${memory.fallback_compactions} 回・AIによる要約ではありません。内容の一部を省略）`:''} · 元の履歴 ${memory.history_records} 件（上限で除外 ${memory.history_omitted} 件）· モデル用の会話文脈は今回の起動中のみ。要約には情報が抜けることがあります。`:'';
  const projection=memory?.ordered_projection;
  if(projection?.mode==='ordered_bounded_projection')$('contextMemoryStatus').textContent+=` 手順用表示 ${projection.raw_message_count} → ${projection.projected_message_count} 件（省略 ${projection.omitted_message_count}、結果の短縮 ${projection.trimmed_message_count}）。AI要約ではなく送信時の抜粋です。原履歴にも保持上限があります。`;
  $('conversationProfile').textContent=agent?configuredProfileLabel(agent)+'（応答モデル未確認）':'';
  $('conversationStatus').hidden=!agent;
  if(agent){$('conversationStatus').className='status-badge '+(archivedAgent(agent)?'archived':Object.hasOwn(STATUS_LABELS,agent.status)?agent.status:'');$('conversationStatus').textContent=stateLabel(agent);}
  const archived=archivedRun(run)||archivedAgent(agent),question=agent&&(archived||needsHuman(agent))?agent.question||'':'';
  const questionLostFocus=!question&&document.activeElement===$('humanQuestion');
  const questionContext=JSON.stringify([ui.selectedRun,agent?.id,question,questionState(agent)?.question_id]);
  $('humanQuestion').hidden=!question;
  if(ui.questionContext!==questionContext){ui.questionContext=questionContext;$('humanQuestion').textContent=question?`${archived?'保存時点の質問（回答不可）':'判断が必要です'}\n${question}`:'';$('humanQuestion').scrollTop=0;}
  if(questionLostFocus)$('conversationHeading').focus({preventScroll:true});
  // Preserve the identity of existing nonempty text before showing a new question.
  if(agent&&$('messageInput').value&&!ui.draftQuestions.has(agent.id))ui.draftQuestions.set(agent.id,ui.composerQuestion);
  ui.composerQuestion=questionReplyTarget(agent);
  const timing=question||agent?.question_state?questionTimingLabel(agent):'';
  $('questionTiming').hidden=!timing;$('questionTiming').textContent=(archived&&timing?'保存時点: ':'')+timing;
  $('messageLabel').textContent=question?'質問への回答':'追加の指示';$('messageInput').placeholder=question?'選択肢や条件を確認し、回答を入力してください':'このエージェントへ追加の指示を送る';
  const stopping=['stopping','stopped'].includes(run?.status),eligibility=agent?.message_eligibility;
  const blocked=archived||stopping||eligibility?.allowed!==true;
  const staleDraft=staleQuestionDraft(agent),unknownQuestion=ui.composerQuestion===undefined;
  if(agent)renderReceiptButton(agent.id);
  $('sendMessage').disabled=!agent||ui.busyMessage||blocked||staleDraft||unknownQuestion;$('messageInput').disabled=!agent||blocked;
  $('messageEligibility').textContent=staleDraft?'入力を始めた質問は終了または変更されました。下書きは保持しています。現在の質問や追加指示へ送る場合は、内容を確認して入力欄を空にしてから入力し直してください。':unknownQuestion?'質問の識別情報を確認できないため回答できません。最新の状態を取得してください。':archived?'保存履歴は閲覧専用です。追加指示・回答・メール送信はできません。新しい作業の下書きに依頼文を使えます。':eligibility?.message||(stopping?'停止したチームは再開できません。新しい仕事を開始してください':agent&&eligibility?.allowed!==true?'送信できる状態か確認できません。最新の状態を取得してから確認してください。':'');
  $('messageEligibility').hidden=!$('messageEligibility').textContent;
  const logs=loaded&&Array.isArray(agent?.logs)?agent.logs:[],signature=JSON.stringify([ui.selectedRun,agent?.id,loading,logs]);
  if(signature===ui.logSignature)return;ui.logSignature=signature;
  rememberConversationView();
  const container=$('conversationLog'),context=outputOwner(),view=ui.conversationViews.get(context),atBottom=view?.atBottom??true,expanded=view?.expanded||new Set();
  const fallback=evictedLogFocusFallback(container,context,logs,loaded);
  const readingDisclosure=loaded&&ui.logContext===context&&[...container.querySelectorAll('details.thinking > summary')].includes(document.activeElement);
  const idCounts=new Map();for(const log of logs){const id=logRecordId(log);if(id!==null)idCounts.set(id,(idCounts.get(id)||0)+1);}
  preserveControlFocus(()=>{
  container.replaceChildren();
  ui.logContext=loaded?context:'';
  if(loading){container.appendChild(element('div','detail-loading','作業ログを読み込み中…'));return;}
  if(!logs.length){container.appendChild(element('div','empty-small',agent?'まだログはありません。作業が進むとここに表示されます。':'エージェントを選ぶと、作業の経過が表示されます。'));return;}
  logs.forEach((log,index)=>{
    const id=String(log.id??index),kind=String(log.kind||'assistant');
    if(log.thinking||kind==='thinking') {const detail=element('details','thinking'),summary=element('summary','',`モデルが返した思考の詳細${localTime(log.at)?' · '+localTime(log.at):''}`);detail.dataset.logId=id;detail.open=expanded.has(id);const stableId=logRecordId(log);if(stableId!==null&&idCounts.get(stableId)===1)summary.dataset.focusKey=`log:${JSON.stringify([ui.selectedRun,agent.id,stableId])}`;detail.append(summary,element('pre','log-text',log.thinking||log.text||''));container.appendChild(detail);}
    if(kind==='thinking'||!log.text)return;
    const entry=element('article','log-entry '+(['user','tool'].includes(kind)?kind:'')),meta=element('div','log-meta');
    meta.append(element('span','log-role',({user:'あなた',assistant:agent.name||'エージェント',tool:'ツール',system:'システム',error:'エラー'})[kind]||kind),element('span','',localTime(log.at)));
    entry.append(meta,element('pre','log-text',log.text));container.appendChild(entry);
  });
  container.scrollTop=atBottom&&!readingDisclosure?container.scrollHeight:(view?.scroll||0);
  },fallback);
}
function logRecordId(log) {
  return typeof log.id==='string'&&log.id?log.id:Number.isSafeInteger(log.id)?String(log.id):null;
}
function evictedLogFocusFallback(container,context,logs,loaded) {
  // Only a focused disclosure that actually left this owner's retained history
  // needs a fallback. Loading/selection changes must never move the user's focus.
  if(!loaded||ui.logContext!==context)return null;
  const summaries=[...container.querySelectorAll('details.thinking > summary')],index=summaries.indexOf(document.activeElement);
  if(index<0||!summaries[index].dataset.focusKey)return null;
  const id=summaries[index].parentElement.dataset.logId;
  if(logs.some(log=>logRecordId(log)===id))return null;
  const generation=ui.selectionGeneration,nearby=[...summaries.slice(index+1),...summaries.slice(0,index).reverse()].map(node=>node.dataset.focusKey).filter(Boolean);
  return ()=>{
    if(generation!==ui.selectionGeneration||ui.logContext!==context||outputOwner()!==context)return null;
    const available=[...container.querySelectorAll('details.thinking > summary')];
    const target=nearby.map(key=>available.find(node=>node.dataset.focusKey===key)).find(Boolean)||available[0]||$('conversationHeading');
    // A removed reading target cannot retain its old visual position. Reveal
    // only its fallback; retained summaries never use this scroll adjustment.
    if(target===$('conversationHeading'))target.scrollIntoView({block:'nearest',inline:'nearest'});
    else {
      const box=target.getBoundingClientRect(),paneTop=container.getBoundingClientRect().top+container.clientTop;
      const top=Math.max(0,paneTop),bottom=Math.min(window.innerHeight,paneTop+container.clientHeight);
      if(bottom>top&&box.top<top)container.scrollTop+=box.top-top;
      else if(bottom>top&&box.bottom>bottom)container.scrollTop+=box.bottom-bottom;
      const revealed=target.getBoundingClientRect();
      if(bottom<=top||revealed.top<0||revealed.bottom>window.innerHeight)target.scrollIntoView({block:'nearest',inline:'nearest'});
    }
    return target;
  };
}
function focusHumanRecipient(id) {
  if(archivedRun(getRun())||!ui.state.agents.some(agent=>agent.id===id&&agent.run_id===ui.selectedRun&&!archivedAgent(agent)))return;
  selectAgent(id);setCockpitView('inspector');($('messageInput').disabled?$('conversationHeading'):$('messageInput')).focus({preventScroll:true});
}
// Only the reserved application event is evidence. Model prose, mail and old
// review events never gain authority by containing a similar JSON object.
function referenceAuditPayload(event,run) {
  const identity=value=>typeof value==='string'&&value.trim().length>0&&value.length<=80&&!value.includes('\0')&&!value.includes('[redacted]');
  if(!run||!identity(run.id)||!identity(event.run_id)||!identity(event.agent_id)||event.kind!=='reference_audit'||event.run_id!==run.id||!Number.isSafeInteger(event.id)||event.id<1||
    !Array.isArray(run.pm_agent_ids)||run.pm_agent_ids.length!==1||!identity(run.pm_agent_ids[0])||event.agent_id!==run.pm_agent_ids[0]||
    typeof event.text!=='string'||event.text.length>32000)return null;
  const exact=(value,keys)=>value!==null&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(key=>Object.hasOwn(value,key));
  const integer=(value,min,max)=>Number.isSafeInteger(value)&&value>=min&&value<=max;
  const text=(value,max)=>typeof value==='string'&&value.trim().length>0&&[...value].length<=max&&!value.includes('\0')&&!value.includes('[redacted]');
  const hash=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
  let audit;try{audit=JSON.parse(event.text);}catch{return null;}
  const report=audit?.scope==='worker_report',keys=['schema_version','source','scope','workflow_id','generation','decision','facts','comment','semantic_scope'];
  if(report)keys.push('worker_id','result_revision');
  if(!exact(audit,keys)||audit.schema_version!==1||audit.source!=='application'||!['step','worker_report'].includes(audit.scope)||
    audit.decision!=='accept'||audit.semantic_scope!=='reference_match_only'||!text(audit.workflow_id,80)||!integer(audit.generation,1,257)||
    !exact(audit.comment,['text','verified'])||audit.comment.verified!==false||typeof audit.comment.text!=='string'||
    [...audit.comment.text].length>(report?4000:512)||!Array.isArray(audit.facts)||audit.facts.length<1||audit.facts.length>(report?64:1))return null;
  if(report&&(!text(audit.worker_id,80)||audit.worker_id===event.agent_id||!Array.isArray(run.agent_ids)||!run.agent_ids.includes(audit.worker_id)||!integer(audit.result_revision,1,Number.MAX_SAFE_INTEGER)))return null;
  let previous=0,participant=null;
  for(const fact of audit.facts) {
    if(!exact(fact,['step','participant_key','submission_generation','predecessor','expected_head','value','meaning','reference'])||
      !integer(fact.step,1,64)||fact.step<=previous||!text(fact.participant_key,24)||!integer(fact.submission_generation,1,audit.generation)||
      !text(fact.expected_head,1)||!text(fact.value,128)||!text(fact.meaning,512)||
      !exact(fact.predecessor,['kind','step','value'])||!text(fact.predecessor.value,128)||
      fact.predecessor.kind!==(fact.step===1?'seed':'accepted_step')||fact.predecessor.step!==fact.step-1||
      !exact(fact.reference,['entry_id','entry_sha256','catalog_sha256','semantic_scope'])||
      typeof fact.reference.entry_id!=='string'||!/^[A-Za-z0-9_-]{1,40}$/.test(fact.reference.entry_id)||
      !hash(fact.reference.entry_sha256)||!hash(fact.reference.catalog_sha256)||fact.reference.semantic_scope!=='reference_match_only')return null;
    if(report&&participant!==null&&fact.participant_key!==participant)return null;
    previous=fact.step;participant=fact.participant_key;
  }
  return audit;
}
function appendReferenceAudit(content,event,run) {
  const legacy=['ordered_reviewed','worker_report_review'].includes(event.kind);
  if(event.kind!=='reference_audit'&&!legacy)return false;
  const audit=legacy?null:referenceAuditPayload(event,run);
  if(!audit) {
    content.append(element('p','audit-unverified',legacy?'過去のPMコメント／構造化照合記録なし':'構造化照合を確認できない記録（未検証）'),element('div','activity-body',event.text||''));
    return true;
  }
  const section=element('section','reference-audit');
  section.append(element('p','reference-audit-label','固定参照との構造化照合'),
    element('p','reference-audit-scope',`${archivedRun(run)?'保存時点':'記録時点'}の参照資料との一致です。一般辞書の正しさ・PMの意味理解・現在の承認や完了は確認しません。`),
    element('p','reference-audit-meta',`${audit.scope==='step'?'候補の監査':`正式報告の監査 · 担当ID ${audit.worker_id} · 報告版 ${audit.result_revision}`} · 世代 ${audit.generation} · 手順ID ${audit.workflow_id}`));
  const facts=element('ol','reference-audit-facts');facts.tabIndex=0;facts.dataset.focusKey=`reference-audit:${JSON.stringify([run.id,event.id])}`;
  facts.dataset.auditScrollKey=facts.dataset.focusKey;facts.setAttribute('aria-label','固定参照との照合記録。手番ごとの事実。');
  for(const fact of audit.facts) {
    const row=element('li','reference-audit-fact');
    row.append(element('p','reference-audit-step',`第${fact.step}手 · 担当 ${fact.participant_key} · 提出世代 ${fact.submission_generation}`),
      element('p','',`前の語（${fact.predecessor.kind==='seed'?'開始語':`第${fact.predecessor.step}手`}）：${fact.predecessor.value}`),
      element('p','',`必要な先頭文字：${fact.expected_head} → 実値：${fact.value}`),element('p','',`意味：${fact.meaning}`),
      element('p','reference-audit-source',`参照ID：${fact.reference.entry_id}\n項目 SHA-256：${fact.reference.entry_sha256}\n資料 SHA-256：${fact.reference.catalog_sha256}`));
    facts.appendChild(row);
  }
  section.appendChild(facts);
  const comment=element('section','reference-audit-comment');
  comment.append(element('p','audit-unverified','PMの判断・コメント（文章の正しさは未検証）'),element('div','activity-body',audit.comment.text||'コメントなし'));
  content.append(section,comment);return true;
}
function renderActivity(run) {
  const feed=$('activityFeed'),loading=Boolean(run)&&ui.compactState&&ui.loadedEventsRun!==run.id,retained=retainedTeamEvents(run),mail=event=>['mail','mail_consumed'].includes(event.kind);
  const events=retained.filter(event=>ui.activityFilter==='mail'?mail(event):ui.activityFilter==='selected'?mail(event)&&[event.from_agent_id,event.to_agent_id].includes(ui.selectedAgent):ui.activityFilter==='pair'?mail(event)&&((event.from_agent_id===ui.activityPair?.from&&event.to_agent_id===ui.activityPair?.to)||(event.from_agent_id===ui.activityPair?.to&&event.to_agent_id===ui.activityPair?.from)):true).reverse();
  const signature=JSON.stringify([run?.id,run?.archived,run?.read_only,run?.pm_agent_ids,run?.agent_ids,loading,ui.activityFilter,ui.activityPair,ui.selectedAgent,events]);if(signature===ui.activitySignature)return;ui.activitySignature=signature;
  for(const [id,filter] of [['activityAll','all'],['activityMail','mail'],['activitySelected','selected']])$(id).setAttribute('aria-pressed',String(ui.activityFilter===filter));
  setVisibleText($('activityScope'),`${ui.activityFilter==='pair'?'選択した二者の通信 · ':ui.activityFilter==='selected'?'選択担当の通信 · ':''}最新100イベント内 ${events.length} 件。保持範囲外の履歴は含みません。`);
  const scroll=ui.activityRun===run?.id?feed.scrollTop:0,auditScroll=new Map([...feed.querySelectorAll('[data-focus-key]')].filter(node=>node.dataset.auditScrollKey).map(node=>[node.dataset.auditScrollKey,node.scrollTop]));ui.activityRun=run?.id;feed.replaceChildren();feed.setAttribute('aria-busy',String(loading));
  if(loading){feed.appendChild(element('p','detail-loading','チームのメールと進捗を読み込み中…'));return;}
  if(!events.length){feed.appendChild(element('p','empty-small','この表示範囲に記録はありません。宛先IDのない過去のメールは「すべて」で確認できます。'));return;}
  events.forEach(event=>{const row=element('article','activity-item'),content=element('div');let title;
    if(mail(event))title=`${event.from||'エージェント'} → ${Array.isArray(event.to)?event.to.join(', '):event.to||'チーム'}`;
    else title=({spawn:'作業者が参加',question:'人への質問',error:'エラー',done:'作業完了',stopped:'作業を停止',tool:'ツール実行',collaboration_limit:'自動連携が上限に到達',reference_audit:'参照資料の監査記録',ordered_reviewed:'PMの監査記録',worker_report_review:'PMの監査記録'})[event.kind]||event.kind||'進捗';
    content.appendChild(element('div','activity-title',title));
    if(mail(event)) {
      const kind=({peer_message:'相互メール',worker_report:'作業者の報告',worker_notice:'作業者の通知',worker_error:'作業者のエラー通知'})[event.message_type]||'メール';
      const delivery=event.delivery_state==='context_consumed'?'会話へ取り込み済み':event.delivery_state==='queued'?'送信キューに受理（記録時点）':'配送状態は未記録';
      content.appendChild(element('p','mail-delivery',`${kind} · ${delivery}（理解・完了の確認ではありません）`));
      if(event.subject)content.appendChild(element('p','mail-subject',event.subject));
      const participants=element('div','mail-participants');
      for(const [label,id] of [['差出人',event.from_agent_id],['宛先',event.to_agent_id]]) {
        const agent=ui.state.agents.find(item=>item.id===id&&item.run_id===run?.id);if(!agent)continue;
        const button=element('button','button minor',`${label}: ${agent.name||agent.id}`);button.type='button';button.dataset.focusKey=`mail:${event.id}:${label}`;button.addEventListener('click',()=>selectAgent(id));participants.appendChild(button);
      }
      const sender=ui.state.agents.find(item=>item.id===event.from_agent_id&&item.run_id===run?.id);
      if(sender){const reply=element('button','button minor','差出人へ人の指示を入力');reply.type='button';reply.disabled=archivedRun(run)||archivedAgent(sender);reply.dataset.focusKey=`mail-reply:${event.id}`;reply.addEventListener('click',()=>focusHumanRecipient(sender.id));participants.appendChild(reply);}
      content.appendChild(participants);
    }
    if(!appendReferenceAudit(content,event,run))content.appendChild(element('div','activity-body',event.text||''));row.append(element('time','activity-time',localTime(event.at)),content);feed.appendChild(row);
  });
  for(const node of feed.querySelectorAll('[data-focus-key]'))if(node.dataset.auditScrollKey)node.scrollTop=auditScroll.get(node.dataset.auditScrollKey)||0;
  feed.scrollTop=scroll;
}
function preserveControlFocus(render,fallback=null) {
  const key=document.activeElement?.dataset.focusKey;
  render();
  if(key&&document.activeElement===document.body) {
    const replacement=[...document.querySelectorAll('[data-focus-key]')].find(node=>node.dataset.focusKey===key);
    (replacement||fallback?.())?.focus({preventScroll:true});
  }
}
function renderRun() { preserveControlFocus(renderRunContent); }
function sharedBudgetCount(run,key,fallback) {
  const value=run.budget?.[key];
  if(run.budget?.shared!==true||!value||![value.used,value.limit,value.remaining].every(Number.isSafeInteger)||value.used!==fallback||value.used<0||value.limit<1||value.remaining!==Math.max(0,value.limit-value.used))return fallback;
  return `${value.used} / ${value.limit}（残り ${value.remaining}）`;
}
function sharedBudgetMetrics(run) {
  const budget=run.budget,rows=[];
  if(budget?.shared!==true)return rows;
  const duration=value=>{const seconds=Math.floor(value);return `${Math.floor(seconds/60)}分${seconds%60}秒`;};
  const time=budget.time;
  if(time&&[time.used_seconds,time.limit_seconds,time.remaining_seconds].every(value=>typeof value==='number'&&Number.isFinite(value)&&value>=0)&&time.limit_seconds>0&&Math.abs(time.remaining_seconds-Math.max(0,time.limit_seconds-time.used_seconds))<0.01){
    rows.push(['実行時間（チーム共有）',`${duration(time.used_seconds)} / ${duration(time.limit_seconds)}（残り ${duration(time.remaining_seconds)}）`]);
  }
  if(typeof budget.observed_at==='number'&&Number.isFinite(budget.observed_at)&&budget.observed_at>0){
    const observed=new Date(budget.observed_at*1000);
    if(Number.isFinite(observed.getTime()))rows.push([archivedRun(run)?'予算の保存時点':'予算の観測時点',observed.toLocaleTimeString('ja-JP',{hour12:false})]);
  }
  return rows;
}
function runtimeStopMetrics(run) {
  const labels={human_stop:'人が停止',time_limit:'実行時間の上限',model_limit:'モデル呼び出し回数の上限',tool_limit:'ツール実行回数の上限',turn_limit:'担当のターン数上限',provider_timeout:'モデルAPIの応答待ちタイムアウト（自動再試行なし）',provider_output_limit:'モデル出力上限（未完了）'};
  // A run can mix ordinary models and Copilot. Its aggregate reason carries no retry count.
  if(run.pm_profile==='copilot-agent'||[run.pm_profiles,run.worker_profiles].some(ids=>Array.isArray(ids)&&ids.includes('copilot-agent')))
    labels.provider_timeout='モデルAPIの応答待ちタイムアウト';
  const reasons=Array.isArray(run.stop_reasons)?run.stop_reasons:[run.stop_reason];
  const values=[...new Set(reasons.filter(reason=>typeof reason==='string'&&Object.hasOwn(labels,reason)))].map(reason=>labels[reason]);
  return values.length?[['担当の停止理由',values.join(' / ')]]:[];
}
// Monitoring reads application observations only. It never dispatches work or
// treats an animated line, elapsed time, or a model's prose as completion.
function observedSeconds(value) { return typeof value==='number'&&Number.isFinite(value)&&value>=0?`${Math.floor(value)}秒`:'未記録'; }
const BRIDGE_RETRY_LABELS={
  submission_uncertain:'送信結果が不明',reply_unconfirmed:'回答を確認できませんでした',
  conversation_unavailable:'会話を開けませんでした',duplicate_in_progress:'先の要求を処理中',
  provider_timeout:'応答待ちタイムアウト'
};
function providerObservationLabel(agent) {
  const p=agent?.provider_observation;if(!p||p.schema_version!==1)return '';
  const labels={started:'呼び出し開始（通信段階は未観測）',queue_wait:'Local 受付待ち（キュー・GPU確認を含む）',admitted:'受付完了',response_wait:'API応答待ち',received:'応答受信',parse:'応答を検査中',completed:'応答処理完了',error:'呼び出しエラー',cancelled:'呼び出し取消',retry_wait:'設定済み再試行の待機'};
  if(!Object.hasOwn(labels,p.phase))return '';
  const archived=archivedAgent(agent)||p.history_only===true,parts=[archived?'保存時点':ui.networkConnected?'観測時点':'接続未確認・最後の観測',p.purpose==='compaction'?'文脈要約':'作業',labels[p.phase]];
  const bridge=p.admission_kind==='copilot',waiting=p.phase==='retry_wait';
  if(bridge&&p.phase==='queue_wait')parts[parts.length-1]='Copilot 受付待ち';
  if(bridge&&waiting)parts[parts.length-1]='Copilot の再送待ち';
  if(bridge&&['retry_wait','queue_wait','admitted','response_wait'].includes(p.phase)
     &&typeof p.bridge_reason==='string'&&Object.hasOwn(BRIDGE_RETRY_LABELS,p.bridge_reason)){
    parts.push(BRIDGE_RETRY_LABELS[p.bridge_reason]);
    const target=p.same_conversation===true?'同じ会話 ID で':'同じ要求で';
    parts.push(target+(p.phase==='response_wait'?'再確認中':'再確認予定'));
  }
  parts.push(`この段階 ${observedSeconds(p.phase_elapsed_seconds)}`);
  const limit=p.phase==='queue_wait'?p.queue_timeout_seconds:p.phase==='response_wait'?p.request_timeout_seconds:null;
  if(typeof limit==='number'&&Number.isFinite(limit)&&limit>0)parts.push(`上限 ${observedSeconds(limit)}`);
  // attempt counts HTTP posts, including the first. A wait precedes the next post.
  const resend=waiting?p.attempt:p.attempt-1;
  if(bridge&&Number.isSafeInteger(p.attempt)&&Number.isSafeInteger(p.attempt_limit)&&resend>0&&resend<p.attempt_limit)
    parts.push(`再送 ${resend}/${p.attempt_limit-1}`);
  else if(Number.isSafeInteger(p.attempt)&&p.attempt>1)parts.push(`試行 ${p.attempt}`);
  if(waiting&&Number.isFinite(p.retry_after_seconds)&&p.retry_after_seconds>0){
    // Only the observed elapsed time advances this value, even when offline or viewing history.
    if(!bridge)parts.push(`次の試行まで約 ${Math.ceil(p.retry_after_seconds)}秒`);
    else if(Number.isFinite(p.phase_elapsed_seconds)&&p.phase_elapsed_seconds>=0)
      parts.push(`再送まで約 ${Math.ceil(Math.max(0,p.retry_after_seconds-p.phase_elapsed_seconds))}秒`);
  }
  if(['error','cancelled'].includes(p.phase)&&['queue_wait','response_wait'].includes(p.previous_phase))parts.push(`${p.previous_phase==='queue_wait'?'直前の受付待ち':'直前の応答待ち'} ${observedSeconds(p.previous_phase_elapsed_seconds)}`);
  if(typeof p.observed_at==='number'&&Number.isFinite(p.observed_at))parts.push(localTime(p.observed_at));
  return parts.join(' · ');
}
function coordinationAgentLabel(agent) {
  const c=agent?.coordination;if(!c||c.schema_version!==1)return '';
  const labels={human_input:'人の回答待ち',error:'エラーを確認',inbox_pending:'新着入力の取込待ち',pm_review:'PMの候補監査待ち',turn:'他の担当の手番',submit:'本人の候補提出待ち',report_review:'PMの正式報告監査待ち',completed:'手順完了'};
  const reason=c.dependency?.reason,parts=[];
  if(c.participant_key)parts.push(`担当 ${c.participant_key}`);
  if(Number.isSafeInteger(c.step))parts.push(`第${c.step}手`);
  if(reason&&Object.hasOwn(labels,reason))parts.push(labels[reason]);
  if(c.history_only===true)parts.unshift('保存時点');
  return parts.join(' · ');
}
function workerDependencyLabel(agent) {
  const value=agent?.worker_dependencies;if(value===undefined)return '';
  const record=item=>item!==null&&typeof item==='object'&&!Array.isArray(item);
  const id=item=>typeof item==='string'&&item.trim().length>0&&item.length<=80&&!item.includes('\u0000');
  const ids=items=>Array.isArray(items)&&items.length<=16&&items.every(id)&&new Set(items).size===items.length;
  const prefix=archivedAgent(agent)?'保存時点の依存関係':ui.networkConnected?'取得した依存関係':'最後に取得した依存関係';
  if(!record(value)||!ids(value.depends_on)||!value.depends_on.length||!ids(value.blocked_by)||
     value.blocked_by.some(ident=>!value.depends_on.includes(ident))||typeof value.stale!=='boolean'||
     !record(value.accepted_revisions)||Object.entries(value.accepted_revisions).some(([ident,revision])=>
       !value.depends_on.includes(ident)||!Number.isSafeInteger(revision)||revision<1))return `${prefix}: 詳細を確認できません。`;
  const name=ident=>{const peer=ui.state.agents.find(item=>item.run_id===agent.run_id&&item.id===ident);return `${peer?.name||'担当未取得'} [${ident}]`;};
  const parts=[`${prefix}: ${value.depends_on.map(name).join('、')}`];
  if(value.blocked_by.length)parts.push(`前工程の承認待ち: ${value.blocked_by.map(name).join('、')}`);
  if(value.stale)parts.push(`前工程が変更されました。以前の成果は失効し、${agentHierarchy(agent)?.depth>=2?'直属親':'PM'}の明示的な再依頼が必要です。`);
  const accepted=Object.entries(value.accepted_revisions);
  if(accepted.length)parts.push('使用した承認版: '+accepted.map(([ident,revision])=>`${name(ident)} / ${revision}`).join('、'));
  return parts.join('\n');
}
function agentMonitorText(agent) { return [agentHierarchyLabel(agent),coordinationAgentLabel(agent),workerDependencyLabel(agent),providerObservationLabel(agent)].filter(Boolean).join('\n'); }
function mailLifecycles(events,runId) {
  const rows=new Map();
  for(const event of events) {
    if(event.run_id!==runId||!['mail','mail_consumed'].includes(event.kind)||typeof event.mail_id!=='string'||!event.mail_id||typeof event.from_agent_id!=='string'||typeof event.to_agent_id!=='string')continue;
    const key=JSON.stringify([runId,event.mail_id,event.from_agent_id,event.to_agent_id]);
    const row=rows.get(key)||{key,from:event.from_agent_id,to:event.to_agent_id,queued:null,consumed:null,latest:0};
    const at=typeof event.at==='number'&&Number.isFinite(event.at)&&event.at>0?event.at:null;
    if(event.kind==='mail'&&event.delivery_state==='queued')row.queued=at;
    if(event.kind==='mail_consumed'&&event.delivery_state==='context_consumed')row.consumed=at;
    row.latest=Math.max(row.latest,at||0);rows.set(key,row);
  }
  return [...rows.values()].sort((a,b)=>b.latest-a.latest).slice(0,20);
}
function mailLifecycleLabel(row) {
  const from=row.queued===null?'送信記録は保持範囲外':`送信 ${localTime(row.queued)}`;
  const to=row.consumed===null?'取込はこの範囲で未確認':`取込 ${localTime(row.consumed)}`;
  const delay=row.queued!==null&&row.consumed!==null&&row.consumed>=row.queued?`（間隔 ${observedSeconds(row.consumed-row.queued)}）`:'';
  return `${from} → ${to}${delay}`;
}
// For the human, in one place: the files that were asked for, the files that were saved (where, and by whom),
// how the review stands, and the tests. The same facts stand in sentences at the end of the coordinator's result.
const REVIEW_STATE_LABELS={waiting:'確認中（レビュー担当が保存済みのファイルを読んでいます）',pass:'合格',fix:'要修正（指摘あり）',unaddressed:'要修正（指摘が未対応のまま終了しました）',unclear:'判定の記載なし',skipped:'行われませんでした'};
function renderDeliverables(run) {
  const panel=$('deliverablesPanel');if(!panel)return;
  const text=value=>typeof value==='string'?value:'',list=value=>Array.isArray(value)?value:[];
  const expected=list(run?.output_check?.expected).filter(name=>typeof name==='string').slice(0,12),missing=new Set(list(run?.output_check?.missing));
  const files=list(run?.deliverables?.files).filter(file=>file&&typeof file==='object'&&text(file.name)).slice(-24);
  const reviewed=Object.hasOwn(REVIEW_STATE_LABELS,run?.deliverables?.review)?run.deliverables.review:'',review=reviewed==='fix'&&run.deliverables.unaddressed===true?'unaddressed':reviewed,resaved=list(run?.deliverables?.resaved).filter(name=>typeof name==='string').slice(0,12);
  const tests=testCheckLabel(run?.test_check);
  const signature=run?JSON.stringify([run.id,expected,[...missing],files,review,resaved,tests]):'';
  panel.hidden=!run||!(expected.length||files.length||review||tests);
  if(signature===ui.deliverablesSignature)return;ui.deliverablesSignature=signature;
  const content=$('deliverablesContent');content.replaceChildren();if(panel.hidden)return;
  const row=(label,...items)=>{const line=element('div','deliverable-row');line.append(element('strong','',label));const body=element('div','deliverable-items');body.append(...items);line.appendChild(body);content.appendChild(line);};
  if(expected.length)row('依頼されたファイル',...expected.map(name=>element('p',missing.has(name)?'deliverable missing':'deliverable saved',`${missing.has(name)?'未保存':'保存済み'}: ${name.slice(0,120)}`)));
  if(files.length)row('保存されたファイル',...files.map(file=>{
    const item=element('p','deliverable-file');item.append(element('span','deliverable-name',text(file.name).slice(0,120)),element('span','deliverable-by',text(file.by)?`（${text(file.by).slice(0,60)}）`:''));
    if(/\.pptx$/i.test(text(file.name))){const view=element('button','button minor deliverable-preview','プレビュー');view.type='button';view.dataset.focusKey=`slide-preview:${run.id}:${text(file.name)}`;view.addEventListener('click',()=>openSlidePreview(run.id,text(file.name)));item.appendChild(view);}
    item.appendChild(element('span','deliverable-path',text(file.path).slice(0,400)));return item;}));
  if(review)row('提出前のレビュー',element('p',`deliverable review-${review}`,REVIEW_STATE_LABELS[review]+(resaved.length?` · 指摘のあとに保存し直されたファイル: ${resaved.map(name=>name.slice(0,60)).join('、')}`:'')));
  if(tests)row('テスト',element('p','deliverable',tests));
}
// A picture of a saved deck, one slide at a time. The server draws it from the file; nothing is kept in the page
// but the slide being shown.
function openSlidePreview(runId,name) {
  ui.slidePreview={runId,name,slide:1,slides:0,generation:(ui.slidePreview?.generation||0)};
  $('slidePreviewTitle').textContent=`スライドのプレビュー: ${name.slice(0,80)}`;$('slidePreviewImage').hidden=true;$('slidePreviewImage').removeAttribute('src');
  if(!$('slidePreviewDialog').open)$('slidePreviewDialog').showModal();
  void loadSlidePreview();
}
async function loadSlidePreview() {
  const view=ui.slidePreview;if(!view)return;const generation=++view.generation,image=$('slidePreviewImage'),status=$('slidePreviewStatus');
  status.textContent='描いています…';$('slidePreviewPrev').disabled=$('slidePreviewNext').disabled=true;
  try {
    const result=await api(`/api/runs/${encodeURIComponent(view.runId)}/slide-picture?name=${encodeURIComponent(view.name)}&slide=${view.slide}&grid=${$('slidePreviewGrid').checked?1:0}`);
    if(ui.slidePreview!==view||generation!==view.generation)return;
    view.slides=Number.isInteger(result.slides)?result.slides:0;
    if(typeof result.png==='string'&&/^[A-Za-z0-9+/=]+$/.test(result.png)){image.src=`data:image/png;base64,${result.png}`;image.alt=`${view.name} の ${view.slide} 枚目`;image.hidden=false;}
    status.textContent=result.shapes_not_drawn?`描けなかった図形が ${result.shapes_not_drawn} 個あります。`:'';
  } catch(error) {
    if(ui.slidePreview!==view||generation!==view.generation)return;
    image.hidden=true;status.textContent=error.message||'プレビューを取得できませんでした。';
  }
  $('slidePreviewCount').textContent=view.slides?`${view.slide} / ${view.slides}`:'';
  $('slidePreviewPrev').disabled=view.slide<=1;$('slidePreviewNext').disabled=!view.slides||view.slide>=view.slides;
}
function stepSlidePreview(step) {
  const view=ui.slidePreview;if(!view||!view.slides)return;
  const next=Math.min(view.slides,Math.max(1,view.slide+step));if(next===view.slide)return;view.slide=next;void loadSlidePreview();
}
function renderCoordinationMonitor(run,agents) {
  const panel=$('coordinationMonitor');if(!panel)return;panel.hidden=!run;if(!run)return;
  const c=run.coordination,rows=mailLifecycles(retainedTeamEvents(run),run.id);
  const signature=JSON.stringify([run.id,faceStyle(run.id),run.archived,ui.networkConnected,c,agents.map(a=>[a.id,a.name,a.coordination,a.worker_dependencies,a.provider_observation]),rows]);
  if(signature===ui.monitorSignature)return;ui.monitorSignature=signature;
  const content=$('coordinationContent');content.replaceChildren();
  const name=id=>agents.find(a=>a.id===id)?.name||id||'未記録';
  const source=archivedRun(run)||c?.history_only?'保存時点の記録':ui.networkConnected?'':'接続が切れています（最後に取得した内容）';
  $('coordinationFreshness').textContent=source;
  if(c?.schema_version===1&&c.kind==='ordered_work') {
    const phase={ready:'候補提出待ち',pending_review:'PM監査待ち',complete:'全手を採用済み'}[c.phase]||'状態を確認';
    content.appendChild(element('p','coordination-phase',`${phase} · 採用 ${c.accepted_steps} / ${c.total_steps} 手${c.step!==null?` · 第${c.step}手`:''}`));
    if(c.current_actor_id)content.appendChild(element('p','small',`現在の担当: ${name(c.current_actor_id)}`));
    if(c.pending)content.appendChild(element('p','coordination-candidate',`監査対象: ${c.pending.value}\n${c.pending.summary}${c.pending.summary_truncated?'…（抜粋）':''}\n${c.pending.semantic_status==='reference_matched'?'固定参照に一致（一般的な意味の正しさを保証しません）':'意味はPMによる確認が必要です'}`));
    content.appendChild(element('p','small muted',`訂正 ${c.corrections?.revisions??0} · 巻き戻し ${c.corrections?.rollbacks??0} · PM完了 ${c.pm_completion?.completed===true?'受理済み':'未確認'}`));
    const reports=Array.isArray(c.reports)?c.reports:[];
    for(const report of reports.slice(0,16))content.appendChild(element('p','report-monitor',`${name(report.agent_id)} · 現在版 ${report.current_revision} · 正式報告 ${report.formal_revision??'なし'} · 配送 ${report.delivered_revision??'未確認'} · 取込 ${report.consumed_revision??'未確認'} · PM承認 ${report.accepted_current?'現在版を承認':'未完了'}`));
  }
  const crew=element('div','monitor-crew');
  for(const agent of agents) {
    const text=agentMonitorText(agent);if(!text)continue;
    const card=element('button','monitor-agent');card.type='button';card.dataset.focusKey=`monitor-agent:${run.id}:${agent.id}`;
    card.append(agentFaceSvg(agent),element('strong','',workerDisplayName(agent)),element('span','',text));card.addEventListener('click',()=>selectAgent(agent.id));crew.appendChild(card);
  }
  content.appendChild(crew);
  const mail=$('mailLifecycleList');mail.replaceChildren();
  for(const row of rows) {
    const button=element('button','mail-lifecycle');button.type='button';button.dataset.focusKey=`lifecycle:${row.key}`;
    button.append(element('strong','',`${name(row.from)} → ${name(row.to)}`),element('span','',mailLifecycleLabel(row)));
    button.addEventListener('click',()=>selectMailPair(row.from,row.to));mail.appendChild(button);
  }
  if(!rows.length)mail.appendChild(element('p','small muted','この表示範囲に配送記録はありません。'));
}
function renderRunContent() {
  reconcileTaskReuse();syncTaskReuseControl();
  const run=getRun();renderArchiveNotice(run);$('workEmpty').hidden=Boolean(run);$('runOverview').hidden=!run;document.querySelector('.conversation-panel').hidden=!run;$('networkWorkspace').hidden=!run;renderWorkBoard(run);
  const agents=ui.state.agents.filter(agent=>agent.run_id===run?.id),questions=questionEntries();renderQuestionSummary(questions);renderApprovalSummary();renderMessageInputSummary();renderDeliverables(run);renderCoordinationMonitor(run,agents);renderFormation(run);
  $('rosterHeading').textContent=ui.needsOnly?'質問':'担当';
  $('rosterScope').textContent=ui.needsOnly?'全チーム · チームの開始順。開くだけでは回答・再開しません。':run?`表示中のチーム · ${shortRunId(run)}`:'選択したチームの担当者';
  $('agentSearchLabel').textContent=ui.needsOnly?'全チームの質問・依頼・担当者を検索':'エージェントを検索';
  $('agentSearch').placeholder=ui.needsOnly?'質問・チームの依頼・担当者で検索':'エージェント・担当で検索';
  $('agentCards').classList.toggle('question-list',Boolean(ui.needsOnly));
  if(ui.needsOnly)renderQuestions(questions);else renderAgents(agents);
  renderCrewSummary(agents);
  if(!run){renderTeamMap(agents);renderAgentTabs(agents);renderConversation(null);renderActivity(null);return;}
  $('activeRunTitle').textContent=`表示中のチーム · ${shortRunId(run)}`;$('activeRunStatus').className='status-badge '+(archivedRun(run)?'archived':Object.hasOwn(STATUS_LABELS,run.status)?run.status:'');$('activeRunStatus').textContent=stateLabel(run);$('activeRunTask').textContent=run.task||'';
  const collaborationBlocked=!archivedRun(run)&&run.collaboration_limit_reached===true;
  $('collaborationLimitNotice').hidden=!collaborationBlocked;
  $('collaborationLimitNotice').textContent=collaborationBlocked?'自動連携が上限に達したため、新しい委任・メール・完了通知を停止しました。この連携上限だけでは、開始済み・待機中の作業は停止しません。停止したチームは再開できません。上限を変更して続ける場合は、作業の停止後に設定を保存し、新しい作業を開始してください。追加の指示や回答では回数はリセットされません。':'';
  $('stopRun').disabled=!canStopRun(run);
  const metricValues=[['自動連携',`${run.auto_collaborations??0} / ${run.max_auto_collaborations??24}`],[run.budget?.shared===true?'モデル呼び出し（チーム共有）':'モデル呼び出し',sharedBudgetCount(run,'model_calls',run.model_calls||0)],[run.budget?.shared===true?'ツール実行（チーム共有）':'ツール実行',sharedBudgetCount(run,'tool_calls',run.tool_calls||0)],...sharedBudgetMetrics(run),...runtimeStopMetrics(run),['作業者の上限',run.max_workers||0],['PMの分担方針',run.adaptive_team===true?'自動編成（手動方針は未使用）':delegationLabel(run.delegation_level)],['委任深さ上限',delegationDepthLabel(run.max_delegation_depth)],['PMごとの委任人数',run.adaptive_team===true?'自動編成では未使用':Number.isInteger(run.workers_per_pm)?`${run.workers_per_pm} 人${run.delegation_level===0?'（未使用）':''}`:'未記録'],...(Object.hasOwn(APPROVAL_MODE_LABELS,run.approval_mode)?[['操作の承認',APPROVAL_MODE_LABELS[run.approval_mode]]]:[]),...(typeof run.review==='boolean'&&run.adaptive_team!==true?[['提出前のレビュー',run.review?'あり（レビュー担当が成果物を確認）':'なし（この作業では省略）']]:[]),...(run.python===true?[['Python の実行','この作業で許可']]:[]),...(run.browser_operation===true?[['ブラウザ内の操作','この作業で許可（ページを開く・クリック・入力）']]:[]),...(run.persona===true?[['担当の口調','顔のキャラクターに合わせる（言い回しだけ）']]:[]),...(run.screen_view===true?[['画面の閲覧','この作業で許可（撮るたびに承認。操作はしない）']]:[]),...(run.browser_fetch===true?[['ブラウザ操作','この作業で許可（拒否されたとき、画面に表示して1回だけ試す）']]:[]),...(testCheckLabel(run.test_check)?[['テストの実行',testCheckLabel(run.test_check)]]:[]),...(outputCheckLabel(run.output_check)?[['依頼されたファイル',outputCheckLabel(run.output_check)]]:[]),...(searchUseLabel(run.search_use)?[['Web の利用',searchUseLabel(run.search_use)]]:[]),...(Number.isInteger(run.turn_work?.total)?[['手番',`${run.turn_work.done??0} / ${run.turn_work.total}${run.turn_work.status==='complete'?'（終了）':run.turn_work.current?` · 次は ${String(run.turn_work.current).slice(0,24)}`:''}`]]:[])],metricSignature=JSON.stringify([run.id,metricValues]);
  if(metricSignature!==ui.metricSignature){ui.metricSignature=metricSignature;const metrics=$('runMetrics');metrics.replaceChildren();for(const [label,value] of metricValues){const metric=element('span','metric',label);metric.appendChild(element('b','',value));metrics.appendChild(metric);}}
  renderTeamMap(agents);renderAgentTabs(agents);renderConversation(getAgent());renderActivity(run);
}
function resourceLabel(resources,gpuIndex=0) {
  if(!resources||!Object.keys(resources).length)return 'リソース情報なし';
  const local=resources.local||resources,parts=[];
  if(local.active!==undefined)parts.push(`ローカルモデル 実行中 ${local.active}`);
  if(local.queued!==undefined)parts.push(`待ち ${local.queued}`);
  const gpu=resources.gpu||local.gpu||(local.gpu_readings||[]).find(row=>row.index===gpuIndex);
  if(gpu){const used=gpu.used_mb??gpu.used_memory_mb;if(used!==undefined)parts.push(`VRAM ${used} MB`);if(gpu.utilization_percent!==undefined)parts.push(`GPU ${gpu.utilization_percent}%`);}
  return parts.join(' · ')||'リソース情報を取得済み';
}
function renderState() {
  // Reconcile before automatic initial selection can change the navigation epoch.
  reconcileStartedRun();
  const pinned=NETWORK_POPOUT&&!ui.networkPopoutApplied&&ui.state.runs.some(run=>run.id===NETWORK_POPOUT.run)?NETWORK_POPOUT.run:null;
  if(pinned)ui.networkPopoutApplied=true;
  const runId=pinned||(ui.state.runs.some(run=>run.id===ui.selectedRun)?ui.selectedRun:ui.state.runs.at(-1)?.id||null),agents=ui.state.agents.filter(agent=>agent.run_id===runId);
  const agentId=agents.some(agent=>agent.id===ui.selectedAgent)?ui.selectedAgent:agents.find(rootPMAgent)?.id||agents[0]?.id||null;
  changeSelection(runId,agentId);
  const popoutLink=$('networkOpenTab');if(popoutLink)popoutLink.href=networkPopoutHref(runId);
  preserveControlFocus(()=>{renderRunList();renderRun();renderMemoProposals();});setSettingsLock();$('resourceSummary').textContent=resourceLabel(ui.state.resources,ui.config?.local?.gpu_index||0);
}
function selectedStatePath(selection) {
  const query=new URLSearchParams({view:'selected'});
  if(selection.run)query.set('run_id',selection.run);
  if(selection.run&&selection.agent)query.set('agent_id',selection.agent);
  return '/api/state?'+query.toString();
}
function applyState(state,request) {
  acceptServerInstance(state);
  const compact=Object.hasOwn(state,'selection'),selection=state.selection;
  // Legacy full-state fixtures remain supported; compact detail must name its exact request owner.
  if(compact&&(!selection||selection.run_id!==request.run||selection.agent_id!==request.agent||selection.detail_loaded!==Boolean(request.agent)))throw new Error('選択した詳細の応答を確認できませんでした。');
  const next={...state,runs:Array.isArray(state.runs)?state.runs:[],agents:Array.isArray(state.agents)?state.agents:[],events:Array.isArray(state.events)?state.events:[],resources:state.resources||{}};
  if(compact&&request.agent&&!next.agents.some(agent=>agent.run_id===request.run&&agent.id===request.agent&&['logs','results','output_receipts'].every(key=>Array.isArray(agent[key]))))throw new Error('選択した詳細の応答を確認できませんでした。');
  if(Number.isSafeInteger(state.redaction_revision)&&state.redaction_revision>=0){
    if(ui.boardRedactionRevision!==null&&state.redaction_revision<ui.boardRedactionRevision)throw new Error('公開内容の更新前の応答を受信しました。再取得します。');
    if(ui.boardRedactionRevision!==state.redaction_revision)invalidateWorkBoardContent();
    ui.boardRedactionRevision=state.redaction_revision;
  }
  ui.state=next;ui.compactState=compact;ui.detailError=false;ui.networkPreviewReady=true;acceptHistoryStorage(state);
  if(Object.hasOwn(state,'copilot_agent_status')){
    const changed=JSON.stringify(ui.copilotAgentStatus)!==JSON.stringify(state.copilot_agent_status);
    ui.copilotAgentStatus=state.copilot_agent_status;renderCopilotStatus();
    if(changed){ui.preflightKey='';schedulePreflight();}
  }
  ui.loadedDetail=compact&&selection.detail_loaded?{...request}:null;ui.loadedEventsRun=compact?request.run:null;
}
async function pollState(fresh=false) {
  if(!ui.authenticated)return;
  if(ui.polling){await ui.pollPromise;if(fresh)return pollState();return;}
  ui.polling=true;ui.pollPromise=(async()=>{
    try {
      do {
        ui.pollAgain=false;
        const request={run:ui.selectedRun,agent:ui.selectedAgent,generation:ui.selectionGeneration};
        try {
          const state=await api(selectedStatePath(request));
          if(request.generation!==ui.selectionGeneration){ui.pollAgain=true;continue;}
          applyState(state,request);renderState();setConnection(true,'Workbench 接続中');
        } catch(error) {
          if(request.generation!==ui.selectionGeneration){ui.pollAgain=true;continue;}
          // A programming error while drawing the state is not a connection problem: leave a trace for diagnosis.
          if(error instanceof TypeError||error instanceof ReferenceError||error instanceof RangeError)console.error('[workbench] state update failed',error?.stack||String(error));
          if(error.code==='redaction_capacity')hideWorkBoardAfterRedactionFailure();
          setConnection(false,'接続を確認してください');ui.detailError=true;renderConversation(getAgent());if(!ui.authenticated)notice(errorText(error),true);
        }
        // Initial summary or a removed selection can choose the latest run/root during renderState.
        if(request.generation!==ui.selectionGeneration)ui.pollAgain=true;
      } while(ui.pollAgain&&ui.authenticated);
    } finally {ui.polling=false;}
  })();return ui.pollPromise;
}
// A receipt belongs to one live server and one revision of a draft. It contains
// neither the text nor the request body. An explicit retry of an unchanged
// submission uses its original ID. A lookup can never start or enqueue work.
function currentReceipt(agentId=null) {
  const item=ui.unconfirmed.get(agentId);
  if(!item||item.instance!==ui.instanceId)return null;
  if(agentId===null)return item.draft===ui.taskDraftGeneration?item:null;
  return item.draft===ui.draftRevisions.get(agentId)&&item.question===ui.draftQuestions.get(agentId)?item:null;
}
function prepareOperation(action,agentId=null) {
  if(!ui.instanceId||!globalThis.crypto?.randomUUID)return {};
  const item=currentReceipt(agentId)||{operationId:globalThis.crypto.randomUUID(),instance:ui.instanceId,
    agent:agentId,run:action.run,draft:agentId===null?action.draftGeneration:action.draft,question:action.question};
  action.receipt=item;
  return {headers:{'X-Workbench-Operation':item.operationId}};
}
function rememberUnconfirmed(action,error) {
  const item=action.receipt;
  if(!item||ui.instanceId!==item.instance)return;
  if(error.outcomeUnknown||['operation_pending','operation_uncertain'].includes(error.code)){
    ui.unconfirmed.set(item.agent,item);
    if(!currentReceipt(item.agent))ui.unconfirmed.delete(item.agent);
  }
}
function renderReceiptButton(agentId=null) {
  const button=$(agentId===null?'checkStartReceipt':'checkMessageReceipt');
  if(!button)return;
  const item=currentReceipt(agentId);
  button.hidden=!item;
  button.disabled=Boolean(item?.checking||(agentId===null?ui.startingRun:ui.busyMessage));
  const label=item?.checking?'受付を照会中…':'再送せずに受付を確認';
  if(button.textContent!==label)button.textContent=label;
}
function startAction() {
  return {navigationGeneration:ui.navigationGeneration,dialogGeneration:ui.taskDialogGeneration,
    draftGeneration:ui.taskDraftGeneration,workspaceGeneration:ui.workspaceGeneration,noticeGeneration:ui.noticeGeneration,runId:null};
}
async function confirmStart(action,id) {
  action.runId=id;
  if(ownsTaskDialog(action)&&$('screenViewAllow'))$('screenViewAllow').checked=false;
  showPendingStart();
  actionNotice(action,acceptedStartText(action));reconcileStartedRun();await pollState(true);
}
async function checkOperationReceipt(kind) {
  const start=kind==='start',agentId=start?null:ui.selectedAgent;
  if(!start&&!agentId)return;
  const item=currentReceipt(agentId);
  if(!item||item.checking||(start?ui.startingRun:ui.busyMessage))return;
  const action=start?startAction():null,selection=ui.selectionGeneration;
  const owns=()=>currentReceipt(agentId)===item&&(start?ownsTaskDialog(action):
    ui.selectedAgent===agentId&&ui.selectedRun===item.run&&ui.selectionGeneration===selection);
  const status=$(start?'runFormStatus':'messageStatus');
  item.checking=true;renderReceiptButton(agentId);
  try {
    const result=await api('/api/operations/'+item.operationId,{headers:{'X-Workbench-Instance':item.instance}});
    if(!owns())return;
    if(result?.ok!==true||result.instance_id!==item.instance||result.operation_id!==item.operationId)
      throw new Error();
    if(result.status!=='accepted'){
      const pending=result.status==='pending';
      inlineStatus(status,pending?'受付処理中です。しばらくしてからもう一度確認してください。':
        '受付済みか確認できませんでした。再送していません。実行一覧や作業ログも確認してください。',!pending);
      return;
    }
    if(result.kind!==kind||typeof result.run_id!=='string'||!result.run_id||
       (!start&&(result.run_id!==item.run||result.agent_id!==agentId)))throw new Error();
    if(start){
      ui.unconfirmed.delete(null);
      ui.startOperation=action;ui.startingRun=true;syncStartControl();
      await confirmStart(action,result.run_id);
    }else{
      // A question can close before its acknowledgement arrives. Never clear
      // an answer now associated with a different question.
      if(questionReplyTarget(getAgent())!==item.question||ui.drafts.get(agentId)!==$('messageInput').value){
        inlineStatus(status,'先ほどの送信は受付済みです。質問や入力が変わったため下書きを残しました。');
        return;
      }
      ui.unconfirmed.delete(agentId);
      ui.drafts.delete(agentId);ui.draftQuestions.delete(agentId);$('messageInput').value='';
      inlineStatus(status,'受付済みです。追加の送信はしていません。');
      renderMessageInputPresence();renderConversation(getAgent());await pollState(true);
    }
  }catch(_){
    if(owns())inlineStatus(status,'受付結果を確認できませんでした。入力はそのままで、再送していません。',true);
  }finally{
    item.checking=false;
    if(start||ui.selectedAgent===agentId)renderReceiptButton(agentId);
  }
}
async function initialize() {
  applyTaskOrchestrationDefaults();
  $('enableQuestionNotifications').addEventListener('click',requestQuestionNotificationPermission);
  $('openQuestionNotice').addEventListener('click',()=>{if($('taskDialog').open||$('settingsDialog').open)return;const entry=questionEntries()[0];if(entry)openQuestion(entry.agent.id);});
  renderQuestionNotice(questionEntries());
  initializeNetworkControls();
  initializeLayout();
  $('progressView').addEventListener('click',()=>setCockpitView('progress'));
  // The manner the faces are drawn in, for as long as this page is open: one of the three, or whatever goes with each piece of work.
  $('faceStyleSelect').addEventListener('change',event=>{ui.faceStyle=faceStyles().includes(event.target.value)?event.target.value:'';renderCastSummary();renderRun();void saveFacePreferences();});
  // The anime pictures are used only while this is ticked (it starts unticked): then they join the manners that go with
  // each piece of work, and can be chosen. Unticked again, a choice of anime goes back to "whatever goes with the work".
  fillPmFaceChoices();
  bindWorkerCast();
  $('pmFaceSelect')?.addEventListener('change',event=>{
    if(ui.workerCast?.some(row=>row.face===event.target.value)){event.target.value=ui.pmFace||'';return;}
    ui.pmFace=FACES.some(face=>face.id===event.target.value)?event.target.value:'';
    schedulePreflight();void saveFacePreferences();
  });
  $('faceAnimeAllow').addEventListener('change',event=>{
    ui.faceAnime=event.target.checked===true;const select=$('faceStyleSelect'),anime=select.querySelector('option[value="anime"]');
    if(anime)anime.disabled=!ui.faceAnime;
    if(!ui.faceAnime&&(ui.faceStyle==='anime'||select.value==='anime')){ui.faceStyle='';select.value='auto';}
    renderCastSummary();renderRun();void saveFacePreferences();
  });
  $('networkView').addEventListener('click',()=>setCockpitView('network'));
  $('networkOpenWindow')?.addEventListener('click',openNetworkWindow);
  if(NETWORK_POPOUT){ui.cockpitView='network';document.querySelector('.app-shell').dataset.cockpitView='network';$('progressView').setAttribute('aria-pressed','false');$('networkView').setAttribute('aria-pressed','true');document.documentElement.dataset.layout='network-popout';document.title='Mission Network · Workbench';}
  $('boardView').addEventListener('click',()=>setCockpitView('board'));
  $('workBoardForm').addEventListener('submit',event=>{event.preventDefault();void submitWorkBoardPost();});
  $('workBoardInput').addEventListener('input',event=>{saveWorkBoardDraft(event);renderWorkBoardControls(getRun());});
  $('workBoardInput').addEventListener('compositionstart',()=>{ui.boardComposingRun=ui.boardOwner;saveWorkBoardDraft({type:'input'});});
  $('workBoardInput').addEventListener('compositionend',()=>{saveWorkBoardDraft({type:'input'});ui.boardComposingRun=null;renderWorkBoardControls(getRun());});
  $('workBoardFeed').addEventListener('scroll',()=>{rememberWorkBoardView();renderWorkBoardUnread(getRun());});
  $('workBoardNew').addEventListener('click',()=>{const run=getRun();if(!run)return;const board=workBoardState(run.id);board.view.atBottom=true;$('workBoardFeed').scrollTop=$('workBoardFeed').scrollHeight;rememberWorkBoardView();renderWorkBoardUnread(run);});
  $('workBoardReload').addEventListener('click',()=>{const run=getRun();if(run)void loadWorkBoard(run,true);});
  $('workBoardCancelReply').addEventListener('click',()=>{const run=getRun();if(!run||ui.boardOwner!==run.id)return;const board=workBoardState(run.id);board.draft.reply_to=null;board.draft.revision++;renderWorkBoardControls(run);$('workBoardInput').focus();});
  $('workBoardRetry').addEventListener('click',()=>{const run=getRun();if(run)void submitWorkBoardPost(true);});
  $('inspectorView').addEventListener('click',()=>setCockpitView('inspector'));
  for(const [id,filter] of [['activityAll','all'],['activityMail','mail'],['activitySelected','selected']])$(id).addEventListener('click',()=>{ui.activityFilter=filter;renderActivity(getRun());});
  $('inspectAgentMail').addEventListener('click',()=>{ui.activityFilter='selected';setCockpitView('progress');renderActivity(getRun());$('activityTitle').focus({preventScroll:true});});
  $('resultSelection').addEventListener('change',()=>{ui.outputSelections.set(outputOwner(),$('resultSelection').value);renderResults(getAgent());$('resultText').scrollTop=0;});
  $('copyResult').addEventListener('click',copySelectedOutput);$('restoreReceipt').addEventListener('click',restoreSelectedReceipt);$('stopAgent').addEventListener('click',stopSelectedAgent);$('exportResult').addEventListener('click',exportSelectedOutput);
  $('navWork').addEventListener('click',()=>showView('work'));$('navSettings').addEventListener('click',openSettings);
  $('startRun').addEventListener('pointerdown',event=>{if(event.isPrimary)ui.startPointerActive=true;});
  window.addEventListener('pointerup',releaseStartPointer);
  window.addEventListener('pointercancel',releaseStartPointer);
  window.addEventListener('blur',releaseStartPointer);
  $('runForm').addEventListener('input',event=>{trackTaskDraft(event);syncStartControl();schedulePreflight();});
  $('runForm').addEventListener('change',event=>{trackTaskDraft(event);syncStartControl();schedulePreflight();});
  $('addPM').addEventListener('click',addPM);
  $('useOrchestrationDefaults').addEventListener('click',()=>{applyTaskOrchestrationDefaults();ui.taskOrchestrationInitialized=true;trackTaskDraft({type:'change'});syncStartControl();schedulePreflight();});
  $('taskDialog').addEventListener('close',()=>{ui.taskDialogGeneration++;clearTaskReuse();releaseStartPointer();ui.preflightKey='';ui.preflightRequest++;clearTimeout(ui.preflightTimer);});
  $('settingsDialog').addEventListener('close',()=>{ui.workspaceGeneration++;clearCredentialInputs();invalidateSkillsCatalog();if(ui.settingsSaving)inlineStatus($('settingsStatus'),'設定を送信しました。閉じても保存要求は取り消されません。必要なら応答後に保存済み設定を読み直してください。');for(const control of credentialControls())if(ui.credentialOperations.has(control.id)){control.status.textContent='キーの更新結果は未確認です。保存済み設定を読み直しても、キー設定の有無だけでは今回の更新を確認できません。';if(control.result!==control.status)inlineStatus(control.result,'');}invalidateDiagnostics();schedulePreflight();});
  $('reloadSkills').addEventListener('click',reloadSkills);
  $('discardSettings').addEventListener('click',discardSettings);
  $('reconnectCopilotAgent').addEventListener('click',reconnectCopilotAgent);
  $('preflightSettings').addEventListener('click',()=>{setBriefOpen(false);openSettings();});
  $('toggleBrief').addEventListener('click',()=>setBriefOpen(false));
  $('reuseTask').addEventListener('click',beginTaskReuse);
  $('replaceTaskDraft').addEventListener('click',replaceTaskDraft);
  $('keepTaskDraft').addEventListener('click',keepTaskDraft);
  $('taskReusePreview').addEventListener('keydown',scrollTaskReusePreview);
  for(const id of ['newRun','launchTask','emptyNewRun'])$(id).addEventListener('click',()=>setBriefOpen(true));
  $('emptySettings').addEventListener('click',openSettings);
  $('closeSettings').addEventListener('click',()=>showView('work'));
  $('agentSearch').addEventListener('input',()=>renderRun());
  $('needsYou').addEventListener('click',toggleQuestionView);
  $('nextMessageInput').addEventListener('click',openNextMessageInput);
  document.addEventListener('keydown',revealAgentCardAfterTab);
  for(const id of ['taskDialog','settingsDialog','memoProposalDialog']) { const dialog=$(id);dialog.addEventListener('click',event=>{if(event.target!==dialog)return;const rect=dialog.getBoundingClientRect();if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close();}); }
  window.addEventListener('popstate',()=>{setBriefOpen(false);showView('work');});
  $('exportSettings').addEventListener('click',exportSettings);
  $('importSettings').addEventListener('click',()=>{if(!settingsTransferBlocked())$('settingsImportFile').click();});
  $('settingsImportFile').addEventListener('change',event=>{const file=event.target.files?.[0];event.target.value='';return importSettingsFile(file);});
  $('settingsForm').addEventListener('input',event=>{if(event.target.dataset.memo==='true'){renderMemoControls();return;}if(event.target.type!=='password'&&event.target.dataset.credential!=='true'&&event.target.id!=='settingsImportFile')markSettingsDirty();});
  $('settingsForm').addEventListener('change',event=>{if(event.target.dataset.memo==='true')return;if(event.target.type!=='password'&&event.target.dataset.credential!=='true'&&event.target.id!=='settingsImportFile')markSettingsDirty();});
  $('saveMemo').addEventListener('click',saveMemo);
  $('approveAction').addEventListener('click',()=>decideApproval('approve'));$('rejectAction').addEventListener('click',()=>decideApproval('reject'));
  $('approvalFileInput').addEventListener('change',()=>renderApproval(getAgent()));$('approvalFileSend').addEventListener('click',()=>void sendApprovalFile());
  $('approvalQueue').addEventListener('click',openNextApproval);
  $('memoProposalNotice').addEventListener('click',openMemoProposals);$('closeMemoProposals').addEventListener('click',()=>$('memoProposalDialog').close());
  $('closeSlidePreview').addEventListener('click',()=>$('slidePreviewDialog').close());$('slidePreviewPrev').addEventListener('click',()=>stepSlidePreview(-1));$('slidePreviewNext').addEventListener('click',()=>stepSlidePreview(1));$('slidePreviewGrid').addEventListener('change',()=>void loadSlidePreview());
  $('slidePreviewDialog').addEventListener('keydown',event=>{if(event.key==='ArrowLeft'){event.preventDefault();stepSlidePreview(-1);}else if(event.key==='ArrowRight'){event.preventDefault();stepSlidePreview(1);}});
  $('slidePreviewDialog').addEventListener('close',()=>{ui.slidePreview=null;$('slidePreviewImage').removeAttribute('src');$('slidePreviewImage').hidden=true;});
  $('historySearchForm').addEventListener('submit',searchHistory);
  $('settingsForm').addEventListener('invalid',event=>{const card=event.target.closest('.profile-editor');if(card&&card.querySelector('.profile-content').hidden)card.querySelector('[data-readonly]').click();},true);
  $('addProfile').addEventListener('click',()=>{const indexes=[...$('profilesEditor').children].map(node=>Number(node.dataset.index));const index=Math.max(-1,...indexes)+1;appendProfile({id:`profile-${index+1}`,label:'新しいプロファイル',kind:'local',base_url:'http://127.0.0.1:11434/v1',model:'',api_key_env:'',proxy_url:'',enabled:true,request_timeout_seconds:180,context_window_tokens:0},index,true,false);refreshFallbackChoices();markSettingsDirty();});
  $('settingsForm').addEventListener('submit',saveSettings);
  $('checkStartReceipt').addEventListener('click',()=>checkOperationReceipt('start'));
  $('checkMessageReceipt').addEventListener('click',()=>checkOperationReceipt('message'));
  $('runForm').addEventListener('submit',async event=>{
    event.preventDefault();const task=$('taskInput').value;if(!task.trim()||ui.startingRun||ui.taskReuseCandidate)return;
    const delegationIssue=taskOrchestrationIssue();if(delegationIssue){inlineStatus($('runFormStatus'),delegationIssue,true);return;}
    const workerProfiles=[...$('workerProfiles').querySelectorAll('input:checked')].map(input=>input.value);
    if(!workerProfiles.length&&Number($('maxWorkers').value)>0){inlineStatus($('runFormStatus'),'作業者に使ってよいプロファイルを1つ以上選んでください。',true);return;}
    trackTaskDraft();notice('');
    if(currentReceipt()?.checking)return;
    const action=startAction();
    ui.startOperation=action;ui.startingRun=true;syncStartControl();inlineStatus($('runFormStatus'),'チームを準備しています…');
    try {
      const response=await api('/api/runs',{method:'POST',body:runPayload(),...prepareOperation(action)});
      if(ui.startOperation!==action)return;
      const id=response.run?.id||response.id||response.run_id;
      if(typeof id!=='string'||!id){const failure=new Error('開始応答の実行 ID を確認できませんでした。');failure.outcomeUnknown=true;throw failure;}
      ui.unconfirmed.delete(null);
      await confirmStart(action,id);
    }catch(error){
      if(ui.startOperation!==action)return;
      if(!action.runId)rememberUnconfirmed(action,error);
      const message=errorText(error)+(error.outcomeUnknown?' 開始したかどうかは未確認です。'+(currentReceipt()?'下のボタンで受付結果を確認できます。':'実行一覧と接続状態を確認してから、再送信が必要か判断してください。'):'');
      if($('taskDialog').open)inlineStatus($('runFormStatus'),(ownsTaskDialog(action)?'':'以前に送信した開始要求: ')+message+(ownsTaskDialog(action)?'':' 現在の下書きは送信していません。'),true);
      actionNotice(action,'送信した開始要求: '+message,true);
      if(ui.startOperation===action){ui.startOperation=null;ui.startingRun=false;}
    }finally{syncStartControl();}
  });
  $('stopRun').addEventListener('click',async()=>{
    const run=getRun();if(!canStopRun(run))return;notice('');const action={noticeGeneration:ui.noticeGeneration};
    ui.stoppingRuns.set(run.id,action);renderRun();
    try{await api(`/api/runs/${encodeURIComponent(run.id)}/stop`,{method:'POST',body:{}});await pollState(true);actionNotice(action,`作業 ${run.id} の停止を受け付けました。現在の状態は実行一覧で確認できます。`);}
    catch(error){actionNotice(action,`作業 ${run.id} の停止要求: ${errorText(error)}`,true);}
    finally{if(ui.stoppingRuns.get(run.id)===action)ui.stoppingRuns.delete(run.id);renderRun();}
  });
  $('messageInput').addEventListener('input',saveAgentDraft);
  $('messageForm').addEventListener('submit',async event=>{
    event.preventDefault();const agent=getAgent(),text=$('messageInput').value;
    if(!agent||archivedRun(getRun())||archivedAgent(agent)||!text.trim()||ui.busyMessage||agent.message_eligibility?.allowed!==true||['stopping','stopped'].includes(getRun()?.status))return;
    saveAgentDraft();const questionId=ui.draftQuestions.get(agent.id);
    if(questionId===undefined||staleQuestionDraft(agent)){renderConversation(agent);inlineStatus($('messageStatus'),'質問が終了・変更されたか、識別情報を確認できません。下書きを保持しました。',true);return;}
    const action={agent:agent.id,run:agent.run_id,selection:ui.selectionGeneration,draft:ui.draftRevisions.get(agent.id),instance:ui.instanceId,question:questionId};
    const currentTarget=()=>questionReplyTarget(ui.state.agents.find(item=>item.id===action.agent&&item.run_id===action.run))===action.question;
    const owns=()=>ui.messageOperation===action&&ui.instanceId===action.instance&&ui.selectedAgent===action.agent&&ui.selectedRun===action.run&&ui.selectionGeneration===action.selection&&ui.draftRevisions.get(action.agent)===action.draft&&currentTarget();
    const unchanged=()=>ui.messageOperation===action&&ui.instanceId===action.instance&&ui.draftRevisions.get(action.agent)===action.draft&&ui.drafts.get(agent.id)===text&&ui.draftQuestions.get(agent.id)===action.question&&currentTarget();
    if(currentReceipt(agent.id)?.checking)return;
    ui.messageOperation=action;ui.busyMessage=true;$('sendMessage').disabled=true;renderReceiptButton(agent.id);
    try {
      const request={method:'POST',body:{text},...prepareOperation(action,agent.id)};
      if(questionId!==null)request.body.question_id=questionId;
      const receipt=await api(`/api/agents/${encodeURIComponent(agent.id)}/message`,request);
      if(ui.messageOperation!==action||ui.instanceId!==action.instance)return;
      if(receipt?.ok!==true){const failure=new Error('応答の形式を確認できませんでした。');failure.outcomeUnknown=true;throw failure;}
      ui.unconfirmed.delete(agent.id);
      if(unchanged()&&(owns()||ui.selectedAgent!==agent.id)){
        ui.drafts.delete(agent.id);
        ui.draftQuestions.delete(agent.id);
        if(owns()&&$('messageInput').value===text)$('messageInput').value='';
        renderMessageInputPresence();
      }
      if(owns())inlineStatus($('messageStatus'),'送信しました。');await pollState(true);
    }
    catch(error){
      rememberUnconfirmed(action,error);
      const guidance=currentReceipt(agent.id)?'受付状況や作業ログを確認してください。':'作業ログを確認してから再送信が必要か判断してください。';
      if(owns())inlineStatus($('messageStatus'),errorText(error)+(error.outcomeUnknown?' 送信結果は未確認です。'+guidance:''),true);
    }
    finally{if(ui.messageOperation===action&&ui.instanceId===action.instance){ui.messageOperation=null;ui.busyMessage=false;renderConversation(getAgent());renderMessageInputPresence();}}
  });
  try {
    const fragment=new URLSearchParams(location.hash.slice(1)),token=fragment.get('token');
    if(token){history.replaceState(null,'',location.pathname+location.search);acceptServerInstance(await api('/api/bootstrap',{method:'POST',headers:{'X-Workbench-Bootstrap':token},body:{}}));}
    const response=await api('/api/config');ui.config=response.config;applyFacePreferences(response.preferences);applyLayoutPreference(response.layout);ui.configRevision=response.config_revision;ui.secretStatus=response.secret_status||{};acceptConnectionSettings(response);ui.authenticated=true;renderSettings();renderProfileChoices();await pollState();
  }catch(error){notice(errorText(error),true);setConnection(false,'Workbench 接続待ち');$('startRun').disabled=true;}
  window.setInterval(()=>pollState(),1000);
}
document.addEventListener('DOMContentLoaded',initialize,{once:true});
