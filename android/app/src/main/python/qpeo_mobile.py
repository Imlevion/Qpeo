"""Android MCP conveniences. All execution goes through the existing owner gate."""
import hashlib,json,re,threading,time
from qpeo_drafts import atomic_json
from qpeo_external import MAX_SCRIPT

def text(data,error=False):
    return {"content":[{"type":"text","text":json.dumps(data,ensure_ascii=False,separators=(',',':'))}],"isError":error}

def guard(project,packet,invoke):
    # Only remember hashes. Never sleep while an engine or hub lock is held.
    if not isinstance(packet,dict):raise ValueError('Invalid packet')
    key=hashlib.sha256(json.dumps(packet,sort_keys=True,separators=(',',':')).encode()).digest()
    response=invoke()
    result=response.get('result',{})
    if not result.get('content'):return response
    raw=result['content'][0].get('text','')
    try:meta=json.loads(raw)
    except ValueError:meta={}
    if not isinstance(meta,dict):meta={}
    arguments=packet.get("arguments",packet)
    ops=arguments.get("ops",[]) if isinstance(arguments,dict) else []
    op=ops[-1] if isinstance(ops,list) and ops and isinstance(ops[-1],dict) else {}
    args=op.get("args",{})
    if op.get("tool") in ("runtime_run","runtime_poll","blender_preview") and isinstance(args,dict) and meta.get("job"):
        if meta.get("status")=="pending":
            meta["next"]="runtime_poll wait_ms=15000"
            meta.pop("tail",None)
        if not ("offset" in args or "output_chars" in args):
            # Keep detailed telemetry and full logs in the local receipt.
            for field in ("output_bytes","output_tokens_est","peak_rss_bytes","cpu_pct","log_bytes",
                          "min_ram_mb","peak_thermal_status","ram_available_mb","thermal_status","parallel_slots"):
                meta.pop(field,None)
            output=meta.get("output","")
            if isinstance(output,str):
                if "Error: script failed" in output and "Traceback" in output:
                    meta["script_error"]=True
                    errors=[line.strip() for line in output.splitlines() if re.match(r"^[A-Za-z]+Error:",line)]
                    if errors:meta["output"]=errors[-1][:300]
                if meta.get("status")=="done" and meta.get("exit_code")==0 and not meta.get("script_error") and not result.get("isError") and len(output)>240:
                    meta["output"]=output[-180:]
                    meta["summary"]="tail; offset=0 for log"
                elif len(meta.get("output",""))>480:
                    meta["output"]=output[:140]+" … "+output[-300:]
                    meta["summary"]="offset=0 for log"
        result=dict(result,content=[dict(b) for b in result["content"]])
        result["content"][0]["text"]=text(meta)["content"][0]["text"]
        response=dict(response,result=result)
    if meta.get("retry_automatically") is False:
        return response
    if op.get("tool")=="runtime_poll" and meta.get("status")=="pending" and not result.get("isError"):
        return response
    failure=meta.get('error') or meta.get('reason') or meta.get('output') or raw
    error=hashlib.sha256(str(failure).encode()).digest() if result.get('isError') else None
    now=time.monotonic()
    with project.__dict__.setdefault('_repeat_lock',threading.Lock()):
        prev,err,calls,errors,last=getattr(project,'_repeat',(None,None,0,0,0))
        calls=calls+1 if now-last<30 and prev==key else 1
        errors=errors+1 if now-last<30 and error and error==err else int(bool(error))
        project._repeat=key,error,calls,errors,now
    if errors>=2 or calls>=3:
        # Never mutate a cached result or a journal receipt.
        result=dict(result,content=[dict(b) for b in result["content"]])
        response=dict(response,result=result)
        warning={"warning":"repeat","count":max(calls,errors),"retry_automatically":False,"next":"Stop repeating. Change input or report blocker."}
        if meta:
            result['content'][0]['text']=text({**meta,**warning})['content'][0]['text']
        else:result['content'].append(text(warning)['content'][0])
    return response

