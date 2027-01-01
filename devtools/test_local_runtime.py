"""Local routing and MCP image contract; native Android host is tested separately on device."""
import base64,importlib.util,io,json,sys,tempfile,time
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
spec=importlib.util.spec_from_file_location("qpeo",ROOT/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/"src";src.mkdir();(src/"main.py").write_text("print('hello')\n")
    stage=root/"stage";stage.mkdir()
    project=q.RemoteProject(q.Engine(src,root/"state",False),["main.py"],stage,True)
    calls=[];cloud_calls=[]
    im=io.BytesIO();Image.new("RGB",(80,60),(120,30,20)).save(im,"JPEG")
    encoded=base64.b64encode(im.getvalue()).decode()
    def local(body):
        calls.append(body)
        if body["op"]=="start":
            assert base64.b64decode(body["files"][0]["data"])==b"print('hello')\n"
            assert body["engine"]=="python" and body["packages"]==["pillow"]
            return {"pending":True}
        if body["op"]=="poll":return {"exit_code":0,"output":"ok","frame":encoded}
        return {}
    def cloud(body):cloud_calls.append(body);raise AssertionError("implicit cloud request")
    bridge=RuntimeManager(LocalRuntime(project,local,lambda:True,q.remote_secret_guard),
                          ExternalRuntime(project,cloud,lambda:True,q.remote_secret_guard))
    project.runtime_bridge=bridge
    def call(name,**args):return bridge.operation(name,args)
    def meta(result):return json.loads(result["content"][0]["text"])
    def wait(result):
        job=meta(result)["job"]
        for _ in range(100):
            r=call("runtime_poll",job=job)
            if meta(r)["status"]!="pending":return r
            time.sleep(.05)
        raise AssertionError("job timeout")
    assert bridge.status()["mode"]=="local" and not bridge.enabled
    try:call("runtime_run",script="print(1)")
    except ValueError:pass
    else:raise AssertionError("consent missing")
    bridge.enable(True)
    for args in ({"engine":"bash"},{"packages":["https://invalid"]},{"seconds":5},{"frame_path":"../secret.png"}):
        try:call("runtime_run",script="print(1)",**args)
        except ValueError:pass
        else:raise AssertionError(args)
    run=wait(call("runtime_run",script="print('ok')",engine="python",packages=["pillow"]))
    assert meta(run)["frame_available"] and meta(run)["runtime"]=="local"
    preview=wait(call("runtime_preview",path="renders/frame.png"))
    assert preview["content"][1]["data"]==encoded and meta(preview)["origin"]=="local_runtime"
    assert (src/"main.py").read_text()=="print('hello')\n"
    bridge.enable(False);assert not bridge.enabled and not bridge.frame and not cloud_calls
    assert any(x["op"]=="close" for x in calls)
print("Local runtime routing, consent, source and typed image contract: PASS")

# The native pre-packaging workflow invokes this suite on both architectures.
import subprocess
subprocess.run([sys.executable,str(ROOT/"devtools/test_mobile_budget.py")],check=True)
