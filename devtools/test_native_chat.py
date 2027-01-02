"""Exercise embedded-panel lifecycle and isolation without Android or inference."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.request
import zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "android/app/src/main/python"))
import qpeo_android as app
with tempfile.TemporaryDirectory() as d:
    base = Path(d)
    os.environ["HOME"] = str(base / "home")
    spec = importlib.util.spec_from_file_location("qpeo_runtime", root / "qpeo-universal.py")
    engine = importlib.util.module_from_spec(spec)
    sys.modules["qpeo_runtime"] = engine
    spec.loader.exec_module(engine)
    cache = base / "cache"; cache.mkdir()
    url = app.start(str(base / "home"), str(cache), str(base / "libcloudflared.so"))
    assert app.start(str(base/"home"), str(cache), "ignored") == url
    origin, secret = url.split("/#")
    assert "Qpeo berjalan di latar belakang." in urllib.request.urlopen(origin).read().decode()
    def call(action, **args):
        req = urllib.request.Request(origin+"/control", data=json.dumps({"action":action, **args}).encode(), headers={"Content-Type":"application/json","Origin":origin,"X-Qpeo-Local":secret})
        return json.load(urllib.request.urlopen(req))
    # Permission denied: external root is a native request, not a filesystem path.
    roots=call("browse",path="~/Projects",for_new=True)["roots"]
    assert roots[1]["permission_needed"] and roots[1]["path"]=="@android-storage"
    # Folder creation and scoping use the same engine as Termux.
    call("prepare", mode="new", name="Example", parent="~/Projects")
    folder = base/"home/Projects/Example"
    assert folder.is_dir()
    try:
        engine.remote_project_root(base/"outside", require_exists=False)
        raise AssertionError("Android scope escaped")
    except engine.Fail:
        pass
    call("discard")
    (folder/"index.html").write_text("<h1>saved</h1>")
    call("prepare", mode="existing", path=str(folder))
    panel=app._panel
    panel.hub.start=lambda: (_ for _ in ()).throw(AssertionError("relay started"))
    d=call("native_chat",task="test",confirm=True,workspace=panel.project.workspace_id)
    assert d["native_chat"] and d["workspace"]["access"]
    assert panel.project.deadline==float("inf")
    info=json.loads(app.project_handoff())
    tag=info["tag"]
    def run(tool,**args):
        global tag
        old=tag
        assert app.chat_live(old)
        data=json.loads(app.chat_call(old,json.dumps(dict(tool=tool,args=args))))
        tag=data["tag"]
        assert not app.chat_live(old) and app.chat_live(tag)
        try:app.chat_call(old,'{"tool":"tree","args":{}}')
        except ValueError:pass
        else:raise AssertionError("replay")
        return data["draft"]
    out=run("tree")
    assert "index.html" in out,out
    assert panel.project.session.armed_until==float("inf")
    assert "saved" in run("read",path="index.html")
    assert "Invalid" in run("unlisted")
    out=run("write",path="sample.txt",text="a\nb")
    assert not (folder/"sample.txt").exists(),out
    assert "sample.txt" in run("tree"),out
    import threading
    chat=panel.chat
    local=panel.project.runtime_bridge.local
    hits=[]
    started=threading.Event()
    def fake_worker(op):
        hits.append(op["tool"])
        if op["tool"]=="runtime_run":
            local.jobs["fixture"]={"status":"pending"}
            started.set()
            return '{"job":"fixture","status":"pending"}'
        return '{"status":"done"}'
    chat.dispatch=fake_worker
    replies=[]
    t=threading.Thread(target=lambda:replies.append(run("runtime_run",script="test")))
    t.start()
    assert started.wait(2)
    assert panel.lock.acquire(timeout=1)
    panel.lock.release()
    with local.changed:
        local.jobs["fixture"]["status"]="done"
        local.changed.notify_all()
    t.join(3)
    assert len(replies)==1 and "done" in replies[0]
    assert hits==["runtime_run","runtime_poll"]
    del local.jobs["fixture"]
    call("stop")
    panel.thread.join(3)
    assert panel.phase=="review" and not app.chat_live(tag)
    call("discard")
    call("exit")
    print("Native chat PASS")
