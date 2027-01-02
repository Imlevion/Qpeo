"""Shared local artifact exchange. Bytes stay on-device, metadata goes over MCP."""
import hashlib,os,re,shutil,stat,tempfile,threading,json
from pathlib import Path
from qpeo_assets import safe_part,native_data_path
MAX_OUTPUT=128*1024*1024
MAX_RUN=256*1024*1024
MAX_SESSION=512*1024*1024
MAX_ITEMS=32
EXTENSIONS={".png",".jpg",".jpeg",".webp",".svg",".pdf",".csv",".tsv",".txt",".json",".xml",".html",".md",".blend",".fbx",".usd",".usda",".usdc",".usdz",".dae",".gltf",".glb",".gltf",".obj",".stl",".ply",".mtl",".bin",".ktx2",".wav",".ogg",".mp3",".flac",".mp4",".webm",".zip",".xlsx",".docx",".pptx",".npy",".npz",".parquet",".woff",".woff2",".dat"}
def valid_name(p,native=False):
    return isinstance(p,str) and 0<len(p)<=180 and all(safe_part(x) for x in p.split("/")) and (Path(p).suffix.lower() in EXTENSIONS or (native and native_data_path(p)))

def sha_file(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

class ArtifactVault:
    def __init__(self,root,cache=None):
        self.root=Path(root);self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.cache=Path(cache or tempfile.gettempdir()).resolve()
        self.lock=threading.RLock();self.records={}
        self.index=self.root/".manifest.json"
        if self.index.exists():
            if self.index.is_symlink() or self.index.stat().st_size>65536:raise ValueError("Invalid artifact journal")
            rows=json.loads(self.index.read_text())
            if not isinstance(rows,list) or len(rows)>MAX_ITEMS:raise ValueError("Invalid artifact journal")
            for r in rows:
                path=r["path"]
                if not path.startswith("artifacts/") or not valid_name(path.removeprefix("artifacts/"),r.get("origin") in ("native","native_viewport")) or path in self.records or type(r["saved"]) is not bool:raise ValueError("Invalid artifact journal")
                self.records[path]=r;self.get(path)
    def persist(self):
        from qpeo_drafts import atomic_json
        atomic_json(self.index,list(self.records.values()))
    def list(self):
        with self.lock:return [dict(v) for v in self.records.values()]
    def pending(self):return [r for r in self.list() if not r["saved"] and not r.get("duplicate_of")]
    def get(self,path):
        with self.lock:
            r=self.records.get(path)
            if not r:raise ValueError("Unknown staged artifact.")
            f=self.root/path.removeprefix("artifacts/")
            if not f.is_file() or f.stat().st_size!=r["bytes"] or sha_file(f)!=r["sha256"]:raise ValueError("Staged artifact integrity failure.")
            return f,dict(r)
    def ingest(self,manifest,expected,origin,revision,originals=None):
        if not isinstance(manifest,list) or len(manifest)>8 or len(manifest)!=len(expected):raise ValueError("Runtime did not produce all requested outputs.")
        names=[x.get("name") for x in manifest if isinstance(x,dict)]
        if len(names)!=len(manifest) or set(names)!=set(expected) or len(names)!=len(set(names)):raise ValueError("Unexpected runtime output manifest.")
        with self.lock:
            if len(self.records)+len(names)>MAX_ITEMS:raise ValueError("Artifact count limit reached.")
            if any("artifacts/"+n in self.records for n in names):raise ValueError("Artifact path already staged; use a new name.")
            prepared=[];total=0
            per_file=MAX_OUTPUT if origin in ("native","native_viewport") else 8*1024*1024
            per_run=MAX_RUN if origin in ("native","native_viewport") else 16*1024*1024
            for entry in manifest:
                n=entry["name"];size=entry.get("bytes");h=entry.get("sha256");raw_path=entry.get("local_path")
                if not valid_name(n,origin in ("native","native_viewport")) or type(size) is not int or not 0<size<=per_file or not isinstance(h,str) or not re.fullmatch("[a-f0-9]{64}",h) or not isinstance(raw_path,str):raise ValueError("Invalid artifact metadata.")
                src=Path(raw_path)
                if not src.is_absolute() or src.resolve()!=src or not src.is_relative_to(self.cache):raise ValueError("Artifact outside local output cache.")
                rel=src.relative_to(self.cache)
                if len(rel.parts)!=2 or not rel.parts[0].startswith("qpeo-runtime-output-") or not re.fullmatch(r"part-[0-9]+",rel.parts[1]):raise ValueError("Untrusted output cache path.")
                st=src.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size!=size or sha_file(src)!=h:raise ValueError("Output checksum mismatch.")
                total+=size
                if total>per_run or total+sum(r["bytes"] for r in self.records.values())>MAX_SESSION:raise ValueError("Artifact storage budget exceeded.")
                dest=self.root/n
                if dest.exists():raise ValueError("Output already exists.")
                row={"path":"artifacts/"+n,"bytes":size,"sha256":h,"origin":origin,"revision":revision,"saved":False,
                     "destination":n.removeprefix("artifacts/")}
                if originals and h in originals:row["duplicate_of"]=originals[h]
                prepared.append((src,dest,row))
            if shutil.disk_usage(self.root).free<total+64*1024*1024:raise ValueError("Insufficient space for verified output staging.")
            created=[]
            try:
                for src,dest,row in prepared:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with src.open("rb") as inp,dest.open("xb") as out:shutil.copyfileobj(inp,out,65536)
                    created.append(dest)
                    if sha_file(dest)!=row["sha256"]:raise ValueError("Artifact copied incorrectly.")
                for _,_,row in prepared:self.records[row["path"]]=row
                self.persist()
                return [dict(r) for _,_,r in prepared]
            except Exception:
                for _,_,row in prepared:self.records.pop(row["path"],None)
                for dest in created:dest.unlink(missing_ok=True)
                raise
    def discard(self,path):
        with self.lock:
            f,r=self.get(path)
            if r["saved"]:raise ValueError("Saved project files cannot be discarded here.")
            self.records.pop(path)
            try:self.persist()
            except Exception:self.records[path]=r;raise
            f.unlink()
    def save(self,path,root,bridge=None,destination=None):
        with self.lock:
            f,r=self.get(path)
            if r["saved"]:return r
            if r.get("duplicate_of"):raise ValueError("Unchanged input already in project: "+r["duplicate_of"])
            target_name=destination if destination is not None else r.get("destination",path.removeprefix("artifacts/"))
            if not valid_name(target_name,native=True):raise ValueError("Invalid project output path.")
            if bridge is not None:
                bridge.writeArtifact(target_name,str(f),r["sha256"],r["bytes"])
            else:
                root=Path(root).resolve();target=root/target_name
                if target.resolve()!=target or not target.is_relative_to(root):raise ValueError("Unsafe output destination.")
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.parent.resolve()!=target.parent:raise ValueError("Unsafe destination parent.")
                created=False
                try:
                    with f.open("rb") as inp,target.open("xb") as out:
                        created=True;shutil.copyfileobj(inp,out,65536)
                    if sha_file(target)!=r["sha256"]:raise ValueError("Saved artifact checksum mismatch.")
                except Exception:
                    if created:target.unlink(missing_ok=True)
                    raise
            self.records[path].update(saved=True,destination=target_name)
            self.persist()
            return dict(self.records[path])
