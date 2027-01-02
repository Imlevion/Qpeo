# Verification and field evidence

Keep automated integration results, device observations, and roadmap claims separate.

## 0.29.0-rc18 · 2 January 2027

[Source 605150c](https://github.com/Imlevion/Qpeo/commit/605150cb6319ae2cc5eba67f9ee430ab7a9c1fdb) passed [native integration and packaging](https://github.com/Imlevion/Qpeo/actions/runs/53292595989) and [viewport checks](https://github.com/Imlevion/Qpeo/actions/runs/53292595991) including X11, Android API 30 and 35 emulators. The runtime status and capabilities fixture returned 642 bytes in one call.

The [MCP branch tests](https://github.com/Imlevion/Qpeo/actions/runs/53291686622) reused an authenticated loopback session at 203 and 215 seconds. Simulated relay recovery preserved the grant. Pairing tests covered decisions, expiry, replay and provider mismatch. Live provider disconnects and notification interaction on a physical device remain unverified.

[Publication checks](https://github.com/Imlevion/Qpeo/actions/runs/53293609974) verify v2/v3 signatures, certificate continuity and anonymous downloads against the signed originals.

| APK | Version code | SHA-256 |
|---|---:|---|
| Qpeo | 29017 | `06f3f697bc5a7eb160f33a4e9789fe38ece7f4e81d44f52c9f945c0c53e6b465` |
| Runtime | 13 | `1662a20364bfecd255d5a0e788b1218cf0fdb67cd0627ec30cf1dcbb48f8bb9b` |

## 0.29.0-rc17 · 2 January 2027

[Release source](https://github.com/Imlevion/Qpeo/commit/46c47b76493da77d73b8fb249208a5cb8b480e78) passed [native integration and packaging](https://github.com/Imlevion/Qpeo/actions/runs/53286092423), including X11 input and live pixels, the ARM64 root filesystem and VirGL rendering. [Android viewport checks](https://github.com/Imlevion/Qpeo/actions/runs/53286092387) exercised WebView on API 30 and API 35 emulators.

The asset-only fixture used one GLB and three FBX files. A single request combining `runtime_artifacts`, `viewport_assets` and `search` returned all four assets in a 561-byte result. The tests also cover oversized files, an empty directory, access expiry, owner consent, and rejection of mixed inventory and write requests. This measures connector behavior. Real chat token use and physical device behavior remain unverified.

[Publication checks](https://github.com/Imlevion/Qpeo/actions/runs/53287179289) verify the release certificate, v2 and v3 signatures and byte-for-byte anonymous downloads.

| APK | Version code | SHA-256 |
|---|---:|---|
| Qpeo | 29016 | `f46e902c699df781083e84477bd218931b19846b170b1226a0c35441e5c76192` |
| Runtime | 12 | `518d3ee8cbbebb9738b8b3d6cffe43d5049b7ba47abfb6146ce0368dacc11e2f` |

## 0.29.0-rc16 · 2 January 2027

[Source ee9771b](https://github.com/Imlevion/Qpeo/commit/ee9771b61c445e7ac8a9ec74167e70f70f170dfb) passed the [native integration and packaging jobs](https://github.com/Imlevion/Qpeo/actions/runs/53273128464). The mobile budget fixture returned 280 bytes for poll and 292 for read. These measurements describe response sizes. Actual chat token use and tool selection depend on the provider.

[Viewport tests](https://github.com/Imlevion/Qpeo/actions/runs/53273128480) passed native X11 pixel, input, state, watch and artifact checks and Android WebView on APIs 30 and 35. The first API 35 canvas check exceeded eight seconds. The unchanged job passed on retry. Physical phone behavior and provider quotas remain unverified.

[Release checks](https://github.com/Imlevion/Qpeo/actions/runs/53274382333) verify v2 and v3 signatures and compare public downloads with the signed files.

| APK | Version code | SHA-256 |
|---|---:|---|
| Qpeo | 29015 | `668650386c8dfd3a2a207291aa4221336a952b8d98ee1da779bad84c1c64b759` |
| Runtime | 11 | `d131ef6583f9c2946a9823159e1de3390b89cd80490f98d3c40af11faa04fb69` |

## Historical 0.28 candidate

- App: 0.28.0-rc1. Runtime extension: 0.28.0-rc2 (import fix).
- [Native integration gate — 6/6 jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/52823024199), source commit [d805d2a](https://github.com/Imlevion/Qpeo/commit/d805d2a4f87c1d757d9b22253b33e9cab7edf331).
- [Candidate packaging — passed](https://github.com/Imlevion/Qpeo/actions/runs/52823736075). Both unsigned APKs assembled only after the exact commit passed the gate; privately signed runtime update and main app use the same Qpeo release certificate.
- Exact distributed compressed Debian ARM64 image SHA-256: `fe91688b2826b233912226f31234c6f97c59f4e8f237a46a48177611367bd3a9`. rc2 uses the same archive as rc1.

| Automated check | Evidence |
|---|---|
| Linux x86-64 and ARM64 | Native transport, viewport and regression tests |
| Android compilation | Android Java integration and rootfs importer unit tests, no APK in test gate |
| Android/Bionic PRoot and native loader | Cross-compiled and executed with real ARM64 Linux guest on CI |
| Android VirGL host | Source-pinned cross-compilation |
| Complete Debian archive | Full Java importer, 45 verified hardlink-to-symlink translations, executable guest Python |
| Native packages | Actual APT installation and NumPy native shared-library execution |
| Blender | Actual bpy save and artifact transfer |
| Godot 3 | Actual headless script and artifact |
| Viewport | Real X11 pixels, input, state, temporal watch, artifact transfer |
| VirGL | Actual guest GL transport and colored GL viewport pixels over CI host software EGL |
| Lifecycle and protocol | Authenticated HTTP image/state blocks, cancellation, checksum, reuse, graceful owner-pipe shutdown and closed port |

CI is not equivalent to running Android on every device. The ARM64 integration exercise uses Linux runners, not a real handset. GPU performance and vendor drivers are not certified by cross-compilation.

## Owner field test — first native creation workflow

Reported by the project owner, 31 December 2026. Gemini Helium free tier, ordinary initial prompt. The owner selected an empty Android project folder; Gemini recognized the Debian ARM64 runtime and started installing Blender, created a robot construction script, later completed the task, and supplied a Blender model the owner opened in an external 3D viewer. The model had visible mechanical body geometry, articulated-looking components, colored materials, and details at multiple scales. The owner found the first-prompt output promising, with fingers and small surface details needing refinement.

| Observation | Confidence |
|---|---|
| Workspace selection/recognition and native runtime discovery | Owner-reported live interaction |
| Blender install, 3D creation and usable output | Owner-reported; exported model visibly inspected in an external viewer |
| AI inspecting Blender viewport | Reported by the owner, not independently traced |
| Gemini chat showing user-facing live preview | Did not display during this test |
| Interruption and resume | Initial connection interrupted; task was later completed; precise cause unverified |
| ChatGPT or Claude native creation | Not yet tested by owner |
| Other libraries, modern Godot versions, hardware GPU acceleration | Not established by this field test |

This establishes a useful real-device feasibility milestone, not a universal benchmark for model quality or engine compatibility. Private project files, screenshots, connector URLs and identifying session data are not included in this public repository.

## Acceptance criteria for future changes

Preserve the full runtime integration gate, verify real outputs rather than mock-only results, test workspace state transitions and long-running background/resume, and explicitly label provider-specific and device-dependent behavior. See [roadmap](roadmap.md).

## Workflow source regression development

Local development checks before release packaging: offline engine checks, Android adapter fixtures, connection hub fixtures, local runtime routing, live viewport contract, artifact exchange, workflow continuity (relay reconnect, review/reset, durable draft suspend/restore), and native companion HTTP transfer. A surviving native job was recovered via original authenticated ID, without script replay; a pre-seeded partial output resumed at byte offset 3 and was verified in full. A 128 MiB binary output was transferred, reused as an input, and compared by SHA-256. The initial stress test found that the authenticated replay cache could fill after 8192 requests; the corrected bounded replay cache preserves the replay window while avoiding repeated full-cache scans. Actual installed Blender generated a .blend file, packed a 4K source image plus roughness and normal textures into a material, and reopened the packed file via a second native job. Godot produced a headless artifact. JavaScript syntax was checked for both languages.

[First unreleased source checkpoint: all six native platform jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/52915200216). Changes after that checkpoint require independent exact-commit validation. [The real Chrome studio gate passed at four viewport sizes](https://github.com/Imlevion/Qpeo/actions/runs/52915893974/job/163824197964), including the workspace menu unlocking after an empty review. The Linux x86 gate now requires 128 MiB transfers and the real Blender packed-material workflow. These checkpoints were followed by additional lifecycle and exact-commit validation before packaging.

## 0.29.0-rc1 release candidate acceptance

The previous complete exact-commit gate passed [7/7 jobs](https://github.com/Imlevion/Qpeo/actions/runs/52916419107). Additional source regression coverage includes SAF write-ahead save recovery, partial provider writes and conflict refusal; safe diagnostic field allowlist; visible preview lifecycle generation guards, closed versus waiting frames, maximum frame age and same-session verification; and authentic NumPy, GCC and FFmpeg output. The release gate requires all existing cross-architecture and real-display tests plus the browser controls and preview lifecycle tests. Android PiP position/resize availability remains governed by the OS, not emulated by Qpeo. The local viewer never accepts input on behalf of the AI.

### Exact release record

- Tested source: [`66e820e61bfd42cdc02de47f42adf2188becaf1e`](https://github.com/Imlevion/Qpeo/commit/66e820e61bfd42cdc02de47f42adf2188becaf1e).
- [Complete native and UI integration gate, 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52918550486). Real browser hit targets at five sizes, native x86/ARM64, 128 MiB streaming and 4K packed PBR, NumPy/GCC/FFmpeg, Android compilation, Java preview lifecycle, ARM64 rootfs, Bionic PRoot, and real X11/VirGL.
- [Packaging succeeded](https://github.com/Imlevion/Qpeo/actions/runs/52919016455) only after exact gate success. Regression checks, pinned Pyodide and Three.js engine smoke tests, package metadata/contents, zip alignment and unsigned input checksums passed.
- Both packages signed privately using existing Qpeo release certificate; APK v2/v3 and ZIP integrity verified. Certificate SHA-256: `ad9adf646306e1414ff9997c11ea7b7c9eea6ef78630c3c27ca6ff52be13fd29`.
- Signed APKs supplied to the owner separately; Git contains source, tests, and verification metadata only.

| Signed file | Version code | SHA-256 |
|---|---:|---|
| Qpeo-0.29.0-rc1-release.apk | 29000 | `bb16f4a434add51478e66097a3d262305ca069190a878d06edd572d37e5d479f` |
| Qpeo-Runtime-0.29.0-rc1-release.apk | 3 | `bad6cd7c1336242aeaaa4861d1b7efac44eaaaa3e4cb69473615f49f362dc1b4` |

Existing verified Debian rootfs SHA-256: `fe91688b2826b233912226f31234c6f97c59f4e8f237a46a48177611367bd3a9` (unchanged). All engineering acceptance jobs are green; this is a release candidate rather than a claim of universal OEM, provider, desktop application, or GPU compatibility.

## 0.29.0-rc2 app hotfix acceptance

- Tested source: [`7cbef7bb1427e3f1e4227b1eda34ad41aad839e9`](https://github.com/Imlevion/Qpeo/commit/7cbef7bb1427e3f1e4227b1eda34ad41aad839e9).
- [Integration gate — all 7 jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/52921640026). The real browser gate passed at five viewport sizes and covered sound toggle with locked audio, mute after reload, and project management confirmation. Android adapter regressions cover confirmed local deletion, linked-folder unlink and simulated SAF deletion, active project and draft protection, and permission refusal. Android Java compilation and all native runtime regression jobs passed.
- [Gated packaging — passed](https://github.com/Imlevion/Qpeo/actions/runs/52922250535). Unsigned input checksums verified. The main app was signed using the existing release certificate; APK v2/v3 signatures and ZIP integrity verified.
- Signed main app: Qpeo-0.29.0-rc2-release.apk, versionCode 29001, SHA-256 `0299f04030b8129c60ccd552d02a86f5c96e3bfcd7bb4ff6f32ed7efc614b2d3` (30,508,673 bytes).
- Runtime extension versionCode 3 (0.29.0-rc1) remains unchanged; no new runtime install required. Physical Android storage provider behavior depends on its delete permissions.

## 0.29.0-rc3 direct interaction hotfix

- Exact source: [`2d646e99ae5658f67ac7901621ee5fa4df68e9e0`](https://github.com/Imlevion/Qpeo/commit/2d646e99ae5658f67ac7901621ee5fa4df68e9e0).
- [Complete integration gate — 7/7 jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/52958179798). The browser gate at 320×640, 360×720, 420×900, 800×1200 and 1200×800 includes actual element hit-testing after Studio navigation, header and direct sound, recent-project and picker long-press with release-click suppression, confirmation cancel and vertical action block spacing. Android adapter tests separately enforce nested picker deletion permissions and draft/folder boundaries.
- [Gated packaging — passed](https://github.com/Imlevion/Qpeo/actions/runs/52958694207). App versionCode 29002, same-certificate APK v2/v3 signing, ZIP integrity and local checksum verified.
- Signed main app: Qpeo-0.29.0-rc3-release.apk (30,512,769 bytes), SHA-256 `d0a0a3056a4f605bfda7684370309ba1465e179a4a260dd146c4b4c640c667c0`. Runtime extension 0.29.0-rc1 stays unchanged. Browser and CI fixtures do not establish behavior of all Android vendors' native storage pickers.

## 0.29.0-rc4 project navigation regression gate

- Exact candidate source: [cb5e745b8750](https://github.com/Imlevion/Qpeo/commit/cb5e745b8750e59ff13f6bb29fb710c3ca5b4800).
- [Browser regression job — passed](https://github.com/Imlevion/Qpeo/actions/runs/52961056777/job/163973727413) at 320×640, 360×720, 420×900, 800×1200 and 1200×800. Checks actual hit targets, matching replay/audio dimensions and spacing, prepared Resume, safe suspend-and-open-folder, active session guidance, return navigation, sound persistence and long-press management.
- Android adapter fixture verifies staged draft restoration and preserves the task entered before suspension. Local workflow continuity, provider connection, artifact exchange and visual feedback tests also passed.
- [Full exact-source integration gate — 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52961056777). [Packaging — passed](https://github.com/Imlevion/Qpeo/actions/runs/52961597645) only after that gate. APK versionCode 29003, same release certificate, v2/v3 signatures and ZIP integrity verified.
- Signed main APK: Qpeo-0.29.0-rc4-release.apk (30,512,769 bytes), SHA-256 `96c5bfcdce5da54b890e51e169f01e130959f01ca4d83dfa6b2afe34b8d99e83`. Runtime extension 0.29.0-rc1 unchanged.

## 0.29.0-rc5 cross-panel spacing and app handoff

- Exact tested source: [530f0aa78c68](https://github.com/Imlevion/Qpeo/commit/530f0aa78c687120f515708b70db9d3c30554903). [Full integration gate — 7/7 passed](https://github.com/Imlevion/Qpeo/actions/runs/52965446255).
- [Rendered browser acceptance](https://github.com/Imlevion/Qpeo/actions/runs/52965446255/job/163988292418) passed 320×640, 360×720, 420×900, 800×1200 and 1200×800. The audit now compares visible interactive leaves across section boundaries, including the reported diagnostic/provider spacing, connecting, stopping, prepared, active, review, complete, folder picker, settings, approval, and dialogs. Tests exercise clipboard-only, app-only, app handoff, and explicit web route selection; they do not launch real third-party Android apps.
- Android compile gate and Java provider-destination policy passed; native preview controls have explicit spacing. [Packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52965995884) after the complete gate. APK versionCode 29004, existing release certificate, v2/v3 signatures, ZIP integrity verified.
- Signed main APK: Qpeo-0.29.0-rc5-release.apk (30,512,769 bytes), SHA-256 `1dd5780aff85f6ab47a36c0c28276ec4c9f6a99542beb9d9cc812f900e9d049b`. Runtime extension 0.29.0-rc1 unchanged.

## 0.29.0-rc6 workflow verification

- Android adapter fixture: comparable full-capability tool list 8,656 to 3,943 serialized bytes; quickstart prefix 78–79 UTF-8 bytes, excluding task text. This is not a model-token measurement.
- Live viewport contract: existing authorized frame reused, metadata-only and unchanged-frame replies, paged logs and staged script references; consent gates preserved.
- Loopback hub forwards four bounded JPEG blocks beyond the old 64 KiB relay limit.
- Pending preview and runtime consent return owner-action status and a native notification request; actual notification display depends on Android permission/settings.
- [Integration tests passed 7/7](https://github.com/Imlevion/Qpeo/actions/runs/52973080428), including Chrome at five screen sizes and Android compilation. [Packaging passed](https://github.com/Imlevion/Qpeo/actions/runs/52975100645) on the same commit.
- Qpeo-0.29.0-rc6-release.apk (30,520,961 bytes), SHA-256 `64cedb4c0428e1acc3903d67b1d4f5bb086456ff4b3819884bfee1e2c5204422`. Verified ZIP integrity, v2 and v3 signatures, and certificate continuity with RC5.

## 0.29.0-rc7

- [Seven integration jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/53066901958) before [packaging](https://github.com/Imlevion/Qpeo/actions/runs/53067382161) on [the same source](https://github.com/Imlevion/Qpeo/commit/b5212a0be6f1e947770db6317b59159c3e5b4a74).
- Chrome checked the panel at five sizes. The Android compile job covers the native preview and token dialog. Chrome does not render those Android controls.
- Adapter checks verify draft prompt generation without granting folder access. A separate loopback regression used a real Companion process and simulated Android credential storage to check rejection of stale pairing, reconnection and simultaneous local engine authorization.
- Qpeo-0.29.0-rc7-release.apk (30,525,057 bytes), SHA-256 `72e1bb09df1ae7efc956f187a417b231aef7fcdf3351d07cead5e614d10ae331`. Verified ZIP integrity and v2/v3 signatures with the RC6 certificate. Runtime extension unchanged.

## 0.29.0-rc8

- [Seven integration jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/53069511633) before [packaging](https://github.com/Imlevion/Qpeo/actions/runs/53070048164) on [the same source](https://github.com/Imlevion/Qpeo/commit/6234605b397c49ec7033820f5b6d3481de8bfb11).
- Chrome checked a single local execution control, combined Linux consent, Settings bounds and outer list overflow at 320×640, 360×720, 420×900, 800×1200 and 1200×800.
- The Companion test runs concurrent Linux commands, rejects a reserved output name and simulated low-memory admission, cancels by ID and starts a second command alongside Blender. A separate Linux loopback test ran Blender Cycles at 512×512 with 32 samples. Python returned 42 while the render job was pending, then the staged PNG signature was verified. A simulated mixed-worker test checked two Linux jobs and one Python job, native journal recovery entries and per-job preview selection.
- Qpeo-0.29.0-rc8-release.apk (30,529,153 bytes), SHA-256 `01988c11379b3acc9f4b8b7ba9f9c24634d92fbdb8442ce28370680b5472c534`. Verified ZIP integrity and v2/v3 signatures with the RC7 certificate. Runtime extension unchanged.

## 0.29.0-rc9

- [Seven integration jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/53076242035) before [packaging](https://github.com/Imlevion/Qpeo/actions/runs/53076685889) on [the same source](https://github.com/Imlevion/Qpeo/commit/c9701358982d845002b1e0dc808a33c9d4455079).
- A native exit-7 job emitted 120,020 characters. Tests retrieved the failure in the default tail and reconstructed the original text from local slices on Linux, ARM64 PRoot and the bundled rootfs path. The JavaScript test joined worker chunks including a Unicode character at the split point.
- [Mobile payload benchmark](mobile-efficiency.md) covers the compact catalog, log response, read response and short batch. A separate authenticated MCP HTTP run saved a Linux playbook, checked a selected Python file, compiled it, executed it, and verified the owner-action response after Linux permission was revoked.
- Adapter tests cover an internal directory restore, purge, simulated SAF recovery into Projects and existing apply/rollback conflict checks. The Android compilation job covers SafFolder and LocalRuntimeHost. Browser checks cover five sizes.
- Both signed APKs passed ZIP and APK v2/v3 signature checks. Their certificate SHA-256 matches the previous main app and Runtime extension. The packaged worker and companion matched the tested source byte for byte.
- Qpeo-0.29.0-rc9-release.apk (30,549,633 bytes), SHA-256 `b0991861d362ad6a22273d5955ce5bfe24221557a03d7c179d24d5fa0b3f633a`.
- Qpeo-Runtime-0.29.0-rc9-release.apk (2,586,904 bytes), SHA-256 `98fd9fb46bc9aa663a3cfa9e2481d96d2b4dd5ba424aac31609f1f037e1e6c28`.

## 0.29.0-rc10

- [All seven integration jobs passed](https://github.com/Imlevion/Qpeo/actions/runs/53081146643) before [both APKs were assembled](https://github.com/Imlevion/Qpeo/actions/runs/53081552074) from [the tested source](https://github.com/Imlevion/Qpeo/commit/2e88a487d522c90248f91efe4abbd4e7207a8e25).
- Chrome tested Settings at 320×640, 360×720, 420×900, 800×1200 and 1200×800, including collapsed manual options and the saved Linux shortcut.
- Both APKs passed archive integrity and v2/v3 signature checks with the RC9 certificate. The in-place upgrade and Linux reconnection still need physical device verification.
- Qpeo-0.29.0-rc10-release.apk (30,549,633 bytes), SHA-256 `1c994e699872c8a286dc66e2dabcfad6ffac25f703bc5bc1a8a39ae57b16e3ae`.
- Qpeo-Runtime-0.29.0-rc10-release.apk (2,591,000 bytes), SHA-256 `3a0206bcfe6c3aaef271d6602e93d0eb8c78abd8427e7d7be8a0dc5f03e12258`.

## 0.29.0-rc11

- [Native viewport and Android WebView on API 30 and 35](https://github.com/Imlevion/Qpeo/actions/runs/53102976734) passed on 0318787 before the version and documentation changes.
- [All seven integration jobs](https://github.com/Imlevion/Qpeo/actions/runs/53104421765) passed on [RC11 source](https://github.com/Imlevion/Qpeo/commit/13ca6f60598b0b9ad38710615218451381289eb3) before [packaging both APKs](https://github.com/Imlevion/Qpeo/actions/runs/53104832635).
- Both packages passed ZIP integrity and v2/v3 verification. The signing certificate matches both RC10 APKs. Physical phone upgrades and live provider reconnection still need device confirmation.
- Qpeo-0.29.0-rc11-release.apk (30,557,825 bytes), SHA-256 `faad793b83731a73d46879a3f7747681e18c3df8fe42a8fcc8776d5154f996db`.
- Qpeo-Runtime-0.29.0-rc11-release.apk (2,591,000 bytes), SHA-256 `2a4fd5844e177711b4892458bc6ed714ff4bfe95f08c594fdd471605a3a8ae4f`.

## 0.29.0-rc12

- [Source used for both packages](https://github.com/Imlevion/Qpeo/commit/9997973da11edcf2e9ff0ead72800ccb4dd864d4). [All eight native integration jobs, gate and assembly](https://github.com/Imlevion/Qpeo/actions/runs/53133527354) and [three viewport jobs including Android API 30 and 35](https://github.com/Imlevion/Qpeo/actions/runs/53133527380) passed.
- The ARM64 PRoot test rendered Blender 3.4.1 with external CPU OIDN and tested the stereo mix. Verified the packaged ARM64 libraries, helper sources, all eight sample hashes and unchanged Debian image digest.
- Both packages passed ZIP integrity and Android v2/v3 signature checks with the RC11 certificate. Test upgrades, OEM background limits and live provider reconnection on physical hardware.
- Qpeo-0.29.0-rc12-release.apk (30,574,209 bytes), versionCode 29011, SHA-256 `a508ed9ce865da20e00269f9f85db7cd9ee45d1f3695e04a1b392221a4918442`.
- Qpeo-Runtime-0.29.0-rc12-release.apk (49,803,536 bytes), versionCode 7, SHA-256 `fd2eb09833efc5a350f78d8c3289cc085a5f70242fc258cc71cfca840ba671d8`.

## 0.29.0-rc13

- [Exact build source](https://github.com/Imlevion/Qpeo/commit/adeecbeef52901e9c6467247d51ec10e543e45bf) passed [eight native jobs, gate and package build](https://github.com/Imlevion/Qpeo/actions/runs/53168389968) and [three viewport jobs](https://github.com/Imlevion/Qpeo/actions/runs/53168389893) including Android API 30 and 35.
- Verified ZIP integrity, the RC12 signing certificate, Android v2/v3 signatures and increased version codes. Compared packaged PRoot and VirGL binaries byte for byte with tested binaries. Checked companion source, ARM64 OIDN, eight CC0 sample hashes and the unchanged Debian image digest.
- The Linux guest test used optional PulseAudio packages and observed non-silent PCM for paplay, FFmpeg PulseAudio and ALSA. External speaker latency, upgrades, storage providers, mobile network changes and OEM background behavior still need physical phone tests. See [setup and output limits](rc12-followup.md).
- Qpeo-0.29.0-rc13-release.apk (30,586,497 bytes), versionCode 29012, SHA-256 `4ba73d485dcb0a9e3f0b2cc4a4d5078713656fc7b583e6fa0da7d3320111184b`.
- Qpeo-Runtime-0.29.0-rc13-release.apk (49,807,705 bytes), versionCode 8, SHA-256 `01307344023ade6073258a5d87ce74d43af2a9b44431e87dc08007b0bb43163f`.

## 0.29.0-rc14

- [Build source](https://github.com/Imlevion/Qpeo/commit/bbd1502113b0f4e55152ab9d380835790d15d566) passed [native integration, verified packaging and both APK builds](https://github.com/Imlevion/Qpeo/actions/runs/53240080616). The [viewport suite](https://github.com/Imlevion/Qpeo/actions/runs/53238093626) passed before packaging-only adjustments.
- ARM64 PRoot tests included Blender 3.4.1 glTF mesh import, previous-job asset reuse, MCP previews and VirGL. The GLB fixture was generated for testing. OEM background behavior and upgrades require physical device checks.
- Verified the signed Runtime archive against the OIDN installation manifest and upstream source SHA-256. PRoot and VirGL binaries match the native test artifacts. Both APKs pass ZIP integrity and Android v2/v3 signature checks with the RC13 certificate.
- Qpeo-0.29.0-rc14-release.apk (30590593 bytes), versionCode 29013, SHA-256 a4293f0fdc7ef5dc72ba5ad85b666177ab601cdb854d26460e40eda5a9e4e329.
- Qpeo-Runtime-0.29.0-rc14-release.apk (145779249 bytes), versionCode 9, SHA-256 66525c68bdc3e3cf4b2c96967a6b64bec522bb5ab2daec8bb50b8ea6576d63ba.
