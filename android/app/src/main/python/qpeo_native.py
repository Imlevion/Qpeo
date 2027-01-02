"""Loopback-only authenticated transport to an explicitly trusted local companion."""
import os,base64,hashlib,hmac,http.client,json,re,secrets,tempfile,threading,time,shutil,stat
from pathlib import Path
from qpeo_artifacts import valid_name
from qpeo_assets import AssetSnapshotError,valid_asset,NATIVE_ASSET

PORT=38741
CHUNK=49152
def valid_pairing(key):
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",key):raise ValueError("Invalid companion pairing key.")
    return key

def open_asset(cache,asset_root,name):
    # Android can expose the same trusted cache through different paths.
    # Resolve only the cache, then walk the snapshot without following links.
    if not valid_asset(name,native=True):raise AssetSnapshotError("Invalid project asset name.")
    root=Path(asset_root)
    base=Path(cache or tempfile.gettempdir()).resolve()
    if not root.name.startswith("qpeo-viewport-assets-") or root.parent.resolve()!=base:
        raise AssetSnapshotError("Unexpected asset cache location.")
    flags=os.O_RDONLY|os.O_NOFOLLOW
    directory=os.open(base,flags|os.O_DIRECTORY)
    try:
        for part in (root.name,*name.split("/")[:-1]):
            child=os.open(part,flags|os.O_DIRECTORY,dir_fd=directory)
            os.close(directory)
            directory=child
        fd=os.open(name.split("/")[-1],flags|os.O_NONBLOCK,dir_fd=directory)
    finally:os.close(directory)
    return os.fdopen(fd,"rb")

class CompanionRejected(ValueError):
    def __init__(self,status):
        self.status=status
        self.code={403:"runtime_auth",429:"runtime_busy"}.get(status,"runtime_http")
        self.hint={403:"Check Qpeo Runtime pairing on this phone. Do not rerun automatically.",
                   429:"Local Runtime is busy. Check existing jobs before resubmitting."}.get(status,"Check Qpeo Runtime on this phone.")
        super().__init__(f"Local Runtime HTTP {status}. {self.hint}")

