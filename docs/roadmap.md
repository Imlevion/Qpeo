# Roadmap — workflow first

The main objective of the next iteration is **fast, seamless creation**, not feature count. Qpeo should feel like one place to work across many disciplines, even when its execution layers are complex internally. The following backlog tracks development and verification; a source implementation is not a shipped or fully verified feature.

## Completed engineering acceptance — 0.29.0-rc1

- [x] Relay interruption and recovery of surviving native jobs without blind replay; durable workspace, staged outputs and resume.
- [x] Folder switching after empty/completed review, suspend/restore, explicit consent and pending-work feedback.
- [x] Concurrent authorized local adapter capabilities and task-aware selection; cloud remains opt-in.
- [x] Verified artifact save, bounded streaming, 128 MiB output and reuse, partial download recovery and real packed PBR workload.
- [x] Conflict-safe SAF save recovery, preflight and reviewed-byte journal before external mutations.
- [x] General native workload validation across data, compiled tools, media and 3D.
- [x] Same-session local view, fresh/waiting/closed states, PiP and split-screen fallback, read-only observation and lifecycle guard.
- [x] Narrow-screen controls and five-size browser tests, runtime/OAuth spacing, scrollable Preview controls and redacted diagnostic copy.
- [x] Exact-source full gate and gated packaging with verified same-certificate signing.

## Continuing compatibility scope (not promised for every device or package)

- Expand library/engine coverage on demand through reusable adapters and actual ABI/rendering workload tests.
- The OS owns PiP positioning, resizing, foreground service lifetime and process termination; preserve local-first behavior within those limits.
- Collect further feedback on provider tool presentation, UI and performance without assuming universal compatibility.

## Completion standard

A feature must have functional tests and a reproducible real workload when possible. Do not mark an issue fixed on an unspecified device/provider merely because a fixture passed. Publish source and documentation as changes land; build candidates only after the integration gate passes. Keep the stable baseline recoverable.

## Released engineering checkpoint (0.29.0-rc1)

| Area | Engineering acceptance | Scope limits |
|---|---|---|
| Session continuity | Durable source/artifact/job journals, reconnect, suspend/restore, old-job inspection without replay; local viewer stays authorized over relay reconnect | The Android OS may terminate a process; a terminated engine cannot recover an in-memory job |
| Project switching | Empty review unlock and state transitions; write-ahead SAF recovery and idempotent retry with conflict refusal | A revoked folder permission must be restored by the owner |
| Local execution | Additive authorized adapters and task routing; real NumPy, GCC, FFmpeg, Blender and Godot workloads | Individual desktop packages still require compatibility/ABI checks, not a separate MCP |
| File workflow | 128 MiB roundtrip, packed PBR save/reopen, resumable downloads and verified saves | 128 MiB per native file, 256 MiB per job; smaller sandbox limits retained |
| User viewport | Real X11/native and local WebView frame contract; freshness and lifetime guards; PiP/split-screen/in-app fallback | OS controls PiP resizing and placement; viewer is read-only and does not steal AI input |
| UI | Narrow-screen controls, safe diagnostics, recovery navigation and scrollable Preview controls | Review owner feedback after candidate acceptance |

The [exact 0.29 release source](https://github.com/Imlevion/Qpeo/actions/runs/52918550486) passed all seven jobs. [Packaging](https://github.com/Imlevion/Qpeo/actions/runs/52919016455) passed afterward and both signed packages were verified.  Device-specific behavior, additional library families and unrestricted window management are ongoing compatibility work, not claims of universal support.
