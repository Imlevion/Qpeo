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
    import hashlib
    def stage_video():
        with tempfile.TemporaryDirectory(prefix="qpeo-runtime-output-") as d:
            path=Path(d)/"part-0"
            with path.open("wb") as media:
                media.write(b"video-fixture");media.truncate(17*1024*1024)
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            app._panel.project.artifacts.ingest([dict(name="movie.mp4",bytes=path.stat().st_size,sha256=digest,local_path=str(path))],["movie.mp4"],"native",0)
            return digest
    # Video-only save, over the 16 MiB interactive asset limit.
    video=stage_video()
    with app._panel.lock:app._panel.phase="review";app._panel.changes=[]
    w=call("status")["workspace"]["id"]
    try:call("apply",workspace=w,outputs=[]);raise AssertionError("Output omitted")
    except urllib.error.HTTPError as ex:assert ex.code==400
    try:call("apply",workspace=w,outputs=["artifacts/movie.mp4"],destinations={"artifacts/movie.mp4":"../outside.mp4"});raise AssertionError("Unsafe path")
    except urllib.error.HTTPError as ex:assert ex.code==400
    assert call("apply",workspace=w,outputs=["artifacts/movie.mp4"])["result"]["verified"]
    assert hashlib.sha256((folder/"movie.mp4").read_bytes()).hexdigest()==video
    archive=Path(app.export_project())
    with zipfile.ZipFile(archive) as z:
        assert hashlib.sha256(z.read("movie.mp4")).hexdigest()==video
    archive.unlink()
    (folder/"movie.mp4").unlink()
    call("reset");call("prepare",mode="existing",path=str(folder))
    # Simulate saved state to test export without making a remote connection.
    with app._panel.lock:
        app._panel.phase = "complete"
    archive = Path(app.export_project())
    with zipfile.ZipFile(archive) as z:
        assert z.namelist()==["index.html"]
        assert z.read("index.html")==b"<h1>saved</h1>"
    archive.unlink()
    call("reset")
    shared=base/"phone";shared.mkdir()
    existing=shared/"Game Project";existing.mkdir()
    (existing/"index.html").write_text("<h1>old</h1>")
    import base64
    class FakeTree:
        def label(self):return "Game Project"
        def list(self,path):
            return json.dumps([{"name":x.name,"dir":x.is_dir(),"size":x.stat().st_size} for x in (existing/path).iterdir()])
        def read(self,path):
            f=existing/path
            return base64.b64encode(f.read_bytes()).decode() if f.exists() else None
        def write(self,path,data,expected):
            assert self.read(path)==expected
            f=existing/path;f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(base64.b64decode(data))
        def writeArtifact(self,path,source,digest,size):
            data=Path(source).read_bytes()
            assert len(data)==size and hashlib.sha256(data).hexdigest()==digest
            dest=existing/path;dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open("xb") as f:f.write(data)
        def deleteCreated(self,path,expected):
            assert self.read(path)==expected;(existing/path).unlink()
    app._factory=lambda uri: FakeTree() if uri=="content://test/selected" else (_ for _ in ()).throw(PermissionError("not granted"))
    selected=json.loads(app.select_tree("content://test/selected"))
    assert "Game Project" in selected["label"]
    assert call("prepare",mode="existing",path=selected["path"])["files"]==["index.html"]
    project=app._panel.project
    result=project.run({"ops":[{"tool":"read","args":{"path":"index.html"}}]})
    revision=result["results"][0]["result"]["sha256"]
    project.run({"ops":[{"tool":"edit","args":{"path":"index.html","sha256":revision,"changes":[{"old":"old","new":"new"}]}}]})
    project.run({"ops":[{"tool":"write","args":{"path":"main.js","text":"const score=1;"}}]})
    assert (existing/"index.html").read_text()=="<h1>old</h1>" and not (existing/"main.js").exists()
    with app._panel.lock:
        app._panel.changes=project.changed();app._panel.phase="review"
    video=stage_video()
    (existing/"animation").mkdir(exist_ok=True)
    saved=call("apply",workspace=project.workspace_id,outputs=["artifacts/movie.mp4"],destinations={"artifacts/movie.mp4":"animation/movie.mp4"})
    assert saved["result"]["outputs"]==["animation/movie.mp4"]
    assert hashlib.sha256((existing/"animation/movie.mp4").read_bytes()).hexdigest()==video
    (existing/"animation/movie.mp4").unlink()
    print("Combined SAF source and video, video-only save and 17 MiB ZIP PASS")
    assert saved["result"]["verified"] and (existing/"index.html").read_text()=="<h1>new</h1>"
    assert (existing/"main.js").read_text()=="const score=1;"
    assert call("rollback")["result"]["undone"]
    assert (existing/"index.html").read_text()=="<h1>old</h1>" and not (existing/"main.js").exists()
    recent=call("reset")
    assert any(x["path"]==selected["path"] for x in recent["recent"])
    # Stable identity, conditional/empty reads and an explicit trusted phone folder.
    def op(tool,**args):
        return app._panel.project.run({"ops":[{"tool":tool,"args":args}]})
    w=call("prepare",mode="existing",path=selected["path"])["workspace"]
    assert not w["trusted"] and w["id"]==project.workspace_id
    assert "Three.js/WebGL2" in project.instructions
    assert "angles" in project.instructions
    wid=w["id"]
    call("trust_workspace",workspace=wid,enable=True,confirm=True)
    def change(sha,old,new):
        return op("edit",path="index.html",sha256=sha,changes=[dict(old=old,new=new)])
    sha=op("read",path="index.html",start=20)["results"][0]["result"]["sha256"]
    app._panel.project.known.clear()
    assert op("read",path="index.html",if_sha256=sha)["results"][0]["result"]["unchanged"]
    app._panel.project.known.clear()
    changed=change(sha,"old","auto")
    assert not changed["stage_only"] and changed["project_backup"] and not app._panel.project.changed()
    assert (existing/"index.html").read_text()=="<h1>auto</h1>"
    try:change(sha,"auto","bad");raise AssertionError("Stale hash accepted")
    except engine.Fail:pass
    assert not op("undo",backup=changed["backup"])["stage_only"]
    assert (existing/"index.html").read_text()=="<h1>old</h1>"
    call("discard")
    assert call("prepare",mode="existing",path=selected["path"])["workspace"]["trusted"]
    (existing/"index.html").write_text("external")
    assert change(sha,"old","unexpected")["error"] and (existing/"index.html").read_text()=="external"
    (existing/"index.html").write_text("<h1>old</h1>")
    call("discard")
    call("prepare",mode="existing",path=selected["path"])
    op("write",path="autocreated.js",text="let n=3;")
    assert (existing/"autocreated.js").read_text()=="let n=3;"
    with app._panel.lock:
        app._panel.changes=app._panel.project.changed();app._panel.phase="review"
    assert call("apply")["result"]["verified"]
    assert call("rollback")["result"]["undone"] and not (existing/"autocreated.js").exists()
    call("reset")
    call("prepare",mode="existing",path=selected["path"])
    call("trust_workspace",workspace=wid,enable=False)
    call("discard")
    other=folder/"Game Project";other.mkdir()
    duplicate=call("prepare",mode="existing",path=str(other))["workspace"]
    assert duplicate["id"]!=wid and not duplicate["trusted"] and duplicate["duplicate"], duplicate
    call("discard")
    # External modifications after preparation cannot be overwritten.
    call("prepare",mode="existing",path=selected["path"])
    project=app._panel.project
    project.run({"ops":[{"tool":"write","args":{"path":"new.js","text":"let score=2;"}}]})
    (existing/"new.js").write_text("external")
    with app._panel.lock:
        app._panel.changes=project.changed();app._panel.phase="review"
    try:
        call("apply")
        raise AssertionError("Conflicting file overwritten")
    except urllib.error.HTTPError as ex:assert ex.code==400
    assert (existing/"new.js").read_text()=="external"
    call("discard")
    # Interrupt an external save after the first successful write; retries
    # must skip that row, and preflight must reject an unrelated edit.
    (existing/"first.txt").write_text("before-one")
    (existing/"second.txt").write_text("before-two")
    call("prepare",mode="existing",path=selected["path"])
    project=app._panel.project
    for label,old,new in (("first.txt","before-one","after-one"),("second.txt","before-two","after-two")):
        row=project.run({"ops":[{"tool":"read","args":{"path":label}}]})["results"][0]["result"]
        project.run({"ops":[{"tool":"edit","args":{"path":label,"sha256":row["sha256"],"changes":[{"old":old,"new":new}]}}]})
    with app._panel.lock:
        app._panel.changes=project.changed();app._panel.phase="review"
    original_write=app._panel.bridge.write
    def fail_second(path,data,expected):
        if path=="second.txt":raise OSError("simulated SAF provider interruption")
        original_write(path,data,expected)
    app._panel.bridge.write=fail_second
    failed=call("apply")
    assert not failed["result"]["verified"] and failed["folder_recoveries"]
    assert (existing/"first.txt").read_text()=="after-one" and (existing/"second.txt").read_text()=="before-two"
    call("reset")
    assert call("status")["folder_recoveries"]
    (existing/"second.txt").write_text("unrelated external edit")
    try:call("folder_recover",path=selected["path"],confirm=True);raise AssertionError("Conflict was overwritten")
    except urllib.error.HTTPError as ex:assert ex.code==400
    assert (existing/"second.txt").read_text()=="unrelated external edit"
    (existing/"second.txt").write_text("before-two")
    repaired=call("folder_recover",path=selected["path"],confirm=True)
    assert not repaired["folder_recoveries"] and (existing/"second.txt").read_text()=="after-two"
    call("prepare",mode="existing",path=selected["path"]);call("discard")
    # Project removal requires local confirmation and cannot remove active projects,
    # a storage root, an arbitrary folder, a symlink, or unresolved drafts.
    def rejected(**args):
        try:call("delete_project",**args);raise AssertionError("Unsafe removal accepted")
        except urllib.error.HTTPError as ex:assert ex.code==400
    call("prepare",mode="new",name="Delete me",parent="~/Projects")
    disposable=base/"home/Projects/Delete me"
    (disposable/"asset.txt").write_text("test")
    rejected(path=str(disposable),mode="delete",confirm=True)
    call("suspend",task="Keep draft task text")
    rejected(path=str(disposable),mode="delete",confirm=True)
    draft=next(r for r in call("status")["recent"] if r["path"]==str(disposable))
    call("restore_draft",draft=draft["draft"])
    assert call("resume")["task"]=="Keep draft task text"
    call("discard")
    rejected(path=str(disposable),mode="delete",confirm=False)
    rejected(path=str(disposable.parent),mode="delete",confirm=True)
    outside=base/"outside";outside.mkdir()
    (outside/"safe.txt").write_text("safe")
    alias=disposable.parent/"alias";alias.symlink_to(outside,target_is_directory=True)
    rejected(path=str(alias),mode="delete",confirm=True)
    (disposable/"symlink").symlink_to(outside,target_is_directory=True)
    deleted=call("delete_project",path=str(disposable),mode="delete",confirm=True)
    assert not disposable.exists() and (outside/"safe.txt").read_text()=="safe"
    assert not any(r["path"]==str(disposable) for r in deleted["recent"])
    alias.unlink()
    nested_parent=base/"home/Projects/Parent"
    nested=nested_parent/"Nested"
    nested.mkdir(parents=True)
    (nested/"asset.txt").write_text("nested")
    rejected(path=str(nested),mode="delete",confirm=True)
    rejected(path=str(nested),mode="delete",confirm=True,picker_parent=str(disposable.parent))
    rejected(path=str(outside),mode="delete",confirm=True,picker_parent=str(nested_parent))
    listing=call("browse",path=str(nested_parent),for_new=False)
    assert any(r["path"]==str(nested) for r in listing["items"])
    call("delete_project",path=str(nested),mode="delete",confirm=True,picker_parent=str(nested_parent),picker_offset=0)
    assert nested_parent.is_dir() and not nested.exists()
    item=call("status")["trash"][0]
    call("trash_restore",id=item["id"],confirm=True)
    assert (nested/"asset.txt").read_text()=="nested"
    call("trash_purge",id=deleted["trash"][0]["id"],confirm=True)
    assert (outside/"safe.txt").read_text()=="safe"

    # Linked phone data stays intact on unlink or SAF refusal.
    app._links[selected["path"]]["recovery"]="pending-test"
    rejected(path=selected["path"],mode="unlink",confirm=True)
    app._links[selected["path"]].pop("recovery")
    rejected(path=selected["path"],mode="delete",confirm=True)
    assert existing.is_dir() and selected["path"] in app._links
    call("delete_project",path=selected["path"],mode="unlink",confirm=True)
    assert existing.is_dir() and (existing/"index.html").exists()
    selected=json.loads(app.select_tree("content://test/selected"))
    def delete_root():
        import shutil
        shutil.rmtree(existing);return True
    import shutil
    FakeTree.snapshotProject=lambda self,dest:shutil.copytree(existing,dest)
    FakeTree.deleteProject=lambda self:delete_root()
    call("delete_project",path=selected["path"],mode="delete",confirm=True)
    assert not existing.exists() and selected["path"] not in app._links
    entry=call("status")["trash"][0]
    call("trash_restore",id=entry["id"],confirm=True)
    assert (base/"home/Projects"/("Recovered-"+entry["id"][:12])/"index.html").exists()
    # Safe diagnostics are useful without connector keys, URLs or paths.
    report=app.diagnostics()
    assert "pending_folder_recoveries: 0" in report and str(base) not in report and "https://" not in report and "content://" not in report
    # A single tunnel/credential can be reused across separate project sessions.
    app._panel.hub.local_only=True
    def wait_for(predicate):
        end=time.monotonic()+8
        while time.monotonic()<end:
            result=call("status")
            if predicate(result):return result
            time.sleep(.1)
        raise AssertionError("Panel state did not settle")
    call("hub_connect")
    first=wait_for(lambda d:d["hub"]["ready"])["hub"]
    hub=app._panel.hub
    for answer in (True,False):
        ident="one" if answer else "two"
        hub.pending[ident]=dict(provider="claude",display="C0FFEE",decision=None,until=time.monotonic()+60)
        notice=json.loads(app.pairing_notice())
        assert notice["code"]=="C0FFEE" and notice["id"]==ident and notice["ttl"]>0
        assert not app.decide_pairing("gemini",ident,True)
        assert not app.decide_pairing("claude",ident,"true")
        assert app.decide_pairing("claude",ident,answer) and hub.pending[ident]["decision"] is answer
        assert not app.decide_pairing("claude",ident,not answer) and not app.pairing_notice()
    hub.pending["expired"]=dict(provider="claude",display="00",decision=None,until=time.monotonic()-1)
    assert not app.decide_pairing("claude","expired",True)
    hub.pending.clear()
    print("Pairing notice decisions, expiry, provider and replay checks PASS")
    session_ids=set()
    for name in ("Hub First","Hub Second"):
        call("prepare",mode="new",name=name,parent="~/Projects")
        prepared=call("status")
        draft=call("draft_prompt",workspace=prepared["workspace"]["id"],task="Test draft")
        assert "Test draft" in draft["prompt"] and prepared["workspace"]["id"] in draft["prompt"]
        assert not call("status")["workspace"]["access"] and app._panel.hub.project is None
        try:app.project_handoff();raise AssertionError("Prompt before activation")
        except RuntimeError:pass
        call("start",task="Implement touch controls")
        active=wait_for(lambda d:d["phase"]=="active")
        assert active["hub"]["url"]==first["url"] and active["hub"]["key"]==first["key"]
        w=active["workspace"]
        assert w["name"]==name and w["access"] and w["id"] not in session_ids
        session_ids.add(w["id"])
        handoff=json.loads(app.project_handoff())
        assert handoff["provider"]=="claude" and name in handoff["prompt"] and w["id"] in handoff["prompt"] and "Implement touch controls" in handoff["prompt"]
        assert first["key"] not in handoff["prompt"] and str(base) not in handoff["prompt"]
        assert app._panel.project.workspace_id==w["id"] and w["id"] in app._panel.project.instructions
        # A preview is a real image content block, not a text/base64 substitute.
        state=json.loads(app.visual_state(w["id"]))
        assert state["entry"] is None and state["revision"]==0
        project=app._panel.project
        server=engine.RemoteTrialServer(project);server.initialized=True
        def frame():
            return server.message({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"qpeo","arguments":{"ops":[{"tool":"preview","args":{}}]}}})["result"]
        request=frame()
        assert not request["isError"] and json.loads(request["content"][0]["text"])["status"]=="no_visual_target"
        assert app._panel.status()["visual_request"] is None
        # Stable, compact discovery; no duplicate runtime manual in the prompt.
        catalog=server.message({"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}})["result"]
        original_viewport=project.runtime_bridge.viewport_capable
        project.runtime_bridge.viewport_capable=True
        project.compact_mobile=False
        verbose=server.message({"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}})["result"]
        project.compact_mobile=True
        project.runtime_bridge.viewport_capable=original_viewport
        assert len(handoff["prompt"].split("\n\n")[0])<180
        assert len(json.dumps(catalog))<len(json.dumps(verbose))*0.65
        print("Catalog bytes:",len(json.dumps(verbose)), "->",len(json.dumps(catalog)), "handoff prefix bytes:",len(handoff["prompt"].split("\n\n")[0].encode()))
        gated=server.message({"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"qpeo","arguments":{"ops":[{"tool":"viewport_open","args":{}}]}}})["result"]
        assert not gated["isError"] and json.loads(gated["content"][0]["text"])["action"]=="local_runtime"
        assert app._panel.status()["visual_request"]=="local_runtime"
        frame() # No manual sharing request when there is no visual target.

        project.run({"ops":[{"tool":"write","args":{"path":"index.html","text":"<h1>Preview</h1>"}}]})
        state=json.loads(app.visual_state(w["id"]))
        assert state["revision"]==1 and state["entry"]=="index.html"
        assert base64.b64decode(json.loads(app.visual_file(w["id"],"index.html"))["data"])==b"<h1>Preview</h1>"
        # Minimal markers isolate the transport validation from native Android decoding.
        jpg=base64.b64encode(b"\xff\xd8fixture\xff\xd9").decode()
        for args in ((w["id"],"gemini",1,"web",1,1,jpg),(w["id"],"claude",0,"web",1,1,jpg),(w["id"],"claude",1,"web",1,1,"bad")):
            try:app.visual_publish(*args);raise AssertionError("Invalid frame accepted")
            except (RuntimeError,ValueError):pass
        for path in ("../index.html","secret.txt"):
            try:app.visual_file(w["id"],path);raise AssertionError("Out-of-scope preview accepted")
            except RuntimeError:pass
        app.visual_publish(w["id"],"claude",1,"web",1,1,jpg)
        result=frame()
        assert not result["isError"] and result["content"][1]=={"type":"image","mimeType":"image/jpeg","data":jpg}
        assert not json.loads(result["content"][0]["text"])["stale"]
        assert app._panel.status()["visual_request"] =="local_runtime"  # A shared image never grants execution permission.
        project.run({"ops":[{"tool":"write","args":{"path":"style.css","text":"h1{color:red}\n"}}]})
        assert json.loads(frame()["content"][0]["text"])["status"]=="owner_action" and len(frame()["content"])==1
        switched=call("hub_select",provider="gemini",confirm=True)
        assert switched["workspace"]["id"]==w["id"] and switched["workspace"]["access"]
        assert project.preview_frame is None
        handoff=json.loads(app.project_handoff())
        assert handoff["provider"]=="gemini" and "switching from Claude" in handoff["prompt"] and "Implement touch controls" in handoff["prompt"]
        switched=call("hub_select",provider="claude",confirm=True)
        assert switched["workspace"]["id"]==w["id"] and switched["workspace"]["access"]
        call("stop")
        wait_for(lambda d:d["phase"]=="review")
        try:app.project_handoff();raise AssertionError("Prompt after stopping")
        except RuntimeError:pass
        call("discard")
    other=call("hub_select",provider="gemini")["hub"]
    assert urllib.parse.urlsplit(other["url"]).netloc==urllib.parse.urlsplit(first["url"]).netloc
    assert first["url"].endswith("/mcp") and other["url"].endswith("/mcp")
    assert other["key"]!=first["key"]
    app.stop()
    app._thread.join(3)
    assert not app._thread.is_alive()
    assert not app.running()
print("Android adapter: PASS")
