"""Opt-in external execution for one Android workspace; no Android shell."""
import base64
import hashlib
import json
import re
import secrets
import threading
import time

MAX_SNAPSHOT=4*1024*1024
MAX_FILES=1000
MAX_SCRIPT=48000
MAX_JOBS=8

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")

def valid_endpoint(url):
    if not isinstance(url,str) or not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{1,180}\.modal\.run/?",url):
        raise ValueError("Use your deployed HTTPS Modal runner URL.")
    return url.rstrip("/")+"/"

def valid_key(key):
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9._~-]{40,512}",key):
        raise ValueError("Invalid runner access key.")
    return key

def valid_render_path(path):
    if not isinstance(path,str) or len(path)>240 or "\\" in path:return False
    parts=path.split("/")
    return len(parts)>1 and parts[0]=="renders" and all(p and not p.startswith(".") and p.isprintable() for p in parts) and bool(re.search(r"\.(png|jpe?g|webp)$",path,re.I))

class ExternalRuntime:
    def __init__(self,project,request,configured,secret_guard):
        self.project=project;self.request=request;self.configured=configured;self.secret_guard=secret_guard
        self.lock=threading.RLock();self.enabled=False;self.workspace=secrets.token_hex(16)
        self.jobs={};self.current=None;self.synced=None;self.checked=False;self.last_run_revision=None;self.last_render_job=None;self.frame=None
    def status(self):
        with self.lock:
            job=self.jobs.get(self.current,{})
            return {"configured":bool(self.configured()),"enabled":self.enabled,"state":job.get("status","idle"),
                    "job":self.current,"last_run_revision":self.last_run_revision,"frame":self.frame is not None}
    def enable(self,value):
        with self.lock:
            if value:
                if not self.configured():raise ValueError("Configure the external runtime in Qpeo Settings first.")
                self.enabled=True
            else:
                self.enabled=False
                if self.current in self.jobs:self.jobs[self.current]["cancel"].set()
                self.frame=None
    def close(self):self.enable(False)
    def snapshot(self):
        files=[];total=0
        for name in sorted(self.project.baseline):
            if len(files)>=MAX_FILES:raise ValueError("Runtime snapshot exceeds 1000 selected files.")
            if any(p.startswith(".") or not p.isprintable() or re.search(r"(?i)(credential|secret|password|token|private[_-]?key)",p) for p in name.split("/")):raise ValueError("Private path cannot be uploaded.")
            raw,txt=self.project.e.data(self.project.e.path(name))
            self.secret_guard(txt);total+=len(raw)
            if total>MAX_SNAPSHOT:raise ValueError("Runtime snapshot exceeds 4 MiB; select a smaller source set.")
            files.append({"path":name,"data":base64.b64encode(raw).decode("ascii"),"sha256":hashlib.sha256(raw).hexdigest()})
        return files,hashlib.sha256(canonical(files)).hexdigest(),self.project.preview_revision
    def _text(self,value,error=False):
        return {"content":[{"type":"text","text":json.dumps(value,ensure_ascii=False,separators=(",",":"))}],"isError":error}
    def operation(self,name,args):
        if not isinstance(args,dict):raise ValueError("Invalid runtime arguments.")
        with self.lock:
            if name=="runtime_status":
                if args:raise ValueError("runtime_status takes no arguments.")
                return self._text(self.status())
            if not self.enabled:raise ValueError("Ask the user to enable External runtime for this project in Qpeo.")
            if name in ("runtime_poll","runtime_cancel"):
                if set(args)!={"job"} or not isinstance(args["job"],str) or args["job"] not in self.jobs:raise ValueError("Unknown runtime job.")
                job=self.jobs[args["job"]]
                if name=="runtime_cancel":
                    job["cancel"].set()
                    return self._text({"job":args["job"],"status":"cancelling" if job["status"]=="pending" else job["status"]})
                if job["status"]=="pending":return self._text({"job":args["job"],"status":"pending"})
                result=job["result"]
                if len(result.get("content",[]))==2 and result["content"][1].get("type")=="image":
                    meta=json.loads(result["content"][0]["text"])
                    meta.update(current_revision=self.project.preview_revision,stale=meta["source_revision"]!=self.project.preview_revision)
                    return {**result,"content":[{"type":"text","text":json.dumps(meta,separators=(",",":"))},result["content"][1]]}
                return result
            if self.current and self.jobs[self.current]["status"]=="pending":raise ValueError("A runtime job is active; poll or cancel it first.")
            if name=="runtime_run":
                if set(args)-{"script","seconds"} or not isinstance(args.get("script"),str) or not args["script"].strip() or "\x00" in args["script"] or len(args["script"].encode())>MAX_SCRIPT:raise ValueError("Invalid runtime script.")
                seconds=args.get("seconds",120)
                if type(seconds) is not int or not 60<=seconds<=900:raise ValueError("Runtime seconds must be 60–900.")
                files,digest,revision=self.snapshot()
                payload=(files,digest,revision,args["script"],seconds)
            elif name=="runtime_preview":
                if set(args)!={"path"} or not valid_render_path(args["path"]):raise ValueError("Choose a real image under renders/.")
                if self.last_run_revision is None:raise ValueError("Run a renderer first.")
                payload=(args["path"],self.last_run_revision,self.last_render_job)
            else:raise ValueError("Unknown runtime operation.")
            while len(self.jobs)>=MAX_JOBS:
                oldest=next(iter(self.jobs));self.jobs.pop(oldest)
            jid=secrets.token_hex(8);job={"status":"pending","cancel":threading.Event(),"result":None}
            self.jobs[jid]=job;self.current=jid
            threading.Thread(target=self._worker,args=(jid,job,name,payload),daemon=True,name="qpeo-runtime-job").start()
            return self._text({"job":jid,"status":"pending","next":"runtime_poll"})
    def _send(self,body):
        # Request implementation is native HTTPS or an injected test double. No credential reaches MCP.
        result=self.request({**body,"workspace":self.workspace})
        if not isinstance(result,dict):raise ValueError("Invalid runtime response.")
        if result.get("error"):raise ValueError("External runtime: "+str(result["error"])[:80])
        return result
    def _worker(self,jid,job,name,payload):
        cancel=job["cancel"];ticket=None;result=None
        try:
            if cancel.is_set():raise ValueError("Cancelled.")
            if name=="runtime_run":
                files,digest,revision,script,seconds=payload
                if not self.checked:
                    caps=self._send({"op":"capabilities"})
                    if caps.get("protocol")!="qpeo-runtime-v1" or not {"sync","start","poll","cancel","preview"}.issubset(set(caps.get("operations",[]))):
                        raise ValueError("Runner must be updated to the Android-compatible runtime protocol.")
                    self.checked=True
                if digest!=self.synced:
                    ack=self._send({"op":"sync","files":files,"snapshot_sha256":digest})
                    if ack.get("snapshot_sha256")!=digest or ack.get("files")!=len(files):raise ValueError("Runtime source synchronization not verified.")
                    self.synced=digest
                if cancel.is_set():raise ValueError("Cancelled.")
                prefix='set -e\ncd /work/project\nexport QPEO_PROJECT=/work/project QPEO_RENDER_DIR=/work/renders/'+jid+'\nmkdir -p "$QPEO_RENDER_DIR"\nset +e\n'
                if len((prefix+script).encode())>MAX_SCRIPT:raise ValueError("Script exceeds runner limit after setup.")
                reply=self._send({"op":"start","script":prefix+script,"seconds":seconds})
                deadline=time.monotonic()+seconds+90
                while reply.get("pending"):
                    ticket=reply.get("ticket")
                    if not isinstance(ticket,dict):raise ValueError("Invalid runtime ticket.")
                    if cancel.wait(.5) or time.monotonic()>deadline:
                        try:self._send({"op":"cancel","ticket":ticket})
                        except Exception:pass
                        raise ValueError("Cancelled or timed out.")
                    reply=self._send({"op":"poll","ticket":ticket})
                if cancel.is_set():raise ValueError("Cancelled.")
                if type(reply.get("exit_code")) is not int:raise ValueError("Invalid runtime completion.")
                with self.lock:
                    self.last_run_revision=revision;self.last_render_job=jid;self.frame=None
                result=self._text({"job":jid,"status":"done","exit_code":reply["exit_code"],"output":str(reply.get("output",""))[:12000],"truncated":bool(reply.get("truncated")),"source_revision":revision,"runtime":"external"},reply["exit_code"]!=0)
            else:
                path,revision,render_job=payload
                remote_path="renders/"+render_job+"/"+path.removeprefix("renders/")
                reply=self._send({"op":"preview","path":remote_path})
                blocks=reply.get("content",[])
                if reply.get("isError") or len(blocks)!=2 or blocks[0].get("type")!="text" or blocks[1].get("type")!="image" or blocks[1].get("mimeType")!="image/jpeg":raise ValueError("Runtime has no verified image frame.")
                data=blocks[1].get("data","")
                if not isinstance(data,str) or len(data)>56000:raise ValueError("Runtime frame exceeds budget.")
                raw=base64.b64decode(data,validate=True)
                meta=json.loads(blocks[0]["text"])
                if len(raw)>42000 or not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9") or meta.get("frame_sha256")!=hashlib.sha256(raw).hexdigest() or meta.get("path")!=remote_path:raise ValueError("Runtime image integrity check failed.")
                meta.update(path=path,render_job=render_job,job=jid,status="done",source_revision=revision,current_revision=self.project.preview_revision,stale=revision!=self.project.preview_revision)
                frame={"content":[{"type":"text","text":json.dumps(meta,separators=(",",":"))},blocks[1]],"isError":False}
                with self.lock:
                    if self.enabled and not cancel.is_set():self.frame=frame
                result=frame
        except Exception as exc:
            result=self._text({"job":jid,"status":"error","error":str(exc)[:180]},True)
        with self.lock:
            if cancel.is_set():result=self._text({"job":jid,"status":"cancelled"},True)
            job["result"]=result;job["status"]="cancelled" if cancel.is_set() else "done"
