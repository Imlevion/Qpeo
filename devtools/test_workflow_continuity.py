"""Regression checks for recoverable relay interruption and additive local compute (no APK)."""
import importlib.util,json,os,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
import qpeo_android as app
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
spec=importlib.util.spec_from_file_location("qpeo_runtime",ROOT/"qpeo-universal.py")
q=importlib.util.module_from_spec(spec);sys.modules[spec.name]=q;spec.loader.exec_module(q)
def await_phase(panel,phase):
    until=time.monotonic()+8
    while time.monotonic()<until:
        if panel.status()["phase"]==phase:return
        time.sleep(.05)
    raise AssertionError(panel.status())
with tempfile.TemporaryDirectory() as directory:
    base=Path(directory);home=base/"home";home.mkdir()
    os.environ["HOME"]=str(home);os.environ["QPEO_ANDROID_HOME"]=str(home)
    (home/"Projects").mkdir();q.BASE=home/".qpeo";q.BASE.mkdir()
    app._home=home;app._context=None
    panel=app.make_panel(q);app._panel=panel
    panel.hub.local_only=True
    panel.action({"action":"prepare","mode":"new","parent":"~/Projects","name":"Resume"})
    project=panel.project
    class Native:
        def config(self):return "configured"
        def capabilities(self):return {"execution":True}
        def request(self,body):return {}
    local=LocalRuntime(project,lambda body:{},lambda:True,q.remote_secret_guard,native=Native())
    cloud=ExternalRuntime(project,lambda body: (_ for _ in ()).throw(AssertionError("cloud invoked")),lambda:True,q.remote_secret_guard)
    manager=RuntimeManager(local,cloud);project.runtime_bridge=manager
    manager.enable(True,"local")
    good=local.native.capabilities
    def offline():raise ValueError("Companion pairing failed.")
    local.native.capabilities=offline
    try:manager.enable(True,"native");raise AssertionError("Offline Linux accepted")
    except ValueError:pass
    assert manager.status()["local_enabled"] and not manager.status()["native_enabled"]
    local.native.capabilities=good
    manager.enable(True,"native")
    assert manager.status()["local_enabled"] and manager.status()["native_enabled"]
    manager.enable(True,"local")
    assert manager.status()["native_enabled"]
    manager.enable(False,"native")
    assert manager.enabled and not manager.status()["native_enabled"]
    manager.enable(True,"native")
    panel.action({"action":"start"});await_phase(panel,"active")
    project.run({"ops":[{"tool":"write","args":{"path":"script.py","text":"print(42)"}}]})
    # Pause only the public transport; no request to stop native work.
    with panel.hub.lock:panel.hub.ready=False
    await_phase(panel,"review")
    assert panel.status()["reconnect_available"] and manager.enabled
    assert not json.loads(app.visual_state(project.workspace_id))["connected"]
    assert panel.project is project and project.changed()[0][0]=="script.py"
    panel.hub.close()
    panel.action({"action":"resume"})
    # The local viewer remains authorized over the reconnect transition.
    assert json.loads(app.visual_state(project.workspace_id))["id"]==project.workspace_id
    await_phase(panel,"active")
    assert panel.project is project and manager.enabled
    # Access expiry closes the remote session but must not kill ongoing local work.
    local.jobs["a"*16]={"status":"pending","engine":"native","cancel":__import__("threading").Event()}
    project.deadline=time.monotonic()-1
    await_phase(panel,"review")
    assert manager.enabled and panel.reconnect_available and not project.session.armed_until
    assert not local.jobs.pop("a"*16)["cancel"].is_set()
    panel.action({"action":"resume"});await_phase(panel,"active")
    panel.action({"action":"stop"});await_phase(panel,"review")
    assert not panel.status()["reconnect_available"] and not manager.enabled
    try:app.visual_state(project.workspace_id);raise AssertionError("Stopped workspace still visible")
    except RuntimeError:pass
    panel.action({"action":"apply"})
    assert (home/"Projects/Resume/script.py").read_text()=="print(42)"
    panel.action({"action":"reset"})
    assert panel.status()["phase"]=="idle"
    panel.action({"action":"prepare","mode":"new","parent":"~/Projects","name":"Next"})
    panel.action({"action":"discard"})
    # Durable journal exists outside the cache; restore into a new panel with no active remote grant.
    panel.action({"action":"prepare","mode":"new","parent":"~/Projects","name":"Draft"})
    panel.project.run({"ops":[{"tool":"write","args":{"path":"draft.py","text":"print('durable')"}}]})
    import hashlib
    transfer=Path(tempfile.mkdtemp(prefix="qpeo-runtime-output-"))
    output=transfer/"part-0";output.write_bytes(b"durable artifact")
    vault=panel.project.artifacts
    vault.ingest([{"name":"draft.txt","bytes":output.stat().st_size,"sha256":hashlib.sha256(output.read_bytes()).hexdigest(),"local_path":str(output)}],["draft.txt"],"native",panel.project.preview_revision)
    panel.action({"action":"suspend"})
    output.unlink();transfer.rmdir()
    saved=next(r for r in panel.status()["recent"] if r.get("draft"))
    panel.close()
    panel=app.make_panel(q);panel.hub.local_only=True
    restored=panel.action({"action":"restore_draft","draft":saved["draft"]})
    assert restored["phase"]=="review" and not restored["workspace"]["access"]
    assert panel.project.changed()[0][0]=="draft.py"
    assert panel.project.artifacts.get("artifacts/draft.txt")[0].read_bytes()==b"durable artifact"
    panel.action({"action":"artifact_save_all","confirm":True})
    assert (home/"Projects/Draft/artifacts/draft.txt").read_bytes()==b"durable artifact"
    assert panel.action({"action":"resume"})["phase"]=="prepared"
    assert not panel.project.runtime_bridge.enabled
    panel.action({"action":"start"});await_phase(panel,"active")
    panel.action({"action":"stop"});await_phase(panel,"review")
    panel.action({"action":"apply"})
    assert (home/"Projects/Draft/draft.py").read_text()=="print('durable')"
    panel.action({"action":"reset"})
    assert not any(r.get("draft") for r in panel.status()["recent"])
    panel.close()
