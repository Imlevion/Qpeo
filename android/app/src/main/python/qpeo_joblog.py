"""Private per-workspace logs. Only the runtime knows filesystem paths."""
import base64,codecs,gzip,itertools,json,os,re,shutil,tempfile
from pathlib import Path

def path_for(project,jid):
    if not isinstance(jid,str) or not re.fullmatch('[0-9a-f]{16}',jid):raise ValueError("Invalid job")
    return project.e.logs/(jid+'.gz')

def capture(project,request,workspace,jid,reply,cancel):
    path=path_for(project,jid)
    size=reply.get('log_bytes')
    def chunks():
        if size is None:
            yield str(reply.get('output','')).encode('utf8','replace')
            return
        if type(size)!=int or size<0:raise ValueError("Invalid log length")
        pos=0
        while pos<size:
            if cancel.is_set():raise ValueError("Cancelled")
            if shutil.disk_usage(path.parent).free<64*1024**2:raise ValueError("Low storage")
            row=request(dict(op='log',workspace=workspace,job=jid,offset=pos))
            block=base64.b64decode(row.get('data',''),validate=True)
            if not 0<len(block)<=min(49152,size-pos):raise ValueError("Incomplete log")
            pos+=len(block)
            yield block
    decoder=codecs.getincrementaldecoder('utf8')('replace')
    count=0;tail='';important=''
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f,gzip.GzipFile(fileobj=f,mode='wb',compresslevel=1) as dst:
            for chunk in itertools.chain(chunks(),[None]):
                text=decoder.decode(chunk or b'',final=chunk is None)
                dst.write(text.encode());count+=len(text);tail=(tail+text)[-12000:]
                for line in text.splitlines():
                    if re.search(r'error|exception|failed|fatal|traceback',line,re.I):important=line[:240]
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
    return dict(output=tail,output_chars=count,**({'diagnostic':important} if important and important not in tail[-900:] else {}))

def summarize(text):
    # Blender repeats the same frame and memory prefix on every sample.
    if "Fra:" in text and "Mem:" in text:
        rows=text.splitlines()
        last=next((x for x in reversed(rows) if "Fra:" in x),None)
        if last:
            rows=[x for x in rows if "Fra:" not in x or re.search(r"error|fail|warning",x,re.I)]
            return last[-220:]+"\n"+"\n".join(rows)[-650:]
    lines=[]
    for line,items in itertools.groupby(text.splitlines()):
        n=sum(1 for _ in items)
        lines.append(line+(' [x%d]'%n if n>1 else ''))
    return '\n'.join(lines)[-900:]

def page(project,meta,jid,args):
    text=meta.get("output","");total=meta.get("output_chars",len(text))
    offset=args.get("offset",0);limit=args.get("output_chars",1600)
    if type(offset)!=int or not 0<=offset<=total or type(limit)!=int or not 1<=limit<=12000:raise ValueError("Invalid log range")
    explicit='offset' in args or 'output_chars' in args
    if explicit:
        path=path_for(project,jid)
        if path.exists():
            with gzip.open(path,'rt',encoding='utf8',newline='') as f:
                skip=offset
                while skip:
                    part=f.read(min(skip,65536))
                    if not part:raise ValueError("Incomplete local log")
                    skip-=len(part)
                out=f.read(limit)
        elif total==len(text):out=text[offset:offset+limit]
        else:raise ValueError("Log expired")
    else:
        out=summarize(text) if total>900 else text
    data={k:v for k,v in meta.items() if k!='output' and not (k in ('artifacts','frame_available') and not v) and k!='runtime'}
    data['job']=jid
    if explicit or total>900:
        data['output_chars']=total
        if not explicit:data.update(summary='tail',offset=0)
    while out and len(json.dumps(json.dumps(out,ensure_ascii=False),ensure_ascii=False).encode())>15500:
        out=out[:len(out)*3//4] if explicit else out[len(out)//4:]
    if explicit:data["next_offset"]=offset+len(out) if offset+len(out)<total else None
    if "log_bytes" in data:
        data["output_bytes"]=len(out.encode())
        data["output_tokens_est"]=(data["output_bytes"]+3)//4
    return dict(data,output=out)
