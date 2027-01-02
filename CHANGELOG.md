# Changelog

## 0.29.0-rc18 — pairing notifications and MCP reliability

- Match the provider and code before allowing or denying a pending pairing from a notification. In-app approval remains available.
- Batch runtime_status and runtime_capabilities with discovery calls. Pending jobs suggest a 15-second wait and return early on completion.
- Check POST connectivity before restarting a live relay after failed GET probes. Diagnostics distinguish tool errors, repeated calls, and detected relay losses.
- Save work, finish jobs and update Qpeo (29017) and Runtime (13) together.

## 0.29.0-rc17 — mobile asset discovery

- Start with tree to see the workspace ID, staged sources, directories and eligible project assets when local Runtime is enabled. Oversize files are flagged.
- Combine tree, search, viewport_assets and runtime_artifacts in one read-only request. Existing owner controls still apply.
- Keep successful job output short by default. Request runtime_poll with offset=0 for full logs.
- Update Qpeo (29016) and Runtime (12) together after saving work and finishing jobs.

## 0.29.0-rc16 — compact mobile results and Runtime diagnostics

- Wait up to 1.2 seconds for short local jobs, then return the job ID. Mobile polls default to an event-driven 8-second wait. Explicit wait values still work.
- Keep telemetry and logs local by default. Use runtime_poll with offset=0 for details. Flag Blender script failures even when the shell exits with zero.
- Report local Runtime HTTP rejection separately from MCP transport failure. Retry busy reads only, without repeating job starts or writes.
- Update both APKs in place (Qpeo 29015, Runtime 11) after saving work and finishing active jobs.

## 0.29.0-rc15 — MCP continuity and project outputs

- Keep active mobile sessions through repeated connector initialization. Slow uploads no longer hold the workspace lock. Recheck the grant and workspace after reading. Report local adapter failures without dropping HTTP or replaying operations.
- Safe diagnostics show the most recent HTTP failure, reconnect state and time since the last successful MCP POST.
- Save to editable project-relative paths. Keep private artifact aliases for chaining and skip unchanged copies of selected project assets by SHA-256. Existing folders and files stay untouched.

## 0.29.0-rc14 — native asset compatibility

- Update both apps in place (Qpeo 29013 and Runtime 9). Preserve the installed Debian workspace.
- Resolve cache aliases before native import and distinguish staging errors from lost connections. Support the Debian Blender 3.4 glTF importer with newer NumPy.
- Preserve custom file types under assets/ and artifacts/ for native jobs. Accept explicitly requested assets beyond the initial inventory page.
- Bundle the full installed ARM64 OIDN CPU distribution, RTLightmap and upstream source. Verify every packaged file. GPU-specific source is included without promising unavailable drivers.

## 0.29.0-rc13 — workspace continuity and native output (2027-01-02)

- Update both packages in place (Qpeo 29012, Runtime 8). Keep the existing Linux installation.
- Verify edit hashes against staged bytes, preserve workspace IDs and flag duplicate labels. Optional Trusted workspace applies source with backups.
- Save changes includes reviewed render outputs under artifacts/. Detect new MP4 and WebM files in successful writable native jobs. Retry interrupted account tunnels while access is valid.
- Open interactive HTML directly, fit landscape canvases and launch previews from notifications. Prefer native or accelerated renderers and inspect 3D drafts from multiple angles.
- Local preview audio supports explicit FIFO streams and optional PulseAudio and default ALSA playback. See [setup, limits and recovery](docs/rc12-followup.md).

## 0.29.0-rc12 — native rendering and job recovery (2027-01-01)

- Update both apps in place. App code 29011 and Runtime code 7 preserve existing package IDs.
- Native jobs support extended or unlimited durations, dependencies, long polling, partial logs and local completion receipts.
- Heavy workloads share one slot with memory and thermal checks. Floating previews follow headless frames. Listener and relay recovery retain diagnostics.
- Inspect installed features with env_snapshot. Use built-in Cycles OIDN or the ARM64 CPU executable. Blender and FFmpeg remain separate Linux packages.
- Added reusable Blender effects and eight CC0 samples with a frame-based FFmpeg mixer.

## 0.29.0-rc11 — automatic visual feedback (2027-01-01)

- Mobile MCP can request a current web viewport, observe input and reopen edited HTML without manual sharing. The first observation waits up to three seconds for the compositor.
- Added Blender timeline previews for staged Python scene builders and project or staged .blend files. Polling a successful current render can return the JPEG alongside job status. An unavailable Blender preview cannot silently reuse an old HTML view.
- Linux diagnostics distinguish pairing, project permission, reachability and installed packages. The permission dialog explains on-demand frames.
- Updated both package versions. Existing Debian installations remain compatible. Update in place and restart Runtime.

## 0.29.0-rc10 — guided setup (2027-01-01)

