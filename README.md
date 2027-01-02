# Qpeo

**Your AI development workspace, running on your Android phone.**

Qpeo connects compatible AI chats to a real project on your device. It combines scoped file access, code execution, dependency installation, interactive visual feedback, and reviewable project outputs through a single MCP gateway. The AI is the collaborator; Qpeo supplies the working environment.

The goal is a general-purpose creation and development platform: software, websites, games, 3D assets, data analysis, rendering, documents and other workflows that benefit from real tools and libraries. Computation runs on the phone by default. You do not need a desktop, Termux, a separate MCP server for every library, or a cloud compute subscription.

[Quick start](docs/quickstart.md) · [Architecture](docs/architecture.md) · [Verification](docs/verification.md) · [Roadmap](docs/roadmap.md) · [Changelog](CHANGELOG.md)

## Current version

| Component | Version | Status |
|---|---|---|
| Android app | 0.29.0-rc18 (29017) | Signed release candidate |
| Qpeo Runtime extension | 0.29.0-rc18 (13) | Signed release candidate |
| Previous stable source | [0.27.0](https://github.com/Imlevion/Qpeo/tree/stable-0.27.0) | Preserved |
| Integration and packaging | [RC18 checks](https://github.com/Imlevion/Qpeo/actions/workflows/runtime-candidate.yml?query=branch%3Arelease%2Frc18) | Both packages depend on the complete native test suite |

**0.29.0-rc18 — 2 January 2027.** [Download Qpeo](https://github.com/Imlevion/Qpeo/releases/download/v0.29.0-rc18/Qpeo-0.29.0-rc18-release.apk) · [Download Runtime](https://github.com/Imlevion/Qpeo/releases/download/v0.29.0-rc18/Qpeo-Runtime-0.29.0-rc18-release.apk)

RC18 lets you approve a pairing from a notification. Match the provider and code on both screens first. If notifications are disabled, use the existing in-app approval. You can now request `runtime_status` and `runtime_capabilities` together with project discovery. Pending jobs can wait up to 15 seconds per poll and return as soon as they finish.

If a client reports a disconnect, copy the troubleshooting information in Settings before reconnecting. Compare `relay_last_loss_s`, `last_transport`, `mcp_last_failure` and `tool_errors`. A tool error can be returned over a healthy HTTP connection. A relay loss records when the monitor detected a problem and does not identify its cause.

RC17 starts with `tree` to show the workspace ID, selected sources, directories and project assets. Enable local Runtime for asset discovery and native Linux for larger files. The connector can batch `tree`, `search`, `viewport_assets` and `runtime_artifacts` in one read-only request. Oversized files are flagged. Save work before updating both packages.

RC16 keeps logs on the phone by default. Short jobs can finish in the first call. For longer jobs, mobile polling waits up to eight seconds for a change. Request `runtime_poll` with `offset=0` for details. RC15 also improved session continuity and project saves. See the [changelog](CHANGELOG.md).

RC14 fixes Android cache aliases and Debian Blender 3.4 GLB imports. Native jobs can exchange custom formats through `assets/` and `artifacts/`. Runtime includes both OIDN CPU filters, the installed SDK and the original source archive. See [compatibility details](docs/native-effects.md).

RC13 introduced [combined source and video saves, workspace trust, interactive previews and Linux audio](docs/rc12-followup.md). It retains [long native jobs and floating previews](docs/native-stress.md), [Blender assets, CPU denoising and eight CC0 effects](docs/native-effects.md).

Update both apps in place and restart the Runtime service. Keep your existing Debian installation. Check Linux access for the active project, then refresh the AI chat’s tool list. Compatible clients can request current WebView frames, inspect Blender previews and receive the image when a render completes. [Preview setup and troubleshooting](docs/quickstart.md#automatic-project-previews-in-rc11)

New users can start with **Connect your AI first** in Settings. If Linux is already linked, choose **Open Qpeo Runtime** to start or reconnect it. Runtime skips the archive picker when Linux is installed. Expand **Other ways to run code** for Termux and cloud options.

**Mobile workflow.** Run a short multi-step task in one MCP call, reuse named scripts, and request specific log ranges by job ID. Long local logs stay compressed on the phone. Undo staged edits by backup ID or restore a deleted folder from Manage projects. Repeated calls receive an advisory warning. Native commands still run under the existing trust grant without a command allowlist.

[Mobile MCP measurements and examples](docs/mobile-efficiency.md) show a catalog reduction from 3,706 to 2,978 bytes. One failed job with repeated progress lines went from 2,135 to 280 bytes while keeping the error visible.

Open a recent project, then choose **Start & open** to copy the prompt and launch your AI app when access is ready. To prepare a message without granting access, use **Copy prompt without starting**. Extra handoff options are under **Other ways to open**.

**Enable local execution → Allow all · including Linux** lets an AI start a Blender render and run a separate check while it waits. Android memory availability and CPU count determine whether Qpeo admits one, two or three local jobs. Each has an ID for status, cancellation and frame retrieval. Python and JavaScript in the built-in runtime still share one worker. See [parallel work](docs/quickstart.md#let-the-ai-work-while-a-render-runs).

The home screen keeps Settings visible while longer project lists scroll independently. Use **Manage local execution** to adjust Linux access without turning off built-in engines.

[Seven integration jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/53076242035) before [packaging](https://github.com/Imlevion/Qpeo/actions/runs/53076685889) on [the same source](https://github.com/Imlevion/Qpeo/commit/c9701358982d845002b1e0dc808a33c9d4455079). Update both APKs in place to enable full Linux log retrieval. See [verification](docs/verification.md).

## Why Qpeo?

AI assistants can generate code, but real work needs access to the actual project, dependencies, execution results and visual feedback. Qpeo connects these capabilities instead of requiring the user to manually copy code between a chat, terminal, browser and renderer.

- **One project, one scoped connection:** select a folder on your phone, discover files, read and edit source, review changes, and keep the same workspace when switching AI providers.
- **Local-first execution:** Python/WebAssembly, JavaScript workers, interactive WebView and a managed Linux ARM64 compatibility runtime. Native dependencies are installed inside Linux as needed.
- **Visual feedback on demand:** real rendered images, sequential viewport frames, input events, console and scene state where available. The AI can inspect what its code actually produced and iterate, instead of guessing from source alone.
- **Real artifacts:** exchange binary assets and verified generated files, including 3D models, images, documents and data. Save outputs to the selected project after approval.
- **Provider-independent capabilities:** Claude, ChatGPT, Gemini and compatible custom MCP clients use the same gateway. Provider connector availability, tool behavior and image presentation differ.
- **Owner-controlled access:** project selection, connection approval, runtime opt-in and file-save review. Optional cloud computation is separate and never an automatic fallback.

## How it fits together

```mermaid
flowchart TD
    AI["Compatible AI chat"] <-->|Authenticated MCP| HUB["Qpeo connection hub"]
    HUB <--> WORK["Scoped project workspace<br/>staged source and revisions"]
    WORK <--> FILES["Selected Android project folder"]
    WORK <--> ROUTER["Runtime adapter layer"]
    ROUTER --> WASM["Python / WASM"]
    ROUTER --> JS["JavaScript worker"]
    ROUTER --> WEB["WebView / Three.js"]
    ROUTER --> LINUX["Qpeo Runtime extension<br/>Debian ARM64 / PRoot"]
    ROUTER -. explicit opt-in .-> CLOUD["Optional external runner"]
    WEB --> VIEW["Real visual frames / state / input"]
    LINUX --> VIEW
    VIEW --> HUB
    ROUTER --> VAULT["Verified artifact vault"]
    VAULT --> REVIEW["Owner review and save"]
    REVIEW --> FILES
```

The MCP gateway is the AI-facing protocol, not the execution engine. Blender, Godot, numerical libraries and other compatible packages do not need individual MCP servers. The native companion is a separate Android app UID, with an authenticated loopback bridge; this isolates Qpeo's credentials from native execution without claiming each native job is an OS sandbox.

## Runtime profiles

| Profile | Where execution happens | Typical uses |
|---|---|---|
| Python (Pyodide) | Phone, WebAssembly | Analysis, compatible Python libraries, scripting |
| JavaScript worker | Phone, WebView worker | Computation, procedural generation, data processing |
| WebView | Phone, Android compositor | Web apps, interactive 3D, Three.js, UI testing |
| Managed Linux | Phone, Debian ARM64 through PRoot | Native packages, Bash, Python, Blender, compatible engines and CLI tools |
| External runner (optional) | User-configured service | Tasks the owner explicitly chooses to run off-device |

Since 0.29.0-rc1, native Linux is additive to WASM/JavaScript/WebView; AI selects the engine explicitly per task. Optional cloud remains an exclusive, explicit opt-in. Installing packages may require internet, and AI inference and connector traffic may use the provider's infrastructure. Local execution itself does not consume a cloud runner's CPU quota.

Managed Linux includes an on-demand X11 display, FFmpeg capture, scoped input and a measured VirGL graphics bridge with software fallback. The local producer captures continuously when opened; the provider receives requested image/state blocks, not an unlimited continuous video feed. GPU acceleration and application compatibility are device-dependent.

## First real-device creation test

The owner reported a completed end-to-end Blender task on an Android phone using Gemini Helium (free tier): the AI identified the selected empty project, discovered Debian ARM64, installed Blender, created a mechanical robot script, used its viewport workflow, and produced a Blender model that the owner opened and inspected from several angles externally. The owner found the first-prompt result promising, with small mechanical/component details still needing polish.

This is field feedback, not a reproducible model benchmark. The exported model was inspected by the owner; the AI's viewport use is reported rather than independently traced. Gemini did not display a user-facing preview in chat, and an initial connection interruption required resuming. ChatGPT and Claude end-to-end native creative tasks remain untested. See [verification and evidence](docs/verification.md).

## Start on Android

1. Install Qpeo and, for native Linux tasks, the separately signed Qpeo Runtime extension.
2. In Qpeo Settings, choose **Add Linux tools** for a first installation or **Open Qpeo Runtime** for a saved connection. Import the verified Debian ARM64 rootfs once, then start Linux and connect to Qpeo.
3. Create a project or select an existing folder and the files to share. Enable writing only if you want edits.
4. Enable **trusted local companion** for native tasks, or **local runtime** for WASM/JavaScript and WebView workflows.
5. Select your AI provider, complete connector pairing, start the project, and use the automatically prepared handoff prompt in the AI chat.
6. Let the AI inspect the actual workspace and discover capabilities. Review source changes and save generated files into the project.

[Step-by-step guide, including resuming an existing chat](docs/quickstart.md) · [Android build and security notes](android/README.md)

## Where to look in the source

| Path | Purpose |
|---|---|
| [android/app](android/app/) | Android UI, project/session management, connection hub, local runtime adapters |
| [android/runtime-host](android/runtime-host/) | Separate managed Linux extension, rootfs import, native host and service |
| [runtime](runtime/) | Authenticated native companion, execution, display capture and artifact exchange |
| [qpeo-universal.py](qpeo-universal.py) | Core workspace engine and MCP/tool protocol |
| [devtools](devtools/) | Protocol, runtime, artifact, viewport and integration regression tests |
| [.github/workflows](.github/workflows/) | Native integration gate and candidate packaging |
| [docs](docs/) | Architecture, operation, verification and roadmap |

## Development and verification

```sh
python devtools/check.py
python devtools/test_android_adapter.py
python devtools/test_connection_hub.py
python devtools/test_local_runtime.py
python devtools/test_live_viewport.py
python devtools/test_artifact_exchange.py
node devtools/test_local_worker.cjs
```

Native integration additionally tests Android/Bionic compilation, real ARM64 Linux guest execution, the full rootfs importer, APT-installed native packages, Blender/Godot output, X11 capture and input, VirGL GL output, authenticated transport, and cleanup. APK packaging requires a successful complete gate on the exact candidate commit. See [native runtime design and release gate](docs/managed-linux-runtime.md).

## What's next

The highest priority is **fast, reliable workflow**, not adding unnecessary layers of UI or forcing every task through a game-specific engine.

- Seamless session recovery and long-running background jobs.
- Simultaneous local/native runtime access with task-aware routing.
- Easier workspace switching, synchronization and artifact persistence.
- Resizable floating live viewport for users, independent of the AI chat interface.
- Larger project assets and outputs, clear save states and less manual file shuttling.
- UI spacing, navigation, onboarding and accessible diagnostics.

The development source now implements initial steps for each of these areas; it is not yet a shipped APK. Full verification and outstanding limitations are tracked in the roadmap. See the [detailed roadmap and known limitations](docs/roadmap.md).

## Scope and safety

Qpeo is experimental. It does not bypass model quotas, guarantee every desktop package or GPU driver will work, require Android root, or promise an indefinitely available network relay. Native execution is trusted within the runtime UID; only enable it for a trusted workflow. Projects and credentials remain owner-controlled. No private signing keys, live session credentials or personal workspace data belong in this repository.

The CLI and experimental web workbench remain available; see [direct chat research](DIRECT_CHAT.md). Third-party components retain their applicable licenses and notices.
