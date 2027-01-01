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
    failure=meta.get('error') or meta.get('reason') or meta.get('output') or raw
    error=hashlib.sha256(str(failure).encode()).digest() if result.get('isError') else None
    now=time.monotonic()
    with project.__dict__.setdefault('_repeat_lock',threading.Lock()):
        prev,err,calls,errors,last=getattr(project,'_repeat',(None,None,0,0,0))
        calls=calls+1 if now-last<30 and prev==key else 1
        errors=errors+1 if now-last<30 and error and error==err else int(bool(error))
        project._repeat=key,error,calls,errors,now
    if max(calls,errors)>=3:
        # Never mutate a cached result or a journal receipt.
        result=dict(result,content=[dict(b) for b in result["content"]])
        response=dict(response,result=result)
        warning={"warning":"repeat","count":max(calls,errors),"retry_after_ms":750,"next":"Check state or change input."}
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
        if set(run)-{'engine','script','script_path','seconds','packages','assets','outputs','frame_path','checks'}:raise ValueError("Invalid playbook arguments")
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
    wait=args.pop('wait_ms',0)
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
            jid=json.loads(result['content'][0]['text'])['job']
            deadline=time.monotonic()+wait/1000
            while time.monotonic()<deadline:
                if project.session.armed_until<=time.monotonic():raise ValueError("Project stopped")
                poll=bridge.operation('runtime_poll',{'job':jid})
                if json.loads(poll['content'][0]['text']).get('status')!='pending':return finish(poll)
                time.sleep(.025)
        return finish(result)
    except (ValueError,OSError,TypeError) as ex:
        return finish(text({"error":str(ex)[:180]},True))
