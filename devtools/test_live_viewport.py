"""Actual MCP dispatch plus local viewport adapter contract (native renderer tested separately)."""
import base64,importlib.util,io,json,os,sys,tempfile,time,urllib.request
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_assets import AssetResolver
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
from qpeo_hub import Backend
from qpeo_android import _runtime_viewer_frame
spec=importlib.util.spec_from_file_location("qpeo",ROOT/"qpeo-universal.py");q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/"src";src.mkdir();(src/"index.html").write_text("<button>Play</button>");(src/"models").mkdir();(src/"models/hero.glb").write_bytes(b"glTF"+os.urandom(32));(src/"secret.png").write_bytes(b"private");(src/"models/link.glb").symlink_to(src/"secret.png")
    cache=root/"cache";cache.mkdir();stage=root/"stage";stage.mkdir()
    project=q.RemoteProject(q.Engine(src,root/"state",False),["index.html"],stage,True)
    assets=AssetResolver(src,cache=cache);assert [a["path"] for a in assets.inventory()["assets"]]==["models/hero.glb"]
    im=io.BytesIO();Image.new("RGB",(64,64),"green").save(im,"JPEG");encoded=base64.b64encode(im.getvalue()).decode()
    calls=[];open_session={};seq=0;age=100
    def native(body):
        global seq
        calls.append(body);op=body["op"]
        if op=="open":
            assert body["entry"]=="index.html" and body["assets"]==["models/hero.glb"]
            assert (Path(body["asset_root"])/"models/hero.glb").read_bytes().startswith(b"glTF")
            assert len(body["files"])==1 and body["files"][0]["path"]=="index.html"
            open_session.update(body);seq=1;return {"phase":"starting"}
        if op=="close":open_session.clear();return {"phase":"closed"}
        if op=="input":seq+=1;return {"accepted":True}
        if op=="observe":return {"phase":"running","sequence":seq,"state":{"project_state":{"score":seq}},"frame":encoded,"frame_age_ms":age}
        return {"phase":"running"}
    def cloud(_):raise AssertionError("Cloud fallback not permitted")
    local=LocalRuntime(project,lambda _: {},lambda:True,q.remote_secret_guard,native,assets)
    bridge=RuntimeManager(local,ExternalRuntime(project,cloud,lambda:True,q.remote_secret_guard));project.runtime_bridge=bridge
    backend=Backend(q,project)
    try:
        headers={"Authorization":"Bearer "+backend.token,"Content-Type":"application/json","Accept":"application/json"}
        def rpc(method,params):
            req=urllib.request.Request("http://127.0.0.1:"+str(backend.http.server_port)+"/mcp",data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers=headers)
            with urllib.request.urlopen(req,timeout=10) as response:
                if response.headers.get("Mcp-Session-Id"):headers["Mcp-Session-Id"]=response.headers["Mcp-Session-Id"]
                return json.load(response)["result"]
        rpc("initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}});headers["MCP-Protocol-Version"]="2025-06-18"
        schema=rpc("tools/list",{})["tools"][0]["inputSchema"];assert "viewport_open" in schema["properties"]["ops"]["items"]["properties"]["tool"]["enum"]
        def call(name,**args):return rpc("tools/call",{"name":"qpeo","arguments":{"ops":[{"tool":name,"args":args}]}})
        def meta(r):return json.loads(r["content"][0]["text"])
        assert call("viewport_open")["isError"] and not calls
        bridge.enable(True)
        assert meta(call("viewport_status"))["phase"]=="closed" and not calls
        assert meta(call("viewport_assets"))["assets"][0]["path"]=="models/hero.glb"
        assert call("viewport_open",engine="godot")["isError"]
        assert call("viewport_open",assets=["../secret.png"])["isError"]
        assert not call("viewport_open",assets=["models/hero.glb"])["isError"]
        r=call("viewport_observe");assert r["content"][1]["data"]==encoded and meta(r)["sequence"]==1
        same=call("viewport_observe",if_frame=meta(r)["frame_sha256"])
        assert len(same["content"])==1 and meta(same)["image_omitted"]=="unchanged"
        metadata=call("viewport_observe",image=False)
        assert len(metadata["content"])==1 and meta(metadata)["image_omitted"]=="metadata_only"
        local_view=_runtime_viewer_frame(project,bridge)
        assert local_view["phase"]=="ready" and local_view["live"] and local_view["data"]==encoded
        age=6000
        assert _runtime_viewer_frame(project,bridge)["phase"]=="waiting"
        age=100
        assert not call("viewport_input",action="tap",x=20,y=20)["isError"]
        assert meta(call("viewport_observe"))["sequence"]==2
        assert call("viewport_input",action="tap",x=-1,y=10)["isError"]
        project.preview_revision+=1
        assert _runtime_viewer_frame(project,bridge)["phase"]=="closed" and not open_session
        assert call("viewport_observe")["isError"] and not open_session
        assert not list(cache.iterdir())
        # Android compact profile returns a short log page, not the whole output.
        import threading
        project.compact_mobile=True
        # The generic preview uses an already-authorized current live viewport.
        project.preview_capable=True
        project.owner_action=lambda kind: (_ for _ in ()).throw(AssertionError("Unnecessary owner action"))
        call("viewport_open",assets=["models/hero.glb"])
        assert call("preview")["content"][1]["data"]==encoded
        call("viewport_close")
        project.run({"ops":[{"tool":"write","args":{"path":"hello.py","text":"print(123)"}}]})
        # Inspect staged-script resolution without starting another compute job.
        original=local.operation
        seen=[]
        def stage_run(name,args):
            seen.append((name,args));return local._text({"status":"accepted"})
        local.operation=stage_run
        assert meta(call("runtime_run",script_path="hello.py"))["status"]=="accepted"
        assert seen[-1]==("runtime_run",{"script":"print(123)"})
        assert call("runtime_run",script_path="../hello.py")["isError"]
        assert call("runtime_run",script_path="hello.py",script="print(9)")["isError"]
        local.operation=original
        jid="f"*16;output="a"*1600+"b"*2400
        local.jobs[jid]={"status":"done","result":local._text({"status":"done","output":output}),"cancel":threading.Event()}
        tail=meta(call("runtime_poll",job=jid))
        assert tail["output"].endswith("b"*300) and len(tail["output"])<=480 and tail["output_chars"]==4000
        first=meta(call("runtime_poll",job=jid,offset=0))
        assert first["output"]=="a"*1600 and first["next_offset"]==1600
        rest=meta(call("runtime_poll",job=jid,offset=first["next_offset"],output_chars=3000))
        assert rest["output"]=="b"*2400 and rest["next_offset"] is None
        project.compact_mobile=False
        bridge.enable(False);assert call("viewport_observe")["isError"]
    finally:backend.close()
print("On-demand viewport MCP, input, asset isolation, revision and consent: PASS")
