# Local native compatibility and companion protocol (0.28.0 candidate)

Qpeo's single MCP gateway can now route explicitly trusted workloads to a companion running locally on the same phone. Its Linux userspace is independent of WebView/Pyodide and can use native compatible ARM64 executables. This is not a claim that all Linux binaries, x86 desktop wheels, drivers, Blender versions, or Godot versions work on Android. The 0.28.0 candidate was built after the full automated integration gate; see [verification](verification.md) for field-test evidence and limitations. Managed Linux is the recommended on-device route; manual companion setup below is optional.

## Optional manual companion setup (not required by managed Linux)
Use a dedicated Termux installation/environment without sensitive files. Install the official Termux app and its PRoot Distro package; follow the upstream PRoot Distro documentation for a Debian ARM64 userspace. Use a current Termux PRoot package (the CI diagnosis succeeded with the pinned Termux fork 5.1.107.105; Ubuntu PRoot 5.1.0 failed even on /bin/true). Within that userspace install Python 3.11+ and Bash (install python3-pil for native still-image preview). For interactive visual tasks also install Xvfb, xauth, xdotool and FFmpeg (for example, with Debian's apt package manager). Install the particular tools required by the task from that distribution or a compatible ARM64 release. Check installation and versions yourself; package availability varies across distributions. Initial downloads need network access. The computation runs entirely on the phone.

Clone this repository inside the dedicated Linux environment, select the development branch, then run. For Debian/Ubuntu, the optional owner-confirmed setup script installs base dependencies (or visual dependencies with argument visual):

```bash
bash runtime/setup-linux.sh visual
```

Start the companion:
```bash
python3 runtime/companion.py
```
Keep that process running. A fresh 43-character pairing key is displayed. In Qpeo Settings use **Pair on-device Linux companion**, then explicitly enable **trusted local companion** for each selected project. Do not share the key with an AI, website, or other app. Restarting the companion rotates the key. Qpeo only contacts IPv4 loopback port 38741 without redirects or proxies; requests and responses have HMAC proofs with nonce/time validation. The key is encrypted with Android Keystore in Qpeo. Neither cloud runner nor MCP credential forwarding is required.

**Trust boundary:** PRoot is not a security sandbox. The trusted native job can access whatever the companion user can access, including its network, processes and files. No Android storage permission should be granted to this dedicated environment. Do not install it in a Termux environment that contains credentials or important files. Qpeo's separate app UID keeps its private data out of that environment, but this is not protection against intentionally malicious program code within the companion. Do not enable the native mode for an untrusted provider/workflow. User approval is required per project; never silently switch from WASM to native or cloud.

## General API
- `runtime_capabilities {}` reports exact local companion executable discovery and display tooling. Discovery does not certify workload correctness or GPU compatibility. Use runtime_packages with engine native to query installed dpkg packages; the default registry remains pinned Pyodide.
- `runtime_run {engine:"native",script,seconds?,assets?,outputs?}` executes Bash inside a confined **working directory** (not a sandbox). The chosen source and input assets are copied through authenticated loopback chunks; no direct source writes or uploads to a compute service. Packages and CLI helpers can persist across jobs under `QPEO_PACKAGE_DIR` (venv/bin and bin are on PATH). Package installs still use the companion account and network; the owner explicitly trusts native execution. Each job has `QPEO_PROJECT`, `QPEO_OUTPUT_DIR`, `QPEO_RENDER_DIR`, `QPEO_VISUAL_STATE`. The AI writes declared relative outputs under QPEO_OUTPUT_DIR; When Pillow is installed, a bounded frame generated under QPEO_RENDER_DIR can be pulled via runtime_preview as well. Declared artifacts are checked and staged in the same shared vault as WASM and JS.
- `viewport_open {engine:"native",script,width?,height?,seconds?,assets?}` launches a persistent project-only virtual X11 display on demand. The launcher need not be a game: a scientific plot window, document editor, CAD tool or visualization can use the same display. Software GL is the initial compatibility route; performance and actual support vary. No whole-phone capture.
- `viewport_observe {}` reads fresh pixels from a continuous 5 fps local capture process for that display, with sequence, dimensions, optional project JSON at QPEO_VISUAL_STATE, and bounded console output. `viewport_input` supports tap, swipe, key with original display coordinates; scale from the returned frame dimensions.
- `viewport_watch {count:2,interval_ms:500}` supplies multiple sequential typed image+state samples for motion and feedback, not a continuous video stream to every AI provider. The Android visual preview screen uses repeat observations while open. Provider support for multiple image blocks must be checked separately.
- `viewport_export {outputs:[...]}` reuses the shared create-only artifact review. `viewport_close` stops the display and job; companion also expires old sessions.
- The WebView viewport and WASM/JS profiles remain available; user can select the non-native mode. A native job cannot silently escalate to cloud.

## Release gate (do not build a release until these are completed)
- Actual transport/auth/cancellation, input/output checksums and cross-adapter reuse: pass in local Linux tests.
- Blender `bpy` save and artifact transfer, Godot headless execution and artifact transfer: pass on the x86_64 Linux test host, **not on Android**.
- X11 continuous capture, actual display pixels/input/structured state and multi-frame observation: pass on x86_64 and ARM64 Linux.
- ARM64 Linux PRoot: pass using the checksum-pinned Termux fork 5.1.107.105, compiled for Linux ARM64 with the 32-bit guest loader disabled for this test only. Ubuntu PRoot 5.1.0 failed before running the companion. This verifies a Linux tracing path, not Android kernel or actual Android package compatibility.
- Android Java integration compile: pass without assembling or packaging an APK.
- Physical ARM64 Android (blocking release): setup/dependency installation, package discovery, actual Blender/Godot workload, graphics backend and performance, foreground/background lifecycle and thermal/memory limits, permissions, pairing/auth, native dialog and UI preview, artifact save to SAF.
- Actual AI provider acceptance of typed image sequences, input/iteration and native task workflow, including non-game work.
- Further self-contained native packaging, hardware acceleration/driver coverage and automated owner-approved dependency install remain open. This companion is a deliberate first compatibility path, not a finished universal runtime.
