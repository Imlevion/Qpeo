"""Wire benchmark. Run the same fixture with QPEO_TREE pointing at a prior checkout."""
import importlib.util,json,os,sys,tempfile,threading,time
from pathlib import Path
root=Path(os.getenv("QPEO_TREE",Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/"android/app/src/main/python"))
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
spec=importlib.util.spec_from_file_location("q",root/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
def size(x):return len(json.dumps(x,ensure_ascii=False,separators=(",",":")).encode())
with tempfile.TemporaryDirectory() as d:
    base=Path(d);src=base/"src";src.mkdir();(src/"a.py").write_text("x=1\n")
    p=q.RemoteProject(q.Engine(src,base/"original",False),["a.py"],base,True)
    p.compact_mobile=p.preview_capable=True
    p.owner_action=lambda kind:local._text({"owner_action":kind})
    def worker(req):
        if req["op"]=="start":return {"exit_code":0,"output":"OK\n"}
        return {}
    local=LocalRuntime(p,worker,lambda:True,q.remote_secret_guard)
    bridge=p.runtime_bridge=RuntimeManager(local,ExternalRuntime(p,worker,lambda:False,q.remote_secret_guard))
    bridge.enable(True)
    server=q.RemoteTrialServer(p);server.initialized=True
    def rpc(method,params):return server.message(dict(jsonrpc="2.0",id=1,method=method,params=params))["result"]
    def batch(*ops):return rpc("tools/call",dict(name="qpeo",arguments={"ops":[dict(tool=k,args=v) for k,v in ops]}))
    def call(k,**v):return batch((k,v))
    def meta(r):return json.loads(r["content"][0]["text"])
    catalog=rpc("tools/list",{})
    pair=[dict(tool=k,args={}) for k in ("runtime_status","runtime_capabilities")]
    status=rpc("tools/call",dict(name="qpeo",arguments=dict(ops=pair,budget_bytes=5000)))
    assert not status["isError"] and [r["tool"] for r in meta(status)["results"]]==[o["tool"] for o in pair],status
    assert size(status)<1200
    assert batch(("runtime_status",{}),("runtime_run",{"script":"pass"}))["isError"]
    assert batch(("runtime_status",{}),("runtime_capabilities",{"wrong":1}))["isError"]
    assert not batch(("tree",{}),("runtime_status",{}),("runtime_capabilities",{}))["isError"]
    print("Status + capabilities",size(status))
    jid="a"*16
    out="progress 10%\n"*900+"ERROR: fixture failed\n"
    result=local._text(dict(job=jid,status="done",exit_code=1,output=out,source_revision=0,runtime="local",engine="native",frame_available=False,artifacts=[]),True)
    local.jobs[jid]=dict(status="done",result=result,cancel=threading.Event())
    poll=call("runtime_poll",job=jid)
    read=call("read",path="a.py")
    print("Result bytes",dict(catalog=size(catalog),poll=size(poll),read=size(read)),flush=True)
    if os.getenv("QPEO_TREE"):sys.exit()
    assert len(catalog["tools"])==1 and size(catalog)<3200
    assert size(poll)<500 and "ERROR" in meta(poll)["output"] and size(read)<330
    assert meta(call("runtime_poll",job=jid,offset=0,output_chars=12000))["output"]==out
    original=local.jobs[jid]
    trace="Traceback (most recent call last):\nAttributeError: 'NoneType' object has no attribute 'scene'\n"*4+"Error: script failed, file: test.py"
    local.jobs[jid]=dict(status="done",result=local._text(dict(job=jid,status="done",exit_code=0,output=trace,log_bytes=len(trace),cpu_pct=84.1)),cancel=threading.Event())
    brief=meta(call("runtime_poll",job=jid))
    full=meta(call("runtime_poll",job=jid,offset=0))
    assert brief["script_error"] and brief["exit_code"]==0 and brief["output"].startswith("AttributeError")
    assert "cpu_pct" not in brief and full["cpu_pct"]==84.1 and full["output"]==trace
    print("Blender trace bytes",size(full),"->",size(brief))
    noisy="noisy line\\n"*100+"saved"
    local.jobs[jid]=dict(status="done",result=local._text(dict(job=jid,status="done",exit_code=0,output=noisy)),cancel=threading.Event())
    assert len(meta(call("runtime_poll",job=jid))["output"])<=180
    assert meta(call("runtime_poll",job=jid,offset=0))["output"]==noisy
    local.jobs[jid]=original
    from unittest.mock import patch
    pending=local._text(dict(job=jid,status="pending",tail="noisy "*500,frame_progress="2/150"))
    with patch.object(local,"operation",return_value=pending) as mocked:
        for _ in range(4):
            r=meta(call("runtime_poll",job=jid))
            assert "warning" not in r and "tail" not in r and r["frame_progress"]=="2/150"
            assert mocked.call_args.args[1]["wait_ms"]==8000
        assert r["next"]=="runtime_poll wait_ms=15000"
        call("runtime_poll",job=jid,wait_ms=100)
        assert mocked.call_args.args[1]["wait_ms"]==100
    assert meta(call("runtime_run",script="print(1)"))["exit_code"]==0
    for i in range(3):last=call("tree")
    assert meta(last)["warning"]=="repeat"
    failures=[call("read",path=str(i)+".py") for i in range(3)]
    assert json.loads(failures[-1]["content"][-1]["text"])["retry_automatically"] is False
    assert failures[-1]["isError"] and "repeat" in str(failures[-1]),failures
    sha=meta(read)["results"][0]["result"]["sha256"]
    edit=meta(call("edit",path="a.py",sha256=sha,changes=[dict(old="x=1",new="x=2")]))
    backup=edit["backup"]
    assert (src/"a.py").read_text()=="x=1\n"
    assert call("undo",backup="../outside")["isError"]
    stage=p.e.root/"a.py";stage.write_text("x=3\n")
    assert call("undo",backup=backup)["isError"] and stage.read_text()=="x=3\n"
    stage.write_text("x=2\n")
    assert not call("undo",backup=backup)["isError"] and stage.read_text()=="x=1\n"
    assert call("undo",backup=backup)["isError"]
    assert not call("playbook",playbook="check",script="print(1);print(2)",checks=["a.py"])["isError"]
    assert meta(call("playbook"))["playbooks"]==["check"]
    assert call("runtime_run",script="print(1)",checks=["../secret"])["isError"]
    bridge.enable(False)
    assert meta(call("runtime_run",playbook="check"))["owner_action"]=="local_runtime"
    bridge.enable(True)
    assert meta(call("runtime_run",playbook="check",wait_ms=2000))["exit_code"]==0
    done=batch(("write",dict(path="b.py",text="print(3)")),("runtime_run",dict(script_path="b.py",checks=["b.py"],wait_ms=2000)))
    assert not done["isError"] and meta(done)["staged"]["stage_only"] and meta(done)["exit_code"]==0,done
    assert call("playbook",playbook="check")["isError"] is False
    assert call("runtime_run",playbook="check")["isError"]
    from qpeo_assets import AssetResolver
    class Folder:
        def list(self,path):
            dirs={"model":["model.glb"],"animation":["a.fbx","b.fbx","c.fbx"]}
            if not path:return json.dumps([dict(name=n,dir=True) for n in dirs])
            return json.dumps([dict(name=n,dir=False,size=22*1024**2) for n in dirs[path]])
    # Model a SAF folder with no eligible text files in the staging copy.
    empty=base/"asset-only";empty.mkdir()
    previous=p
    p=q.RemoteProject(q.Engine(src,base/"other",False),[],empty,True)
    p.compact_mobile=p.preview_capable=True
    p.workspace_id="test-workspace"
    p.owner_action=previous.owner_action
    p.runtime_bridge=bridge
    local.project=p
    server=q.RemoteTrialServer(p);server.initialized=True
    local.assets=local.viewport.assets=AssetResolver(src,Folder())
    combined=batch(("tree",{}),("runtime_status",{}),("runtime_capabilities",{}),("viewport_assets",{}))
    assert not combined["isError"] and len(meta(combined)["results"])==4,combined
    local.native_enabled=True
    request={"ops":[dict(tool=k,args=a) for k,a in [
        ("runtime_artifacts",{}),("viewport_assets",{}),("search",{"query":"model"})]],"budget_bytes":6000}
    mixed=rpc("tools/call",dict(name="qpeo",arguments=request))
    assert not mixed["isError"],mixed
    rows=meta(mixed)["results"]
    assert len(rows)==3 and len(rows[1]["result"]["assets"])==4
    print("Mixed discovery bytes",size(mixed))
    tree=meta(call("tree"))
    assert tree["workspace"]==p.workspace_id and "model/model.glb" in tree["results"][0]["result"]["paths"],tree
    assert len(meta(call("tree",path="animation"))["results"][0]["result"]["paths"])==3
    assert "model/model.glb" in meta(call("search",query="model"))["results"][0]["result"]["paths"]
    assert "model/model.glb" in meta(call("search",path="model",query="glb"))["results"][0]["result"]["paths"]
    assert batch(("viewport_assets",{}),("write",dict(path="bad.py",text="pass")))["isError"]
    assert not (p.e.root/"bad.py").exists()
    local.native_enabled=False
    limited=meta(call("tree"))
    assert limited["file_limit_mib"]==16 and limited["unavailable"][0]["reason"]=="over_file_limit"
    bridge.enable(False)
    assert meta(call("tree"))["assets_require"]=="local_runtime"
    assert meta(batch(("viewport_assets",{}),("search",dict(query="model"))))["owner_action"]=="local_runtime"
    bridge.enable(True)
    class EdgeFolder:
        def list(self,path):
            if path:return "[]"
            return json.dumps([dict(name="empty",dir=True),dict(name="secret.glb",dir=False,size=1),
                dict(name="big.glb",dir=False,size=129*1024**2)]+
                [dict(name="item%03d.glb"%i,dir=False,size=128) for i in range(160)])
    local.assets=local.viewport.assets=AssetResolver(src,EdgeFolder())
    local.native_enabled=True
    page=meta(call("tree",limit=3))
    assert "secret.glb" not in str(page) and "empty/" in str(page)
    assert page["file_limit_mib"]==128 and page["unavailable"][0]["path"]=="big.glb"
    assert page["results"][0]["result"]["next_offset"]==3
    assert len(call("viewport_assets")["content"][0]["text"].encode())<=2400
    assert call("tree",path="../")["isError"]
    p.session.stop()
    assert call("tree")["isError"]
    p=previous
    local.project=p
    local.native_enabled=False
    server=q.RemoteTrialServer(p);server.initialized=True
    local.assets=local.viewport.assets=None
    p.session.stop()
    assert call("playbook",playbook="bad",script="pass")["isError"]
    print("Mobile MCP budgets, loop warnings, undo, approval, playbook, batch: PASS")
