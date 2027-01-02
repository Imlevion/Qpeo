"""On-demand, persistent viewport contract. Transport adapters are not provider MCP servers."""
from qpeo_assets import AssetSnapshotError
import base64,hashlib,json,math,re,secrets,time

OPERATIONS=("viewport_status","viewport_assets","viewport_open","viewport_observe","viewport_watch","viewport_input","viewport_export","viewport_export_poll","viewport_close")
class Viewport:
    """WebView is the first adapter; other engines must implement the same lifecycle/feedback contract."""
    def __init__(self,runtime,request,assets=None):
        self.runtime=runtime;self.request=request;self.assets=assets;self.asset_temp=None;self.revision=None;self.entry=None;self.export_job=None;self.web_request=request;self.native_request=None;self.engine="webview"
    def close(self):
        self.revision=None;self.entry=None;self.export_job=None
        if self.request:
            try:self.request({"op":"close","workspace":self.runtime.workspace})
            except Exception:pass
        if self.asset_temp:
            self.asset_temp.cleanup();self.asset_temp=None
        self.request=self.web_request;self.engine="webview"
    def _call(self,op,**args):
        if not self.request:raise ValueError("Viewport adapter unavailable on this device.")
        try:r=self.request({"op":op,"workspace":self.runtime.workspace,**args})
        except AssetSnapshotError:raise
        except ValueError as exc:
            if self.engine=="native":raise ValueError(str(exc)[:180]) from None
            raise ValueError("Android viewport adapter failed.") from None
        except Exception:raise ValueError("Android viewport adapter failed.") from None
        if not isinstance(r,dict):raise ValueError("Invalid viewport reply.")
        if r.get("error"):raise ValueError(str(r["error"])[:180])
        return r
    def operation(self,name,args,local_viewer=False):
        if name not in OPERATIONS or not isinstance(args,dict):raise ValueError("Invalid viewport operation.")
        if not self.runtime.enabled:raise ValueError("Enable local runtime and interactive project preview in Qpeo first.")
        text=self.runtime._text
        if name=="viewport_close":
            if args:raise ValueError("viewport_close takes no arguments.")
            self.close();return text({"phase":"closed"})
        if name=="viewport_status":
            if args:raise ValueError("viewport_status takes no arguments.")
            if self.revision is None:return text({"phase":"closed","adapters":["webview"]+(["native"] if getattr(self.runtime,"native_enabled",False) else []),"on_demand":True,"libraries":{"three":"0.178.0","scene_state":"_qpeo/scene-state.mjs"}})
        if name=="viewport_assets":
            if args:raise ValueError("viewport_assets takes no arguments.")
            return text(self.assets.inventory(native=getattr(self.runtime,"native_enabled",False)) if self.assets else {"assets":[],"limited":False})
        if name=="viewport_open":
            engine=args.get("engine","webview")
            if engine not in ("webview","native") or set(args)-({"entry","width","height","engine","assets"} if engine=="webview" else {"script","width","height","engine","assets","seconds"}):raise ValueError("Invalid viewport arguments.")
            if engine=="native" and (not self.native_request or not self.runtime.native_enabled):raise ValueError("Owner must enable trusted local companion.")
            choices=sorted(p for p in self.runtime.project.baseline if p.lower().endswith(".html"))
            entry=args.get("entry","index.html" if "index.html" in choices else next(iter(choices),None))
            if engine=="webview" and (not isinstance(entry,str) or entry not in choices):raise ValueError("Choose a staged HTML entry.")
            if engine=="native":
                entry=None;script=args.get("script");seconds=args.get("seconds",900)
                if not isinstance(script,str) or not script.strip() or len(script.encode())>48000 or type(seconds) is not int or not 10<=seconds<=900:raise ValueError("Native viewport needs a bounded launch script.")
            w,h=args.get("width",720),args.get("height",480)
            if type(w) is not int or type(h) is not int or not 320<=w<=900 or not 320<=h<=900:raise ValueError("Viewport dimensions must be 320–900.")
            files,_,rev=self.runtime.snapshot()
            self.close()
            self.engine=engine;self.request=self.native_request if engine=="native" else self.web_request
            selected=args.get("assets",[])
            if isinstance(selected,list) and any(p in {f["path"] for f in files} for p in selected):raise ValueError("Asset conflicts with selected source.")
            if selected and not self.assets:raise ValueError("Asset resolver unavailable.")
            try:
                self.asset_temp,paths=self.assets.snapshot(selected,native=(engine=="native")) if self.assets else (None,[])
                extra={"asset_root":self.asset_temp.name,"assets":paths} if self.asset_temp else {}
                if engine=="native":extra.update(script=script,seconds=seconds)
                result=self._call("open",entry=entry,files=files,revision=rev,width=w,height=h,**extra)
            except AssetSnapshotError as exc:
                self.close()
                if engine=="native":return text(exc.report())
                raise ValueError(str(exc)) from None
            except Exception as exc:
                self.close();raise ValueError("Viewport could not open: "+str(exc)[:120]) from None
            self.revision=rev;self.entry=entry;self.open_args=dict(args)
            if hasattr(self.runtime.project,"visual_started"):self.runtime.project.visual_started("visual_open")
            self.runtime.blender_target=None
            # The native adapter may still be launching. Peek once without
            # consuming the first observation or blocking on the display.
            if engine=="native" and getattr(self.runtime.project,"compact_mobile",False):
                try:
                    view=self.operation("viewport_observe",{},local_viewer=True)
                    if len(view["content"])>1 or self.revision is None:return view
                except ValueError:
                    pass
                return text({**result,"next":"viewport_observe","visual_verified":False,"on_demand":True})
            # Only for an explicit, authorized mobile web viewport request.
            # Never start a second engine or capture the phone screen.
            if engine=="webview" and getattr(self.runtime.project,"compact_mobile",False):
                try:
                    # WebView drawing and composition are asynchronous.
                    # Bound the first wait and never repeat a launch.
                    deadline=time.monotonic()+3.0
                    while True:
                        view=self.operation("viewport_observe",{})
                        if len(view["content"])>1 or self.revision is None:break
                        if json.loads(view["content"][0]["text"]).get("phase")=="error":return view
                        if time.monotonic()>=deadline:break
                        time.sleep(.085)
                except ValueError:
                    pass  # WebView may still be loading. Preserve the normal retry.
                else:
                    if len(view["content"])>1:
                        result.update(json.loads(view["content"][0]["text"]))
                        answer=text({**result,"next":"viewport_observe","libraries":{"three":"0.178.0","scene_state":"_qpeo/scene-state.mjs"}})
                        answer["content"].append(view["content"][1])
                        return answer
                    if self.revision is None:return view
            return text({**result,"entry":entry,"next":"viewport_observe","on_demand":True,"libraries":{"three":"0.178.0","scene_state":"_qpeo/scene-state.mjs"}})
        if self.revision is None:raise ValueError("Call viewport_open first.")
        if self.revision!=self.runtime.project.preview_revision:
            self.close();raise ValueError("Source revision changed. Reopen viewport to test current source.")
        if name=="viewport_export":
            from qpeo_artifacts import valid_name
            names=args.get("outputs")
            vault=self.runtime.vault
            if not vault or not self.runtime.project.write_enabled:raise ValueError("Writable project required for artifact staging.")
            if set(args)!={"outputs"} or not isinstance(names,list) or not 1<=len(names)<=8 or any(not valid_name(n,self.engine=="native") for n in names) or len(set(names))!=len(names):raise ValueError("Invalid requested viewport output names.")
            if any(set(names).intersection(j["outputs"]) for j in self.runtime.pending().values()):raise ValueError("Output reserved by another job.")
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
                rows=self.runtime.vault.ingest(result.get("artifacts"),names,"native_viewport" if self.engine=="native" else "viewport",self.revision,getattr(self.asset_temp,"originals",None))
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
        if name=="viewport_watch":
            count=args.get("count",3);interval=args.get("interval_ms",500)
            if set(args)-{"count","interval_ms"} or type(count) is not int or not 2<=count<=4 or type(interval) is not int or not 250<=interval<=1500:raise ValueError("Watch: 2–4 frames, interval 250–1500 ms.")
            blocks=[]
            for i in range(count):
                if i:time.sleep(interval/1000)
                r=self.operation("viewport_observe",{})
                blocks.extend(r["content"])
                if len(r["content"])<2:break
            return {"content":blocks,"isError":False}
        if name=="viewport_observe":
            if set(args)-{"image","if_frame"} or type(args.get("image",True)) is not bool or ("if_frame" in args and (not isinstance(args["if_frame"],str) or not re.fullmatch("[0-9a-f]{64}",args["if_frame"]))):
                raise ValueError("Invalid observation options.")
        elif args:raise ValueError("Status takes no arguments.")
        reply=self._call(("peek" if local_viewer and self.engine=="native" else "observe") if name=="viewport_observe" else "status",revision=self.revision)
        raw_data=reply.pop("frame",None)
        if reply.get("phase")=="closed":self.close();return text(reply)
        reply.update(entry=self.entry,source_revision=self.revision,origin="live_viewport",engine=self.engine,on_demand=True)
        if raw_data is None:
            if name=="viewport_observe" and reply.get("phase")!="error":
                reply.update(next="viewport_observe",retry_after_ms=350,visual_verified=False)
            return text(reply)
        if not isinstance(raw_data,str) or len(raw_data)>56000:raise ValueError("Viewport image exceeds budget.")
        try:raw=base64.b64decode(raw_data,validate=True)
        except Exception:raise ValueError("Invalid viewport image.") from None
        if not 4<=len(raw)<=42000 or raw[:2]!=b"\xff\xd8" or raw[-2:]!=b"\xff\xd9":raise ValueError("Invalid viewport JPEG.")
        reply["frame_sha256"]=hashlib.sha256(raw).hexdigest()
        if not args.get("image",True) or args.get("if_frame")==reply["frame_sha256"]:
            reply["image_omitted"]="unchanged" if args.get("if_frame")==reply["frame_sha256"] else "metadata_only"
            return text(reply)
        result=text(reply);result["content"].append({"type":"image","mimeType":"image/jpeg","data":raw_data})
        return result
