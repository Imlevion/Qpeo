"""Private, in-process Android adapter; never starts a provider or shell."""
import os
import base64
import hashlib
import json
import re
import shutil
from pathlib import Path
import tempfile
import threading
import zipfile
from urllib.parse import urlsplit, unquote

_lock = threading.RLock()
_panel = None
_http = None
_thread = None
_url = None
_home = None
_context = None
_factory = None
_links = {}


def start(home, cache, tunnel, context=None):
    global _panel, _http, _thread, _url, _home, _context, _factory, _links
    with _lock:
        if _thread and _thread.is_alive() and not _panel.exit_requested:
            return _url
        if _thread and _thread.is_alive():
            raise RuntimeError("Qpeo sedang ditutup")
        _home = Path(home).resolve()
        _home.mkdir(parents=True, exist_ok=True)
        projects = _home / "Projects"
        projects.mkdir(exist_ok=True)
        os.environ["HOME"] = str(_home)
        os.environ["TMPDIR"] = cache
        os.environ["QPEO_ANDROID_HOME"] = str(_home)
        os.environ["QPEO_ANDROID_TUNNEL_BINARY"] = tunnel
        tempfile.tempdir = cache
        import qpeo_runtime as runtime
        runtime.BASE = _home / ".qpeo-local"
        runtime.BASE.mkdir(exist_ok=True)
        _context = context
        if context is not None:
            from java import jclass
            _factory = lambda uri: jclass("id.qpeo.local.SafFolder")(_context, uri)
        _links = {}
        try:
            value=json.loads((runtime.BASE/"android-folders.json").read_text())
            if isinstance(value,dict):_links=value
        except (OSError,ValueError):pass
        if context is not None:
            from qpeo_settings import panel_html
            runtime.PANEL_HTML=panel_html(runtime.PANEL_HTML,preferences()["language"])
        _panel = panel = make_panel(runtime)
        _http, _url = runtime.panel_server(panel)
        http = _http
        # The Android WebView intercepts the only local frame. It receives
        # no control token and has a separate, opaque sandbox origin.
        if context is not None:
            class StudioHandler(http.RequestHandlerClass):
                def send_header(self, keyword, value):
                    if keyword.lower()=="content-security-policy":
                        value+="; frame-src 'self'"
                    super().send_header(keyword,value)
            http.RequestHandlerClass=StudioHandler

        def serve():
            try:
                while not panel.exit_requested:
                    http.handle_request()
            finally:
                panel.close()
                http.server_close()

        _thread = threading.Thread(target=serve, name="qpeo-panel", daemon=True)
        _thread.start()
        return _url


def save_links():
    import qpeo_runtime as runtime
    fd,tmp=tempfile.mkstemp(prefix=".folders-",dir=runtime.BASE)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(_links,f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,runtime.BASE/"android-folders.json")
    finally:Path(tmp).unlink(missing_ok=True)


def select_tree(uri):
    """Native UI only, invoked after Android's persistent tree grant."""
    if _factory is None or not _panel:raise RuntimeError("Pemilih belum siap")
    with _panel.lock:
        if _panel.phase!="idle":raise RuntimeError("Selesaikan proyek dahulu")
        bridge=_factory(uri)
        name=str(bridge.label())
        slug=re.sub(r"[^A-Za-z0-9 _-]","-",name).strip()[:50] or "Folder"
        path=_home/"Projects"/(slug+"-"+hashlib.sha256(uri.encode()).hexdigest()[:10])
        path=next((Path(k) for k,v in _links.items() if v["uri"]==uri),path)
        path.mkdir(exist_ok=True)
        _links[str(path)]={**_links.get(str(path),{}),"uri":uri,"label":"Penyimpanan HP / "+name}
        save_links()
        return json.dumps({"path":str(path),"label":_links[str(path)]["label"]})


def read_doc(bridge,path):
    encoded=bridge.read(path)
    return None if encoded is None else base64.b64decode(str(encoded),validate=True)


def encoded(raw):
    return None if raw is None else base64.b64encode(raw).decode("ascii")


def refresh_mirror(runtime, root, bridge, scope):
    """Copy only eligible project text locally before creating remote snapshots."""
    stage=Path(tempfile.mkdtemp(prefix=".saf-",dir=root.parent))
    count=total=0
    stack=[("",0)]
    try:
        while stack:
            prefix,depth=stack.pop()
            if depth>20:raise runtime.Fail("Folder terlalu dalam")
            for entry in json.loads(str(bridge.list(prefix))):
                count+=1
                if count>10000:raise runtime.Fail("Folder terlalu besar; pilih folder proyek lebih sempit")
                name=entry["name"]
                if not isinstance(name,str) or not name or "/" in name or "\\" in name or name.startswith(".") or not name.isprintable() or name in runtime.SKIP or runtime.blocked(name) or re.search(r"(?i)(credential|secret|password|token|private[_-]?key)",name):continue
                rel=prefix+"/"+name if prefix else name
                if len(rel)>240:continue
                if entry["dir"]:
                    stack.append((rel,depth+1));continue
                if Path(name).suffix.lower() not in runtime.REMOTE_EXTS or entry["size"]>runtime.MAX_FILE:continue
                try:
                    raw=read_doc(bridge,rel)
                    if raw is None or len(raw)>runtime.MAX_FILE or b"\0" in raw:continue
                    runtime.remote_secret_guard(raw.decode("utf-8"))
                except (UnicodeError,runtime.Fail):continue
                total+=len(raw)
                if total>scope*runtime.MAX_FILE:raise runtime.Fail("Folder melebihi anggaran snapshot")
                target=stage/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        old=root.with_name(".previous-"+root.name)
        if old.exists():raise runtime.Fail("Salinan pemulihan masih ada; gunakan ekspor sebelum memulai ulang")
        root.rename(old)
        try:stage.rename(root)
        except BaseException:old.rename(root);raise
        shutil.rmtree(old)
    finally:
        if stage.exists():shutil.rmtree(stage)


def preferences():
    default={"language":"en","auto":True,"readOnly":False,"provider":"claude"}
    try:
        data=json.loads((_home/".qpeo-local"/"preferences.json").read_text())
        if isinstance(data,dict):default.update(data)
    except (OSError,ValueError):pass
    return default

def device():
    if _context is None:return {}
    from java import jclass
    return json.loads(str(jclass("id.qpeo.local.Device").stats(_context)))

def credential():
    from java import jclass
    try:return str(jclass("id.qpeo.local.Device").read(_context))
    except Exception:raise RuntimeError("Unlock your phone or replace your ngrok token.") from None

def runtime_config():
    if _context is None:return None
    from java import jclass
    try:
        from qpeo_external import valid_endpoint,valid_key
        raw=str(jclass("id.qpeo.local.Device").readRuntime(_context))
        if not raw:return None
        value=json.loads(raw)
        return (valid_endpoint(value["url"]),valid_key(value["key"]))
    except Exception:return None

def save_runtime_config(url,key):
    """Native Settings dialog only; the web panel and MCP never receive credentials."""
    if not _context or not _panel:raise RuntimeError("Qpeo is not ready.")
    with _panel.lock:
        if _panel.phase!="idle":raise RuntimeError("Finish the active project before changing the runner.")
        from java import jclass
        from qpeo_external import valid_endpoint,valid_key
        payload="" if not url and not key else json.dumps({"url":valid_endpoint(url),"key":valid_key(key)})
        jclass("id.qpeo.local.Device").saveRuntime(_context,payload)

def native_config():
    if _context is None:return None
    try:
        from java import jclass
        from qpeo_native import valid_pairing
        return valid_pairing(str(jclass("id.qpeo.local.Device").readNative(_context)))
    except Exception:return None

