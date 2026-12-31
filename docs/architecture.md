# Architecture and design

Qpeo separates three things that are often conflated: model reasoning (the provider), authorized project access (the gateway), and execution/rendering (runtime adapters).

## Project lifecycle

A user-selected Android Storage Access Framework tree or private project becomes one scoped workspace. The hub issues provider-specific access to that workspace; a connector cannot browse arbitrary phone storage. The workspace stores selected text, revision hashes, exact staged edits, and an artifact vault. Source review and approved saves write only the selected changes back to the original folder; binary artifacts are created separately, never silently overwritten. Switching providers can retain the live staged workspace but does not transfer prior chat history. Process-death recovery and direct project switching are not yet complete.

## Adapter lifecycle

1. Discover capabilities and package availability; never infer a working engine from its name alone.
2. Snapshot selected source and explicit eligible input assets. Native transport uses authenticated 48 KiB chunks and SHA-256.
3. Execute a bounded job or open an on-demand display.
4. Poll job state and consume real visual frames, logs, or structured JSON where applicable.
5. Verify declared outputs and stage them in the common artifact vault.
6. Owner reviews/saves outputs and source changes; cancellation/close stops relevant runtime resources.

WASM and JavaScript jobs use fresh restricted worker environments; packages can be cached. Managed Linux has a distinct runtime UID and persistent package directory/rootfs. The job working directory is *not* a separate security sandbox. The runtime app cannot directly read the main Qpeo application's private provider credential store. It has its own filesystem and network permissions and must be explicitly trusted.

## Managed Linux and graphics

The Android runtime extension packages an ARM64 Bionic PRoot executable and loader, imports a hash-pinned Debian Bookworm filesystem, and starts a companion on authenticated loopback. Linux processes can use compatible APT libraries and tools without a third-party terminal application. No Android root privileges are granted; guest root is a translated identity.

A visual task can launch a private project X11 display. FFmpeg captures at a bounded 5 fps; the companion maintains the latest image/sequence and input support. Observations return actual pixels plus optional state, not a generated description. VirGL is requested on demand using the private vtest socket and selects the bridge only after an actual running GL context reports a VirGL renderer; otherwise software rendering continues with a fallback reason. The CI host uses software EGL, so bridge verification does not establish real GPU acceleration.

Qpeo 0.29.0-rc1 adds a user-side Picture-in-Picture view of the same runtime frame stream, independent from provider display. Native user peeks do not consume model observations. The local viewer handles waiting/closed states and lifecycle generation guards without stealing model input. Task-aware engine readiness is available to the AI; actual execution remains explicit and owner-authorized. Android controls PiP placement and size. No whole-phone screenshot capture is required.

## Tool contract overview

Through the existing Qpeo tool, the AI can discover the workspace and tools, read/edit source, and invoke supported runtime operations. Tool availability is gated by owner authorization.

| Operation | Purpose |
|---|---|
| `runtime_capabilities` | Discover exact execution and renderer capabilities |
| `runtime_packages` | Query Pyodide registry or native installed package metadata |
| `runtime_run` / `runtime_poll` / `runtime_cancel` | Execute and manage a job |
| `runtime_preview` | Retrieve a real render produced by a job |
| `viewport_assets` | Discover eligible local binary inputs |
| `viewport_open` / `viewport_observe` | Launch and inspect a private display |
| `viewport_watch` | Request ordered temporal image/state samples |
| `viewport_input` | Scoped input to the project display |
| `viewport_export` / `viewport_export_poll` | Stage declared generated artifacts |
| `viewport_close` | Release the display |
| `runtime_artifacts` | Inspect staged output metadata |

Actual catalog and schema are supplied by the current connector session; the AI must check them rather than infer permissions. Provider support for images and multiple image content blocks varies.

## Boundaries and limits

- One active workspace/provider connection at a time; completed or empty reviews allow switching, and unfinished drafts can be suspended and restored.
- Selected source and input snapshots are bounded. Existing source snapshots are limited to approximately 4 MiB; individual eligible binary inputs up to 16 MiB and 64 MiB total; declared WASM/WebView generated output up to 8 MiB per file and 16 MiB per run/export. Native adapters use bounded 48 KiB chunks for up to 128 MiB per asset/output and 256 MiB per transfer, with disk checks and checksum verification. These are implementation limits to improve, not performance goals.
- Native package availability is ABI/OS/driver dependent; no guarantee of all desktop libraries. The optional external runner is never an automatic fallback.
- User data, model inference and control traffic are separate from local compute. The relay requires internet and depends on its own availability.
- Security design: explicit project scoping, authenticated pairing, bounded operations, checksum verification, user-approved saves. Native code is trusted in a separate UID, not safe to run from an untrusted source.

For more implementation detail see [managed Linux](managed-linux-runtime.md), [companion protocol](native-companion.md), [runtime and artifacts](runtime-platform.md), and [visual development](game-development-runtime.md).
