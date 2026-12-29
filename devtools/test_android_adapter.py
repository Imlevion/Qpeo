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
    # Simulate saved state to test export without making a remote connection.
    with app._panel.lock:
        app._panel.phase = "complete"
    archive = Path(app.export_project())
    with zipfile.ZipFile(archive) as z:
        assert z.namelist()==["index.html"]
        assert z.read("index.html")==b"<h1>saved</h1>"
    archive.unlink()
    app.stop()
    app._thread.join(3)
    assert not app._thread.is_alive()
    assert not app.running()
print("Android adapter: PASS")
