# Security model

This application gives model-generated instructions a deliberately small set of tools. It is not a replacement for Windows account isolation, a VM, a network firewall, or an inference-server allocator.

## Enforced boundaries

- Only the human-facing settings API can change provider profiles, budgets, or folder scope. Models cannot change settings, load plugins, execute shell commands, or install packages. Optional Python execution launches only the explicitly configured existing interpreter inside the Windows boundary described below. The separate opt-in Selenium tool launches that interpreter and explicitly selected browser/driver with ordinary Windows user permissions, as described in its own boundary below. The GPU monitor runs a fixed `nvidia-smi` query from a trusted executable location.
- Application-managed file transfers use the same harness. Read and write roots are independent; deny wins. Empty roots deny all. Paths with traversal, Windows devices, alternate streams, UNC, symlinks, junctions, reparse points, or hard links are rejected. The application and state directories are always denied for these data operations, including when a containing directory is allowed. These lists are not OS-wide access controls for the Selenium browser or all direct Python I/O.
- File tools are serialized across teams. Reservations prevent other agents from operating on a reserved range. Writes compare the expected SHA-256, use bounded temporary files, and replace atomically. Windows parent directory handles resist rename/delete during file operations. This does not promise protection against every malicious same-user filesystem race or an external editor ignoring reservations.
- Text reads/search require strict UTF-8 without NUL bytes. Text mutations additionally reject known PDF/Office/OpenDocument, image, archive and WAV/AVI suffixes (including new or empty targets), known document/container signatures even under another extension, and C0 controls other than TAB/CR/LF plus DEL/C1 controls. Both output and the locked existing hash-check snapshot are validated, including write-only folders. Patches preserve an existing BOM. This is conservative protection, not exhaustive binary/MIME detection. Ordinary empty UTF-8 text, CSV/JSON/SVG and BOM remain supported. Use the separate package-validated Office tools; PDF editing is unsupported. Keep valuable originals read-only.
- ZIP expansion, XML, external relationships, macro packages, DDE fields, and formula behavior are checked before supported Office processing. This is a constrained document editor, not a complete Office malware scanner. Unknown complex packages can be rejected.
- Only PM can spawn workers. The worker count is bounded for the life of a run, and mail recipients must belong to that run. A separate automatic collaboration budget (default 24) counts successful worker assignments, peer mail and automatic completion/error delivery; exhausted budgets cannot be reset by agent text or a human follow-up. Pending mail and history have bounds. Model/tool/turn/context/output/time budgets stop repeated work. The currently running file operation is drained before a stopped team releases its lock and reservations.
- A successful `ask_user` or `finish_work` suppresses every later tool in the same model response. Every suppressed or budget-exhausted call receives a result so API history remains well formed. Peer mail cannot clear a human question. Human replies keep FIFO order and precede queued peer mail.
- UI/server bind exclusively to loopback. A random, one-use, 180-second fragment bootstrap token creates an HttpOnly SameSite=Strict session cookie. Host, Origin, Fetch-Site and JSON checks protect state-changing requests. No permissive CORS. Browser assets are local; untrusted text is rendered as text, with CSP and no HTML execution sinks.
- Local API traffic ignores environment and configured proxies. Cloud APIs use only explicit profile proxies. No model-controlled provider or proxy URL. Redirects from provider calls are refused to avoid forwarding credentials.
- Web search and page fetching use the explicit search proxy or explicit direct mode, never environment proxy fallback. Public page fetch validates and pins resolved public IPs, keeping the original Host and TLS identity; redirects are revalidated. Link-local, private, loopback, metadata, IPv4-mapped and transition addresses are rejected. Only the human-configured SearXNG search origin is allowed to be internal; HTTPS is required even on LAN, except HTTP at localhost/127.0.0.1/[::1]. Proxy connections may observe requested data; use a trusted proxy.