class NativeBridge:
    def __init__(self,config,cache=None):
        self.config=config;self.cache=cache;self.outputs={};self.lock=threading.RLock()
    def send(self,op,**args):
        for attempt in range(4):
            try:return self._send(op,**args)
            except CompanionRejected as exc:
                # Only retry a busy read. Never replay a start, write or cancel.
                if exc.status!=429 or op not in ("poll","read","capabilities") or attempt==3:raise
                time.sleep(.25*2**attempt)
    def _send(self,op,**args):
        key=valid_pairing(self.config())
        connection=http.client.HTTPConnection("127.0.0.1",PORT,timeout=35)
        try:
            body=json.dumps({"op":op,**args},separators=(",",":")).encode()
            if len(body)>100000:raise ValueError("Companion request too large.")
            nonce=secrets.token_hex(16);timestamp=str(int(time.time()));signed=(timestamp+"."+nonce+".").encode()+body
            mac=hmac.new(key.encode(),signed,hashlib.sha256).hexdigest()
            connection.request("POST","/v1",body,{"X-Qpeo-Nonce":nonce,"X-Qpeo-Time":timestamp,"X-Qpeo-Proof":mac,"Content-Type":"application/json"})
            response=connection.getresponse()
            if response.status!=200:raise CompanionRejected(response.status)
            raw=response.read(100001)
            if len(raw)>100000:raise ValueError("Companion response too large.")
            proof=hmac.new(key.encode(),(nonce+".response.").encode()+raw,hashlib.sha256).hexdigest()
            if not hmac.compare_digest(response.getheader("X-Qpeo-Proof",""),proof):raise ValueError("Companion identity verification failed.")
            result=json.loads(raw)
            if not isinstance(result,dict) or result.get("error"):raise ValueError(str(result.get("error","Invalid response"))[:180])
            return result
        except (OSError,http.client.HTTPException):raise ValueError("Local companion offline; start it on this phone.") from None
        finally:connection.close()
    def capabilities(self):
        result=self.send("capabilities")
        if result.get("protocol")!="qpeo-native-v1" or result.get("execution") is not True:raise ValueError("Incompatible companion.")
        return result
    def upload(self,workspace,job,files,asset_root=None,assets=()):
        scope={"workspace":workspace,"job":job}
        self.send("begin",**scope)
        try:
            def put(path,data,sha):
                if hashlib.sha256(data).hexdigest()!=sha:raise ValueError("Input checksum mismatch.")
                for offset in range(0,max(1,len(data)),CHUNK):
                    chunk=data[offset:offset+CHUNK]
                    r=self.send("put",**scope,path=path,size=len(data),sha256=sha,offset=offset,data=base64.b64encode(chunk).decode())
                    if r.get("offset")!=offset+len(chunk):raise ValueError("Input transfer failed.")
            for f in files:put(f["path"],base64.b64decode(f["data"],validate=True),f["sha256"])
            for name in assets:
                try:
                    with open_asset(self.cache,asset_root,name) as f:
                        st=os.fstat(f.fileno())
                        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
                            raise AssetSnapshotError(f"Linked or non-regular asset: {name}")
                        size=st.st_size
                        if not 0<size<=NATIVE_ASSET:raise AssetSnapshotError(f"Empty or oversized asset ({size} bytes): {name}")
                        sha=hashlib.file_digest(f,"sha256").hexdigest()
                        f.seek(0)
                        for offset in range(0,size,CHUNK):
                            chunk=f.read(min(CHUNK,size-offset))
                            if len(chunk)!=min(CHUNK,size-offset):raise AssetSnapshotError(f"Asset changed: {name}")
                            r=self.send("put",**scope,path=name,size=size,sha256=sha,offset=offset,data=base64.b64encode(chunk).decode())
                            if r.get("offset")!=offset+len(chunk):raise ValueError("Input transfer failed.")
                except FileNotFoundError:raise AssetSnapshotError(f"Asset cache file missing: {name}") from None
                except OSError as exc:raise AssetSnapshotError(f"Cannot open cached asset (errno {exc.errno}): {name}") from None
        except BaseException:
            try:self.send("release",**scope)
            except Exception:pass
            raise
    def pull(self,workspace,job,manifest):
        if not re.fullmatch(r"[0-9a-f]{16,32}",workspace) or not re.fullmatch(r"[0-9a-f]{16,32}",job):raise ValueError("Invalid native output identity.")
        if not isinstance(manifest,list) or len(manifest)>8:raise ValueError("Invalid native output manifest.")
        cache=Path(self.cache or tempfile.gettempdir()).resolve()
        directory=cache/("qpeo-runtime-output-"+workspace+"-"+job)
        # The same authenticated job and manifest may continue an interrupted
        # download at the last durable byte; a different manifest cannot reuse it.
        rows=[];total=0;names=set();identity=[]
        for row in manifest:
            name,size,h=row.get("name"),row.get("bytes"),row.get("sha256")
            if not valid_name(name,native=True) or name in names or type(size) is not int or not 0<size<=128*1024*1024 or not isinstance(h,str) or not re.fullmatch("[a-f0-9]{64}",h):raise ValueError("Invalid native artifact.")
            total+=size;names.add(name)
            if total>256*1024*1024:raise ValueError("Output storage budget exceeded.")
            identity.append({"name":name,"bytes":size,"sha256":h})
        if directory.exists() and (directory.resolve()!=directory or not directory.is_dir()):raise ValueError("Unsafe output cache.")
        directory.mkdir(mode=0o700,exist_ok=True)
        index=directory/".resume.json"
        old=None
        if index.exists() and not index.is_symlink() and index.stat().st_size<65536:
            try:old=json.loads(index.read_text())
            except (ValueError,OSError):pass
        if old!=identity:
            shutil.rmtree(directory);directory.mkdir(mode=0o700)
            from qpeo_drafts import atomic_json
            atomic_json(index,identity)
        with self.lock:self.outputs[job]=directory
        try:
            for i,row in enumerate(identity):
                name,size,h=row["name"],row["bytes"],row["sha256"]
                path=directory/("part-"+str(i));digest=hashlib.sha256();offset=0
                if path.is_symlink():raise ValueError("Unsafe partial output.")
                if path.exists():
                    st=path.lstat()
                    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>size:raise ValueError("Unsafe partial output.")
                    with path.open("rb") as f:
                        while block:=f.read(65536):digest.update(block);offset+=len(block)
                if shutil.disk_usage(directory).free<size-offset+64*1024*1024:raise ValueError("Output storage budget exceeded.")
                with path.open("ab" if offset else "wb") as f:
                    while offset<size:
                        for attempt in range(3):
                            try:
                                result=self.send("read",workspace=workspace,job=job,name=name,offset=offset)
                                break
                            except ValueError as exc:
                                if str(exc)!="Local companion offline; start it on this phone." or attempt==2:raise
                                time.sleep(.2*(attempt+1))
                        data=base64.b64decode(result["data"],validate=True)
                        if len(data)!=min(CHUNK,size-offset):raise ValueError("Native artifact chunk mismatch.")
                        f.write(data);digest.update(data);offset+=len(data)
                        # Bound crash loss without forcing an fsync for every 48 KiB read.
                        if offset% (CHUNK*16)==0:f.flush()
                    f.flush();__import__("os").fsync(f.fileno())
                if digest.hexdigest()!=h:
                    path.unlink(missing_ok=True);raise ValueError("Native artifact integrity failure.")
                rows.append({**row,"local_path":str(path)})
            return rows
        except BaseException:
            # A process interruption leaves only private, untrusted partial bytes;
            # the next poll must still validate the manifest and whole-file digest.
            raise
    def release_local(self,job):
        with self.lock:p=self.outputs.pop(job,None)
        if p:shutil.rmtree(p,ignore_errors=True)
    def request(self,body):
        body=dict(body);op=body.pop("op");workspace=body["workspace"];job=body.get("job")
        if op=="start":
            self.upload(workspace,job,body["files"],body.get("asset_root"),body.get("assets",[]))
            try:return self.send("start",workspace=workspace,job=job,script=body["script"],seconds=body["seconds"],outputs=body["outputs"],collect_video=body.get("collect_video",False),frame_path=body.get("frame_path"))
            except BaseException:
                try:self.send("release",workspace=workspace,job=job)
                except Exception:pass
                raise
        if op=="poll":
            r=self.send("poll",**body)
            if not r.get("pending") and r.get("artifacts"):r["artifacts"]=self.pull(workspace,job,r["artifacts"])
            return r
        if op=="release_outputs":
            self.release_local(job);return self.send("release",**body)
        if op=="close":
            with self.lock:jobs=list(self.outputs)
            for j in jobs:self.release_local(j)
            return self.send("close_workspace",workspace=workspace,job="0000000000000000")
        return self.send(op,**body)

