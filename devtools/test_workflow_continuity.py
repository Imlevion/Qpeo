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
    panel=app.make_panel(q)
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
    assert panel.project is project and project.changed()[0][0]=="script.py"
    panel.hub.close()
    panel.action({"action":"resume"});await_phase(panel,"active")
    assert panel.project is project and manager.enabled
    panel.action({"action":"stop"});await_phase(panel,"review")
    assert not panel.status()["reconnect_available"] and not manager.enabled
    panel.action({"action":"apply"})
    assert (home/"Projects/Resume/script.py").read_text()=="print(42)"
    panel.action({"action":"reset"})
    assert panel.status()["phase"]=="idle"
    panel.action({"action":"prepare","mode":"new","parent":"~/Projects","name":"Next"})
    panel.action({"action":"discard"})
    # Durable journal exists outside the cache; restore into a new panel with no active remote grant.
    panel.action({"action":"prepare","mode":"new","parent":"~/Projects","name":"Draft"})
    panel.project.run({"ops":[{"tool":"write","args":{"path":"draft.py","text":"print('durable')"}}]})
    panel.action({"action":"suspend"})
    saved=next(r for r in panel.status()["recent"] if r.get("draft"))
    panel.close()
    panel=app.make_panel(q);panel.hub.local_only=True
    restored=panel.action({"action":"restore_draft","draft":saved["draft"]})
    assert restored["phase"]=="review" and not restored["workspace"]["access"]
    assert panel.project.changed()[0][0]=="draft.py"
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
