import bpy, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.getenv("QPEO_TOOLS") or str(Path(__file__).resolve().parents[1]/"runtime/tools"))
import qpeo_vfx as fx

original = bpy.context.scene
before = list(original.objects)
scene = fx.demo()
assert bpy.context.scene == original and list(original.objects) == before
bpy.context.window.scene = scene
scene.frame_set(1)
start = scene.objects["Rift"].evaluated_get(bpy.context.evaluated_depsgraph_get()).scale.x
scene.frame_set(68)
assert start < .01 and scene.objects["Rift"].evaluated_get(bpy.context.evaluated_depsgraph_get()).scale.x > .85
assert sum(o.type=="CURVE" for o in scene.objects)==6
scene.cycles.samples = int(os.getenv("TEST_SAMPLES",2))
scene.cycles.use_denoising = False
scene.render.resolution_percentage = int(os.getenv("TEST_SIZE",10))
with tempfile.TemporaryDirectory() as d:
    path = Path(d)/"groups.blend"
    fx.export(path)
    with bpy.data.libraries.load(str(path),assets_only=True) as (src,dst):
        assert len(src.node_groups)==2
    pic = Path(os.getenv("TEST_PNG",str(Path(d)/"frame.png")))
    scene.render.filepath = str(pic)
    assert next(n for n in scene.node_tree.nodes if n.type=="R_LAYERS").scene == scene
    if os.getenv("QPEO_EXPECT_OIDN"):
        import qpeo_denoise
        print("VFX denoise", qpeo_denoise.render(pic, scene))
    else:
        bpy.ops.render.render(scene=scene.name,write_still=True)
    assert pic.read_bytes().startswith(b"\x89PNG") and pic.stat().st_size>1000
    print("VFX PASS",bpy.app.version_string,pic.stat().st_size)
