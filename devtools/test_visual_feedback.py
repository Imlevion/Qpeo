"""Offline protocol/renderer output contract; no provider login or execution."""
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile

try:
    from PIL import Image
except ImportError:
    print("Visual feedback test: SKIP (optional Pillow missing)")
    sys.exit(0)

spec = importlib.util.spec_from_file_location("qpeo",Path(__file__).resolve().parents[1]/"qpeo-universal.py")
qpeo=importlib.util.module_from_spec(spec)
spec.loader.exec_module(qpeo)

with tempfile.TemporaryDirectory() as d:
    root=Path(d)/"project"; (root/"renders").mkdir(parents=True)
    frame=root/"renders"/"frame.png"
    Image.new("RGBA",(1200,800),(15,123,221,255)).save(frame)
    e=qpeo.Engine(root,Path(d)/"state",True)
    server=qpeo.Server(e)
    server.message({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}})
    def call(path):
        return server.message({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"visual_preview","arguments":{"path":path}}})["result"]
    r=call("renders/frame.png");assert not r["isError"]
    meta=json.loads(r["content"][0]["text"]); image=r["content"][1]
    raw=base64.b64decode(image["data"],validate=True)
    assert image["type"]=="image" and image["mimeType"]=="image/jpeg"
    assert meta["source_sha256"]==hashlib.sha256(frame.read_bytes()).hexdigest()
    assert meta["frame_sha256"]==hashlib.sha256(raw).hexdigest()
    assert len(raw)<=42000 and max(meta["width"],meta["height"])<=900
    with Image.open(io.BytesIO(raw)) as jpeg: assert jpeg.size==(900,600)
    Image.new("RGB",(600,400),(240,50,80)).save(frame)
    assert json.loads(call("renders/frame.png")["content"][0]["text"])["source_sha256"]!=meta["source_sha256"]
    (root/"renders"/"fake.png").write_text("not image")
    (root/"renders"/"alias.png").symlink_to(frame)
    for path in ("../private.png","renders/../private.png","renders/.private.png","renders/fake.png","renders/alias.png","renders/missing.png","/tmp/file.png"):
        assert call(path)["isError"],path
    e2=qpeo.Engine(root,Path(d)/"state2",False);s2=qpeo.Server(e2);s2.initialized=True
    assert "visual_preview" not in e2.catalog
    assert s2.message({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"visual_preview","arguments":{"path":"renders/frame.png"}}})["result"]["isError"]
    assert "visual_preview" not in e.catalog["batch"]["inputSchema"]["properties"]["ops"]["items"]["properties"]["tool"]["enum"]
print("Visual feedback: PASS (actual JPEG content, revision/hash, size, path isolation, opt-in)")
