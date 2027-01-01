"""Native CPU denoising for a Blender still, retaining linear HDR and alpha."""
from pathlib import Path
import shutil
import subprocess
import tempfile

def render(path, scene=None, memory_mb=512, threads=2):
    """Write a still with the current Blender image settings. Never edit the saved scene."""
    import bpy
    if scene is None:scene=bpy.context.scene
    if scene.render.engine!="CYCLES":raise ValueError("Expected Cycles. Renderer unchanged.")
    if not 128<=memory_mb<=4096 or not 1<=threads<=64:raise ValueError("Invalid CPU budget")
    import _cycles
    target=Path(path).resolve()
    target.parent.mkdir(parents=True,exist_ok=True)
    r=scene.render
    cfg=r.image_settings
    original=(r.filepath,r.use_file_extension,cfg.file_format,cfg.color_mode,cfg.color_depth,scene.cycles.use_denoising)
    old=scene.cycles.denoiser if getattr(_cycles,"with_openimagedenoise",False) else None
    def restore():
        r.filepath,r.use_file_extension,cfg.file_format,cfg.color_mode,cfg.color_depth,scene.cycles.use_denoising=original
        if old:scene.cycles.denoiser=old
    try:
        r.use_file_extension=False
        if getattr(_cycles,"with_openimagedenoise",False):
            scene.cycles.denoiser="OPENIMAGEDENOISE"
            scene.cycles.use_denoising=True
            r.filepath=str(target)
            bpy.ops.render.render(scene=scene.name,write_still=True)
            return "cycles_oidn"
        binary=Path(__file__).resolve().parent/"oidn/bin/oidnDenoise"
        cli=str(binary) if binary.is_file() else shutil.which("oidnDenoise")
        if not cli:raise RuntimeError("Missing native OIDN. Check env_snapshot before rendering.")
        import numpy as np
        scene.cycles.use_denoising=False
        with tempfile.TemporaryDirectory(prefix="qpeo-denoise-") as d:
            raw=Path(d)/"frame.exr"
            cfg.file_format="OPEN_EXR";cfg.color_mode="RGBA";cfg.color_depth="32"
            r.filepath=str(raw)
            bpy.ops.render.render(scene=scene.name,write_still=True)
            restore()
            image=bpy.data.images.load(str(raw),check_existing=False)
            try:
                w,h=image.size
                pixels=np.empty(w*h*4,dtype=np.float32)
                image.pixels.foreach_get(pixels)
                rgb=pixels.reshape(h,w,4)[:,:,:3]
                noisy=Path(d)/"input.pfm";clean=Path(d)/"output.pfm"
                with noisy.open("wb") as f:
                    f.write(f"PF\n{w} {h}\n-1.0\n".encode())
                    rgb.astype("<f4",copy=False).tofile(f)
                subprocess.run([cli,"-d","cpu","--hdr",str(noisy),"-o",str(clean),
                    "--maxmem",str(memory_mb),"--threads",str(threads),"--affinity","0"],check=True)
                with clean.open("rb") as f:
                    if f.readline().strip()!=b"PF" or f.readline().split()!=[str(w).encode(),str(h).encode()] or float(f.readline())>=0:
                        raise RuntimeError("Unexpected OIDN format")
                    data=np.fromfile(f,dtype="<f4").reshape(h,w,3)
                    if not np.isfinite(data).all():raise RuntimeError("Non-finite denoised image")
                    rgb[:]=data
                image.pixels.foreach_set(pixels)
                image.update()
                image.save_render(str(target),scene=scene)
                return "oidn_cpu_cli"
            finally:bpy.data.images.remove(image)
    finally:restore()
