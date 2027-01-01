# Local effects library

Development branch only. Installations of the published RC11 pair do not contain these tools. The Runtime host stages the modules under /opt/qpeo on startup. They work offline once Blender, FFmpeg and the runtime are installed. They do not require a separate project, a web renderer or a paid service.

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