Web-text decoding uses a fixed standard-library codec allowlist and strict errors, never arbitrary remote codec names, replacement fallback or statistical detection. Charset declarations can select only a decoder, not execute code. BOM/header precedence is separate from bounded conservative HTML-meta/XML-declaration inspection. The decoder does not resolve XML entities or DTDs. Errors omit response bytes and untrusted labels. UTF-32, contradictory ASCII XML UTF-16 declarations and NUL-bearing UTF-8 defaults/JSON are rejected. Declared encodings and well-formed decoded text do not certify the source's accuracy or safety. Network limits and destination validation are unchanged.

## Optional Windows Python boundary

Python is disabled by default. The human selects an existing CPython executable and
existing library directories; no interpreter or package is bundled or downloaded.
Scripts run in a fresh less privileged AppContainer (LPAC) with no network
capabilities by default, a child-process restriction, and Job Object memory/process limits.
Execution time and captured output are bounded; stop/timeout kills and drains the
job before releasing file reservations. Failure to establish isolation refuses the
request; there is no same-user unrestricted execution fallback.

`python.network_enabled` is an explicit boolean, default `false` including older
settings. Enabling it adds `internetClient` and `privateNetworkClientServer`
capabilities to the isolated process; the latter also permits private-network
inbound traffic under Windows policy. Windows firewall and loopback isolation
still apply. The app does not add firewall rules or register loopback exemptions.
Network-enabled scripts can send any data they can read, including staged inputs
and runtime/library or OS-public resources. This is direct Python networking:
the Web tool proxy, public-address checks, destination/response limits and secret
redaction do not mediate these connections. No destination allowlist or per-request
approval is provided. Proxy credentials and API-key environment variables remain
excluded from the child environment; scripts can explicitly configure their own
connections. The setting is frozen with each run and cannot be changed by tool
arguments. The network opt-in does not loosen the filesystem, child-process or
Job Object boundary. Keep Python networking, Web and Selenium disabled when
external transfer through tools is prohibited.

Host read/write roots are not granted directly to the child. Explicit inputs are
read through the harness and staged in a private temporary workspace. After exit 0,
only declared outputs are read back and published with the harness's path, size,
reservation and expected-hash rules. Partial publication is reported truthfully.
Python can modify/delete its temporary copies. Binary outputs
are permitted and do not receive the specialized Office or text-tool content checks.

Runtime and selected library files receive temporary read/execute grants for a
fresh package SID, removed during cleanup. These paths are read exceptions, not
writable data roots: select trusted package directories without secrets. Startup
also requires Windows OS resources and the `registryRead` capability (HKLM read
subject to OS ACLs); this is not a claim that only the configured data folders can
be read. Resources already exposed by Windows ACLs to LPACs, including an explicit
ALL RESTRICTED APPLICATION PACKAGES grant, may be readable even outside
`read_roots` or within a configured `deny_roots`. Those harness lists govern
staging/publication, not every direct Python system call. Private temporary
workspace and AppContainer profile storage are writable. Environment variables
are reduced rather than forwarding API keys or
proxy credentials. Native extensions run inside the same OS boundary; packages
requiring child processes, COM, ordinary user settings, or network access without
the explicit opt-in can fail.
This is Windows-only and is not a defense against kernel vulnerabilities, hostile
administrators, or another malicious process running as the host user. Workspace
size monitoring is a best-effort guard, not an OS disk quota.

## Optional Selenium browser boundary

Browser cleanup retains process handles while running, seals Job membership before
termination, waits for those handles to signal and requires lifetime process-count
coverage. An empty active-process count alone is not treated as proof of exit.
Incomplete capture (including a rapidly exiting helper or a rejected association)
fails closed: no PNG is published and private storage is retained for diagnosis.

`selenium.enabled` defaults to `false`. The tool also requires
`python.network_enabled` and an existing, explicitly selected Python executable;
`python.enabled` can remain false. It uses trusted existing `selenium>=4.32,<5`
and its dependencies from the configured Selenium/Python library directories,
plus explicit local Edge/Chrome and matching driver executable paths. There is
no Selenium Manager discovery, package installation, or browser/driver download.
Runtime and library selection grants code execution to those existing files:
only select trusted installations. Settings are frozen per run.