- Added a first connection shortcut and plain-language Settings rows. Termux and cloud options are tucked under Other ways to run code.
- Saved Linux connections open Qpeo Runtime directly. Existing installations skip archive selection and verification fields.

## 0.29.0-rc9 — compact mobile MCP and local recovery (2027-01-01)

- Updated both APKs. The Linux companion exposes authenticated log chunks for the matching workspace and job. Local workers stream long output for private compressed storage.
- Shortened discovery, source receipts and initial logs. Added file preflight, bounded waits, source plus execution batches, optional playbooks and repeat warnings.
- Added hash-checked staged undo and owner-only project trash with recovery to internal Projects. No new runtime command allowlist.
- See [measured bytes, limits and examples](docs/mobile-efficiency.md).

## 0.29.0-rc8 — concurrent local work (2027-01-01)

- Run up to three independent local jobs as available RAM and CPU count allow. Track, cancel and retrieve frames by job ID. Preserve unfinished Linux jobs in the recovery journal and reserve output names across jobs and viewport exports.
- Use one local execution control in prepared and active projects. Linux access remains an explicit choice.
- Keep Settings outside the scrolling home list and limit scrolling to overflowing content. Runtime extension RC1 remains compatible.

## 0.29.0-rc7 — faster handoff and Linux reconnection (2027-01-01)