def source(r):
    # Preserve results, hashes, cursors, syntax, revision and failure information.
    for k in ('receipt','call','applied_to_project','checks'):
        r.pop(k,None)
    if not r.get('reason') and not r.get('error') and r.get('stopped_at') is None:r.pop('stopped_at',None)
    if not any(x.get('tool') in ('edit','write','undo') for x in r.get('results',[])):r.pop('stage_only',None)
    for row in r.get('results',[]):
        if row.get('tool')=='edit':
            for k in ('before_sha256','saved_vs_full_write_bytes','changed'):row['result'].pop(k,None)
    return r

def discover(project,packet):
    ops=packet["ops"]
    kinds={op["tool"] for op in ops}
    runtime={"runtime_status","runtime_capabilities"}
    if len(ops)==1 or not kinds & runtime:return inventory(project,packet)
    if not kinds <= runtime | {"tree","search","viewport_assets","runtime_artifacts"}:return None
    budget=packet.get("budget_bytes",2400)
    if type(budget)!=int or not 1200<=budget<=6000:raise ValueError("Invalid discovery budget")
    bridge=project.runtime_bridge
    for op in ops:
        name=op["tool"]
        if name in runtime | {"viewport_assets","runtime_artifacts"}:
            if op["args"]:raise ValueError(name+" takes no arguments")
            required=bridge.owner_requirement(name,{})
            if required:return project.owner_action(required)
    def length(value):return len(text(value)["content"][0]["text"].encode())
    # Preserve order and query each adapter once, even if requested twice.
    cache={}
    for name in sorted(runtime & kinds):
        raw=bridge.operation(name,{})
        if raw.get("isError"):return raw
        data=json.loads(raw["content"][0]["text"])
        if name=="runtime_status":
            keys=("mode","enabled","state","job","active_jobs","native_enabled","native_configured","local_enabled","cloud_enabled")
            data={k:data[k] for k in keys if k in data}
        else:
            data={"compute":data["compute"],"enabled":data["enabled"],"parallel":data["parallel"]["max"],
                  "adapters":[{k:a[k] for k in ("engine","available","state","installed","display") if k in a} for a in data["adapters"]]}
            if length(data)>700:
                for a in data["adapters"]:a.pop("installed",None);a.pop("display",None)
                data["details"]="runtime_capabilities solo"
        cache[name]={"tool":name,"result":data}
    reply={"workspace":getattr(project,"workspace_id",""),"results":[cache[o["tool"]] for o in ops if o["tool"] in runtime]}
    rest=[o for o in ops if o["tool"] not in runtime]
    if rest:
        sub={"ops":rest,"budget_bytes":max(1200,budget-length(reply))}
        raw=inventory(project,sub)
        if raw is None:
            if any(o["tool"]=="viewport_assets" for o in rest):raise ValueError("Asset inventory unavailable")
            rows=[]
            for o in rest:
                if o["tool"]=="runtime_artifacts":
                    r=bridge.operation(o["tool"],{})
                    if r.get("isError"):return r
                    rows.append({"tool":o["tool"],"result":json.loads(r["content"][0]["text"])})
                else:
                    r=source(project.run(dict(sub,ops=[o])))
                    if r.get("reason") or r.get("error"):return text(r,True)
                    rows.extend(r["results"])
        else:
            data=json.loads(raw["content"][0]["text"])
            if raw.get("isError") or "owner_action" in data:return raw
            if "results" not in data:
                if "assets" not in data:return raw
                rows=[{"tool":"viewport_assets","result":data}]
            else:
                rows=data.pop("results")
                reply.update(data)
        it=iter(rows)
        reply["results"]=[cache[o["tool"]] if o["tool"] in runtime else next(it) for o in ops]
    for index in range(len(reply["results"])-1,-1,-1):
        row=reply["results"][index]
        for key in ("hits","artifacts","assets","paths"):
            values=row["result"].get(key)
            while values and length(reply)>budget:
                values.pop()
                row["result"]["limited"]=True
                if row["tool"]=="tree":
                    row["result"].update(more=True,next_offset=ops[index]["args"].get("offset",0)+len(values))
    if project.session.armed_until<=time.monotonic():raise ValueError("Workspace access expired")
    if length(reply)>budget:return text({"error":"discovery_budget","next":"Use budget_bytes=6000 or split reads."},True)
    project.refresh()
    return text(reply)