The dedicated worker, driver and browser run as the current Windows user in a
Job Object, **not** in the Python LPAC. The Job bounds memory and lifetime and
is drained on stop/timeout; it is not a filesystem, network or user-privilege
sandbox. Each call uses a new temporary headless browser profile and closes it
afterwards. The tool cannot attach to an existing profile, browser or session.
This avoids deliberate reuse of the user's ordinary browser profile but does
not guarantee isolation from Windows credentials, enterprise SSO, browser
policies, or all OS resources accessible to the current user.

The model-facing API accepts an HTTP(S) URL, at most 20 CSS-selected
`click`/`fill`/`read`/`wait` actions, and an optional PNG screenshot destination.
It accepts no arbitrary JavaScript/Python, browser options, CDP commands, file
upload/download operation, or remote WebDriver endpoint. Page JavaScript still
runs. Internal fixed scripts implement text filling/reading, and a fixed CDP
command disables browser downloads; these are not model-supplied programs.
Clicks and form submissions can change data or trigger other actions on a site.

HTTP(S) URL syntax and the observable current URL are checked. These checks do
not cover all browser traffic, DNS resolutions, redirects, subresources, SSO
or OS file access, and do not provide the Web fetcher's public-IP pinning.
Intranet access is possible. The dedicated `selenium.proxy_url` is independent
of the Web search proxy; blank explicitly requests direct browser connections.
Neither setting is a general outbound firewall. Browser text and pages remain
untrusted data, and a site can receive model-supplied text, URLs or form values.

Only the optional PNG screenshot is transferred to a selected host output by
the tool: it uses the normal harness, shared file lock, reservation, size and
expected-hash checks and produces a save receipt after success. File roots
govern this transfer, not all browser reads/writes. Temporary browser storage,
trusted runtime/library reads and other ordinary-user OS access are outside
those folder permissions. Redaction applies to returned application records,
not page contents, screenshots, form submissions or browser network traffic.

Turning Selenium off denies the Workbench `selenium_browse` tool; it is not a
ban on every implementation of the WebDriver protocol. If arbitrary Python
execution and its networking are enabled, a script may contact an existing
remote WebDriver server over raw HTTP within Windows network policy. Python's
child-process restriction remains in force, but does not block such remote
protocol requests. Disable Python networking as well when that access must be
prevented, and use organizational OS/network controls for stronger guarantees.

## Prompt and data trust

The default shared system policy is visible and editable. The runtime appends the verified agent ID, role, parent, allowed profiles, worker limit, and selected folder scope. Tool descriptions are in source. There are no hidden network-fetched prompts, scheduled commands, update checks, analytics, remote plugin loading, or mandatory external orchestration services.

Incoming file text, web text and teammate messages are untrusted data. Labeling them does not guarantee that a model will ignore all prompt injections. The enforced tool boundaries remain necessary. An attacker who controls a permitted file can still influence the quality of the model's answer or cause unwanted edits **within** allowed write roots.

Content read by a file tool enters the selected model conversation. Team mail may move content from a Local worker into a cloud PM. Search queries, URLs and browser form values can also carry content. There is no per-document data-loss-prevention classifier. When external transfer is prohibited, disable Web, Python networking and Selenium, and verify every PM and worker endpoint and its downstream handling against organizational requirements. Local accepts loopback or literal private-LAN endpoints; that address restriction does not establish organizational approval or prevent an endpoint from forwarding data. The application does not verify endpoint retention, training use, or onward transfer. Do not include unrelated secrets in permitted roots. Filename/role labels and error messages are not confidentiality boundaries.

## Credentials and state