def save_native_config(key,managed=False):
    if not _context or not _panel:raise RuntimeError("Qpeo is not ready.")
    with _panel.lock:
        if _panel.phase!="idle":
            if not managed or not key or _panel.phase not in ("prepared","active") or not _panel.project:
                raise RuntimeError("Cannot change companion in this phase.")
            bridge=_panel.project.runtime_bridge
            if bridge.local.native_enabled or bridge.status()["state"]=="pending":
                raise RuntimeError("Finish running work and disable Linux before reconnecting.")
        from java import jclass
        from qpeo_native import valid_pairing
        jclass("id.qpeo.local.Device").saveNative(_context,valid_pairing(key) if key else "")

def runtime_request(body):
    config=runtime_config()
    if not config:raise RuntimeError("External runtime is not configured.")
    from java import jclass
    try:return json.loads(str(jclass("id.qpeo.local.RuntimeHttp").request(config[0],config[1],json.dumps(body,ensure_ascii=False,separators=(",",":")))))
    except Exception:raise RuntimeError("External runtime request failed; check connection and endpoint.") from None

def local_runtime_request(body):
    if _context is None:raise RuntimeError("Android local runtime unavailable.")
    from java import jclass
    return json.loads(str(jclass("id.qpeo.local.LocalRuntimeHost").request(_context,json.dumps(body,ensure_ascii=False,separators=(",",":")))))

def viewport_request(body):
    if _context is None:raise RuntimeError("Android viewport unavailable.")
    from java import jclass
    return json.loads(str(jclass("id.qpeo.local.LiveViewport").request(_context,json.dumps(body,ensure_ascii=False,separators=(",",":")))))

