# Architecture and extension points

```mermaid
flowchart LR
  UI[Local browser UI] -->|session cookie / same origin| Server[Loopback aiohttp server]
  Server --> Settings[Validated settings / session or explicit encrypted secrets]
  Server --> Engine[PM and worker conversations / mailbox / budgets]
  Engine --> Adapter[Provider adapters]
  Adapter --> Gate[Shared Local request gate]
  Gate --> Local[OpenAI-compatible Local API]
  Engine --> BridgeManager[Opt-in Copilot bridge lifecycle]
  BridgeManager --> Bridge[Existing copilot-bridge / owned or borrowed]
  Gate --> Bridge
  Bridge --> Copilot[M365 Copilot through Edge UI]
  Adapter --> OpenAI[OpenAI Responses API]
  Adapter --> Anthropic[Anthropic Messages API]
  Engine --> Harness[Folder and Office harness]
  Harness --> Files[Explicit allowed roots]
  Engine --> Python[Opt-in Python runner]
  Python --> Sandbox[Windows LPAC and Job Object]
  Python -->|stage inputs / publish declared outputs| Harness
  Engine --> Selenium[Opt-in Selenium runner]
  Selenium --> BrowserJob[Windows user Job Object]
  BrowserJob --> Browser[Fresh headless Edge or Chrome]
  Selenium -->|publish optional PNG| Harness
  Browser --> BrowserProxy[Dedicated Selenium proxy or direct]
  Engine --> Web[Search and public fetch]
  Web --> Proxy[Optional explicit search proxy]
```

- `workbench/config.py`: input validation, defaults, atomic public settings persistence, session/environment key references and optional Windows encrypted-key binding.
- `workbench/server.py`: private state directory, one-use browser bootstrap, origin/host checks, HTTP API, bounded model-list connectivity test.
- `workbench/engine.py`: independently maintained conversations, role assignment, per-run budgets, worker mail, paused questions, reservations, shutdown/draining.
- `workbench/providers.py`: stateless wire conversions. OpenAI native response output is replayed with encrypted reasoning; Anthropic thinking signatures/redacted blocks remain intact; Local native content/reasoning is retained. Display reasoning is separate from protocol data.
- `workbench/copilot_protocol.py`: managed Copilot JSON request envelopes, strict whole-response validation and text-only replay with call/result IDs. The same deterministic request representation supplies context measurement and HTTP dispatch. Ordinary provider parsing and no-tools summaries retain their existing contracts. See [Copilot protocol](COPILOT_PROTOCOL.md).
- `workbench/resources.py`: shared Local admission control, queue limits, start interval, bounded retry settings, fixed NVIDIA query. A failed or cancelled request releases its slot.
- `workbench/copilot_bridge.py`: background opt-in startup, bounded identity probes and owned-process cleanup. Existing bridges are borrowed. Managed starts use a dedicated Edge profile and no transcript log. The virtual Copilot profile shares the Local queue/time limits, omits local GPU admission and disables automatic HTTP retry. API readiness is not inference or login verification. The three answers are checked one by one (`_contract`), so a refusal names the answer that did not fit; nothing the service sent is repeated except a short plain name. A window's `error` (its last answer was one of the bridge's limit or failure phrases) is counted in `error_windows` and does not refuse: the bridge clears it at that window's next good answer, which a refusal would prevent. Before a bridge is started, the text of its `server.py` is read for the start options (`START_OPTIONS`); what a started bridge prints is not kept, so an early end is reported by its exit code. Where the folder setting names the bridge's `start.bat` (`_start_script`), the bridge is started through it: this application's Python waits for the Job assignment (`_BOOTSTRAP_SCRIPT`) and then runs `cmd.exe /d /s /c` with one line built by `_script_command` from the checked path and the same fixed options; the batch file must hand its arguments on (`_check_start_script`), and no Python is looked for. Requests of the managed Copilot agent carry `X-Bridge-Warmup: 1` (`_request_headers`): the bridge then gives a new Copilot chat the rules first and the conversation in the next message; no request is added by this application. They also carry `X-Bridge-Format: own`: the bridge adds no rules, reminders or rewording of its own, returns the answer as written, and takes this application's record of the last answer (`copilot_protocol._assistant_record`) as the continuation of the same chat.
- `workbench/harness.py`: host data transfers, bounded name/content searches and Office parsing/writing.
- `workbench/python_runner.py`: explicit input/output mappings, trusted existing runtime selection, cancellation draining and per-file save receipts.
- `workbench/windows_sandbox.py`: fresh LPAC, network disabled by default with explicit capability opt-in, child-process restriction, Job Object, runtime ACL cleanup and cross-process ACL mutex. OS-public/runtime read exceptions are described in SECURITY.md.
- `workbench/selenium_runner.py`: explicit existing runtime/browser/driver selection, bounded browser requests, cancellation draining and PNG publication through the harness.
- `workbench/selenium_worker.py`: fixed headless browser options and CSS action dispatcher; no model-supplied scripts/options or existing browser profile.
- `workbench/windows_browser_job.py`: ordinary-user Windows Job Object for the Selenium worker and browser descendants, resource limits and verified process cleanup. This is not LPAC or a folder/network sandbox.
- `workbench/webtools.py`: bounded search and fetch, proxy use, public address validation/pinning.
- `workbench/webtext.py`: isolated strict declaration-aware decoding and provenance, with a fixed codec allowlist.
- `static/`: dependency-free Japanese UI; polling and cards, settings, mail and expandable provider-returned reasoning.
- `docs/interface.json`: UI/API contract and default settings source. This source distribution uses an editable install, retaining `static/` and `docs/` beside the package.

## Execution semantics

PM starts from the exact visible user task plus the shared policy and verified runtime identity. `spawn_worker` starts another independent conversation on an allowed profile. Only PM can create workers; workers can contact existing teammates. Human messages are prioritized, preserving order. Worker completion messages wake PM without a human click. Repeated mail still consumes per-run calls and per-agent turns.

One PM remains the default. Optional `pm_profiles` creates 1–16 independent PMs;
repeated profile IDs intentionally create separate conversations. `pm_profile`
remains the first PM for older clients. A worker's `parent_id` defines its authority
and completion recipient, regardless of its textual role. PMs wait for their own
workers; team completion considers every PM and worker. The configured worker
limit excludes PMs and applies across the run. All PMs share the existing call,
tool, time and automatic-collaboration budgets and Local admission gate.

Optional `python_execute` is advertised only on Windows when the saved Python
settings enable it. It holds the shared filesystem lock through execution and
publication, checks every declared output against team reservations, and uses
the run's frozen configuration. Stop and the run deadline cancel the isolated
process, drain cleanup, and preserve receipts for already-published outputs.
The normal tool-call budget applies; Python cannot change the settings or quotas.
`python.network_enabled` defaults to false, is frozen in that same configuration,
and is reflected in the model's tool description. It controls Windows network
capabilities, not the Web tool or its proxy. Enabling it does not add loopback
exemptions or alter the file/process limits.

Optional `selenium_browse` is advertised only on Windows with both
`selenium.enabled` and `python.network_enabled` true in the run's frozen config.
It uses `python.executable` even when `python.enabled` is false. Selenium
(`>=4.32,<5`) and its dependencies are existing trusted libraries; the user
selects their folders and explicit compatible browser/driver executables.
Driver services receive the configured executable path, without Selenium
Manager or automatic installation. Both Python and Selenium library paths
are available to this separate worker.

Each call creates a fresh headless Edge/Chrome profile in an ordinary-user
Windows Job Object, outside LPAC. The API accepts an HTTP(S) URL, up to 20
CSS-selected `click`/`fill`/`read`/`wait` actions and an optional PNG output;
it cannot accept arbitrary script, browser options, CDP commands, uploads,
downloads or an existing browser session. Fixed internal JS implements
fill/read and a fixed CDP command denies downloads. Page scripts run normally.
The Selenium proxy is a separate setting: blank requests direct access,
without inheriting the Web search proxy. URL checks do not mediate all browser
traffic or establish a file-access/SSO isolation boundary.