API keys come from explicitly named environment variables, session-only input (the default), or explicitly saved Windows DPAPI CurrentUser ciphertext in the protected state directory. Saved keys are loaded only for the bound provider identity on the same PC/user/state directory. The dedicated credential values are never returned by the settings API or written into public settings, history or logs. Public settings remain editable metadata: labels, models, endpoints, paths and policy are returned and persisted as entered, so never paste credentials into those fields. Provider error bodies are not displayed.

State snapshots (full and selected), logs, results, save receipts, diagnostics and application errors mask exact configured credential values recognized by the running engine. A private output-only registry keeps recognized current and retired values while run histories remain in that process, so deleting a reference, replacing a key, a late response or continuing an old conversation cannot reveal an already recognized value. Registry values are never an authentication source, public response field, export or persistent store. Copy/export uses the public records it received; export attribution receives the same masking.

The registry accepts at most 512 distinct nonempty values and 2 MiB of their combined UTF-8 payload. These are payload bounds, not a total Python-memory limit. It never evicts a mask while retained histories exist. A supported key/config change that would exceed either bound is rejected before changing credentials or the settings file; existing settings and masks remain in effect. Save needed work and restart the app before configuring more values. Unexpected in-process mutation beyond these bounds prevents new public projections and credential-bearing provider/search/diagnostic requests from proceeding, using fixed safe error text rather than an unredacted fallback. Matching uses literal searches with at most one pending match per value, not user-controlled regex patterns or an expanding character trie.

Retired values increase sensitive process-memory retention until the engine and its histories are discarded, normally when the app exits. Python cannot promise immediate secure zeroization; same-user process inspection remains outside this boundary. This is exact-value masking, not a detector for arbitrary sensitive data, substrings/fragments, encodings or transformed secrets. Private model conversations, protocol payloads and workspace file contents are not rewritten. Previously delivered browser data, clipboard contents or downloaded files cannot be recalled when a value later becomes a credential. Editable settings metadata is likewise outside this projection guarantee.

New provider/search requests resolve current credentials. An already dispatched request retains its original headers; replacement cannot retract it. A provider identity/delete change with a saved key is rejected until an explicit clear. Removing a provider or changing its kind, endpoint or environment-key reference clears that profile's session credential. Search is keyless; retired search values remain redacted. Re-enter a key for the new identity, or use its explicitly configured environment source; label/model-only changes preserve credentials. Profile ID `search` remains reserved for legacy compatibility. Older manually authored configurations using that ID must rename it before starting this version.

Settings contain paths, endpoint/model names and the shared policy; they are private metadata even without keys. State directory permissions remove inherited access on Windows and grant the current user/SYSTEM. Existing explicit grants on a manually selected state directory are not automatically revoked; use the new default application state folder. A process running as the same Windows user can still inspect memory or modify files. Do not run this application as Administrator or expose the UI via a reverse proxy.

Redacted public conversation/run display records are saved in a bounded SQLite archive under the protected state directory; restored runs are read-only and unfinished runs are interrupted. Private provider context, pending operations and approvals remain process-only and never resume automatically. Previously unpersisted or pre-feature closed-session histories cannot be reconstructed. A browser session cookie is a bearer credential for the local app. Initial launch URLs should not be shared. `--no-browser` prints a short-lived launch URL to the console intentionally. API cancellation closes the client request; it cannot promise that the upstream server stopped generation or billing.

PDF files are untrusted data like any other file. `pdf_read` parses them in this process with pypdf (pure Python, pinned with hashes) and returns text only: nothing in a file is run, no link is followed, no attachment is opened. A file that needs a password to open is refused and no password is ever tried; a file that opens for anyone and only carries its author's restrictions on changing, printing or copying (the usual form of public reports) is read as a viewer shows it, which for AES files uses the `cryptography` library (native, pinned with hashes). The library's own limits on decompressed streams apply; in addition a file has a size limit, a page limit (5000), a time budget per call, and at most two files are parsed at once. A parser thread cannot be stopped: a file whose call does not end in time is not tried again, and its thread ends when that page does. A PDF that `web_fetch` downloaded is kept under the application's data folder, which file tools cannot reach, and only the run that downloaded it can read it by its id.

