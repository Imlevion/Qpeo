from pathlib import Path
import bpy, sys
sys.path.insert(0,"/opt/qpeo")
import qpeo_denoise
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=2
s.render.resolution_percentage=100
s.render.resolution_x=160
s.render.resolution_y=128
before=(s.render.filepath,s.render.image_settings.file_format,s.cycles.use_denoising)
out=Path('/tmp/oidn.png')
method=qpeo_denoise.render(out)
assert before==(s.render.filepath,s.render.image_settings.file_format,s.cycles.use_denoising)
assert out.read_bytes().startswith(b'\x89PNG') and out.stat().st_size>500
print("PRoot Cycles noise removal PASS",method,out.stat().st_size)
