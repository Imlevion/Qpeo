# Game development runtime architecture

This document describes one application of the [universal runtime platform](runtime-platform.md): creating games. Qpeo is a local-first Android development workspace. The AI provider uses one authenticated MCP connection to the selected project. The internal engine adapters do not need separate MCP servers. Cloud compute is not an automatic fallback.

## Capability-oriented layers

| Layer | Responsibility | Current implementation |
|---|---|---|
| Workspace | Staged source, scoped assets, revision IDs, review/save | Text source including GLSL and Godot project files; local-only game asset inventory and selected binary snapshot |
| Runtime | Execute task-relevant code, package resolution, resource budgets | JavaScript and Pyodide WebAssembly worker; pinned packages, on-device cache |
| Engine adapters | Instantiate engine, update code/assets, start/stop a session, report capabilities | WebView + bundled Three.js r178; no native Godot or Blender adapter yet |
| Visual session | Persistent renderer when needed, capture and input, structured state, logs | Experimental app-owned Android virtual display; no access to other apps or device screen |
| Verification | Observe real frames, advance interactive simulation, validate revisions, collect performance data | Frame sequence, age, actual JPEG, DOM state, optional scene telemetry, console, scoped touch/keys; test harness |
| Portability | Find compatible implementations, native Android ports, ABI/GPU translation and isolated Linux runtimes | Future, capability-by-capability; not a generic desktop compatibility promise |

## Visual work loop

1. For a nonvisual task, don't start a viewport.
2. For a visual task, decide an adapter based on the task and device capabilities. Use `viewport_status` and `viewport_assets` to discover what's available. The owner must opt in to local execution and scoped interactive preview.
3. Call `viewport_open` with the selected HTML entry and optional local asset paths. The virtual display stays running independently of the AI app. It runs only Qpeo's selected project. No system-level input or screen capture permission.
4. Call `viewport_observe` for the latest composited image, frame sequence and age, DOM positions, optional actual project state and recent console output. Read repeated observations while animation/gameplay changes. The provider's MCP image capability is still required; this is a pull interface, not a native video stream into the model.
5. Use `viewport_input` to tap, swipe, or hold a supported key in the project viewport only. Observe actual results; don't claim success from the input receipt alone.
6. Edit staged source; reopen the new revision and repeat. A source change invalidates the prior viewport. No hot-reload state preservation yet.
7. Close when finished, or the viewport expires after three minutes without a request. Switching providers/ending the workspace revokes access.

## Built-in 3D engine profile

The APK contains real Three.js r178 and its official addons (including GLTFLoader, OrbitControls, SkeletonUtils and GLTFExporter). No external CDN or model inference is involved when importing them in the viewport. Root HTML can use:

```html
<script type="importmap">
{"imports":{"three":"./_qpeo/three/build/three.module.js","three/addons/":"./_qpeo/three/examples/jsm/"}}
</script>
<script type="module">
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { inspectScene } from "./_qpeo/scene-state.mjs";
// Construct scene, camera and renderer in project code.
// Periodically assign window.qpeoVisualState = inspectScene(scene, camera, renderer, { ...gameMetrics });
</script>
```

Use relative paths from the actual HTML entry, not absolute root paths. Reserve the `_qpeo/` resource namespace. Choose assets with `viewport_assets` then `viewport_open {assets:[...]}`. Selected GLB, texture, font, audio and other allowed binary assets are copied to a private ephemeral cache (16 MiB per file, 64 MiB total). Only their names/size and the viewport results go through MCP, not direct binary reads. Game code can expose its own bounded structured telemetry; this is explicit instrumentation, not automatic knowledge of arbitrary custom scene internals. Rendering actual models, skinning, animation, shadowing and shaders still depends on device GPU/WebView compatibility and project code. GLTFExporter can create a model in the browser; 0.27.0 supports staging its declared output through the shared artifact exchange and local approval.

## Native engine development path

Prioritize game tasks, not a catalogue of arbitrary Linux packages:
- 3D asset modeling, mesh processing, UVs, materials, rigging and animation. Use portable formats (glTF/GLB etc.) and native/portable libraries according to capability.
- Native game engine profile. Evaluate Godot's Android AAR embedding path, with process/UID isolation for AI-generated code, selected project files, a renderer surface, scene-tree inspection, animation/physics state, input, debugging and artifact transfer. A separate narrowly scoped engine process/plugin may be required. No provider-specific MCP required.
- Desktop compatibility profile only for libraries where upstream source, dependencies, CPU ABI, Android bionic/glibc compatibility, OpenGL/Vulkan backend and device resources permit it. bpy is an example requiring more work than installing a Python wheel. Investigate native ports or a user-controlled isolated Linux execution environment instead of silently redirecting to cloud. Never mark a library "supported" until it passes an actual workload on Android.
- Package manager: pinned provenance, verified hashes, on-device cache, platform/feature manifest, dependency resolution, and truthful failure messages. Avoid arbitrary executable installation in Qpeo's privileged app process.

## Test gates

Protocol/fixture tests verify consent, source/asset isolation, input validation, revision invalidation and typed image responses. Pinned Three.js imports, geometry and loaders are tested in Node. A separate Android instrumentation harness exercises the identical production viewport class on an x86_64 emulator, actual composited pixels, touch interaction, texture loading, bundled Three.js and scene telemetry. Physical ARM64 hardware/GPU, live provider image rendering, lengthy gameplay, Android native engine adapters, and actual exported model fidelity remain distinct test gates. Do not represent compilation or host tests as proof of device capabilities.
