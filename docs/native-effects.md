# Local effects library

Included in RC12. Installations of the published RC11 pair do not contain these tools. The Runtime host stages the modules under /opt/qpeo on startup. They work offline once Blender, FFmpeg and the runtime are installed. They do not require a separate project, a web renderer or a paid service.

## Check the installed build

Send one env_snapshot request with optional checks. Use refresh after manual changes to executables or drivers.

```json
{"refresh":true,"checks":["blender:cycles","blender:oidn","blender:oidn_cli","cmd:ffmpeg","filter:alimiter","filter:stereotools","filter:aecho","encoder:aac","py:numpy","deb:procps"]}
```

The snapshot distinguishes enabled, disabled and unknown features. It lists Blender build options and queries FFmpeg's own encoder and filter lists. Up to 32 checks are accepted. Module discovery does not import modules. A command on PATH does not guarantee a working GPU, every plugin or desktop feature. Test the specific operation before launching a long job. Keep arbitrary native commands available for additional tools.

## Example native job

Run this Bash script in an empty job directory. It writes a preview, two editable Blender shader assets and a frame-synced stereo WAV. Declare the three outputs for collection. The demo returns a separate scene. Select it explicitly for animation evaluation. The peak strike starts at frame 61, two seconds into the clip.

```bash
set -eu
export PYTHONPATH="$QPEO_TOOLS${PYTHONPATH:+:$PYTHONPATH}"
cat >example.py <<'PY'
import bpy, os, sys
sys.path.insert(0, os.environ["QPEO_TOOLS"])
import qpeo_vfx as fx
import qpeo_denoise
fx.export("effects.blend")
scene = fx.demo(impact=61, fps=30, seed=12)
bpy.context.window.scene = scene
scene.render.resolution_percentage = 25
scene.cycles.samples = 8
scene.frame_set(68)
print(qpeo_denoise.render("impact.png", scene))
PY
blender -b -t 2 --factory-startup --python-exit-code 1 -P example.py
python3 -c 'import qpeo_sfx as s; s.mix("effects.wav", s.rupture())'
```

Use qpeo_vfx.shader(stone=True) for golden seams or shader() for the rift. The Tint, Scale, Phase and Power inputs remain editable. Use material(group, tint, power), pillar(collection, material), rift(collection, material), arc(collection, material) and pulse(object) individually. The demo adds a moving camera, recoil, three animated lights, 82 shards and Fog Glow. Existing compositor trees are left alone. The generated blend file contains node groups only. To save the animated demo, save the active Blender project separately.

qpeo_denoise.render uses embedded Cycles OIDN first. Otherwise the native CPU program processes the linear HDR beauty image after compositing, with temporary float files and preserved alpha. It lacks integrated normal and albedo guides and can soften small details. It raises an error if neither route is present. Render stills one at a time and inspect fine detail and temporal stability before a long sequence.

The eight [CC0 recordings and effects](../runtime/tools/sfx/sources.json) include provenance and SHA-256 hashes. Use mix(output, cues, frames=150, fps=30) to overwrite a WAV. Each cue is a tuple of sample stem, one-based frame, gain in dB, playback rate, seconds trimmed from the source and stereo balance from -1 to 1. The default rupture preset uses layered transients, low impact, glass, pitch changes, short echoes and a limited tail. Use the individual OGG files for custom editing.

CI exercises a reduced Cycles frame, exports and reopens the asset library, checks animation evaluation and verifies WAV timing and levels. Full resolution and long thermal runs still require device testing.

## Native library compatibility after RC13 (development branch)

Preserve every library feature supported by the target build, including format handlers, developer files and command-line tools. Do not remove a working feature just to reduce package size. For new or upgraded dependencies, record the upstream version and target architecture, check installed features, verify the packaged files and exercise actual input and output. Document missing dependencies, driver requirements and untested capabilities. A successful package import alone does not establish desktop parity.

- The Debian Blender 3.4 launcher restores a missing NumPy alias before running the glTF importer. Standalone NumPy and the source GLB stay unchanged.
- Native project discovery includes additional interchange formats such as EXR, Alembic, VDB and glTF. For a multi-file asset, include the sidecar files with their relative paths. A file can be transferred even if the installed library cannot decode it.
- Native jobs can declare custom output suffixes and reuse them under artifacts/. Private files, unsafe paths and links remain excluded. Limits remain 128 MiB per native asset, 256 MiB per job for inputs, 128 input assets and eight outputs. WebView and WASM keep their own format support.
- The ARM64 OIDN CPU package includes both RT and RTLightmap. Packaging checks the full CMake installation against the staged files. The CPU package does not supply CUDA, HIP or SYCL devices. Blender's built-in denoising feature is checked separately.

RC14 preserves the pinned OIDN source archive under $QPEO_TOOLS/oidn/source/ for backends that cannot run on the target. This does not install GPU drivers. The packaging gate verifies every file in the OIDN payload against files.sha256. Native jobs can explicitly request custom formats and extensionless files inside assets/ or artifacts/ even beyond the initial inventory page. Normal project discovery outside those directories remains scoped.
