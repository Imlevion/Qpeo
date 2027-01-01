"""Run after loading a blend or staged scene in a disposable Blender process."""
import os
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

def capture(scene, path, size=256):
    # The registry of dynamic engine IDs varies across Blender versions.
    for engine in ("BLENDER_WORKBENCH_NEXT","BLENDER_WORKBENCH"):
        try:
            scene.render.engine=engine
            break
        except TypeError:continue
    else:raise RuntimeError("Workbench unavailable in this Blender build")
    deps=bpy.context.evaluated_depsgraph_get()
    points=[inst.matrix_world @ Vector(pt) for inst in deps.object_instances
            if inst.object.type in {"MESH","CURVE","SURFACE","FONT","META"} and not inst.object.hide_render
            for pt in inst.object.bound_box]
    if not points:raise ValueError("No visible geometry for draft angles")
    center=Vector([(min(axis)+max(axis))/2 for axis in zip(*points)])
    radius=max(.01,max((v-center).length for v in points))
    camera=bpy.data.objects.new("Draft camera",bpy.data.cameras.new("Draft lens"))
    scene.collection.objects.link(camera)
    camera.data.type="ORTHO"
    camera.data.ortho_scale=2.2*radius
    camera.data.clip_start=radius*.001
    camera.data.clip_end=radius*10
    scene.camera=camera
    scene.use_nodes=False
    scene.render.use_sequencer=False
    scene.render.resolution_x=scene.render.resolution_y=size
    scene.render.resolution_percentage=100
    scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1
    scene.render.use_border=False
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.display.shading.light="STUDIO"
    scene.display.shading.color_type="SINGLE"
    scene.display.shading.show_cavity=True
    scene.display.render_aa="FXAA"
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    strip=np.empty((size,3*size,4),dtype=np.float32)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        for i,angle in enumerate(((0,-1,0),(1,0,0),(1,-1,.52))):
            offset=Vector(angle).normalized()*radius*4
            camera.location=center+offset
            camera.rotation_euler=(-offset).to_track_quat("-Z","Y").to_euler()
            scene.render.filepath=str(Path(tmp)/f"{i}.png")
            bpy.ops.render.render(write_still=True)
            img=bpy.data.images.load(scene.render.filepath,check_existing=False)
            try:strip[:,i*size:(i+1)*size]=np.array(img.pixels[:],dtype=np.float32).reshape(size,size,4)
            finally:bpy.data.images.remove(img)
    sheet=bpy.data.images.new("Front | Right | Three-quarter",width=size*3,height=size,float_buffer=True)
    sheet.pixels.foreach_set(strip.ravel())
    sheet.file_format="PNG"
    sheet.filepath_raw=str(path.resolve())
    sheet.save()
    print("Qpeo draft angles PASS",scene.render.engine,path)

if __name__=="__main__":
    capture(bpy.context.scene,Path(os.environ["QPEO_RENDER_DIR"])/"frame.png")
