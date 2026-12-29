# Direct chat connection status

The **local runtime** is not an AI provider. Client support and network reachability are separate requirements.

- The Qpeo connector in ChatGPT is reachable, but a bridge ping alone does not prove a phone connection. The old Modal runner is a cloud sandbox.
- Claude custom connectors (including Free with one custom connector) connect from Anthropic infrastructure, not the phone: [network requirements](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp).
- ChatGPT custom MCP supports a public HTTPS endpoint or Secure MCP Tunnel subject to account/workspace capabilities: [connection requirements](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).
- A local-capable third-party MCP client can connect to loopback if it supports the transport and bearer authentication; model/provider access is a separate requirement. The test in this repository is a real local HTTP client, not a claim of compatibility with a particular mobile AI app.

No public endpoint, external relay, provider API key, browser extension, additional account, or new client was provisioned. Do not forward the loopback port. GitHub is source distribution only.

## Compact direct MCP profile (0.8.0)

For supported clients that can reach the same device, the local engine can advertise one tool, `qpeo`, instead of the standard catalogue. Development command (not an automatic installer):

```sh
python3 qpeo-universal.py --http --http-compact
```

The default remains read-only. Owner opt-in `--http-write` enables scoped file operations; trusted shell is intentionally unavailable in the compact profile. The HTTP endpoint and bearer protection remain unchanged. A single call can group up to six operations. The payload byte budget defaults to 2400 (1200–6000). Oversize results are explicitly omitted and no remaining operations are executed; narrow a read or inspect state before retrying an edit. No claim is made that the byte budget equals model token usage.

Example single tool arguments:

```json
{"ops":[{"tool":"context","args":{"query":"calculator add","mode":"focus","budget_bytes":1200}},{"tool":"read","args":{"path":"calculator.py","lines":20}}],"budget_bytes":2400}
```

Offline loopback fixture test with the read-only profile: standard advertised tool list 5046 UTF-8 JSON bytes (9 tools), compact list 907 bytes (1 tool), 82.0% smaller catalogue. This measures serialized schema payload only, **not model tokens or quota**. Both profiles remain available; existing stdio and Workbench configuration are unaffected.

## Next decision

To connect native cloud-hosted chat services directly to the phone, an authorized provider tunnel or a suitably authenticated remote gateway would be necessary where the provider requires cloud-side access. That is a change from the current no-relay requirement, not an automatic step. Do not use a public tunnel or deploy a bridge without the user's approval. Keep the existing cloud connector separate from the phone runtime until its supported local transport and ownership/permissions have been verified.

## Experimental action links (0.8.1)

This is a **partial local handoff**, not a native MCP connection from ChatGPT or Claude. It is optional and does not replace the existing HTTP profile or Workbench. No new account, browser extension, provider API key, public endpoint or relay is involved.

Development command: `python3 qpeo-universal.py --desk --desk-links` (same loopback Desk port, 8765). The local page supplies a short introductory prompt. A compatible chat UI can display an action link; opening it fills the local review form, not an execution endpoint. Examples of fragment forms:

- `/#s` — status
- `/#c=high%20score` — focused context (1200-byte budget)
- `/#t=echo-drift` — bounded tree
- `/#q=` followed by percent-encoded compact JSON for up to six file operations, e.g. a targeted edit. The raw request must be at most 6000 bytes, fragment at most 12000 characters. Long writes are not suitable for URLs and may need the original packet workflow. URL encoding can increase payload size; no model token saving is claimed.

The fragment is removed from browser history/address after decoding and never sent in the HTTP request. A user must inspect the entire packet and explicitly approve it; loading a link never invokes a tool. Treat links as untrusted. Only local-origin, authenticated POST requests can invoke the engine, and the optional profile rejects shell operations even if requested together with a valid edit. File edits still require review. Results are bounded (2400 bytes by default, excluding a small receipt); a user can share the result through the native share sheet if supported or copy it manually. Nothing automatically transmits project data to a provider. A second review is needed before sharing file contents.

