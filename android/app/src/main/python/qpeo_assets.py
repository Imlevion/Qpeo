"""Local-only game asset inventory and snapshot; no raw asset bytes through MCP."""
import os,re,stat,tempfile,shutil,hashlib
from pathlib import Path
import json

ASSET_EXTS={".png",".jpg",".jpeg",".webp",".ktx2",".blend",".fbx",".usd",".usda",".usdc",".usdz",".dae",".gltf",".glb",".bin",".wav",".ogg",".mp3",".woff",".woff2",".wasm",".pdf",".csv",".tsv",".xml",".svg",".gltf",".obj",".stl",".ply",".mtl",".flac",".mp4",".webm",".zip",".xlsx",".docx",".pptx",".npy",".npz",".parquet",".dat",".txt",".json",".html",".md"}
SKIP={".git","node_modules","__pycache__","venv","dist","build","vendor","site-packages","target","coverage"}
MAX_ASSET=16*1024*1024
MAX_TOTAL=64*1024*1024
MAX_COUNT=128
NATIVE_ASSET=128*1024*1024
NATIVE_TOTAL=256*1024*1024

def safe_part(x):return bool(x and x.isprintable() and not x.startswith(".") and x not in SKIP and "/" not in x and "\\" not in x and not re.search(r"(?i)(credential|secret|password|token|private[_-]?key|auth\.json)",x))
# Project discovery remains scoped. Native renderers can use sidecars and
# intermediate data without requiring WebView to recognize their formats.
NATIVE_FORMATS=set("""
.exr .hdr .tif .tiff .tga .bmp .dds .psd .avif .jxl .heic .gif .dpx .cin .jp2
.abc .vdb .bvh .3ds .x3d .wrl .dxf .off .splat .ply .las .laz .gltf .vrm
.ktx .basis .tx .ies .osl .oso .mtlx .cube .ocio .lut .pfm .ppm .pgm .pnm
.mov .mkv .avi .m4v .mpeg .mpg .mxf .tsv .mka .opus .aac .m4a .aiff .aif .wma
.otf .ttf .onnx .safetensors .gguf .h5 .hdf5 .arrow .feather .orc .mat .fits .nc
""".split())
def native_data_path(p):
    # Generated data can have library-specific or no suffix. Never open
    # private credentials, even inside an artifacts directory.
    return all(safe_part(part) and not re.search(
        r"(?i)(^id_(rsa|ed25519|ecdsa|dsa)$|api[_-]?key|[.](pem|key|p12|pfx|jks|keystore|kdbx|env)$)",part)
        for part in p.split("/"))

def valid_asset(p,native=False):
    return isinstance(p,str) and len(p)<=240 and all(safe_part(a) for a in p.split("/")) and (Path(p).suffix.lower() in ASSET_EXTS or (native and native_data_path(p) and (p.startswith(("assets/","artifacts/")) or Path(p).suffix.lower() in NATIVE_FORMATS)))

class AssetSnapshotError(ValueError):
    """Local staging failed before any user command started."""
    def report(self):
        return dict(status="error",error_code="asset_snapshot",phase="asset_import",
            command_started=False,error=str(self)[:180],
            next="Check viewport_assets and project access. No MCP reconnect needed.")

