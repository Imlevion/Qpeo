# Qpeo-managed Android Linux runtime (0.28.0 release candidate)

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

The APKs require the same release signature, but not a shared UID. The runtime Activity is signature-permission protected and checks the actual caller/package and UID. The main app checks the signature and different UID before starting and accepting pairing. No keys are displayed or returned through MCP; the pairing token is returned only to the authenticated main Qpeo caller. The existing native trust toggle remains a separate per-project owner decision.

## Native integration test gate (no APK packaging in this workflow)

- `android/build-native-host.sh`: fetches PRoot/talloc pinned by the published SHA-256 checksums, compiles Bionic ARM64 host binaries with NDK, disables 32-bit guest support, checks ELF architecture and dynamic dependencies. Later releases must include the applicable upstream licenses, exact corresponding source and patches. Do not distribute the development binaries as a release without that compliance.
- `android/build-native-rootfs.sh`: build Debian bookworm ARM64 from signed distribution repositories on a disposable native ARM64 CI VM. Include Python, base and optional visual tools, no Blender or Godot preinstalled, and produce a checksum. No APK.
- `RootfsInstaller`: streams and verifies the entire compressed image before extraction; bounded expansion/entries, transactional staging, rejects traversal, duplicate paths, device files and unsafe hardlinks; deferred guest symlinks. Only ordinary permission bits. Rootfs overwrite is forbidden. Initial import still requires the owner to select a trusted checksum-pinned archive. A signed catalog/automatic download and image update/recovery UI are open.
- `RunnerLaunch`: starts the bundled launcher from nativeLibraryDir, only a minimal explicit set of device/proc binds. No Android shared storage or Qpeo app-private directories. Runtime code still has runtime UID permissions and network; the extension is not a sandbox separating native jobs from each other.
- `RuntimeService`: user starts from visible Activity, foreground notification with stop action, explicit lifecycle. Android background process limits and restarts need physical validation.
- `SetupActivity`: user-controlled rootfs import/start/connect. The main settings link opens this managed flow. Manual Termux/Linux companion is retained as a separate optional compatibility route, never automatic fallback.
- CI: source compile, Java importer tests and ARM64 image probes. No assembly in this test gate; the separate candidate workflow packages only after all jobs pass.

## Verification and owner field test

See [current verified evidence and owner-reported first Blender workflow](verification.md). The rc2 candidate was packaged only after six successful native integration jobs.

### Scope of testing

The automated release-candidate gate covers Bionic compilation, full archive import, an actual ARM64 guest, package installation, visual input, GL transport, wire contract, and cleanup. A successful candidate is handed to the owner for their own acceptance testing. A correct ELF or Linux test is not proof of real Android guest launch. Xvfb software rendering is an initial path; GPU acceleration (device-specific Mesa/VirGL/Wayland alternatives) requires real renderer probes and explicit fallback. A continuous capture producer is not a guarantee that each AI provider consumes continuous video; typed frame/state sequences require provider validation.

## Graphics compatibility beyond CPU rendering

The viewport now obtains the actual OpenGL vendor/renderer/version via a bounded GLX probe. The initial profile explicitly requests software rendering. No hardware acceleration is asserted unless supported by a later verified GPU profile. A live display continues to work even if GLX is absent (for example, non-3D apps).

Qpeo now includes a source-pinned Android VirGL build recipe and an on-demand host process. The managed guest uses only the private runtime-owned /tmp bind with the standard vtest socket /tmp/.virgl_test, requests the host server when the first visual task opens, and selects Mesa virpipe only after a bounded running GL window reports the VirGL renderer. The GL window probe avoids the known glxinfo X_GetImage BadMatch presentation issue; the integration test still requires actual colored GL output in the captured viewport. Otherwise software continues with an explicit fallback reason. A verified VirGL renderer proves the bridge, not necessarily physical acceleration (the host may itself use software).

References: [Mesa VirGL architecture](https://docs.mesa3d.org/drivers/virgl.html), [Andronix standalone renderer source recipe](https://github.com/AndronixApp/andronix/tree/84f12074d8415a1c0b106432965223a6869c796a/standalone/virgl), [Debian vtest server](https://packages.debian.org/en/bookworm/virgl-server). No third-party app is required. The MIT Android portability patch is fetched by immutable revision and checked by SHA-256; upstream licenses are retained. CI builds the Bionic host server and exercises the actual guest GL bridge against an EGL server on ARM64 Linux with real rendered pixels. Android-specific rendering and driver performance remain device-dependent. No version overrides.

The owner stop pipe is independent of the AI-facing protocol. PRoot does not reliably forward SIGTERM, so the parent sends STOP on inherited stdin, the companion closes sessions and listener, and CI requires a clean process exit and closed port even with an active job.

## Provider-facing verification

The compact tool catalog explicitly accepts the native engine and temporal watch arguments. The test uses the authenticated Streamable HTTP endpoint, not an internal direct function alone, and checks the ordered image/state blocks plus input. This validates the wire contract; it does not use any model inference. The rootfs test runs the same Java importer and pinned Commons Compress dependency against the complete Debian archive before starting the Bionic PRoot launcher.

## Automated candidate gate

The runtime-candidate workflow checks for a successful native-platform workflow on the **identical commit** before packaging. It downloads the exact tested Bionic binaries and rootfs artifact, includes the rootfs digest as an immutable asset (the owner only selects the matching archive), and retains upstream source/notice artifacts. Both unsigned packages must be privately signed with the same Qpeo release key to allow signature-scoped pairing. The stable release branch remains unchanged. The rootfs is optional static data; running tasks requires neither a cloud service nor a third-party terminal.

## Android importer compatibility hotfix (runtime-host 0.28.0-rc2)

Android SELinux prohibits hardlink creation by untrusted apps. Archive hardlink records are converted to verified relative symlinks inside staging, consistent with PRoot's link2symlink mode. The already-distributed rootfs checksum does not change. Import failures report phase, archive entry, exception class and a copyable persistent-on-screen diagnostic. The full integration gate reruns against the exact published rootfs.