Tested: actual local HTTP requests and fixture edits; authentication, origin/host checks, prohibited operations and path traversal. When Node is available, a simulated DOM checks link decoding, explicit confirmation, and no automatic execution or sharing. **Not tested in a real browser or on Android:** the test host lacks a working browser executable. AI apps may suppress loopback links or not accept shared text in the current conversation. This workflow still requires returning results to the model and cannot be advertised as autonomous, provider-universal, or a token savings result. It is not deployed automatically.

A two-way fully automatic browser bridge requires a supported, cooperating browser-side integration. A webpage cannot generally access another origin's chat DOM, and browser CSP, Local Network Access, and Cross-Origin-Opener-Policy further constrain direct requests and popup messaging. Do not disable these protections. See [Chrome Local Network Access](https://developer.chrome.com/docs/modern-web-guidance/guides/security/local-network-access) and [MDN COOP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cross-Origin-Opener-Policy). The native cloud connectors still have the network restrictions documented above. This experiment does not remove those restrictions.

## First real phone trial (0.8.2)

`python3 qpeo-universal.py --phone-trial` runs only a temporary isolated game-score fixture on `127.0.0.1:8769`. No installation, Codex, provider credential, model invocation, or private workspace is involved. The phone owner can download a pinned source revision, verify its SHA-256, and start it with one command. The service stops with Ctrl+C and removes its temporary fixture. It cannot run arbitrary commands or accept arbitrary edits. The local page still requires explicit review; after an approved request, it verifies the exact expected file and runs three actual Python unit tests. A successful trial cannot be replayed.

From the AI chat, open one Markdown link to `http://127.0.0.1:8769/#q=` with this percent-encoded compact JSON payload:

```json
{"ops":[{"tool":"read","args":{"path":"game_rules.py"}},{"tool":"edit","args":{"path":"game_rules.py","changes":[{"old":"base + multiplier","new":"base * multiplier"}]}}]}
```

The review form should be filled immediately, with execution still disabled until the user checks the approval box. The resulting short receipt contains `phone_trial`, a random challenge, `actual_file_edit`, `unit_tests`, operation count, and measured request/tool-result byte lengths. It is safe to return this fixture-only receipt or screenshot to the chat. It does not expose project data and does not claim model token savings. If the app refuses the localhost link or strips the fragment, record that as a real compatibility failure (do not pretend that typing or pasting the packet establishes direct integration).

`devtools/test_phone_trial.py` exercises actual HTTP requests, verifies the three tests after a code edit, blocks unauthorized operations and replay, asserts that a sentinel in the production workspace is unchanged, and verifies temporary cleanup on Ctrl+C. All of this is an offline fixture validation, not a mobile or AI-provider compatibility result. This is the first point where a user-device test is required.

### Android client result — 2026-12-29

**Observed on device:** the pinned v0.8.2 trial downloaded, passed its SHA-256 check and printed `Qpeo Phone Trial READY` on loopback. Both the interactive chat button and ordinary Markdown action link failed to open from ChatGPT Android, as reported by the device owner. The exact client/browser failure mechanism was not determined. No approval request, local edit, unit-test receipt, or two-way model feedback was observed on the phone. No model-token measurement was made. The local trial is therefore **not compatible with the tested direct chat-link workflow**; offline tests are not evidence to the contrary.

Keep action links experimental. Do not repeat this test, ask the owner to paste localhost URLs/JSON, or claim that a successful local server startup establishes a native connector. Stop the disposable trial with Ctrl+C. No production update is required.

**Integration gate:** before implementing another transport or asking for another device test, identify a supported, cooperating client interface that can bridge both requests and results on Android, without extracting account credentials, bypassing browser/app restrictions, requiring a separate model API key, or relaying workspace traffic through a new cloud service. A provider-supported remote tunnel is a distinct transport option requiring a change to the no-relay constraint and explicit owner approval. Retain the local runtime as-is while this gate remains unmet; do not present a one-way launcher as an autonomous agent.

