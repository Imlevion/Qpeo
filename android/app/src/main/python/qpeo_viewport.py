"""On-demand, persistent viewport contract. Transport adapters are not provider MCP servers."""
import base64,hashlib,json,math,re,secrets

OPERATIONS=("viewport_status","viewport_assets","viewport_open","viewport_observe","viewport_input","viewport_export","viewport_export_poll","viewport_close")
class Viewport:
    """WebView is the first adapter; other engines must implement the same lifecycle/feedback contract."""
    def __init__(self,runtime,request,assets=None):
        self.runtime=runtime;self.request=request;self.assets=assets;self.asset_temp=None;self.revision=None;self.entry=None;self.export_job=None
    def close(self):
        self.revision=None;self.entry=None;self.export_job=None
        if self.request:
            try:self.request({"op":"close","workspace":self.runtime.workspace})
            except Exception:pass
        if self.asset_temp:
            self.asset_temp.cleanup();self.asset_temp=None
    def _call(self,op,**args):
        if not self.request:raise ValueError("Viewport adapter unavailable on this device.")
        try:r=self.request({"op":op,"workspace":self.runtime.workspace,**args})
        except Exception:raise ValueError("Android viewport adapter failed.") from None
        if not isinstance(r,dict):raise ValueError("Invalid viewport reply.")
        if r.get("error"):raise ValueError(str(r["error"])[:180])
        return r
    def operation(self,name,args):
        if name not in OPERATIONS or not isinstance(args,dict):raise ValueError("Invalid viewport operation.")
        if not self.runtime.enabled:raise ValueError("Enable local runtime and interactive project preview in Qpeo first.")
        text=self.runtime._text
        if name=="viewport_close":
            if args:raise ValueError("viewport_close takes no arguments.")
            self.close();return text({"phase":"closed"})
        if name=="viewport_status":
            if args:raise ValueError("viewport_status takes no arguments.")
            if self.revision is None:return text({"phase":"closed","adapters":["webview"],"on_demand":True,"libraries":{"three":"0.178.0","scene_state":"_qpeo/scene-state.mjs"}})
        if name=="viewport_assets":
            if args:raise ValueError("viewport_assets takes no arguments.")
            return text(self.assets.inventory() if self.assets else {"assets":[],"limited":False})
        if name=="viewport_open":
            if set(args)-{"entry","width","height","engine","assets"} or args.get("engine","webview")!="webview":raise ValueError("Available interactive adapter: webview.")
            choices=sorted(p for p in self.runtime.project.baseline if p.lower().endswith(".html"))
            entry=args.get("entry","index.html" if "index.html" in choices else next(iter(choices),None))
            if not isinstance(entry,str) or entry not in choices:raise ValueError("Choose a staged HTML entry. This adapter does not run Godot or Blender projects.")
            w,h=args.get("width",720),args.get("height",480)
            if type(w) is not int or type(h) is not int or not 320<=w<=900 or not 320<=h<=900:raise ValueError("Viewport dimensions must be 320–900.")
            files,_,rev=self.runtime.snapshot()
            self.close()
            selected=args.get("assets",[])
            if isinstance(selected,list) and any(p in {f["path"] for f in files} for p in selected):raise ValueError("Asset conflicts with selected source.")
            if selected and not self.assets:raise ValueError("Asset resolver unavailable.")
            try:
                self.asset_temp,paths=self.assets.snapshot(selected) if self.assets else (None,[])
                extra={"asset_root":self.asset_temp.name,"assets":paths} if self.asset_temp else {}
                result=self._call("open",entry=entry,files=files,revision=rev,width=w,height=h,**extra)
            except Exception as exc:
                self.close();raise ValueError("Viewport could not open: "+str(exc)[:120]) from None
            self.revision=rev;self.entry=entry
            return text({**result,"entry":entry,"next":"viewport_observe","on_demand":True,"libraries":{"three":"0.178.0","scene_state":"_qpeo/scene-state.mjs"}})
        if self.revision is None:raise ValueError("Call viewport_open first.")
        if self.revision!=self.runtime.project.preview_revision:
            self.close();raise ValueError("Source revision changed. Reopen viewport to test current source.")
        if name=="viewport_export":
            from qpeo_artifacts import valid_name
            names=args.get("outputs")
            vault=self.runtime.vault
            if not vault or not self.runtime.project.write_enabled:raise ValueError("Writable project required for artifact staging.")
            if set(args)!={"outputs"} or not isinstance(names,list) or not 1<=len(names)<=8 or any(not valid_name(n) for n in names) or len(set(names))!=len(names):raise ValueError("Invalid requested viewport output names.")
            if self.export_job:raise ValueError("Previous export pending; poll it first.")
            if any("artifacts/"+n in vault.records or "artifacts/"+n in self.runtime.project.baseline for n in names):raise ValueError("Artifact path already used. Choose a new name.")
            job=secrets.token_hex(8);self._call("export",revision=self.revision,outputs=names,job=job)
            self.export_job=(job,names)
            return text({"job":job,"status":"pending","next":"viewport_export_poll"})
        if name=="viewport_export_poll":
            if set(args)!={"job"} or not self.export_job or args["job"]!=self.export_job[0]:raise ValueError("Unknown viewport export job.")
            job,names=self.export_job
            keep=False
            try:
                result=self._call("export_poll",revision=self.revision,job=job)
                if result.get("pending"):keep=True;return text({"job":job,"status":"pending"})
                rows=self.runtime.vault.ingest(result.get("artifacts"),names,"viewport",self.revision)
                return text({"job":job,"status":"done","artifacts":rows})
            finally:
                if not keep:
                    try:self._call("export_release",revision=self.revision,job=job)
                    except Exception:pass
                    self.export_job=None
        if name=="viewport_input":
            action=args.get("action")
            if action=="tap":expected={"action","x","y"}
            elif action=="swipe":expected={"action","x","y","end_x","end_y"}
            elif action=="key":expected={"action","key"}|({"hold_ms"} if "hold_ms" in args else set())
            else:raise ValueError("Use tap, swipe, or key.")
            if set(args)!=expected:raise ValueError("Incorrect input arguments.")
            for key in expected&{"x","y","end_x","end_y"}:
                v=args[key]
                if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<900:raise ValueError("Input coordinate outside bounds.")
            if action=="key":
                k=args["key"];hold=args.get("hold_ms",100)
                if not isinstance(k,str) or not re.fullmatch(r"[a-z]|Arrow(?:Left|Right|Up|Down)|Enter|Space|Escape|Tab",k) or type(hold) is not int or not 20<=hold<=1000:raise ValueError("Unsupported key or hold duration.")
            return text(self._call("input",revision=self.revision,**args))
        if args:raise ValueError("Observe/status take no arguments.")
        reply=self._call("observe" if name=="viewport_observe" else "status",revision=self.revision)
        raw_data=reply.pop("frame",None)
        if reply.get("phase")=="closed":self.close();return text(reply)
        reply.update(entry=self.entry,source_revision=self.revision,origin="live_viewport",on_demand=True)
        if raw_data is None:return text(reply)
        if not isinstance(raw_data,str) or len(raw_data)>56000:raise ValueError("Viewport image exceeds budget.")
        try:raw=base64.b64decode(raw_data,validate=True)
        except Exception:raise ValueError("Invalid viewport image.") from None
        if not 4<=len(raw)<=42000 or raw[:2]!=b"\xff\xd8" or raw[-2:]!=b"\xff\xd9":raise ValueError("Invalid viewport JPEG.")
        reply["frame_sha256"]=hashlib.sha256(raw).hexdigest()
        result=text(reply);result["content"].append({"type":"image","mimeType":"image/jpeg","data":raw_data})
        return result
