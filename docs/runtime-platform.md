# Qpeo universal local execution platform (0.27.0 baseline and 0.28.0 candidate)

Qpeo is an Android workspace for AI-assisted creation, analysis and development. Games are one workflow, not the platform's scope. It keeps execution on the device by default, lets providers discover actual runtime support through one MCP connector, opens a visual session only when the task requires it, and never implicitly redirects work to cloud compute.

## Runtime and adapter contract

The provider uses one Qpeo MCP tool. Internal adapters implement execution, optional package discovery, resource lifecycle, optional visual observation and input, and artifact interchange. They can have different engines/ABIs; they do not each need an MCP server.

| Profile | Engine | Verified capability |
|---|---|---|
| python-wasm | Pyodide 0.27.7 | Python, compatible lockfile packages, local input/output files |
| javascript-worker | JS in WebView Worker | JS execution, byte inputs and outputs |
| webview | Android compositor + bundled Three.js | On-demand interactive browser/3D viewport; DOM, console, optional scene telemetry; explicit artifact export |
| optional external | User-configured runner | Separate opt-in, never automatic local fallback |
| managed native/compatibility | Separate Android runtime UID, ARM64 Debian/PRoot | Actual guest package, Blender/Godot and GL transport CI; owner-reported real-device Blender output (see [verification](verification.md)) |

The local profiles, including native Linux, use a common artifact exchange. The unreleased workflow source supports simultaneous local engines. Future adapters should use identical concepts (requested inputs, output manifest, immutable hash, local staging and explicit owner approval), but no unsupported desktop package is represented as working. The system does not turn any Linux/desktop wheel into Android code by declaration.

## Discovery

- `runtime_capabilities {}` returns the actual adapter capabilities and limits.
- `runtime_packages {query?,offset?}` reads the pinned Pyodide lockfile in the APK, including name, version, dependencies and whether a download archive is present in the cache. A cache presence flag is not a promise of integrity; hashes are verified on package load. Initial package download uses internet, execution uses the phone.
- `viewport_assets {}` lists eligible local input files and staged artifacts by path and byte size. No raw binary payload is returned.
- `runtime_artifacts {}` lists staged artifact metadata, origin, source revision, hash and saved status.

## Shared artifacts

For Python/JavaScript jobs, optional `assets` selects inputs from the project or the shared artifact vault. Files are copied to a confined ephemeral runtime snapshot, not fetched from the provider. Python sees these locally under `/work/project`; JS uses `readText(path)` or `readBytes(path)`.

Specify desired outputs before running: `runtime_run {engine,script,packages?,assets?,outputs?}`. Python writes declared relative names beneath `os.environ["QPEO_OUTPUT_DIR"]`; JavaScript calls `await writeArtifact(name,data)`. The worker reports success only when declared files are present; native transport transfers bounded 48 KiB chunks and computes SHA-256. Qpeo re-verifies files before copying to the shared private vault. A successful output appears as `artifacts/name`. Failed/cancelled runs do not publish partial or unsolicited outputs. Outputs can be used in another execution or viewport without saving to the original folder first.

For interactive WebView outputs from document, data, image or 3D projects:

```js
import { stageArtifact } from "./_qpeo/artifact.mjs";
await stageArtifact("report.csv", "item,value\nalpha,42\n");
// Blob, ArrayBuffer, Uint8Array and strings supported.
```

Use `viewport_export {outputs:["report.csv"]}` and `viewport_export_poll {job}` to transfer declared staged data. The viewport stays running. The model receives metadata rather than raw output bytes, and can reuse that path as an input.

The owner sees Generated outputs in the active project and review panels. They can create a new file under `artifacts/` in the selected folder or discard the staged copy. No overwrite, arbitrary destination, automatic source edit or remote save tool. SAF writes stream and verify bytes; local private-project writes use exclusive creation. Saved generated artifacts are separate from the existing source edit rollback, and remain saved if the source changes are later discarded. Finalizing source edits requires saving or discarding pending generated artifacts. Explicit discard removes unsaved outputs; suspend preserves them in a durable draft. The unreleased UI also supports batch save with per-file verification.

Limits: selected runtime text 4 MiB; WASM/WebView inputs up to 64 MiB total, 16 MiB per file; outputs up to 8 MiB each, 16 MiB per run/export. Unreleased native transfers use up to 128 MiB/file and 256 MiB/job, with a 512 MiB/32 artifact session budget, disk checks, full checksum verification and authenticated offset resume after a surviving native job is recovered. Supported output types include data/CSV/JSON, documents/PDF/Office archives, images, models, audio/video and archives; this only transports bytes, not a claim that every format can be generated by installed libraries. No arbitrary native executable output. Artifact formats are ordinary user-created files, not executed by the host. No raw artifact bytes transmitted via MCP. User-approved render previews and script outputs may contain selected project information, as before.

## Use-case examples

- Analysis: Python reads a local CSV, computes results, writes a CSV and chart PNG. WebView uses both as dashboard inputs.
- Documents: Python generates a PDF with a compatible package; Qpeo saves the verified file after approval.
- Creation: an image processing or geometry library creates a model/texture; viewport loads it, inspect and refine, then exports a version.
- Web/UI: run a local page, observe its live state, test input, and export a generated report.
- Games: create/import geometry, preview behavior and assets, export selected outputs. See the [game workflow](game-development-runtime.md) as one example.

## Testing and future runtime layers

Offline tests cover manifests, checksums, no overwrite, permissions, cross-adapter input and metadata. Android instrumentation uses identical production worker/viewport Java classes to test actual local execution, input asset requests, multi-chunk output transport, Pyodide execution, registry lookup, real viewport pixels, and viewport export. Separate ARM64 physical-device and actual provider tests are still required.

Native Android library packaging and desktop compatibility deserve independent adapters, not insecure arbitrary loading into Qpeo's private app process. For each new capability, verify ABI, dependencies, GPU, memory, file access and actual workload before registration. Local libraries may require downloading verified packages; no execution quota from a compute service. The first managed native adapter is now available in the 0.28.0 candidate; see [managed Linux](managed-linux-runtime.md) and [verification](verification.md) for current evidence and limits.
