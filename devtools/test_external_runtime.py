"""Exercise Android project -> runtime calls -> typed MCP image through the real dispatcher."""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time
import urllib.request

try:
    from PIL import Image
except ImportError:
    print("External runtime test skipped: optional Pillow missing")
    sys.exit(0)

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_external import ExternalRuntime,canonical
from qpeo_hub import Backend,IdleProject
spec=importlib.util.spec_from_file_location("qpeo",ROOT/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);original=root/"local";original.mkdir()
    (original/"main.py").write_text("print('hello')\n")
    engine=q.Engine(original,root/"state",False)
    stage=root/"stage-base";stage.mkdir()
    project=q.RemoteProject(engine,["main.py"],stage,True)
    project.workspace_id="fixture";project.preview_capable=True
    remote=root/"remote";remote.mkdir();(remote/"renders").mkdir();(remote/"project").mkdir()
    calls=[]
    def request(body):
        calls.append(body)
        assert len(body["workspace"])==32
        if body["op"]=="capabilities":return {"protocol":"qpeo-runtime-v1","operations":["sync","start","poll","cancel","preview"]}
        if body["op"]=="sync":
            assert hashlib.sha256(canonical(body["files"])).hexdigest()==body["snapshot_sha256"]
            assert [f["path"] for f in body["files"]]==["main.py"]
            (remote/"project/main.py").write_bytes(base64.b64decode(body["files"][0]["data"]))
            return {"files":1,"snapshot_sha256":body["snapshot_sha256"]}
        if body["op"]=="start":
            assert "$QPEO_RENDER_DIR" in body["script"] and "cd /work/project" in body["script"]
            script=body["script"].replace("/work/project",str(remote/"project")).replace("/work/renders",str(remote/"renders"))
            proc=subprocess.run(["bash","-c",script],capture_output=True,text=True,timeout=10)
            request.last={"exit_code":proc.returncode,"output":proc.stdout+proc.stderr}
            return {"pending":True,"ticket":{"name":"sb-fake","cmdId":"1234567890abcdef"}}
        if body["op"]=="poll":return request.last
        if body["op"]=="preview":return q.render_frame(remote,body["path"])
        if body["op"]=="cancel":return {"error":"cancelled"}
        raise AssertionError(body)
    project.runtime_bridge=ExternalRuntime(project,request,lambda:True,q.remote_secret_guard)
    backend=Backend(q,project)
    try:
        headers={"Authorization":"Bearer "+backend.token,"Content-Type":"application/json","Accept":"application/json"}
        def rpc(method,params):
            req=urllib.request.Request("http://127.0.0.1:"+str(backend.http.server_port)+"/mcp",
                data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers=headers)
            with urllib.request.urlopen(req,timeout=10) as response:
                if response.headers.get("Mcp-Session-Id"):headers["Mcp-Session-Id"]=response.headers["Mcp-Session-Id"]
                return json.load(response)
        assert "result" in rpc("initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}})
        headers["MCP-Protocol-Version"]="2025-06-18"
        tools=rpc("tools/list",{})["result"]["tools"]
        assert "runtime_run" in tools[0]["inputSchema"]["properties"]["ops"]["items"]["properties"]["tool"]["enum"]
        def call(name,**args):
            return rpc("tools/call",{"name":"qpeo","arguments":{"ops":[{"tool":name,"args":args}]}})["result"]
        def meta(result):return json.loads(result["content"][0]["text"])
        assert call("runtime_run",script="echo hello")["isError"] and not calls
        project.runtime_bridge.enable(True)
        def await_job(result):
            jid=meta(result)["job"]
            end=time.monotonic()+5
            while time.monotonic()<end:
                r=call("runtime_poll",job=jid)
                if meta(r)["status"]!="pending":return r
                time.sleep(.1)
            raise AssertionError("runtime job did not complete")
        render_script = """python -c 'from PIL import Image; import os; Image.new("RGB",(640,480),(19,100,200)).save(os.path.join(os.environ["QPEO_RENDER_DIR"],"frame.png"))'"""
        if os.environ.get("QPEO_TEST_BLENDER")=="1":
            render_script = """cat > /tmp/qpeo-test-bpy.py <<'PYRENDER'
import bpy, os
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1)
bpy.ops.object.camera_add(location=(3,-5,3))
cam=bpy.context.object
cam.rotation_euler=(-cam.location).to_track_quat('-Z','Y').to_euler()
scene=bpy.context.scene;scene.camera=cam;scene.render.engine='BLENDER_WORKBENCH'
scene.render.resolution_x=640;scene.render.resolution_y=480;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.filepath=os.path.join(os.environ['QPEO_RENDER_DIR'],'frame.png')
bpy.ops.render.render(write_still=True)
PYRENDER
blender -b -t 2 --python /tmp/qpeo-test-bpy.py"""
        finished=await_job(call("runtime_run",script=render_script,seconds=60))
        assert not finished["isError"] and meta(finished)["exit_code"]==0
        assert (remote/"project/main.py").read_text()=="print('hello')\n"
        assert [c["op"] for c in calls]==["capabilities","sync","start","poll"]
        visual=await_job(call("runtime_preview",path="renders/frame.png"))
        assert not visual["isError"] and visual["content"][1]["type"]=="image"
        assert meta(visual)["width"]==640 and not meta(visual)["stale"]
        assert call("runtime_preview",path="../secret.png")["isError"]
        assert not await_job(call("runtime_run",script=render_script,seconds=60))["isError"]
        assert [c["op"] for c in calls].count("sync")==1
        read=project.run({"ops":[{"tool":"read","args":{"path":"main.py"}}]})
        sha=read["results"][0]["result"]["sha256"]
        project.run({"ops":[{"tool":"edit","args":{"path":"main.py","sha256":sha,"changes":[{"old":"hello","new":"changed"}]}}]})
        assert meta(await_job(call("runtime_preview",path="renders/frame.png")))["stale"]
        assert not await_job(call("runtime_run",script="echo third",seconds=60))["isError"]
        assert (remote/"project/main.py").read_text()=="print('changed')\n"
        assert (original/"main.py").read_text()=="print('hello')\n"
        project.runtime_bridge.close()
        assert call("runtime_run",script="echo disabled")["isError"]
    finally:backend.close()
print("Android external runtime: PASS (MCP HTTP, consent, async job, source sync, actual image, stale revision, local source unchanged)")
