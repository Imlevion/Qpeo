# Qpeo

**A local-first AI development workspace for Android.** Qpeo connects supported AI chats to a selected project folder through one reusable MCP connection, with staged edits, review before save, and visual feedback from real rendering code. It is not a model, a cloud IDE, or a separate MCP server for every third-party library.

**Current Android source and packaged release: 0.24.0** · Universal runtime: 0.13.3. The ARM64 release was built and verified with the existing release certificate. Device and provider interoperability must be tested separately from offline protocol checks.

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
| Android app | Scoped HTML/CSS/JS staged source | Local WebView, refresh on source revision, manual share or session-only automatic frame capture while Preview is open |
| Android app, external renderer | User-selected actual rendered image | Import render and explicitly share; source relationship is not verified |
| Universal Python runtime, trusted execution enabled | Any supported rendering package or command, saving a PNG/JPEG/WebP under `renders/` | `visual_preview` returns a real JPEG MCP content block with source and frame hashes, dimensions, and capture time |
| Android external runtime (0.24.0) | User-configured [Modal runner](https://github.com/Imlevion/qpeo-modal-runner), selected staged text snapshot | Integrated asynchronous execution, per-run render directory, real JPEG MCP images; requires deployed compatible runner |

The Android app does not execute arbitrary native libraries in the phone process or launch desktop applications. Version 0.24.0 connects an optional external execution backend through the same provider MCP connection. A compatible Linux/desktop/cloud runtime is required for native packages such as bpy or a rendering-enabled Godot executable. Android WebView preview is scoped to eligible staged text resources, blocks external network access, and does not automatically load external CDNs or binary assets. The runtime image channel sends refreshed snapshots, not a continuous desktop stream or remote control.

For a visual Android project, open **Preview & share visual**. Tap **Share frame with AI**, or explicitly enable the optional auto-share checkbox while the view is open. The AI reads the latest shared frame via the existing single MCP tool:

```json
{"ops":[{"tool":"preview","args":{}}]}
```

For a supported Linux/Termux/desktop runtime, install Pillow once, start the CLI with the trusted-execution option, run the renderer through the existing `bash_run` tool, and save output to `renders/frame.png`. Then call `visual_preview` directly with `{"path":"renders/frame.png"}`. It reads fresh bytes, so repeated calls support iterative visual inspection. No per-engine connector is required. Trusted execution is **not** an OS security sandbox.

Typical output producers include Blender bpy's render-to-file API, a rendering-enabled Godot viewport saved as PNG, a browser screenshot, or a Python plotting library. They all share the same frame protocol. Blender image transport was exercised with an actual bpy-generated render locally; Godot viewport capture, Android native capture, live Modal deployment, and live provider image handling still need verification.

## Android external runtime (optional)

1. Deploy the current [Qpeo Modal Runner](https://github.com/Imlevion/qpeo-modal-runner) to your own Modal account. Keep its runner access key private. A cloud runtime is optional and may incur resource costs.
2. In Qpeo Settings, choose **Configure external runtime**. Enter the HTTPS Modal endpoint and its access key in the local Android dialog once; both are encrypted using Android Keystore. No credentials are passed to the AI provider.
3. Create or open a project and explicitly **Enable external runtime**. The selected text source can now be synchronized to the external sandbox, and the selected AI is allowed to execute commands there. Without this consent, the phone remains in local staging mode.
4. Start your usual AI session. The same Qpeo MCP tool supports a single operation per call:

   - `runtime_status {}`: current runtime availability.
   - `runtime_run {script,seconds?}`: queue execution or dependency installation. The first run verifies the backend protocol, and changed staged source is synchronized (up to 4 MiB, 1000 files).
   - `runtime_poll {job}`: fetch pending status or completed output.
   - `runtime_preview {path:"renders/frame.png"}`: request a visual inspection of the latest execution's output; `runtime_poll {job}` returns a typed image block with revision metadata.
   - `runtime_cancel {job}`: request cancellation.

   Each run starts in `/work/project`. Save render output to `$QPEO_RENDER_DIR/frame.png`; Qpeo maps the logical preview path to the specific run, preventing an earlier render from being mistaken for a fresh frame. Preview & share visual → **Runtime frame** also displays the latest inspected image on the phone.

The Android source stays authoritative. Cloud file changes are not applied to the phone automatically; use staged Qpeo source edits and review/save. Runtime-only dependencies should live outside the mirrored project, for example `/work/.local`. Changed local source replaces the remote project snapshot on the next run. Only selected eligible text is synchronized (not binary assets). Stop/disable/switch cancels active runtime access; completed cloud files and packages may remain in your Modal volume until you remove it. No Android shell is exposed. This is an opt-in connection, not built-in free hosting or guaranteed native-library support.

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
