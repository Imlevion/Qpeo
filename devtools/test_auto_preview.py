"""Mobile MCP with a static HTML renderer in place of the Android WebView."""
import base64, importlib.util, io, json, sys, tempfile
from pathlib import Path
from PIL import Image
import pymupdf

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"android/app/src/main/python"))
from qpeo_local_runtime import LocalRuntime, RuntimeManager
from qpeo_external import ExternalRuntime
spec=importlib.util.spec_from_file_location("q",root/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

with tempfile.TemporaryDirectory() as tmp:
    document=pymupdf.open()
    path=Path(tmp)
    src=path/"src"
    src.mkdir()
    (src/"index.html").write_text("<div style='background-color:red;padding:80px'>.</div>")
    project=q.RemoteProject(q.Engine(src,path/"state",False),["index.html"],path,True)
    project.compact_mobile=project.preview_capable=True
    calls=[]
    def web(req):
        op=req["op"]
        calls.append(op)
        if op=="open":
            selected=next(f for f in req["files"] if f["path"]==req["entry"])
            document.new_page(width=360,height=480).insert_htmlbox(pymupdf.Rect(0,0,360,480),base64.b64decode(selected["data"]).decode())
            return {"phase":"loading"}
        if op=="observe":
            if calls[-2]=="open":return {"phase":"loading"}
            return {"phase":"running","frame":base64.b64encode(document[-1].get_pixmap().tobytes("jpg",jpg_quality=75)).decode()}
        return {}
    def disabled(req):
        if req["op"]!="close":raise AssertionError("Unexpected script execution")
    local=LocalRuntime(project,disabled,lambda:True,q.remote_secret_guard,viewport_request=web)
    bridge=project.runtime_bridge=RuntimeManager(local,ExternalRuntime(project,disabled,lambda:False,q.remote_secret_guard))
    project.owner_action=lambda kind:local._text({"action":kind})
    server=q.RemoteTrialServer(project)
    server.initialized=True
    def call(tool="preview",**args):
        params={"name":"qpeo","arguments":{"ops":[{"tool":tool,"args":args}]}}
        return server.message(dict(jsonrpc="2.0",id=1,method="tools/call",params=params))["result"]
    def meta(r):return json.loads(r["content"][0]["text"])
    assert meta(call())["action"]=="local_runtime" and not calls
    bridge.enable(True)
    assert call("blender_preview",path="../outside.blend")["isError"]
    def inspect(channel):
        result=call()
        assert not result["isError"] and meta(result)["source_revision"]==project.preview_revision
        frame=result["content"][1]
        assert frame["type"]=="image" and frame["mimeType"]=="image/jpeg"
        pixel=Image.open(io.BytesIO(base64.b64decode(frame["data"]))).getpixel((32,32))
        assert pixel[channel]>235 and pixel[2-channel]<20,pixel
        print("MCP web image",project.preview_revision,pixel)
    inspect(0)
    inspect(0)
    assert calls.count("open")==1
    sha=project.run({"ops":[{"tool":"read","args":{"path":"index.html"}}]})["results"][0]["result"]["sha256"]
    project.run({"ops":[{"tool":"edit","args":{"path":"index.html","sha256":sha,"changes":[{"old":"red","new":"blue"}]}}]})
    inspect(2)
    assert calls.count("open")==2 and not project.preview_frame
    # If Blender is blocked, generic preview cannot return the old HTML.
    assert meta(call("blender_preview",path="test.blend"))["action"]=="native_runtime"
    assert meta(call())["action"]=="native_runtime"
    assert call("viewport_open")["content"][1]["type"]=="image"
    inspect(2)
    bridge.close()
    assert meta(call())["action"]=="local_runtime"
    document.close()
    print("Mobile web preview without manual sharing, consent, reuse, revision and stop: PASS")