class AssetResolver:
    def __init__(self,root,bridge=None,cache=None,vault=None):
        self.root=Path(root).resolve();self.bridge=bridge;self.cache=Path(cache or tempfile.gettempdir()).resolve();self.vault=vault
    def _inventory(self,limit=MAX_ASSET,native=False,requested=None,discovery=None):
        rows=[];count=0;truncated=False
        stack=[("",0)]
        while stack:
            prefix,depth=stack.pop()
            if depth>20:
                truncated=True;continue
            if self.bridge is not None:
                entries=json.loads(str(self.bridge.list(prefix)))
            else:
                with os.scandir(self.root/prefix) as it:
                    entries=[]
                    for e in it:
                        if not safe_part(e.name) or e.is_symlink():continue
                        st=e.stat(follow_symlinks=False)
                        if stat.S_ISREG(st.st_mode) and st.st_nlink!=1:continue
                        if not stat.S_ISDIR(st.st_mode) and not stat.S_ISREG(st.st_mode):continue
                        entries.append({"name":e.name,"dir":stat.S_ISDIR(st.st_mode),"size":st.st_size})
            for item in entries:
                count+=1
                if count>10000 or (discovery is None and len(rows)>=MAX_COUNT):truncated=True;return {"assets":sorted(rows,key=lambda r:r["path"]),"limited":truncated}
                name=item["name"]
                if not isinstance(name,str) or not safe_part(name):continue
                p=prefix+"/"+name if prefix else name
                if len(p)>240:continue
                if item["dir"]:
                    if discovery is not None and native_data_path(p):discovery["dirs"].append(p+"/")
                    stack.append((p,depth+1));continue
                size=item["size"]
                if requested is not None and p not in requested:continue
                if discovery is not None and not native_data_path(p):continue
                if valid_asset(p,native) and ((native and (p.startswith("assets/") or Path(p).suffix.lower()==".gltf")) or p.startswith("artifacts/") or Path(p).suffix.lower() not in {".txt",".json",".html",".md",".gltf",".svg"}):
                    if type(size) is int and 0<size<=limit:rows.append({"path":p,"bytes":size})
                    elif discovery is not None:
                        reason="size_unknown_or_empty" if type(size) is not int or size<=0 else "over_file_limit"
                        discovery["unavailable"].append({"path":p,"reason":reason})
        return {"assets":sorted(rows,key=lambda r:r["path"]),"limited":truncated}
    def inventory(self,native=False,requested=None,discovery=None):
        limit=NATIVE_ASSET if native else MAX_ASSET
        info=self._inventory(limit,native,requested,discovery)
        rows={r["path"]:r for r in info["assets"]}
        if self.vault:
            for r in self.vault.list():
                if r["bytes"]<=limit and valid_asset(r["path"],native):rows[r["path"]]={"path":r["path"],"bytes":r["bytes"],"staged":not r["saved"],"sha256":r["sha256"]}
        return {"assets":sorted(rows.values(),key=lambda r:r["path"]),"limited":info["limited"]}
    def snapshot(self,paths,native=False):
        try:return self._snapshot(paths,native)
        except ValueError as exc:raise AssetSnapshotError(str(exc)) from None
        except Exception:raise AssetSnapshotError("Cannot copy project assets. Check folder access and free storage.") from None
    def _snapshot(self,paths,native=False):
        file_limit=NATIVE_ASSET if native else MAX_ASSET
        total_limit=NATIVE_TOTAL if native else MAX_TOTAL
        if not isinstance(paths,list) or len(paths)>MAX_COUNT or any(not valid_asset(p,native) for p in paths) or len(set(paths))!=len(paths):raise ValueError("Choose eligible local project asset paths.")
        if not paths:return None,[]
        allowed={r["path"]:r["bytes"] for r in self.inventory(native,set(paths) if native else None)["assets"]}
        for p in paths:
            if p not in allowed:raise ValueError(f"Asset absent from inventory (limit {file_limit//1048576} MiB/file): {p}")
        size=sum(allowed[p] for p in paths)
        if size>total_limit:raise ValueError("Local asset budget exceeded.")
        if shutil.disk_usage(self.cache or tempfile.gettempdir()).free<size+64*1024*1024:raise ValueError("Insufficient disk for asset snapshot.")
        temp=tempfile.TemporaryDirectory(prefix="qpeo-viewport-assets-",dir=self.cache)
        try:
            total=0
            temp.originals={}
            for p in paths:
                dest=Path(temp.name)/p;dest.parent.mkdir(parents=True,exist_ok=True)
                original=p
                if self.vault and p in self.vault.records:
                    source,row=self.vault.get(p)
                    original=row.get("duplicate_of") or (row.get("destination",p) if row["saved"] else None)
                    shutil.copyfile(source,dest)
                elif self.bridge is not None:
                    self.bridge.copyAsset(p,str(dest),min(file_limit,total_limit-total))
                else:
                    source=self.root/p
                    if source.resolve()!=source or not source.is_file():raise ValueError("Linked or missing asset.")
                    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
                    with os.fdopen(fd,"rb") as f,dest.open("xb") as out:
                        s=os.fstat(f.fileno())
                        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>min(file_limit,total_limit-total):raise ValueError("Asset changed or exceeded limits.")
                        copied=0
                        while True:
                            block=f.read(65536)
                            if not block:break
                            copied+=len(block)
                            if copied>min(file_limit,total_limit-total):raise ValueError("Asset exceeds budget.")
                            out.write(block)
                actual=dest.stat().st_size
                if not 0<actual<=file_limit or total+actual>total_limit:raise ValueError("Asset exceeds budget.")
                if actual!=allowed[p]:raise ValueError(f"Asset size changed during copy: {p}")
                # Track only inputs actually selected for this job. Keep a staged
                # alias usable by subsequent jobs without exporting it as new work.
                if original:
                    with dest.open("rb") as stream:
                        temp.originals.setdefault(hashlib.file_digest(stream,"sha256").hexdigest(),original)
                total+=actual
            return temp,paths
        except Exception:
            temp.cleanup();raise
