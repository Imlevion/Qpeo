# Qpeo

**A local-first AI development workspace for Android.** Qpeo connects supported AI chats to a selected project folder through one reusable MCP connection, with staged edits, review before save, and visual feedback from real rendering code. It is not a model, a cloud IDE, or a separate MCP server for every third-party library.

**Current Android source: 0.23.0** · Universal runtime: 0.13.3. The last distributed Android release is 0.22.0 until a signed 0.23.0 APK is built and verified. Device and provider interoperability must be tested separately from offline protocol checks.

## What Qpeo does

- Create a project or open an existing folder on Android, including a user-selected document tree.
- Connect Claude, ChatGPT, Gemini, or another compatible MCP client through the Connection Hub. The selected provider gets one scoped workspace, not unrestricted access to the phone.
- Read, search, and make precise staged file edits. The owner reviews changes, saves only approved files, and can recover or roll back where supported.
- Reuse the connection across projects while the service remains running. Switch providers without discarding the staged project; prior chat messages are not transferred.
- Use compact context, grouped reads, exact edits, revision hashes, and transfer metrics to avoid repeatedly sending unchanged source.
- Preview staged web projects on the device and send actual rendered image frames to an AI that supports MCP image content.

## Architecture

```text
Compatible AI chat
       │  one authenticated Qpeo MCP connection
       ▼
Qpeo workspace ─── staged source ─── review / save
       │
       ├─ Android WebView ─── rendered viewport
       └─ Runtime with code execution ─── renderer output (renders/*.png)
                                           │
                                           ▼
                                Qpeo visual feedback
                                  real image + metadata
```

MCP is the communication layer between the AI provider and Qpeo. A library or engine does not need its own MCP implementation. Execution capability and visual feedback are separate: a runtime runs code, and Qpeo returns the resulting image to the AI for inspection. The AI can revise the code and request another frame.

### Visual feedback, by runtime

| Runtime | Render source | Visual feedback |
|---|---|---|
| Android app 0.23.0 | Scoped HTML/CSS/JS staged source | Local WebView, refresh on source revision, manual share or session-only automatic frame capture while Preview is open |
| Android app, external renderer | User-selected actual rendered image | Import render and explicitly share; source relationship is not verified |
| Universal Python runtime, trusted execution enabled | Any supported rendering package or command, saving a PNG/JPEG/WebP under `renders/` | `visual_preview` returns a real JPEG MCP content block with source and frame hashes, dimensions, and capture time |
| Optional [Modal runner](https://github.com/Imlevion/qpeo-modal-runner) | Render output in an authorized cloud workspace | Experimental `preview` API; needs deployment and connector integration |

The Android app does not execute arbitrary native libraries or launch desktop applications. A compatible Linux/desktop/cloud runtime is required for native packages such as bpy or a rendering-enabled Godot executable. Android WebView preview is scoped to eligible staged text resources, blocks external network access, and does not automatically load external CDNs or binary assets. The runtime image channel sends refreshed snapshots, not a continuous desktop stream or remote control.

For a visual Android project, open **Preview & share visual**. Tap **Share frame with AI**, or explicitly enable the optional auto-share checkbox while the view is open. The AI reads the latest shared frame via the existing single MCP tool:

```json
{"ops":[{"tool":"preview","args":{}}]}
```

For a supported Linux/Termux/desktop runtime, install Pillow once, start the CLI with the trusted-execution option, run the renderer through the existing `bash_run` tool, and save output to `renders/frame.png`. Then call `visual_preview` directly with `{"path":"renders/frame.png"}`. It reads fresh bytes, so repeated calls support iterative visual inspection. No per-engine connector is required. Trusted execution is **not** an OS security sandbox.

Typical output producers include Blender bpy's render-to-file API, a rendering-enabled Godot viewport saved as PNG, a browser screenshot, or a Python plotting library. They all share the same frame protocol. Blender image transport was exercised with an actual bpy-generated render locally; Godot viewport capture, Android native capture, Modal deployment, and live provider image handling still need verification.

## Start on Android

See [Android build, connection and security details](android/README.md). The app uses an embedded Python runtime and a device-owned relay. A supported AI provider account and one-time connector pairing are required; provider access and tunnel availability are controlled by those services. No separate model API key, Termux installation, or Codex account is required for the Android app.

The Connection Hub stops exposing a workspace when the project is stopped. A signed Android update must use the existing package ID and release certificate. Do not uninstall the app just to update; private storage would be removed.

## Develop and test

Linux/Termux Python 3, standard library for core operations; Pillow is optional for native-render previews.

```sh
python -m pip install Pillow  # only for renderer-output preview
python devtools/check.py
python devtools/test_android_adapter.py
python devtools/test_connection_hub.py
python qpeo-universal.py --help
```

The automated suite uses local fixtures and simulated provider connections, not model inference. CI builds an unsigned Android release; the owner signs it outside CI. The experimental web workbench and CLI remain available; see [direct chat research](DIRECT_CHAT.md).

## Boundaries

Qpeo is experimental. It does not bypass provider quotas, install arbitrary desktop packages on Android, promise perpetual free inference, or guarantee a stable tunnel. Public repositories contain only project source, documentation, and reproducible tests: no credentials, private signing material, personal projects, or real session data.
