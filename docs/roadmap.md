# Roadmap — workflow first

The main objective of the next iteration is **fast, seamless creation**, not feature count. Qpeo should feel like one place to work across many disciplines, even when its execution layers are complex internally. The following backlog tracks development and verification; a source implementation is not a shipped or fully verified feature.

## Priority 0 — reliability and project continuity

- [ ] Make the connection and native jobs robust when moving between Qpeo and AI chats. Investigate the observed disconnect during a package install, including activity close, OEM background limits, relay loss, and process death. Do not assume the cause before testing.
- [ ] Recover the same workspace, staged source, last job state and generated outputs after interruption. Reconnect without starting a new model conversation when possible; inspect a pending job before restarting it.
- [ ] Fix the project switching/navigation experience. The owner reported Open folder/Recent project responding with animation but not opening, including after Stop and review. Development source now unlocks completed and no-change reviewed sessions, and provides suspend/restore for unfinished drafts. Test the complete active → stop/review → save/discard → next/reset → idle chain, no-change cases, pending artifacts, and reopen after backgrounding.
- [ ] Offer explicit suspend/switch/resume with owner-controlled retention of unsaved work. Make inaccessible controls visibly disabled and give actionable feedback instead of a silent animation.

## Priority 1 — one workspace and flexible compute

- [ ] Allow WASM/JavaScript/WebView and native Linux profiles to coexist when authorized; let the AI discover and choose the best engine per task. Cloud remains separate explicit opt-in.
- [ ] Improve coherent workspace synchronization among source edits, binary input assets, runtime jobs and visual sessions. Avoid manually exporting, reimporting and rewriting paths for normal workflows.
- [ ] Improve the save/export process for generated files and staged source, with clear saved/staged indicators, preservation across sessions, integrity checks, and simple owner-approved persistence to the selected folder.
- [ ] Increase previous 8 MiB-per-file output and related project/input limits using bounded streaming, storage and memory checks, and resumable transfers. Validate large assets (e.g. 3D projects with PBR textures) rather than merely raising constants.
- [ ] Expand compatible library/engine coverage through reusable adapter layers. Do not require a dedicated MCP server for each package. Validate real workloads, ABI and rendering support. Games and 3D are use cases, not the entire product.

## Priority 2 — provider-independent user viewport

- [ ] Show the same live visual session to the user that the AI observes, even if the provider does not render image/tool output in its chat UI.
- [ ] Investigate a movable, resizable floating window over other apps, with minimize, expand and close controls. Evaluate Android overlay permission, Picture-in-Picture, multi-window, and device/version/OEM behavior; provide a split-screen or in-app fallback where a floating window is unavailable.
- [ ] Keep visual sessions on demand: no display or capture cost for nonvisual tasks. Preserve isolated project-only capture; no whole-phone or other-app screen capture.
- [ ] Test native and WebView adapters for user-visible frame freshness, resize, lifecycle, input ownership and performance.

## Priority 3 — UI, onboarding and design quality

- [ ] Add spacing between near-overlapping or touching buttons, especially runtime mode controls and the OAuth Allow/Deny approval panel; standardize padding, margins, alignment, border and shadow.
- [ ] Audit small-screen layouts, scrolling, footer safe area, touch targets, font scaling and disabled states while preserving the established Qpeo visual identity.
- [ ] Make project folder selection, runtime import/pairing, provider setup, start/resume and save more understandable. Simplify redundant confirmations without weakening owner consent.
- [ ] Maintain clear, copyable diagnostics and errors without relying on screenshots or transient toasts.

## Completion standard

A feature must have functional tests and a reproducible real workload when possible. Do not mark an issue fixed on an unspecified device/provider merely because a fixture passed. Publish source and documentation as changes land; build candidates only after the integration gate passes. Keep the stable baseline recoverable.

## Current development checkpoint (0.29.0-rc1 candidate source)

| Area | Engineering acceptance | Scope limits |
|---|---|---|
| Session continuity | Durable source/artifact/job journals, reconnect, suspend/restore, old-job inspection without replay; local viewer stays authorized over relay reconnect | The Android OS may terminate a process; a terminated engine cannot recover an in-memory job |
| Project switching | Empty review unlock and state transitions; write-ahead SAF recovery and idempotent retry with conflict refusal | A revoked folder permission must be restored by the owner |
| Local execution | Additive authorized adapters and task routing; real NumPy, GCC, FFmpeg, Blender and Godot workloads | Individual desktop packages still require compatibility/ABI checks, not a separate MCP |
| File workflow | 128 MiB roundtrip, packed PBR save/reopen, resumable downloads and verified saves | 128 MiB per native file, 256 MiB per job; smaller sandbox limits retained |
| User viewport | Real X11/native and local WebView frame contract; freshness and lifetime guards; PiP/split-screen/in-app fallback | OS controls PiP resizing and placement; viewer is read-only and does not steal AI input |
| UI | Narrow-screen controls, safe diagnostics, recovery navigation and scrollable Preview controls | Review owner feedback after candidate acceptance |

The previous exact source checkpoint [910026f](https://github.com/Imlevion/Qpeo/actions/runs/52916419107) passed all seven jobs. The candidate source requires its own exact commit gate before APK packaging. Device-specific behavior, additional library families and unrestricted window management are ongoing compatibility work, not claims of universal support.