def inventory(project,packet):
    """Combine only metadata reads. Never run a command or retry a mutation."""
    ops=packet["ops"]
    kinds={op["tool"] for op in ops}
    if not kinds <= {"tree","search","runtime_artifacts","viewport_assets"}:return None
    bridge=project.runtime_bridge
    local=getattr(bridge,"local",None)
    if not getattr(local,"assets",None) or kinds=={"runtime_artifacts"}:return None
    budget=packet.get("budget_bytes",2400)
    if type(budget)!=int or not 1200<=budget<=6000:raise ValueError("Invalid discovery budget")
    for op in ops:
        if op["tool"] in ("runtime_artifacts","viewport_assets") and op["args"]:
            raise ValueError("Inventory takes no arguments")
    required=bridge.owner_requirement("viewport_assets",{})
    if required:
        if kinds & {"runtime_artifacts","viewport_assets"}:return project.owner_action(required)
        result=source(project.run(packet))
        result["assets_require"]=required
        return text(result,bool(result.get("reason") or result.get("error")))
    from qpeo_assets import NATIVE_ASSET,MAX_ASSET
    extra={"dirs":[],"unavailable":[]}
    try:
        info=local.assets.inventory(native=local.native_enabled,discovery=extra)
    except Exception:
        return text({"error":"folder_inventory","next":"Check Qpeo folder access. Do not assume empty."},True)
    def check():
        if project.session.armed_until<=time.monotonic() or bridge.owner_requirement("viewport_assets",{}):
            raise ValueError("Workspace access changed")
    check()
    available={r["path"] for r in info["assets"]}
    unavailable=[r for r in extra["unavailable"] if r["path"] not in available]
    paths=available | set(extra["dirs"]) | {r["path"] for r in unavailable}
    def size(obj):return len(text(obj)["content"][0]["text"].encode())
    def trim(obj,keys,limit):
        for key in keys:
            if size(obj)<=limit:break
            if not obj.get(key):continue
            obj["limited"]=True
            values=obj[key]
            lo,hi=0,len(values)
            while lo<hi:
                mid=(lo+hi+1)//2
                obj[key]=values[:mid]
                if size(obj)<=limit:lo=mid
                else:hi=mid-1
            obj[key]=values[:lo]
    reply={"workspace":getattr(project,"workspace_id",""),"native":local.native_enabled,"results":[]}
    if info["limited"]:reply["limited"]=True
    if unavailable:
        reply["file_limit_mib"]=(NATIVE_ASSET if local.native_enabled else MAX_ASSET)//1048576
        reply["unavailable"]=unavailable
        trim(reply,["unavailable"],max(220,budget//4))
    source_paths=None
    for i,op in enumerate(ops):
        name,args=op["tool"],op["args"]
        share=max(100,(budget-size(reply))//(len(ops)-i)-55)
        if name=="tree":
            if set(args)-{"path","depth","limit","offset"}:raise ValueError("Invalid tree options")
            depth,limit,start=args.get("depth",2),args.get("limit",50),args.get("offset",0)
            if any(type(v)!=int or not a<=v<=b for v,a,b in [(depth,0,5),(limit,1,160),(start,0,1000000)]):
                raise ValueError("Invalid tree range")
            path=args.get("path",".")
            if not isinstance(path,str) or path.startswith("/"):raise ValueError("Use project-relative paths")
            prefix="" if path in (".","./","") else path.rstrip("/")+"/"
            if source_paths is None:
                source_paths={project.e.label(p)+("/" if d else "") for p,d,_ in project.e.walk(project.e.root,20)}
            all_paths=paths | source_paths
            if prefix and prefix not in all_paths and prefix[:-1] not in all_paths:
                raise ValueError("Unknown project path")
            found=sorted(p for p in all_paths if (p==prefix[:-1] or
                (p!=prefix and p.startswith(prefix) and p[len(prefix):].rstrip("/").count("/")<=depth)))
            row={"paths":found[start:start+limit],"more":False}
            trim(row,["paths"],share-30)
            end=start+len(row["paths"])
            if end<len(found):
                if end==start:raise ValueError("Increase budget_bytes or request tree alone")
                row.update(more=True,next_offset=end)
        elif name=="search":
            prefix=args.get("path",".")
            if not isinstance(prefix,str):raise ValueError("Invalid search path")
            # Binary-only directories have no counterpart in the text snapshot.
            if prefix.rstrip("/")+"/" in paths and not (project.e.root/prefix).exists():
                if set(args)-{"path","query","limit","ignore_case"} or type(args.get("ignore_case",False))!=bool:
                    raise ValueError("Invalid search options")
                if not isinstance(args.get("query"),str) or not 1<=len(args["query"])<=400:
                    raise ValueError("Invalid search query")
                if type(args.get("limit",15))!=int or not 1<=args.get("limit",15)<=50:
                    raise ValueError("Invalid search limit")
                row={"hits":[],"files":0}
            else:
                out=source(project.run({"ops":[op],"budget_bytes":max(1200,share)}))
                if out.get("reason") or out.get("error"):return text(out,True)
                row=out["results"][0]["result"]
            query=args["query"].casefold()
            matches=sorted(p for p in paths if query in p.casefold() and
                (prefix in (".","./","") or p.startswith(prefix.rstrip("/")+"/")))
            if matches and "viewport_assets" not in kinds:
                row["paths"]=matches[:args.get("limit",15)]
                if len(matches)>len(row["paths"]):row["limited"]=True
            trim(row,["hits","paths"],share)
        elif name=="viewport_assets":
            row=dict(info)
            trim(row,["assets"],share)
        else:
            required=bridge.owner_requirement(name,{})
            if required:return project.owner_action(required)
            result=bridge.operation(name,{})
            if result.get("isError"):return result
            row=json.loads(result["content"][0]["text"])
            trim(row,["artifacts"],share)
        reply["results"].append({"tool":name,"result":row})
    check()
    project.refresh()
    if len(ops)==1 and "viewport_assets" in kinds:
        row=reply.pop("results")[0]["result"]
        row["limited"]=bool(row.get("limited") or reply.pop("limited",False))
        reply.update(row)
    if size(reply)>budget:return text({"error":"discovery_budget","next":"Use tree with a narrower path or larger budget."},True)
    return text(reply)

def book(project,args,lookup=False):
    path=project.e.state/'playbooks.json'
    books=json.loads(path.read_text()) if path.exists() else {}
    if not args and not lookup:return text({"playbooks":sorted(books)})
    name=args.get('playbook')
    if not isinstance(name,str) or not re.fullmatch('[A-Za-z0-9_-]{1,40}',name):raise ValueError("Invalid playbook")
    if lookup:
        if set(args)-{'playbook','wait_ms'} or name not in books:raise ValueError("Unknown playbook or invalid override")
        return dict(books[name])
    if not project.write_enabled:raise ValueError("Read-only project")
    run={k:v for k,v in args.items() if k!='playbook'}
    if not run:
        if name not in books:raise ValueError("Unknown playbook")
        del books[name];status='removed'
    else:
        if name in books or len(books)>=32:raise ValueError("Choose an unused name or remove a playbook first")
        if set(run)-{'engine','script','script_path','seconds','packages','assets','outputs','frame_path','checks','workload','frame_total'}:raise ValueError("Invalid playbook arguments")
        if ('script' in run)==('script_path' in run) or run.get('engine','python') not in ('python','javascript','native'):raise ValueError("Choose one local script and engine")
        if 'script_path' in run and run['script_path'] not in project.baseline:raise ValueError("Select an existing staged script")
        if len(json.dumps(run).encode())>MAX_SCRIPT*2:raise ValueError("Playbook too large")
        script=run.get('script','.')
        if not isinstance(script,str) or not script.strip() or len(script.encode())>MAX_SCRIPT:raise ValueError("Invalid script")
        project.runtime_bridge.local.secret_guard(script)
        books[name]=run;status='saved'
    atomic_json(path,books)
    return text({"playbook":name,"status":status})

def run(project,args,prefix):
    bridge=project.runtime_bridge
    args=dict(args)
    wait=args.pop('wait_ms',1200 if bridge.active is bridge.local else 0)
    if type(wait)!=int or not 0<=wait<=3000:raise ValueError("wait_ms must be 0..3000")
    if 'playbook' in args:
        if bridge.active is not bridge.local:raise ValueError("Playbooks only run locally")
        args=book(project,args,True)
    checks=args.pop('checks',[])
    if not isinstance(checks,list) or len(checks)>32 or any(not isinstance(x,str) for x in checks):raise ValueError("Invalid checks")
    if prefix and bridge.active is not bridge.local:raise ValueError("Combined operations require local execution")
    required=bridge.owner_requirement('runtime_run',args)
    if required:return project.owner_action(required)
    staged=None
    if prefix:
        staged=source(project.run(prefix))
        if staged.get('error') or staged.get('reason') or staged.get('stopped_at') is not None:return text(staged,True)
    def finish(result):
        if staged is not None:
            block=result['content'][0]
            block['text']=text(dict(json.loads(block['text']),staged=staged))['content'][0]['text']
        return result
    try:
        missing=[x for x in checks if x not in project.baseline or not project.e.path(x).is_file()]
        if missing:return finish(text({"error":"Missing selected file","path":missing[0][:180]},True))
        if project.session.armed_until<=time.monotonic():raise ValueError("Project stopped")
        result=bridge.operation('runtime_run',args)
        if wait:
            started=json.loads(result['content'][0]['text'])
            if started.get("status")!="pending" or not started.get("job"):return finish(result)
            jid=started["job"]
            if bridge.active is bridge.local:
                return finish(bridge.operation("runtime_poll",{"job":jid,"wait_ms":wait}))
            deadline=time.monotonic()+wait/1000
            while time.monotonic()<deadline:
                if project.session.armed_until<=time.monotonic():raise ValueError("Project stopped")
                poll=bridge.operation('runtime_poll',{'job':jid})
                if json.loads(poll['content'][0]['text']).get('status')!='pending':return finish(poll)
                time.sleep(.025)
        return finish(result)
    except (ValueError,OSError,TypeError) as ex:
        return finish(text({"error":str(ex)[:180]},True))

# Render a still in a disposable copy. No edits to the saved .blend, no display
# server, and no renderer substitution. Only runtime_run may start a process.
_STILL = """
import bpy, os
s = bpy.context.scene
if not s.camera:
    raise RuntimeError('Select a scene camera before previewing')
if FRAME is not None:
    s.frame_set(FRAME)
r = s.render
r.resolution_percentage = max(1, min(r.resolution_percentage, 64000 // max(r.resolution_x, r.resolution_y)))
if r.engine == 'CYCLES':
    s.cycles.samples = min(s.cycles.samples, 32)
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGB'
r.use_multiview = False
r.filepath = os.path.join(os.environ['QPEO_RENDER_DIR'], 'frame.png')
print('Qpeo Blender preview', s.name, s.frame_current, r.engine, flush=True)
bpy.ops.render.render(write_still=True)
if not os.path.isfile(r.filepath):
    raise RuntimeError('Blender did not write the requested still')
"""

def blender_preview(project,args):
    import shlex
    from qpeo_assets import valid_asset
    bridge=project.runtime_bridge
    if bridge.active is not bridge.local:raise ValueError("Select local Linux. Blender preview never runs in the cloud.")
    if set(args)-{'path','frame','assets','seconds','wait_ms','angles'} or type(args.get("angles",False))!=bool:
        raise ValueError("Use path, frame, assets, seconds, wait_ms or angles boolean")
    path=args.get('path')
    frame=args.get('frame')
    assets=args.get('assets',[])
    if frame is not None and (type(frame)!=int or not -1048574<=frame<=1048574):raise ValueError("Invalid timeline frame")
    if not isinstance(path,str) or not isinstance(assets,list):raise ValueError("Select a staged .py or a project .blend")
    quoted=shlex.quote('./'+path)
    if path.lower().endswith('.blend') and valid_asset(path):
        if path not in assets:assets=[path]+assets
        load=quoted
    elif path.endswith('.py') and path in project.baseline:
        load='--python '+quoted
    else:raise ValueError("Select a staged Blender .py or eligible .blend asset")
    script=("command -v blender >/dev/null || { echo 'Blender missing in local Linux'; exit 127; }\n"
            "exec blender -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 "+
            load+" --python-expr "+shlex.quote("FRAME="+repr(frame)+"\n"+_STILL))
    if args.get("angles"):
        timeline=""
        if frame is not None:timeline=" --python-expr "+shlex.quote("import bpy;bpy.context.scene.frame_set("+str(frame)+")")
        script=('exec blender -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 '+
                load+timeline+' -P "$QPEO_TOOLS/qpeo_angles.py"')
    # A failed Blender request must never appear successful because an old
    # HTML viewport happens to be open in this workspace.
    bridge.local.blender_target={"path":path,"frame":frame,"job":None}
    result=run(project,dict(engine="native",script=script,assets=assets,seconds=args.get('seconds',180),
                            wait_ms=args.get('wait_ms',0),frame_path="renders/frame.png"),None)
    bridge.local.blender_target["job"]=json.loads(result["content"][0]["text"]).get("job")
    return result

def auto_preview(project,shared):
    """Resolve a provider request without opening Android Preview or capturing other apps."""
    bridge=project.runtime_bridge
    revision=project.preview_revision
    manual=shared and shared['revision']==revision
    if manual and shared.get('origin')=='imported_render':return None
    with bridge.lock:
        local=bridge.local
        target=getattr(local,"blender_target",None)
        if target:
            if bridge.active is not local or not local.native_enabled:return project.owner_action("native_runtime")
            jid=target["job"]
            if not jid or jid not in local.jobs:
                return text(dict(status="no_blender_frame",visual_verified=False,next="Check runtime_capabilities then use blender_preview."))
            outcome=bridge.operation("runtime_poll",{"job":jid})
            meta=json.loads(outcome["content"][0]["text"])
            meta.update(renderer="blender",scene_path=target["path"],requested_frame=target["frame"])
            if len(outcome["content"])<2:
                meta["visual_verified"]=False
                meta.setdefault("next","runtime_poll" if meta.get("status")=="pending" else "Check logs and render current source with blender_preview.")
            return {**outcome,"content":[text(meta)["content"][0],*outcome["content"][1:]]}
        viewport=local.viewport
        if bridge.active is local and local.enabled and viewport.revision is not None:
            if viewport.revision==revision:
                return viewport.operation('viewport_observe',{})
            if viewport.engine=='native':
                return text(dict(status='stale',next='Reopen native viewport with current source or call blender_preview.',visual_verified=False))
            if viewport.export_job:raise ValueError("Finish viewport export first")
            return viewport.operation('viewport_open',viewport.open_args)
        if bridge.enabled and bridge.frame:
            meta=json.loads(bridge.frame['content'][0]['text'])
            if meta.get('source_revision')==revision:
                return text_with_frame(dict(meta,current_revision=revision,stale=False),bridge.frame)
            if meta.get('engine')=='native':
                return text(dict(status='stale',next='Render current source with blender_preview or runtime_run.',visual_verified=False))
        if manual:return None
        entries=sorted(p for p in project.baseline if p.lower().endswith('.html'))
        if not entries:
            return text(dict(status='no_visual_target',visual_verified=False,
                next='Use blender_preview for Blender, runtime_poll for a render job or viewport_open for a live app.'))
        if bridge.active is not local or not local.enabled:return project.owner_action('local_runtime')
        if not viewport.web_request:raise ValueError('WebView unavailable. No visual check performed.')
        if len(entries)>1 and 'index.html' not in entries:
            return text(dict(status='choose_entry',next='viewport_open',entries=entries[:8],visual_verified=False))
        return viewport.operation('viewport_open',{})

def text_with_frame(meta,frame):
    result=text(meta)
    result["content"].append(dict(frame["content"][1]))
    return result