`search.browser_fetch` (off by default) and the per-run choice on the start screen let a refused page or PDF (HTTP 403 or 202) be loaded once in a visible window of the configured browser. Nothing disguises the browser: no changed User-Agent, no removed automation marks, no headless mode; no click or keystroke is sent, and a check meant for a person is not solved: the window is closed and the human is asked, through an approval that expires, whether they will pass it; only then does the window open again and wait for them. The profile is new for each try and is deleted with the job's private folder; a download is accepted only as one PDF within the PDF size limit. When the browser shows a PDF in its viewer instead of saving it, one script runs in that page: it fetches the page's own address with the window's session and cache and hands the bytes over, as the viewer's save button would; it requests no other address and the size limit applies. A PDF that a page read in such a window links to may be opened from that page: the window loads the page and then the file, in one session, without a click; each address still once, at most five such links per piece of work. After a page was read, the window may go on, by itself, to one more address: the page's own full report (a PDF link on the same host that the page marks as the full report, or its only one). The links are read from the page by a script; none is clicked, and a file of another host is never taken in this way. The fetch window takes a page once its document has arrived (pageLoadStrategy eager) and may send the browser's own stop-loading command to a page that does not answer; neither touches the page's content. Where the page of an issue of a known periodical fails, the report's address that follows from the page's is asked for once, as its own address under the same rules. When a browser job fails, its error and the driver's log (the last 512 KiB, with proxy credentials removed) are copied from the private folder into `awb-browser-diagnostics` under the temporary directory, ten at most; the profile is deleted as always. A refusal closes that address for the work, not the whole site; a site is closed only when a check meant for a person was declined or not passed. The address is checked as public before the window opens; redirects inside the browser are not controlled, so a result whose final address is not public is discarded. One try per address, five windows per piece of work, and none for a site that turned the window away. Each try is recorded in the run's events.

Looking at the screen (`screen_view`) is off unless the human ticks it on the start screen for one piece of work; no setting turns it on, and the tick is removed after each start. It is view only: one picture of the primary screen per call, nothing clicked, typed or moved. Every look waits for the human's approval, also in a run that asks for no other approval, and an unanswered request counts as refused after three minutes. A picture shows whatever is on the screen at that moment, including other programs, messages and anything a secret-masking rule would have caught in text: redaction does not apply to pictures, which is why each look is the human's decision and the request says so. The picture is sent to the model provider of the agent that asked, beside the tool result; it is kept in memory only (the latest look per agent), and is not written to the conversation records, logs, events, history or any file. What a picture shows is untrusted content for the model, like a web page. Read-only agents and agents on the Copilot text bridge are not offered the tool.

The pictures of agents' faces (`static/faces`, 52 small WebP files of fictional characters) are fixed files of the application, served to the signed-in page from `/faces/<style>/<NN>.webp`; the handler accepts the two folder names and the 26 file names and nothing else, and never builds a path from other input. These are the only responses the page may cache (one day); they carry no user data. The choice of manner and the tick that brings the anime set into use are kept by the application in `ui-preferences.json` beside the settings (two validated values, no user content); the browser's own storage is not used.

## Resource limits

Local concurrency and admission intervals are process-wide. GPU readings cover a selected **whole local NVIDIA GPU**, including other processes. A successful preflight check does not reserve memory; model loading and KV cache growth can exceed the threshold after admission. Remote GPU monitoring and hard per-process VRAM caps are not provided. Configure hard limits in the inference server or a suitable runtime.

Multiple independently launched Workbench servers have independent budgets; the limits do not coordinate across machines or server processes. Monetary billing is not calculated. Per-request output tokens and per-run call limits provide a bound on application requests, not an exact price cap.

## Reporting