- Put start actions above project details. Copy a draft before activation or start and hand off in one action. Group alternatives under Other ways to open.
- Reconnect a signed Runtime extension from prepared and active projects. Keep trust approval separate from pairing and preserve local execution on failed native activation.
- Open existing runtime visuals automatically. Restyle the native preview and secure token dialog with shared controls.
- [Seven integration jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/53066901958) before [packaging](https://github.com/Imlevion/Qpeo/actions/runs/53067382161) on [the same source](https://github.com/Imlevion/Qpeo/commit/b5212a0be6f1e947770db6317b59159c3e5b4a74).

## 0.29.0-rc6 — preview requests and smaller AI context (2027-01-01)

- Short project-bound quickstart; one compact Android tool catalog. Discover runtime documentation on demand instead of repeating it in the prompt and tool descriptions.
- Execute a staged source script by script_path rather than resending its complete contents on every run.
- Default runtime log pages of 1600 characters; request more with offset/output_chars. Optional metadata-only or unchanged-frame viewport observations.
- Missing/stale manual preview is an owner-action state, not a fatal tool error. Reuse an already-authorized live viewport or render; notify locally when user action is needed. No automatic consent or cloud fallback.
- Increase bounded relay response limit for up to four real image blocks.
- Dedicated full-height source review with separate generated outputs and color-coded source diffs. Pending outputs gate the final source save.
- [Integration tests passed 7/7](https://github.com/Imlevion/Qpeo/actions/runs/52973080428), including Chrome at five screen sizes and Android compilation. [Packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52975100645) on the same commit.

## 0.29.0-rc5 — cross-panel spacing and Android AI handoff (2026-12-31)

- Reserve spacing across visible action groups, including diagnostics, dynamic notices, approval rows and hidden-section boundaries. Keep scroll targets clear of the sticky header, and separate native preview controls.
- Compare all visible interactive controls in both axes across section boundaries. Exercise errors, restored drafts, connected providers, OAuth approval, active/prepare/review/complete states, picker, settings and dialogs in the browser gate.
- Separate clipboard-only project handoff, installed app launch and explicit web chat. Connector configuration in the browser remains an explicit separate action. Pairing no longer forces a browser redirect. An unavailable AI app stays on Qpeo instead of silently falling back to web.
- The active-workspace check still applies to copied project prompts. Runtime extension remains unchanged.

- [Exact-source integration gate: 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52965446255); [gated packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52965995884); signed app verified using the existing certificate (v2/v3), ZIP integrity, and SHA-256.

## 0.29.0-rc4 — project navigation and quick controls (2026-12-31)

- Both Studio quick controls share a single fixed-size geometry and placement context, with equal hit targets and clear spacing.
- Resume, Open folder, recent projects and settings navigation are independent of decorative animation completion. Provider handoff retains its animation.
- Safely suspend prepared or reviewed projects when switching; retain entered task text and staged work, and restore a draft without losing its task. Active or pending sessions show the actionable session instead of silently locking the menu.
- Align the project form mode with its navigation destination, preventing stale folder controls from appearing in New project.
- Expanded browser regression checks exercise direct touch hit targets and project switching, not just the disabled state.

- [Exact-source integration gate: 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52961056777). [Packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52961597645) after successful gate; main APK verified with the existing certificate (v2/v3), ZIP integrity and SHA-256. Runtime extension unchanged.

## 0.29.0-rc3 — direct interaction and spacing (2026-12-31)

- Restore direct sound button hit-testing after every Studio transition, add a synchronized sound toggle in the work sheet header.
- Long-press recent project or a listed private project folder to open its actions immediately. Cancel/scroll gestures never select or delete; destructive actions still require confirmation.
- Separate neighboring action blocks and button pairs, including Start/Cancel and Suspend, with responsive touch-target spacing.
- Regression checks exercise direct hit targets after returning to the home menu, long-press suppression, project deletion scope, and action spacing.

- [Exact-source integration gate: 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52958179798); [packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52958694207); signed app verified with existing certificate and ZIP integrity. Runtime extension unchanged.

## 0.29.0-rc2 — sound and project management (2026-12-31)

- Sound control now mutes every active voice/effect, including locked audio; preference is synchronized between Studio, Settings and native storage.
- Manage recent projects from Studio or Settings: delete local projects, explicitly delete supported selected phone folders, or unlink while preserving original files. Active projects, saved drafts, unresolved saves and broad storage folders are protected.
- Runtime extension remains 0.29.0-rc1. [Exact-source integration gate: 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52921640026); [packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52922250535) after the gate; main app APK same-certificate v2/v3 signed and ZIP-verified.

## 0.29.0-rc1 — workflow continuity (2026-12-31)

- Keep the service separate from the activity; remove process-wide WebView timer suspension.
- Retain staged source and output journals in private storage, opt-in draft restore and suspend/switch; reconnect a live in-memory workspace after relay failure.
- Native Linux can coexist with local WASM/JS/WebView; cloud remains explicit and exclusive. A surviving native job can be recovered by its persisted ID after renewed owner consent, including partial output download resume; no script replay.
- Add Android Picture-in-Picture for the actual runtime viewport, with system-controlled resize and an in-app fallback.
- Native binary transfers stream bounded chunks and support larger assets/output; batch save remains create-only and verifies each file.
- Improve completed/no-change folder navigation, runtime button state, OAuth approval spacing, save feedback and resume instructions.
- Distinguish fresh, waiting and closed live frames; keep observation through visible PiP/split-screen, reject stale callbacks, label retained frames, and adapt system PiP aspect ratio. Native preview is read-only; model viewport input remains serialized through its tools.
- Write-ahead SAF save recovery and conflict-safe retry, private redacted copyable diagnostics, narrow-screen controls and scrollable Preview controls.
- Native general workloads: verified NumPy computation, C compilation and silent video processing, in addition to Blender/Godot.
- [Exact-source integration gate: 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52918550486); [both APKs packaged after successful gate](https://github.com/Imlevion/Qpeo/actions/runs/52919016455); same-certificate v2/v3 signing and ZIP integrity verified. Rootfs unchanged.

## 0.28.0-rc2 — Runtime extension hotfix (2026-12-31)

- Android archive importer translates verified hardlink records to internal relative symlinks, compatible with Android's hardlink restriction and PRoot.
- Import error messages identify processing phase, offending archive entry and exception. Added scrollable, selectable/copyable diagnostic UI.
- Improved bounded VirGL cold-start renderer probe; fallback remains explicit.
- Reran all six native gate jobs against the exact previously distributed rootfs; all passed, including real GL pixels.
- Runtime extension versionCode 2, same signing certificate and existing rootfs digest. Main app remains 0.28.0-rc1.
- Owner field-test milestone: an Android Gemini session produced an inspectable Blender robot model; provider-visible preview and connection recovery remain improvement areas.

## 0.28.0-rc1 — Managed Linux candidate

- Separate Qpeo-owned Android runtime extension with distinct UID and signature-scoped pairing.
- Pinned Bionic ARM64 PRoot/loader; verified Debian Bookworm rootfs importer and APT-capable environment without Termux.
- Native Bash/Python/compatible package execution, discovery, chunked project input/output transfer and verified artifacts.
- On-demand private X11 viewport, continuous local capture, ordered image/state observations, input, and export.
- Measured VirGL host bridge with software rendering fallback, not a universal hardware acceleration claim.
- Exact-commit native integration release gate and signed candidate workflow.

## 0.27.0 — Universal artifact exchange

- Common verified artifact vault and scoped binary assets for Python, JavaScript and WebView runtime adapters.
- Owner-approved create-only artifact saves, separate from staged source review.
- Runtime capability and pinned Pyodide package discovery.

## 0.26.0 — Interactive visual adapter

- On-demand private WebView viewport, real frame capture and project state/input.
- Bundled Three.js and official addons for compatible offline imports.

## 0.25.0 — Local execution

- On-device Python/WebAssembly and JavaScript worker support.
- Explicit optional cloud runner retained; no automatic compute fallback.

Earlier releases and research are accessible from repository history. [Stable 0.27.0 source](https://github.com/Imlevion/Qpeo/tree/stable-0.27.0).