class NativeVisual:
    def __init__(self,bridge):self.bridge=bridge;self.job=None;self.revision=None
    def request(self,body):
        a=dict(body);op=a.pop("op");workspace=a.pop("workspace")
        if op=="open":
            import secrets
            self.job=secrets.token_hex(8);self.revision=a["revision"]
            try:
                self.bridge.upload(workspace,self.job,a["files"],a.get("asset_root"),a.get("assets",[]))
                self.bridge.send("visual_open",workspace=workspace,job=self.job,script=a["script"],seconds=a.get("seconds",900),width=a["width"],height=a["height"])
            except BaseException:
                self.request({"op":"close","workspace":workspace});raise
            return {"phase":"running","engine":"native"}
        if op=="close":
            j=self.job;self.job=None
            if j:
                self.bridge.release_local(j)
                try:self.bridge.send("release",workspace=workspace,job=j)
                except Exception:pass
            return {"phase":"closed"}
        if not self.job:raise ValueError("Native viewport closed.")
        scope={"workspace":workspace,"job":self.job}
        if op in ("observe","peek"):return self.bridge.send(op,**scope)
        if op=="status":return self.bridge.send("status",**scope)
        if op=="input":return self.bridge.send("input",**scope,**{k:v for k,v in a.items() if k!="revision"})
        if op=="export":
            self.pending=self.bridge.send("export",**scope,outputs=a["outputs"])["artifacts"];return {"pending":True}
        if op=="export_poll":return {"artifacts":self.bridge.pull(workspace,self.job,self.pending)}
        if op=="export_release":self.bridge.release_local(self.job);self.pending=[];return {"ok":True}
        raise ValueError("Unknown native viewport operation.")
