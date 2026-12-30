# Qpeo-managed Android Linux runtime (development only)

The latest investigation separates **one workflow/UI** from **one Android package/UID**. A PRoot process is not a security boundary: if launched under the main Qpeo UID, AI-selected native code would share access to its provider credentials, app files and Keystore. The first managed implementation therefore uses an optional Qpeo-owned runtime package, `id.qpeo.runtime`, with a distinct UID. It does not require Termux, a terminal session, root, or cloud execution. It is not yet a single-APK solution.

## Evidence and architecture

- [Android API 29 execution restriction](https://developer.android.com/about/versions/10/behavior-changes-10#execute-permission): writable app files cannot be directly executed by ordinary modern apps. The host PRoot and its loader enter through the APK's read-only native library directory. Do not lower target SDK or ask the phone to be rooted.
- [Termux PRoot v5.1.107.105](https://github.com/termux/proot/tree/v5.1.107.105): the current pinned fork succeeded in the previous ARM64 Linux PRoot tests, unlike the old Ubuntu 5.1.0 build.
- [Tessera Linux native binary notes](https://github.com/daryan044/tessera-linux/blob/main/docs/native-binaries.md) and [DroidNative architecture](https://github.com/DroidNative/DroidNativeApp/blob/main/docs/architecture.md): independent public examples of packaged Android PRoot/guest loader. They are feasibility references, not imported application code or proof that Qpeo works on Android.
- [Android AVF security](https://source.android.com/docs/core/virtualization/security): protected VM availability/permissions are not assumed for ordinary third-party apps. A future single-package isolated VM needs its own proof of support and performance.

```text
Qpeo UI / provider credentials (UID A)
    explicit signature-checked setup activity, user chooses verified rootfs
    authenticated loopback runtime protocol, no project access by default
Qpeo Runtime extension (UID B)
    foreground lifecycle, packaged Bionic PRoot + loader
    private Debian ARM64 rootfs, Python/CLI/package manager
    on-demand Xvfb + continuous capture + input + structured state
    staged artifacts only
```

The APKs will eventually require the same release signature, but not a shared UID. The runtime Activity is signature-permission protected and checks the actual caller/package and UID. The main app checks the signature and different UID before starting and accepting pairing. No keys are displayed or returned through MCP; the pairing token is returned only to the authenticated main Qpeo caller. The existing native trust toggle remains a separate per-project owner decision.

## Build/test plan — no APK packaging

- `android/build-native-host.sh`: fetches PRoot/talloc pinned by the published SHA-256 checksums, compiles Bionic ARM64 host binaries with NDK, disables 32-bit guest support, checks ELF architecture and dynamic dependencies. Later releases must include the applicable upstream licenses, exact corresponding source and patches. Do not distribute the development binaries as a release without that compliance.
- `android/build-native-rootfs.sh`: build Debian bookworm ARM64 from signed distribution repositories on a disposable native ARM64 CI VM. Include Python, base and optional visual tools, no Blender or Godot preinstalled, and produce a checksum. No APK.
- `RootfsInstaller`: streams and verifies the entire compressed image before extraction; bounded expansion/entries, transactional staging, rejects traversal, duplicate paths, device files and unsafe hardlinks; deferred guest symlinks. Only ordinary permission bits. Rootfs overwrite is forbidden. Initial import still requires the owner to select a trusted checksum-pinned archive. A signed catalog/automatic download and image update/recovery UI are open.
- `RunnerLaunch`: starts the bundled launcher from nativeLibraryDir, only a minimal explicit set of device/proc binds. No Android shared storage or Qpeo app-private directories. Runtime code still has runtime UID permissions and network; the extension is not a sandbox separating native jobs from each other.
- `RuntimeService`: user starts from visible Activity, foreground notification with stop action, explicit lifecycle. Android background process limits and restarts need physical validation.
- `SetupActivity`: user-controlled rootfs import/start/connect. The main settings link opens this managed flow. Manual Termux/Linux companion is retained as a separate optional compatibility route, never automatic fallback.
- CI: source compile, Java importer tests, ARM64 image generation/probes. No assemble or APK packaging.

## Remaining device gates

Actual Android Bionic executable/guest loader startup, W^X behavior, kernel tracing, rootfs import on Android storage/SELinux, service lifecycle and reliable shutdown must be tested on a stock ARM64 phone. No claim that a correct ELF or Linux test proves a real Android guest launch. Xvfb software rendering is an initial path; GPU acceleration (device-specific Mesa/VirGL/Wayland alternatives) requires real renderer probes and explicit fallback. A continuous capture producer is not a guarantee that each AI provider consumes continuous video; typed frame/state sequences require provider validation.

## Graphics compatibility beyond CPU rendering

The viewport now obtains the actual OpenGL vendor/renderer/version via a bounded GLX probe. The initial profile explicitly requests software rendering. No hardware acceleration is asserted unless supported by a later verified GPU profile. A live display continues to work even if GLX is absent (for example, non-3D apps).

A useful follow-on implementation is an Android-side EGL/GLES renderer bridge, using guest Mesa virpipe and a packaged VirGL server. See [Mesa VirGL architecture](https://docs.mesa3d.org/drivers/virgl.html), [Android VirGL/ANGLE field reports](https://github.com/termux/termux-packages/issues/19617), and [Mesa Venus requirements](https://docs.mesa3d.org/drivers/venus). Do not mistake a Vulkan-capable Android phone for a working Linux Vulkan guest. VirGL server packaging, shared socket mapping, GL version, real hardware acceleration and stability on the target GPU remain separate engineering gates. Do not apply fake Mesa version overrides to pass the gate.
