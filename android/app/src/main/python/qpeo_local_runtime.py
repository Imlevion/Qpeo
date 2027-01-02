"""Local-first runtime manager. Local scripts execute in a WebView Worker, not the app UID."""
import base64,hashlib,json,re,secrets,threading,time
from pathlib import Path
from qpeo_native import CompanionRejected
from qpeo_joblog import capture,page,path_for
from qpeo_drafts import atomic_json
from qpeo_external import ExternalRuntime,valid_render_path,MAX_JOBS,MAX_SCRIPT
from qpeo_viewport import Viewport
from qpeo_artifacts import valid_name
from qpeo_assets import AssetSnapshotError

class LocalRuntime(ExternalRuntime):
    def __init__(self,project,request,configured,secret_guard,viewport_request=None,assets=None,vault=None,native=None,journal=None):
        super().__init__(project,request,configured,secret_guard)
        self.assets=assets;self.vault=vault;self.native=native;self.native_enabled=False
        self.journal=Path(journal) if journal else None
        self.recovery=None;self.recoveries={};self.resources=None;self.receipts={}
        self.changed=threading.Condition(self.lock)
        if self.journal and self.journal.exists():
            if self.journal.is_symlink() or self.journal.stat().st_size>2*1024*1024:raise ValueError("Invalid runtime job journal.")
            saved=json.loads(self.journal.read_text())
            for row in saved.get("receipts",[])+saved.get("other_pending",[])+[saved]:
                if not re.fullmatch("[0-9a-f]{32}",row["workspace"]) or row["workspace"]!=saved["workspace"] or not re.fullmatch("[0-9a-f]{16}",row["job"]):raise ValueError("Invalid native job ID.")
                self.workspace=row["workspace"]
                if row.get("state")=="pending":
                    if not isinstance(row.get("outputs"),list) or any(not valid_name(n,native=True) for n in row["outputs"]):raise ValueError("Invalid native recovery outputs.")
                    self.recoveries[row["job"]]={k:v for k,v in row.items() if k not in ("other_pending","receipts")}
                elif row.get("state") in ("done","cancelled","error"):
                    self.current=row["job"]
                    self.receipts[self.current]={k:v for k,v in row.items() if k not in ("other_pending","receipts")}
                    self.jobs[self.current]={"outputs":[r["path"].removeprefix("artifacts/") for r in json.loads(row["result"]["content"][0]["text"]).get("artifacts",[])],"status":row["state"],"cancel":threading.Event(),"result":row["result"]}
            self.recovery=next(iter(self.recoveries.values()),None)
        self.records=dict(self.recoveries)
        # Drop orphan logs left by expired job history when reopening a draft.
        for old in self.project.e.logs.glob("????????????????.gz"):
            if old.stem not in self.jobs and old.stem not in self.recoveries:old.unlink(missing_ok=True)
        self.viewport=Viewport(self,viewport_request,assets)
        if native:
            from qpeo_native import NativeVisual
            self.viewport.native_request=NativeVisual(native).request
    def capacity(self):
        if self.resources is None:return 3
        try:
            info=self.resources()
            if info["low"] or info["cores"]<2 or info["available"]<1024:return 1
            return 3 if info["cores"]>=4 and info["available"]>=2304 else 2
        except Exception:return 1
    def pending(self):
        return {k:j for k,j in self.jobs.items() if j["status"]=="pending"}
    def reserve(self):
        while len(self.jobs)>=MAX_JOBS:
            old=next((k for k,j in self.jobs.items() if j["status"]!="pending"),None)
            if old is None:raise ValueError("Job history full")
            self.jobs.pop(old)
            self.receipts.pop(old,None)
            path_for(self.project,old).unlink(missing_ok=True)
    def status(self):
        with self.lock:
            base=super().status()
            running=self.pending()
            if running:base.update(state="pending",job=next(iter(running)))
            base.update(recent_jobs=list(self.receipts),active_jobs=[{"job":k,"engine":j["engine"],"phase":j.get("phase","running")} for k,j in running.items()],max_parallel=self.capacity())
        return {**base,"mode":"local","engines":["python","javascript"]+(["native"] if self.native_enabled else []),"cloud_compute":False,"viewport_adapters":(["webview"] if self.viewport.web_request else [])+(["native"] if self.native_enabled else []),"viewport_on_demand":True,"artifact_exchange":self.vault is not None,"native_configured":bool(self.native and self.native.config()),"native_enabled":self.native_enabled,"recoverable_native_job":self.recovery["job"] if self.recovery else None}
    def enable(self,value):
        if value and not self.configured():raise ValueError("Local runtime unavailable on this device.")
        super().enable(value)
    def _journal(self,row):
        if not self.journal:return
        with self.lock:
            rows=dict(self.records);rows.pop(row["job"],None)
            if row["state"]!="pending":
                self.receipts[row["job"]]=row
                while len(self.receipts)+len(rows)>MAX_JOBS:self.receipts.pop(next(iter(self.receipts)))
            else:
                while len(self.receipts)+len(rows)>=MAX_JOBS:self.receipts.pop(next(iter(self.receipts)))
            atomic_json(self.journal,{**row,"other_pending":list(rows.values()),
                "receipts":[v for k,v in self.receipts.items() if k!=row["job"]]})
            if row["state"]=="pending":rows[row["job"]]=row
            self.records=rows
    def _pending_native(self,jid,revision,seconds,frame,outputs):
        row={"workspace":self.workspace,"job":jid,"state":"pending","revision":revision,
             "deadline":time.time()+seconds+20 if seconds else 0,"frame":frame,"outputs":outputs}
        self._journal(row)
    def recover_native(self):
        # Explicit owner native enable is required. Never replay the old script.
        with self.lock:
            for jid,row in self.recoveries.items():
                self.reserve()
                job={"status":"pending","phase":"running","metrics":{},"engine":"native","outputs":row["outputs"],"cancel":threading.Event(),"result":None}
                self.jobs[jid]=job;self.current=jid
                threading.Thread(target=self._worker,args=(jid,job,"native_recover",row),daemon=True).start()
            self.recoveries.clear();self.recovery=None
    def close(self):
        with self.lock:
            for job in self.pending().values():job["cancel"].set()
        self.viewport.close()
        self.blender_target=None
        super().close()
        if self.native_enabled:
            self.native_enabled=False
            try:self.native.request({"op":"close","workspace":self.workspace})
            except Exception:pass
        try:self.request({"op":"close","workspace":self.workspace})
        except Exception:pass
    def parse_run(self,args):
        if set(args)-{"script","seconds","engine","packages","frame_path","assets","outputs","depends_on","workload","frame_total"}:raise ValueError("Invalid local runtime arguments.")
        script=args.get("script")
        if not isinstance(script,str) or not script.strip() or "\x00" in script or len(script.encode())>MAX_SCRIPT:raise ValueError("Invalid script.")
        engine=args.get("engine","python")
        if engine not in ("python","javascript","native"):raise ValueError("Unknown runtime engine.")
        if engine=="native" and not self.native_enabled:raise ValueError("Owner must explicitly enable trusted local companion.")
        seconds=args.get("seconds",120)
        if type(seconds) is not int or not (10<=seconds<=(86400 if engine=="native" else 300) or (engine=="native" and seconds==0)):raise ValueError("Duration exceeds adapter limits: 10–300 seconds WASM/JS; 10–86400 native or 0 until cancelled.")
        packages=args.get("packages",[])
        if not isinstance(packages,list) or len(packages)>12 or any(not isinstance(p,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,60}",p) for p in packages):raise ValueError("Use supported Pyodide package names.")
        if engine!="python" and packages:raise ValueError("Python packages require engine python.")
        frame=args.get("frame_path","renders/frame.png")
        if not valid_render_path(frame):raise ValueError("Invalid render path.")
        assets=args.get("assets",[]);outputs=args.get("outputs",[])
        if not isinstance(assets,list) or len(assets)>128 or any(not isinstance(p,str) for p in assets):raise ValueError("Invalid asset input list.")
        if not isinstance(outputs,list) or len(outputs)>8 or any(not valid_name(n,engine=="native") for n in outputs) or len(set(outputs))!=len(outputs):raise ValueError("Invalid or duplicate output names.")
        if outputs and (not self.vault or not self.project.write_enabled):raise ValueError("Artifact staging requires a writable workspace.")
        if outputs and any("artifacts/"+n in self.vault.records or "artifacts/"+n in self.project.baseline for n in outputs):raise ValueError("Already staged; choose a new output name.")
        if assets and not self.assets:raise ValueError("Asset input adapter unavailable.")
        return script,seconds,engine,packages,frame,assets,outputs
    def operation(self,name,args):
        if not isinstance(args,dict):raise ValueError("Invalid runtime arguments.")
        if name=="env_snapshot":
            if set(args)-{"refresh","checks"} or type(args.get("refresh",False))!=bool:raise ValueError("env_snapshot accepts checks and refresh boolean")
            if not self.enabled or not self.native_enabled:raise ValueError("Enable native Linux for this project first.")
            info=self.native.send("env_snapshot",**args)
            graphics={}
            if self.viewport.engine=="native" and self.viewport.revision is not None:
                try:
                    live=self.viewport._call("status")
                    graphics=live.get("graphics") or {}
                    if live.get("audio"):info["audio"]=live["audio"]
                except ValueError:pass
            renderer=str(graphics.get("renderer","")).splitlines()
            info["gpu"]=graphics or {"status":"unverified"}
            if graphics.get("bridge_verified") and graphics.get("hardware_accelerated") is not False:
                info["hint"]="Active GL: "+(renderer[0][:100] if renderer else "VirGL")+". Prefer GL for interactive 3D; Cycles GPU is separate."
            else:info["hint"]="GPU unverified or software. Check native viewport GL or Three.js/WebGL2 before choosing CPU."
            if self.resources:
                d=self.resources()
                info["device"]={k:d[k] for k in ("available","total","free","low","thermal_status","threshold_mb","cores") if k in d}
            return self._text(info)
        if name=="runtime_poll":
            args=dict(args);wait=args.pop("wait_ms",0)
            if type(wait)!=int or not 0<=wait<=15000:raise ValueError("wait_ms must be 0..15000")
            with self.changed:
                job=self.jobs.get(args.get("job")) if isinstance(args.get("job"),str) else None
                if job and self.enabled and set(args)=={"job"} and job["status"]=="pending":
                    self.changed.wait_for(lambda:job["status"]!="pending" or not self.enabled,wait/1000)
                    if job["status"]=="pending" and self.enabled:
                        return self._text(dict(job=args["job"],status="pending",phase=job.get("phase","running"),**job.get("metrics",{})))
                return super().operation(name,args)
        if name=="runtime_capabilities":
            if args:raise ValueError("runtime_capabilities takes no arguments.")
            native_caps={"id":"native-linux","engine":"native","available":False,"trusted_execution":True}
            if self.native_enabled:
                try:native_caps.update(self.native.capabilities(),available=True)
                except ValueError:native_caps["offline"]=True
            if getattr(self.project,"compact_mobile",False):
                paired=bool(self.native and self.native.config())
                state=("ready" if native_caps["available"] else "reconnect" if native_caps.get("offline") else "project_permission_required" if paired else "not_linked")
                native_caps.update(state=state,next={
                    "ready":"Check installed.blender before blender_preview. No separate desktop display needed for Cycles CPU.",
                    "reconnect":"Turn off Linux only, start and reconnect Qpeo Runtime, then re-enable Linux in this project.",
                    "project_permission_required":"Pairing saved. Enable Linux in this project, then retry runtime_capabilities.",
                    "not_linked":"Check Qpeo Runtime > Start Linux > Connect to Qpeo, then grant project access. Installation unknown."
                }[state])
            capabilities={"version":"qpeo-runtime-v3","compute":"device","cloud_fallback":False,"enabled":self.enabled,
                "adapters":[{"id":"python-wasm","engine":"python","available":bool(self.configured()),"execution":True,"package_registry":"Pyodide 0.27.7","artifact_input":True,"artifact_output":True,"interactive":False},
                            {"id":"javascript-worker","engine":"javascript","available":bool(self.configured()),"execution":True,"artifact_input":True,"artifact_output":True,"interactive":False},
                            {"id":"webview","engine":"webview","available":bool(self.viewport.web_request),"interactive":True,"libraries":["Three.js r178"],"artifact_input":True,"artifact_output":bool(self.vault)},native_caps],
                "routing":{"selection":"Prefer native/GPU for visual work or Three.js/WebGL2 for interactive 3D. Avoid plain DOM and slow CPU when acceleration is available. Never translate or retry a script on another engine silently.",
                            "source_only":{"engine":None,"viewport":False,"examples":["source editing","configuration","documentation"]},
                            "python_wasm":{"engine":"python","viewport":False,"examples":["tabular analysis","numerical computation","static plots","supported Python packages"],"ready":bool(self.enabled and self.configured())},
                            "javascript":{"engine":"javascript","viewport":False,"examples":["data transformations","JavaScript checks"],"ready":bool(self.enabled and self.configured())},
                            "interactive_web":{"engine":"webview","viewport":True,"examples":["web applications","document visualization","canvas"],"ready":bool(self.enabled and self.viewport.web_request)},
                            "native_cli":{"engine":"native","viewport":False,"examples":["Linux CLI libraries","document conversion","media processing","headless Blender or Godot","native Python"],"ready":bool(native_caps["available"])},
                            "native_visual":{"engine":"native","viewport":True,"examples":["desktop application UI","3D editor inspection","engine preview","native GUI testing"],"ready":bool(native_caps["available"] and native_caps.get("display"))},
                            "if_unavailable":"Report the blocker and wait for approval before changing workspace or engine. No external sandbox or HTML fallback."},
                "unsupported":["unverified desktop packages","automatic native installation","unverified GPU drivers"],"limits":{"source_mib":4,"input_mib":64,"output_mib_per_file":8,"output_mib_per_job":16,"native_input_mib":256,"native_input_mib_per_file":128,"native_output_mib_per_file":128,"native_output_mib_per_job":256}}
            if getattr(self.project,"compact_mobile",False):
                for route in capabilities["routing"].values():
                    if isinstance(route,dict):route.pop("examples",None)
                capabilities["usage"]={"artifacts":"runtime_run accepts script or script_path (staged source); assets and outputs. Python/native: $QPEO_OUTPUT_DIR/name; JS: writeArtifact(name,data). Use original assets directly. Keep existing project subfolders in output names. artifacts/ is temporary. Never re-export inputs.",
                    "renders":"Poll for automatic image. Native: $QPEO_RENDER_DIR/frame.png, JS/Python: renders/frame.png. For Blender use blender_preview with a project .blend or staged scene .py and optional timeline frame; poll job. For animation inspect multiple frames.",
                    "blender":"Requires trusted Linux. Staged .py executes as Blender Python. Supply assets for linked files. Uses scene camera and renderer. No external sandbox.",
                    "viewport":"WebView entry=staged HTML; native engine=native, script=Bash launch. Observe then input; reopen after source edits.",
                    "web_export":"Three.js import map ./_qpeo/three/build/three.module.js; stageArtifact from ./_qpeo/artifact.mjs then viewport_export and poll."}
            capabilities["parallel"]={"max":self.capacity(),"shared_python_js_slots":1,"usage":"Submit independent runtime_run calls while pending. Poll or cancel by job. Use unique outputs and runtime_preview with job and path."}
            if getattr(self.project,"compact_mobile",False):
                capabilities["parallel"].pop("usage",None)
                capabilities["usage"]["batch"]="Up to 3 source ops then runtime_run. checks=[selected paths], wait_ms=0..3000. Playbook: save local run args with playbook=name, reuse via runtime_run {playbook:name}."
                for entry in capabilities["adapters"]:
                    for key in ("examples","description"):entry.pop(key,None)
            return self._text(capabilities)
        if name=="runtime_packages":
            if not self.enabled:raise ValueError("Enable local runtime first.")
            if set(args)-{"query","offset","engine"} or not isinstance(args.get("query",""),str) or len(args.get("query",""))>80 or type(args.get("offset",0)) is not int or not 0<=args.get("offset",0)<=5000:raise ValueError("Invalid package query.")
            engine=args.get("engine","python")
            if engine=="native":
                if not self.native_enabled:raise ValueError("Owner must enable trusted local companion.")
                result=self.native.send("packages",query=args.get("query",""),offset=args.get("offset",0))
            elif engine=="python":result=self.request({"op":"packages","workspace":self.workspace,"query":args.get("query",""),"offset":args.get("offset",0)})
            else:raise ValueError("Use package registry engine python or native.")
            if not isinstance(result,dict) or result.get("error"):raise ValueError("Package registry unavailable.")
            return self._text(result)
        if name=="runtime_artifacts":
            if args:raise ValueError("runtime_artifacts takes no arguments.")
            if not self.enabled:raise ValueError("Enable local runtime first.")
            return self._text({"artifacts":self.vault.list() if self.vault else [],"raw_bytes_shared":False})
        if name.startswith("viewport_"):
            with self.lock:return self.viewport.operation(name,args)
        if name=="runtime_preview":
            with self.lock:
                if not self.enabled:raise ValueError("Enable local runtime first.")
                if set(args)-{"job","path"} or not valid_render_path(args.get("path")):raise ValueError("Choose a real image under renders/.")
                source=args.get("job",self.last_render_job)
                if not isinstance(source,str):raise ValueError("Run a renderer first.")
                frame=self.jobs.get(source,{}).get("frame")
                if not frame:raise ValueError("No render for that job.")
                meta=json.loads(frame["content"][0]["text"])
                if args["path"]!=meta["path"]:raise ValueError("Render path does not match job.")
                self.reserve();jid=secrets.token_hex(8)
                meta.update(job=jid,status="done")
                self.jobs[jid]={"status":"done","cancel":threading.Event(),"result":{**frame,"content":[self._text(meta)["content"][0],frame["content"][1]]}}
                return self._text({"job":jid,"status":"done","next":"runtime_poll"})
        if name!="runtime_run":return super().operation(name,args)
        with self.lock:
            if not self.enabled:raise ValueError("Enable local runtime for this project in Qpeo.")
            script,seconds,engine,packages,frame,assets,outputs=self.parse_run(args)
            active=self.pending()
            dep=args.get("depends_on")
            if dep is not None and (not isinstance(dep,str) or dep not in self.jobs):raise ValueError("Unknown dependency")
            workload=args.get("workload","auto")
            if workload not in ("auto","heavy","light"):raise ValueError("Invalid workload")
            total=args.get("frame_total")
            if total is not None and (type(total)!=int or not 1<=total<=1000000):raise ValueError("Invalid frame_total")
            heavy=workload=="heavy" or (workload=="auto" and engine=="native" and bool(re.search(r"\b(blender|cycles|bpy|ffmpeg)\b",script,re.I)))
            if not dep and not heavy and sum(j.get("phase")!="queued" for j in active.values())>=self.capacity():raise ValueError("Local capacity reached. Check runtime_status and poll an active job.")
            if not dep and engine!="native" and any(j["engine"]!="native" for j in active.values()):raise ValueError("Python and JS share one worker. Use an authorized independent Linux job or wait.")
            if any(set(outputs).intersection(j["outputs"]) for j in [*active.values(),*self.recoveries.values()]) or (self.viewport.export_job and set(outputs).intersection(self.viewport.export_job[1])):
                raise ValueError("Output reserved by another job.")
            files,digest,revision=self.snapshot()
            parent=self.jobs.get(dep)
            if parent and engine=="native":
                for n in parent.get("outputs",[]):
                    path="artifacts/"+n
                    if path not in assets:assets=[*assets,path]
                if len(assets)>128:raise ValueError("Dependency asset limit")
            if set(assets)&{f["path"] for f in files}:raise ValueError("Asset conflicts with staged source.")
            self.reserve()
            jid=secrets.token_hex(8);job={"status":"pending","engine":engine,"outputs":outputs,"cancel":threading.Event(),"result":None}
            job.update(phase="queued",heavy=heavy,parent=parent,frame_total=total,frame_path=frame,revision=revision,metrics={"timeout_s":seconds})
            if engine=="native":
                if self.recovery:raise ValueError("Enable Linux to inspect the recoverable native job before starting another.")
                self._pending_native(jid,revision,seconds,frame,outputs)
            self.jobs[jid]=job;self.current=jid
            if args.get("frame_path") and hasattr(self.project,"visual_started"):self.project.visual_started("render_open")
            threading.Thread(target=self._worker,args=(jid,job,name,(files,revision,script,seconds,engine,packages,frame,assets,outputs)),daemon=True).start()
            return self._text({"job":jid,"status":"pending","mode":"local","next":"runtime_poll","parallel_slots":max(0,self.capacity()-len(self.pending()))})
    def _admit(self,job):
        parent=job.pop("parent",None)
        with self.changed:
            while True:
                if job["cancel"].is_set() or not self.enabled:raise ValueError("Cancelled")
                if parent and parent["status"]=="pending":
                    job["metrics"]["waiting_for"]="dependency"
                    self.changed.wait(.5);continue
                if parent:
                    result=json.loads(parent["result"]["content"][0]["text"])
                    if result.get("exit_code")!=0 or result.get("status")!="done":
                        raise ValueError("Dependency failed, command not started")
                running=[j for j in self.pending().values() if j.get("phase")!="queued"]
                blocked=len(running)>=self.capacity()
                reason="slot"
                if job["engine"]!="native":blocked|=any(j["engine"]!="native" for j in running)
                if job["heavy"]:
                    earlier=[]
                    for other in self.pending().values():
                        if other is job:break
                        if other.get("heavy") and other.get("metrics",{}).get("waiting_for")!="dependency":
                            earlier.append(other)
                    if earlier or any(j.get("heavy",True) for j in running):
                        blocked=True;reason="heavy_slot"
                    if self.resources:
                        d=self.resources()
                        if d["low"] or d["available"]<max(768,d.get("threshold_mb",0)+256):blocked=True;reason="memory"
                        if (d.get("thermal_status") or 0)>=4:blocked=True;reason="thermal"
                if not blocked:
                    job["metrics"].pop("waiting_for",None)
                    job["phase"]="running";return
                job["metrics"]["waiting_for"]=reason
                self.changed.wait(1)
    def _worker(self,jid,job,name,payload):
        try:self._execute(jid,job,name,payload)
        finally:
            with self.changed:self.changed.notify_all()
    def _execute(self,jid,job,name,payload):
        cancel=job["cancel"];result=None;asset_temp=None;release=False;committed=False;request=self.request
        native_job=name=="native_recover" or (name=="runtime_run" and payload[4]=="native")
        try:
            if name=="runtime_run":self._admit(job)
            if cancel.is_set():raise ValueError("Cancelled")
            if name in ("runtime_run","native_recover"):
                if name=="native_recover":
                    revision=payload["revision"];engine="native";frame_path=payload["frame"];outputs=payload["outputs"]
                    request=self.native.request
                    # Only poll an existing authenticated job. A missing/expired
                    # job produces an explicit error and is not re-executed.
                    release=True
                    reply=request({"op":"poll","workspace":self.workspace,"job":jid})
                    deadline=float("inf")
                else:
                    files,revision,script,seconds,engine,packages,frame_path,assets,outputs=payload
                    if engine=="native":request=self.native.request
                    extra={}
                    if engine=="native" and self.vault and self.project.write_enabled:extra["collect_video"]=True
                    if assets:
                        asset_temp,paths=self.assets.snapshot(assets,native=(engine=="native"));extra={**extra,"asset_root":asset_temp.name,"assets":paths}
                    if cancel.is_set():raise ValueError("Cancelled before execution.")
                    reply=request({"op":"start","workspace":self.workspace,"job":jid,"files":files,"script":script,"engine":engine,"packages":packages,"seconds":seconds,"frame_path":frame_path,"outputs":outputs,**extra})
                    release=True
                    if native_job:self._pending_native(jid,revision,seconds,frame_path,outputs)
                    deadline=float("inf") if native_job else time.monotonic()+seconds+10
                def update_metrics(reply):
                    m={k:reply[k] for k in ("timeout_s","kill_reason","raw_duration_s","peak_rss_bytes","cpu_pct","frame_progress","log_bytes","tail") if reply.get(k) is not None}
                    if m.get("frame_progress") and "/" not in m["frame_progress"] and job.get("frame_total"):
                        m["frame_progress"]+="/"+str(job["frame_total"])
                    if self.resources:
                        try:
                            d=self.resources()
                            m.update(ram_available_mb=d["available"],thermal_status=d.get("thermal_status"))
                            previous=job.get("metrics",{})
                            m["min_ram_mb"]=min(previous.get("min_ram_mb",d["available"]),d["available"])
                            if type(d.get("thermal_status")) is int:
                                m["peak_thermal_status"]=max(previous.get("peak_thermal_status",-1),d["thermal_status"])
                        except Exception:pass
                    prev=job.get("metrics",{})
                    if m.get("frame_progress") and prev.get("frame_progress")!=m["frame_progress"]:
                        now=m.get("raw_duration_s",0)
                        last=job.get("frame_start")
                        if last is not None and now>last:
                            job["frame_interval_s"]=round(now-last,2)
                        job["frame_start"]=now
                    if "frame_interval_s" in job:m["frame_interval_s"]=job["frame_interval_s"]
                    job["metrics"]=m
                polling_since=time.monotonic()
                while reply.get("pending"):
                    if "log_bytes" in reply:update_metrics(reply)
                    # Local checks back off independently of the provider's MCP calls.
                    elapsed=time.monotonic()-polling_since
                    interval=.4 if elapsed<5 else (.8 if elapsed<30 else 1.5)
                    if cancel.wait(interval) or time.monotonic()>deadline:
                        request({"op":"cancel","workspace":self.workspace,"job":jid})
                        if native_job:
                            reply=request({"op":"poll","workspace":self.workspace,"job":jid})
                            update_metrics(reply)
                            # Drain a stopped producer before releasing the companion session.
                            job["metrics"].update(capture(self.project,request,self.workspace,jid,reply,threading.Event()))
                        raise ValueError("Cancelled or local runtime timeout")
                    for retry in range(8):
                        try:
                            reply=request({"op":"poll","workspace":self.workspace,"job":jid})
                            break
                        except ValueError as ex:
                            if not native_job or "companion offline" not in str(ex) or retry==7:raise
                            job["phase"]="reconnecting"
                            if cancel.wait(min(8,2**retry)):break
                    job["phase"]="running"
                if native_job:update_metrics(reply)
                if reply.get("error"):raise ValueError(str(reply["error"])[:180])
                if type(reply.get("exit_code")) is not int:raise ValueError("Invalid local runtime result")
                try:
                    log=capture(self.project,request,self.workspace,jid,reply,cancel)
                    if native_job and "log_bytes" not in reply:log["tail_only"]=True
                except (ValueError,OSError):
                    log={"output":str(reply.get("output",""))[-12000:],"tail_only":True}
                frame=None;data=reply.get("frame")
                if isinstance(data,str) and len(data)<=56000:
                    raw=base64.b64decode(data,validate=True)
                    if 4<=len(raw)<=42000 and raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
                        frame={"content":[{"type":"text","text":json.dumps({"origin":"local_runtime","engine":engine,"path":frame_path,"source_revision":revision,"render_job":jid,"frame_sha256":hashlib.sha256(raw).hexdigest()},separators=(",",":"))},{"type":"image","mimeType":"image/jpeg","data":data}],"isError":False}
                with self.lock:
                    if cancel.is_set() or not self.enabled:raise ValueError("Runtime output cancelled.")
                    artifact_rows=[]
                    if native_job and reply["exit_code"]==0 and self.vault and self.project.write_enabled:
                        if reply.get("video_warning"):log["video_warning"]=str(reply["video_warning"])[:160]
                        extra_videos=[row["name"] for row in reply.get("artifacts",[])
                            if row["name"] not in outputs and row["name"].lower().endswith((".mp4",".webm"))]
                        if extra_videos:
                            if name!="native_recover":
                                for row in reply["artifacts"]:
                                    n=row["name"]
                                    if n in extra_videos and "artifacts/"+n in self.vault.records:
                                        # Keep previous renders and distinguish repeated final.mp4 runs.
                                        fresh=jid+"/"+n
                                        if len(fresh)>180:fresh=jid+"/"+Path(n).name[-120:]
                                        row["name"]=fresh
                                        extra_videos[extra_videos.index(n)]=fresh
                            outputs=[*outputs,*extra_videos]
                            job["outputs"]=outputs
                    if reply["exit_code"]==0 and outputs:
                        if name=="native_recover" and all("artifacts/"+n in self.vault.records for n in outputs):
                            # Recovery after a crash between durable artifact commit
                            # and terminal job journal: verify rather than duplicate.
                            manifest={r["name"]:r for r in reply.get("artifacts",[])}
                            for n in outputs:
                                _,r=self.vault.get("artifacts/"+n)
                                if r["sha256"]!=manifest[n]["sha256"] or r["revision"]!=revision:raise ValueError("Recovered artifact conflicts with staged output.")
                                artifact_rows.append(r)
                        else:artifact_rows=self.vault.ingest(reply.get("artifacts"),outputs,engine,revision,getattr(asset_temp,"originals",None))
                    if frame and reply["exit_code"]==0:
                        job["frame"]=frame
                        self.last_run_revision=revision;self.last_render_job=jid;self.frame=frame
                    result=self._text({"job":jid,"status":"done","exit_code":reply["exit_code"],**log,"source_revision":revision,"runtime":"local","engine":engine,"frame_available":"frame" in job,"artifacts":artifact_rows,"completed_at":time.time(),**job.get("metrics",{})},False)
                    # Publish the result atomically with committed artifacts; late cancellation cannot undo it.
                    self._journal({"workspace":self.workspace,"job":jid,"state":"done","result":result})
                    job["result"]=result;job["status"]="done";committed=True
        except CompanionRejected as exc:
            result=self._text(dict(job=jid,status="error",completed_at=time.time(),
                error_code=exc.code,http_status=exc.status,layer="local_runtime",
                error=str(exc),mcp_connected=True,retry_automatically=False))
        except AssetSnapshotError as exc:
            result=self._text(dict(exc.report(),job=jid,completed_at=time.time()),False)
        except Exception as exc:
            failed=str(exc).startswith("Dependency failed")
            result=self._text({"job":jid,"status":"skipped" if failed else "error","completed_at":time.time(),"error":str(exc)[:180],**job.get("metrics",{})},not failed)
        finally:
            if release:
                try:request({"op":"release_outputs","workspace":self.workspace,"job":jid})
                except Exception:pass
            if asset_temp:asset_temp.cleanup()
        if committed:return
        with self.lock:
            if cancel.is_set():
                partial=str(reply.get("output",""))[-2000:] if "reply" in locals() else ""
                result=self._text({"job":jid,"status":"cancelled","completed_at":time.time(),
                    "output":partial,**job.get("metrics",{}),"kill_reason":"cancelled"},False)
            job["result"]=result;job["status"]="cancelled" if cancel.is_set() else "done"
            self._journal({"workspace":self.workspace,"job":jid,"state":"cancelled" if cancel.is_set() else "error","result":result})

class RuntimeManager:
    def __init__(self,local,cloud):
        self.local=local;self.cloud=cloud;self.active=local
        self.viewport_capable=bool(local.viewport.web_request or local.viewport.native_request)
        self.artifact_capable=local.vault is not None
    @property
    def frame(self):return self.active.frame
    @property
    def lock(self):return self.active.lock
    @property
    def enabled(self):return self.active.enabled
    def status(self):
        return {**self.active.status(),"mode":("native" if self.local.native_enabled else "local") if self.active is self.local else "cloud",
                "local_enabled":self.local.enabled,"native_enabled":self.local.native_enabled,"cloud_enabled":self.cloud.enabled,"local_available":bool(self.local.configured()),"native_configured":bool(self.local.native and self.local.native.config()),"cloud_configured":bool(self.cloud.configured())}
    def enable(self,value,mode="local"):
        if mode not in ("local","cloud","native"):raise ValueError("Invalid runtime mode.")
        # Native is an additive capability of the local adapter, not a replacement
        # for Python/JS/WebView. Cloud stays an explicit, exclusive selection.
        if not value:
            if mode=="native":
                if not self.local.native_enabled:return
                with self.local.lock:
                    if any(j["engine"]=="native" for j in self.local.pending().values()):
                        raise ValueError("Wait for or cancel the active runtime job before disabling native Linux.")
                    if self.local.viewport.engine=="native":self.local.viewport.close()
                    self.local.native_enabled=False
                    if self.local.frame and json.loads(self.local.frame["content"][0]["text"]).get("engine")=="native":
                        self.local.frame=None;self.local.last_render_job=None
                    for job in self.local.jobs.values():
                        cached=job.get("frame") or job.get("result")
                        if cached and len(cached["content"])==2 and json.loads(cached["content"][0]["text"]).get("engine")=="native":
                            job.pop("frame",None)
                            if cached is job.get("result"):job["result"]=self.local._text({"status":"expired"},True)
                    try:self.local.native.request({"op":"close","workspace":self.local.workspace})
                    except Exception:pass
                return
            target=self.cloud if mode=="cloud" else self.local
            target.close()
            return
        target=self.local if mode in ("local","native") else self.cloud
        if mode=="native":
            if not self.local.native:raise ValueError("Native companion unavailable.")
            if self.local.recovery and self.local.status()["state"]=="pending":raise ValueError("Finish the current job before recovering native Linux.")
            self.local.native.capabilities()
        if target is not self.active:
            if self.active.status()["state"]=="pending":
                raise ValueError("Wait for or cancel the active runtime job before switching compute.")
            # Validate the new target before revoking the existing one.
            target.enable(True);self.active.close();self.active=target
        else:target.enable(True)
        if mode=="native":
            self.local.native_enabled=True
            self.local.recover_native()
    def close(self):self.local.close();self.cloud.close()
    def owner_requirement(self,name,args):
        # No remote approval or automatic replay. Discovery does not need consent.
        if not isinstance(args,dict):return None
        if name in ("runtime_status","runtime_capabilities","runtime_poll","runtime_cancel","viewport_close"):return None
        from qpeo_viewport import OPERATIONS
        if name not in OPERATIONS+("runtime_run","runtime_preview","runtime_packages","runtime_artifacts"):return None
        if name.startswith("viewport_") and self.active is not self.local:return "local_runtime"
        if self.active is self.local and args.get("engine")=="native" and not self.local.native_enabled:return "native_runtime"
        if not self.enabled:return "local_runtime" if self.active is self.local else "cloud_runtime"
        if args.get("engine")=="native" and not self.local.native_enabled:return "native_runtime"
        return None
    def operation(self,name,args):
        if name=="runtime_status" and not args:return self.active._text(self.status())
        if name in ("env_snapshot","runtime_capabilities","runtime_packages","runtime_artifacts"):return self.local.operation(name,args)
        if name.startswith("viewport_") and self.active is not self.local:raise ValueError("Interactive viewport requires local runtime.")
        # Model-facing output is bounded by default. Full captured logs remain
        # accessible by explicit page requests; native execution is never redone.
        compact_mobile=getattr(self.local.project,"compact_mobile",False)
        if compact_mobile and isinstance(args,dict) and "script_path" in args and name in ("runtime_run","viewport_open"):
            if "script" in args or (name=="viewport_open" and args.get("engine")!="native"):
                raise ValueError("Choose one staged script or inline script; viewport script paths require native.")
            path=args["script_path"]
            project=self.local.project
            if not isinstance(path,str) or path not in project.baseline:raise ValueError("Script must be a selected staged source file.")
            _,script=project.e.data(project.e.path(path))
            if not script.strip() or len(script.encode())>MAX_SCRIPT:raise ValueError("Staged script exceeds runtime script budget.")
            args={k:v for k,v in args.items() if k!="script_path"};args["script"]=script
        if name=="runtime_poll" and compact_mobile and isinstance(args,dict):
            if "if_frame" in args and (not isinstance(args["if_frame"],str) or not re.fullmatch("[0-9a-f]{64}",args["if_frame"])):raise ValueError("Invalid frame hash")
            if type(args.get("image",True))!=bool:raise ValueError("image must be boolean")
            if set(args)-{"job","offset","output_chars","image","if_frame","wait_ms"}:raise ValueError("Invalid runtime_poll options.")
            result=self.active.operation(name,{"job":args.get("job"),**({"wait_ms":args.get("wait_ms",0)} if self.active is self.local else {})})
            blocks=result.get("content",[])
            if len(blocks)==1 and blocks[0].get("type")=="text":
                meta=json.loads(blocks[0]["text"])
                if isinstance(meta.get("output"),str):
                    data=page(self.local.project,meta,args["job"],args)
                    response=self.active._text(data,result.get("isError",False))
                    if self.active is not self.local or not data.get("frame_available") or response["isError"]:return response
                    with self.local.lock:
                        frame=self.local.jobs.get(args["job"],{}).get("frame")
                        if not frame or not self.local.enabled:
                            return self.local._text(dict(data,frame_available=False,image_omitted="expired"))
                        info=json.loads(frame["content"][0]["text"])
                        current=self.local.project.preview_revision
                        data.update(info,current_revision=current,stale=current!=info["source_revision"])
                        if data["stale"]:data["image_omitted"]="stale"
                        elif not args.get("image",not ("offset" in args or "output_chars" in args)):data["image_omitted"]="metadata_only"
                        elif args.get("if_frame")==info["frame_sha256"]:data["image_omitted"]="unchanged"
                        else:
                            response=self.local._text(data)
                            response["content"].append(dict(frame["content"][1]))
                            return response
                        return self.local._text(data)
            return result
        # No implicit cloud fallback; user must explicitly select cloud in the app.
        return self.active.operation(name,args)
