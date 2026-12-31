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

## Current development checkpoint (unreleased)

| Area | Implemented in source | Remaining gate |
|---|---|---|
| Session continuity | Relay reconnect retains in-process jobs; private durable source, artifact and native job journals; explicit suspend/restore; remove process-wide timer pause | Native surviving-job recovery tested without replay; OEM/network lifecycle and complete regression gate still required |
| Project switching | Completed or empty review unlock; pending work can be suspended | Chrome hit-target and no-change review unlock test passed at four sizes; incomplete SAF recovery UX, OEM layout validation |
| Local execution | Native additive to WASM/JS/WebView; explicit cloud isolation | Task-aware capability hints and provider-facing readiness tested; broader native libraries and adapters still need real workloads |
| File workflow | Save all staged files; verified create-only writes; native 128 MiB per-file / 256 MiB transfer budgets | Authenticated partial-download offset resume implemented and tested; 128 MiB roundtrip and real packed Blender material reopen passed; exact-commit integration gate |
| User viewport | On-demand actual runtime frames, separate native peek, Android PiP, in-app/split-screen fallback | Android compilation passed at earlier checkpoint; live PiP/resize/freshness tests; user input ownership and performance |
| UI | Spaced runtime controls and OAuth panel, disabled state, draft navigation, save/resume feedback | Chrome studio gate passed at four sizes; device font-scaling and remaining viewport audit; complete diagnostics audit |

Host-side tests passed for source lifecycle, runtime routing, shared artifacts, 128 MiB native roundtrip, actual Blender packed PBR material save/reopen and actual Godot headless output. The earlier [native platform gate](https://github.com/Imlevion/Qpeo/actions/runs/52915200216) passed real X11 and ARM64/Bionic verification; exact-commit results must be checked separately. No APK has been built.