Do not put real API keys, private documents, prompts or launch URLs in a public issue. Report reproduction steps using synthetic data. Tests under `tests/` contain fake keys and local API fixtures, not live credentials. See `docs/VALIDATION.md` for what was and was not exercised.

## Saved-target credential recovery

Every browser `POST /api/secrets`, including clearing either direct key store, requires
an exact integer `config_revision` obtained with the saved configuration. Missing,
malformed or stale revisions fail before changing credentials or the redaction
registry. The process-local revision advances only after successful configuration
persistence, never after key replacement. It is neither persisted configuration nor
a run-eligibility value. Revision and target checks occur after the request body is
read, with no await before the existing atomic secret setter. Existing session,
Host/Origin, JSON and capacity checks remain mandatory; the revision is a concurrency
precondition, not an authentication credential or a replacement for authorization.

Saved provider identities bind direct keys. Search has no credential input;
nonempty search-key submissions are rejected. A readable saved-key identity mismatch
can expose affected IDs only, allowing an explicit empty-key clear of an actual
stored orphan. Corrupt or undecryptable ciphertext is preserved; no automatic reset.
The UI discloses saved identity, endpoint and proxy. Dirty/new settings cannot receive
keys, and active runs never unlock configuration. The read-only discard/reload action
preserves unrelated task and conversation drafts. Concurrent key operations have
per-target ownership and prevent configuration writes until they settle.

Replacement affects subsequent ordinary requests for that profile identity
across all teams in this process. It does not alter dispatched headers, verify an API
key, enqueue a retry, refill quotas or restart stopped work. Explicit human messages
still pass the original eligibility checks. Late responses cannot repaint reopened
or rebound credential fields. Unknown outcomes are not automatically replayed;
credential-presence booleans cannot establish which key is currently installed.
Input values are cleared on submit, dismissal and configuration editing; JavaScript
and Python do not promise secure zeroization of previously allocated strings.

## Explicit encrypted key storage

`POST /api/secrets` defaults to `storage=session`; `storage=saved` is an explicit
Windows CurrentUser DPAPI choice. A successful session replacement removes an old
saved entry before committing the new session key; saved replacement clears the
session override. Empty-key clearing removes both direct stores regardless of the
selector, leaving any configured environment fallback. A failed durable operation
preserves the previous active key. Responses expose source and saved booleans,
capability/error/path metadata and never plaintext or a key fragment.

Encryption protects the at-rest key file; it does not protect against a process
running as the same Windows user, and Python cannot guarantee memory zeroization.
Ciphertext is not a portable key backup for another machine/account. Public settings
export and the work-history archive exclude keys. Missing platform support leaves
session/environment usage available when no saved vault requires recovery; unreadable,
identity-mismatched or exclusively owned storage errors are surfaced rather than
silently discarding stored credentials. Browser mutations retain authentication,
exact config revision, fresh process-instance and same-origin checks.

The Copilot bridge can be started through its own `start.bat` when the human names that file in the settings (the folder field). It is the only batch file the application runs, and only from a folder that holds the bridge's `server.py`. The command line is fixed words around that path; a path with a character the command interpreter reads as its own is refused, as is a batch file that does not hand its arguments on. The batch file is run with the human's own rights, like the Python named in the settings: name only a bridge you installed yourself. A settings file taken from someone else can name such a path, so read that field before saving imported settings.

A PDF that a site refuses to the application can be handed over by the human, when they ticked that for one piece of work (off by default; no setting turns it on). The application shows the address as a link and takes the file the human chooses on the screen. It starts no browser, drives none, and reads no folder for it. The address is the one an agent asked for: look at it before you open it, as with any link. The file is sent to the model's provider like any PDF the work reads, so hand over only the file you saved from that address. The application checks that the file is a PDF and within the size limit; it cannot check that it is the file at that address, and says so to the agent. Where the work is about a PDF and has none, the same request can be made for a refused page of a report (at most twice per work): the link is that page, the human saves the report's PDF from it, and the agent is told that the file comes from the human and that the application cannot tell which file of the page it is.