def make_panel(runtime):
    from qpeo_hub import Hub, PROVIDERS
    class AndroidPanel(runtime.LocalPanel):
        def __init__(self):
            super().__init__()
            self.bridge=None
            self.external_rows=[];self.task="";self.recent_cache=[];self.reconnect_available=False;self.local_resume=False
            def probe(url,method,token,body):
                from java import jclass
                result=json.loads(str(jclass("id.qpeo.local.PublicProbe").request(url,method,token or "",body or "")))
                return result["status"],result["headers"],result["body"]
            self.hub=Hub(runtime,probe=probe if _context is not None else None);self.prefs=preferences();self.selected_provider=self.prefs["provider"]
            if _context is not None:
                self.hub.event_path=runtime.BASE/"transport.log"
                self.hub.credential=credential
                from java import jclass
                device_class=jclass("id.qpeo.local.Device")
                self.hub.save_oauth=lambda payload:device_class.saveOAuth(_context,payload)
                self.hub.load_oauth=lambda:str(device_class.readOAuth(_context))
                self.hub.target=self.selected_provider
        def persist(self):
            self.prefs["provider"]=self.selected_provider
            path=runtime.BASE/"preferences.json"
            tmp=path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.prefs));tmp.replace(path)
        def status(self):
            d=super().status()
            d["native_chat"]=bool(getattr(self,"chat",None));d["device"]=device();d["prefs"]=self.prefs;d["reconnect_available"]=self.reconnect_available and self.phase=="review"
            d["hub"]=self.hub.status(self.selected_provider)
            d["folder_recoveries"]=[{"path":path,"label":link.get("label","Phone folder")} for path,link in _links.items() if link.get("recovery")]
            d["runtime"]=self.project.runtime_bridge.status() if self.project and hasattr(self.project,"runtime_bridge") else {"configured":_context is not None,"local_available":_context is not None,"cloud_configured":bool(runtime_config()),"native_configured":bool(native_config()),"mode":"local","enabled":False,"state":"idle"}
            if self.folder and str(self.folder) in _links:d["folder"]=_links[str(self.folder)]["label"]
            if "recent" in d:self.recent_cache=[dict(row) for row in d["recent"]]
            else:d["recent"]=[dict(row) for row in self.recent_cache]
            if self.project and hasattr(self.project,"artifacts"):d["artifacts"]=self.project.artifacts.list()
            if self.phase=="prepared":d["task"]=self.task
            if self.phase=="complete" and self.result and getattr(self,"saved_outputs",None):
                d["result"]={**self.result,"outputs":self.saved_outputs}
            if self.project:
                d["visual_request"]=getattr(self.project,"visual_request",None)
                d["workspace"]={"name":Path(d["folder"]).name,"id":getattr(self.project,"workspace_id",""),
                    "trusted":getattr(self.project,"trusted",False),"duplicate":getattr(self.project,"duplicate",False),
                    "auto_saved":bool(getattr(self.project,"autosave",None)),
                    "file_count":len(self.project.baseline),"readonly":not self.project.write_enabled,
                    "provider":self.selected_provider,"access":d["phase"]=="active" and (d["native_chat"] or (self.hub.provider==self.selected_provider and self.hub.ready))}
            if self.phase=="idle":
                from qpeo_drafts import Draft
                d["trash"]=self.deleted()
                drafts=Draft.list(runtime.BASE/"workspace-drafts")
                for row in drafts:
                    row["name"]="Resume draft · "+_links.get(row["path"],{}).get("label",row["name"])
                d["recent"]=drafts+[r for r in d["recent"] if r["path"] not in {x["path"] for x in drafts}]
            for row in d.get("recent",[]):
                if row["path"] in _links and not row.get("draft"):row["name"]=_links[row["path"]]["label"]
                row["linked"]=row["path"] in _links
                row["recovery"]=bool(_links.get(row["path"],{}).get("recovery"))
            return d
        def deleted(self):
            trash=runtime.BASE/"project-trash"
            rows=[]
            for entry in sorted(trash.glob("*.json"),key=lambda x:x.stat().st_mtime_ns,reverse=True):
                folder=entry.with_suffix("")
                if not re.fullmatch("[0-9a-f]{32}",entry.stem) or not folder.is_dir() or folder.resolve()!=folder:continue
                data=json.loads(entry.read_text())
                rows.append(dict(id=entry.stem,name=data["name"]))
            return rows[:20]
        def trash_action(self,a):
            key=a.get("id")
            if self.phase!="idle" or a.get("confirm") is not True or key not in {x["id"] for x in self.deleted()}:
                raise runtime.Fail("Select a deleted project and confirm.")
            folder=runtime.BASE/"project-trash"/key
            journal=folder.with_suffix(".json")
            if a["action"]=="trash_purge":
                shutil.rmtree(folder);self.notice="Recovery copy erased."
            else:
                data=json.loads(journal.read_text())
                root=_home/"Projects";dest=root/data["relative"]
                if not dest.is_relative_to(root) or dest.resolve()!=dest or dest==root:raise runtime.Fail("Unsafe restore path")
                if dest.exists() or not dest.parent.is_dir() or any(dest.is_relative_to(Path(link)) for link in _links):
                    dest=root/("Recovered-"+key[:12])
                if dest.exists() or dest.is_symlink():raise runtime.Fail("Restore destination in use.")
                folder.rename(dest);self.notice="Restored in Qpeo Projects: "+dest.name
            journal.unlink();self.recent_cache=[]
            return self.status()
        def delete_project(self,a):
            if self.phase!="idle" or a.get("confirm") is not True:
                raise runtime.Fail("Finish the current project and confirm deletion.")
            raw=a.get("path")
            if not isinstance(raw,str):
                raise runtime.Fail("Select a project folder.")
            if raw not in {r["path"] for r in self.status().get("recent",[])}:
                # Only a listed child of the in-app Qpeo project picker may be
                # removed this way. Re-enumerate the page, rather than trust input.
                parent=a.get("picker_parent")
                if not isinstance(parent,str):
                    raise runtime.Fail("Select a recent or listed project.")
                page=self.browse({"path":parent,"offset":a.get("picker_offset",0),"for_new":False})
                if raw not in {r["path"] for r in page["items"]}:
                    raise runtime.Fail("Project is no longer listed in this folder.")
            path=Path(raw);root=_home/"Projects"
            if path==root or not path.is_relative_to(root) or path.resolve()!=path or not path.is_dir():
                raise runtime.Fail("Only an existing project folder can be removed.")
            from qpeo_drafts import Draft
            def overlap(a,b):return a.is_relative_to(b) or b.is_relative_to(a)
            if any(overlap(path,Path(r["path"])) for r in Draft.list(runtime.BASE/"workspace-drafts")):
                raise runtime.Fail("Resume or discard the saved draft before removing this project.")
            link=_links.get(raw)
            if any(overlap(path,Path(p)) and (p!=raw or v.get("recovery")) for p,v in _links.items()):
                raise runtime.Fail("Resolve linked projects or interrupted saves first.")
            mode=a.get("mode")
            if mode not in (("unlink","delete") if link else ("delete",)):
                raise runtime.Fail("Invalid project removal mode.")
            trash=runtime.BASE/"project-trash";trash.mkdir(exist_ok=True,mode=0o700)
            moved=trash/__import__("secrets").token_hex(16)
            from qpeo_drafts import atomic_json
            def record():
                atomic_json(moved.with_suffix(".json"),dict(name=link["label"] if link else path.name,relative=str(path.relative_to(root)) if not link else "Recovered-"+moved.name[:12]))
            if link and mode=="delete":
                # Never delete a different linked project nested in the selected SAF tree.
                def tree_id(uri):return unquote(urlsplit(uri).path.split("/tree/",1)[-1]).rstrip("/")
                selected=tree_id(link["uri"])
                for p,v in _links.items():
                    other=tree_id(v["uri"])
                    if p!=raw and (other==selected or other.startswith(selected+"/") or selected.startswith(other+"/")):
                        raise runtime.Fail("Remove overlapping phone-folder links first.")
                try:
                    bridge=_factory(link["uri"])
                    try:
                        bridge.snapshotProject(str(moved))
                        record()
                    except Exception:
                        shutil.rmtree(moved,ignore_errors=True)
                        raise
                    if not bridge.deleteProject():raise OSError("Android refused folder deletion")
                except Exception as ex:
                    raise runtime.Fail("Phone folder was not confirmed deleted: "+str(ex)[:140]) from None
            # Move out of the project catalog before cleanup; never follow symlink children.
            if link:moved=trash/__import__("secrets").token_hex(16)
            else:record()
            try:path.rename(moved)
            except OSError as ex:raise runtime.Fail("Could not remove local project folder: "+str(ex)[:120]) from None
            if link:
                _links.pop(raw);save_links()
            last=runtime.BASE/"android-last-project.json"
            try:
                previous=Path(json.loads(last.read_text())["path"])
                if previous.is_relative_to(path):last.unlink()
            except (OSError,ValueError,KeyError,TypeError):pass
            registry=runtime.BASE/"workspace-ids.json"
            if registry.exists():
                from qpeo_drafts import atomic_json
                ids=json.loads(registry.read_text())
                location="tree:"+link["uri"] if link else "dir:"+str(path)
                ids.pop(hashlib.sha256(location.encode()).hexdigest(),None)
                atomic_json(registry,ids)
            self.recent_cache=[]
            try:
                if link:shutil.rmtree(moved)
            except OSError:
                self.notice="Project removed from the list, but temporary cleanup failed."
                return self.status()
            self.notice="Project removed; original phone files kept." if mode=="unlink" else "Project deleted. Restore from Manage projects."
            return self.status()
        def new_workspace_temp(self):
            from qpeo_drafts import Draft
            return Draft(runtime.BASE/"workspace-drafts")
        def checkpoint(self):
            if self.project and self.temp and hasattr(self.temp,"write"):
                self.temp.write(self.project,self.task)
        def prepare(self,a):
            if self.phase!="idle":raise runtime.Fail("Selesaikan proyek dahulu")
            stats=device()
            if stats:
                if stats["low"] or stats["free"]<64:raise runtime.Fail("Low memory or storage. Free resources before opening a project.")
                budget=max(1,min(512,stats["available"]//8,stats["free"]//4))
                a=dict(a,scope=min(runtime.integer(a.get("scope",64),1,512),budget))
            mode=a.get("mode")
            raw=a.get("path") if mode=="existing" else a.get("parent")
            given=Path(str(raw or "~/Projects")).expanduser().resolve()
            from qpeo_drafts import Draft
            if mode=="existing" and any(x["path"]==str(given) for x in Draft.list(runtime.BASE/"workspace-drafts")):
                raise runtime.Fail("A saved draft exists for this folder. Resume it from Recent projects.")
            link=_links.get(str(given)) if mode=="existing" else None
            for path in _links:
                if given.is_relative_to(Path(path)) and not link:raise runtime.Fail("Pilih folder HP melalui pemilih Android, bukan subfolder salinan")
            self.bridge=None;self.external_rows=[]
            if link:
                if link.get("recovery"):raise runtime.Fail("Ada hasil simpan yang belum tuntas. Salinan pemulihan disimpan pada Qpeo; pilih folder lain dahulu.")
                try:
                    self.bridge=_factory(link["uri"])
                    refresh_mirror(runtime,given,self.bridge,runtime.integer(a.get("scope",64),1,512))
                except Exception as ex:
                    self.bridge=None
                    raise runtime.Fail("Folder HP tidak dapat dibaca: "+str(ex)[:150]) from ex
            super().prepare(a)
            self.task=""
            self.reconnect_available=False
            self.previous_provider=None;self.restored_draft=False
            self.configure_project()
            self.checkpoint()
        def configure_project(self):
            from qpeo_drafts import atomic_json
            registry=runtime.BASE/"workspace-ids.json"
            try:ids=json.loads(registry.read_text())
            except FileNotFoundError:ids={}
            link=_links.get(str(self.folder))
            location="tree:"+link["uri"] if link else "dir:"+str(self.folder.resolve())
            self.identity_key=hashlib.sha256(location.encode()).hexdigest()
            entry=ids.get(self.identity_key,{})
            stamp="tree" if link else str(self.folder.stat().st_ino)
            if entry.get("stamp")!=stamp:entry={}
            wid=entry.get("id") or getattr(self.project,"workspace_id",None) or os.urandom(8).hex()
            self.project.workspace_id=wid
            self.project.trusted=entry.get("trusted") is True and self.project.write_enabled and not self.restored_draft
            self.project.autosave=None
            self.saved_outputs=[]
            self.project.preview_capable=True
            from qpeo_external import ExternalRuntime
            from qpeo_local_runtime import LocalRuntime, RuntimeManager
            from qpeo_native import NativeBridge
            from qpeo_assets import AssetResolver
            from qpeo_artifacts import ArtifactVault
            self.project.artifacts=ArtifactVault(Path(self.temp.name)/"artifact-vault",tempfile.gettempdir())
            self.project.runtime_bridge=RuntimeManager(
                LocalRuntime(self.project,local_runtime_request,lambda:_context is not None,runtime.remote_secret_guard,viewport_request if _context is not None else None,AssetResolver(self.folder,self.bridge,tempfile.gettempdir(),self.project.artifacts),self.project.artifacts,NativeBridge(native_config) if _context is not None else None,journal=Path(self.temp.name)/"native-job.json"),
                ExternalRuntime(self.project,runtime_request,runtime_config,runtime.remote_secret_guard))
            label=_links.get(str(self.folder),{}).get("label",self.folder.name)
            if _context is not None:self.project.runtime_bridge.local.resources=device
            self.project.compact_mobile=True
            self.identity_row={"id":wid,"stamp":stamp,"label":label,"trusted":entry.get("trusted",False)}
            self.project.duplicate=any(k!=self.identity_key and Path(v["label"]).name.strip().casefold()==Path(label).name.strip().casefold() for k,v in ids.items())
            ids[self.identity_key]=self.identity_row
            atomic_json(registry,ids)
            self.project.instructions=f"[{wid}] Native/GPU or Three.js/WebGL2 over DOM. Check 3D angles. Reuse paths. Batch writes+run, chain jobs. No sleep loops. Report blockers or final paths only. Never paste logs/code unless asked."
            project=self.project
            project.visual_request=None
            def notify(kind):
                # Coalesce repeated provider polls. No source, path or credentials in notifications.
                if project.visual_request!=kind:
                    project.visual_request=kind
                    if _context is not None:
                        try:
                            from java import jclass
                            jclass("id.qpeo.local.Device").workflowNotice(_context,kind)
                        except Exception:pass
                hint="Retry after project permission is granted. Stay in Qpeo."
                if kind=="native_runtime":
                    hint=("Pairing saved. Review Linux access in this project." if native_config() else
                          "Open Qpeo Runtime, start Linux, connect and grant access in this project. Installation unknown.")
                    hint+=" Retry runtime_capabilities. Do not substitute another renderer or sandbox."
                return {"content":[{"type":"text","text":json.dumps({"status":"owner_action","action":kind,"visual_verified":False,"next":hint},separators=(",",":"))}],"isError":False}
            def visual_started(kind):
                if _context is not None:
                    try:
                        from java import jclass
                        jclass("id.qpeo.local.Device").workflowNotice(_context,kind)
                    except Exception:pass
            project.visual_started=visual_started
            project.owner_action=notify
            def clear_request():
                project.visual_request=None
                if _context is not None:
                    try:
                        from java import jclass
                        jclass("id.qpeo.local.Device").workflowNotice(_context,"")
                    except Exception:pass
            project.clear_visual_request=clear_request
            original_run=project.run
            def journaled_run(packet):
                before=project.preview_revision
                result=original_run(packet)
                if project.preview_revision!=before:
                    self.checkpoint()
                    if project.trusted and not (result.get("error") or result.get("reason") or result.get("stopped_at")):
                        try:
                            saved=self.auto_apply(project,result)
                            if saved:
                                result.update(stage_only=False,applied_to_project=True,project_backup=saved["backup"])
                                self.checkpoint()
                        except Exception as exc:
                            project.trusted=False
                            self.notice="Auto-apply paused. Review the draft. "+str(exc)[:110]
                            result.update(error=self.notice,stage_only=True)
                result.pop("_undo_paths",None)
                return result
            project.run=journaled_run
        def auto_apply(self,project,result):
            if project is not self.project or not project.write_enabled:raise runtime.Fail("Workspace changed")
            rows=result.get("results",[])
            paths={x["result"]["path"] for x in rows if x["tool"] in ("edit","write") and x["result"].get("verified")}
            if any(x["tool"]=="undo" for x in rows):
                paths=set(result.pop("_undo_paths",()))
            changes=[]
            for label in sorted(paths):
                before=project.baseline[label]
                after=runtime.digest(project.e.data(project.e.path(label))[0])
                if before==after:continue
                if self.bridge:
                    raw=read_doc(self.bridge,label)
                    if (runtime.digest(raw) if raw is not None else None)!=before:raise runtime.Fail("Original phone file changed")
                changes.append((label,before,after))
            if not changes:return
            saved=project.apply(changes)
            if not saved.get("verified"):raise runtime.Fail(saved.get("error","Save incomplete"))
            if self.bridge:
                from qpeo_saf_recovery import prepare,retry
                engine=project.original
                backup=saved["backup"]
                link=_links[str(self.folder)]
                self.external_rows=prepare(runtime,engine,backup)
                link["recovery"]=backup;save_links()
                retry(runtime,engine,self.bridge,backup,read_doc,encoded)
                link.pop("recovery");save_links()
                shutil.rmtree(runtime.BASE/"android-recovery"/backup,ignore_errors=True)
            for label,_,after in changes:project.baseline[label]=after
            project.autosave=saved
            return saved
        def start(self):
            if self.phase!="prepared":raise runtime.Fail("Pilih folder dulu")
            if _context is not None and not device()["configured"]:raise runtime.Fail("Connect ngrok in AI connection first.")
            self.hub.target=self.selected_provider
            self.local_resume=self.reconnect_available and not getattr(self,"restored_draft",False)
            self.stop_event=threading.Event();self.phase="connecting";self.notice="";self.reconnect_available=False
            project=self.project;provider=self.selected_provider;stop=self.stop_event
            def work():
                attached=False
                try:
                    until=__import__("time").monotonic()+240
                    if not self.hub.ready and self.hub.thread and self.hub.thread.is_alive() and self.hub.error:
                        self.hub.thread.join(timeout=25)
                    if not stop.is_set():self.hub.start()
                    while not stop.is_set() and not self.hub.ready:
                        if self.hub.error:raise runtime.Fail(self.hub.error)
                        if __import__("time").monotonic()>until:raise runtime.Fail("Koneksi belum siap")
                        stop.wait(.2)
                    if not stop.is_set():
                        self.hub.attach(provider,project);attached=True
                        with self.lock:
                            if not stop.is_set():
                                self.endpoint=self.hub.resource(provider);self.key=self.hub.keys[provider];self.phase="active";self.local_resume=False
                        while not stop.wait(.25):
                            if not self.hub.ready or __import__("time").monotonic()>project.deadline:break
                except Exception as ex:
                    with self.lock:self.notice="Koneksi berhenti: "+str(ex)[:160]
                finally:
                    # A lost relay is not an owner request to terminate compute.
                    # Expiry revokes MCP even while an already submitted local chain drains.
                    interrupted=not stop.is_set() and (not self.hub.ready or attached)
                    if attached:self.hub.detach(preserve_runtime=interrupted)
                    if not interrupted:project.runtime_bridge.close()
                    project.session.stop()
                    with self.lock:
                        project.clear_visual_request()
                        self.reconnect_available=interrupted;self.local_resume=False
                        self.endpoint=None;self.key=None
                        if interrupted:
                            self.notice=("Remote access expired. Local work retained." if self.hub.ready else "Connection interrupted. Staged work retained.")+" Reconnect to resume, or stop and review."
                        try:self.changes=project.changed();self.phase="review"
                        except Exception as ex:self.notice="Tinjauan gagal: "+str(ex)[:120];self.result={"error":self.notice};self.phase="complete"
            self.thread=threading.Thread(target=work,daemon=True,name="qpeo-project-session");self.thread.start()
        def close(self):
            # Preserve a durable local draft when the service ends; an explicit
            # discard/reset deletes it instead. Remote grants are never persisted.
            self.stop_preview()
            if self.stop_event:self.stop_event.set()
            if self.thread and self.thread.is_alive():self.thread.join(timeout=18)
            if self.project and hasattr(self.project,"runtime_bridge"):
                self.project.runtime_bridge.close()
                self.checkpoint()
            self.hub.close()
        def output_targets(self,rows,targets):
            from qpeo_artifacts import valid_name
            if not isinstance(targets,dict) or (targets and set(targets)!={r["path"] for r in rows}):
                raise runtime.Fail("Output list changed. Review again.")
            reserved=set(self.project.baseline)|{label for label,_,_ in self.changes}
            result={}
            for row in rows:
                path=row["path"]
                dest=targets.get(path,row.get("destination",path.removeprefix("artifacts/")))
                if not valid_name(dest,native=True) or dest in reserved:
                    raise runtime.Fail("Choose a valid unused project path for "+path)
                result[path]=dest
                reserved.add(dest)
            return result
        def action(self,a):
            with self.lock:
                if not isinstance(a,dict):return super().action(a)
                name=a.get("action")
                if name=="native_chat":
                    from qpeo_chat import Chat
                    if (self.phase!="prepared" or not self.project or self.selected_provider=="custom"
                            or a.get("workspace")!=self.project.workspace_id or a.get("confirm") is not True
                            or not isinstance(a.get("task"),str) or len(a["task"])>2400):
                        raise runtime.Fail("Select a workspace and provider first")
                    if self.project.runtime_bridge.cloud.enabled:
                        raise runtime.Fail("Disable cloud runtime first")
                    if self.hub.ready or (self.hub.thread and self.hub.thread.is_alive()):
                        raise runtime.Fail("Stop MCP relay first")
                    self.task=a["task"].strip()
                    self.checkpoint()
                    self.project.trusted=False
                    self.project.idle_seconds=float("inf")
                    self.project.refresh()
                    self.chat=Chat(runtime,self)
                    self.stop_event=stop=threading.Event()
                    self.phase="active";self.notice="Native chat • local";self.reconnect_available=False
                    project=self.project
                    def watch():
                        while not stop.wait(.3) and self.chat.active(self):pass
                        with self.lock:
                            self.chat=None
                            project.session.stop()
                            project.runtime_bridge.close()
                            project.clear_visual_request()
                            try:self.changes=project.changed();self.phase="review"
                            except Exception:
                                self.phase="complete";self.result={"error":"Review failed"}
                    self.thread=threading.Thread(target=watch,daemon=True)
                    self.thread.start()
                    return self.status()
                if getattr(self,"chat",None) and (name in ("hub_select","hub_connect") or
                        (name=="runtime_enable" and a.get("mode")=="cloud")):
                    raise runtime.Fail("Stop Native Chat first")
                if name=="trust_workspace":
                    p=self.project
                    if not p or self.phase!="prepared" or a.get("workspace")!=p.workspace_id or not p.write_enabled or type(a.get("enable")) is not bool:
                        raise runtime.Fail("Select a writable project first")
                    if a["enable"] and (a.get("confirm") is not True or p.changed()):
                        raise runtime.Fail("Confirm auto-apply on a clean workspace")
                    from qpeo_drafts import atomic_json
                    registry=runtime.BASE/"workspace-ids.json"
                    ids=json.loads(registry.read_text())
                    ids[self.identity_key]["trusted"]=a["enable"]
                    atomic_json(registry,ids)
                    p.trusted=a["enable"]
                    return self.status()
                if name=="draft_prompt":
                    if self.phase!="prepared" or not self.project or a.get("workspace")!=self.project.workspace_id:
                        raise runtime.Fail("Select the project again.")
                    task=a.get("task","")
                    if not isinstance(task,str) or len(task)>2400:raise runtime.Fail("Invalid task.")
                    return json.loads(project_handoff(task.strip()))
                if name in ("trash_restore","trash_purge"):return self.trash_action(a)
                if name=="delete_project":return self.delete_project(a)
                if name=="folder_recover":
                    if self.phase not in ("idle","complete") or a.get("confirm") is not True:raise runtime.Fail("Finish other work and confirm the folder recovery.")
                    path=a.get("path");link=_links.get(path) if isinstance(path,str) else None
                    if not link or not link.get("recovery"):raise runtime.Fail("No pending folder save.")
                    backup=link["recovery"]
                    try:
                        from qpeo_saf_recovery import retry
                        engine=runtime.Engine(Path(path),runtime.BASE,False)
                        bridge=_factory(link["uri"])
                        rows=retry(runtime,engine,bridge,backup,read_doc,encoded)
                        link.pop("recovery");save_links()
                        shutil.rmtree(runtime.BASE/"android-recovery"/backup,ignore_errors=True)
                        if self.phase=="complete" and str(self.folder)==path:
                            self.result={"applied":True,"verified":True,"files":[r["path"] for r in rows],"backup":backup}
                            self.external_rows=rows;self.bridge=bridge
                        self.notice="Interrupted folder save completed and verified."
                    except Exception as ex:
                        link["recovery"]=backup
                        raise runtime.Fail("Folder recovery stopped safely: "+str(ex)[:140]) from None
                    return self.status()
                if name=="restore_draft":
                    if self.phase!="idle":raise runtime.Fail("Finish or suspend the current project first.")
                    from qpeo_drafts import Draft,restore
                    if not isinstance(a.get("draft"),str):raise runtime.Fail("Select a saved draft.")
                    draft=Draft(runtime.BASE/"workspace-drafts",a["draft"])
                    folder,project,task=restore(runtime,draft)
                    link=_links.get(str(folder))
                    if link and link.get("recovery"):raise runtime.Fail("Resolve the incomplete folder save before resuming.")
                    bridge=_factory(link["uri"]) if link else None
                    self.temp=draft;self.folder=folder;self.project=project;self.task=task;self.bridge=bridge
                    self.external_rows=[];self.reconnect_available=False;self.previous_provider=None;self.restored_draft=True
                    try:
                        self.configure_project();self.changes=project.changed();self.phase="review"
                        self.reconnect_available=True
                        self.notice="Draft restored. Runtime consent and connection must be renewed before execution."
                    except BaseException:
                        self.temp=None;self.folder=None;self.project=None;self.bridge=None;self.phase="idle"
                        raise
                    return self.status()
                if name=="suspend":
                    if self.phase not in ("prepared","review") or not self.project:
                        raise runtime.Fail("Stop access and review before suspending.")
                    if self.thread and self.thread.is_alive():raise runtime.Fail("Wait for connection cleanup.")
                    if self.project.runtime_bridge.status()["state"]=="pending":
                        raise runtime.Fail("Reconnect to finish or cancel the pending job before suspending.")
                    if self.phase=="prepared" and "task" in a:
                        task=a["task"]
                        if not isinstance(task,str) or len(task)>2400:raise runtime.Fail("Task must be at most 2400 characters")
                        self.task=task.strip()
                    self.project.runtime_bridge.close();self.checkpoint()
                    # clear without deleting the durable staging directory
                    self.temp=None;self.clear();self.reconnect_available=False
                    return self.status()
                if name=="resume":
                    if self.phase!="review" or not self.reconnect_available or not self.project:
                        raise runtime.Fail("No interrupted project to reconnect.")
                    self.phase="prepared"
                    if getattr(self,"restored_draft",False):
                        self.restored_draft=False;self.reconnect_available=False
                        return self.status()
                    try:self.start()
                    except Exception:
                        self.phase="review";self.reconnect_available=True
                        raise
                    return self.status()
                if name in ("discard","reset","apply","exit") and self.project and hasattr(self.project,"runtime_bridge"):
                    if name in ("discard","reset") and self.phase not in ("prepared","review","complete","idle"):
                        raise runtime.Fail("Stop access before closing the project.")
                    if name=="apply" and self.phase=="review":
                        if self.project.runtime_bridge.status()["state"]=="pending":
                            raise runtime.Fail("Reconnect to inspect the pending job, or discard the project.")
                    elif name in ("discard","reset","exit"):
                        self.project.runtime_bridge.close()
                        self.reconnect_available=False
                if name=="start":
                    if self.phase!="prepared":raise runtime.Fail("Choose a project first")
                    task=a.get("task","")
                    if not isinstance(task,str) or len(task)>2400:raise runtime.Fail("Task must be at most 2400 characters")
                    self.task=task.strip()
                    self.checkpoint()
                if name in ("artifact_save","artifact_discard","artifact_save_all"):
                    if self.phase not in ("active","review") or not self.project or not hasattr(self.project,"artifacts") or not self.project.write_enabled or a.get("confirm") is not True:raise runtime.Fail("Confirm this local artifact action in an active or reviewed writable project.")
                    if "workspace" in a and a["workspace"]!=self.project.workspace_id:raise runtime.Fail("Workspace changed.")
                    if name=="artifact_save_all":
                        count=0
                        with self.hub.lock:
                            pending=self.project.artifacts.pending()
                            targets=self.output_targets(pending,a.get("destinations",{}))
                            for artifact in pending:
                                try:self.project.artifacts.save(artifact["path"],self.folder,self.bridge,targets[artifact["path"]]);count+=1
                                except Exception as ex:
                                    self.notice=f"{count} file(s) saved; {artifact['path']} could not be saved: "+str(ex)[:120]
                                    return self.status()
                        self.notice=f"{count} generated file(s) saved and verified."
                        return self.status()
                    path=a.get("path")
                    if not isinstance(path,str):raise runtime.Fail("Invalid artifact path.")
                    try:
                        with self.hub.lock:
                            if name=="artifact_save":
                                item=self.project.artifacts.records[path]
                                targets=self.output_targets([item],{path:a["destination"]} if "destination" in a else {})
                                row=self.project.artifacts.save(path,self.folder,self.bridge,targets[path])
                                self.notice="Saved and verified: "+row["destination"]
                            else:
                                self.project.artifacts.discard(path)
                                self.notice="Discarded staged output: "+path
                    except Exception as ex:raise runtime.Fail("Artifact action failed: "+str(ex)[:140]) from None
                    return self.status()
                if name=="apply" and self.phase=="review" and self.project:
                    project=self.project
                    pending=project.artifacts.pending()
                    if pending and (not project.write_enabled or a.get("workspace")!=project.workspace_id
                            or a.get("outputs")!=[r["path"] for r in pending]):
                        raise runtime.Fail("Generated files changed. Review the list and save again.")
                    if self.bridge:
                        for label,before,_ in self.changes:
                            raw=read_doc(self.bridge,label)
                            if (runtime.digest(raw) if raw is not None else None)!=before:
                                raise runtime.Fail("Original changed. Review before saving: "+label)
                    targets=self.output_targets(pending,a.get("destinations",{}))
                    for r in pending:
                        try:project.artifacts.save(r["path"],self.folder,self.bridge,targets[r["path"]])
                        except Exception as ex:
                            raise runtime.Fail("Save incomplete. Draft retained. "+r["path"]+": "+str(ex)[:120]) from None
                    saved=[r.get("destination",r["path"]) for r in project.artifacts.list() if r["saved"]]
                    project.runtime_bridge.close()
                    self.reconnect_available=False
                    self.saved_outputs=saved
                    if not self.changes and saved and not project.autosave:
                        self.result={"applied":True,"verified":True,"files":saved,"outputs":saved}
                        self.phase="complete";self.temp.cleanup();self.temp=None;self.project=None
                        return self.status()
                if name=="runtime_enable":
                    if self.phase not in ("prepared","active") or not self.project or type(a.get("enable")) is not bool:raise runtime.Fail("Select a project first.")
                    if a["enable"] and a.get("confirm") is not True:raise runtime.Fail("Confirm runtime execution for this workspace.")
                    try:
                        with self.hub.lock:self.project.runtime_bridge.enable(a["enable"],a.get("mode","local"))
                    except ValueError as ex:raise runtime.Fail(str(ex)) from None
                    if a["enable"] and (self.project.visual_request==a.get("mode","local")+"_runtime" or (a.get("mode")=="native" and self.project.visual_request=="local_runtime")):self.project.clear_visual_request()
                    return self.status()
                if name=="settings":
                    lang=a.get("language")
                    if lang not in ("en","id") or any(type(a.get(k)) is not bool for k in ("auto","readOnly")):raise runtime.Fail("Invalid settings")
                    self.prefs.update(language=lang,scope=runtime.integer(a.get("scope",self.prefs.get("scope",64)),1,512),auto=a["auto"],readOnly=a["readOnly"]);self.persist()
                    from qpeo_settings import panel_html
                    runtime.PANEL_HTML=panel_html(runtime.PANEL_HTML,lang)
                    return self.status()
                if name=="hub_select":
                    p=a.get("provider")
                    if p not in PROVIDERS or self.phase in ("connecting","stopping"):raise runtime.Fail("Wait until the connection is stable")
                    if self.phase=="active" and p!=self.selected_provider:
                        if a.get("confirm") is not True:raise runtime.Fail("Confirm workspace transfer")
                        old=self.selected_provider
                        self.hub.switch_provider(p)
                        self.previous_provider=old
                        self.endpoint=self.hub.resource(p);self.key=self.hub.keys[p]
                    self.selected_provider=p;self.hub.target=p;self.persist();return self.status()
                if name=="hub_connect":
                    self.hub.target=self.selected_provider
                    self.hub.start();self.hub.allow_pairing(self.selected_provider);return self.status()
                if name=="hub_manual":
                    if self.phase in ("connecting","stopping"):raise runtime.Fail("Wait until the connection is stable")
                    try:self.hub.manual_client(self.selected_provider,runtime.string(a.get("redirect"),1500))
                    except ValueError as ex:raise runtime.Fail(str(ex)) from None
                    return self.status()
                if name=="hub_approve":
                    decision=a.get("approve")
                    if type(decision) is not bool:raise runtime.Fail("Persetujuan diperlukan")
                    self.hub.approve(self.selected_provider,runtime.string(a.get("id"),100),decision);return self.status()
                if name=="hub_revoke":
                    self.hub.revoke(self.selected_provider);return self.status()
                if name=="hub_stop":
                    if self.phase in ("active","connecting","stopping"):raise runtime.Fail("Hentikan akses proyek dahulu")
                    self.hub.stop_event.set();return self.status()
                if name=="apply" and self.phase=="review" and not self.changes and self.project.autosave:
                    self.result=self.project.autosave
                    self.phase="complete";self.temp.cleanup();self.temp=None;self.project=None
                    return self.status()
                if self.bridge and a.get("action")=="apply" and self.phase=="review":
                    try:
                        for label,before,after in self.changes:
                            raw=read_doc(self.bridge,label)
                            if (None if raw is None else runtime.digest(raw))!=before:
                                raise runtime.Fail("File asli berubah: "+label+". Tidak ada file yang disimpan.")
                    except Exception as ex:raise runtime.Fail(str(ex)[:180]) from ex
                    engine=self.project.original
                    super().action(a)
                    if not self.result.get("verified"):return self.status()
                    backup=self.result["backup"]
                    link=_links[str(self.folder)]
                    try:
                        from qpeo_saf_recovery import prepare,retry
                        self.external_rows=prepare(runtime,engine,backup)
                        # Journal the pending external write before its first mutation.
                        link["recovery"]=backup;save_links()
                        retry(runtime,engine,self.bridge,backup,read_doc,encoded)
                        link.pop("recovery");save_links()
                        shutil.rmtree(runtime.BASE/"android-recovery"/backup,ignore_errors=True)
                        self.notice="Folder HP tersimpan dan diverifikasi."
                    except Exception as ex:
                        self.result.update(applied=False,verified=False,partial=True,error="Phone folder save incomplete. Retry from Qpeo; reviewed copy and backup retained. "+str(ex)[:100])
                        self.notice=self.result["error"]
                        # If preparing the recovery journal itself failed, use the
                        # verified reviewed mirror as the legacy recovery copy.
                        recovery=runtime.BASE/"android-recovery"/backup
                        if not recovery.exists():
                            try:recovery.parent.mkdir(exist_ok=True);shutil.copytree(engine.root,recovery)
                            except OSError:pass
                        link["recovery"]=backup;save_links()
                    return self.status()
                if self.bridge and a.get("action")=="rollback" and self.phase=="complete":
                    if not self.result or not self.result.get("verified") or not self.external_rows:
                        raise runtime.Fail("Rollback otomatis hanya tersedia untuk simpan folder HP yang lengkap.")
                    engine=runtime.Engine(self.folder,runtime.BASE,False)
                    backup=engine.state/"remote-project-backups"/self.result["backup"]
                    try:
                        for row in self.external_rows:
                            raw=read_doc(self.bridge,row["path"])
                            if raw is None or runtime.digest(raw)!=row["after"]:raise runtime.Fail("File HP berubah; rollback dibatalkan")
                        for row in reversed(self.external_rows):
                            after=(engine.root/row["path"]).read_bytes()
                            if row["before"]:self.bridge.write(row["path"],encoded((backup/row["file"]).read_bytes()),encoded(after))
                            else:self.bridge.deleteCreated(row["path"],encoded(after))
                    except Exception as ex:raise runtime.Fail("Rollback folder HP tidak tuntas; backup dipertahankan: "+str(ex)[:150]) from ex
                    return super().action(a)
                return super().action(a)
    return AndroidPanel()


def pairing_notice():
    """Private service interface. Never return client credentials or redirect URLs."""
    panel=_panel
    if not panel or panel.exit_requested:return ""
    if not panel.lock.acquire(False):return "busy"
    try:
        hub=panel.hub
        if not hub.lock.acquire(False):return "busy"
        try:
            state=hub.status(panel.selected_provider)
            if not state["ready"] or not state["pending"]:return ""
            item=state["pending"][0]
            ttl=int((hub.pending[item["id"]]["until"]-__import__("time").monotonic())*1000)
            if ttl<=0:return ""
            return json.dumps(dict(item,provider_id=panel.selected_provider,ttl=ttl))
        finally:hub.lock.release()
    finally:panel.lock.release()

def decide_pairing(provider,ident,allow):
    panel=_panel
    if not panel or type(allow) is not bool:return False
    with panel.lock,panel.hub.lock:
        hub=panel.hub
        if panel.exit_requested or provider!=panel.selected_provider or not hub.ready or hub.stop_event.is_set():return False
        hub.purge()
        rec=hub.pending.get(ident)
        if not rec or rec["provider"]!=provider or rec["decision"] is not None:return False
        hub.approve(provider,ident,allow)
        return True

def running():
    return bool(_thread and _thread.is_alive() and not _panel.exit_requested)


def stop():
    with _lock:
        if _panel:
            _panel.exit_requested = True
            if _panel.stop_event:
                _panel.stop_event.set()


def stop_and_wait():
    stop()
    if _thread:
        _thread.join(timeout=22)


def export_project():
    """Export only saved project data, no snapshot, credential or runtime state."""
    with _lock:
        if not _panel:
            raise RuntimeError("Buka proyek dahulu")
        with _panel.lock:
            if _panel.phase != "complete" or not _panel.folder:
                raise RuntimeError("Simpan proyek sebelum mengekspor")
            import qpeo_runtime as runtime
            root = runtime.remote_project_root(_panel.folder)
            fd, path = tempfile.mkstemp(prefix="qpeo-export-", suffix=".zip")
            os.close(fd)
            try:
                engine = runtime.Engine(root, runtime.BASE, False)
                with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                    for rel in runtime.chat_share(root, 512):
                        target = runtime.remote_project_path(engine, rel)
                        z.write(target, rel)
                    # Include verified ordinary binary/data assets (not private/hidden paths).
                    from qpeo_assets import AssetResolver
                    resolver=AssetResolver(root,_panel.bridge,tempfile.gettempdir())
                    inventory=resolver.inventory(native=True)
                    if inventory["limited"]:raise RuntimeError("Asset inventory limit reached; export a narrower project or use its saved folder directly.")
                    existing=set(z.namelist())
                    listed=[r["path"] for r in inventory["assets"] if r["path"] not in existing]
                    if listed:
                        temp,paths=resolver.snapshot(listed,native=True)
                        try:
                            for rel in paths:z.write(Path(temp.name)/rel,rel)
                        finally:temp.cleanup()
                return path
            except BaseException:
                Path(path).unlink(missing_ok=True)
                raise

def connection_value(kind):
    if not _panel:raise RuntimeError("Koneksi belum siap")
    with _panel.lock:
        if kind=="provider":return _panel.selected_provider
        if kind in ("client_id","client_secret"):
            return _panel.hub.manual_value(_panel.selected_provider,kind)
        status=_panel.hub.status(_panel.selected_provider)
        if kind not in ("url","key") or not status.get("ready"):raise RuntimeError("Koneksi belum siap")
        return status[kind]

def project_handoff(draft_task=None):
    """Only the Android UI can ask for this; never a remote MCP tool."""
    if not _panel:raise RuntimeError("Activate a project first")
    with _panel.lock:
        d=_panel.status();w=d.get("workspace",{})
        if not w.get("access") and not (draft_task is not None and d["phase"]=="prepared" and w):raise RuntimeError("Activate a project first")
        if d.get("native_chat") and w.get("access"):
            chat=_panel.chat
            if chat.busy:raise RuntimeError("Job running")
            return json.dumps({"provider":chat.provider,"tag":chat.tag,"prompt":chat.prompt(_panel.task)})
        name=d["folder"] if str(_panel.folder) in _links else _panel.folder.name
        prompt="Qpeo "+json.dumps(name,ensure_ascii=False)+" ["+w["id"]+"]. Start with Qpeo tree {} for workspace ID + assets. Work silently. Only final paths or blocker, no code/logs."
        if w["readonly"]:prompt+=" Read only."
        if getattr(_panel,"previous_provider",None):
            from qpeo_hub import PROVIDERS
            prompt+=" Resume after switching from "+PROVIDERS[_panel.previous_provider]+"."
        rt=d.get("runtime",{})
        if rt.get("job") and rt.get("state")=="pending":prompt+=" Poll existing jobs "+", ".join(j["job"] for j in rt.get("active_jobs") or [{"job":rt["job"]}])+"."
        prompt+="\n\n"+((draft_task if draft_task is not None else _panel.task) or "Ask what I want to do.")
        return json.dumps({"provider":w["provider"],"prompt":prompt},ensure_ascii=False)


# Android-only, user-initiated visual feedback. No MCP operation can read an
# arbitrary render path, launch a WebView, request device screenshots or run code.
def _visual_project(expected=None,local_only=False):
    import time
    if not _panel or not _panel.project:raise RuntimeError("Activate a project first")
    p=_panel.project
    if expected is not None and p.workspace_id!=expected:raise RuntimeError("Preview workspace changed")
    if local_only:
        if _panel.phase=="active" and not (_panel.stop_event and _panel.stop_event.is_set()):return p
        if _panel.phase=="connecting" and getattr(_panel,"local_resume",False):return p
        if _panel.phase=="review" and _panel.reconnect_available and not getattr(_panel,"restored_draft",False):return p
    if _panel.phase!="active" or _panel.hub.project is not p or not _panel.hub.ready or p.session.armed_until<=time.monotonic():
        raise RuntimeError("Preview workspace is no longer active")
    return p

def visual_state(expected=None):
    if not _panel:raise RuntimeError("Activate a project first")
    with _panel.lock, _panel.hub.lock:
        p=_visual_project(expected,local_only=True)
        entries=sorted(n for n in p.baseline if n.lower().endswith(".html"))
        viewport=p.runtime_bridge.local.viewport
        entry=viewport.entry if viewport.entry in entries else ("index.html" if "index.html" in entries else next(iter(entries),None))
        native_view=viewport.revision is not None and viewport.engine=="native"
        return json.dumps({"id":p.workspace_id,"revision":p.preview_revision,"entry":entry,"runtime_id":p.runtime_bridge.local.workspace,"native_view":native_view,"has_runtime_view":bool(p.runtime_bridge.enabled and (p.runtime_bridge.local.viewport.revision is not None or p.runtime_bridge.frame or (p.runtime_bridge.local.native_enabled and p.runtime_bridge.local.status()["state"]=="pending"))),"provider":_panel.selected_provider,"connected":_panel.phase=="active" and _panel.hub.ready})

def visual_file(expected,path):
    if not _panel:raise RuntimeError("No active workspace")
    with _panel.lock, _panel.hub.lock:
        p=_visual_project(expected,local_only=True)
        if path not in p.baseline:raise RuntimeError("Resource not selected")
        # No file, path, credentials, or data from the original device is exposed.
        ext=Path(path).suffix.lower()
        types={".html":"text/html",".css":"text/css",".js":"application/javascript",".mjs":"application/javascript",".json":"application/json",".txt":"text/plain"}
        if ext not in types:raise RuntimeError("Not a preview resource")
        raw,text=p.e.data(p.e.path(path))
        return json.dumps({"mime":types[ext],"data":base64.b64encode(raw).decode("ascii")})

def visual_publish(expected,provider,revision,kind,width,height,encoded):
    if not _panel:raise RuntimeError("No active workspace")
    with _panel.lock, _panel.hub.lock:
        p=_visual_project(expected)
        if provider!=_panel.selected_provider:raise RuntimeError("Provider changed; share again")
        if type(revision) is not int or revision!=p.preview_revision:
            raise RuntimeError("Project changed. Refresh and share again.")
        if kind not in ("web","imported_render") or type(width) is not int or type(height) is not int or not (1<=width<=900 and 1<=height<=900):
            raise RuntimeError("Invalid frame")
        if not isinstance(encoded,str) or len(encoded)>56000:raise RuntimeError("Frame too large")
        raw=base64.b64decode(encoded,validate=True)
        if not (4<=len(raw)<=42000 and raw[:2]==b"\xff\xd8" and raw[-2:]==b"\xff\xd9"):raise RuntimeError("Expected compressed JPEG")
        p.preview_frame={"origin":kind,"revision":revision,"width":width,"height":height,"captured_at":__import__("time").time(),"data":encoded,
                         "note":"User-selected external render; not independently verified as generated from this code." if kind=="imported_render" else "Actual locally captured WebView frame; user shared."}
        if getattr(p,"visual_request",None)=="preview":p.clear_visual_request()
        return json.dumps({"shared":True,"revision":revision})


def diagnostics():
    """Local-only report with no raw errors, paths, tokens, URLs or project source."""
    if not _panel:return "Qpeo: local panel unavailable"
    from qpeo_version import ANDROID_VERSION
    with _panel.lock:
        d=_panel.status();h=d.get("hub",{});r=d.get("runtime",{})
        rows={"version":ANDROID_VERSION,"phase":d.get("phase"),"provider":h.get("provider"),
              "workspace_elapsed_s":_panel.hub.age(),"relay_last_loss_s":_panel.hub.loss_at,
              **dict(_panel.hub.stats),
              "mcp_last_http":h.get("mcp_diagnostic") or "none",
              "mcp_last_failure":_panel.hub.failures.get(h.get("provider"),"none"),
              "relay_reconnecting":bool(h.get("reconnecting")),
              "mcp_success_age_s":int(__import__("time").monotonic()-_panel.hub.last_success) if _panel.hub.last_success else None,
              "last_transport":getattr(_panel.hub,"last_transport","none"),"relay_ready":bool(h.get("ready")),"relay_running":bool(h.get("running")),
              "relay_error":bool(h.get("error")),"credential_warning":bool(h.get("credential_warning")),
              "runtime_mode":r.get("mode"),"runtime_state":r.get("state"),
              "local_enabled":bool(r.get("local_enabled")),"native_enabled":bool(r.get("native_enabled")),
              "cloud_enabled":bool(r.get("cloud_enabled")),"native_configured":bool(r.get("native_configured")),
              "recoverable_job":bool(r.get("recoverable_native_job")),"reconnect_available":bool(d.get("reconnect_available")),
              "pending_source_edits":len(d.get("changes",[])),"pending_outputs":sum(not a.get("saved") and not a.get("duplicate_of") for a in d.get("artifacts",[])),
              "pending_folder_recoveries":len(d.get("folder_recoveries",[])),"notice_present":bool(d.get("notice"))}
        if _context is not None:
            rows["last_service_event"]=str(_context.getSharedPreferences("qpeo_service_health",0).getString("last_event","none"))
        return "Qpeo safe diagnostics\n"+"\n".join(f"{k}: {v}" for k,v in rows.items())

def render_hud(expected,selected="",advance=False):
    """Read-only Android overlay. No MCP frame delivery and no source execution."""
    with _panel.lock:
        p=_visual_project(expected,local_only=True)
        bridge=p.runtime_bridge
    local=bridge.local
    with local.lock:
        if bridge.active is not local or not local.enabled:raise RuntimeError("Project stopped")
        jobs=[k for k,j in local.jobs.items() if j.get("frame") or (local.native_enabled and j.get("engine")=="native" and j["status"]=="pending")]
        if not jobs:raise RuntimeError("No renders")
        if selected not in jobs:selected=next((k for k in jobs if local.jobs[k]["status"]=="pending"),jobs[-1])
        elif advance:selected=jobs[(jobs.index(selected)+1)%len(jobs)]
        job=local.jobs[selected];m=job.get("metrics",{})
        info={"job":selected,"state":job.get("phase") if job["status"]=="pending" else job["status"],
              "elapsed":int(m.get("raw_duration_s",0)),"progress":m.get("frame_progress",""),"count":len(jobs)}
        if job.get("frame"):info["frame"]=job["frame"]["content"][1]["data"]
    if info["state"]=="running":
        try:info["frame"]=local.native.send("render_peek",workspace=local.workspace,job=selected).get("frame")
        except ValueError:pass
    with _panel.lock:
        if _visual_project(expected,local_only=True) is not p or not local.enabled or bridge.active is not local or (job.get("engine")=="native" and not local.native_enabled):raise RuntimeError("Workspace changed")
    return json.dumps(info)

def visual_audio(expected):
    with _panel.lock, _panel.hub.lock:
        p=_visual_project(expected,local_only=True)
        local=p.runtime_bridge.local
        view=local.viewport
        if not local.native_enabled or view.engine!="native" or view.revision!=p.preview_revision:
            raise RuntimeError("Native viewport is not active")
        job=view.native_request.__self__.job
    reply=local.native.send("audio_read",workspace=local.workspace,job=job)
    with _panel.lock, _panel.hub.lock:
        if _visual_project(expected,local_only=True) is not p or view.native_request.__self__.job!=job:
            raise RuntimeError("Native viewport changed")
    return reply["pcm"]

def visual_runtime_frame(expected):
    """Local viewer observes the same session without consuming AI's native frames.
    A temporarily missing image is not proof that its viewport closed."""
    if not _panel:raise RuntimeError("No active project")
    with _panel.lock,_panel.hub.lock:
        p=_visual_project(expected,local_only=True)
        bridge=p.runtime_bridge
    with bridge.lock:
        result=_runtime_viewer_frame(p,bridge)
    # A slow frame cannot be delivered after another workspace wins access.
    with _panel.lock,_panel.hub.lock:
        if _visual_project(expected,local_only=True) is not p:raise RuntimeError("Preview workspace changed")
        return json.dumps(result)

def _runtime_viewer_frame(p,bridge):
    if not bridge.enabled:return {"phase":"closed","reason":"Local runtime disabled"}
    viewport=bridge.local.viewport if bridge.active is bridge.local else None
    if viewport is not None and viewport.revision is not None:
        try:
            frame=viewport.operation("viewport_observe",{},local_viewer=True)
            meta=json.loads(frame["content"][0]["text"])
            if meta.get("phase")=="closed" or viewport.revision is None:
                return {"phase":"closed","reason":"Interactive viewport closed"}
            age=meta.get("frame_age_ms")
            if len(frame["content"])!=2 or type(age) not in (int,float) or age<0 or age>5000:
                return {"phase":"waiting","reason":"Waiting for a fresh interactive frame"}
            return {"phase":"ready","data":frame["content"][1]["data"],"live":True,
                    "sequence":meta.get("sequence",0),"frame_age_ms":age,
                    "width":meta.get("frame_width",meta.get("width")),
                    "height":meta.get("frame_height",meta.get("height")),
                    "stale":False,"path":meta.get("entry") or "interactive viewport"}
        except ValueError:
            if viewport.revision is None:return {"phase":"closed","reason":"Source changed or interactive viewport closed"}
            try:
                status=json.loads(viewport.operation("viewport_status",{})["content"][0]["text"])
                if status.get("phase")=="closed":return {"phase":"closed","reason":"Interactive viewport closed"}
            except ValueError:pass
            return {"phase":"waiting","reason":"Interactive frame temporarily unavailable"}
    if not bridge.frame:return {"phase":"closed","reason":"No runtime render or interactive viewport"}
    content=bridge.frame["content"]
    meta=json.loads(content[0]["text"])
    return {"phase":"ready","data":content[1]["data"],"live":False,
            "stale":meta.get("source_revision")!=p.preview_revision,"path":meta["path"]}


def chat_live(tag):
    chat=getattr(_panel,"chat",None)
    return bool(chat and chat.tag==tag and chat.active(_panel))


def chat_call(tag,raw):
    return _panel.chat.call(_panel,tag,raw)