The usual tool/run budgets and shared filesystem lock apply. A screenshot
destination is checked against team reservations and published through the
harness only after the worker and browser Job have stopped; saved outputs
produce normal receipts. Stop/deadline drains process cleanup before releasing
the lock. Browser storage and ordinary-user OS access are not confined by
the harness roots. Disabling Selenium denies this dedicated tool, not raw
WebDriver HTTP requests from separately enabled network-capable Python.
See [the Selenium boundary](../SECURITY.md#optional-selenium-browser-boundary)
for the distinction between process/resource management and OS isolation.

`limits.max_auto_collaborations` independently bounds automatic handoffs for the whole run (default 24, integer 0–1000). A successful worker spawn and initial assignment, a delivered `send_message`, and a delivered automatic worker completion/error notice each consume one unit. Human requests/replies, ordinary model/tool calls, and failed deliveries do not. Zero permits PM-only work without automated handoffs. The run snapshots expose `auto_collaborations`, `max_auto_collaborations`, and `collaboration_limit_reached`. Once exhausted, new delegation/mail is rejected while started and queued work may finish. A blocked handoff leaves a visible limit notice rather than automatically presenting the whole team as successfully done. Human follow-ups can direct PM to finish without further handoffs but never replenish this budget; changing settings requires a new run. The public limit notice persists to explain why further handoffs are unavailable even after a human follow-up. Existing settings files without this field inherit 24.

The app does not force a fixed number of agents on every request. PM decides whether delegation is useful and calls the real tool; no tool call means no pretend worker. Roles are task-specific text. An idle PM with outstanding workers is waiting for mail. A human question pauses that agent; peers can still proceed. Settings cannot change while teams are active/waiting/stopping. After a completed run's settings change, follow-up requires a new run so old permissions cannot be revived.

Snapshots contain bounded display logs. Model replay context is automatically compacted at safe pre-request boundaries; a separate bounded original-record archive remains in process memory. See the context-memory section below. The UI can receive another instruction, but spent run/turn budgets are not reset.

### Terminal batch precedence (0.1.1.dev21)

Once a successful `finish_work` or `ask_user` closes a provider batch, its remaining
calls receive one ordinary unexecuted result each. Those skipped calls do not
recheck budgets and turn the already successful completion or pause into an error.
The existing stop flag takes precedence over admission checks for work that cannot
execute. Rejected terminal calls do not close the batch; genuine tool/deadline
exhaustion still rejects subsequent work and preserves consumed counters.

This does not extend deadlines, refund budgets, execute skipped tools or reopen
expired runs. Already-started work, result retention, automatic handoff limits,
human continuation eligibility and public statuses are unchanged. A text-only human
continuation after tool exhaustion remains available under the existing other limits.

### Queued filesystem deadline admission (0.1.1.dev17)

File tools recheck the existing run deadline immediately after acquiring the shared
filesystem lock, before path resolution, reservation checks or executor dispatch.
An operation queued before expiry has not started; it cannot use its earlier admission
to begin a new read or mutation after the deadline. The comparison uses the existing
run clock and inclusive expiry boundary, without changing configuration or clock semantics.

The attempted tool call retains its consumed budget and receives the ordinary fixed
limit error. The existing batch logic closes skipped sibling calls and blocks another
model request, including when the rejected call was the last or only call. Prior
reports, committed files and receipts remain. An expired run still rejects human
continuation; no budget reset, refund, automatic retry or new status is introduced.
Already-dispatched filesystem operations keep their shielded completion/draining path,
including Stop during a save. This is a dispatch check, not rollback or forced file-I/O
termination. Provider retry policy and logical model-call accounting are unchanged.

### Provider completion evidence (0.1.1.dev16)

Managed Copilot action requests use the stricter dev38 text envelope: one choice,
`stop`, no provider error, refusal or native tool calls, and the complete versioned
JSON response. This exception does not loosen the native provider rules below.

Provider normalization completes before the engine logs an assistant response,
records a final report or dispatches any call from that response. Non-streaming
Local Chat requires `stop` or `tool_calls`; Anthropic requires `end_turn`,
`tool_use` or `stop_sequence`. Missing, null, unknown and incomplete reasons fail
with fixed non-retryable errors. Compatibility servers/proxies must supply these
terminal reasons; HTTP 200 and parseable arguments alone are insufficient.

OpenAI Responses retains compatibility with absent/null optional response and
item statuses. An explicit non-completed status, non-null `error` or non-null
`incomplete_details` rejects the entire response, including any earlier valid
calls in its output. No partial response is admitted to private replay history.
Existing native reasoning, phase and call/result structures remain unchanged.

Local `refusal` accepts a string or null. Nonempty refusal text is displayed with
any ordinary answer text and preserved exactly in native replay. A nonempty
refusal accompanied by calls or a `tool_calls` finish reason is contradictory
and rejected before execution. General reason/call-pair consistency tightening
is outside this cycle: Local backends that use `stop` with structured tool calls
remain supported. Empty recognized terminal responses remain supported, including
Anthropic `end_turn`. A returned refusal is a model response, not verified task
success; the existing report explanation and public status schema are unchanged.

Rejected responses use the existing agent-error/run-waiting path. Previously
committed files, receipts, reports and consumed budgets remain. Further inference
requires an admitted human instruction; no automatic continuation, retry, model
fallback or history repair is introduced.

### Tool-result closure (0.1.1.dev15)

Expected validation/access errors remain ordinary failed tool results. XLSX writes
to non-anchor merged cells now fail validation before saving the workbook; the
caller must explicitly select its existing top-left cell. No unmerge or redirected
write is performed, and earlier in-memory changes from that same request are not saved.

Unexpected ordinary exceptions during tool execution, result-shape inspection,
strict JSON serialization or tool-log preparation close the current provider batch.
The attempted call receives a fixed error saying completion was not confirmed;
each later call receives an unexecuted result without consuming another tool call.
Each result is appended once, after preparation. The agent then enters its existing
error state and waits for explicit human direction under unchanged admission limits.
Other agents and ordinary worker-error notification retain their existing behavior.

Successful earlier results and save receipts remain intact. An unexpected failure
can occur after a file was committed, including before a receipt was recorded, so
no rollback/no-effects claim or automatic replay is made. Private exception text,
arguments and tracebacks are not included in this fixed unexpected-error message.
Cancellation still drains in-flight file operations; redaction-capacity failure
still takes its dedicated fail-closed path. Neither is treated as an ordinary
recoverable batch exception. Provider-native response/reasoning history is preserved.

## Adding tools

Implement narrowly scoped operations through `ToolExecutor` or a similarly validated subsystem. Validate every model argument independently of schema declarations, check folder scope before I/O, bound output, provide a result for every call, and test cancellation. Do not add raw `subprocess`, unrestricted Python/PowerShell, arbitrary HTTP requests, or filesystem APIs callable by model text; these would bypass the current security model.

## API references used

- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)
- [OpenAI reasoning](https://developers.openai.com/api/docs/guides/reasoning)
- [Anthropic tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- [Anthropic extended thinking](https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
- [Selenium driver services](https://www.selenium.dev/documentation/webdriver/drivers/service/)
- [Microsoft Edge WebDriver versions](https://learn.microsoft.com/en-us/microsoft-edge/webdriver/)
- [ChromeDriver version selection](https://developer.chrome.com/docs/chromedriver/downloads/version-selection)

The transport supports reasoning blocks that the provider actually returns. There is currently no UI to configure provider-specific thinking budgets or model-server loading parameters. Model availability and account permissions are supplied by the user, not hard-coded.

### Public work state and reply admission (0.1.1.dev2)

`Agent.assignment` is the original PM or worker brief. It is separate from the private
asyncio `Agent.task`; later human replies and peer envelopes do not alter the brief.
Snapshots apply the same recursive secret redaction to this field as to other strings.
`parent_id`, not the free-text role, determines PM/worker identity in the UI.

Scheduler `status` values are unchanged. The additive `status_reason` is a read-only
projection: agents can explain human-input waiting, unfinished teammates or a teammate
error; waiting runs explain human input, errors, collaboration limits or mixed attention.
This is not a new source of scheduling authority. A working task remains working when
another human instruction is queued. A completed worker can retain its completed status
when automatic delivery of its result is blocked; the run separately explains the limit.

Each snapshot agent also has `message_eligibility: {allowed, reason, message}`. The human
message endpoint invokes the same current-state check before enqueueing. Closed/stopping/
stopped runs, stale configuration, a full 32-message human queue, or exhausted per-agent
turn, run-time, run-model or agent-context limits reject with an explanation. Rejection
leaves pending work, questions, errors and status unchanged. A snapshot is only a hint:
other work or elapsed time can change eligibility before POST, and an accepted message
may subsequently hit a limit. Existing permission checks and loop budget checks remain.
Tool-budget exhaustion permits a text-only answer and is shown as a warning. Automatic
collaboration exhaustion also permits human direction; neither kind of reply refills any
budget. Starting a new run is required for changed configuration or fresh hard budgets.

### Selected-detail state projection (0.1.1.dev6)

`GET /api/state` retains the complete original snapshot contract. The cockpit uses
`GET /api/state?view=selected&run_id=...&agent_id=...`. Every run and every agent's
public metadata remains present; only the selected agent includes `logs`, `results`
and `output_receipts`. Omission means unloaded, never an empty retained history.
`selection` explicitly identifies the requested run/agent and `detail_loaded` state.
Without IDs the response contains summaries; run-only selection includes activity.
Unknown or mismatched IDs are rejected. Activity is filtered to the selected run
before taking its last 100 events, in chronological transport order.

Both projections independently redact the data they expose. Unselected histories
are not materialized or visited; conversation context remains private. All metadata
and message eligibility are freshly evaluated, including deadline changes without
new events. Authentication, origin checks, `no-store`, and the public configuration
endpoint are unchanged. The compact view is not an authorization boundary between
agents: the authenticated user can still request the full snapshot.

Frontend response ownership includes a monotonically changing selection generation.
Returning to the same IDs does not authorize an older request. Polling remains
single-flight and refreshes the current selection after superseded work completes.
A new selection displays a loading state and cannot copy/export another owner's
content. Successful unchanged refreshes preserve existing detail and control nodes.

### Run-scoped configured profile identity (0.1.1.dev7)

Every public agent includes `configured_profile`: `{id, label, kind, model}` or
`null` when the original descriptor is unavailable. Both complete and compact
state include the same descriptor, including unselected summaries. It describes
configuration at run admission, not successful inference or a verified served
model. Provider aliases may resolve elsewhere and are not probed by this feature.

At `start_run`, an explicit allowlist is projected from the admitted configuration
for the PM and allowed worker profiles. These descriptors are redacted immediately
and kept in the run's private in-memory `_configured_profiles` map. Capture-time
redaction prevents later removal of a profile or environment-secret reference
from revealing previously redacted descriptor text, including for workers created
later. Public projection returns independent copies and still applies ordinary
snapshot redaction. The private inference configuration is not altered.

The UI never joins retained agents to current editable settings. Missing descriptors
produce an explicit unknown state; there is no current-settings fallback. Existing
settings-change reply restrictions remain. Explicit report/receipt text exports
include only the selected record plus its run/agent and configured-profile identity.
Names and model values are JSON-quoted to distinguish embedded newlines/delimiters.
No URL, proxy, key reference, policy or directory scope is added to this metadata.
There is no new persistence, download endpoint, model request or permission change.

### Truthful bounded web-text decoding (0.1.1.dev8)

`web_fetch` keeps its request, redirect, TLS, DNS pinning, explicit-proxy, timeout,
decompressed-byte and accepted-MIME boundaries. Only the already-bounded byte
response enters `decode_web_text`. `web_search` JSON handling is unchanged.

The result adds `encoding` (actual Python codec), `encoding_source` and
`encoding_assumed` before `text`, alongside URL, MIME, untrusted status and
truncation. This keeps provenance visible in the existing 12,000-character tool
log preview. Since dev37, the 200,000-character bound applies to retained source
text; the model receives a bounded preview and can use `web_read` for a bounded
projection from the same in-memory snapshot. Full protocol history remains
subject to existing context budgets.

The dev37 Web result cap is measured on serialized model-facing tool JSON
(12,000 characters by default, up to 24,000 on explicit snapshot reads). The
existing public log/history redaction stage has its own limits; replacing a
secret with a mask can increase displayed text length. This is not a claim that
all later public rendering stays within the model-facing cap. Cached source
text is bounded separately and is neither a provider message nor a persistent
history archive. JSON selection keeps original array positions and null/empty
values; malformed, ambiguous or non-roundtripping numeric JSON remains raw-only
with an explicit reason rather than being silently repaired.

Selection sources:
- `bom`: UTF-8/UTF-16LE/UTF-16BE signature, removed only at the start and authoritative
  over declarations. UTF-32 signatures are rejected before the UTF-16 prefix check.
- `http_charset`: one unambiguous ordinary Content-Type charset parameter. Quoted
  values/escaped quotes and unrelated quoted semicolons are parsed; malformed,
  duplicate (even equal), empty and RFC2231 extended charset parameters fail.
- `html_meta`: an eligible complete declaration within the first 1,024 bytes, before
  any script/style/title/textarea/xmp/iframe/noembed/noframes/noscript/plaintext or
  template element. Scanning stops permanently at these raw/inert elements, including
  HTML self-closing spellings, because Python HTMLParser cannot reproduce the browser
  script double-escape states. Later meta is deliberately ignored even within the
  byte bound. Comments/other attributes are not declarations; attribute entities are
  not decoded. A direct charset takes priority over content-style syntax, which needs
  http-equiv=content-type. The first selected declaration wins; unsupported or
  ambiguous selected declarations fail. Meta UTF-16 labels become UTF-8 and meta
  x-user-defined becomes Windows-1252. No parse restart or locale heuristic occurs.
- `xml_declaration`: XHTML only, anchored ASCII XML declaration wholly within 1,024
  bytes, with version and optional encoding/standalone fields. BOM/header have priority;
  HTML meta is ignored. An ASCII prolog cannot select UTF-16; that needs a BOM or an
  explicit LE/BE HTTP charset. No entity/DTD resolution or XML validation is attempted.
- `xml_default`: XHTML without applicable declarations uses the XML UTF-8 default.
- `json_utf8`: application/json always uses strict UTF-8, ignoring charset parameters;
  a leading UTF-8 BOM is tolerated/removed. Other Unicode BOMs and raw NUL bytes fail.
- `default_utf8`: other undeclared text assumes UTF-8 and sets `encoding_assumed=true`.
  NUL-bearing input fails as uncertain rather than losing interleaved NULs in cleanup.

The fixed decoder families are UTF-8, UTF-16LE/BE, CP932 (Shift_JIS/Windows-31J
compatibility aliases), EUC-JP, ISO-2022-JP, Windows-1252, ASCII and ISO-8859-1.
HTML ASCII/Latin-1 aliases select Windows-1252; non-HTML keeps ASCII/ISO-8859-1.
Only explicitly enumerated labels are accepted. UTF-16 without a BOM means LE in
HTML; generic UTF-16 elsewhere requires a BOM. Unicode case conversion cannot
introduce a supported label: ASCII validation precedes lowercasing.

Strict decoding establishes byte validity for the selected codec, not the accuracy
of a publisher's declaration. No replacement text or alternate-codec retry is used.
Python legacy codecs are not claimed to be byte-identical to WHATWG decoders, and
this extractor is neither a complete browser parser nor a universal encoding detector.
No new dependency, remote detection service or model/browser call is added.
## Credential-mask lifecycle (0.1.1.dev9)

`Engine` owns an output-only `SecretRedactor`; authentication still comes from
current `Settings` and explicitly resolved per-request keys. Config/secret routes
prepare the union of current and prospective masks before mutating anything, then
commit synchronously. Settings persistence failure does not commit masks or change
memory credentials. Removing/changing a provider identity retires its memory auth;
search uses a fresh per-dispatch tool copy with current auth and frozen run policy.

The registry has count/payload limits and no eviction. Public tree projections take
one current redactor and still omit unselected heavy histories before traversal.
Literal `str.find` plus a bounded min-heap implements leftmost-longest substitution
without regex-prefix stalls, unbounded match lists or replacement-marker rematching.
Capacity errors use a fixed safe branch, including nested agent-error handling.
No fallback serializes an unmasked state. See SECURITY.md for retained-memory,
editable-config, private-conversation, file and previously-delivered-data exclusions.

## Saved-destination credential writes (0.1.1.dev12)

`Settings.revision` is a process-local monotonic integer returned as
`config_revision` alongside public settings. A successful settings save increments
it after atomic file replacement; failed validation, disk writes and mask-capacity
checks do not. It stays outside `Settings.value`, persisted JSON and frozen run
configuration. `POST /api/secrets` requires an exact current revision and validates
the saved provider destination before calling `Engine.set_secret`, without
an intervening await. The response is a value-free acceptance receipt, not a live
provider test. There is no legacy unguarded request path.

The frontend separates configuration locking from saved credential eligibility.
Each saved target has independent pending ownership; configuration writes and
reload/discard wait for all key requests to settle. Local configuration/dialog
ownership prevents delayed feedback from overwriting a newer context. Passwords
are not copied into UI draft state. A local GET-based discard rebinds settings while
preserving task text, conversation drafts, empty worker selections, unavailable old
selections and requested worker count. New server settings are still enforced by
normal preflight/start validation; reloading is not permission to silently rewrite
the user's task draft.

Key operations invalidate diagnostics but do not mutate run configuration or
scheduler queues. The ordinary explicit human-message API remains the only recovery
instruction, and its current settings/budget/context/stop checks remain unchanged.


## Settings-save ownership (0.1.1.dev20)

`PUT /api/config` requires `{config_revision, config}`. The outer revision is an
exact Python integer equal to the current process-local revision; booleans,
missing/malformed values and old revisions return `409 settings_changed`. The
comparison follows complete body arrival and precedes the active-run check and
synchronous save with no intervening await. There is no raw-configuration legacy
path. Rejected ownership cannot mutate settings bytes, memory keys, masks or
revision. Engine-internal `save_settings` and the persisted configuration schema
are unchanged. This application revision contract is not HTTP If-Match or an
across-restart idempotency guarantee.

The frontend captures the submitted configuration, baseline revision, dedicated
settings-draft generation and dialog/workspace generation. A complete, typed
acceptance receipt at exactly the next revision advances the saved baseline even
after the dialog closes. Only the same draft can become clean, and only its current
workspace can receive completion feedback. A native close changes diagnostic and
workspace ownership, not the settings-draft generation. Task profile rendering
preserves exact task text, PM/worker choices (including empty/unavailable choices)
and the raw worker-count draft, with logical keyboard focus restoration after
replacement. A newer global notice is never cleared by Save.

Known rejection keeps the draft and allows an explicit corrected retry. Revision
conflict, unknown transport outcome or malformed acceptance latches stale state:
Save, model-list checks and credential writes wait for explicit saved-settings
reload, while ordinary draft fields remain editable. Reload validates a complete
snapshot before replacing the form. It remains GET-only and explicitly discards
settings edits, not task or conversation drafts. No automatic retry, merge, rollback,
background settings synchronization or new persistence is introduced.

## All-session human-question view (0.1.1.dev26)

The existing roster has an opt-in global question mode. Membership requires a
known team, a waiting agent with runtime `status_reason=human_input`, a nonempty
question, and a team that is neither stopping nor stopped. The view uses existing
compact summary metadata; there is no queue endpoint, second backend state source,
new scheduler or persistence. It orders teams by creation time and agents by their
team membership order, not question age or model-inferred importance.

Reply availability is a separate current hint. False or unknown eligibility stays
visible, and both the composer and submit callback fail closed unless `allowed`
is exactly true. The ordinary message endpoint rechecks admission. Opening a card
only selects its exact run/agent atomically; it never marks a question read, sends a
reply, clears a question, resets budgets, changes permissions or resumes work. A
question pauses its agent, not necessarily its peers. Stopped retained question
text is historical and excluded from the active view. Messages remain agent-scoped
text, not versioned-question approval transactions.

Team short IDs remain separate from clamped task titles. The center explicitly
names its selected team; logs, results, map and activity keep that owner. Search
queries are retained separately for crew and question modes. Global and filtered
counts are distinct. Stable native controls and a concise changed-count polite
status avoid moving focus on arrival. Explicit card navigation focuses the full
keyboard-scrollable question. Same-question polling retains text nodes and scroll;
a changed owner/question begins at the top. A removed focused card falls back to
a visible neighbor or the existing toggle without changing selected agent.

Message completion captures selection and per-agent draft epochs, including input
events that change text away and back. A delayed response cannot clear or label a
newer same-ID/same-text interaction. No automatic resend is added. Existing
selected-detail generations, one-flight polling, exact user text, same-origin
requests and secret redaction remain in force. Unsent input drafts remain memory-only;
accepted public display records use the separate durable history archive.

## Neutral message-input presence (0.1.1.dev28)

Input presence is a frontend-only projection of the existing per-agent draft map
and the currently selected textarea. A string's nonzero length, including only
whitespace, is the entire presence predicate. Current run/member summaries bind
the owner; missing owners are excluded without pruning their text. Per-team and
global totals count owners, not messages, and are independent of roster search,
human-question membership or current reply eligibility. The task editor is excluded
because its submitted text also remains after team creation.

Neutral marks on existing cards and one next-input action reuse the cockpit.
The action uses the current session-list order and declared agent order, preserves
both search modes/queries and selects the exact owner once. Dialogs block it;
same-owner activation only focuses the existing input. Disabled composers lead to
the existing owner heading. Only explicit activation moves focus; late details do
not. Presence transitions and existing successful clears update marks immediately,
while unchanged presence leaves card/count/status DOM stable. Missing-owner text
is neither transferred nor promised recoverable. No content snippets, delivery
inference, attempt-state store, auto-send, queue API or durable storage is added.

Native unmodified Tab/Shift+Tab schedules one frame to reveal the actual current
roster-card focus target with nearest alignment, including the horizontal narrow
strip. The callback rechecks current DOM membership and modal state; it never
changes focus/selection or uses a captured old card. Polling and delayed detail
responses do not schedule this keyboard-only reveal.

## Explicit message acknowledgement (0.1.1.dev29)

`POST /api/agents/{id}/message` returns `{ok:true}` after the engine rechecks
admission and enqueues the exact human text. This acknowledges acceptance into
the current in-memory workflow; it does not establish model completion, durable
storage or that anyone read the message. HTTP success alone is not that receipt.
The message callback requires the literal boolean `ok === true` before its
existing unchanged-draft clearing and success feedback. Other API contracts are
unchanged; generic state/config objects do not require an `ok` member.

Missing or malformed acknowledgements retain the input and use the existing
unknown-outcome path: `応答の形式を確認できませんでした。` followed by
`送信結果は未確認です。作業ログを確認してから再送信が必要か判断してください。`.
The backend might already have accepted the POST before its response was lost or
changed. Retained text and neutral input-presence marks therefore never establish
non-delivery. A matching log entry is context for the user's decision, not a
unique receipt for this attempt; identical messages can be sent separately.

Selection and draft epochs still reject older A → B → A and edit/restore
callbacks. A pending request keeps the existing one-flight lock and captured
target/body. No automatic retry, new endpoint, scheduler, persistent attempt
state or idempotency claim is added. Transport and server errors keep their
existing classification and preserve drafts.

Tests separate response parsing, deferred callback ownership, and a real HTTP
acceptance response overridden only after the synthetic engine has returned its
receipt. This last case proves that unknown browser outcome and server-side
acceptance can coexist. Windows Edge execution remains a separate acceptance
gate; writing the test is not evidence that it passed.


## Context memory and automatic compaction (0.1.1.dev31)

`workbench/context.py` plans compaction at a model-request boundary, after all
results of a tool batch have settled. A retained assistant message, its provider-native
reasoning/signatures, and all parallel tool results are indivisible. The exact original
assignment and last two human messages remain; normal model summaries also retain the
configured recent groups. Earlier
human/peer/model/tool records become structured, explicitly untrusted summary data
(goals, constraints, decisions, evidence, open tasks and uncertainty). Summary input
includes source record IDs and human-origin metadata but excludes native reasoning.
Summary text is never promoted to system instructions or new authorization. A model
must reread a cited human original before relying on older permission or consequential
constraints; if it is unavailable, it must ask the human. This is instruction-level
provenance guidance, not a semantic guarantee that a model obeys or remembers everything.
Existing runtime path scopes, role checks and budgets remain the enforced boundary.

Auto-compaction defaults to enabled, including existing settings that omit its fields.
The default trigger is 75% of the configured request budget, with four recent protocol
groups and a 6000-character maximum structured summary. Every summary uses the same
selected profile/model and endpoint with no tools, consumes the existing logical
model-call budget and run deadline, and can incur ordinary API cost. Provider transport
retry behavior is unchanged; a logical call is not a monetary cap or a count of HTTP
attempts. No live-provider quality, tokenizer, pricing or billing inference is made.

`max_context_chars` now counts serialized replay plus system policy and tool definitions.
Per-profile `context_window_tokens` is an optional user-supplied planning budget (0:
disabled). It uses serialized UTF-8 byte length as a deliberately conservative heuristic,
not an exact tokenizer or a guarantee of fitting an unknown model. It includes output
allowance plus `context_reserve_tokens` (default 1024) for additional overhead/tool growth.
Provider-native hidden representations and provider-specific encoding can differ. The
actual model window is not auto-detected. Large fixed policies, tool schemas, the original
assignment or recent results can still exceed the budget and stop execution.

Planning selects complete older groups that fit the summarizer's own request budget.
A successful summary must validate against the fixed JSON shape, shrink the request
by at least 5%, and reduce serialized characters. At most three passes occur at one
boundary; deterministic excerpts are considered before an unresolved hard overflow
stops visibly. If only one model
call remains and the request already fits, optional soft-trigger summarization is
skipped to leave that call usable. If it fits
but cannot beneficially compact at the soft trigger, it can proceed until a hard limit.
Malformed, empty, oversized or non-shrinking summaries are never installed as valid
summaries. A bounded deterministic excerpt can instead replace complete protocol groups,
with record IDs and explicit omission notices; it is reference data, not a semantic
summary. Older groups are preferred. Only when the hard request limit is exceeded may
recent non-human groups also be replaced. The original assignment and last two human
messages remain exact. An indivisible research result too large for the summarizer can
use this route without another provider call. Both the resulting serialized request and
its reduction are checked before replacement; an impossible fixed/pinned context still
stops. An explicit output-token-limit response is typed separately by each provider
adapter. Only the separate no-tool summarizer may use it to choose excerpts; ordinary
agent replies still reject incomplete output and execute no partial tools. Unknown
incompletion stays an error. Successful earlier passes stay committed. Authentication, transport, deadline,
cancellation and unexpected errors are not silently converted to success. There are no
automatic failure retries. Stop cancels inference, and queued human/peer messages remain
in their existing queue while summarization awaits. Each dispatch rechecks time/call
budgets and current credentials. Compaction never replenishes any run/turn/tool budget.

Original records are separately retained in RAM up to `max_history_chars` (default
400000 serialized characters) and 2000 records per agent, oldest first. An oversized
record is omitted whole. The visible omitted count includes each evicted/oversized
record; there is no complete-audit or infinite-memory promise. The model can use
`read_context_history` for up to eight retained IDs in its own agent only, with a
24000-character response ceiling. Native private reasoning is excluded and configured
secrets are masked. Tool arguments are returned as serialized `arguments_json` text
so nested property names are masked without silently merging key collisions. Missing and oversized records are explicitly reported; a returned
record's `_human` field identifies its source, not the truth of text within it.
For one retained record, optional `offset` (default 0) and `limit` (default 8000,
maximum 12000) support bounded pages of its masked
JSON representation. Paging labels partial data and its continuation offset; it does
not return private native replay, fabricate a missing original or expand access to
another agent. Masking occurs before slicing so a page boundary cannot reveal part of
a configured secret. The whole response remains within the existing 24000-character
ceiling. Pages expose `record_json_text`, `next_offset`, `total_chars`, `partial` and a
SHA-256 of the complete masked JSON; a changed hash requires restarting at offset 0.
Full-record reads without range arguments retain their original contract.
The archive is not exposed through browser snapshots or automatically written to disk.
Human-message admission uses the same serialized native-request pressure and
compaction feasibility as dispatch, including the optional token planning budget.
Existing display-log/result retention remains separate. Browser reload does not end the
server process, but server restart loses private context, originals, summaries and
session-only keys. Separate redacted public display archives and explicitly saved
encrypted keys can survive restart; neither resumes private model context or work.
Cross-run memory and restart/resume are outside context compaction.

## Durable public histories and explicit saved credentials

Public display histories are separate from the private context-compaction archive.
Redacted public logs (including displayed thinking), results, save receipts, team
mail/events and work-board posts are persisted to `history/work-history.sqlite3`.
Previously saved rows can outlast live rolling windows within the archive caps:
500 runs, 16 MiB per run, 256 MiB total, 50,000 entries per list; event display is
100 and board display 200. No silent archive eviction creates free space. Failure
is surfaced. Restored runs are read-only; previously nonterminal states become
interrupted. Session cookies and instance IDs are fresh, and no provider context,
queued action or approval resumes. An exclusive state-directory writer lease and
instance-fenced browser mutations prevent stale process writes.

Credentials use `storage=session` by default or explicit `storage=saved` with Windows
DPAPI CurrentUser. Direct values never enter public settings/history exports or
readback. Config responses retain `secret_status` and add value-free
`secret_sources` and `credential_storage` metadata. The UI defaults to session mode,
disables unsupported/unavailable saved mode, and offers one explicit clear action.
Session set removes the saved entry before activation; saved set clears the session
override; empty key clears both, with environment fallback unchanged. Failed writes
preserve prior active keys. Saved provider-identity/delete changes require explicit
clear. Readable mismatch IDs can be cleared individually, including exact stored
orphans. Corrupt/undecryptable ciphertext is not automatically reset. The vault is
bound to the same PC/user/state directory and is not a portable key export.


## Dynamic network presentation

The dev39 circular network is a browser-only view of compact public state and
retained run events. Hover/focus preview and per-run pins are independent of the
selected inspector and human draft. Explicit log navigation uses existing selection.
Shared circle geometry clips parent/mail paths at the visible boundary. New
queued and context-consumed event stages have separate finite visual treatments;
initial state, reconnect and history do not replay old events. Motion stops with
disconnection, hidden/modal views, reduced-motion preference or terminal/archive
state. See [DYNAMIC_NETWORK.md](DYNAMIC_NETWORK.md) for semantics and limits.


## Shared task, peer waiting and report review

Workers receive the original run task in application-owned runtime policy, separately
from PM assignments and untrusted peer messages. The full task participates in the
existing exact dispatch/context accounting; it does not grant permissions.
The policy explicitly distinguishes the worker's own ID, role and parent PM from
instructions addressed to other participants in that shared task. Queued input yields
to the next admitted turn after a complete response/tool batch, never splitting a
tool group or interrupting a provider call. A stale plain response cannot complete
work while new input is pending. Human questions and errors keep their existing gates.
`wait_for_message` yields an unfinished turn, consumes no background inference and
resumes only through the existing pending-input queue. Human-only questions stay
human-only. PM report decisions bind to an owned child and its current formally
completed, context-consumed revision. A revision request uses normal mail and its
shared handoff budget. New input invalidates stale acceptance. Required delegation
checks accepted current reports at final completion, without substituting acceptance
for semantic correctness or raising any resource limit. See
[TEAM_COLLABORATION.md](TEAM_COLLABORATION.md).

ResourceGate reserves FIFO tickets under its condition lock before waiting for
capacity. New requests cannot barge ahead of older waiters. Cancelled/timed-out
tickets are removed and notify the next waiter; admitted slots retain the existing
finally-based release, start interval and GPU checks. This is admission fairness,
not a semantic turn-order scheduler, and it changes no configured budget or timeout.

Ordered text work is an explicit single-PM mode, declared after workers are created
with unique participant keys and initial waiting. The pure `ordered_work` state
validates bounded text-chain predicates and retains candidate/review/rollback
receipts. `ordered_engine` binds those transitions to actual actor identities,
consumed mail and dispatch snapshots. Every candidate needs PM meaning review;
only then does the application route the author's output onward. No replacement
word is generated. Correction invalidates dependent receipts and formal report
approvals while retaining prior evidence. Final native submission can carry the
worker's formal report, but all current reports still require PM acceptance and
the PM's explicit completion. Runtime grants are never restored from archives.
Bare text is never executed: this mode permits at most two explicit protocol
repair requests within the existing model/time limits, then stops. Provider errors,
human questions and all resource/permission gates retain their normal behavior.

Optional reference text chains bind a strictly validated, immutable catalogue at
run admission, before any bridge await. The request is copied first. References
are data rather than instructions or grants; only ID/value/meaning consistency
with that source is verified, not dictionary truth. Native review, real consumed
mail, dispatch generation and final report gates remain necessary. Public history
contains a masked source descriptor, not a resumable catalogue authority.

Ordered provider requests use a deterministic copy projection. Original records
and receipt journals are untouched. Complete native groups, the initial group,
all human inputs and questions, actual received current grants/candidates/formal
reports and recent groups are retained. Repeated successful ordered-state displays
can be omitted from copied tool results, with record provenance; other receipt
fields and warnings remain. The final system/messages/tools sent are measured
together before charging inference. No summary call or retry is added, and protected
content that still exceeds the normal limit fails closed. General context recovery
outside ordered mode is unchanged.

## Stop one worker, read-only workers and restore (0.1.1.dev51)

`POST /api/agents/{id}/stop` (human only, same session/instance checks as other
mutations) stops one worker and its own sub-workers. A PM is stopped only with
the whole team, and adaptive or ordered-work runs refuse a single stop because
their protocols assume every participant reports. Stopped workers keep their
saved files, get `stop_reason=human_stop`, cannot be messaged again, and their
parent receives an ordinary worker notice (never a formal report) so it can
reassign. Mandatory-delegation and `wait_for_workers` checks ignore them.

`spawn_worker(read_only=true)` is a PM choice recorded on the agent. The engine
removes write, directory, reservation, Python, browser and spawn tools from the
worker's request and rejects them at execution, so the flag is enforced even if
a model calls an unlisted tool.

Before `PathHarness.write_bytes` replaces an existing file it hands the
replaced bytes to `CheckpointStore` (`<state>/checkpoints/<process>/<run>/<sha256>`,
inside the app state folder that agent tools always deny). The receipt of that
write is then `restorable`; the real path stays in engine memory, not in the
public receipt. `POST /api/runs/{id}/restore {"receipt_id"}` rewrites the earlier
content through the same harness with the write's own hash as the expected
hash, so a file changed afterwards is never overwritten, and only while no agent
is working. Each process deletes its folder on close; archived runs have no
restore points. Model-visible write results do not include the previous hash.

## Approvals, team memo, past-work search and fallback models (0.1.1.dev52)

Approval is checked in `Engine.execute_tool` after the usual admission and
before any file lock or executor call, so a pending approval holds no lock and
nothing has run. The waiting call keeps its place in the tool batch; the agent's
task awaits a future that only `POST /api/agents/{id}/approval` resolves.
Cancellation (team or worker stop) clears the request without running it.

The memo lives in `memo.json`, not in settings: settings edits make running
teams "settings changed", which the memo must not do. Each run snapshots the
memo (masked) when it starts. PM proposals are process memory only and are
appended to the memo only on a human approval.

History search reads the existing archive table and matches literal,
case-insensitive text after the payload is decoded and masked. The PM tool
reads only tasks and recorded results of other runs, because logs and tool
outputs may contain data from folders the current run cannot read.

A fallback switch reuses the PM handoff rule: native provider envelopes are
dropped from the agent's conversation so the new provider rebuilds its own
request, and the switch is logged as a `model_fallback` event.

## Mandatory plan and application-run turns (0.1.1.dev53)

`Engine.plan_required` (class attribute, always true in the shipped app) makes
`plan_work` the first call of every root PM in a non-adaptive run.
`_plan_filter_tools` narrows the offered tools by plan state and `_plan_guard`
enforces the same rule at execution. The plan is stored on the PM agent
(`agent.plan`) and published with it.

For `shape="turns"` the engine creates the participants and a `TurnGame`
(`run['_turns']`, published as `run['turn_work']`). `_turn_grant` enqueues the
current participant's turn directly (not as team mail), `submit_turn` or a
plain-text reply goes through `TurnGame.submit`, and the participant's turn
ends as soon as its move is accepted or passed. Errors, stops and three
rejected attempts become passes, so no state waits on a model. The PM's
`_delegation_issue` is only "turns still running"; worker-report gates do not
apply. `_turn_finish` settles the participants, saves the record when the plan
asked for it and wakes the PM with the application's history.

## Test runs and key-based search (0.1.1.dev54)

`run_tests` (`workbench/verification.py`) is `python_execute` with the inputs
chosen by the application: `python_runner.collect_test_inputs` expands the
given host paths through the path harness (read roots and deny roots apply),
keeps their layout below the common folder, and `execute_tests` runs a fixed
script (`awb_pytest.run()`) in the same LPAC sandbox with no outputs. The
engine records every `awb_pytest:` summary it sees, from this tool or from a
`python_execute` result. The completion check uses only that record: the
model's own claim about tests is never evidence.

Brave Search is the only engine that uses a key. The key's binding in the
credential store is the constant `SEARCH_BINDING` (id `search`, kind `brave`,
the fixed endpoint), not a provider profile, so it cannot be re-pointed at
another destination. `Settings.search_key` returns it only while the saved
engine is `brave`; `WebTools` receives a callable and reads the key when a
search is sent, so no run configuration, history document or public state
holds it. The request is pinned to validated public addresses and may not
follow a redirect to another origin.

## Browser search and the shared search queue (0.1.1.dev59)

`workbench/browser_search.py` holds what a search needs besides a browser:
the engine list, the readers that turn a result page's HTML into rows (on the
application's side, never in the page), one `SearchGuard` per engine, and the
`SearchCache`. The browser is reached only through one callable,
`page(url, ready, visible, wait_seconds)`, which the engine builds from
`selenium_runner.execute_page`: the same Windows Job runner and private job
folder as `selenium_browse`, a worker mode that opens one page and returns
its HTML without clicking or typing, and `--user-data-dir` pointing at
`browser-search-profile` under the state folder (already a denied root for
agents' file tools).

`WebTools._queued_search` is the single entry for every provider: a per-run
lock, then the run's own answers, then the disk cache, then the hourly
allowance, then the provider. `SearchChallenge` (every engine wants a person)
is caught in `Engine.execute_tool`, which waits on the existing approval
mechanism under an application-wide lock and, on approval, runs the same page
callable with `visible=True`. The model sees either results or one plain
statement that search is unavailable.

## Fewer searches per piece of work (0.1.1.dev62)

- `workbench/statdata.py` names World Bank indicators and countries, reads the
  answers and keeps downloaded files; `WebTools._stat_lookup` sends the
  requests through `_request` (public address, explicit proxy only, size
  limit). The host is a constant: the model supplies countries, an indicator
  and years.
- Since 0.1.1.dev63 the source is the indicator's bulk file (a zip of CSV with
  every country and year), read by `statdata.read_bulk` in memory and kept by
  `statdata.IndicatorStore` for a day under `stat-cache` in the state folder.
  The JSON API is the fallback (`WebTools._stat_api`): on a real machine its
  first answer for a new address took 34 seconds to over a minute.
- `WebTools._with_budget` adds the run's search guide from its half on;
  `WebTools._similar` answers a practically equal question from the run's
  earlier result once; `WebTools.use` counts what the run did and the engine
  publishes it as `run.search_use`.
- `Engine._await_approval(..., timeout=)` turns an unanswered request into a
  rejection. Only the search human check uses it (180 s): every other approval
  still waits for the human. After a rejection or expiry `web_search` is
  refused for the rest of the run before anything is sent, and the policy of
  every agent's next turn says so.

- Since 0.1.1.dev65 `stat_lookup` takes a `source`. `workbench/statsources.py`
  holds, per provider, the table of built-in indicators, the fixed address to
  ask (`plan`) and the readers of the three layouts in use (`sdmx_json`,
  `sdmx_xml`, `read_jsonstat`). `WebTools._stat_other` sends the requests one
  at a time and returns the World Bank result's shape with `source`, `unit`
  and `as_of` added to every provider. A reader never chooses between several
  series for one country: that is an error which says what differs.

- Since 0.1.1.dev67 `workbench/usstats.py` adds four United States agencies
  as sources for that country only (BEA, BLS, EIA, the Treasury). Two of
  them publish whole files rather than answers to a question; the file is
  fetched once, kept for a day, and the one series asked for is read out of
  it off the event loop. `NoSeries` tells "the file is fine and lacks this
  series" from "the file could not be read", so a good file is not fetched
  again.

The engine list a run uses comes from `chosen_engines(search.browser_bing)`:
duckduckgo.com and DuckDuckGo's HTML page always, Bing between them only when
the human turned it on (0.1.1.dev61; off by default).

## PDF reports (0.1.1.dev70)

- `workbench/pdfdocs.py`: `PdfLibrary` keeps PDFs that `web_fetch` downloaded
  (`<settings>/pdf-cache`, named by content hash) and up to three opened
  documents with the text of the pages read so far. `read` answers one
  `pdf_read` call in a two-thread pool with a time budget (`_overview`,
  `_pages`, `_find`). `PdfToolMixin` is the engine's side: a `path` goes
  through `_execute_read_tool` (reservations, reader count, the harness's
  path rules with `limits.max_pdf_bytes`), a `pdf_id` must be one this run's
  `WebTools.pdf_ids` holds.
- `WebTools._request(..., pdf=(bytes, seconds))` lets a PDF answer use its own
  size and time limits; `_pdf_fetched` opens the file before it is kept, so
  an encrypted or damaged one is refused and not stored. `_TextHTML` keeps
  the links of a page that name a PDF (`pdf_links`).
- `VerificationMixin._pdf_note` records, per downloaded PDF, the pages read;
  `_citation_rows` shows them beside a citation (kind `pdf`).

## Figures out of a PDF, and one try in a browser window (0.1.1.dev72)

- `pdfdocs._find` answers `pdf_search` on each page's text flattened to one
  line (`_Document.flat`). `_Document.head` gives every returned page its
  position and, where the file prints other numbers, `printed_page`.
  `PdfToolMixin._pdf_policy` adds the PDF guidance only when
  `run['_pdf_touched']` is set or the request names a PDF.
- `selenium_worker.run_fetch_job` (mode `fetch`) loads one address in a
  visible window with a new profile and reports a download, a page, a closed
  window, a timeout or an oversized file; `selenium_runner.execute_fetch`
  starts it in the browser Job and reads the result and the file back.
  `WebTools._browser_once` decides whether a window is opened at all (the
  opener is set only when the run has `browser_fetch`), and what its result
  means; `Engine._browser_tries_publish` turns each try into an event.

## The way to a file in a browser window (0.1.1.dev91)

- `selenium_worker.run_fetch_job` asks for the address once. With `via`
  (a page that leads to it) that page is loaded first; `link_to` looks for
  the page's own link to the address (same site and path, letter case
  aside) and `_FOLLOW` goes on to it by the page's navigation
  (`window.location.assign`), which is what following a link is. With
  `through` (a pattern for the path of a page in between) and no such
  link, the first link that fits is followed and the link to the address
  is looked for there. No link: the address is typed (`driver.get`). The
  result's `route` is `link`, `links` or `address`.
- `arrived` waits after a followed link until another document stands in
  the window or a file is being saved, because the page's navigation does
  not wait for the answer. Nothing arrived: the result is `timeout`, and
  the address is not typed as well.
- `webtools.entry_page` gives, for a report's file of a known publisher
  pattern, the page a reader starts at and the pattern of the page in
  between; `_browser_once` keeps it in `_browser_entry` when no read page
  led to the file. It is that address's one window try, counted like any
  other. A page that a window read and that links to the file comes first
  (`_browser_from`).

## Why the Copilot bridge failed, on the screen (0.1.1.dev105)

- The body of a failed request is withheld for every provider. The
  bridge (copilot-bridge 0.1.2) names its reason in `error.code`;
  `providers.error_code` already reads that as a short token.
- `Engine._provider_failure_text` names the managed Copilot profile
  "Copilot Agent" and, for it only, adds the words of
  `COPILOT_BRIDGE_HINTS` for `sign_in_required`, `not_chat_page`,
  `editor_missing`, `edge_start_failed` and `no_free_window`. These
  failures are HTTP 503 and are tried again as before, so a human who
  signs in meanwhile lets the same call go through.
- `tests/test_copilot_bridge_end_to_end.py` runs the engine against the
  bridge's own code (its stand-in backend) where the bridge's folder is
  beside this repository, and counts the Copilot chats begun and the
  instructions sent again.

## What stays the same for the Copilot bridge; the coordinator's face (0.1.1.dev104)

- `Engine._live_note(run, profile)`: the live budget note, or `''` for
  the managed Copilot profile (`providers._copilot_bridge`). The request
  to the bridge is then the same from call to call except for what was
  added to the conversation, which is what the bridge's continuation
  test needs (for_eigyo `copilot-bridge/bridge/session.py`).
- `Engine._copilot_chats_settle(run)` (from `_run_status` and
  `stop_run`): for a work of status done, incomplete or stopped with a
  Copilot agent and no agent in error, once per `model_calls`, a
  background `CopilotBridgeManager.close_conversations(config, run id +
  '/')`; only counts come back.
- `run['pm_face']` (a character id of `personas.CHARACTERS`, or `''`):
  start payload key `pm_face`, checked with `personas.known`.
  `personas.order(run_id, first)` and the page's `faceOrder(runId,
  first)` put that character first and keep the shuffled order of the
  others. Preferences may carry `pm_face` (optional key).

## Sizes of the screen's parts; the lines between agents (0.1.1.dev102)

- `preferences.ScreenLayout` (`ui-layout.json`, `checked_layout`): the
  parts `left`, `right`, `team`, `feed`, `monitor`, each `free`, `size`
  (80 to 4000, or null) and `collapsed` (rails only). `PUT /api/layout`;
  `public_config()['layout']`.
- Page: `readLayout`, `applyLayoutPreference`, `applyLayout` (data
  attributes `data-left-rail`, `data-right-rail`, `data-free-team/-feed/
  -monitor` and the custom properties `--team-height` and so on, on
  `.app-shell`; an inline `grid-template-columns` only where a rail is
  put away or was dragged), `layoutEdgeAt` (pointer on a free part's
  edge), `saveLayout` (one request a moment after the last change).
- Lines: `#teamMap[data-mail-view]` is `live` or `record`
  (`networkMailView`: by the run's status unless `ui.networkMailRecord`
  is set). `flashNetworkMail` marks a pair in `ui.networkMailLive` (no
  timer: the mark goes at the first repaint after its time);
  `paintNetworkMailView` sets `is-live`, `is-related` and `is-replay` on
  the hit line, the track and the chip. Gradients and chips are kept in
  groups of their own, so `ui.networkSvg` still holds a hit line and its
  track per pair. `networkReplaySteps` / `toggleNetworkReplay`.

## Provider failures that are final (0.1.1.dev101)

- `providers.error_code`, `clean_error_code`, `fatal_kind`;
  `ProviderError(code=, fatal=)` (fatal is empty for a retryable error).
- `Engine._provider_failure_text(profile, exc)` is attached to the error
  as `display` where the model loop gives up, and leads `agent.last_error`.
  `agent.stop_reason` becomes `provider_<fatal>` (`PROVIDER_FATAL_REASONS`).
- `_run_status`: with nobody at work and a coordinator stopped that way
  (`_provider_fatal`), the run's status is `error`; `run_status_reason`
  returns the coordinator's stop reason. `enqueue` of a human message
  clears it as for any error.
- The engine's outage waits (`TRANSIENT_OUTAGE_DELAYS`) emit an event of
  kind `error` with the try and the time.

## People named in the request; the plan's workers; the watch (0.1.1.dev100)

- `turn_engine.people_named(task, turns=)` and `TurnWorkMixin._plan_people`
  (awaited in `execute_tool` before `_plan_work`): approval kind
  `raise_workers` (`PEOPLE_ANSWER_SECONDS`); `run['_people']` keeps
  `named`, `limit`, `answer` (raised / declined / unanswered), `told`,
  `planned`. `_plan_people_check` sends a plan with fewer people back
  once; `_people_footer` is the first of the result's footers.
- `_plan_staff` (awaited after `_plan_work`): with delegation level 2,
  one `spawn_worker` per assignment through `execute_tool`, dependencies
  first; `agent.plan['staffed']` is the count, which
  `_delegation_issue` takes as the number required. The result carries
  `workers` (and `not_created`, `staffing_error` where a hire failed).
- `_plan_policy` returns `_coordinator_policy` for parallel / sequence.
- `_coordinator_watch(run, agent, name)` is called where a tool result
  gets its notices (`coordinator_notice`): work tools are those outside
  `Engine._coordination_names()` and `PRE_PLAN_TOOLS`;
  `COORDINATOR_NOTICE_AT`.

## Table figures against the cited page (0.1.1.dev98)

- `workbench/tablecheck.py` is pure: `tables_of` (tables of a .docx or
  .pptx as rows of cell texts), `cited_rows` (rows with "p.N": heading,
  figures, page), `compare` (ok / mismatch / unknown against the text of
  the page; mismatch only where a line that begins with the heading
  exists), `differing` (one heading, other figures in two files) and
  `mark` (the note appended to the cell that names the page).
- `VerificationMixin._table_values_verify` runs at completion after the
  quotation checks, on the files of `run['_saved_paths']` and the last
  PDFs the work read; results are `run['_table_value_results']` and
  `run['_table_differences']`. `_table_values_gate` sends the root
  coordinator back once (code `table_values_review`, before the review
  gate); `_table_values_mark` then writes the notes through the harness
  (receipt `table_value_mark`) and `_table_values_footer` reports.
- 0.1.1.dev99: `cited_rows` returns a fourth element (`quotes`, `units`;
  figures of a quotation cell are not the row's). Where `compare` finds
  no agreeing line, `support(values, detail, page_text)` gives `ok`
  (basis `quote` or `unit`), `present`, `absent` or `unknown`; the rows
  of `run['_table_value_results']` carry `basis` and `missing`. `absent`
  rows are part of the send-back and of the result, never of `mark`.
- 0.1.1.dev99: `WebTools.human_asking` / `human_being_asked` hold the
  address of the open card; `Engine._fetch_by_human` decides what to ask
  about inside `_human_fetch_lock`, returns `human_given` to a second
  agent, and puts `human_received` (pdf_id, pages, address) into the
  failure for another refused page.
- `_unrequested_files` / `_unrequested_footer`: files of
  `run['_saved_paths']` that `run['_expected_outputs']` does not name and
  that lie in a folder of a saved deliverable (not `run['_pdf_saved']`).
- Hand-over for a page: `WebTools._human_refused_pages` keeps refused
  addresses that do not name a PDF; `human_fetch_pending(pages=True)`
  gives one only when no refused PDF address is open and the work has no
  PDF (`HUMAN_PAGE_ASKS`). `Engine._fetch_by_human` passes `pages` when
  the request speaks of a PDF or one was touched, and the approval's
  arguments carry `page` for the wording of the card.

## Skills named in the request (0.1.1.dev97)

- `SkillCatalog.named(task)` finds "$name" in the request and returns the
  ids of the skills to include (a name that exactly one skill has; at most
  `MAX_NAMED_SKILLS`, `MAX_NAMED_CHARS`) and the names left to be read.
  `start_run` keeps it as `run['_named_skills']` and says it once in an
  event of kind `skill`.
- `_policy` appends `SkillCatalog.named_prompt` for every agent of the run
  (not for ordered work): the SKILL.md text under a heading that keeps the
  catalog's rule (procedures, not permissions).

## A refused PDF handed over by the human (0.1.1.dev94)

- `run['human_fetch']` is the start screen's tick (`_human_fetch_chosen`:
  the payload's `human_fetch` and web search enabled; no setting).
  `WebTools.use_human_fetch` then records every PDF address that the
  ordinary request was refused (`_human_refused`).
- `Engine._fetch_by_human` runs when `web_fetch` ends in a `WebToolError`:
  `WebTools.human_fetch_pending` gives the address to ask about (refused,
  not obtained, not asked about, fewer than `HUMAN_ASKS`), and
  `_await_approval(..., 'human_fetch', extra={'link', 'upload_limit'})`
  waits for the human (`HUMAN_FETCH_SECONDS`). The approval's public form
  carries `link` and `upload_limit`.
- The page sends the chosen file to `POST /api/agents/{id}/approval-file`
  in pieces (`Engine.approval_file`: `approval_id`, `offset`, `total`,
  `data` as base64). The last piece must complete a PDF; it resolves the
  approval, and `_await_approval` returns the bytes. `resolve_approval`
  refuses "approve" for this kind: there is nothing to approve without a
  file.
- `WebTools.human_saved` takes the file in through `_pdf_fetched` and keeps
  the result (`_human_results`) for the address, under `_handed_key`
  (letter case and fragment aside), and marks the PDF's record
  `handed_over`. `web_fetch` gives that result again before any request; a
  window that reads a page gets those addresses as `skip` and does not
  follow a report link to one of them. `PdfToolMixin._pdf_origin` turns
  the mark into `handed` in `run['_pdf_sources']` for the report.

## The centre's tabs and the faces (0.1.1.dev90)

- `ui.cockpitView` is `progress` (the default), `network`, `board` or
  `inspector`; `setCockpitView` writes it to `.app-shell[data-cockpit-view]`
  and the pressed state of the four buttons. The style sheet's last block
  hides the diagram in `progress` and the status cards and messages in
  `network`; the diagram's own window (`data-layout=network-popout`) is
  left out of those rules and starts in `network`.
- A diagram laid out while it is not on the screen is fitted with a
  guessed size (`networkViewport`); `fitNetwork` marks that as
  `fitPending` and `setCockpitView('network')` fits it again.
- `FACES` lists the characters; `faceSvg(face)` builds the illustration of one as SVG elements
  with presentation attributes only (the content policy allows no style
  attributes). `faceOrder(runId)` shuffles the list with a generator seeded
  by the run's id (no `Math.random`), and `agentFace(agent)` takes the
  face at the agent's place among the run's agents.
- `faceElement(face, style)` gives the illustration (`faceSvg`) for
  `flat` and an `img` (`facePicture`) for `real` and `anime`, whose file
  is the character's number under `/faces/<style>/`. `server.face` serves
  those files after checking the style and the name against
  `FACE_STYLES` and `FACE_FILE`; the middleware lets only these responses
  be cached. `faceStyles()` leaves `anime` out unless `ui.faceAnime` is
  true; `faceStyle(runId)` is the chosen `ui.faceStyle` when it is in use,
  else a manner seeded by the run's id. The manner is part of the refresh
  keys of the list, the status cards and the diagram.
- `personas.CHARACTERS` gives each character its manner of speaking and
  `personas.order(run_id)` repeats the screen's shuffle (`faceOrder`).
  `Engine._persona_policy(run, agent)` appends `personas.policy(...)` to
  `_policy` when `run['persona']` is true, except for reviewers, ordered
  work and turn players. `Engine.persona_default` is the shipped default
  (true); the test suite and the scripted fixtures set it false.
- `VerificationMixin._deliverables_publish(run)` writes `run['deliverables']`
  from `_saved_paths`, `_output_writes` and `_review` whenever a file is
  saved or the review changes state; `renderDeliverables` shows it with
  `output_check` and `test_check`. `syncApprovalNotifications` mirrors
  `syncQuestionNotifications` for `agent.approval`.
- `preferences.Preferences` keeps `{face_style, face_anime}` in
  `ui-preferences.json`; `Engine.public_config` returns it as
  `preferences`, the page applies it with `applyFacePreferences` wherever
  it takes over a configuration, and `saveFacePreferences` sends a change
  to `PUT /api/preferences`.

## Looking at the screen (0.1.1.dev89)

- `screen.capture()` pictures the primary screen through GDI (`StretchBlt`
  into a smaller bitmap, `GetDIBits`) on a thread that is made aware of
  display scaling for the call, and `screen.png_from_bgra` writes the PNG
  with zlib. `Engine.screen_capture` and `Engine.screen_available` are
  class attributes so that tests replace the screen.
- The choice is `run['screen_view']`, true only from the start payload.
  `Engine._screen_ready(run, agent)` decides whether `SCREEN_TOOL` is
  offered; `execute_tool` checks `_screen_require`, then always calls
  `_await_approval` (with the time limit of the person checks), then
  `_screen_view`.
- The picture is `agent._screen` (`call_id`, `media_type`, base64
  `data`), beside the conversation. The loop binds it to the id of the
  result it belongs to, and before each request `_screen_images` hands it
  to the model layer as `profile['_images']`, a per-request key like
  `_live_note`. `providers._pictures` places it at the latest tool result
  with that id; `request_size` never sees it.
- A provider error with status 400, 413, 415 or 422 for a request that
  carried a picture drops the picture, sets `agent._screen_refused`, and
  sends the request again; from then on `SCREEN_REFUSED_NOTE` joins the
  live note and `_screen_require` refuses further looks.

## Unfinished runs, growing documents, handed-over reports (0.1.1.dev76)

- `VerificationMixin._outputs_incomplete(run)` is true while a file the
  request names is neither saved in this run nor present; `Engine._run_status`
  then answers `incomplete` where it would answer `done`. `history.TERMINAL`,
  the hierarchy, ordered work and recovery treat it like `done`.
- `selenium_worker._save_shown_pdf` reads a PDF that the window shows in its
  viewer through the page's own `fetch` (the window's session and cache) in
  pieces of 512 KiB and writes it into the job's download folder.
- `PdfToolMixin._pdf_save` writes a library PDF through
  `harness.write_bytes(..., 'missing', limit=max_pdf_bytes)`, so the path
  rules, the "new file only" rule and the receipt are the ordinary ones.
- `WorkerDependenciesMixin._dependency_attach_reports` appends, once per
  accepted revision vector, the accepted `finish_work` texts of the workers
  an agent depends on to that agent's context.
- `harness` `docx_edit`: `insert_paragraph`, `delete_paragraph`;
  `_paragraph_index` words the refusal. `slides._lines` takes one text as
  its lines.

## The link behind a page, and a worker without a report (0.1.1.dev77)

- `WebTools._browser_from` maps the PDF links of a page read in a window to
  that page; `_browser_once` passes it as `via`, and
  `selenium_worker.run_fetch_job` loads `via` before the address in the
  same window. Such links are counted in `_browser_followed`
  (`BROWSER_FOLLOWS`), not among `BROWSER_TRIES`.
- `Engine._report_informal(child)`: done, nothing pending, and no
  `finish_work` report for the current revision. `_review_gaps` words it,
  `_review_informal` handles `review_worker_report` for it, and
  `_formal_report_expected` decides whether a worker that replied without a
  tool call is reminded.
- `providers.RETRYABLE_STATUSES` holds 520-524; `harness._comma_tables`
  runs before `_table_blocks` in `docx_write`.

## Outputs beside older files; the report after its page (0.1.1.dev78)

- `verification.output_names(text)` finds the names a request asks to
  produce; `_file_instances` lists the files of a name with size and time;
  `run['_output_before']` holds that list from the moment of the request,
  and `_file_present` is true only for an instance that is new or changed.
- `selenium_worker.main_pdf_link` picks a read page's own full report from
  the links `_PDF_LINKS` reads; `run_fetch_job` (`follow`) loads it next
  and reports it in `linked`. `WebTools._browser_linked` takes it into the
  PDF library; `_browser_results` keeps what a window brought per address.
- `WebTools._copy_seen` keeps what servers stated about addresses of one
  file name and returns them newest first.

## Quotations and the saved copy (0.1.1.dev80)

- `verification.page_quotes` reads (page, quotation) pairs from a write's
  arguments; `_quotes_note` keeps them per file; `_quotes_verify` (awaited
  before the completion notice) asks `PdfLibrary.locate` where each
  quotation stands; `_quotes_gate` and `_quotes_footer` say what does not
  match.
- `run['_pdf_read_ids']` and `run['_pdf_read_paths']` name the PDFs whose
  pages were read; `_pdf_save` goes by them, and `run['_pdf_saved']` keeps
  what was saved by content.
- `selenium_worker.failure_record` and `_STEP` describe a failed job;
  `selenium_runner._failure` turns that into one line and copies the
  records out of the private folder.

## Ids, dated links, marks (0.1.1.dev82)

- `PdfToolMixin._pdf_id` resolves what an agent passed as `pdf_id`.
- `_TextHTML.dated_links` returns the same-host links whose words carry a
  year; `WebTools._text_result` adds them to a page's result.
- `verification.quotable` decides which words are looked up; `_page_of`
  reads a page or a range; `_quotes_mark` (after the one send-back) writes
  the mark through `_quotes_mark_file` and records a receipt.

## Corrections, tables, addresses (0.1.1.dev83)

- `VerificationMixin._quotes_correct` (before the completion notice)
  rewrites page references through `_quotes_rewrite` /
  `_quotes_rewrite_file`, which `_quotes_mark` also uses for its marks.
- `_tables_check`, `_tables_gate`, `_tables_footer`: a requested table.
- `webtools.citable_url` cleans the address a result shows.
- `selenium_worker.window_gone` / `error_words` classify an error of the
  fetch window; `selenium_runner` keeps records for `closed` and `timeout`.

## Heavy pages and the report's own address (0.1.1.dev84)

- `selenium_worker._fetch_options` sets `page_load_strategy = 'eager'`;
  `run_fetch_job.watch` accepts an interactive document after ten seconds
  and stops a page that does not answer.
- `webtools.report_address` gives the report that belongs to an issue's
  page; `WebTools._report_instead` asks for it when the page fails.
- `harness._comma_tables` compares lines with the rows of given tables for
  every separator, not only commas.

## What is asked to be made, and by whom (0.1.1.dev85)

- `verification.output_names` reads producing words behind a name and
  reading words only right behind it (`_IN_NEXT`, `_LIST_NEXT`);
  `_outputs_note_request` no longer exempts a name that lies directly in
  a permitted folder.
- `VerificationMixin._assignment_undone` (worker reports),
  `_main_pdf_unread` / `_main_pdf_gate` / `_main_pdf_footer`.
- `Engine.execute_tool` counts every tool outside `TALK_TOOLS` in
  `agent._work_calls`.

## Lists and stated folders (0.1.1.dev86)

- `verification.file_roles` (and `output_names`) take the list marker off
  each line, and carry `_introduces_outputs` of the last prose sentence to
  the lines of the list after it.
- `VerificationMixin._stated_folders` reads the folder a request names for
  saving; `_outputs_note_request` asks only there whether a file exists.

## The review before completion (0.1.1.dev88)

`VerificationMixin._review_gate` is the last of the completion notices.
It creates the reviewer through `_new_agent` (`read_only`, `_reviewer`,
`_settled`: the coordinator neither accepts its report by rule nor counts
it among its workers), keeps `run['_review']` (requested, reported or
skipped), and `_review_footer` writes the outcome under the result.
A verdict of "fix" with no file saved since the report, after the one
send-back, is `_review_unaddressed`: `_review_header` stands at the head of
the result, `_run_status` ends the run as `incomplete`
(`run_status_reason` gives `review_unaddressed`), and
`deliverables.unaddressed` is published with the run. The send-back is an
event of kind `review`. `_review_settle` looks at a report that the gate
never saw (the coordinator ended without it) once everyone has ended.
`Engine.review_default` is the default of the `review` key of a run;
tests and scripted fixtures set it to False.

## Slides with a design (0.1.1.dev73)

`workbench/slides.py` validates `pptx_write`'s slides (`slide`, `design`),
measures text (`lines_needed`, `height_needed`, `fit`, `split`) and draws
(`Deck`): every slide is built on the library's "Title Only" layout, a list
on "Title and Content", so titles and lists stay what an outline view goes
by. `harness.ToolExecutor._pptx` calls `slides.build` and adds its report to
the save result. The engine shows the long form of `pptx_write` and
`SLIDES_POLICY` only when `_slides_relevant(run)`.

## Shapes on a canvas, SVG, and the picture of a slide (0.1.1.dev106)

- `workbench/drawing.py` turns the `shapes` of a canvas slide into plain
  records in inches ("prims") and writes them with python-pptx:
  `canvas(items, colors, width, height, top)` gives `(prims, adjusted,
  to_fix)`, `write(deck, target, prims)` adds them to the slide. One
  canvas unit is 1/120 inch (`UNIT`). Containers (`row`, `column`,
  `grid`, `flow`, `group`) place their children and then are gone;
  connectors are resolved last (`connect`), from the side of each shape
  that faces the other, and glued to the four connection sites of the
  shapes whose sites are known (`SITES`).
- What the library does not offer is written into the XML by hand:
  free forms with curves (`a:custGeom`), see-through colours
  (`a:alpha`), gradients (`a:gradFill`), arrowheads, a bent connector
  that starts downward (the frame turned a quarter). `p:style` is
  removed from every shape so the template's blue fill and shadow never
  show.
- `drawing.svg` reads an SVG text with the standard library's parser
  after refusing `<!DOCTYPE` and `<!ENTITY`; `href` is followed only to
  an id inside the same text (`use`, gradients). Every shape is brought
  to slide coordinates by its transforms; a rectangle or ellipse that is
  turned or skewed becomes a path.
- `drawing.check` compares the frames of the prims: outside the slide,
  over the title, two texts overlapping, text behind a later opaque
  shape. `Deck._canvas` in `slides.py` collects the notes with the
  slide's number; `slides.build` returns them as `to_fix`.
- `workbench/slideview.py` (`render(presentation, number, grid=False)`)
  draws one slide of a loaded presentation with Pillow: background,
  placeholders by their layout's place, preset shapes by outlines of
  their own (`preset`), free forms (`custom`), connectors, text wrapped
  by measured widths, tables, simple charts, groups with their child
  transform. Embedded pictures are not decoded (a grey box). Fonts are
  looked up by family among those installed (`_FAMILIES`). Pillow is
  not a new package: python-pptx requires it, and it is pinned in
  `requirements.lock`.
- `pptx_read` lists a group as `{"shape": n, "group": [...]}` with the
  texts of the shapes inside it (`harness._group_words`); the numbering
  of the slide's own shapes, which `pptx_edit` goes by, is unchanged.
- `ToolExecutor.slide_picture` (tool `pptx_view`) keeps the PNG in
  `ToolExecutor.pictures` under a one-time id; `Engine._slide_view_attach`
  takes it from there into `agent._screen` with `kind: 'slide'`, the
  same single slot the screen picture uses, so the rules of that slot
  hold (one picture, beside the result, dropped when the result leaves
  the context, refusal by HTTP 400/413/415/422 answered once without the
  picture). `providers._picture_text` words the item for a slide.
- `Engine.slide_picture(run_id, name, slide, grid)` serves the page: the
  name is looked up in the run's saved files (`_saved_paths`, or the
  archived deliverables), the file is loaded through the same checked
  loader as `pptx_read`, and the PNG is returned as base64 in JSON. The
  page shows it as a `data:` image (the content security policy allows
  no `blob:`).

## Parts of a deck, templates, pictures, alignment, previews, icons (0.1.1.dev107)

- **What a deck remembers** (`workbench/deckedit.py`). `after_build`
  writes one custom XML part into the file: the design the deck was
  written with and, per slide id, the slide as `pptx_write` took it
  plus `fingerprint(slide)` (a hash over places, sizes, texts, colours
  and the hashes of pictures). `held(presentation)` returns only the
  records whose print still matches. `apply(presentation, operations,
  deck_for)` works on a `_Changes` object: a described slide is changed
  in its description and drawn again (`Deck` of `slides.py`), any other
  slide is changed in the XML as it stands. Numbers in operations mean
  the deck before the call. The stored description is data from a file:
  it goes through the same validation as an argument of `pptx_write`.
- **Diagrams** are functions in `drawing.py` that turn content into the
  same prims the other shapes give (`part_of` marks the prims of one
  diagram so the checks treat them as one figure).
- **Template mode** (`slides.py`, `Template`). The template is loaded as
  the presentation to write into, its own slides are taken out, and a
  layout is chosen for each kind of slide (cover, section, title and
  body, title only). The room for content is the place the body layout
  keeps for it; colours come from the theme part (`decktheme`). A template of another size is laid out 7.5 inches high and
  scaled when written (`Template.zoom`, `finish(slide)`). The setting is
  `config['slides']['template']` (validated in `config.py`; passed to
  `ToolExecutor`); `engine` adds `TEMPLATE_POLICY` to the guidance when
  it is set.
- **Pictures** (`workbench/pictures.py`). `prepare(data)` decodes with
  Pillow restricted to the one format the first bytes name, applies the
  orientation, rebuilds the image from its raw pixels (so nothing but
  pixels is written out), and saves PNG or JPEG. `harness._picture_file`
  is the only reader: suffix first, then `PathHarness.read_bytes` with
  the size cap. `Deck.stored(raw)` replaces paths by `kept:<sha1>`
  before the description is kept; `Deck.picture('kept:…')` finds the
  image part in the package again. `slideview` draws pictures with
  their crop (`a:srcRect`).
- **Arrange and polish** (`drawing.py`). `sheet(items, colors, width,
  height, top, pictures, arrange)` returns `{prims, adjusted, to_fix,
  to_polish}`; `arrange_boxes` works on boxes by id and returns the ids
  that changed size, `_arrange` moves the prims (a group, a free form
  and a line move as one) and fits text again; connectors are resolved
  afterwards. `polish(prims, canvas)` and `slides.finish_notes(items)`
  give `to_polish`.
- **Previews.** `Engine._saved_file(run_id, name, suffixes)` is the one
  lookup for every preview: a file name among the files the run saved,
  for a live run or an archived one. `workbench/filepreview.py` turns
  bytes into plain data (`document`, `sheets`, `table`, `text`,
  `picture`) or, for a web page, into one self-contained HTML text
  (`app(data, sibling)`; only files the same run saved are inlined).
  `server.py` answers `/api/runs/{id}/app-preview` with a
  `SandboxedPage`, which the header middleware gives the policy of
  `filepreview.app_policy(scripts)` in place of the application's own;
  the route refuses any request that is not a same-origin iframe load.
  The page (`static/app.js`, `renderFilePreview`) builds everything
  else with `textContent`; the frame's `sandbox` attribute repeats what
  the header says.
- **Icons** (`workbench/icons.py`): SVG fragments on a 24 x 24 grid,
  drawn through the same `drawing.svg` path as a model's own SVG, so an
  icon is a group of shapes with no new writer code.
- **The built-in skill** (`workbench/skills.py`, `builtin()`,
  `builtin_skill(name)`): `workbench/builtin_skills/<name>/SKILL.md` is
  read once per process, straight from the application's own folder
  (which the path rules deny to agents) and parsed with the same front
  matter reader as any skill. It is not part of `SkillCatalog.public()`
  (the skills of the read folders, their limits and the `read_skill`
  tool are as before); `SkillCatalog.read` and `named` know it by its id
  `sha256("builtin:" + name)`. `Engine._slides_policy` appends
  `_slide_skill_policy(run)`: the body of `slide-craft` without its
  front matter, unless `_slide_skill(run)` finds it among the named
  skills or finds a named skill whose name or description mentions
  slides. `_slide_skill_said` writes the one line of the run log from
  the three places slides become part of a run (its start, a later
  message, a pptx tool). `Engine.skill_catalog()` adds `builtin` for the
  settings screen.