## Browser-native WebMCP candidate (0.8.3)

Unlike cloud-side MCP connectors and action links, WebMCP registers a structured tool inside a local webpage. A cooperating browser AI can invoke its JavaScript callback, which calls Qpeo through authenticated same-origin loopback HTTP, then returns a compact result to the assistant. No Qpeo relay, separate provider key, clipboard, website injection, or cloud execution is involved. The browser/model provider may receive prompt and tool-result content as part of inference; local execution does not imply offline inference.

Evidence checked 2026-12-29:

- [WebMCP implementation status](https://github.com/webmachinelearning/webmcp/blob/main/implementation-status.md) lists Brave Leo support from 1.102.2, expected stable release January 5, 2027; ChatGPT Desktop is listed, not Android.
- [Brave issue 55232](https://github.com/brave/brave-browser/issues/55232) is closed and Android/Desktop-labelled; the documented workflow opens a page, opens Leo, invokes a site tool, asks the user for permission and returns its result. [Brave core PR 40616](https://github.com/brave/brave-core/pull/40616) enabled the feature by default and was merged November 12, 2026. [Official releases](https://github.com/brave/brave-browser/releases) include Android beta builds at newer versions. This is a candidate, not proof of free-tier or local-origin functionality on the owner's device.
- [Brave Leo](https://brave.com/leo/) offers free AI chat on Android without a separate model account/API key. Actual free-model tool-calling availability must be verified; provider quotas still apply.
- [WebMCP imperative API](https://developer.chrome.com/docs/ai/webmcp/imperative-api) documents `document.modelContext.registerTool`, with older implementations using `navigator.modelContext`. No polyfill can make a non-cooperating assistant invoke tools.

Development command: `python3 qpeo-universal.py --webmcp-trial`. Loopback port 8770, temporary game scoring fixture only. The page detects native feature support; no tools are registered until the user explicitly arms the trial. A single `qpeo` tool reads the fixture and returns a fresh challenge; the assistant must use that returned challenge and supply the exact repair in a separate call. The server invokes the existing local Engine read/edit, verifies file contents and runs three real unit tests. Only the fixture is accessible, no shell or arbitrary path/input, no cross-origin tool exposure. Successful edit terminates the authorization. The receipt measures tool request bytes and prior response bytes, not model token consumption.

`devtools/test_webmcp_trial.py` tests the actual localhost listener and Engine, incorrect challenge and unauthorized calls, separate read/edit round trip, real 3/3 unit tests, replay denial, production sentinel and cleanup. When Node is present it exercises the page's actual `registerTool` callback through a simulated WebMCP registry and real HTTP. A local browser binary and actual Leo model are not available in the test environment, so real Android WebMCP registration, loopback-origin support and free-model execution remain **unverified**. The adapter is an isolated trial; do not replace the installed runtime or add production access until a real assistant completes the round trip. The browser must be opened locally once; no per-tool command transfer is intended.

### First Android WebMCP read and compatibility fix (0.8.4)

On 2026-12-29 the device owner reported Brave Beta Leo displayed the Qpeo WebMCP tool, read the actual buggy score function and returned the fresh local challenge. This is evidence of browser-native tool discovery and a successful read/result round trip on the phone. The edit was reported unsuccessful after repeated empty outputs; no successful on-device unit-test receipt was observed. The exact edit request was not captured, so the root cause is not proven. Leo's explanation displayed the full `return` line; v0.8.3 accepted only a shorter expression, and rejected calls were thrown from the JS callback rather than returned as a readable error.

v0.8.4 accepts any unique exact old/new substring whose replacement yields the known expected fixture, including full return lines. Wrong challenge, unapproved edits, unknown fields, and replay remain blocked. Browser callback returns a bounded explicit error string instead of a rejected promise; post-success read returns the verified fixed source and receipt without re-executing the edit. Offline regression simulates the observed full-line repair and bad arguments; live Android edit completion remains to be verified. The existing running v0.8.3 session can also be retried once with its exact original old/new expressions and the challenge it already returned, with no reinstall.

### Android WebMCP trial verified on device (0.8.4)

The device owner supplied screenshots on 2026-12-29 showing Leo (Claude Haiku) reported `PASS`, `actual_file_edit: true`, 3/3 unit tests, a fresh challenge and two tool calls after the updated trial. This is strong evidence of a complete browser-native tool round trip using a cloud chat model without a separate API key or Qpeo relay. The device owner subsequently supplied a Termux screenshot showing the local runtime receipt with the same challenge, PASS, actual file edit, 3/3 tests and two tool calls. The receipt measured 127 request bytes and 145 prior-response bytes; model_tokens was null. These are tool payload measurements, not model token savings. The evidence is user-supplied screenshots, not a directly retrieved device log. This does not establish support in other AI chat apps.

### Scoped real-project WebMCP candidate (0.9.0)

Development mode: `python3 qpeo-universal.py --webmcp-workspace --workspace ~/.qpeo-local/workspace/echo-drift`. Loopback only, project must be an existing non-hidden child of the Qpeo workspace. On the browser page the user explicitly grants read access or ticks the optional edit permission before arming. One compact tool supports `tree`, `context`, `search`, `read`, `edit` in batches of up to four. Requests max 16 KB, default result budget 1400 bytes (plus receipt/backup/check metadata), grant 10 minutes or 20 accepted calls. Stop revokes access. No shell, new files, deletion tool, full-file overwrite tool, install, cross-origin exposure or provider credentials. Source content returned to the browser assistant may be sent to its provider; this is local execution, not private offline inference. Hidden/dependency paths are excluded, but users must not grant secret-bearing projects.

Existing file edits are preflighted for exact matches, revision and available syntax checks; skipped checks are reported. Original bytes and manifest are backed up outside the project before any mutation, with 2 MiB per batch and 32 MiB per-project cap (refuses further edits rather than deleting backups). Undo latest packet is an explicit page action; it refuses if a file revision no longer matches its expected post-edit state. Multi-file updates and undo are per-file atomic, not cross-file transactions. Persistent backups remain in the local engine state directory even after stop. This mode does not run project code or unit tests; only built-in syntax checks are available where supported.

The `devtools/test_webmcp_workspace.py` fixture uses real loopback HTTP to verify read grant, edit grant, preflight rejection, outside/hidden paths, destructive/shell-tool rejection, backup, undo, conflict protection and revocation. The project tool schema is different from the simple verified trial; real Android workspace-mode compatibility remains unverified until a user-approved project test. Do not silently replace production runtime or grant write access.

### Android real-project read observed; stability update (0.9.1)

On 2026-12-29 the device owner supplied a screenshot of the real workspace page showing one completed local batch (tree and search): five project files, no search hits, a receipt and call 1. Leo showed the first call complete but stalled at the next step. No project edit or subsequent completed call was verified. The page reported an edit grant, so the user was advised to revoke access before further testing. The cause of Leo's stall is not established.

v0.9.1 clarifies project-relative paths and literal search, accepts an unambiguous project-name root alias for tree/context/search only, resets the write checkbox on page initialization and stop/undo, and bounds local browser fetches to 15 seconds with a visible error. A timed-out edit must not be blindly retried. Termux prints metadata-only received/rejected/response_ready events (no source or arguments), so the user can distinguish local request arrival from response preparation. A ready response does not prove Leo consumed it, and neither browser/provider hangs nor background-tab suspension can be prevented by this timeout. Android retest remains pending.

### WebMCP Context Intelligence (0.9.2)

A subsequent Android v0.9.1 chat screenshot showed Leo completed a real-project tree/search batch in one call. The project edit attempt later reported a read exceeding the response budget, an unchanged digest and ambiguous backup details; no independent local edit receipt was obtained, so real-project edit success is not established.

This adapter preserves the engine's existing context ranking, batch, exact delta edit, revision tracking and conditional reuse mechanisms. For known source text use `read {path,query}` with an exact literal single-line query to obtain an exact bounded source window and current SHA-256; then `edit {path,sha256,changes}`. For discovery use context with `mode:"focus"`. Reuse an unchanged hash only for a previously obtained identical query or range. Ordinary reads are now progressively fitted rather than removing the entire result; partial lines are explicitly marked, and later independent batch operations can still run. Default read payload target 2400 bytes, adjustable 1200–6000; exact match metadata, small per-operation minimums and edit receipts may exceed the soft target. No embeddings, dependency install, indexing daemon or cloud relay. Search snippets are not exact editable source.

An edit that produces the original hash is rejected before backup/writing. Every applied edit is re-read and verified against both expected and prior SHA-256 in the same call, returning `changed`, `verified`, before/after hash, byte count and syntax status. `checks` reflects candidate preflight only; no project code or unit tests execute. If post-write verification fails, stop and review the retained backup instead of repeating the edit. Existing scope/grant/backup/undo protections remain. The browser page now displays receipt metadata and payload byte counts, not repeated source code; a new grant clears the previous displayed receipt. Local byte estimates and equivalent-full-write delta savings are not model tokens. The Android 0.9.2 client has not yet been tested; offline regression includes real HTTP, a simulated JS WebMCP registry, focused read, conditional reuse, partial read plus subsequent batch item, rejected no-op, new hash/byte count, rollback and backup.

### Direct Claude Web remote MCP trial (0.9.3)

User approved network transit only, not remote execution or hosting. Experimental `python3 qpeo-universal.py --remote-trial` uses an installed, patched official `cloudflared` (2026.10.2 or later) to create a temporary Quick Tunnel to a dedicated loopback server on port 8780. No install is performed automatically. Cloudflare relays HTTPS traffic; Claude inference is remote, and all fixture work executes on-device. This is **not** a production project tunnel. The temporary origin accepts only its exact assigned public hostname or local host, valid Bearer authorization and /mcp, with no permissive CORS and a bounded JSON body. Existing --http and WebMCP modes remain local-only. A random access key is generated each launch; never share it in prompts/screenshots. The runner isolates tunnel config and cleans up the child and fixture on stop or within 15 minutes (including startup), or one minute after completion. Quick Tunnels are temporary, lack guaranteed uptime and SSE; this MCP server returns JSON. A cloud relay can see traffic at its TLS termination; no secrets or private code are part of this experiment.

Use the Claude web custom connector URL displayed by the program, selecting API key/Bearer sign-in if available. The key is Qpeo authentication, not a model billing credential. If Claude Free does not offer that sign-in mode or rejects connector discovery, stop; do not disable auth or open the real workspace. One tool exposes the existing focused read/batch and verified edit flow only within two disposable fixture files. The only permitted edit is the exact scoring repair, after a prior read and with its source SHA-256; no arbitrary shell, private workspace, arbitrary source execution, or replay. Three actual local unit tests run only after the file matches the known safe expected source. Final proof is printed to Termux. The user can view only that proof without exposing the access key.

Offline test uses real loopback HTTP, a simulated cloudflared executable (no external traffic), public-host simulation, both legacy and modern MCP discovery, missing/wrong auth rejection, origin and path restrictions, forbidden tool and edit rejection, actual verified edit with three tests, and child/fixture cleanup. Actual Cloudflare/Claude Free interoperability, Android binary availability and RAM consumption remain unverified. Official references: https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/ ; https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp ; https://blog.cloudflare.com/emudhra-certificate-compromise/

### Android Claude Web trial verified (0.9.3)

On 2026-12-29 the device owner supplied screenshots of Claude Web (displayed model Sonnet 5.6) reporting a completed Qpeo connector edit, and a Termux runtime receipt with the same fresh challenge. The receipt showed PASS, actual_file_edit true, verified true, syntax passed, unit_tests 3/3, two tool calls, and a backup ID. The local runner also reported the temporary fixture removed and returned to the shell prompt. The installed official Termux cloudflared package was 2026.12.2; the package manager estimated 29.5 MB additional disk use (RAM not measured). No access key or endpoint is published here. On this very small fixture the equivalent-full-write versus delta JSON comparison was -9 bytes, and model_tokens was null; this successful test validates connectivity and execution, not token savings. Evidence is user-supplied screenshots of matching independent chat and local receipts, not a live device inspection. Real-project access through the remote tunnel remains intentionally unavailable pending a separate scoped security-reviewed mode.


## v0.9.4: scoped remote project

The verified v0.9.3 Claude Web disposable fixture remains distinct from real project mode. Run `python qpeo-universal.py --remote-project --workspace ~/.qpeo-local/workspace/echo-drift --share js/render.js --stage-edits` from Termux. Repeat `--share` to select individual files (1–8, total at most 2 MiB). No directory-wide access, shell, create/delete, hidden/private paths, links, or dependency directories. Default is read-only. A coarse credential guard is not a guarantee; only share source you have reviewed and are willing to send to the provider and HTTPS relay. Project execution and storage remain on the phone, but shared snippets travel through the relay to the AI.

Type SHARE to start an authenticated temporary tunnel; update the Claude connector with its new URL and private bearer key (not in chat). Session expires after 15 minutes or 20 tool calls; Ctrl+C stops the server and tunnel. The compact single-tool catalog supports tree, context focus, literal search, focused read, batches and exact Delta Edit; stage edits require the SHA-256 from a prior read or verified edit, and report verified staging rather than original project edits. The original project is untouched during the session. After shutdown, review the local diff and type APPLY to apply or anything else to discard. Apply first checks original revisions, validates syntax where available, saves a persistent backup, then verifies each atomic file write. Multi-file apply is not globally atomic; failures report attempted and verified files. If a diff is truncated, inspect the full staged file before applying. Roll back with `python qpeo-universal.py --remote-rollback BACKUP_ID --workspace ~/.qpeo-local/workspace/echo-drift` and confirm RESTORE; rollback refuses mismatched current revisions. No automatic running of project code or tests. JavaScript syntax may be skipped without a suitable runtime.

Offline tests cover real loopback HTTP, authentication, selected-file scope, read-only default, stage-only edits, SHA preconditions, conflict refusal, verified apply and rollback. No model calls in offline tests. Actual-project remote use on Android remains unverified. Byte counts are not measured model tokens; no fixed token savings are claimed.


## v0.9.5 daily workflow, no repeated downloads

Install the pinned release source once as the executable `qpeo-chat` in Termux's bin directory, correcting the shebang to the Termux Python executable. It is separate from existing Qpeo and remains installed until deliberately replaced. Running `qpeo-chat` from a project or its subdirectory selects that project; otherwise it presents a project picker. The launcher discovers eligible source files to depth 5, within a bounded scan and the existing 8-file/2 MiB cap. Files that fail the coarse credential or path checks are excluded. It displays the selected file names before SHARE; no remote transfer until explicit confirmation. If the project is too large, use repeated `--share FILE` to select the needed files. Read-only is available with `--read-only`; default launcher mode stages edits only. Existing explicit --remote-project mode retains its read-only default. No shell, arbitrary project execution, create/delete, or access outside selected source. Stop the tunnel and review local diff before APPLY. 

No source updates are downloaded at runtime. Multiple tasks can use the same active tunnel within the existing 15-minute/20-call bound. A new Quick Tunnel has a new connector URL and access key; reconfiguration in Claude is still required. A stable hostname would need a separately configured persistent tunnel/domain; not required here and not provisioned. Offline tests use a simulated relay and actual loopback MCP requests, test the persistent command, automatic project selection, excluding private files, cancellation before tunnel, staging, and verified local apply. No model calls. Actual v0.9.5 Claude Web real-project use on Android remains unverified; the earlier v0.9.3 disposable fixture is the verified device baseline.
