"""Shared output vault, cross-adapter input, consent, checksums and create-only saves."""
import base64,hashlib,importlib.util,json,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_artifacts import ArtifactVault,sha_file
from qpeo_assets import AssetResolver
from qpeo_local_runtime import LocalRuntime,RuntimeManager
from qpeo_external import ExternalRuntime
spec=importlib.util.spec_from_file_location("qpeo",ROOT/"qpeo-universal.py");q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/"src";src.mkdir();(src/"index.html").write_text("<button>Report</button>")
    cache=root/"cache";cache.mkdir();stage=root/"stage";stage.mkdir();project=q.RemoteProject(q.Engine(src,root/"state",False),["index.html"],stage,True)
    vault=ArtifactVault(stage/"vault",cache);assets=AssetResolver(src,cache=cache,vault=vault)
    result_bytes=b"item,value\nalpha,42\n";b_job={}
    def native_file(name,data):
        folder=Path(tempfile.mkdtemp(prefix="qpeo-runtime-output-",dir=cache));f=folder/"part-0";f.write_bytes(data)
        return {"name":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"local_path":str(f)}
    def worker(body):
        op=body["op"]
        if op=="packages":return {"packages":[{"name":"numpy","version":"2.x"}],"registry":"fixture"}
        if op=="start":
            if body.get("assets"):
                a=Path(body["asset_root"])/body["assets"][0];assert a.read_bytes()==result_bytes
            names=body.get("outputs",[]);b_job[body["job"]]={"exit_code":0,"output":"done","artifacts":[native_file(n,result_bytes) for n in names]}
            return {"pending":True}
        if op=="poll":return b_job[body["job"]]
        return {}
    vp={}
    def viewport(body):
        op=body["op"]
        if op=="open":assert (Path(body["asset_root"])/"artifacts/report.csv").read_bytes()==result_bytes;return {"phase":"running"}
        if op=="export":
            vp[body["job"]]=[native_file(n,b"viewport summary") for n in body["outputs"]];return {"pending":True}
        if op=="export_poll":return {"artifacts":vp[body["job"]]}
        return {"phase":"closed"}
    local=LocalRuntime(project,worker,lambda:True,q.remote_secret_guard,viewport,assets,vault)
    bridge=RuntimeManager(local,ExternalRuntime(project,lambda _: {},lambda:False,q.remote_secret_guard))
    def call(n,**a):return json.loads(bridge.operation(n,a)["content"][0]["text"])
    def wait(r):
        for _ in range(100):
            p=call("runtime_poll",job=r["job"])
            if p["status"]!="pending":return p
            time.sleep(.05)
        raise AssertionError("job not completed")
    def refused(fn):
        try:fn()
        except (ValueError,FileExistsError):return
        raise AssertionError("Expected refusal")
    assert call("runtime_capabilities")["compute"]=="device";refused(lambda:call("runtime_run",script="x",outputs=["report.csv"]))
    bridge.enable(True);assert call("runtime_packages",query="numpy")["packages"][0]["name"]=="numpy"
    refused(lambda:call("runtime_run",script="x",outputs=["../secret.csv"]))
    first=wait(call("runtime_run",script="x",outputs=["report.csv"]))
    assert first["artifacts"][0]["path"]=="artifacts/report.csv" and "local_path" not in json.dumps(first)
    assert not (src/"artifacts/report.csv").exists()
    assert call("runtime_artifacts")["artifacts"][0]["sha256"]==hashlib.sha256(result_bytes).hexdigest()
    assert wait(call("runtime_run",script="x",assets=["artifacts/report.csv"],outputs=["next.json"]))["status"]=="done"
    call("viewport_open",assets=["artifacts/report.csv"])
    ex=call("viewport_export",outputs=["summary.txt"]);done=call("viewport_export_poll",job=ex["job"])
    assert done["artifacts"][0]["origin"]=="viewport"
    assert vault.save("artifacts/report.csv",src)["saved"] and (src/"artifacts/report.csv").read_bytes()==result_bytes
    (src/"artifacts/next.json").write_text("keep existing")
    refused(lambda:vault.save("artifacts/next.json",src));assert (src/"artifacts/next.json").read_text()=="keep existing"
    bad=native_file("bad.csv",b"x");bad["sha256"]="a"*64;refused(lambda:vault.ingest([bad],["bad.csv"],"test",0))
    bridge.close();assert len(vault.list())==3 and len(vault.pending())==2
    vault.discard("artifacts/next.json");assert len(vault.pending())==1
print("Universal artifact exchange, cross-adapter input, checksum and create-only save: PASS")

# A trusted cache alias is permitted. A link below that cache is not.
from qpeo_native import open_asset
with tempfile.TemporaryDirectory() as folder:
    cache=Path(folder)/"cache";cache.mkdir()
    alias=Path(folder)/"alias";alias.symlink_to(cache,target_is_directory=True)
    root=cache/"qpeo-viewport-assets-test";root.mkdir()
    (root/"x.glb").write_bytes(b"glTF")
    with open_asset(alias,alias/root.name,"x.glb") as f:assert f.read()==b"glTF"
    (root/"link.glb").symlink_to(root/"x.glb")
    (root/"sub").symlink_to(root,target_is_directory=True)
    (cache/"qpeo-viewport-assets-link").symlink_to(root,target_is_directory=True)
    for base,name in [(root,"link.glb"),(root,"sub/x.glb"),(root,"../x.glb"),
                      (cache/"qpeo-viewport-assets-link","x.glb"),(root,"/x.glb")]:
        try:open_asset(cache,base,name).close()
        except (ValueError,OSError):continue
        raise AssertionError(name)
    print("Cache alias allowed, linked snapshots and traversal rejected PASS")

with tempfile.TemporaryDirectory() as folder:
    root=Path(folder);(root/"assets").mkdir()
    for i in range(130):(root/f"entry{i}.png").write_bytes(b"data")
    for path in ("assets/sidecar.custom","assets/no_extension","assets/private.key","assets/.env"):
        (root/path).write_bytes(b"example")
    resolver=AssetResolver(root)
    assert resolver.inventory(native=True)["limited"]
    temp,paths=resolver.snapshot(["assets/sidecar.custom","assets/no_extension"],native=True)
    with temp:
        for path in paths:assert (Path(temp.name)/path).read_bytes()==b"example"
    for path in ("assets/private.key","assets/.env"):
        try:resolver.snapshot([path],native=True)
        except ValueError:continue
        raise AssertionError(path)
    print("Native custom sidecars beyond first inventory page PASS")
