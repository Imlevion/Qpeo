# Quickstart — from folder to completed artifact

For Qpeo 0.29.0-rc6 and Qpeo Runtime 0.29.0-rc1. Update the main app in place using the same release certificate; the existing Runtime extension remains compatible; the previously imported verified Debian rootfs is unchanged. The native extension and rootfs are optional for non-native jobs.

## 1. Connect your local Linux environment

Install both signed APKs using the same release certificate. Do not uninstall an existing Qpeo installation merely to update it; Android private app storage can be lost. In Settings, select **Set up Qpeo local Linux runtime**. Import the provided `qpeo-debian-arm64.tar.gz` without extracting it. This is an operating-system filesystem archive, not a picture. The candidate pins the verified archive SHA-256 automatically. Start the local runtime and press **Connect to Qpeo**. Keep the runtime service running.

The original rootfs used by rc1 is still accepted by rc2. The rc2 importer translates 45 hardlink records to checked relative symlinks in the installed tree because Android disallows native hardlinks for ordinary apps. If import fails, **Copy import diagnostic** copies the full error without needing a screenshot. Rootfs creation is described in [managed Linux](managed-linux-runtime.md).

## 2. Choose the actual project

- **New project:** create a folder for a new project.
- **Current project:** immediately reopen the current session, including a prepared project that has not started.
- **Open folder:** choose an existing local folder via Android's document picker; select the eligible project files Qpeo may share. If a project is prepared or has unsaved review changes, switching safely suspends it as a draft first (including the entered task), unless a runtime job is still pending. While AI access is active, Qpeo opens the current session and explains that you must stop and review it before switching.
- **Recent projects:** tap to open, or hold to manage. Saved drafts and unfinished writes remain protected; deletion requires a separate confirmation.
- If you want the AI to edit, turn off read-only mode. Original files are not silently overwritten.
- The selected folder is the authoritative project. Qpeo maintains a staged source snapshot and transfers relevant files to runtime jobs. It is not yet a live shared filesystem.

## 3. Enable the right engine

| Control | Use for |
|---|---|
| Enable local runtime | Python/WebAssembly, JavaScript worker and interactive WebView |
| Enable trusted local companion | Managed Linux, native Python, APT, compatible Blender/Godot/CLI tools |
| Use cloud runtime instead | Only a deliberately configured and authorized external runner |

In 0.29.0-rc1, enabling trusted Linux also enables the local Python/JS/WebView adapter; the native button disables only Linux, and the local button disables all local execution. Cloud remains exclusive and optional. In earlier distributed 0.28 builds the modes were exclusive. A label such as **Trusted local Linux · done** means that the last runtime job has completed, not necessarily succeeded. The AI should inspect the actual job result.

## 4. Pair AI and start

Configure the desired provider in AI connection. Pair the Qpeo MCP connector using the displayed URL and approval flow (only share your own authorized connector details). Select and start your project, then choose **Copy prompt & open app** (installed Android app), **Copy project prompt only** (stay in Qpeo and paste into the chat yourself), or **Copy prompt & open web chat** (explicit browser). On AI connection, **Open app** does not change the clipboard; **Connector setup in browser** opens provider configuration separately. Pairing no longer automatically redirects into a browser. The prompt is available only while the project grants access. Enable the Qpeo connector in the chat. The handoff prompt includes the workspace identity, session identifier, scope and runtime instructions; it is not the sole enforcement mechanism.

The provider first inspects the active workspace, confirms the expected folder and uses Qpeo tools. The capabilities response includes task-aware routing hints and local readiness for each adapter; ordinary source edits do not start a runtime, and only interactive visual work needs a viewport. The AI selects an authorized engine before writing the script; code is never silently translated to another engine or sent to cloud. An example task:

> Inspect the active Qpeo workspace and verify its name. Discover runtime capabilities and installed packages. If a compatible Blender is not installed, install it locally. Create an original mechanical robot, inspect its actual viewport from multiple angles, refine visible defects and export a .blend artifact. Report the saved/staged state accurately.

The AI may also use supported visual feedback for websites, plots, data visualizations, or other tasks. A viewport is unnecessary for nonvisual work.

## 5. Observe and save

The AI receives real frame/state results when supported. Local native capture runs continuously while the viewport is open, while provider observations are requested and bounded. Provider UI display is not guaranteed. The Preview screen can open the runtime viewport and enter Android Picture-in-Picture when supported; resizing and positioning are controlled by Android. Split-screen or the regular preview remains the fallback. The floating view is read-only (the AI retains input ownership); waiting frames are clearly labeled and a closed session stops the floating preview.

Source changes are staged. For generated model, image, document or data outputs, check **Generated outputs** and press **Save file**. The original folder receives an approved new file under `artifacts/`; existing files are not overwritten. Source reviews are separate. An output marked staged is not yet saved. If an Android document provider interrupts a reviewed source save, the recovery button retries only files whose hashes still match the reviewed before/after states; it never overwrites an unrelated external edit. Safe diagnostics in Settings contain state flags but no secrets, connector URLs or source.

After **Stop and review**, review any source and generated files. Save or discard them deliberately, then **Next project** returns to idle. In 0.29.0-rc1, a completed or empty reviewed session can be left by selecting another folder. For unsaved work, use **Suspend & switch project** then select the draft in Recent projects. Do not discard work merely to reopen a folder.

## 6. Resume a task

When switching to a chat, leave Qpeo and the runtime services running. Background restrictions, network relay availability or Android process termination may interrupt jobs. Return to Qpeo and check the same active workspace. Reconnect if necessary; use the same AI chat and ask it to inspect the current workspace and pending job status before restarting a task. In 0.29.0-rc1, staged edits and committed artifact records have private durable journals. A restored draft requires new owner consent and connection setup. An in-process relay interruption retains job IDs; after process death, enable Linux again to check a journaled native job by its original ID. If the companion is still alive, Qpeo polls rather than replaying the script and can resume partially downloaded bytes; if the companion or job is gone, it reports an error. WASM or WebView execution cannot survive app process termination.

Indonesian summary: pilih folder proyek → aktifkan companion untuk tugas native → mulai provider → aktifkan konektor Qpeo → AI cek workspace dan runtime → tinjau/simpan hasil. Jika koneksi putus, cek status job yang lama dulu; jangan langsung menjalankan instalasi kedua kali.

### Sound and project management

Tap the sound icon in Studio or the work sheet header to mute or unmute; Settings also has the persistent Voice & sound effects setting. Press and hold a project in Recent Projects or the in-app Open folder list to show its deletion options. Manage in Recent Projects and Manage projects in Settings remain available for batch navigation. For a linked phone folder, choose Remove from Qpeo to preserve original files, or Delete phone folder & files to permanently delete it if Android permits. Finish or discard outstanding drafts and resolve interrupted saves first. Each removal requires confirmation.

## Preview requests and review in RC6

Allow notifications to see requests while using your AI app. You can also open **Current project** to see the request. Use **Open preview** and share the frame, or review the requested runtime permission. Return to the same chat and say “Continue” if the provider paused. Qpeo cannot restart a provider turn automatically.

After **Stop and review**, tap a changed source file to inspect additions and removals. Save or discard generated outputs before saving the source changes. You can keep the existing Runtime extension and imported Debian environment.
