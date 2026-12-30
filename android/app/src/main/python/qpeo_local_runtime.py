"""Local-first runtime manager. Local scripts execute in a WebView Worker, not the app UID."""
import base64,hashlib,json,re,secrets,threading,time
from qpeo_external import ExternalRuntime,valid_render_path,MAX_JOBS,MAX_SCRIPT
from qpeo_viewport import Viewport

class LocalRuntime(ExternalRuntime):
    def __init__(self,project,request,configured,secret_guard,viewport_request=None,assets=None):
        super().__init__(project,request,configured,secret_guard)
        self.viewport=Viewport(self,viewport_request,assets)
    def status(self):
        return {**super().status(),"mode":"local","engines":["python","javascript"],"cloud_compute":False,"viewport_adapters":["webview"] if self.viewport.request else [],"viewport_on_demand":True}
    def enable(self,value):
        if value and not self.configured():raise ValueError("Local runtime unavailable on this device.")
        super().enable(value)
    def close(self):
        self.viewport.close()
        super().close()
        try:self.request({"op":"close","workspace":self.workspace})
        except Exception:pass
    def parse_run(self,args):
        if set(args)-{"script","seconds","engine","packages","frame_path"}:raise ValueError("Invalid local runtime arguments.")
        script=args.get("script")
        if not isinstance(script,str) or not script.strip() or "\x00" in script or len(script.encode())>MAX_SCRIPT:raise ValueError("Invalid script.")
        engine=args.get("engine","python")
        if engine not in ("python","javascript"):raise ValueError("Local engines: python or javascript; no native shell.")
        seconds=args.get("seconds",120)
        if type(seconds) is not int or not 10<=seconds<=300:raise ValueError("Local runtime seconds must be 10–300.")
        packages=args.get("packages",[])
        if not isinstance(packages,list) or len(packages)>12 or any(not isinstance(p,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,60}",p) for p in packages):raise ValueError("Use supported Pyodide package names.")
        if engine=="javascript" and packages:raise ValueError("Python packages require engine python.")
        frame=args.get("frame_path","renders/frame.png")
        if not valid_render_path(frame):raise ValueError("Invalid render path.")
        return script,seconds,engine,packages,frame
    def operation(self,name,args):
        if not isinstance(args,dict):raise ValueError("Invalid runtime arguments.")
        if name.startswith("viewport_"):
            with self.lock:return self.viewport.operation(name,args)
        if name!="runtime_run":return super().operation(name,args)
        with self.lock:
            if not self.enabled:raise ValueError("Enable local runtime for this project in Qpeo.")
            if self.current and self.jobs[self.current]["status"]=="pending":raise ValueError("A runtime job is active; poll or cancel first.")
            script,seconds,engine,packages,frame=self.parse_run(args)
            files,digest,revision=self.snapshot()
            while len(self.jobs)>=MAX_JOBS:self.jobs.pop(next(iter(self.jobs)))
            jid=secrets.token_hex(8);job={"status":"pending","cancel":threading.Event(),"result":None}
            self.jobs[jid]=job;self.current=jid;self.frame=None;self.last_run_revision=None;self.last_render_job=None
            threading.Thread(target=self._worker,args=(jid,job,name,(files,revision,script,seconds,engine,packages,frame)),daemon=True).start()
            return self._text({"job":jid,"status":"pending","mode":"local","next":"runtime_poll"})
    def _worker(self,jid,job,name,payload):
        cancel=job["cancel"];result=None
        try:
            if cancel.is_set():raise ValueError("Cancelled")
            if name=="runtime_run":
                files,revision,script,seconds,engine,packages,frame_path=payload
                reply=self.request({"op":"start","workspace":self.workspace,"job":jid,"files":files,"script":script,"engine":engine,"packages":packages,"seconds":seconds,"frame_path":frame_path})
                deadline=time.monotonic()+seconds+10
                while reply.get("pending"):
                    if cancel.wait(.4) or time.monotonic()>deadline:
                        self.request({"op":"cancel","workspace":self.workspace,"job":jid})
                        raise ValueError("Cancelled or local runtime timeout")
                    reply=self.request({"op":"poll","workspace":self.workspace,"job":jid})
                if reply.get("error"):raise ValueError(str(reply["error"])[:180])
                if type(reply.get("exit_code")) is not int:raise ValueError("Invalid local runtime result")
                frame=None;data=reply.get("frame")
                if isinstance(data,str) and len(data)<=56000:
                    raw=base64.b64decode(data,validate=True)
                    if 4<=len(raw)<=42000 and raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
                        frame={"content":[{"type":"text","text":json.dumps({"origin":"local_runtime","path":frame_path,"source_revision":revision,"render_job":jid,"frame_sha256":hashlib.sha256(raw).hexdigest()},separators=(",",":"))},{"type":"image","mimeType":"image/jpeg","data":data}],"isError":False}
                with self.lock:
                    self.last_run_revision=revision;self.last_render_job=jid;self.frame=frame if self.enabled and not cancel.is_set() else None
                result=self._text({"job":jid,"status":"done","exit_code":reply["exit_code"],"output":str(reply.get("output",""))[:12000],"source_revision":revision,"runtime":"local","engine":engine,"frame_available":frame is not None},reply["exit_code"]!=0)
            else:
                path,revision,render_job=payload
                with self.lock:frame=self.frame
                if not frame:raise ValueError("No render from latest run. Write a real image to the selected frame_path.")
                meta=json.loads(frame["content"][0]["text"])
                if meta["path"]!=path or meta["render_job"]!=render_job:raise ValueError("Image not found in latest run.")
                meta.update(job=jid,status="done",current_revision=self.project.preview_revision,stale=revision!=self.project.preview_revision)
                result={**frame,"content":[{"type":"text","text":json.dumps(meta,separators=(",",":"))},frame["content"][1]]}
        except Exception as exc:result=self._text({"job":jid,"status":"error","error":str(exc)[:180]},True)
        with self.lock:
            if cancel.is_set():result=self._text({"job":jid,"status":"cancelled"},True)
            job["result"]=result;job["status"]="cancelled" if cancel.is_set() else "done"

class RuntimeManager:
    def __init__(self,local,cloud):
        self.local=local;self.cloud=cloud;self.active=local
        self.viewport_capable=bool(local.viewport.request)
    @property
    def frame(self):return self.active.frame
    @property
    def lock(self):return self.active.lock
    @property
    def enabled(self):return self.active.enabled
    def status(self):
        return {**self.active.status(),"mode":"local" if self.active is self.local else "cloud",
                "local_available":bool(self.local.configured()),"cloud_configured":bool(self.cloud.configured())}
    def enable(self,value,mode="local"):
        if mode not in ("local","cloud"):raise ValueError("Invalid runtime mode.")
        if not value:self.active.close();return
        target=self.local if mode=="local" else self.cloud
        if target is not self.active:self.active.close()
        target.enable(True);self.active=target
    def close(self):self.local.close();self.cloud.close()
    def operation(self,name,args):
        if name=="runtime_status" and not args:return self.active._text(self.status())
        if name.startswith("viewport_") and self.active is not self.local:raise ValueError("Interactive viewport requires local runtime.")
        # No implicit cloud fallback; user must explicitly select cloud in the app.
        return self.active.operation(name,args)