print("Workflow continuity: local modes coexist; relay reconnect retains staged edits; review/reset opens another folder: PASS")

# A stored pairing never implies execution consent, reachability or a package.
with tempfile.TemporaryDirectory() as directory:
    base=Path(directory);src=base/"src";src.mkdir()
    (src/"index.html").write_text("<h1>Preview</h1>")
    project=q.RemoteProject(q.Engine(src,base/"original",False),["index.html"],base,True)
    project.compact_mobile=True
    calls=[]
    def web(body):
        calls.append(body["op"])
        if body["op"]=="observe":return {"frame":"/9j/2Q==","phase":"ready"}
        return {"phase":"opening"}
    local=LocalRuntime(project,lambda req:{},lambda:True,q.remote_secret_guard,viewport_request=web)
    manager=RuntimeManager(local,cloud)
    def state():
        response=manager.operation("runtime_capabilities",{})
        return json.loads(response["content"][0]["text"])["adapters"][-1]["state"]
    assert state()=="not_linked"
    local.native=Native()
    assert state()=="project_permission_required"
    assert manager.owner_requirement("runtime_run",{"engine":"native"})=="native_runtime"
    assert manager.owner_requirement("viewport_open",{})=="local_runtime" and not calls
    manager.enable(True,"native")
    assert state()=="ready"
    local.native.capabilities=offline
    assert state()=="reconnect"
    manager.enable(False,"native")
    image=manager.operation("viewport_open",{})
    assert calls[-2:]==["open","observe"] and image["content"][1]["type"]=="image",image
    local.viewport.web_request=lambda req:{"phase":"loading"}
    waiting=manager.operation("viewport_open",{})
    assert len(waiting["content"])==1 and "viewport_observe" in waiting["content"][0]["text"]
    local.native=Native()
    manager.enable(True,"native")
    local.viewport.native_request=lambda req:{"frame":"/9j/2Q==","phase":"running"} if req["op"]=="peek" else {}
    live=manager.operation("viewport_open",{"engine":"native","script":"test"})
    assert live["content"][1]["type"]=="image" and json.loads(live["content"][0]["text"])["engine"]=="native"
    manager.close()
    print("Pairing, consent, reachability and on-demand preview: PASS")
