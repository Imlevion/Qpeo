#!/usr/bin/env python3
"""Qpeo Universal MCP - stdio, Python stdlib only. Trusted local projects.
STDIO by default; optional loopback-only Local Desk or authenticated MCP HTTP. No VM or provider dependency.
"""
import argparse
import ast
import contextlib
import fcntl
import hashlib
import json
import secrets
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid

VERSION = '0.13.3'
BASE = Path.home() / '.qpeo-local'
SKIP = {'.git','node_modules','__pycache__','.venv','venv','dist','build','.cache','.next','.gradle','target','.deps','vendor','site-packages','.pnpm','.local','.turbo','.svelte-kit','.nuxt','coverage','.mypy_cache','.pytest_cache','.ruff_cache'}
PRIVATE = {'.env','.npmrc','.netrc','.pypirc','.ssh','.gnupg','.codex','.claude','.gemini','auth.json','credentials.json','id_rsa','id_ed25519'}
MAX_FILE = 1_048_576
MAX_REQUEST = 262_144
MAX_BATCH = 12
MAX_LOG = 4 * 1024 * 1024
START_RAM, STOP_RAM = 1100, 750
PROTOCOLS = {'2024-11-05','2025-03-26','2025-06-18','2025-11-25'}
os.umask(0o077)

class Fail(Exception): pass

def compact(x): return json.dumps(x, ensure_ascii=False, separators=(',',':'), allow_nan=False)
VISUAL_GUIDANCE='Prefer native/GPU for games, visuals and VFX or Three.js/WebGL2 for interactive 3D. Avoid plain DOM and slow CPU. Batch probes/writes. Inspect multiple 3D angles before completion. Never send secrets.'
def digest(b): return hashlib.sha256(b).hexdigest()
def fail(msg): raise Fail(msg)
def memory():
    try:
        with open('/proc/meminfo') as f:
            d = {r.split(':')[0]: int(r.split()[1])//1024 for r in f if r.startswith(('MemAvailable:', 'MemTotal:', 'SwapFree:'))}
        return d
    except (OSError, IndexError, ValueError): return {}

def integer(v, lo, hi):
    if type(v) is not int or not lo <= v <= hi: fail(f'Expected integer {lo}..{hi}')
    return v

def string(v, n, empty=False):
    if not isinstance(v,str) or (not empty and not v) or len(v.encode('utf-8'))>n or '\0' in v: fail(f'Invalid text (max {n} bytes)')
    return v

def blocked(name):
    s = name.lower()
    return s in PRIVATE or s.startswith('.env.') and s not in {'.env.example','.env.sample','.env.template'} or s.endswith(('.pem','.key','.p12','.pfx')) or s in {'.git'}

def schema(props=None, required=()):
    return {'type':'object','properties':props or {},'required':list(required),'additionalProperties':False}

def st(desc=None): return {'type':'string',**({'description':desc} if desc else {})}
def num(lo,hi,default): return {'type':'integer','minimum':lo,'maximum':hi,'default':default}
P = st('Workspace-relative path.')
HASH = st('SHA-256 from read; required to overwrite an existing file.')

def tool(name, desc, sc, readonly=True, external=False):
    return {'name':name,'description':desc,'inputSchema':sc,'annotations':{'readOnlyHint':readonly,'destructiveHint':not readonly,'idempotentHint':readonly,'openWorldHint':external}}

TOOLS = [
    tool('status','RAM, storage and workspace; use once per session.',schema()),
    tool('tree','List relevant paths; skips common generated and private directories. Limit output.',schema({'path':P,'depth':num(0,5,2),'limit':num(1,160,50),'offset':num(0,1000000,0)})),
    tool('search','Literal text search, bounded results; use instead of reading whole files.',schema({'query':st(),'path':P,'limit':num(1,50,15),'ignore_case':{'type':'boolean','default':False}},['query'])),
    tool('read','Read a small line range. Pass if_sha256 from a previous read to omit unchanged content.',schema({'path':P,'start':num(1,1000000,1),'lines':num(1,150,60),'if_sha256':st('Return unchanged without text when hash matches.')},['path'])),
    tool('context','Rank relevant files and locate small code matches. map=paths/symbols, focus=matching lines. Use a small budget; if_context only for identical context already seen.',schema({'query':st(),'path':P,'limit':num(1,30,8),'mode':{'type':'string','enum':['map','focus'],'default':'map'},'budget_bytes':num(600,6000,2000),'if_context':st()})),
    tool('memory','Get or replace a short explicit project note. Never put credentials or private data in notes.',schema({'note':st('Optional replacement note, max 1200 UTF-8 bytes; omit to read.')}),False),
    tool('metrics','Session payload metrics; bytes, not estimated model tokens.',schema()),
    tool('write','Create UTF-8 text exclusively; overwrite only with current SHA-256. Atomic updates.',schema({'path':P,'text':st(),'sha256':HASH},['path','text']),False),
    tool('patch','Replace one exact unique text occurrence, with current SHA-256. Returns new hash only.',schema({'path':P,'old':st(),'new':st(),'sha256':HASH},['path','old','new','sha256']),False),
    tool('edit','Apply 1-16 exact, unique replacements to one existing file atomically. Optional SHA-256; no hash needed if each old text is known and unique. All changes validate before saving.',schema({'path':P,'changes':{'type':'array','minItems':1,'maxItems':16,'items':schema({'old':st(),'new':st()},['old','new'])},'sha256':HASH},['path','changes']),False),
    tool('log','Read a bounded head/tail of a previous local run log.',schema({'job':st(),'offset':num(0,MAX_LOG,0),'bytes':num(1,6000,3000)},['job'])),
]
READ_SCHEMA=next(t['inputSchema'] for t in TOOLS if t['name']=='read')
EDIT_SCHEMA=next(t['inputSchema'] for t in TOOLS if t['name']=='edit')
TOOLS.extend([
    tool('read_batch','Read 2-6 independent known file ranges together. Exact lines; output capped, use next_line or next_index for missing data. Prefer over repeated read calls.',schema({'reads':{'type':'array','minItems':2,'maxItems':6,'items':READ_SCHEMA},'budget_bytes':num(1800,12000,4800)},['reads'])),
    tool('edit_batch','Edit 2-4 known existing files together. Preflight all exact unique edits before any writes; each file atomic, not a multi-file transaction. Optional local syntax checks; no code execution.',schema({'files':{'type':'array','minItems':2,'maxItems':4,'items':EDIT_SCHEMA},'check':{'type':'boolean','default':True}},['files']),False),
])
RUN_TOOL = tool('bash_run','Run one trusted Bash script in the workspace; batch build/test. Same Android UID, NOT a security sandbox. No detached processes. Result is compact; log for details.',schema({'script':st(),'path':P,'seconds':num(1,300,60),'output_bytes':num(256,6000,1600)},['script']),False,True)
VISUAL_TOOL = tool('visual_preview','Inspect an actual image produced by any runtime in renders/. Call separately after rendering or again for a newer frame. PNG/JPEG/WebP, no desktop capture. Requires trusted execution opt-in and Pillow.',schema({'path':P},['path']),False)
def batch_tool(names):
    return tool('batch','Execute 1-12 tools sequentially; combine known edits and tests in one call. Example: ops=[{"tool":"status","args":{}},{"tool":"tree","args":{}}]. Use bare tool names, not MCP prefixes. Stops on error or output budget.',schema({'ops':{'type':'array','minItems':1,'maxItems':MAX_BATCH,'items':schema({'tool':{'type':'string','enum':names},'args':{'type':'object','additionalProperties':True}},['tool'])}},['ops']),False,True)

def render_frame(root,relative_path):
    """Read one explicit renderer output, never capture the host desktop or execute a renderer."""
    import base64
    import io
    import warnings
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise ValueError("Visual preview requires Pillow in this runtime; install it once.") from exc
    if not isinstance(relative_path,str) or not 1<=len(relative_path)<=240 or "\\" in relative_path:
        raise ValueError("Expected renders/<image file>")
    parts=relative_path.split("/")
    if len(parts)<2 or parts[0]!="renders" or any(not x or x.startswith(".") or not x.isprintable() for x in parts):
        raise ValueError("Only explicit, non-hidden files under renders/ are allowed")
    if Path(parts[-1]).suffix.lower() not in (".png",".jpg",".jpeg",".webp"):
        raise ValueError("Expected a PNG, JPEG or WebP render")
    root=Path(root).resolve()
    target=root
    for part in parts:
        target=target/part
        if target.is_symlink():raise ValueError("Symlink render paths are not allowed")
    # O_NONBLOCK prevents an untrusted FIFO from blocking; O_NOFOLLOW rejects a symlink at open.
    fd=os.open(target,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        before=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 1<=before.st_size<=32*1024*1024:
            raise ValueError("Expected one regular render file, max 32 MiB")
        raw=f.read(32*1024*1024+1)
        after=os.fstat(f.fileno())
    if len(raw)!=before.st_size or before.st_mtime_ns!=after.st_mtime_ns:
        raise ValueError("Render changed during read; retry after it finishes")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw),formats=["PNG","JPEG","WEBP"]) as img:
                if img.width*img.height>24_000_000 or img.width<1 or img.height<1:
                    raise ValueError("Render pixel budget exceeded")
                original_dimensions=[img.width,img.height]
                img.thumbnail((900,900))
                rgba=img.convert("RGBA")
                out=Image.new("RGB",rgba.size,(255,255,255))
                out.paste(rgba,mask=rgba.getchannel("A"))
    except (UnidentifiedImageError,Image.DecompressionBombError,Image.DecompressionBombWarning,OSError) as exc:
        raise ValueError("Render is not a complete supported image") from exc
    jpeg=None
    for limit in (900,765,630,495,360):
        out.thumbnail((limit,limit))
        for quality in (82,65,48,33):
            buf=io.BytesIO()
            out.save(buf,format="JPEG",quality=quality)
            if buf.tell()<=42000:
                jpeg=buf.getvalue()
                break
        if jpeg is not None:break
    if jpeg is None:raise ValueError("Frame exceeds transport budget")
    info={"origin":"renderer_output","path":relative_path,"source_sha256":hashlib.sha256(raw).hexdigest(),
          "frame_sha256":hashlib.sha256(jpeg).hexdigest(),"source_dimensions":original_dimensions,
          "width":out.width,"height":out.height,"source_mtime_ns":before.st_mtime_ns,"captured_at":time.time()}
    return {"content":[{"type":"text","text":json.dumps(info,separators=(",",":"))},
        {"type":"image","mimeType":"image/jpeg","data":base64.b64encode(jpeg).decode("ascii")}],"isError":False}


class Engine:
    def __init__(self,root,base,exec_enabled=False):
        self.root = root.expanduser().resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.base = base; self.logs=base/'universal-logs'/digest(str(self.root).encode())[:16]; self.logs.mkdir(parents=True,exist_ok=True)
        self.exec_enabled=exec_enabled; self.transport='stdio'
        self.state=base/'universal-state'/digest(str(self.root).encode())[:16]; self.state.mkdir(parents=True,exist_ok=True)
        self.stats={'requests':0,'request_bytes':0,'response_bytes':0,'operations':0,'unchanged_reads':0,'run_log_bytes':0,'run_output_bytes':0,'edit_delta_bytes':0,'edit_full_write_bytes':0,'edit_net_saved_bytes':0,'conditional_read_net_saved_bytes':0,'context_calls':0,'context_scanned_bytes':0,'context_payload_bytes':0,'context_unchanged':0,'context_conditional_saved_bytes':0,'read_batch_calls':0,'read_batch_ranges':0,'edit_batch_calls':0,'edit_batch_files':0,'local_checks':0}
        self.tools=TOOLS+([RUN_TOOL] if exec_enabled else [])
        self.tools.append(batch_tool([t['name'] for t in self.tools]))
        if exec_enabled:self.tools.append(VISUAL_TOOL)
        self.catalog={t['name']:t for t in self.tools}
        self.compact_http=False
    def path(self, rel='.', missing=False):
        p=Path(string(rel,1024))
        if p.is_absolute() or '..' in p.parts: fail('Use a relative workspace path; no parent traversal')
        cur=self.root
        for part in p.parts:
            if blocked(part): fail('Private path blocked')
            cur=cur/part
            if cur.is_symlink(): fail('Symlinks are not supported')
        if not cur.is_relative_to(self.root): fail('Out of workspace')
        if not missing and not cur.exists(): fail('Path not found')
        return cur
    def label(self,p): return str(p.relative_to(self.root))
    def data(self,p):
        if not p.is_file() or p.stat().st_nlink != 1: fail('Expected regular non-hardlinked file')
        with p.open('rb') as f: b=f.read(MAX_FILE+1)
        if len(b)>MAX_FILE or b'\0' in b: fail('Not a small text file')
        try: return b,b.decode('utf-8')
        except UnicodeDecodeError: fail('Not UTF-8 text')
    @contextlib.contextmanager
    def lock(self):
        with (self.base/'runner.lock').open('a') as f:
            try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: fail('Qpeo busy: one operation at a time')
            yield
    def walk(self,root,depth=20):
        if root.is_file(): yield root,False,0; return
        if not root.is_dir(): fail('Expected directory')
        stack=[(root,0)]
        while stack:
            d,level=stack.pop(); dirs=[]
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if e.name in SKIP or blocked(e.name) or e.is_symlink() or (self.transport=='webmcp-workspace' and e.name.startswith('.')): continue
                        p=Path(e.path)
                        if e.is_dir(follow_symlinks=False):
                            yield p,True,level
                            if level<depth: dirs.append(p)
                        elif e.is_file(follow_symlinks=False): yield p,False,level
                        if len(dirs)>=1000: break
            except PermissionError: continue
            stack.extend((p,level+1) for p in reversed(dirs))
    def status(self):
        m=memory(); return {'version':VERSION,'workspace':str(self.root),'ram_mib':m.get('MemAvailable'),'free_gib':round(shutil.disk_usage(self.root).free/2**30,1),'execution':self.exec_enabled,'sandbox':False,'transport':self.transport}
    def tree(self,path='.',depth=2,limit=50,offset=0):
        depth=integer(depth,0,5); limit=integer(limit,1,160); offset=integer(offset,0,1000000); rows=[]; count=0
        for index,(p,d,_) in enumerate(self.walk(self.path(path),depth)):
            if index<offset:continue
            label=self.label(p)+('/' if d else '')
            if len(rows)>=limit or count+len(label)>4500: return {'paths':rows,'more':True,'next_offset':offset+len(rows)}
            rows.append(label); count+=len(label)+1
        return {'paths':rows,'more':False}
    def search(self,query,path='.',limit=15,ignore_case=False):
        query=string(query,400); limit=integer(limit,1,50)
        if type(ignore_case) is not bool: fail('ignore_case must be boolean')
        if ignore_case: query=query.casefold()
        hits=[]; seen=0; scanned=0; chars=0; budget=time.monotonic()+2.5
        for p,d,_ in self.walk(self.path(path)):
            if time.monotonic()>budget or seen>=1500 or scanned>=16*MAX_FILE: return {'hits':hits,'limited':True,'files':seen}
            if d: continue
            seen+=1
            try: b,text=self.data(p)
            except (Fail,OSError): continue
            scanned+=len(b)
            for i,line in enumerate(text.splitlines(),1):
                s=line.casefold() if ignore_case else line; at=s.find(query)
                if at>=0:
                    lo=max(0,at-80); row=[self.label(p),i,('…' if lo else '')+line[lo:lo+240]+('…' if len(line)>lo+240 else '')]
                    chars+=len(compact(row))
                    if chars>4500: return {'hits':hits,'limited':True,'files':seen}
                    hits.append(row)
                    if len(hits)>=limit: return {'hits':hits,'limited':True,'files':seen}
        return {'hits':hits,'limited':False,'files':seen}
    def read(self,path,start=1,lines=60,if_sha256=None):
        start=integer(start,1,1000000); lines=integer(lines,1,150); b,text=self.data(self.path(path)); rev=digest(b)
        if if_sha256 is not None:
            if not re.fullmatch('[0-9a-f]{64}',string(if_sha256,64)): fail('Invalid SHA-256')
        unchanged=if_sha256==rev
        seq=text.splitlines(); out=[]; count=0; truncated_line=False
        for line in seq[start-1:start-1+lines]:
            if len(line)>5200: line=line[:5200]+'…'; truncated_line=True
            if count+len(line)+1>5500: break
            out.append(line); count+=len(line)+1
        nxt=start+len(out)
        full={'path':path,'sha256':rev,'start':start,'next_line':nxt if nxt<=len(seq) else None,'total_lines':len(seq),'text':'\n'.join(out),'line_truncated':truncated_line}
        if unchanged:
            short={'path':path,'sha256':rev,'unchanged':True,'start':start}
            self.stats['unchanged_reads']+=1
            self.stats['conditional_read_net_saved_bytes']+=len(compact(full).encode())-len(compact(short).encode())
            return short
        return full
    def read_batch(self,reads,budget_bytes=4800):
        budget_bytes=integer(budget_bytes,1800,12000)
        if not isinstance(reads,list) or not 2<=len(reads)<=6:fail('Expected 2..6 reads')
        for args in reads:
            if not isinstance(args,dict) or 'path' not in args or set(args)-set(READ_SCHEMA['properties']):fail('Invalid read arguments')
            self.path(args['path'])
            integer(args.get('start',1),1,1000000);integer(args.get('lines',60),1,150)
            if args.get('if_sha256') is not None and not re.fullmatch('[0-9a-f]{64}',string(args['if_sha256'],64)):fail('Invalid SHA-256')
        self.stats['read_batch_calls']+=1
        result={'results':[],'next_index':None,'limited':False}
        for i,args in enumerate(reads):
            # Reserve an equal share for remaining reads, so one large file does not starve the others.
            remaining=budget_bytes-len(compact(result).encode())-40
            share=max(180,remaining//(len(reads)-i))
            try:r=self.read(**args);self.stats['read_batch_ranges']+=1;self.stats['operations']+=1
            except (Fail,OSError,ValueError,TypeError) as ex:r={'path':args['path'],'error':str(ex)[:180]}
            if 'text' in r and len(compact(r).encode())>share:
                original=r['text'].split('\n') if r['text'] else []
                r['text']='';r['next_line']=r['start'];r['budget_limited']=True
                out=[]
                for line in original:
                    out.append(line);r['text']='\n'.join(out);r['next_line']=r['start']+len(out)
                    if len(compact(r).encode())>share:
                        out.pop();r['text']='\n'.join(out);r['next_line']=r['start']+len(out);break
                result['limited']=True
            result['results'].append(r)
            if len(compact(result).encode())>budget_bytes-25:
                result['results'].pop();result['next_index']=i;result['limited']=True;break
        return result
    def context(self,query='',path='.',limit=8,mode='map',budget_bytes=2000,if_context=None):
        query=string(query,1000,True);limit=integer(limit,1,30);budget_bytes=integer(budget_bytes,600,6000)
        if mode not in ('map','focus'):fail('Expected map or focus')
        if if_context is not None and not re.fullmatch('[0-9a-f]{64}',string(if_context,64)):fail('Invalid context hash')
        # Work only on demand, with bounded metadata, bytes, time and output. No daemon or embeddings.
        # Split identifier names as well as natural-language queries; prefer rare explicit identifiers.
        stop=set('a an the of to for in on and or is it be with from this that how what please use add make create fix update check code project file function feature yang dan di ke dari untuk dengan ini itu atau pada coba aku saya gua lu tolong bikin buat tambah tambahkan perbaiki cek sistem fitur project proyek'.split())
        words=re.findall(r'[A-Za-z0-9_$]+', re.sub(r'([a-z0-9])([A-Z])',r'\1 \2',query))
        terms=list(dict.fromkeys(w.casefold() for w in words if len(w)>1 and (len(words)==1 or w.casefold() not in stop)))[:12]
        exts={'.py','.js','.ts','.jsx','.tsx','.mjs','.cjs','.go','.rs','.java','.kt','.c','.cpp','.h','.cs','.html','.css','.md','.json','.toml','.yaml','.yml','.sh','.txt','.sql','.vue','.svelte'}
        priority={'readme.md','package.json','pyproject.toml','main.py','app.py','index.html','agents.md'}
        decl=re.compile(r'^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def|class|function|interface|type|struct|enum|fn|func)\s+([A-Za-z_$][\w$]*)')
        sensitive=re.compile(r'(?i)(api[_ -]?key|password|passwd|secret|access[_ -]?token|authorization|private[_ -]?key|bearer\s+)')
        root=self.path(path);started=time.monotonic();deadline=started+1.25
        seen=0;scanned=0;limited=False;candidates=[];rows=[]
        # Metadata first so explicitly named paths get searched before unrelated files.
        for p,d,_ in self.walk(root,depth=14):
            seen+=1
            if seen>1200 or time.monotonic()>deadline:limited=True;break
            if d or p.suffix.lower() not in exts or p.name.endswith(('.lock','.min.js','.map')) or p.name in {'package-lock.json','pnpm-lock.yaml','yarn.lock'}:continue
            label=self.label(p)
            if any(blocked(x) or x.startswith('.') for x in Path(label).parts) or sensitive.search(p.name):continue
            try:
                stt=p.stat()
                if not stat.S_ISREG(stt.st_mode) or stt.st_nlink!=1:continue
                sz=stt.st_size
            except OSError:continue
            pathscore=sum(9 for term in terms if term in label.casefold())
            if p.name.lower() in priority:pathscore+=2
            candidates.append((-pathscore,label,p,sz))
        candidates.sort(key=lambda x:(x[0],x[1]))
        visited=0
        for neg,label,p,sz in candidates:
            if visited>=240 or scanned>=3*MAX_FILE or time.monotonic()>deadline:limited=True;break
            visited+=1
            try:
                with p.open('rb') as f: b=f.read(min(131072,3*MAX_FILE-scanned))
                scanned+=len(b)
                if b'\0' in b:continue
                txt=b.decode('utf-8','replace')
            except OSError:continue
            symbols=[];hits=[];matched=set();score=-neg
            prefix=len(b)<sz
            if prefix:limited=True
            for i,line in enumerate(txt.splitlines(),1):
                if time.monotonic()>deadline:limited=True;break
                m=decl.match(line)
                if m and len(symbols)<10 and not sensitive.search(m.group(1)):
                    symbols.append(m.group(1)[:64])
                if not terms:continue
                folded=line.casefold()
                linehits=[term for term in terms if term in folded]
                if not linehits:continue
                matched.update(linehits)
                if mode=='focus' and not sensitive.search(line):
                    rank=len(linehits)*2+int(bool(m))*3
                    at=min(folded.find(t) for t in linehits);start=max(0,at-48)
                    snippet=('…' if start else '')+line[start:start+180].strip()+('…' if len(line)>start+180 else '')
                    hits.append((rank,i,snippet))
                    if len(hits)>10:hits=sorted(hits,key=lambda h:(-h[0],h[1]))[:6]
            score+=len(matched)*3+sum(7 for t in terms if any(t in sym.casefold() for sym in symbols))
            if terms and not (matched or any(t in label.casefold() for t in terms)):continue
            row={'path':label,'bytes':sz,'symbols':symbols[:6]}
            if mode=='focus' and hits:row['matches']=[[i,x] for _,i,x in sorted(sorted(hits,key=lambda h:(-h[0],h[1]))[:3],key=lambda h:h[1])]
            if prefix:row['prefix_only']=True
            rows.append((score,label,row))
        rows.sort(key=lambda x:(-x[0],x[1]))
        # Budget includes the serialized metadata and hash, not just code text.
        result={'mode':mode,'files':[],'scanned':visited,'scanned_bytes':scanned,'limited':limited,'context_id':'0'*64}
        for _,_,row in rows:
            if len(result['files'])>=limit:result['limited']=True;break
            result['files'].append(row)
            if len(compact(result).encode('utf-8'))>budget_bytes:
                result['files'].pop();result['limited']=True;break
        ident=digest(compact({'mode':mode,'path':path,'terms':terms,'files':result['files'],'limited':result['limited']}).encode())
        result['context_id']=ident
        self.stats['context_calls']+=1;self.stats['context_scanned_bytes']+=scanned
        n=len(compact(result).encode())
        if if_context==ident:
            short={'context_id':ident,'unchanged':True,'limited':result['limited']}
            self.stats['context_unchanged']+=1;self.stats['context_conditional_saved_bytes']+=n-len(compact(short).encode())
            result=short
        self.stats['context_payload_bytes']+=len(compact(result).encode())
        return result
    def memory(self,note=None):
        p=self.state/'note.txt'
        if p.is_symlink(): fail('Invalid memory path')
        if note is not None:
            b=string(note,1200,True).encode('utf-8')
            fd,tmp=tempfile.mkstemp(prefix='.note-',dir=self.state)
            try:
                with os.fdopen(fd,'wb') as f: f.write(b)
                os.replace(tmp,p)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
            return {'saved':True,'bytes':len(b)}
        if not p.exists(): return {'note':''}
        with p.open('rb') as f: return {'note':f.read(1200).decode('utf-8','replace')}
    def metrics(self):
        st=self.stats.copy()
        st['run_bytes_omitted']=max(0,st['run_log_bytes']-st['run_output_bytes'])
        st['scope']='completed packet bytes; operations include current packet; edit comparison is equivalent full-write JSON vs actual delta JSON, conditional-read comparison is equivalent full-read vs unchanged response; not model tokens'
        return st
    def record(self,request,result):
        self.stats['requests']+=1
        self.stats['request_bytes']+=len(compact(request).encode('utf-8'))
        self.stats['response_bytes']+=len(compact(result).encode('utf-8'))
    def save(self,p,b,existing):
        if len(b)>MAX_FILE: fail('File too large')
        p.parent.mkdir(parents=True,exist_ok=True)
        if not existing:
            # Android's Python may lack os.link. Exclusive creation refuses an
            # existing target; only replacement of existing files is atomic.
            with p.open('xb') as f:
                try: f.write(b); f.flush()
                except BaseException:
                    p.unlink(missing_ok=True)
                    raise
        else:
            fd,tmp=tempfile.mkstemp(prefix='.qpeo-',dir=p.parent)
            try:
                with os.fdopen(fd,'wb') as f: f.write(b)
                os.chmod(tmp,stat.S_IMODE(p.stat().st_mode)&0o777)
                os.replace(tmp,p)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
        return {'path':self.label(p),'bytes':len(b),'sha256':digest(b)}
    def write(self,path,text,sha256=None):
        p=self.path(path,True); b=string(text,MAX_FILE,True).encode(); exists=p.exists()
        if exists:
            old,_=self.data(p)
            if sha256!=digest(old): fail('Revision mismatch; read file first')
        elif sha256 is not None: fail('File missing; omit sha256 to create')
        return self.save(p,b,exists)
    def patch(self,path,old,new,sha256):
        p=self.path(path); b,text=self.data(p)
        if sha256!=digest(b): fail('Revision mismatch; read file first')
        old=string(old,MAX_FILE); new=string(new,MAX_FILE,True)
        at=text.find(old)
        if at<0 or text.find(old,at+1)>=0: fail('Old text must match exactly once')
        updated=text.replace(old,new,1)
        result=self.save(p,updated.encode(),True)
        self.edit_metrics({'tool':'patch','args':{'path':path,'old':old,'new':new,'sha256':sha256}},path,updated,digest(b))
        return result
    def edit_metrics(self,delta,path,text,rev):
        full={'tool':'write','args':{'path':path,'text':text,'sha256':rev}}
        a=len(compact(delta).encode()); b=len(compact(full).encode())
        self.stats['edit_delta_bytes']+=a
        self.stats['edit_full_write_bytes']+=b
        self.stats['edit_net_saved_bytes']+=b-a
    def plan_edit(self,path,changes,sha256=None):
        p=self.path(path); b,text=self.data(p); rev=digest(b)
        if sha256 is not None and sha256!=rev: fail('Revision mismatch')
        if not isinstance(changes,list) or not 1<=len(changes)<=16: fail('Expected 1..16 changes')
        spans=[]
        for i,change in enumerate(changes):
            if not isinstance(change,dict) or set(change)!={'old','new'}: fail(f'Invalid change {i+1}')
            old=string(change['old'],MAX_FILE); new=string(change['new'],MAX_FILE,True)
            at=text.find(old)
            if at<0 or text.find(old,at+1)>=0: fail(f'Change {i+1}: old text must match exactly once')
            spans.append((at,at+len(old),new))
        spans.sort(key=lambda x:x[0])
        if any(x[1]>y[0] for x,y in zip(spans,spans[1:])): fail('Overlapping changes')
        parts=[]; pos=0
        for start,end,new in spans:
            parts.extend((text[pos:start],new)); pos=end
        parts.append(text[pos:]); updated=''.join(parts)
        if len(updated.encode())>MAX_FILE:fail('File too large')
        return p,rev,updated
    def edit(self,path,changes,sha256=None):
        p,rev,updated=self.plan_edit(path,changes,sha256)
        result=self.save(p,updated.encode(),True)
        args={'path':path,'changes':changes}
        if sha256 is not None: args['sha256']=sha256
        self.edit_metrics({'tool':'edit','args':args},path,updated,rev)
        return result
    def check_text(self,p,text):
        ext=p.suffix.lower()
        if ext not in ('.py','.json','.js','.mjs','.cjs'):return {'status':'skipped','reason':'no built-in syntax checker'}
        try:
            if ext=='.py':ast.parse(text,filename=str(p))
            elif ext=='.json':json.loads(text)
            else:
                node=shutil.which('node')
                if not node:return {'status':'skipped','reason':'Node.js unavailable'}
                env=os.environ.copy();env.pop('NODE_OPTIONS',None);env.pop('NODE_PATH',None)
                # Parse stdin only; no project code is executed; module vs script follows explicit extension.
                cmd=[node,'--check']
                if ext=='.mjs':cmd+=['--input-type=module']
                proc=subprocess.run(cmd,input=text,text=True,capture_output=True,env=env,timeout=3,cwd=self.root)
                if proc.returncode:return {'status':'failed','reason':(proc.stderr or 'syntax check failed')[-300:]}
            return {'status':'passed'}
        except (SyntaxError,ValueError,RecursionError) as ex:return {'status':'failed','reason':str(ex)[:220]}
        except (OSError,subprocess.SubprocessError) as ex:return {'status':'skipped','reason':str(ex)[:180]}
    def edit_batch(self,files,check=True):
        if not isinstance(files,list) or not 2<=len(files)<=4:fail('Expected 2..4 file edits')
        if type(check) is not bool:fail('check must be boolean')
        self.stats['edit_batch_calls']+=1
        plans=[];seen=set();checks=[]
        for i,args in enumerate(files):
            try:
                if not isinstance(args,dict) or set(args)-set(EDIT_SCHEMA['properties']) or not {'path','changes'}.issubset(args):fail('Invalid file edit')
                p,rev,updated=self.plan_edit(**args)
                if p in seen:fail('Duplicate file; combine changes in one entry')
                seen.add(p);plans.append((args,p,rev,updated))
            except (Fail,OSError,ValueError,TypeError) as ex:return {'applied':[],'stopped_at':i,'reason':str(ex)[:250],'phase':'preflight'}
        if check:
            for i,(args,p,rev,updated) in enumerate(plans):
                outcome=self.check_text(p,updated);self.stats['local_checks']+=1;checks.append({'path':args['path'],**outcome})
                if outcome['status']=='failed':return {'applied':[],'stopped_at':i,'reason':'syntax check failed before writes','checks':checks,'phase':'preflight'}
        # Revalidate all revisions before the first write, then each immediately before replacement.
        for i,(args,p,rev,updated) in enumerate(plans):
            try:
                if digest(self.data(self.path(args['path']))[0])!=rev:fail('Revision changed during preflight')
            except (Fail,OSError,ValueError,TypeError) as ex:return {'applied':[],'stopped_at':i,'reason':str(ex)[:250],'phase':'preflight'}
        applied=[]
        for i,(args,p,rev,updated) in enumerate(plans):
            try:
                if digest(self.data(self.path(args['path']))[0])!=rev:fail('Revision changed before write')
                r=self.save(p,updated.encode(),True);applied.append(r)
                self.edit_metrics({'tool':'edit','args':args},args['path'],updated,rev)
                self.stats['edit_batch_files']+=1;self.stats['operations']+=1
            except (Fail,OSError,ValueError,TypeError) as ex:return {'applied':applied,'stopped_at':i,'reason':str(ex)[:250],'checks':checks,'phase':'commit','partial':bool(applied)}
        return {'applied':applied,'checks':checks,'phase':'complete'}
    def log(self,job,offset=0,bytes=3000):
        if not re.fullmatch('[0-9a-f]{16}',string(job,16)): fail('Invalid job ID')
        integer(offset,0,MAX_LOG); integer(bytes,1,6000); p=self.logs/(job+'.log')
        if p.is_symlink() or not p.is_file(): fail('Log missing')
        size=p.stat().st_size
        with p.open('rb') as f: f.seek(offset); b=f.read(bytes)
        return {'job':job,'offset':offset,'next_offset':offset+len(b) if offset+len(b)<size else None,'text':b.decode('utf-8','replace')}
    def prune(self):
        files=sorted((p for p in self.logs.glob('*.log') if re.fullmatch('[0-9a-f]{16}\\.log',p.name) and p.is_file() and not p.is_symlink()),key=lambda p:p.stat().st_mtime,reverse=True)
        total=0
        for i,p in enumerate(files):
            total+=p.stat().st_size
            if i>=30 or total>28*1024*1024: p.unlink(missing_ok=True)
    def bash_run(self,script,path='.',seconds=60,output_bytes=1600):
        if not self.exec_enabled: fail('Execution disabled; local owner must opt in')
        script=string(script,48000); seconds=integer(seconds,1,300); output_bytes=integer(output_bytes,256,6000); cwd=self.path(path)
        if not cwd.is_dir(): fail('Working path must be a directory')
        avail=memory().get('MemAvailable',0)
        if avail<START_RAM: fail(f'RAM too low: {avail} MiB (need {START_RAM})')
        bash=shutil.which('bash')
        if not bash: fail('Bash unavailable')
        self.prune(); job=uuid.uuid4().hex[:16]; log=self.logs/(job+'.log'); start=time.monotonic(); reason=None; size=0; proc=None
        # Pass only ordinary runtime settings. Still same UID and unrestricted filesystem/network.
        env={k:v for k,v in os.environ.items() if k in {'PATH','PREFIX','HOME','TMPDIR','LANG','LC_ALL','TZ','TERM','SSL_CERT_FILE','SSL_CERT_DIR','ANDROID_ROOT','ANDROID_DATA','LD_LIBRARY_PATH'}}
        env.update({'CI':'1','NO_COLOR':'1','GIT_TERMINAL_PROMPT':'0','MAKEFLAGS':'-j1','CMAKE_BUILD_PARALLEL_LEVEL':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','RAYON_NUM_THREADS':'1','UV_THREADPOOL_SIZE':'2','npm_config_jobs':'1','npm_config_audit':'false','npm_config_fund':'false','PIP_DISABLE_PIP_VERSION_CHECK':'1','QPEO_WORKSPACE':str(self.root)})
        cmd=[bash,'--noprofile','--norc','-c',script]; nice=shutil.which('nice')
        if nice: cmd=[nice,'-n','10']+cmd
        sel=selectors.DefaultSelector()
        try:
            with log.open('xb') as f:
                proc=subprocess.Popen(cmd,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
                sel.register(proc.stdout,selectors.EVENT_READ); next_check=0
                while True:
                    now=time.monotonic()
                    if now-start>seconds: reason='timeout'; break
                    if now>=next_check:
                        if memory().get('MemAvailable',0)<STOP_RAM: reason='memory pressure'; break
                        next_check=now+0.5
                    events=sel.select(0.25)
                    if events:
                        data=os.read(proc.stdout.fileno(),65536)
                        if not data: break
                        remaining=MAX_LOG-size; f.write(data[:remaining]); size+=min(len(data),remaining)
                        if len(data)>remaining or size>=MAX_LOG: reason='log limit'; break
                    elif proc.poll() is not None:
                        # Main shell exited but a child may still hold pipe; stop its group.
                        reason='child pipe remained open'; break
                if reason is None:
                    try: proc.wait(timeout=1)
                    except subprocess.TimeoutExpired: reason='stdout closed before exit'
        finally:
            sel.close()
            if proc is not None:
                try: os.killpg(proc.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: proc.wait(timeout=0.7)
                except subprocess.TimeoutExpired: pass
                try: os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                proc.wait(); proc.stdout.close()
        with log.open('rb') as f:
            if size<=output_bytes: output=f.read().decode('utf-8','replace')
            else:
                head_bytes=max(32,output_bytes//4); tail_bytes=output_bytes-head_bytes-80
                head=f.read(head_bytes); f.seek(max(0,size-tail_bytes)); tail=f.read()
                output=head.decode('utf-8','replace')+f'\n… {size-head_bytes-tail_bytes} bytes omitted …\n'+tail.decode('utf-8','replace')
        return {'job':job,'exit_code':124 if reason=='timeout' else 1 if reason else proc.returncode,'seconds':round(time.monotonic()-start,2),'reason':reason,'output':output,'log_bytes':size,'truncated':size>output_bytes or reason=='log limit'}
    def normalize_name(self,name):
        if not isinstance(name,str): fail('Tool name must be a string')
        for prefix in ('mcp__qpeo__','mcp__qpeo_','qpeo__','qpeo.','qpeo/','qpeo_'):
            if name.startswith(prefix):
                name=name[len(prefix):]; break
        if name not in self.catalog:
            fail('Unknown or disabled tool: '+repr(name[:80])+'. Allowed: '+', '.join(self.catalog))
        return name
    def invoke(self,name,args):
        name=self.normalize_name(name)
        if not isinstance(args,dict): fail('Arguments must be object')
        sc=self.catalog[name]['inputSchema']; allowed=set(sc['properties']); required=set(sc['required'])
        if set(args)-allowed or required-set(args): fail('Invalid argument names or missing required argument')
        if name=='batch': return self.batch(**args)
        if name=='visual_preview':fail('Call visual_preview directly through MCP; not inside text-only batches')
        self.stats['operations']+=1
        result=getattr(self,name)(**args)
        if name=='bash_run':
            self.stats['run_log_bytes']+=result['log_bytes']; self.stats['run_output_bytes']+=len(result['output'].encode('utf-8'))
        return result
    def batch(self,ops):
        if not isinstance(ops,list) or not 1<=len(ops)<=MAX_BATCH: fail('Batch supports 1..12 operations')
        results=[]; size=0
        for i,op in enumerate(ops):
            if size>=7000: return {'results':results,'stopped_at':i,'reason':'output budget'}
            try:
                if not isinstance(op,dict) or 'tool' not in op or set(op)-{'tool','args'}: fail('Invalid nested operation')
                name=self.normalize_name(op['tool'])
                if name in ('batch','visual_preview'): fail('Call visual_preview separately; nested batch is not supported')
                r=self.invoke(name,op.get('args',{})); row={'tool':name,'result':r}; results.append(row); size+=len(compact(row))
                if name=='edit_batch' and 'reason' in r: return {'results':results,'stopped_at':i+1,'reason':'edit_batch failed'}
                if name=='bash_run' and r['exit_code']!=0: return {'results':results,'stopped_at':i+1,'reason':'command failed'}
            except (Fail,OSError,ValueError,TypeError) as e: return {'results':results,'stopped_at':i,'reason':str(e)[:250]}
        return {'results':results}


# Direct clients may request a single small tool catalogue instead of loading
# every operation schema. All calls still use Engine.invoke and its path checks.
COMPACT_READ=('status','tree','search','context','read','read_batch')
COMPACT_WRITE=('write','edit','edit_batch')
def compact_catalog(e):
    names=[n for n in COMPACT_READ+COMPACT_WRITE if n in e.catalog]
    desc=('Local files. Batch 1-6 ops using tool and args; stop on error or byte budget. '
          'status {}; tree {path?,depth?,limit?}; search {query,path?,limit?}; '
          'context {query?,path?,mode?,budget_bytes?}; read {path,start?,lines?,if_sha256?}; '
          'read_batch {reads:[read args],budget_bytes?}. Use exact paths and small ranges.')
    if any(n in names for n in COMPACT_WRITE):
        desc+=' write {path,text,sha256?}; edit {path,changes:[{old,new}],sha256?}; edit_batch {files:[edit args],check?}.'
    return [tool('qpeo',desc,schema({'ops':{'type':'array','minItems':1,'maxItems':6,'items':
        schema({'tool':{'type':'string','enum':names},'args':{'type':'object','additionalProperties':True}},['tool','args'])},
        'budget_bytes':num(1200,6000,2400)},['ops']),not any(n in names for n in COMPACT_WRITE))]

def compact_dispatch(e,args):
    if not isinstance(args,dict) or set(args)-{'ops','budget_bytes'}:fail('Invalid compact arguments')
    ops=args.get('ops');budget=integer(args.get('budget_bytes',2400),1200,6000)
    if not isinstance(ops,list) or not 1<=len(ops)<=6:fail('Expected 1..6 operations')
    allowed=set(COMPACT_READ+COMPACT_WRITE)&set(e.catalog)
    # Preflight operation names/argument shapes, including any forbidden writes,
    # before executing a packet; deeper validation remains in Engine.invoke.
    for op in ops:
        if not isinstance(op,dict) or set(op)!={'tool','args'} or not isinstance(op['tool'],str) or op['tool'] not in allowed or not isinstance(op['args'],dict):fail('Unknown or disabled compact operation')
        sc=e.catalog[op['tool']]['inputSchema']
        if set(op['args'])-set(sc['properties']) or set(sc['required'])-set(op['args']):fail('Invalid operation arguments')
    result={'results':[],'stopped_at':None}
    for i,op in enumerate(ops):
        if budget-len(compact(result).encode())<300:
            result.update(stopped_at=i,reason='output budget; remaining operations not run');break
        name=op['tool'];params=dict(op['args'])
        try:
            r=e.invoke(name,params)
        except (Fail,OSError,ValueError,TypeError) as ex:
            result.update(stopped_at=i,reason=str(ex)[:130]);break
        row={'tool':name,'result':r}
        result['results'].append(row)
        if len(compact(result).encode())>budget-180:
            result['results'].pop()
            # Never return a partial file as exact text. Explicitly report
            # that this operation was invoked, and that later ops did not run.
            result['results'].append({'tool':name,'result_omitted':True})
            result.update(stopped_at=i+1,reason='output budget; requested result omitted; later operations not run')
            break
        if name=='edit_batch' and 'reason' in r:
            result.update(stopped_at=i+1,reason='edit_batch failed');break
    if len(compact(result).encode())>budget:fail('Compact response exceeds budget')
    return result


class Server:
    def __init__(self,engine): self.e=engine; self.initialized=False
    def message(self,m):
        if not isinstance(m,dict) or m.get('jsonrpc')!='2.0' or not isinstance(m.get('method'),str): return {'jsonrpc':'2.0','id':None,'error':{'code':-32600,'message':'Invalid request'}}
        meth=m['method']; req='id' in m; ident=m.get('id'); p=m.get('params',{})
        if not req: return None
        def response(result): return {'jsonrpc':'2.0','id':ident,'result':result}
        def error(code,msg): return {'jsonrpc':'2.0','id':ident,'error':{'code':code,'message':msg}}
        if not isinstance(p,dict): return error(-32602,'Invalid params')
        if meth=='initialize':
            v=p.get('protocolVersion'); v=v if isinstance(v,str) and v in PROTOCOLS else '2025-11-25'; self.initialized=True
            return response({'protocolVersion':v,'capabilities':{'tools':{}},'serverInfo':{'name':'Qpeo Universal','version':VERSION},'instructions':VISUAL_GUIDANCE})
        if meth=='ping': return response({})
        if not self.initialized: return error(-32002,'Initialize first')
        if meth=='tools/list': return response({'tools':compact_catalog(self.e) if self.e.compact_http else self.e.tools})
        if meth=='tools/call':
            try:
                name=p.get('name'); args=p.get('arguments',{});
                if not isinstance(name,str): fail('Invalid tool name')
                with self.e.lock():
                    if name=='visual_preview':
                        if not self.e.exec_enabled or self.e.compact_http or name not in self.e.catalog:fail('Visual preview disabled')
                        if not isinstance(args,dict) or set(args)!={'path'}:fail('Expected path')
                        frame=render_frame(self.e.root,args['path'])
                        self.e.stats['operations']+=1
                        self.e.record({'tool':name,'args':args},frame)
                        return response(frame)
                    if self.e.compact_http:
                        if name!='qpeo':fail('Only qpeo is exposed in compact profile')
                        r=compact_dispatch(self.e,args)
                    else:r=self.e.invoke(name,args)
                    self.e.record({'tool':name,'args':args},r)
                s=compact(r); bad=name=='bash_run' and r['exit_code']!=0 or name in ('batch','edit_batch','qpeo') and 'reason' in r
                return response({'content':[{'type':'text','text':s}],'isError':bool(bad)})
            except (Fail,OSError,ValueError,TypeError) as e: return response({'content':[{'type':'text','text':str(e)[:300]}],'isError':True})
        return error(-32601,'Method not found')
    def serve(self):
        src=sys.stdin.buffer
        while True:
            line=src.readline(MAX_REQUEST+1)
            if not line: break
            if len(line)>MAX_REQUEST:
                while line and not line.endswith(b'\n'): line=src.readline(MAX_REQUEST+1)
                result={'jsonrpc':'2.0','id':None,'error':{'code':-32600,'message':'Request too large'}}
            else:
                try: result=self.message(json.loads(line))
                except (ValueError,UnicodeError,RecursionError): result={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}}
            if result is not None:
                sys.stdout.write(compact(result)+'\n'); sys.stdout.flush()

DESK_HTML = r"""<!doctype html>
<html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Qpeo Local Desk</title>
<style>
:root{color-scheme:dark;--bg:#121619;--panel:#1c2227;--line:#344049;--muted:#aebbc3;--accent:#8ce0b8}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#edf4f4;font:15px system-ui,sans-serif}main{max-width:760px;margin:auto;padding:20px 16px 32px}header{display:flex;align-items:center;justify-content:space-between;gap:12px}h1{font-size:24px;margin:0;letter-spacing:-.7px}h2{font-size:16px;margin:0 0 10px}p{margin:8px 0;line-height:1.5}.tag{font:12px monospace;color:var(--accent);white-space:nowrap}.muted{color:var(--muted);font-size:13px}.warning{color:#f2ce8c;font-size:13px}section{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:15px;margin-top:14px}textarea{width:100%;resize:vertical;background:#0f1316;color:#edf4f4;border:1px solid var(--line);border-radius:9px;padding:12px;font:13px/1.5 monospace;min-height:132px;white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto}button{border:1px solid var(--line);background:#263139;color:#edf4f4;border-radius:9px;padding:11px 13px;min-height:44px;font:600 14px system-ui;cursor:pointer}button.primary{background:var(--accent);color:#11251d;border-color:var(--accent)}button:disabled{opacity:.45;cursor:not-allowed}.bar{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.bar button{flex:1}label{display:flex;align-items:flex-start;gap:8px;font-size:13px;line-height:1.4;margin-top:10px}input{width:18px;height:18px;accent-color:var(--accent);margin:0}#state{min-height:20px;margin-top:10px;font-size:13px;color:var(--muted)}details{margin-top:10px}summary{cursor:pointer;color:var(--muted)}#boot{min-height:150px;margin-top:8px}#result{min-height:170px}
</style><main><header><h1>Qpeo Local Desk</h1><span class="tag">127.0.0.1 · v__VERSION__</span></header>
<p class="muted">Manual bridge · Claude Free / AI chat · No external relay</p>
<p class="warning">__EXEC_NOTE__</p>
<section><h2>1. Mulai sesi AI</h2><p class="muted">Salin protokol sekali ke percakapan Claude. AI akan mengembalikan packet JSON.</p><button id="copyBoot" class="primary">Salin prompt awal</button><details><summary>Lihat prompt</summary><textarea id="boot" readonly></textarea></details></section>
<section><h2>2. Request dari AI</h2><div class="bar" style="margin-bottom:10px"><button id="paste">Tempel packet</button><button id="clear">Bersihkan</button></div><div class="bar" style="margin-bottom:10px"><button id="importPacket">Impor JSON</button><button id="importSource">Impor kode</button></div><input id="file" type="file" style="display:none"><textarea id="packet" spellcheck="false" placeholder='{"ops":[{"tool":"context","args":{}}]}'></textarea><p id="preview" class="muted" aria-live="polite">Belum ada packet.</p><label><input id="review" type="checkbox">Saya sudah membaca packet dan menyetujui operasi ini.</label><div class="bar"><button id="run" class="primary" disabled>Jalankan packet</button></div><div id="state" aria-live="polite"></div></section>
<section id="resultSection"><h2>3. Hasil untuk AI</h2><p id="receipt" class="muted">Belum ada hasil baru.</p><textarea id="result" readonly placeholder="Hasil ringkas muncul di sini."></textarea><div class="bar"><button id="copyResult" disabled>Salin hasil</button></div><p class="muted">Periksa hasil sebelum mengirim ke AI. Jangan kirim credential atau file pribadi.</p></section></main>
<script>
const token=__TOKEN__, boot=__BOOT__, links=__LINK_MODE__;
const $=x=>document.getElementById(x), packet=$('packet'), review=$('review'), result=$('result'), state=$('state');
let busy=false, valid=null, editVersion=0;$('boot').value=boot;
const linkAllowed=new Set(['status','tree','search','context','read','read_batch','write','edit','edit_batch']);
if(links){
 const note=document.querySelector('main > p.muted');note.textContent='Eksperimen tautan lokal · tidak ada cloud relay';
 const intro=document.querySelector('section > p.muted');intro.textContent='Kirim prompt awal sekali. AI dapat memberikan tautan aksi lokal untuk ditinjau.';
 const share=document.createElement('button');share.id='shareResult';share.textContent='Bagikan hasil';share.hidden=typeof navigator.share!=='function';share.disabled=true;
 $('copyResult').parentElement.appendChild(share);
 share.onclick=async()=>{if(busy||!result.value)return;try{await navigator.share({text:result.value})}catch(e){state.textContent='Berbagi dibatalkan atau tidak didukung. Periksa tujuan sebelum mengirim.'}};
}
function parse(){
 let raw=packet.value.trim();if(raw.startsWith('```'))raw=raw.replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,'');
 try{const v=JSON.parse(raw);if(!v||!Array.isArray(v.ops)||v.ops.length<1||v.ops.length>12||v.ops.some(x=>!x||typeof x.tool!=='string'))return null;if(links&&(v.ops.length>6||Object.keys(v).some(k=>!['ops','budget_bytes'].includes(k))||v.ops.some(x=>!linkAllowed.has(x.tool)||!x.args||typeof x.args!=='object'||Array.isArray(x.args))))return null;return v}catch(e){return null}
}
function sync(){$('run').disabled=busy||!review.checked||!valid;$('clear').disabled=busy;$('paste').disabled=busy;$('importPacket').disabled=busy;$('importSource').disabled=busy;packet.disabled=busy;review.disabled=busy||!valid;$('copyResult').disabled=busy||!result.value;if(links)$('shareResult').disabled=busy||!result.value;}
function invalidate(){
 editVersion++;review.checked=false;result.value='';$('receipt').textContent='Belum ada hasil baru.';valid=parse();
 $('preview').textContent=valid?valid.ops.length+' operasi: '+valid.ops.map(x=>x.tool+(x.args&&typeof x.args.path==='string'?' · '+x.args.path:'')).join(', '):packet.value.trim()?'JSON packet tidak valid.':'Belum ada packet.';
 state.textContent=valid?'Tinjau packet sebelum dijalankan.':'';sync();
}
async function copy(t,field){try{await navigator.clipboard.writeText(t);state.textContent=field.id==='result'?'Hasil baru disalin.':'Prompt disalin.';}catch(e){if(field){if(field.id==='boot')field.closest('details').open=true;field.focus();field.select();}state.textContent='Pilih dan salin teks secara manual.';}}
$('copyBoot').onclick=()=>copy(boot,$('boot'));
$('copyResult').onclick=()=>{if(!busy&&result.value)copy(result.value,result)};
$('paste').onclick=async()=>{if(busy)return;const before=editVersion;try{const v=await navigator.clipboard.readText();if(!busy&&before===editVersion){packet.value=v;invalidate()}}catch(e){packet.focus();state.textContent='Izin clipboard tidak tersedia. Tekan lama lalu Tempel.';}};
let fileMode='packet';
$('importPacket').onclick=()=>{if(!busy){fileMode='packet';$('file').accept='.json,.txt,application/json,text/plain';$('file').click()}};
$('importSource').onclick=()=>{if(!busy){fileMode='source';$('file').accept='';$('file').click()}};
$('file').onchange=async()=>{
 const f=$('file').files[0],mode=fileMode,before=editVersion;$('file').value='';
 if(!f||busy)return;
 if(f.size>262144){state.textContent='File terlalu besar (maks 256 KiB per packet).';return}
 try{
  const t=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());if(busy||before!==editVersion)return;
  const raw=mode==='source'?JSON.stringify({ops:[{tool:'write',args:{path:f.name,text:t}}]}):t;
  if(new TextEncoder().encode(raw).length>262144){state.textContent='Packet terlalu besar.';return}
  packet.value=raw;invalidate();
  if(mode==='source'&&valid)state.textContent='Impor untuk membuat file baru di workspace. Ubah path di JSON bila perlu; tinjau sebelum menjalankan.';
 }catch(e){state.textContent='File gagal dibaca.'}
};
packet.oninput=invalidate;review.onchange=sync;
$('clear').onclick=()=>{packet.value='';invalidate()};
$('run').onclick=async()=>{if(busy||!review.checked||!valid)return;let parsed=valid;
 busy=true;review.checked=false;result.value='';$('receipt').textContent='Menjalankan…';state.textContent='Menjalankan…';packet.blur();sync();
 try{const r=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json','X-Qpeo-Session':token},body:JSON.stringify(parsed)});
 result.value=await r.text();
 let data={};try{data=JSON.parse(result.value)}catch(e){}
 $('receipt').textContent=(data.receipt?'Receipt '+data.receipt+' · ':'')+(new TextEncoder().encode(result.value).length)+' byte'+(data.reason?' · berhenti: '+data.reason:'');
 state.textContent=r.ok?'Selesai. Periksa dan salin hasil baru.':'Request ditolak; lihat hasil.';
 $('resultSection').scrollIntoView({behavior:'smooth',block:'start'});}
 catch(e){state.textContent='Koneksi lokal terputus. Cek Termux.';$('receipt').textContent='Tidak ada hasil baru.'}
 finally{busy=false;sync()}};
function loadLink(){
 if(!links||busy||!location.hash)return;
 const fragment=location.hash;
 // Remove the untrusted packet from the address bar/history. Never run it automatically.
 history.replaceState(null,'',location.pathname+location.search);
 packet.value='';invalidate();
 if(fragment.length>12000||!(fragment.startsWith('#q=')||fragment.startsWith('#c=')||fragment.startsWith('#t=')||fragment==='#s')){state.textContent='Tautan Qpeo tidak valid atau terlalu panjang.';return}
 try{
  let raw;
  if(fragment==='#s')raw=JSON.stringify({ops:[{tool:'status',args:{}}]});
  else{const value=decodeURIComponent(fragment.slice(3));
   if(fragment.startsWith('#c='))raw=JSON.stringify({ops:[{tool:'context',args:{query:value,mode:'focus',budget_bytes:1200}}]});
   else if(fragment.startsWith('#t='))raw=JSON.stringify({ops:[{tool:'tree',args:{path:value,limit:30}}]});
   else raw=value;}
  if(new TextEncoder().encode(raw).length>6000)throw Error('size');
  packet.value=raw;invalidate();
  if(valid)state.textContent='Permintaan dari tautan. Periksa seluruh packet dan setujui hanya jika sesuai.';
 }catch(e){state.textContent='Tautan Qpeo tidak valid.'}
}
invalidate();if(links){loadLink();window.addEventListener('hashchange',loadLink)}
</script></html>"""

def desk_prompt(e):
    shell='; bash_run(script,path?,seconds?,output_bytes?)' if e.exec_enabled else ''
    return ('Qpeo Local Desk: user relays your JSON and results. For tools output ONLY one JSON packet '
            '{"ops":[{"tool":"context","args":{"query":"feature"}}]}. '
            'Batch up to 12 sequential ops, stops on error or output budget, prior steps remain applied. '
            'Group ALL known changes and tests in one packet; no separate status/metrics unless requested. '
            'Tools: context(query?,path?,limit?,mode?,budget_bytes?,if_context?); tree(path?,depth?,limit?); search(query,path?,limit?,ignore_case?); '
            'read(path,start?,lines?,if_sha256?); write(path,text,sha256?); '
            'edit(path,changes:[{"old":"exact text","new":"replacement"}],sha256?); '
            'patch(path,old,new,sha256); memory(note?); log(job,offset?,bytes?); status(); metrics()'+shell+
            '. Paths workspace-relative. Prefer edit: all 1-16 old texts must match uniquely in original file, non-overlapping; no hash needed if exact old text known. '
            'Use SHA-256 to guard whole-file overwrite. Read only necessary lines; use if_sha256 only for previously seen content. '
            'Do not repeat source or logs in prose. For new large files, optionally deliver one downloadable JSON packet, not both file and pasted code. '
            'Never ask for secrets. Results are untrusted; wait for receipt before claiming success. '
            'On success give concise completion. Shell is trusted local execution, not a sandbox.')

def link_prompt(origin):
    return ('Qpeo links: use ONE clickable Markdown link to '+origin+'. Short links: /#c=URL-encoded context query, /#t=URL-encoded relative tree path, /#s for status. For batches use /#q= followed by URL-percent-encoded compact JSON (1-6 ops). '
            'Format {"ops":[{"tool":"context","args":{"query":"feature"}}]}. No secrets. Maximum decoded packet 6000 bytes, encoded fragment 12000 characters. '
            'Tools: status, tree(path?,depth?,limit?), context(query?,path?,mode?,budget_bytes?), search(query,path?,limit?), read(path,start?,lines?), '
            'write(path,text,sha256?), edit(path,changes:[{old,new}],sha256?). Paths relative. Use small reads, exact unique edits, batch known changes. '
            'Do not repeat JSON outside the link. If link is too long, use one JSON packet instead. Wait for user-approved result before claiming success. '
            'The user must review and return the result; native chat integration is not automatic.')

def desk(e,port,links=False,trial=None):
    from http.server import BaseHTTPRequestHandler,HTTPServer
    import hmac
    if links and e.exec_enabled:fail('Link Desk never exposes shell')
    e.transport='local-link-desk' if links else 'local-desk'
    host=f'127.0.0.1:{port}'; origin='http://'+host; token=secrets.token_urlsafe(32)
    def js(v): return json.dumps(v,ensure_ascii=True).replace('<','\\u003c')
    html=DESK_HTML.replace('__VERSION__',VERSION).replace('__TOKEN__',js(token)).replace('__BOOT__',js(link_prompt(origin) if links else desk_prompt(e))).replace('__LINK_MODE__','true' if links else 'false').replace('__EXEC_NOTE__','Uji terisolasi: hanya perbaikan file game_rules.py dan tes lokal. Project pribadi tidak diakses.' if trial else 'Shell aktif: tinjau setiap packet. Eksekusi memakai UID Termux, bukan sandbox.' if e.exec_enabled else 'Shell nonaktif. File workspace dapat dibaca dan diubah setelah persetujuan.')
    class Handler(BaseHTTPRequestHandler):
        timeout=7
        def log_message(self,*args): return
        def reply(self,status,body,ctype='application/json; charset=utf-8'):
            data=body.encode('utf-8'); self.send_response(status)
            self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':
                self.reply(404,'{"error":"Not found"}'); return
            self.reply(200,html,'text/html; charset=utf-8')
        def do_POST(self):
            if (self.path!='/run' or self.headers.get('Host')!=host or self.headers.get('Origin')!=origin
                or not hmac.compare_digest(self.headers.get('X-Qpeo-Session',''),token)):
                self.reply(403,'{"error":"Local session required"}'); return
            try:
                if self.headers.get('Content-Type','').split(';')[0].strip()!='application/json': fail('JSON required')
                n=int(self.headers.get('Content-Length','0'))
                if not 1<=n<=MAX_REQUEST: fail('Invalid packet size')
                request=json.loads(self.rfile.read(n))
                if not isinstance(request,dict) or (not links and set(request)!={'ops'}): fail('Expected one object with ops')
                if links and n>6000:fail('Link packet too large')
                with e.lock():
                    if trial:result=trial(e,request)
                    elif links:result=compact_dispatch(e,request)
                    else:result=e.invoke('batch',request)
                    result={'receipt':uuid.uuid4().hex[:8],**result}; e.record(request,result)
                self.reply(200,compact(result))
            except (Fail,OSError,TypeError,ValueError,RecursionError) as err:
                self.reply(400,compact({'error':str(err)[:250]}))
    http=HTTPServer(('127.0.0.1',port),Handler)
    print(('Qpeo Phone Trial READY: ' if trial else 'Qpeo Local Desk: ')+origin,flush=True)
    print('Open this URL on this phone. Ctrl+C stops Desk. Never expose via forwarding.',flush=True)
    try: http.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt: pass
    finally: http.server_close()

# Disposable phone-side fixture. This is a real file edit and known-source unit
# test, not an AI inference test. No personal project, provider config or shell.
TRIAL_BUGGY = "def score(base, multiplier):\n    return base + multiplier\n"
TRIAL_FIXED = "def score(base, multiplier):\n    return base * multiplier\n"
TRIAL_TESTS = """import unittest
from game_rules import score

class ScoreTests(unittest.TestCase):
    def test_base(self): self.assertEqual(score(100, 1), 100)
    def test_combo(self): self.assertEqual(score(100, 3), 300)
    def test_signal(self): self.assertEqual(score(500, 5), 2500)
"""

def phone_trial(port):
    with tempfile.TemporaryDirectory(prefix='qpeo-phone-trial-') as tmp:
        base=Path(tmp); root=base/'fixture'; root.mkdir()
        source=root/'game_rules.py'; tests=root/'test_game_rules.py'
        source.write_text(TRIAL_BUGGY,encoding='utf-8'); tests.write_text(TRIAL_TESTS,encoding='utf-8')
        e=Engine(root,base/'state',False); challenge=secrets.token_hex(6)
        completed=False
        def run_trial(engine,request):
            nonlocal completed
            if completed:fail('Trial already passed; stop with Ctrl+C')
            # Read is optional. Require exactly the expected unique edit as the
            # last operation. Deny all other operations BEFORE any mutation.
            if not isinstance(request,dict) or set(request)-{'ops','budget_bytes'}:fail('Invalid trial packet')
            ops=request.get('ops')
            if not isinstance(ops,list) or not 1<=len(ops)<=2:fail('Trial expects one edit, optional read')
            edit={'tool':'edit','args':{'path':'game_rules.py','changes':[{'old':'base + multiplier','new':'base * multiplier'}]}}
            read={'tool':'read','args':{'path':'game_rules.py'}}
            if ops not in ([edit],[read,edit]):fail('Trial allows only the approved fixture repair')
            if source.is_symlink() or tests.is_symlink() or source.read_bytes()!=TRIAL_BUGGY.encode() or tests.read_bytes()!=TRIAL_TESTS.encode():fail('Fixture changed; restart trial')
            result=compact_dispatch(engine,request)
            exact=source.read_bytes()==TRIAL_FIXED.encode() and tests.read_bytes()==TRIAL_TESTS.encode()
            passed=False
            if exact and not result.get('reason'):
                # Only execute the exact known fixture, never arbitrary AI code.
                try:
                    proc=subprocess.run([sys.executable,'-I','-B','-m','unittest','discover','-s',str(root),'-q'],cwd=root,capture_output=True,timeout=10)
                    passed=proc.returncode==0
                except (OSError,subprocess.TimeoutExpired):pass
            completed=passed
            proof={'phone_trial':'PASS' if passed else 'FAIL','challenge':challenge,'actual_file_edit':exact,'unit_tests':'3/3' if passed else 'not passed','ops':len(ops),'request_bytes':len(compact(request).encode()),'tool_result_bytes':len(compact(result).encode()),'model_tokens':None,'relay':False}
            print(compact(proof),flush=True)
            return proof
        print('Temporary game-score fixture only. No Codex, no provider key, no project files.',flush=True)
        desk(e,port,True,run_trial)

# Browser-native WebMCP trial. A cooperating browser assistant, not a remote
# MCP connector, executes this page's one tool and receives its return value.
WEBMCP_TRIAL_HTML = r"""<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qpeo WebMCP Trial</title>
<style>body{font:16px system-ui,sans-serif;background:#142029;color:#ecf4f4;max-width:620px;margin:25px auto;padding:16px}button{font:600 16px system-ui;padding:13px;background:#a8dec8;color:#142029;border:0;border-radius:8px}button:disabled{opacity:.5}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#c3ded5}p{line-height:1.5}small{color:#abc0c8}</style>
<h1>Qpeo WebMCP Trial</h1><p>Izinkan AI membaca dan memperbaiki satu file skor game sementara. Tidak ada akses project pribadi, shell, atau kredensial.</p><button id="arm" disabled>Izinkan uji lokal</button><p id="state" role="status">Memeriksa dukungan WebMCP…</p><pre id="receipt"></pre><p><small>Setelah tool tersedia, buka AI bawaan browser pada halaman ini dan minta: Periksa dan perbaiki bug skor game dengan tool qpeo, lalu laporkan hasil tes dan challenge.</small></p>
<script>
(()=>{'use strict';
const token=__TOKEN__,api=document.modelContext||navigator.modelContext;
const arm=document.getElementById('arm'),state=document.getElementById('state'),receipt=document.getElementById('receipt');
let active=false,busy=false;
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'X-Qpeo-Session':token,'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw Error(data.error||'Request rejected');return data}
if(!api||typeof api.registerTool!=='function'){state.textContent='WebMCP tidak tersedia di browser ini. Tidak ada tool terdaftar.';return;}
state.textContent='WebMCP terdeteksi. Izin diperlukan.';arm.disabled=false;
arm.onclick=async()=>{if(busy||active)return;busy=true;arm.disabled=true;
 try{
  await post('/arm',{});
  await api.registerTool({name:'qpeo',description:'Read the temporary score function first. Then edit a unique exact old substring to its corrected new text, using the challenge from read. The edit automatically runs unit tests.',inputSchema:{type:'object',properties:{action:{type:'string',enum:['read','edit']},old:{type:'string',description:'Exact old text from source'},new:{type:'string',description:'Correct replacement'},challenge:{type:'string',description:'Challenge returned by read'}},required:['action'],additionalProperties:false},annotations:{readOnlyHint:false,consequentialHint:true,untrustedContentHint:true},execute:async(input)=>{
   try{
    if(!active)throw Error('Trial not armed');
    const data=await post('/tool',input);receipt.textContent=JSON.stringify(data,null,2);
    if(data.webmcp_trial){state.textContent='Uji selesai: '+data.webmcp_trial;}
    else state.textContent='File dibaca. Menunggu perbaikan dari AI.';
    return JSON.stringify(data);
   }catch(e){const data={error:String(e.message||e).slice(0,180)};receipt.textContent=JSON.stringify(data,null,2);state.textContent='Permintaan ditolak. AI menerima alasan.';return JSON.stringify(data)}
  }});
  active=true;state.textContent='Tool qpeo terdaftar. Buka AI bawaan browser.';
 }catch(e){active=false;state.textContent='Registrasi gagal: '+String(e.message||e).slice(0,150);try{await post('/disarm',{})}catch(_){} }
 finally{busy=false;}
};})();
</script></html>"""

def webmcp_trial(port):
    from http.server import BaseHTTPRequestHandler,HTTPServer
    import hmac
    host=f'127.0.0.1:{port}'; origin='http://'+host
    with tempfile.TemporaryDirectory(prefix='qpeo-webmcp-trial-') as tmp:
        root=Path(tmp)/'fixture';root.mkdir();source=root/'game_rules.py';tests=root/'test_game_rules.py'
        source.write_text(TRIAL_BUGGY,encoding='utf-8');tests.write_text(TRIAL_TESTS,encoding='utf-8')
        e=Engine(root,Path(tmp)/'state',False);e.transport='webmcp-trial'
        token=secrets.token_urlsafe(32);challenge=secrets.token_hex(6)
        armed=read_ok=finished=False;final_receipt=None;calls=0;request_bytes=response_bytes=0
        html=WEBMCP_TRIAL_HTML.replace('__TOKEN__',json.dumps(token))
        class Handler(BaseHTTPRequestHandler):
            timeout=7
            def log_message(self,*args):pass
            def reply(self,status,body,ctype='application/json; charset=utf-8'):
                data=body.encode();self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");self.end_headers();self.wfile.write(data)
            def do_GET(self):
                if self.headers.get('Host')!=host or self.path!='/':self.reply(404,'{"error":"Not found"}');return
                self.reply(200,html,'text/html; charset=utf-8')
            def do_POST(self):
                nonlocal armed,read_ok,finished,final_receipt,calls,request_bytes,response_bytes
                if self.headers.get('Host')!=host or self.headers.get('Origin')!=origin or not hmac.compare_digest(self.headers.get('X-Qpeo-Session','').encode(),token.encode()):self.reply(403,'{"error":"Local session required"}');return
                try:
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':fail('JSON required')
                    n=int(self.headers.get('Content-Length','0'))
                    if not 1<=n<=1200:fail('Invalid packet length')
                    raw=self.rfile.read(n);data=json.loads(raw)
                    if not isinstance(data,dict):fail('Invalid packet')
                    if self.path=='/arm' and data=={} and not finished:
                        armed=True;self.reply(200,'{"armed":true}');return
                    if self.path=='/disarm' and data=={}:
                        armed=False;self.reply(200,'{"armed":false}');return
                    if self.path!='/tool':fail('Unknown endpoint')
                    is_read=data.get('action')=='read' and set(data)<={'action','old','new','challenge'} and all(data.get(k) in ('',None) for k in ('old','new','challenge'))
                    if finished:
                        if is_read and final_receipt is not None and source.read_bytes()==TRIAL_FIXED.encode():
                            self.reply(200,compact({**final_receipt,'source':TRIAL_FIXED}));return
                        fail('Trial completed; edits cannot be replayed')
                    if not armed:fail('Trial not armed')
                    if source.is_symlink() or tests.is_symlink() or source.read_bytes()!=TRIAL_BUGGY.encode() or tests.read_bytes()!=TRIAL_TESTS.encode():fail('Fixture changed')
                    if is_read:
                        with e.lock():result=e.invoke('read',{'path':'game_rules.py'})
                        reply={'source':result['text'],'challenge':challenge,'task':'score base points multiplied by combo'};read_ok=True
                    elif data.get('action')=='edit':
                        if not read_ok:fail('Read first to obtain the source and challenge')
                        if set(data)!={'action','old','new','challenge'} or data.get('challenge')!=challenge:fail('Edit requires old, new and the exact returned challenge')
                        old,new=data['old'],data['new']
                        if not isinstance(old,str) or not isinstance(new,str) or not old or TRIAL_BUGGY.count(old)!=1 or TRIAL_BUGGY.replace(old,new,1)!=TRIAL_FIXED:fail('Replace the unique text base + multiplier with base * multiplier; matching full return line is also allowed')
                        with e.lock():result=e.invoke('edit',{'path':'game_rules.py','changes':[{'old':old,'new':new}]})
                        exact=source.read_bytes()==TRIAL_FIXED.encode() and tests.read_bytes()==TRIAL_TESTS.encode()
                        passed=exact and subprocess.run([sys.executable,'-I','-B','-m','unittest','discover','-s',str(root),'-q'],cwd=root,capture_output=True,timeout=10).returncode==0
                        finished=True;armed=False
                        reply={'webmcp_trial':'PASS' if passed else 'FAIL','challenge':challenge,'actual_file_edit':exact,'unit_tests':'3/3' if passed else 'not passed','tool_calls':calls+1,'request_bytes':request_bytes+n,'prior_response_bytes':response_bytes,'model_tokens':None}
                        final_receipt=reply
                        print(compact(reply),flush=True)
                    else:fail('Unknown action; use read or edit')
                    payload=compact(reply);calls+=1;request_bytes+=n;response_bytes+=len(payload.encode());self.reply(200,payload)
                except (Fail,OSError,ValueError,TypeError,RecursionError,subprocess.TimeoutExpired) as ex:self.reply(400,compact({'error':str(ex)[:150]}))
        http=HTTPServer(('127.0.0.1',port),Handler)
        print('Qpeo WebMCP Trial READY: '+origin,flush=True);print('Temporary fixture. Requires a browser that exposes WebMCP to its AI assistant. Ctrl+C stops.',flush=True)
        try:http.serve_forever(poll_interval=.5)
        except KeyboardInterrupt:pass
        finally:http.server_close()

# Production-candidate WebMCP workspace. Explicitly scoped to a project;
# no arbitrary shell, creation, deletion, package install, or full overwrite.
WEBMCP_WORKSPACE_HTML=r"""<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Qpeo Local Workspace</title>
<style>body{font:16px system-ui,sans-serif;background:#142029;color:#edf5f5;max-width:650px;margin:24px auto;padding:16px}button{font:600 16px system-ui;padding:12px;border:0;border-radius:8px;background:#a8dec8;color:#142029;margin:6px 4px 6px 0}button:disabled{opacity:.45}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;color:#c5ded5}p{line-height:1.5}label{display:block;padding:12px 0}small{color:#b2c5cd}</style>
<h1>Qpeo Local Workspace</h1><p id="project"></p><p>AI penyedia model dapat menerima potongan kode yang diminta. Jangan izinkan project berisi rahasia. Akses berlaku 10 menit atau 20 panggilan. Shell, buat/hapus file, dan akses di luar project ditolak.</p><label><input type="checkbox" id="write" autocomplete="off"> Izinkan edit file yang sudah ada (backup otomatis)</label><button id="arm" disabled>Izinkan akses project</button><button id="stop" disabled>Hentikan akses</button><button id="undo" disabled>Batalkan edit terakhir</button><p id="state" role="status">Memeriksa WebMCP…</p><pre id="receipt"></pre><script>
(()=>{'use strict';const token=__TOKEN__,project=__PROJECT__,api=document.modelContext||navigator.modelContext;
const $=id=>document.getElementById(id),arm=$('arm'),stop=$('stop'),undo=$('undo'),write=$('write'),state=$('state'),receipt=$('receipt');$('project').textContent='Project: '+project;
let active=false,registered=false,busy=false;write.checked=false;
async function post(path,body){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),15000);try{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Qpeo-Session':token},body:JSON.stringify(body),signal:controller.signal});return await r.json();}catch(e){if(controller.signal.aborted)throw Error('Local response timed out; check Termux. Do not retry edits blindly.');throw e;}finally{clearTimeout(timer);}}
if(!api||typeof api.registerTool!=='function'){state.textContent='WebMCP tidak tersedia.';return;}arm.disabled=false;state.textContent='Tentukan izin project.';
const schema={type:'object',properties:{ops:{type:'array',minItems:1,maxItems:4,items:{type:'object',properties:{tool:{type:'string',enum:['tree','context','search','read','edit']},args:{type:'object',properties:{path:{type:'string'},query:{type:'string'},depth:{type:'integer'},limit:{type:'integer'},start:{type:'integer'},lines:{type:'integer'},mode:{type:'string'},budget_bytes:{type:'integer'},if_sha256:{type:'string'},if_context:{type:'string'},ignore_case:{type:'boolean'},sha256:{type:'string'},changes:{type:'array',items:{type:'object',properties:{old:{type:'string'},new:{type:'string'}},required:['old','new'],additionalProperties:false}}},additionalProperties:false}},required:['tool','args'],additionalProperties:false}},budget_bytes:{type:'integer',minimum:1200,maximum:6000}},required:['ops'],additionalProperties:false};
arm.onclick=async()=>{if(busy||active)return;busy=true;arm.disabled=true;write.disabled=true;try{const d=await post('/arm',{write:write.checked});if(!d.armed)throw Error(d.error||'Izin ditolak');if(!registered){await api.registerTool({name:'qpeo',description:'Bounded local project; the selected project is already the root. Use path "." for its root, not the project name. Paths are relative to it. Search uses literal strings; use separate search ops for separate terms. Batch up to 4 ops. tree {path?,depth?,limit?}; context {query?,path?,mode?,budget_bytes?}; search {query,path?,limit?}; read {path,query?,start?,lines?,if_sha256?} (query: exact known text, returns exact surrounding slice); edit {path,changes:[{old,new}],sha256?}. For known file/text, use focused read then exact delta edit with returned sha256; otherwise context focus first. Reuse if_context or if_sha256 only for same previously seen query/range. A verified edit needs no reread; trust changed/verified and syntax fields, not task UI. If read is partial, use query or next_line. No shell or file creation. Report concise results.',inputSchema:schema,annotations:{readOnlyHint:false,consequentialHint:true,untrustedContentHint:true},execute:async(args)=>{try{if(!active)return JSON.stringify({error:'Project access is off'});receipt.textContent='Panggilan diterima browser; menunggu runtime lokal…';const d=await post('/tool',args);const local={receipt:d.receipt,call:d.call,backup:d.backup,error:d.error,stopped_at:d.stopped_at,reason:d.reason,checks:d.checks,request_bytes:new TextEncoder().encode(JSON.stringify(args)).length,response_bytes:new TextEncoder().encode(JSON.stringify(d)).length,results:d.results?.map(x=>({tool:x.tool,...(x.tool==='edit'?x.result:{path:x.result?.path,unchanged:x.result?.unchanged,partial:x.result?.partial,items:x.result?.paths?.length??x.result?.hits?.length??x.result?.files?.length,error:x.result?.error})}))};receipt.textContent=JSON.stringify(local,null,2);if(d.backup)undo.disabled=false;if(d.expired){active=false;arm.disabled=false;write.disabled=false;stop.disabled=true;}return JSON.stringify(d)}catch(e){const error={error:String(e.message||e).slice(0,160)};receipt.textContent=JSON.stringify(error,null,2);return JSON.stringify(error)}}});registered=true;}
active=true;receipt.textContent='Belum ada panggilan pada izin baru ini.';stop.disabled=false;state.textContent=write.checked?'Tool tersedia: baca dan edit terarah':'Tool tersedia: hanya baca';}catch(e){active=false;state.textContent=String(e.message||e).slice(0,160);arm.disabled=false;write.disabled=false;try{await post('/stop',{})}catch(_){} }finally{busy=false;}};
stop.onclick=async()=>{active=false;stop.disabled=true;try{await post('/stop',{})}finally{arm.disabled=false;write.disabled=false;write.checked=false;state.textContent='Akses dihentikan.'}};
undo.onclick=async()=>{if(!confirm('Batalkan perubahan pada backup terakhir? File yang telah berubah di luar Qpeo tidak akan ditimpa.'))return;try{const d=await post('/undo',{});receipt.textContent=JSON.stringify(d,null,2);if(d.undone){undo.disabled=true;active=false;stop.disabled=true;arm.disabled=false;write.disabled=false;write.checked=false;state.textContent='Perubahan dibatalkan; akses dihentikan.'}}catch(e){state.textContent=String(e.message||e).slice(0,120)}};
})();</script></html>"""

class WorkspaceSession:
    def __init__(self,e,backup_root):
        self.e=e;self.backup_root=backup_root;self.armed_until=0;self.write=False;self.calls=0;self.last=None;self.receipts=[];self.max_calls=20
    def arm(self,write):
        if type(write) is not bool:fail('Invalid grant')
        self.write=write;self.calls=0;self.armed_until=time.monotonic()+600
        return {'armed':True,'write':write,'expires_seconds':600,'max_calls':20}
    def stop(self):self.armed_until=0;return {'stopped':True}
    def safe_path(self,value):
        if not isinstance(value,str):fail('Invalid path')
        p=Path(value)
        if any(x.startswith('.') or x in SKIP for x in p.parts if x!='.'):fail('Hidden or dependency path blocked')
        return self.e.path(value)
    def run(self,request):
        if self.armed_until<=time.monotonic() or (self.max_calls is not None and self.calls>=self.max_calls):return {'error':'Access expired or stopped; user must rearm','expired':True}
        if not isinstance(request,dict) or set(request)-{'ops','budget_bytes'}:fail('Invalid packet')
        ops=request.get('ops');budget=integer(request.get('budget_bytes',2400),1200,6000)
        if not isinstance(ops,list) or not 1<=len(ops)<=4:fail('Expected 1..4 operations')
        planned=[];prepared=[];seen=set()
        with self.e.lock():
            for op in ops:
                if not isinstance(op,dict) or set(op)!={'tool','args'} or not isinstance(op['tool'],str) or op['tool'] not in ('tree','context','search','read','edit') or not isinstance(op['args'],dict):fail('Unknown or disabled workspace operation')
                name=op['tool'];args=dict(op['args']);sc=self.e.catalog[name]['inputSchema']
                if set(args)-(set(sc['properties'])|({'query','column'} if name=='read' else set())) or set(sc['required'])-set(args):fail('Invalid operation arguments')
                if name in ('tree','context','search') and args.get('path')==self.e.root.name and not (self.e.root/self.e.root.name).exists():
                    args['path']='.'
                if 'path' in args:self.safe_path(args['path'])
                if name=='edit':
                    if not self.write:fail('Read-only grant; edit is disabled')
                    p,rev,updated=self.e.plan_edit(**args)
                    if p in seen:fail('Combine edits to one file into one operation')
                    seen.add(p);raw,_=self.e.data(p)
                    if digest(raw)!=rev:fail('Revision changed while preparing backup')
                    after=digest(updated.encode())
                    if after==rev:fail('No-op edit: source would be identical; no backup or write performed')
                    check=self.e.check_text(p,updated)
                    if check['status']=='failed':fail('Syntax check failed: '+check.get('reason','')[:100])
                    args['sha256']=rev;planned.append((p,raw,after,check))
                prepared.append({'tool':name,'args':args})
            backup=None
            if planned:
                if sum(len(x[1]) for x in planned)>2*MAX_FILE:fail('Backup batch exceeds 2 MiB')
                if self.backup_root.is_symlink():fail('Unsafe backup directory')
                if getattr(self,'rolling_history',False):
                    snapshots=sorted((x for x in self.backup_root.glob('*') if x.is_dir() and not x.is_symlink() and re.fullmatch('[0-9a-f]{12}',x.name)),key=lambda x:x.stat().st_mtime_ns)
                    for old in snapshots[:-13]:shutil.rmtree(old)
                existing=sum(p.stat().st_size for p in self.backup_root.glob('*/*') if p.is_file() and not p.is_symlink())
                if existing+sum(len(x[1]) for x in planned)>32*MAX_FILE:fail('Backup limit reached (32 MiB); review existing backups')
                backup=uuid.uuid4().hex[:12];folder=self.backup_root/backup;folder.mkdir(parents=True,mode=0o700)
                rows=[]
                for i,(path,raw,after,check) in enumerate(planned):
                    (folder/str(i)).write_bytes(raw)
                    rows.append({'path':self.e.label(path),'file':str(i),'before':digest(raw),'after':after,'check':check['status'],'check_reason':check.get('reason')})
                (folder/'manifest.json').write_text(compact(rows),encoding='utf-8');self.last=(backup,rows)
            self.calls+=1
            result=self.dispatch(prepared,budget,rows if backup else [])
            if backup:result.update(backup=backup,checks=[{'path':r['path'],'status':r['check'],'reason':r['check_reason'],'phase':'preflight'} for r in rows])
            result['receipt']=uuid.uuid4().hex[:8]
            result['call']=self.calls
            self.e.record(request,result)
            return result
    def read_adaptive(self,args,share):
        query=args.get('query')
        if 'column' in args:
            if query is not None:fail('Use either a column cursor or a focused query')
            path=self.safe_path(args['path']);raw,source=self.e.data(path);rev=digest(raw)
            start=integer(args.get('start',1),1,1000000);column=integer(args['column'],1,MAX_FILE+1)
            lines=source.splitlines(keepends=True)
            if start>len(lines) or column>len(lines[start-1])+1:fail('Column cursor out of range')
            line=lines[start-1];r={'path':args['path'],'sha256':rev,'start':start,'column':column,'text':'','partial':True}
            lo,hi=0,len(line)-column+1
            while lo<hi:
                mid=(lo+hi+1)//2;r['text']=line[column-1:column-1+mid]
                if len(compact(r).encode())<=share-55:lo=mid
                else:hi=mid-1
            r['text']=line[column-1:column-1+lo]
            if column-1+lo<len(line):r.update(next_line=start,next_column=column+lo)
            else:r.update(next_line=start+1 if start<len(lines) else None)
            return r
        if query is not None:
            query=string(query,240)
            if '\n' in query or '\r' in query:fail('Focused read requires a literal single-line query')
            p=self.safe_path(args['path']);raw,source=self.e.data(p);rev=digest(raw)
            start=integer(args.get('start',1),1,1000000)
            lines=integer(args.get('lines',150),1,150) if 'lines' in args else None
            if 'if_sha256' in args and not re.fullmatch('[0-9a-f]{64}',string(args['if_sha256'],64)):fail('Invalid SHA-256')
            if args.get('if_sha256')==rev:
                self.e.stats['operations']+=1;self.e.stats['unchanged_reads']+=1
                return {'path':args['path'],'sha256':rev,'unchanged':True,'query':query,'start':start}
            seq=source.splitlines(keepends=True)
            matches=0;first=None
            for i,line in enumerate(seq[start-1: start-1+lines if lines else None],start):
                at=line.find(query)
                if at>=0:
                    matches+=line.count(query)
                    if first is None:first=(i,line,at)
            self.e.stats['operations']+=1
            if first is None:return {'path':args['path'],'sha256':rev,'matches':0,'query':query}
            line_no,line,at=first
            line=line.rstrip('\r\n')
            # Return an exact source window. No decorative ellipsis in editable text.
            r={'path':args['path'],'sha256':rev,'matches':matches,'line':line_no,'start_column':at+1,'text':query,'partial':True}
            for radius in (240,120,60,20,0):
                lo=max(0,at-radius);hi=min(len(line),at+len(query)+radius)
                r.update(start_column=lo+1,text=line[lo:hi],partial=lo>0 or hi<len(line))
                if len(compact(r).encode())<=share:return r
            return r # exact match is never silently omitted; bounded query length
        r=self.e.invoke('read',args)
        if 'text' not in r or len(compact(r).encode())<=share:return r
        seq=r['text'].split('\n');start=r['start']
        r.update(text='',next_line=start,partial=True)
        out=[]
        for line in seq:
            out.append(line);r.update(text='\n'.join(out),next_line=start+len(out))
            if len(compact(r).encode())>share:
                out.pop();r.update(text='\n'.join(out),next_line=start+len(out))
                break
        if not out and seq:
            r.update(partial_line=True,next_line=start)
            lo,hi=0,len(seq[0])
            while lo<hi:
                mid=(lo+hi+1)//2;r['text']=seq[0][:mid]
                if len(compact(r).encode())<=share:lo=mid
                else:hi=mid-1
            r['text']=seq[0][:lo];r['next_column']=lo+1
        return r
    def dispatch(self,ops,budget,rows):
        result={'results':[],'stopped_at':None}
        plans={r['path']:r for r in rows}
        for i,op in enumerate(ops):
            name,args=op['tool'],dict(op['args'])
            share=max(450,(budget-len(compact(result).encode()))//(len(ops)-i)-55)
            try:
                if name=='edit':
                    path=self.safe_path(args['path']);plan=plans[self.e.label(path)]
                    saved_before=self.e.stats['edit_net_saved_bytes'];r=self.e.invoke(name,args);actual,_=self.e.data(path);actual_hash=digest(actual)
                    verified=actual_hash==plan['after'] and actual_hash!=plan['before']
                    r.update(sha256=actual_hash,bytes=len(actual),before_sha256=plan['before'],changed=actual_hash!=plan['before'],verified=verified,syntax=plan['check'],saved_vs_full_write_bytes=self.e.stats['edit_net_saved_bytes']-saved_before)
                    result['results'].append({'tool':name,'result':r})
                    if not verified:
                        result.update(stopped_at=i+1,reason='Edit post-write verification failed');break
                    continue
                if name=='read':r=self.read_adaptive(args,share)
                else:
                    if name=='context':
                        args['budget_bytes']=min(integer(args.get('budget_bytes',2000),600,6000),max(600,share))
                    r=self.e.invoke(name,args)
                    key={'tree':'paths','search':'hits','context':'files'}[name]
                    if isinstance(r.get(key),list):
                        while r[key] and len(compact(r).encode())>share:
                            r[key].pop()
                            if name=='tree':r.update(more=True,next_offset=args.get('offset',0)+len(r[key]))
                            else:r['limited']=True
                            if name=='context':r.pop('context_id',None)
                result['results'].append({'tool':name,'result':r})
            except (Fail,OSError,ValueError,TypeError) as ex:
                result.update(stopped_at=i,reason=str(ex)[:180]);break
        return result
    def undo(self,*,snapshot=None):
        if not snapshot and not self.last:fail('No edit backup in this session')
        backup,rows=snapshot or self.last;folder=self.backup_root/backup;plans=[]
        with self.e.lock():
            for row in rows:
                path=self.safe_path(row['path']);raw,_=self.e.data(path);rev=digest(raw);before=(folder/row['file']).read_bytes()
                if digest(before)!=row['before']:fail('Backup integrity check failed')
                if rev==row['before']:continue
                if rev!=row['after']:fail('File changed after Qpeo edit; undo refused: '+row['path'])
                plans.append((path,before,rev))
            for path,before,rev in plans:
                if digest(self.e.data(path)[0])!=rev:fail('Revision changed during undo')
                self.e.save(path,before,True)
            self.last=None
            if snapshot is None:self.stop()
            return {'undone':True,'files':len(plans),'backup':backup}

def webmcp_workspace(root,port):
    from http.server import BaseHTTPRequestHandler,HTTPServer
    import hmac
    root=root.expanduser().resolve();allowed=(BASE/'workspace').resolve()
    if not root.is_dir() or root==allowed or not root.is_relative_to(allowed) or any(x.startswith('.') or x in SKIP for x in root.relative_to(allowed).parts):fail('Choose an existing project folder inside ~/.qpeo-local/workspace, not the entire workspace')
    e=Engine(root,BASE,False);e.transport='webmcp-workspace'
    host=f'127.0.0.1:{port}';origin='http://'+host;token=secrets.token_urlsafe(32)
    session=WorkspaceSession(e,e.state/'webmcp-backups')
    html=WEBMCP_WORKSPACE_HTML.replace('__TOKEN__',json.dumps(token)).replace('__PROJECT__',json.dumps(root.name,ensure_ascii=True).replace('<','\\u003c'))
    class Handler(BaseHTTPRequestHandler):
        timeout=8
        def log_message(self,*args):pass
        def reply(self,status,body,ctype='application/json; charset=utf-8'):
            data=body.encode();self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':self.reply(404,'{"error":"Not found"}');return
            self.reply(200,html,'text/html; charset=utf-8')
        def do_POST(self):
            if self.headers.get('Host')!=host or self.headers.get('Origin')!=origin or not hmac.compare_digest(self.headers.get('X-Qpeo-Session','').encode(),token.encode()):self.reply(403,'{"error":"Local session required"}');return
            try:
                if self.headers.get('Content-Type','').split(';')[0]!='application/json':fail('JSON required')
                lengths=self.headers.get_all('Content-Length',[])
                if len(lengths)!=1 or self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,5}',lengths[0]):fail('Invalid request length')
                n=int(lengths[0]);
                if not 1<=n<=16000:fail('Request exceeds 16 KB')
                data=json.loads(self.rfile.read(n))
                if not isinstance(data,dict):fail('Expected object')
                if self.path=='/arm' and set(data)=={'write'}:r=session.arm(data['write'])
                elif self.path=='/stop' and not data:r=session.stop()
                elif self.path=='/undo' and not data:r=session.undo()
                elif self.path=='/tool':
                    started=time.monotonic();request_id=uuid.uuid4().hex[:8]
                    print(compact({'webmcp':'received','id':request_id,'write_grant':session.write}),flush=True)
                    try:r=session.run(data)
                    except (Fail,OSError,ValueError,TypeError,RecursionError):
                        print(compact({'webmcp':'rejected','id':request_id,'elapsed_ms':round((time.monotonic()-started)*1000)}),flush=True)
                        raise
                    print(compact({'webmcp':'response_ready','id':request_id,'call':r.get('call'),'result_bytes':len(compact(r).encode()),'elapsed_ms':round((time.monotonic()-started)*1000)}),flush=True)
                else:fail('Unknown route')
                self.reply(200,compact(r))
            except (Fail,OSError,ValueError,TypeError,RecursionError) as ex:self.reply(400,compact({'error':str(ex)[:180]}))
    http=HTTPServer(('127.0.0.1',port),Handler);print('Qpeo WebMCP Workspace READY: '+origin,flush=True);print('Project: '+root.name+' — read-only until explicitly enabled. Ctrl+C stops.',flush=True)
    try:http.serve_forever(poll_interval=.5)
    except KeyboardInterrupt:pass
    finally:session.stop();http.server_close()

# HTTP uses a single synchronous listener: no idle SSE connection, worker pool,
# polling task, cloud dependency or extra Python package.
HTTP_PROTOCOLS = {'2025-03-26','2025-06-18','2025-11-25'}
MODERN_PROTOCOL = '2026-07-28'
HTTP_INSTRUCTIONS = ('Use context/search then targeted read; edit known unique text; batch known changes and tests. '
                     'Do not repeat file contents or logs unnecessarily. Workspace-relative paths. '
                     'Shell, if enabled, uses the Termux UID, not a sandbox.')

def http_token(e):
    p=e.state/'http-token'
    try:
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd,'w') as f:
            f.write(secrets.token_urlsafe(32)+'\n')
    if p.is_symlink() or not p.is_file() or p.stat().st_nlink!=1:
        fail('Unsafe HTTP token file')
    os.chmod(p,0o600)
    with p.open('r',encoding='ascii') as f: token=f.read(100).strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token): fail('Invalid HTTP token file')
    return token

def http_server(e,port,token,write_enabled=False,compact_mode=False,trial=None):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import hmac
    import base64
    e.transport='streamable-http'
    if compact_mode and e.exec_enabled:fail('Compact HTTP never exposes shell')
    e.compact_http=compact_mode
    if not write_enabled:
        # Do not advertise or permit mutable tools, including nested batch calls.
        e.tools=[t for t in e.tools if t['annotations']['readOnlyHint']]
        e.tools.append(batch_tool([t['name'] for t in e.tools]))
        e.catalog={t['name']:t for t in e.tools}
        e.exec_enabled=False
    sessions={}
    # Mobile connectors may open a new session per check alongside the working one.
    # Keep bounded state scoped to this backend. Workspace switches still revoke all.
    session_limit=128 if getattr(trial,"compact_mobile",False) else 8
    def new_server():return RemoteTrialServer(trial) if trial is not None else Server(e)
    # Deliberately expire old/inactive legacy sessions; no state beyond a
    # handful of tiny JSON-RPC dispatchers. Modern calls are stateless.
    def cleanup():
        now=time.monotonic()
        for sid,(_,_,last) in list(sessions.items()):
            if now-last>8*3600: sessions.pop(sid,None)
    def rpc_error(ident,code,message,data=None):
        err={'code':code,'message':message}
        if data is not None: err['data']=data
        return {'jsonrpc':'2.0','id':ident,'error':err}
    def decode_name(value):
        if value and value.startswith('=?base64?') and value.endswith('?='):
            return base64.b64decode(value[9:-2],validate=True).decode('utf-8')
        return value
    class Handler(BaseHTTPRequestHandler):
        timeout=10
        def log_message(self,*args): pass  # no credentials, request text, or code in server logs
        def reply(self,status,result=None,session=None,headers=None):
            body=b'' if result is None else compact(result).encode('utf-8')
            self.send_response(status)
            if body: self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Connection','close')
            if session: self.send_header('Mcp-Session-Id',session)
            for k,v in (headers or {}).items(): self.send_header(k,v)
            self.end_headers()
            if body:
                try: self.wfile.write(body)
                except (OSError,ConnectionError): pass
            self.close_connection=True
        def gate(self):
            # No permissive CORS, no public host, no auth in URLs.
            actual=self.server.server_port
            hosts={f'127.0.0.1:{actual}',f'localhost:{actual}'}
            origins={'http://'+x for x in hosts}
            if trial is not None and trial.public_host:
                hosts.add(trial.public_host);origins.update({'https://'+trial.public_host,'https://claude.ai'})
            host=self.headers.get_all('Host',[])
            origin=self.headers.get_all('Origin',[])
            if len(host)!=1 or host[0] not in hosts or len(origin)>1 or (origin and origin[0] not in origins):
                self.reply(403,{'error':'Local origin required'}); return False
            if self.path!='/mcp':
                self.reply(404,{'error':'Use /mcp'}); return False
            auth=self.headers.get_all('Authorization',[])
            if len(auth)!=1 or not hmac.compare_digest(auth[0].encode('utf-8'),('Bearer '+token).encode()):
                self.reply(401,{'error':'Bearer token required'},headers={'WWW-Authenticate':'Bearer realm="Qpeo Local"'})
                return False
            return True
        def do_GET(self):
            if self.gate(): self.reply(405,headers={'Allow':'POST, DELETE'})
        def do_OPTIONS(self):
            if self.gate(): self.reply(405,headers={'Allow':'POST, DELETE'})
        def do_DELETE(self):
            if not self.gate(): return
            cleanup(); sid=self.headers.get('Mcp-Session-Id')
            if not sid: self.reply(400,{'error':'Session required'}); return
            if sid not in sessions: self.reply(404,{'error':'Session not found'}); return
            del sessions[sid]; self.reply(200)
        def do_POST(self):
            if not self.gate(): return
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':
                self.reply(415,{'error':'JSON required'}); return
            # Content-Length only; reject ambiguous/chunked bodies rather than
            # buffering unbounded uploads.
            lengths=self.headers.get_all('Content-Length',[])
            if len(lengths)!=1 or self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,8}',lengths[0]):
                self.reply(400,{'error':'Valid Content-Length required'}); return
            n=int(lengths[0])
            if not 1<=n<=(16000 if trial is not None and not isinstance(trial,RemoteProject) else MAX_REQUEST):
                self.reply(413,{'error':'Packet exceeds 16 KB' if trial is not None and not isinstance(trial,RemoteProject) else 'Packet exceeds 256 KiB'}); return
            accept=self.headers.get('Accept','*/*')
            if not any(v.split(';')[0].strip().lower() in {'application/json','application/*','*/*'} for v in accept.split(',')):
                self.reply(406,{'error':'Accept application/json'}); return
            try:
                raw=self.rfile.read(n)
                if len(raw)!=n: raise ValueError('Incomplete body')
                def reject_constant(_): raise ValueError('Non-JSON number')
                m=json.loads(raw.decode('utf-8'),parse_constant=reject_constant)
            except (ValueError,UnicodeError,RecursionError,OSError):
                self.reply(400,rpc_error(None,-32700,'Parse error')); return
            if not isinstance(m,dict) or m.get('jsonrpc')!='2.0' or not isinstance(m.get('method'),str):
                self.reply(400,rpc_error(None,-32600,'Invalid request')); return
            ident=m.get('id'); method=m['method']; p=m.get('params',{})
            if ('id' in m and (type(ident) not in (int,str) or isinstance(ident,str) and len(ident)>1024)) or not isinstance(p,dict):
                self.reply(400,rpc_error(None,-32600,'Invalid request')); return
            version=self.headers.get('MCP-Protocol-Version'); meta=p.get('_meta',{})
            modern_version=meta.get('io.modelcontextprotocol/protocolVersion') if isinstance(meta,dict) else None
            # New MCP revision specifies per-request metadata, no sessions.
            if modern_version is not None or (version and version>='2026-07-28'):
                if 'id' not in m:
                    self.reply(400,rpc_error(None,-32600,'Request required')); return
                if not isinstance(modern_version,str) or version!=modern_version or self.headers.get('Mcp-Method')!=method:
                    self.reply(400,rpc_error(ident,-32020,'HeaderMismatch')); return
                if modern_version!=MODERN_PROTOCOL:
                    self.reply(400,rpc_error(ident,-32022,'Unsupported protocol version',{'supported':[MODERN_PROTOCOL]+sorted(HTTP_PROTOCOLS),'requested':modern_version})); return
                if not isinstance(meta.get('io.modelcontextprotocol/clientCapabilities'),dict):
                    self.reply(400,rpc_error(ident,-32602,'Client capabilities required')); return
                if method in {'tools/call','resources/read','prompts/get'}:
                    try: name=decode_name(self.headers.get('Mcp-Name'))
                    except (ValueError,UnicodeError): name=None
                    key='uri' if method=='resources/read' else 'name'
                    if not isinstance(name,str) or name!=p.get(key):
                        self.reply(400,rpc_error(ident,-32020,'HeaderMismatch')); return
                if method=='server/discover':
                    r={'jsonrpc':'2.0','id':ident,'result':{'supportedVersions':[MODERN_PROTOCOL]+sorted(HTTP_PROTOCOLS),'capabilities':{'tools':{}},'instructions':(getattr(trial,'instructions','Disposable Qpeo fixture; read then exact edit with SHA-256. No private files.') if trial is not None else VISUAL_GUIDANCE)}}
                elif method=='initialize':
                    r=rpc_error(ident,-32601,'Method not found')
                else:
                    server=new_server(); server.initialized=True
                    r=server.message(m)
                if 'result' in r:
                    r['result']['resultType']='complete'
                    r['result']['_meta']={'io.modelcontextprotocol/serverInfo':{'name':getattr(trial,'server_name','Qpeo Remote Trial') if trial is not None else 'Qpeo Universal','version':VERSION}}
                self.reply(404 if r.get('error',{}).get('code')==-32601 else 200,r); return
            # Legacy handshake-based Streamable HTTP (2025 protocol family).
            cleanup(); sid=self.headers.get('Mcp-Session-Id')
            if version is not None and version not in HTTP_PROTOCOLS:
                self.reply(400,rpc_error(ident,-32602,'Unsupported protocol version')); return
            if method=='initialize':
                if sid is not None or 'id' not in m:
                    self.reply(400,rpc_error(ident,-32600,'New initialization requires no session')); return
                requested=p.get('protocolVersion')
                if not isinstance(requested,str):
                    self.reply(400,rpc_error(ident,-32602,'Protocol version required')); return
                negotiated=requested if requested in HTTP_PROTOCOLS else '2025-11-25'
                m={**m,'params':{**p,'protocolVersion':negotiated}}
                server=new_server(); r=server.message(m)
                if 'result' not in r: self.reply(400,r); return
                if len(sessions)>=session_limit:
                    oldest=min(sessions,key=lambda k:sessions[k][2]); del sessions[oldest]
                sid=secrets.token_urlsafe(24); sessions[sid]=(server,negotiated,time.monotonic())
                self.reply(200,r,session=sid); return
            if not sid:
                self.reply(400,rpc_error(ident,-32000,'Initialize first; session required')); return
            if sid not in sessions:
                self.reply(404,rpc_error(ident,-32001,'Session not found; reinitialize')); return
            server,negotiated,_=sessions[sid]
            if version and version!=negotiated:
                self.reply(400,rpc_error(ident,-32602,'Protocol version mismatch')); return
            sessions[sid]=(server,negotiated,time.monotonic())
            r=server.message(m)
            self.reply(202 if r is None else 200,r)
    return HTTPServer(('127.0.0.1',port),Handler)

class RemoteTrial:
    """A disposable, bearer-protected MCP fixture. Never uses the user's workspace."""
    def __init__(self,root,base):
        self.e=Engine(root,base,False);self.e.transport='remote-trial'
        self.source=root/'game_rules.py';self.tests=root/'test_game_rules.py'
        self.source.write_text(TRIAL_BUGGY,encoding='utf-8');self.tests.write_text(TRIAL_TESTS,encoding='utf-8')
        self.session=WorkspaceSession(self.e,self.e.state/'remote-trial-backups')
        self.session.arm(True);self.deadline=time.monotonic()+900;self.session.armed_until=self.deadline
        self.public_host=None;self.challenge=secrets.token_hex(6);self.read_ok=False;self.finished=False;self.final=None;self.finished_at=None
    def run(self,packet):
        if time.monotonic()>=self.deadline:fail('Trial expired; restart locally')
        if not isinstance(packet,dict) or set(packet)-{'ops','budget_bytes'}:fail('Invalid trial packet')
        ops=packet.get('ops')
        if not isinstance(ops,list) or not 1<=len(ops)<=4:fail('Expected 1..4 operations')
        edit=False
        for op in ops:
            if not isinstance(op,dict) or set(op)!={'tool','args'} or op.get('tool') not in ('tree','context','search','read','edit') or not isinstance(op['args'],dict):fail('Only scoped fixture operations are allowed')
            name,args=op['tool'],op['args']
            if args.get('path','.') not in ('.','game_rules.py','test_game_rules.py'):fail('Fixture paths only')
            if name=='edit':
                if self.finished or edit or not self.read_ok or len(ops)!=1:fail('Read first; one approved edit in a separate call, no replay')
                if args.get('path')!='game_rules.py' or args.get('sha256')!=digest(TRIAL_BUGGY.encode()):fail('Use the original source SHA-256 from read')
                if set(args)!={'path','sha256','changes'}:fail('Expected exact delta edit')
                changes=args['changes']
                if not isinstance(changes,list) or len(changes)!=1 or not isinstance(changes[0],dict) or set(changes[0])!={'old','new'}:fail('One exact delta only')
                old,new=changes[0]['old'],changes[0]['new']
                if not isinstance(old,str) or not isinstance(new,str) or not old or TRIAL_BUGGY.count(old)!=1 or TRIAL_BUGGY.replace(old,new,1)!=TRIAL_FIXED:fail('Only the intended scoring repair is permitted')
                edit=True
        if self.source.is_symlink() or self.tests.is_symlink() or self.tests.read_bytes()!=TRIAL_TESTS.encode():fail('Fixture integrity check failed')
        expected=TRIAL_FIXED if self.finished else TRIAL_BUGGY
        if self.source.read_bytes()!=expected.encode():fail('Fixture changed outside the trial')
        if self.finished:
            if all(op['tool']=='read' for op in ops) and self.final:return self.final
            fail('Trial already completed; no further operations')
        result=self.session.run(packet)
        if not edit:
            for row in result.get('results',[]):
                r=row.get('result',{})
                if row['tool']=='read' and r.get('path')=='game_rules.py' and r.get('text') and r.get('sha256')==digest(TRIAL_BUGGY.encode()):self.read_ok=True
            result['challenge']=self.challenge
            return result
        row=next((x['result'] for x in result.get('results',[]) if x['tool']=='edit'),{})
        exact=bool(row.get('verified') and self.source.read_bytes()==TRIAL_FIXED.encode() and self.tests.read_bytes()==TRIAL_TESTS.encode())
        passed=False
        # Only the exact known safe fixture is ever executed.
        if exact:
            try:passed=subprocess.run([sys.executable,'-I','-B','-m','unittest','discover','-s',str(self.e.root),'-q'],cwd=self.e.root,capture_output=True,timeout=10).returncode==0
            except (OSError,subprocess.TimeoutExpired):pass
        self.finished=True;self.finished_at=time.monotonic();self.session.stop()
        proof={'remote_trial':'PASS' if passed else 'FAIL','challenge':self.challenge,'actual_file_edit':exact,'unit_tests':'3/3' if passed else 'not passed','tool_calls':self.session.calls,'receipt':result.get('receipt'),'backup':result.get('backup'),'verified':bool(row.get('verified')),'syntax':row.get('syntax'),'saved_vs_full_write_bytes':row.get('saved_vs_full_write_bytes'),'model_tokens':None}
        self.final=proof;print(compact(proof),flush=True)
        return proof

class RemoteTrialServer(Server):
    def __init__(self,trial):
        super().__init__(trial.e);self.trial=trial
    def message(self,m):
        if 'id' in m and m.get('method')=='tools/call' and getattr(self.trial,'compact_mobile',False) and hasattr(self.trial,'runtime_bridge'):
            import qpeo_mobile as mobile
            try:return mobile.guard(self.trial,m.get('params'),lambda:self._message(m))
            except (TypeError,ValueError,RecursionError):return {'jsonrpc':'2.0','id':m.get('id'),'result':mobile.text({'error':'Invalid request'},True)}
        return self._message(m)
    def _message(self,m):
        meth=m.get('method');ident=m.get('id');params=m.get('params',{})
        if meth=='initialize':
            r=super().message(m)
            if 'result' in r:
                r['result']['serverInfo']['name']=getattr(self.trial,'server_name','Qpeo Remote Trial')
                r['result']['instructions']=getattr(self.trial,'instructions','Disposable fixture on the phone. Read game_rules.py first, then repair its scoring bug with an exact delta and returned SHA-256. No private project access.')
            return r
        if 'id' not in m:return None
        def respond(r):return {'jsonrpc':'2.0','id':ident,'result':r}
        def error(code,msg):return {'jsonrpc':'2.0','id':ident,'error':{'code':code,'message':msg}}
        if meth=='ping':return respond({})
        if not self.initialized:return error(-32002,'Initialize first')
        if meth=='tools/list':
            names=['tree','context','search','read']+(['edit']+(['write'] if getattr(self.trial,'allow_create',False) else []) if getattr(self.trial,'write_enabled',True) else [])
            props={}
            for name in names:
                props.update(self.e.catalog[name]['inputSchema']['properties'])
            if getattr(self.trial,'preview_capable',False):names.append('preview')
            if getattr(self.trial,'runtime_capable',False) or hasattr(self.trial,'runtime_bridge'):
                names.extend(['runtime_status','runtime_run','runtime_poll','runtime_preview','runtime_cancel'])
                props.update(script=st('Python or JavaScript on-device; Bash only in explicitly selected cloud mode'),seconds=num(10,900,120),job=st('Runtime job ID'),engine={'type':'string','enum':['python','javascript','native']},packages={'type':'array','maxItems':12,'items':{'type':'string'}},frame_path=st('Local output path, e.g. renders/frame.png'))
            if getattr(self.trial,'compact_mobile',False) or getattr(getattr(self.trial,'runtime_bridge',None),'artifact_capable',False):
                names.extend(['runtime_capabilities','runtime_packages','runtime_artifacts'])
                props.update(outputs={'type':'array','maxItems':8,'items':{'type':'string'}},assets={'type':'array','maxItems':128,'items':{'type':'string'}})
                props.setdefault('offset',num(0,5000,0))
            if getattr(self.trial,'compact_mobile',False) or getattr(getattr(self.trial,'runtime_bridge',None),'viewport_capable',False):
                names.extend(['viewport_status','viewport_assets','viewport_open','viewport_observe','viewport_watch','viewport_input','viewport_close'])
                if getattr(self.trial,'compact_mobile',False) or getattr(self.trial.runtime_bridge,'artifact_capable',False):names.extend(['viewport_export','viewport_export_poll'])
                props.update(entry=st('Staged HTML entry'),assets={'type':'array','maxItems':128,'items':{'type':'string'}},width=num(320,900,720),height=num(320,900,480),action={'type':'string','enum':['tap','swipe','key']},x={'type':'number'},y={'type':'number'},end_x={'type':'number'},end_y={'type':'number'},key=st('Viewport input key'),hold_ms=num(20,1000,100),count=num(2,4,3),interval_ms=num(250,1500,500))
                props['engine']={'type':'string','enum':['python','javascript','webview','native']}
            if getattr(self.trial,'allow_create',False):props['column']=num(1,MAX_FILE+1,1)
            desc=getattr(self.trial,'tool_description','Disposable local fixture only. Use read {path,query?} for exact source and SHA-256, then edit {path,sha256,changes:[{old,new}]}. Up to 4 independent read operations per batch. No shell, private files, or arbitrary repair. Report remote_trial, challenge, actual_file_edit and unit_tests.')
            if getattr(self.trial,'preview_capable',False):desc+=' Visual check: call preview {} alone to retrieve the latest locally shared real image; inspect its revision and origin. If absent or stale, ask the user to open Preview and share a frame. Never claim a visual test without an image.'
            if 'runtime_run' in names:desc+=' Execution runtime (owner opt-in, local by default): runtime_status {}; runtime_run {script,engine?,packages?,frame_path?,seconds?} executes Python or JavaScript on the phone (10–300 seconds, compatible Pyodide packages for Python; native shell only with explicit separate companion trust). Python writes real images under /work/renders; JavaScript uses writeFrame(path,bytes). runtime_preview {path:"renders/frame.png"} and runtime_poll {job} deliver actual image blocks; runtime_cancel {job}. Cloud mode only if the owner explicitly selects it: runtime_run {script,seconds?} uses Bash (60–900 seconds). Local companion mode, only if the owner separately enables it: runtime_run {engine:"native",script,seconds?,assets?,outputs?} uses Bash in a dedicated Linux environment on the phone; check runtime_capabilities first. No automatic fallback. Each runtime operation must be alone. Edit persistent source via Qpeo; runtime-only changes do not save to Android unless staged through the artifact exchange and approved locally.' 
            if 'runtime_capabilities' in names:desc+=' Universal local capabilities: runtime_capabilities {} reports adapter capabilities and task routing with availability. Choose the engine before writing its script; use source-only tools for ordinary edits and open viewports only when observing actual visual results. runtime_packages {query?,offset?,engine?} lists actual pinned Pyodide packages (engine python) or installed dpkg packages (engine native, with consent), runtime_artifacts {} lists staged outputs. runtime_run accepts assets (local paths from viewport_assets incl staged artifacts) and outputs (up to eight unique relative output names). Python writes outputs to $QPEO_OUTPUT_DIR/name; JS await writeArtifact(name,data), readBytes(path) for inputs. Completed outputs appear as artifacts/name, available to other local adapters before save. User saves/discards generated artifacts in Qpeo, create-only, no remote save. Raw artifact bytes never appear in tool replies.'
            if 'viewport_export' in names:desc+=' For viewport exports use import {stageArtifact} from "./_qpeo/artifact.mjs"; await stageArtifact(name,Blob|ArrayBuffer|Uint8Array|string), then viewport_export {outputs:[name]} and viewport_export_poll {job}. Only requested bytes copied to local vault. Requires writable project.'
            if 'viewport_open' in names:desc+=' On-demand interactive visual development: for tasks requiring a visual check, viewport_assets {} lists eligible local binary assets; viewport_open {entry?,assets?,width?,height?,engine?:"webview"} starts a persistent local GPU-composited project-only WebView. viewport_observe {} returns the latest actual frame plus document state, interactive element coordinates, canvas info, optional window.qpeoVisualState project telemetry, console and frame age. viewport_input {action:"tap",x,y} or {action:"swipe",x,y,end_x,end_y} or {action:"key",key,hold_ms?} tests the running app; observe again to verify. Reopen current source after edits; viewport_close when finished. Bundled offline Three.js r178: root HTML import map "three":"./_qpeo/three/build/three.module.js", "three/addons/":"./_qpeo/three/examples/jsm/". Import {inspectScene} from "./_qpeo/scene-state.mjs" and optionally set window.qpeoVisualState=inspectScene(scene,camera,renderer,{game metrics}) periodically, for structured meshes, bones and performance alongside frames. Adjust relative path for nested HTML. Do not open for nonvisual tasks. Each viewport call alone. Native Python/Pillow renders under QPEO_RENDER_DIR can be inspected using runtime_preview when supported. Native viewport: when runtime_capabilities reports native display, viewport_open {engine:"native",script,assets?,width?,height?,seconds?} launches a project in a dedicated virtual X11 display of the local companion. viewport_watch {count?,interval_ms?} observes 2–4 sequential image/state samples; not a continuous video stream to the provider. Native viewport reports measured GL renderer, bridge and fallback status; display availability alone does not prove support for a particular package. Visual observations provide actual ordered image blocks with sequence, capture age and optional structured application state; use repeated viewport_watch and input to validate changes.'
            if getattr(self.trial,'compact_mobile',False):
                # Schema keeps the same callable operations, without repeating the
                # full runtime manual in every model's tool context.
                desc=('Start tree {} for files+assets. Batch tree/search/viewport_assets/runtime_artifacts/runtime_status/runtime_capabilities. '
                      'Source ops then runtime_run last; others solo. Native 0 or 10-86400s, WASM/JS 10-300. '
                      'Pass assets by path. runtime_poll job waits up to 15s. Stop on repeated failure. No chat logs/code.')
                names.extend(['playbook','blender_preview','env_snapshot'])
                props.update(refresh={'type':'boolean'},depends_on=st(),workload={'type':'string','enum':['auto','heavy','light']},frame_total={'type':'integer'})
                props['frame']={'type':'integer'};props['angles']={'type':'boolean'}
                if 'edit' in names:names.append('undo')
                props.update(playbook=st(),backup=st(),checks={'type':'array','items':st()},wait_ms={'type':'integer'},offset={'type':'integer'})
                props['image']={'type':'boolean','default':True}
                props['if_frame']=st()
                props['output_chars']=num(256,12000,1600)
                props['script_path']=st()
                def slim(node):
                    if isinstance(node,dict):return {k:slim(v) for k,v in node.items() if k not in ('description','default','minimum','maximum','maxItems','minItems') and not (k=='required' and not v)}
                    if isinstance(node,list):return [slim(v) for v in node]
                    return node
                props=slim(props)
                props["seconds"]={"type":"integer","minimum":0,"maximum":86400,"default":120}
            return respond({'tools':[tool('qpeo',desc,schema({'ops':{'type':'array','minItems':1,'maxItems':4,'items':schema({'tool':{'type':'string','enum':names},'args':schema(props)},['tool','args'])},'budget_bytes':num(1200,6000,2400)},['ops']),not any(n in names for n in ('edit','runtime_run')))]})
        if meth=='tools/call':
            try:
                if params.get('name')!='qpeo':fail('Only qpeo is exposed')
                packet=params.get('arguments',{})
                mobile_mode=getattr(self.trial,'compact_mobile',False) and hasattr(self.trial,'runtime_bridge')
                if mobile_mode:
                    import qpeo_mobile as mobile
                    if self.trial.session.armed_until<=time.monotonic():fail('Access expired or stopped')
                    if not isinstance(packet,dict) or set(packet)-{'ops','budget_bytes'}:fail('Invalid packet')
                    ops=packet.get('ops')
                    if not isinstance(ops,list) or not 1<=len(ops)<=4 or any(not isinstance(o,dict) or set(o)!={'tool','args'} or not isinstance(o['args'],dict) or not isinstance(o['tool'],str) for o in ops):fail('Invalid operations')
                    name,args=ops[-1]['tool'],ops[-1]['args']
                    discovery=mobile.discover(self.trial,packet)
                    if discovery is not None:return respond(discovery)
                    if name=="env_snapshot" and len(ops)==1:
                        bridge=self.trial.runtime_bridge
                        if not bridge.local.native_enabled:return respond(self.trial.owner_action("native_runtime"))
                        out=bridge.operation(name,args)
                        self.trial.refresh()
                        return respond(out)
                    if name=='playbook' and len(ops)==1:return respond(mobile.book(self.trial,args))
                    if name=='blender_preview' and len(ops)==1:
                        result=mobile.blender_preview(self.trial,args)
                        if self.trial.session.armed_until>time.monotonic():self.trial.refresh()
                        return respond(result)
                    if name=='runtime_run':
                        if any(o['tool'] not in ('edit','write','tree','read','search','context') for o in ops[:-1]):fail('Only source ops may precede runtime_run')
                        r=mobile.run(self.trial,args,dict(packet,ops=ops[:-1]) if len(ops)>1 else None)
                        if self.trial.session.armed_until>time.monotonic():self.trial.refresh()
                        return respond(r)
                if hasattr(self.trial,'runtime_bridge') and isinstance(packet,dict) and isinstance(packet.get('ops'),list) and any(isinstance(op,dict) and str(op.get('tool','')).startswith(('runtime_','viewport_')) for op in packet['ops']):
                    if set(packet)-{'ops','budget_bytes'} or len(packet['ops'])!=1:fail('Runtime operation must be alone')
                    op=packet['ops'][0]
                    if not isinstance(op,dict) or set(op)!={'tool','args'}:fail('Invalid runtime operation')
                    if self.trial.session.armed_until<=time.monotonic():fail('Access expired or stopped')
                    if getattr(self.trial,'compact_mobile',False):
                        required=self.trial.runtime_bridge.owner_requirement(op['tool'],op['args'])
                        if required:
                            self.trial.refresh()
                            return respond(self.trial.owner_action(required))
                    args=op['args']
                    if mobile_mode and op['tool']=='runtime_poll' and isinstance(args,dict):
                        args={"wait_ms":8000,**args}
                    result=self.trial.runtime_bridge.operation(op['tool'],args)
                    self.trial.refresh()
                    return respond(result)
                if getattr(self.trial,'preview_capable',False) and isinstance(packet,dict) and any(isinstance(op,dict) and op.get('tool')=='preview' for op in (packet.get('ops') or [])):
                    if set(packet)-{'ops','budget_bytes'} or packet.get('ops')!=[{'tool':'preview','args':{}}]:fail('Preview must be a single operation with empty args')
                    return respond(self.trial.preview_content())
                r=self.trial.run(packet);bad=bool(r.get('error') or r.get('reason') or r.get('remote_trial')=='FAIL')
                if mobile_mode:r=mobile.source(r)
                return respond({'content':[{'type':'text','text':compact(r)}],'isError':bad})
            except (Fail,OSError,ValueError,TypeError,RecursionError) as ex:return respond({'content':[{'type':'text','text':str(ex)[:180]}],'isError':True})
            except Exception as ex:
                # Keep a local adapter fault inside the MCP response. Never replay a write.
                return respond({'content':[{'type':'text','text':'Qpeo local tool error ('+type(ex).__name__+'). MCP connected. Check job status before retrying.'}],'isError':True})
        return error(-32601,'Method not found')

def tunnel_binary(local_only):
    binary=None
    if not local_only:
        android_binary=os.environ.get('QPEO_ANDROID_TUNNEL_BINARY')
        binary=android_binary if android_binary else shutil.which('cloudflared')
        if android_binary and (not Path(binary).is_absolute() or Path(binary).name!='libcloudflared.so' or not os.access(binary,os.X_OK)):
            fail('Qpeo Android tunnel binary is missing or not executable')
        if not binary:fail('cloudflared not installed; use the official Termux package, then rerun')
        version=subprocess.run([binary,'--version'],capture_output=True,text=True,timeout=5,check=True)
        version=version.stdout+' '+version.stderr
        m=re.search(r'cloudflared version (\d+)\.(\d+)\.(\d+)',version)
        if not m or tuple(map(int,m.groups()))<(2026,10,2):fail('cloudflared 2026.10.2 or newer required for certificate security')
    return binary

def serve_remote_session(trial,base,port,binary,local_only,stop_event=None,on_ready=None):
    import threading
    token=secrets.token_urlsafe(32)
    http=http_server(trial.e,port,token,True,False,trial=trial);http.timeout=.5
    child=None;main_thread=threading.current_thread() is threading.main_thread();old_signal=signal.getsignal(signal.SIGTERM) if main_thread else None
    def terminate(*_):raise KeyboardInterrupt
    if main_thread:signal.signal(signal.SIGTERM,terminate)
    try:
        if local_only:
            endpoint=f'http://127.0.0.1:{http.server_port}/mcp'
        else:
            print('Starting temporary authenticated tunnel…',flush=True)
            config=base/'cloudflared.yml';config.write_text('{}\n')
            with (base/'tunnel.log').open('wb') as log:
                env={k:v for k,v in os.environ.items() if not k.upper().startswith(('TUNNEL_','CLOUDFLARED_','QUICK_TUNNEL_'))}
                env['HOME']=str(base)
                child=subprocess.Popen([binary,'tunnel','--config',str(config),'--no-autoupdate','--url',f'http://127.0.0.1:{http.server_port}'],stdout=log,stderr=subprocess.STDOUT,env=env)
                deadline=time.monotonic()+60
                while time.monotonic()<deadline:
                    if stop_event is not None and stop_event.is_set():return
                    if child.poll() is not None:fail('cloudflared exited before creating URL; check package/network')
                    with (base/'tunnel.log').open('rb') as f:raw=f.read(131072).decode('utf-8','replace')
                    match=re.search(r'https://([a-z0-9-]+\.trycloudflare\.com)(?![a-z0-9.\-])',raw)
                    if match:
                        trial.public_host=match[1];break
                    time.sleep(.25)
                else:fail('Tunnel URL not ready within 60 seconds')
            endpoint='https://'+trial.public_host+'/mcp'
        if on_ready is not None:on_ready(endpoint,token)
        else:
            print(getattr(trial,'server_name','Qpeo Remote Trial')+' READY',flush=True)
            print('Connector URL: '+endpoint,flush=True)
            print('Local access key (private): '+token,flush=True)
            print('Auth: API key, Authorization: Bearer. Never paste the key into an AI conversation or screenshot.',flush=True)
            print(getattr(trial,'startup_note','Disposable fixture only; expires within 15 minutes. Ctrl+C stops both runtime and tunnel.'),flush=True)
        while time.monotonic()<trial.deadline and (stop_event is None or not stop_event.is_set()):
            if child is not None and child.poll() is not None:fail('Tunnel disconnected')
            if getattr(trial,'finished_at',None) and time.monotonic()-trial.finished_at>60:break
            http.handle_request()
    except KeyboardInterrupt:pass
    finally:
        trial.session.stop();http.server_close()
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        if main_thread:signal.signal(signal.SIGTERM,old_signal)
        print('Tunnel and remote access stopped.',flush=True)

def remote_trial(port,local_only=False):
    binary=tunnel_binary(local_only)
    with tempfile.TemporaryDirectory(prefix='qpeo-remote-trial-') as tmp:
        base=Path(tmp);root=base/'fixture';root.mkdir();trial=RemoteTrial(root,base/'state')
        serve_remote_session(trial,base,port,binary,local_only)
    print('Remote trial stopped; temporary fixture removed.',flush=True)


REMOTE_EXTS={'.js','.mjs','.cjs','.jsx','.ts','.tsx','.html','.css','.py','.md','.txt','.json','.gltf','.svg','.glsl','.vert','.frag','.gd','.tscn','.tres','.godot','.gdshader'}
def remote_project_root(root,require_exists=True):
    """Scope a user-selected ordinary directory without making a repository."""
    root=root.expanduser().resolve();home=Path.home().resolve();base=BASE.resolve();legacy=(BASE/'workspace').resolve()
    if os.environ.get('QPEO_ANDROID_HOME'):
        projects=(Path(os.environ['QPEO_ANDROID_HOME'])/'Projects').resolve()
        if root==projects or not root.is_relative_to(projects):fail('Pilih folder di Projects Qpeo')
    if (require_exists and not root.is_dir()) or root==home or root in home.parents:fail('Choose an existing project folder, not HOME or a broad parent')
    # Runtime state, credentials and broad/system roots are never workspaces.
    if root.is_relative_to(base) and not (root.is_relative_to(legacy) and root!=legacy):
        fail('Choose a project folder outside Qpeo runtime state')
    restricted=[Path(x) for x in ('/proc','/sys','/dev','/etc','/usr','/bin','/sbin','/lib','/lib64','/system','/vendor','/apex')]
    if os.environ.get('PREFIX'):restricted.append(Path(os.environ['PREFIX']).resolve())
    if any(root.is_relative_to(path) for path in restricted):fail('System/runtime directory blocked')
    if root in (Path('/storage'),Path('/storage/emulated'),Path('/storage/emulated/0'),Path('/sdcard'),Path('/mnt'),Path('/mnt/sdcard')) or root.parent==Path('/storage'):
        fail('Choose a specific project folder, not a storage root')
    # Legacy workspace is allowed for compatibility; its descendants still need ordinary names.
    parts=root.relative_to(legacy).parts if root.is_relative_to(legacy) else root.parts[1:]
    if any(x.startswith('.') or x in SKIP or blocked(x) or not x.isprintable() for x in parts):fail('Hidden, private or generated directory blocked')
    return root
def remote_project_path(engine,rel,create=False):
    rel=string(rel,240);p=Path(rel)
    if any(not c.isprintable() for c in rel):fail('Control characters in path blocked')
    if p.is_absolute() or '..' in p.parts or not p.parts or any(x.startswith('.') or x in SKIP or blocked(x) or re.search(r'(?i)(credential|secret|password|token|private[_-]?key)',x) for x in p.parts):fail('Hidden, private or dependency path blocked')
    if p.suffix.lower() not in REMOTE_EXTS:fail('Only explicitly selected small source/text files are supported')
    target=engine.path(str(p),missing=create)
    if create:
        if target.exists():fail('New-file target already exists; use a selected file and exact edit')
        return target
    stt=target.lstat()
    if not stat.S_ISREG(stt.st_mode) or stt.st_nlink!=1 or stt.st_size>MAX_FILE:fail('Share only small regular text files, no links')
    return target
def remote_secret_guard(text):
    # A coarse safety check, not a secret scanner or a confidentiality guarantee.
    if re.search(r'(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b|(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*["\'][^"\'\n]{8,}["\']',text):
        fail('Possible embedded credential; remove it or choose a different file')
class RemoteProject:
    server_name='Qpeo Remote Project'
    instructions='Only explicitly selected source snapshots on the phone. Paths are relative; use tree, context focus, and targeted read. If edit is available, it changes a temporary staging copy only; user must review and apply locally after tunnel stops. Never ask for secrets or shell.'
    tool_description='Scoped selected-file snapshot. Batch up to 4 ops. Start with context {query,mode:"focus"} or read {path,query?}; reuse if_sha256 for identical previously seen ranges. Edit {path,sha256,changes:[{old,new}]} requires a prior read or verified edit in this session. Edit receipts verify staging only, not original files. Use write {path,text} only for new source files in the chosen folder; batch new writes separately. No shell, deletion, overwrite or access outside the project. Tree supports offset/next_offset; use read start/column from next_line/next_column for long lines.'
    startup_note='Selected folder snapshot; no fixed call count; 60-minute idle expiry. Ctrl+C closes tunnel, then review/apply staged edits locally.'
    allow_create=True
    idle_seconds=3600
    def __init__(self,original,share,base,write_enabled,scope_mib=64):
        self.original=original;self.write_enabled=write_enabled;self.public_host=None;self.known={};self.baseline={}
        self.instructions=type(self).instructions+' Selected folder: '+original.root.name+'. Do not assume a new chat changes this folder.'
        self.scope_bytes=scope_mib*MAX_FILE
        if len(share)>10000:fail('Too many paths for one snapshot; use a narrower folder or --share')
        if not share and not write_enabled:fail('No eligible source files for read-only session')
        stage=base/'stage';stage.mkdir();total=0
        for rel in share:
            p=remote_project_path(original,rel);label=original.label(p)
            if label in self.baseline:fail('Duplicate selected file')
            raw,txt=original.data(p);remote_secret_guard(txt);total+=len(raw)
            if total>self.scope_bytes or shutil.disk_usage(base).free<256*MAX_FILE:fail('Snapshot storage budget reached; choose a subset or raise --scope-mib if disk allows')
            self.baseline[label]=digest(raw);dest=stage/label;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
        self.e=Engine(stage,base/'state',False);self.e.transport='webmcp-workspace'
        self.session=WorkspaceSession(self.e,self.e.state/'staging-backups')
        self.session.arm(write_enabled);self.session.max_calls=None;self.refresh()
        self.stage_bytes=total
        self.preview_revision=0;self.preview_frame=None;self.preview_capable=False
    def preview_content(self):
        if self.session.armed_until<=time.monotonic():fail('Access expired or stopped')
        frame=self.preview_frame
        if getattr(self,'compact_mobile',False):
            import qpeo_mobile as mobile
            result=mobile.auto_preview(self,frame)
            if result is not None:
                if self.session.armed_until<=time.monotonic():fail('Access expired or stopped')
                self.refresh()
                return result
        if not frame:
            return {'content':[{'type':'text','text':'No frame shared. Ask the user to open Preview in Qpeo, render and tap Share frame. No visual test performed.'}],'isError':True}
        info={k:v for k,v in frame.items() if k!='data'}
        info.update(current_revision=self.preview_revision,stale=frame['revision']!=self.preview_revision,workspace=getattr(self,'workspace_id',''))
        self.session.calls+=1;self.refresh()
        return {'content':[{'type':'text','text':compact(info)},{'type':'image','mimeType':'image/jpeg','data':frame['data']}],'isError':False}
    def refresh(self):
        self.deadline=time.monotonic()+self.idle_seconds;self.session.armed_until=self.deadline
    def create_files(self,ops):
        if not self.write_enabled:fail('Read-only session')
        prepared=[];seen=set()
        for op in ops:
            if not isinstance(op,dict) or set(op)!={'tool','args'} or op.get('tool')!='write' or not isinstance(op['args'],dict) or set(op['args'])!={'path','text'}:fail('Batch new writes separately; expected path and text')
            a=op['args'];target=remote_project_path(self.original,a['path'],create=True);label=self.original.label(target)
            if label in seen or label in self.baseline:fail('Duplicate or existing file')
            seen.add(label);dest=remote_project_path(self.e,label,create=True);txt=string(a['text'],MAX_FILE,True);remote_secret_guard(txt);raw=txt.encode()
            check=self.e.check_text(dest,txt)
            if check['status']=='failed':fail('Syntax check failed: '+check.get('reason','')[:100])
            prepared.append((label,dest,raw,check))
        if self.stage_bytes+sum(len(x[2]) for x in prepared)>self.scope_bytes or shutil.disk_usage(self.e.root).free<256*MAX_FILE:fail('Snapshot storage budget reached')
        if len(self.baseline)+len(prepared)>10000:fail('Snapshot path resource limit reached')
        rows=[]
        with self.e.lock():
            for label,dest,raw,check in prepared:
                self.e.save(dest,raw,False);actual,_=self.e.data(dest);rev=digest(actual)
                self.baseline[label]=None;self.known[label]=rev;self.stage_bytes+=len(actual)
                rows.append({'tool':'write','result':{'path':label,'sha256':rev,'bytes':len(actual),'created':True,'verified':actual==raw,'syntax':check['status']}})
        self.preview_revision+=1
        self.session.calls+=1;self.refresh()
        result={'results':rows,'receipt':uuid.uuid4().hex[:8],'call':self.session.calls,'stage_only':True,'applied_to_project':False,'stopped_at':None}
        print(compact({'remote_project_call':self.session.calls,'receipt':result['receipt'],'stage_only':True,'staged_creates':len(rows)}),flush=True)
        return result
    def run(self,packet):
        if self.session.armed_until<=time.monotonic():fail('Access expired or stopped')
        if not isinstance(packet,dict) or set(packet)-{'ops','budget_bytes'}:fail('Invalid packet')
        ops=packet.get('ops')
        if not isinstance(ops,list) or not 1<=len(ops)<=4:fail('Expected 1..4 operations')
        if getattr(self,'compact_mobile',False) and len(ops)==1 and isinstance(ops[0],dict) and ops[0].get('tool')=='undo':
            args=ops[0].get('args')
            if set(ops[0])!={'tool','args'} or not self.write_enabled or not self.session.write or not isinstance(args,dict) or set(args)!={'backup'}:fail('Writable staging and backup ID required')
            backup=args['backup']
            if not isinstance(backup,str) or not re.fullmatch('[0-9a-f]{12}',backup):fail('Invalid backup ID')
            folder=self.session.backup_root/backup
            if not folder.is_dir() or folder.resolve()!=folder:fail('Unknown backup')
            rows=json.loads((folder/'manifest.json').read_text())
            delta=0
            for i,row in enumerate(rows):
                label=row['path']
                if label not in self.baseline or row['file']!=str(i):fail('Snapshot outside selection')
                delta+=(folder/str(i)).stat().st_size-self.session.safe_path(label).stat().st_size
            if self.stage_bytes+delta>self.scope_bytes:fail('Undo exceeds scope')
            result=self.session.undo(snapshot=(backup,rows))
            self.stage_bytes+=delta;self.preview_revision+=1
            for row in rows:self.known.pop(row['path'],None)
            shutil.rmtree(folder);self.refresh()
            reply={'results':[{'tool':'undo','result':result}],'stage_only':True}
            if getattr(self,'trusted',False):reply['_undo_paths']=[row['path'] for row in rows]
            return reply
        if any(isinstance(op,dict) and op.get('tool')=='write' for op in ops):return self.create_files(ops)
        growth=0;prior_sizes={}
        for op in ops:
            if not isinstance(op,dict) or set(op)!={'tool','args'} or not isinstance(op['args'],dict) or op.get('tool') not in ('tree','context','search','read','edit'):fail('Unknown or disabled operation')
            name,args=op['tool'],op['args']
            if name in ('read','edit'):
                path=self.e.label(self.session.safe_path(args.get('path')))
                if path not in self.baseline:fail('Only selected files are accessible')
                if name=='edit':
                    if not self.write_enabled:fail('Read-only session')
                    # The staged bytes are authoritative, including after reconnect,
                    # conditional reads, path aliases and empty read windows.
                    if not isinstance(args.get('sha256'),str) or not re.fullmatch('[0-9a-f]{64}',args['sha256']):
                        fail('Read the file first and pass its complete SHA-256')
                    if not getattr(self,'compact_mobile',False) and args['sha256']!=self.known.get(path):
                        fail('Read the file first or use its last verified edit SHA-256')
                    target,_,updated=self.e.plan_edit(**args);remote_secret_guard(updated);prior_sizes[path]=target.stat().st_size;growth+=max(0,len(updated.encode())-prior_sizes[path])
        if self.stage_bytes+growth>self.scope_bytes or shutil.disk_usage(self.e.root).free<256*MAX_FILE:fail('Snapshot storage budget reached')
        self.session.rolling_history=getattr(self,'compact_mobile',False)
        result=self.session.run(packet);result['stage_only']=True;result['applied_to_project']=False
        if not result.get('error'):
            self.refresh()
            if result.get('backup') and not getattr(self,'compact_mobile',False):
                # These backups are only for temporary staging. The original is backed up on APPLY.
                temp_backup=self.session.backup_root/result.pop('backup');shutil.rmtree(temp_backup);self.session.last=None
            self.stage_bytes+=sum((self.e.root/label).stat().st_size-n for label,n in prior_sizes.items())

        for row in result.get('results',[]):
            r=row.get('result',{});path=r.get('path')
            if path in self.baseline:
                if row['tool']=='read' and r.get('sha256'):self.known[path]=r['sha256']
                elif row['tool']=='edit':
                    if r.get('verified') and r.get('sha256'):
                        self.known[path]=r['sha256'];self.preview_revision+=1
                    else:self.known.pop(path,None)
        print(compact({'remote_project_call':result.get('call'),'receipt':result.get('receipt'),'stage_only':True,'request_bytes':len(compact(packet).encode()),'response_bytes':len(compact(result).encode()),'staged_edits':sum(r.get('tool')=='edit' and bool(r.get('result',{}).get('verified')) for r in result.get('results',[]))}),flush=True)
        return result
    def changed(self):
        changes=[]
        for path,before in self.baseline.items():
            raw,txt=self.e.data(self.e.path(path));remote_secret_guard(txt)
            if digest(raw)!=before:changes.append((path,before,digest(raw)))
        return changes
    def apply(self,changed):
        if not self.write_enabled:fail('Read-only session cannot apply')
        if not changed:return {'applied':False,'files':0}
        original=self.original;prepared=[]
        with original.lock():
            for label,before,after in changed:
                raw,txt=self.e.data(self.e.path(label))
                if digest(raw)!=after:fail('Staged file changed since review')
                remote_secret_guard(txt)
                path=remote_project_path(original,label,create=before is None);current=original.data(path)[0] if before is not None else None
                if before is not None and digest(current)!=before:fail('Original revision changed; no files applied. Restart and review.')
                check=original.check_text(path,txt)
                if check['status']=='failed':fail('Syntax check failed; no files applied')
                prepared.append((label,before,after,len(current or b'')+len(raw),check))
            backup_root=original.state/'remote-project-backups'
            if backup_root.is_symlink():fail('Unsafe backup directory')
            backup_need=sum(x[3] for x in prepared)
            if shutil.disk_usage(original.root).free<backup_need+256*MAX_FILE or shutil.disk_usage(original.state).free<backup_need+256*MAX_FILE:fail('Insufficient free disk space for verified apply and backup')
            backup=uuid.uuid4().hex[:12];folder=backup_root/backup;folder.mkdir(parents=True,mode=0o700)
            rows=[]
            for i,(label,before,after,_,check) in enumerate(prepared):
                path=remote_project_path(original,label,create=before is None)
                if before is not None:
                    current,_=original.data(path)
                    if digest(current)!=before:fail('Original revision changed before backup')
                    (folder/str(i)).write_bytes(current)
                rows.append({'path':label,'file':str(i),'before':before,'after':after,'check':check['status']})
            (folder/'manifest.json').write_text(compact(rows),encoding='utf-8')
            applied=[];attempted=[]
            try:
                for label,before,after,_,check in prepared:
                    path=remote_project_path(original,label,create=before is None)
                    if before is not None and digest(original.data(path)[0])!=before:fail('Original revision changed during apply')
                    raw,_=self.e.data(self.e.path(label))
                    if digest(raw)!=after:fail('Staged file changed during apply')
                    attempted.append(label)
                    original.save(path,raw,before is not None)
                    actual,_=original.data(path)
                    if digest(actual)!=digest(raw):fail('Post-write verification failed')
                    applied.append(original.label(path))
            except (Fail,OSError,ValueError) as ex:
                return {'applied':False,'partial':bool(attempted),'attempted_files':attempted,'verified_files':applied,'backup':backup,'error':str(ex)[:180]}
            return {'applied':True,'verified':True,'files':applied,'backup':backup,'model_tokens':None}
    def review(self):
        import difflib
        changed=self.changed()
        if not changed:print('No staged changes; original project unchanged.',flush=True);return
        print('Tunnel closed. Review staged changes locally; original not changed yet.',flush=True)
        for label,before,after in changed:
            raw,txt=self.e.data(self.e.path(label))
            if digest(raw)!=after:fail('Staged file changed since review')
            path=remote_project_path(self.original,label,create=before is None)
            current,old=self.original.data(path) if before is not None else (None,'')
            if before is not None and digest(current)!=before:fail('Original revision changed; staging discarded without apply')
            diff=list(difflib.unified_diff(old.splitlines(),txt.splitlines(),fromfile=label,tofile=label+' (staged)',n=1,lineterm=''))
            print(label+' '+(before[:12] if before is not None else 'NEW')+' -> '+digest(raw)[:12],flush=True)
            # Display a bounded local diff; escape terminal control characters.
            preview='\n'.join(diff)
            printable=''.join(c if c=='\n' or c=='\t' or c.isprintable() else repr(c)[1:-1] for c in preview)
            print(printable[:4000],flush=True)
            if len(printable)>4000:print('Diff truncated. Inspect full staged file: '+str(self.e.path(label)),flush=True)
        try:answer=input('Type APPLY to write reviewed changes to original files; anything else discards: ').strip()
        except (EOFError,KeyboardInterrupt):answer=''
        if answer!='APPLY':print('Staged changes discarded. Original project unchanged.',flush=True);return
        print(compact(self.apply(changed)),flush=True)
def chat_project(workspace=None,cwd=None):
    """Use exactly the selected directory; no workspace picker and no git."""
    return remote_project_root(workspace if workspace is not None else (cwd or Path.cwd()))

def cleanup_trial():
    """One explicit local cleanup of the known disposable echo-drift project."""
    workspace=BASE/'workspace';root=workspace/'echo-drift'
    if BASE.is_symlink() or workspace.is_symlink() or root.is_symlink():fail('Cleanup refused: linked directory')
    if not root.exists():print('No echo-drift trial folder found. Nothing removed.',flush=True);return
    if not root.is_dir():fail('Cleanup refused: expected directory')
    expected={'index.html','style.css','js','js/main.js','js/render.js','js/world.js'}
    count=0
    def walk_error(ex):raise ex
    for folder,dirs,files in os.walk(root,followlinks=False,onerror=walk_error):
        for name in dirs+files:
            p=Path(folder)/name;rel=str(p.relative_to(root));count+=1
            if count>len(expected) or rel not in expected or p.is_symlink() or (rel=='js' and not p.is_dir()) or (rel!='js' and (not p.is_file() or p.stat().st_nlink!=1)):
                fail('Cleanup refused: folder contains additional or unexpected data; nothing removed')
    if not shutil.rmtree.avoids_symlink_attacks:fail('Safe directory removal not supported')
    print('Known trial folder: '+str(root),flush=True)
    if input('Type DELETE to permanently remove only this trial folder: ').strip()!='DELETE':
        print('Cleanup cancelled; nothing removed.',flush=True);return
    shutil.rmtree(root)
    print('Removed echo-drift trial folder. Other projects and Qpeo runtime untouched.',flush=True)

def chat_share(root,scope_mib=64):
    """Discover only a small bounded source set; never send without SHARE."""
    engine=Engine(root,BASE,False);selected=[];skipped=0;total=0
    deadline=time.monotonic()+15
    for index,(path,is_dir,_) in enumerate(engine.walk(root,20)):
        if index>=10000 or time.monotonic()>deadline:fail('Discovery resource limit reached; use --share FILE or select a narrower folder')
        if is_dir or path.suffix.lower() not in REMOTE_EXTS:continue
        try:
            label=engine.label(path);safe=remote_project_path(engine,label)
            raw,txt=engine.data(safe);remote_secret_guard(txt)
        except (Fail,OSError,ValueError):
            skipped+=1;continue
        total+=len(raw);selected.append(label)
        if total>scope_mib*MAX_FILE:fail('Snapshot budget reached; raise --scope-mib or select a subset with --share FILE')
    if skipped:print('Excluded '+str(skipped)+' unsafe or oversized source file(s). Review the selected list.',flush=True)
    return sorted(selected)

def remote_project(root,share,write_enabled,port,scope_mib=64):
    root=remote_project_root(root);original=Engine(root,BASE,False)
    binary=tunnel_binary(False)
    with tempfile.TemporaryDirectory(prefix='qpeo-remote-project-') as tmp:
        base=Path(tmp);project=RemoteProject(original,share,base,write_enabled,scope_mib)
        print('Files selected for sharing with AI and HTTPS relay: '+', '.join(project.baseline),flush=True)
        print('No shell. Only selected snapshots. Check that source contains no secrets. '+('New files and edits staged for local approval.' if write_enabled else 'Read-only.'),flush=True)
        try:answer=input('Type SHARE to open the temporary tunnel: ').strip()
        except (EOFError,KeyboardInterrupt):answer=''
        if answer!='SHARE':print('Cancelled; no tunnel opened.',flush=True);return
        project.refresh()
        try:serve_remote_session(project,base,port,binary,False)
        except Fail as ex:print('Remote session stopped: '+str(ex),flush=True)
        project.review()
def remote_rollback(root,backup,confirmed=False):
    root=remote_project_root(root);original=Engine(root,BASE,False)
    if not re.fullmatch(r'[0-9a-f]{12}',backup):fail('Invalid backup ID')
    base=original.state/'remote-project-backups';folder=base/backup
    if base.is_symlink() or folder.is_symlink() or not folder.is_dir():fail('Backup not found')
    manifest=folder/'manifest.json'
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size>8*MAX_FILE:fail('Invalid manifest')
    rows=json.loads(manifest.read_text())
    if not isinstance(rows,list) or not 1<=len(rows)<=10000:fail('Invalid backup records')
    if any(not isinstance(row,dict) or not isinstance(row.get('path'),str) or not isinstance(row.get('file'),str) or not re.fullmatch(r'[0-9]{1,5}',row['file']) for row in rows):fail('Invalid backup entry')
    if not confirmed:
        print('Restore backup '+backup+': '+', '.join(r['path'] for r in rows),flush=True)
        if input('Type RESTORE to restore only if current revisions match: ').strip()!='RESTORE':return
    plans=[]
    with original.lock():
        for row in rows:
            label=row['path'];target=original.path(label,True)
            if row['before'] is None:
                if not target.exists():remote_project_path(original,label,create=True);continue
                path=remote_project_path(original,label);raw,_=original.data(path)
                if digest(raw)!=row['after']:fail('New file changed after apply; rollback refused')
                plans.append((label,None,row['after']))
            else:
                path=remote_project_path(original,label);raw,_=original.data(path);copy=folder/row['file']
                if copy.is_symlink() or not copy.is_file() or copy.stat().st_size>MAX_FILE:fail('Invalid backup file')
                before=copy.read_bytes()
                if digest(before)!=row['before']:fail('Backup integrity check failed')
                if digest(raw)==row['before']:continue
                if digest(raw)!=row['after']:fail('File changed after apply; rollback refused')
                plans.append((label,before,row['after']))
        for label,before,after in plans:
            path=remote_project_path(original,label)
            if digest(original.data(path)[0])!=after:fail('Revision changed during rollback')
            if before is None:path.unlink()
            else:original.save(path,before,True)
    result={'undone':True,'files':len(plans),'backup':backup}
    if not confirmed:print(compact(result),flush=True)
    return result

def serve_http(e,port,write_enabled,compact_mode=False):
    token=http_token(e)
    http=http_server(e,port,token,write_enabled,compact_mode)
    print(f'Qpeo MCP HTTP v{VERSION}: http://127.0.0.1:{http.server_port}/mcp',flush=True)
    print('Header: Authorization',flush=True)
    print('Value: Bearer '+token,flush=True)
    print('Mode: '+('trusted shell + file writes (NOT sandbox)' if e.exec_enabled else 'file writes, no shell' if write_enabled else 'read-only tools'),flush=True)
    print('Profile: '+('single tool qpeo' if compact_mode else 'standard'),flush=True)
    print('Keep token private. Stop with Ctrl+C. Never forward this port.',flush=True)
    try: http.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt: pass
    finally: http.server_close()

def http_selftest():
    import threading
    from http.client import HTTPConnection
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'work'; base=Path(tmp)/'state'
        e=Engine(root,base,False); secret=http_token(e)
        assert http_token(e)==secret
        assert stat.S_IMODE((e.state/'http-token').stat().st_mode)==0o600
        for writable in (False,True):
            e=Engine(root,base,False)
            http=http_server(e,0,secret,writable)
            thread=threading.Thread(target=http.serve_forever,kwargs={'poll_interval':0.05},daemon=True); thread.start()
            def req(method='POST',msg=None,headers=None,auth=True):
                h={'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
                if auth: h['Authorization']='Bearer '+secret
                h.update(headers or {})
                conn=HTTPConnection('127.0.0.1',http.server_port,timeout=5)
                try:
                    conn.request(method,'/mcp',None if msg is None else compact(msg).encode(),h)
                    resp=conn.getresponse(); content=resp.read()
                    return resp.status,dict(resp.getheaders()),json.loads(content) if content else None
                finally: conn.close()
            def message(method,params=None,ident=1):
                return {'jsonrpc':'2.0','id':ident,'method':method,'params':params or {}}
            try:
                init=message('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'test','version':'1'}})
                assert req(msg=init,auth=False)[0]==401
                assert req(msg=init,headers={'Origin':'https://evil.example'})[0]==403
                assert req(msg=init,headers={'Host':'evil.example'})[0]==403
                status,headers,r=req(msg=init)
                assert status==200 and r['result']['protocolVersion']=='2025-06-18'
                sid=headers['Mcp-Session-Id']; h={'Mcp-Session-Id':sid,'MCP-Protocol-Version':'2025-06-18'}
                assert req(msg={'jsonrpc':'2.0','method':'notifications/initialized'},headers=h)[0]==202
                assert req('GET',headers=h)[0]==405
                assert req(msg=message('tools/list'))[0]==400
                assert req(msg=message('tools/list'),headers={**h,'Mcp-Session-Id':'bad'})[0]==404
                assert req(msg=message('tools/list'),headers={**h,'MCP-Protocol-Version':'2025-11-25'})[0]==400
                tools=req(msg=message('tools/list'),headers=h)[2]['result']['tools']
                names={t['name'] for t in tools}
                assert ('write' in names)==writable and 'bash_run' not in names
                args={'path':'demo.txt','text':'hello'}
                _,_,r=req(msg=message('tools/call',{'name':'batch','arguments':{'ops':[{'tool':'write','args':args}]}}),headers=h)
                assert r['result']['isError']!=writable
                assert (root/'demo.txt').exists()==writable
                _,_,r=req(msg=message('tools/call',{'name':'status','arguments':{}}),headers=h)
                assert json.loads(r['result']['content'][0]['text'])['transport']=='streamable-http'
                assert req('DELETE',headers=h)[0]==200
                assert req(msg=message('tools/list'),headers=h)[0]==404
                meta={'io.modelcontextprotocol/protocolVersion':MODERN_PROTOCOL,'io.modelcontextprotocol/clientCapabilities':{}}
                modern={'MCP-Protocol-Version':MODERN_PROTOCOL,'Mcp-Method':'server/discover'}
                status,_,r=req(msg=message('server/discover',{'_meta':meta}),headers=modern)
                assert status==200 and r['result']['resultType']=='complete'
                status,_,r=req(msg=message('tools/list',{'_meta':meta}),headers={**modern,'Mcp-Method':'tools/list'})
                assert status==200 and {t['name'] for t in r['result']['tools']}==names
                status,_,r=req(msg=message('tools/call',{'name':'status','arguments':{},'_meta':meta}),headers={**modern,'Mcp-Method':'tools/call','Mcp-Name':'status'})
                assert status==200 and not r['result']['isError']
                assert req(msg=message('tools/list',{'_meta':meta}),headers=modern)[0]==400
                assert req(msg=message('tools/call',{'name':'status','_meta':meta}),headers={**modern,'Mcp-Method':'tools/call','Mcp-Name':'write'})[0]==400
            finally:
                http.shutdown(); thread.join(2); http.server_close()
        print(compact({'Qpeo':VERSION,'http_legacy':'PASS','http_modern':'PASS','auth':'PASS','origin':'PASS','read_only':'PASS','session':'PASS','token_file':'PASS'}))


def selftest():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'work'; base=Path(tmp)/'state'; e=Engine(root,base,True); s=Server(e)
        def call(name,**args):
            r=s.message({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args}})['result']; assert not r['isError'],r; return json.loads(r['content'][0]['text'])
        init=s.message({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18'}}); assert init['result']['protocolVersion']=='2025-06-18'
        a=call('write',path='hello.txt',text='one\ntwo\n'); b=call('read',path='hello.txt'); assert b['sha256']==a['sha256']
        assert call('search',query='two')['hits'][0][1]==2
        call('patch',path='hello.txt',old='two',new='three',sha256=a['sha256']); assert 'three' in call('read',path='hello.txt')['text']
        assert call('tree')['paths']==['hello.txt']; assert len(call('batch',ops=[{'tool':'status','args':{}},{'tool':'read','args':{'path':'hello.txt'}}])['results'])==2
        assert len(call('batch',ops=[{'tool':'qpeo.status'},{'tool':'mcp__qpeo__tree','args':{}}])['results'])==2
        assert 'batch' not in e.catalog['batch']['inputSchema']['properties']['ops']['items']['properties']['tool']['enum']
        r=call('read',path='hello.txt'); assert call('read',path='hello.txt',if_sha256=r['sha256'])['unchanged']
        call('write',path='src.py',text='def add(a,b):\n return a+b\n'); assert call('context',query='add')['files'][0]['symbols']==['add']
        call('memory',note='Test note'); assert call('memory')['note']=='Test note'
        assert call('metrics')['unchanged_reads']==1
        big='const padding = "'+'x'*10000+'";\nlet speed = 5;\nlet hp = 10;\n'
        call('write',path='game.js',text=big)
        assert call('edit',path='game.js',changes=[{'old':'speed = 5','new':'speed = 8'},{'old':'hp = 10','new':'hp = 12'}])['sha256']
        edited=(root/'game.js').read_text(); assert 'speed = 8' in edited and 'hp = 12' in edited
        try: e.edit('game.js',[{'old':'speed = 8','new':'speed = 9'},{'old':'missing','new':'bad'}])
        except Fail: pass
        else: raise AssertionError('Expected conflict')
        assert (root/'game.js').read_text()==edited
        try: e.edit('game.js',[{'old':'speed = 8','new':'speed = 9'},{'old':'8','new':'7'}])
        except Fail: pass
        else: raise AssertionError('Expected overlap conflict')
        assert (root/'game.js').read_text()==edited
        assert len(call('batch',ops=[{'tool':'tree','args':{'limit':1}}]*12)['results'])==12
        stats=call('metrics'); assert stats['edit_net_saved_bytes']>9000
        print(compact({'fixture_full_write_bytes':stats['edit_full_write_bytes'],'fixture_delta_bytes':stats['edit_delta_bytes'],'fixture_net_saved_bytes':stats['edit_net_saved_bytes']}))
        (root/'.deps').mkdir(); (root/'.deps'/'hidden.py').write_text('def hidden(): pass')
        assert not any('.deps' in x for x in call('tree')['paths'])
        assert not call('context',query='hidden')['files']
        for bad in ('../outside','.env','/tmp/outside'):
            r=s.message({'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'read','arguments':{'path':bad}}})['result']; assert r['isError']
        (root/'link').symlink_to('/tmp'); assert s.message({'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'read','arguments':{'path':'link'}}})['result']['isError']
        assert 'bash_run' not in Engine(root,base,False).catalog
        if memory().get('MemAvailable',0)>=START_RAM and shutil.which('bash'):
            a=call('bash_run',script='printf qpeo-ok',seconds=3); assert a['output']=='qpeo-ok'; assert call('log',job=a['job'])['text']=='qpeo-ok'
            r=e.bash_run('sleep 5',seconds=1); assert r['exit_code']==124,r
            execution='PASS'
        else: execution='SKIPPED (RAM or Bash unavailable)'
        print(compact({'Qpeo':VERSION,'protocol':'PASS','files':'PASS','search':'PASS','batch':'PASS','path_checks':'PASS','opt_in':'PASS','token_intelligence':'PASS','execution':execution,'ram_mib':memory().get('MemAvailable')}))

# Local control plane; deliberately never part of the public MCP tunnel.
PANEL_HTML = r"""<!doctype html>
<html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#162b37"><title>Qpeo</title>
<style>
:root{color-scheme:dark;--base:#13242e;--surface:#1b303d;--line:#38505c;--text:#eef5f3;--muted:#b0c4c9;--mint:#a8e3cc;--amber:#ffd1a6;--ink:#102a26}
*{box-sizing:border-box}body{margin:0;background:var(--base);color:var(--text);font:16px/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:720px;margin:auto;padding:20px 20px 50px}header{display:flex;align-items:center;justify-content:space-between;gap:8px;border-bottom:1px solid var(--line);padding:0 0 18px;margin-bottom:26px}.wordmark{font-size:25px;font-weight:750;letter-spacing:-1.2px}.wordmark span{color:var(--mint)}.status{font-size:13px;color:var(--muted);display:flex;align-items:center;gap:7px}.dot{width:8px;height:8px;background:#83b49d;border-radius:50%}.status[data-active=true] .dot{background:var(--mint)}h1{font-size:clamp(26px,7vw,34px);line-height:1.14;font-weight:720;letter-spacing:-1px;margin:0 0 12px}h2{font-size:19px;line-height:1.3;margin:22px 0 8px}p{margin:0 0 15px;color:var(--muted)}label{display:block;margin:15px 0 6px;font-weight:600;font-size:14px}input,select,button,a.action{font:inherit}input,select{width:100%;background:#10212b;border:1px solid var(--line);border-radius:9px;color:var(--text);padding:12px;min-height:48px}input:focus,select:focus,button:focus-visible,a:focus-visible{outline:2px solid var(--mint);outline-offset:3px}button,a.action{border:1px solid var(--line);border-radius:9px;padding:12px 15px;min-height:48px;background:var(--surface);color:var(--text);font-weight:650;text-decoration:none;cursor:pointer;text-align:center;display:inline-flex;align-items:center;justify-content:center;gap:8px}button.primary,a.primary{background:var(--mint);border-color:var(--mint);color:var(--ink)}button.warn{border-color:#b98e74;color:var(--amber)}button:disabled{opacity:.48;cursor:wait}.wide{width:100%}.row{display:flex;gap:9px;flex-wrap:wrap}.row>*{flex:1}.panel{padding:17px 16px;background:var(--surface);border-radius:13px;border:1px solid var(--line);margin:16px 0}.path{color:var(--text);overflow-wrap:anywhere;font-size:14px;font-family:ui-monospace,monospace}.label{font-size:13px;color:var(--muted)}.stagebar{display:flex;gap:4px;margin:20px 0 24px}.stagebar div{flex:1;border-top:3px solid var(--line);padding:7px 0 0;font-size:12px;color:var(--muted)}.stagebar div.on{border-color:var(--mint);color:var(--mint)}.files{max-height:220px;overflow:auto;margin:9px 0;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,monospace}.muted{color:var(--muted)}.alert{padding:12px;border:1px solid #b98e74;color:var(--amber);border-radius:9px;white-space:pre-wrap;overflow-wrap:anywhere;margin:12px 0}.secret{font-family:ui-monospace,monospace;font-size:13px}.choices{display:flex;gap:7px;margin:16px 0}.choices button{flex:1}.choices button[aria-pressed=true]{color:var(--mint);border-color:var(--mint)}.check{display:flex;gap:8px;align-items:flex-start;color:var(--text);font-size:14px;font-weight:500}.check input{width:20px;min-height:20px;height:20px;margin-top:2px;accent-color:var(--mint)}details{margin:14px 0}summary{cursor:pointer;color:var(--muted);font-size:14px;font-weight:600}pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.55 ui-monospace,monospace;background:#10212b;padding:12px;border-radius:8px;max-height:52vh;overflow:auto}.change{display:flex;justify-content:space-between;align-items:center;text-align:left;width:100%;margin:7px 0;font-size:14px;overflow-wrap:anywhere}.change span{flex:1;text-align:left}.change em{font-style:normal;color:var(--mint);font-size:12px}.spacer{height:9px}.foot{border-top:1px solid var(--line);padding-top:16px;margin-top:28px;display:flex;justify-content:space-between;align-items:center;gap:8px;color:var(--muted);font-size:12px}.foot button{min-height:40px;padding:7px 12px;font-size:13px}.hidden,[hidden]{display:none!important}a{color:var(--mint)}.copyrow{display:grid;grid-template-columns:1fr auto;gap:8px}.copyrow button{min-width:74px}.notice{color:var(--amber);font-size:13px}.result{color:var(--mint);font-weight:650}.metric{font-size:22px;font-weight:680;color:var(--text);margin:2px 0 5px}@media(max-width:350px){main{padding:14px 12px 36px}.row{flex-direction:column}.stagebar div{font-size:10px}}
</style>
<main>
<header><div class="wordmark">Qpeo<span>.</span></div><div class="status" id="status"><span class="dot"></span><span id="statusText">Lokal</span></div></header>
<div class="stagebar" aria-label="Tahapan proyek"><div id="s1" class="on">Folder</div><div id="s2">Claude</div><div id="s3">Tinjau</div><div id="s4">Simpan</div></div>
<div id="error" class="alert" role="alert" hidden></div>
<section id="connectionHub" hidden><div class="panel" style="margin-bottom:20px"><h2 style="margin:0 0 10px">Koneksi AI</h2><div class="row"><select id="hubProvider" aria-label="Pilih AI"><option value="claude">Claude</option><option value="chatgpt">ChatGPT</option><option value="gemini">Gemini</option><option value="custom">MCP lain</option></select><button id="hubConnect" class="primary" type="button">Siapkan koneksi</button></div><p id="hubStatus" style="margin:8px 0"></p><div id="hubDetails" hidden><label for="hubUrl">URL MCP</label><div class="copyrow"><input readonly id="hubUrl" class="secret"><button id="hubCopyUrl" type="button">Salin</button></div><div id="hubBearer"><label for="hubKey">Kunci akses lokal (Bearer)</label><div class="copyrow"><input readonly type="password" id="hubKey" class="secret"><button id="hubCopyKey" type="button">Salin</button></div></div><p id="hubGuide" style="margin-top:12px"></p><div class="row"><a id="hubOpen" class="action primary" target="_blank" rel="noopener noreferrer" hidden>Setup</a><a id="hubChat" class="action" target="_blank" rel="noopener noreferrer" hidden>Buka chat</a></div><div id="hubPending"></div><details><summary>Opsi koneksi</summary><p>URL tetap selama tunnel berjalan. Hanya AI yang dipilih mendapat proyek aktif. Chat lama yang memakai koneksi sama dapat mengakses proyek aktif jika tool diizinkan.</p><div class="row"><button id="hubRevoke" class="warn" type="button">Cabut izin AI</button><button id="hubStop" type="button">Tutup tunnel</button></div></details></div></div></section>
<section id="idle">
<h1>Kerjakan proyek baru.</h1><p>Pilih folder yang ingin AI kerjakan. File tetap di HP.</p>
<div class="choices"><button id="newMode" aria-pressed="true">Buat proyek</button><button id="existingMode" aria-pressed="false">Folder yang ada</button></div>
<form id="prepareForm"><div id="newFields"><label for="name">Nama proyek</label><input id="name" placeholder="contoh: ruang-bermain" autocomplete="off" maxlength="80"><label>Lokasi penyimpanan</label><input id="parent" type="hidden" value="~/Projects"><button id="pickParent" type="button" class="change"><span id="parentLabel">Projects (disarankan)</span><em>Ubah</em></button><p class="label" id="parentHint">Folder proyek dibuat otomatis di sini.</p></div>
<div id="existingFields" hidden><label>Folder proyek</label><input id="folder" type="hidden"><button id="pickFolder" type="button" class="change"><span id="folderLabel">Pilih folder</span><em>Jelajahi</em></button><div id="recent"></div></div>
<details><summary>Pengaturan lanjutan</summary><label for="manualPath">Path manual (opsional)</label><div class="copyrow"><input id="manualPath" placeholder="~/Projects" autocomplete="off" spellcheck="false"><button id="manualUse" type="button">Gunakan</button></div><label for="scope">Penyimpanan snapshot (MiB)</label><input id="scope" type="number" value="64" min="1" max="512"><label class="check"><input id="readonly" type="checkbox">Hanya baca; jangan izinkan AI membuat atau mengedit file</label><label for="share">File tertentu (opsional, satu path per baris)</label><textarea id="share" rows="3" style="width:100%;padding:10px;border-radius:8px;background:#10212b;border:1px solid var(--line);color:var(--text);font:inherit" placeholder="js/main.js"></textarea></details>
<button class="primary wide" type="submit" id="prepare">Lanjutkan</button></form>
</section>
<section id="picker" hidden><h1>Pilih lokasi.</h1><p id="pickerHint">Pilih folder dari daftar, tanpa mengetik path.</p>
<div id="pickerRoots" class="choices"></div><div class="panel" style="margin-top:9px"><div class="row" style="align-items:center"><button id="folderUp" style="flex:0 0 auto;min-height:40px;padding:6px 12px" type="button">Naik</button><div id="pickerCurrent" class="path" style="flex:1"></div></div><div id="pickerItems"></div><p id="pickerEmpty" class="label" hidden>Folder ini kosong.</p><button id="pickerMore" class="wide" hidden>Lihat folder berikutnya</button></div>
<div class="row"><button id="pickerCancel">Kembali</button><button id="pickerChoose" class="primary">Pilih lokasi ini</button></div></section>
<section id="prepared" hidden><h1>Siap dihubungkan.</h1><p id="selectedPath" class="path"></p><div class="panel"><div id="scopeCount" class="metric"></div><p id="scopeNote"></p><details><summary>Lihat daftar file</summary><pre id="fileList" class="files"></pre></details></div><p class="notice">Hanya sumber terpilih yang dibagikan saat diminta AI melalui relay HTTPS. Perubahan tidak menyentuh folder asli sebelum lu menyetujuinya.</p><div class="row"><button id="back">Batal</button><button class="primary" id="start">Hubungkan Claude</button></div></section>
<section id="connecting" hidden><h1>Menghubungkan…</h1><p>Menunggu koneksi sementara. Biarkan Termux berjalan.</p><button id="cancelConnecting" class="wide">Batalkan koneksi</button></section>
<section id="active" hidden><h1 id="activeTitle">Claude siap terhubung.</h1><p id="activePath" class="path"></p><div class="panel" id="legacyConnection"><h2 style="margin-top:0">Koneksi proyek</h2><p>Di Claude Web, buka pengaturan connector MCP. Gunakan URL dan kunci di bawah.</p><label for="url">Connector URL</label><div class="copyrow"><input id="url" readonly class="secret"><button id="copyUrl">Salin</button></div><label for="key">Kunci akses (Bearer)</label><div class="copyrow"><input id="key" type="password" readonly class="secret"><button id="copyKey">Salin</button></div><div class="spacer"></div><a class="action primary wide" href="https://claude.ai" target="_blank" rel="noopener noreferrer">Buka Claude Web</a><p class="notice" style="margin-top:10px;margin-bottom:0">Jangan kirim kunci ke percakapan AI atau screenshot. Connector harus mendukung MCP.</p></div><div class="panel"><div id="calls" class="metric">0 panggilan</div><p>Kerjakan proyek langsung di Claude. Kalau sudah, kembali ke sini.</p><button id="stop" class="wide warn">Hentikan dan tinjau perubahan</button></div></section>
<section id="stopping" hidden><h1>Menutup koneksi…</h1><p>Menunggu panggilan terakhir selesai agar file bisa ditinjau.</p></section>
<section id="review" hidden><h1>Tinjau hasil AI.</h1><p id="reviewPath" class="path"></p><p id="reviewNote"></p><div id="changes"></div><div id="diffBox" class="panel" hidden><div id="diffName" class="path"></div><pre id="diff"></pre><button id="moreDiff" class="wide" hidden>Lihat bagian berikutnya</button></div><div class="row" style="margin-top:18px"><button id="discard" class="warn">Buang perubahan</button><button id="apply" class="primary">Simpan ke proyek</button></div></section>
<section id="complete" hidden><h1 id="completeTitle">Proyek tersimpan.</h1><p id="completePath" class="path"></p><div id="completeBody" class="panel"></div><div id="previewArea" hidden style="margin-bottom:12px"><button id="preview" class="wide">Buka hasil web</button><a id="previewLink" class="action wide" target="_blank" rel="noopener noreferrer" hidden>Buka preview lokal</a></div><div class="row"><button id="undo" class="warn" hidden>Rollback</button><button id="next" class="primary">Proyek berikutnya</button></div></section>
<footer class="foot"><span>Qpeo __VERSION__ · HP lokal</span><button id="exit">Tutup Qpeo</button></footer>
</main>
<script>
'use strict';
const $=id=>document.getElementById(id),secret=location.hash.slice(1);
const panels=['idle','prepared','connecting','active','stopping','review','complete'];
let mode='new',current=null,locked=false,requestedDiff=null,diffOffset=0,shownPhase='',pollTimer=null;let pickerMode=null,pickerData=null;
function message(text){$('error').textContent=text||'';$('error').hidden=!text;}
function busy(value){locked=value;for(const button of document.querySelectorAll('button'))button.disabled=value;}
async function api(action,body={}){const r=await fetch('/control',{method:'POST',headers:{'Content-Type':'application/json','X-Qpeo-Local':secret},body:JSON.stringify({action,...body}),cache:'no-store'});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||'Koneksi lokal gagal');return d;}
function choose(value){mode=value;$('newFields').hidden=mode!=='new';$('existingFields').hidden=mode==='new';$('newMode').setAttribute('aria-pressed',mode==='new');$('existingMode').setAttribute('aria-pressed',mode!=='new');}
$('newMode').onclick=()=>choose('new');$('existingMode').onclick=()=>choose('existing');
function text(id,value){$(id).textContent=value||'';}
function render(d){const phase=d.phase||'idle';current=d;const changed=phase!==shownPhase;shownPhase=phase;for(const id of panels)$(id).hidden=id!==phase||!!pickerMode;$('picker').hidden=!pickerMode;
const step={idle:1,prepared:1,connecting:2,active:2,stopping:2,review:3,complete:4}[phase]||1;for(let i=1;i<=4;i++)$('s'+i).classList.toggle('on',i<=step);
text('statusText',phase==='active'?'Claude terhubung':phase==='connecting'?'Menghubungkan':phase==='stopping'?'Menutup':'Lokal');$('status').dataset.active=phase==='active';
if(d.notice)message(d.notice);
$('connectionHub').hidden=!d.hub||!!pickerMode;
if(d.hub){const h=d.hub;const working=['active','connecting','stopping'].includes(phase);$('hubProvider').value=h.provider;$('hubProvider').disabled=working;$('hubConnect').textContent=h.ready?(h.oauth?'Siapkan OAuth':'Siapkan koneksi'):(h.running?'Menghubungkan…':'Siapkan koneksi');$('hubConnect').disabled=h.running&&!h.ready;$('hubDetails').hidden=!h.ready;$('hubUrl').value=h.url||'';$('hubKey').value=h.key||'';$('hubBearer').hidden=!h.bearer;$('hubStop').disabled=working;text('hubStatus',h.error||(!h.ready?(h.running?(h.progress||'Menyiapkan tunnel lokal…'):'Pilih AI, lalu siapkan koneksi.'):(h.verified?'MCP terverifikasi oleh panggilan masuk.':'MCP publik sudah merespons. Tambahkan connector pada AI pilihan.')));text('hubGuide',h.oauth?(h.bearer?'Tambahkan URL MCP. Pilih OAuth otomatis (DCR) atau API key / Authorization: Bearer. Jika OAuth, cocokkan kode dan setujui di Qpeo.':'Tambahkan URL MCP sebagai custom connector (OAuth). Setelah AI membuka halaman izin, cocokkan kode dan setujui di Qpeo.'):'Tambahkan URL MCP sebagai custom connector. Pilih API key / Authorization: Bearer, lalu gunakan kunci Qpeo. Ini bukan API key model.');const urls={claude:'https://claude.ai/customize/connectors',chatgpt:'https://chatgpt.com/plugins',gemini:'https://gemini.google.com/apps'};const chats={claude:'https://claude.ai',chatgpt:'https://chatgpt.com',gemini:'https://gemini.google.com'};$('hubOpen').hidden=!urls[h.provider];$('hubChat').hidden=!chats[h.provider];if(urls[h.provider]){$('hubOpen').href=urls[h.provider];text('hubOpen','Setup '+h.label);$('hubChat').href=chats[h.provider]}$('hubPending').replaceChildren();for(const request of h.pending||[]){const row=document.createElement('div');row.className='panel';const label=document.createElement('p');label.textContent='Permintaan '+request.provider+' · kode '+request.code;const allow=document.createElement('button');allow.textContent='Izinkan';allow.className='primary';allow.onclick=()=>{if(confirm('Izinkan '+request.provider+'? Cocokkan kode '+request.code+' dengan halaman OAuth.'))act('hub_approve',{id:request.id,approve:true})};const deny=document.createElement('button');deny.textContent='Tolak';deny.onclick=()=>act('hub_approve',{id:request.id,approve:false});row.append(label,allow,deny);$('hubPending').append(row)}$('legacyConnection').hidden=true;text('activeTitle',h.label+' · proyek aktif');text('start','Aktifkan proyek');text('statusText',phase==='active'?h.label+' · aktif':phase==='connecting'?'Menghubungkan':phase==='stopping'?'Menutup':'Lokal');}

if(phase==='idle'&&changed){if(d.last_parent&&$('parent').value==='~/Projects')setSelected('new',d.last_parent,d.last_parent_label);$('recent').replaceChildren();if(d.recent?.length){const label=document.createElement('label');label.textContent='Folder terakhir dan Projects';$('recent').append(label);for(const f of d.recent){const b=document.createElement('button');b.type='button';b.className='change';b.textContent=f.name;b.onclick=()=>{setSelected('existing',f.path,f.name)};$('recent').append(b)}}}
if(phase==='prepared'){text('selectedPath',d.folder);text('scopeCount',d.files.length+' file');text('scopeNote',d.files.length?'File yang terpilih untuk dibaca AI.':'Folder kosong. AI bisa membuat source baru.');text('fileList',d.files.join('\n')||'Belum ada file');}
if(phase==='active'){text('activePath',d.folder);$('url').value=d.url||'';$('key').value=d.key||'';text('calls',(d.calls||0)+' panggilan');}else{$('url').value='';$('key').value='';}
if(phase==='review'&&changed){text('reviewPath',d.folder);text('reviewNote',d.changes.length?d.changes.length+' file akan berubah. Buka tiap file untuk melihat diff.':'Tidak ada perubahan untuk disimpan.');$('changes').replaceChildren();$('diffBox').hidden=true;for(const item of d.changes){const b=document.createElement('button');b.className='change';const t=document.createElement('span');t.textContent=item.path;const tag=document.createElement('em');tag.textContent=item.new?'Baru':'Edit';b.append(t,tag);b.onclick=()=>showDiff(item.path,0);$('changes').append(b)}$('apply').hidden=!d.changes.length;}
if(phase==='complete'){$('previewArea').hidden=!d.preview_available;$('previewLink').hidden=!d.preview_url;if(d.preview_url){$('previewLink').href=d.preview_url;$('preview').hidden=true}else $('preview').hidden=false;}
if(phase==='complete'){text('completeTitle',d.result?.applied?'Proyek tersimpan.':d.result?.undone?'Perubahan dikembalikan.':d.result?.partial?'Sebagian perubahan diterapkan.':'Sesi selesai.');text('completePath',d.folder);$('completeBody').replaceChildren();const p=document.createElement('p');p.className=d.result?.verified?'result':'';p.textContent=d.result?.applied?(d.result.files.length+' file disimpan dan diverifikasi.'):d.result?.partial?'Perubahan sebagian: '+(d.result.error||'periksa backup.'):d.result?.undone?'Rollback selesai.':d.result?.error||'Folder asli tidak diubah.';$('completeBody').append(p);if(d.result?.backup){const b=document.createElement('div');b.className='path';b.textContent='Backup: '+d.result.backup;$('completeBody').append(b)}$('undo').hidden=!d.result?.backup||!!d.result?.undone;}
if(phase==='active'||phase==='connecting'||phase==='stopping'||d.hub?.running){if(!pollTimer)pollTimer=setInterval(refresh,1800)}else if(pollTimer){clearInterval(pollTimer);pollTimer=null}
}
async function refresh(){if(locked)return;try{render(await api('status'))}catch(e){message(e.message);if(pollTimer){clearInterval(pollTimer);pollTimer=null}}}
async function act(action,body={}){if(locked)return;message('');busy(true);try{const d=await api(action,body);render(d);return true}catch(e){message(e.message);return false}finally{busy(false)}}
function setSelected(kind,path,label){const isNew=kind==='new';$(isNew?'parent':'folder').value=path;text(isNew?'parentLabel':'folderLabel',label||path);if(isNew)text('parentHint','Proyek baru akan dibuat di lokasi ini.');}
function closePicker(){pickerMode=null;pickerData=null;$('picker').hidden=true;render(current||{phase:'idle',recent:[]});}
async function browse(path,offset=0){if(locked)return;message('');busy(true);try{const d=await api('browse',{path,offset,for_new:pickerMode==='new'});pickerData=d;$('idle').hidden=true;$('picker').hidden=false;text('pickerHint',pickerMode==='new'?'Pilih tempat menyimpan proyek baru.':'Pilih folder proyek yang sudah ada.');text('pickerCurrent',d.label);$('folderUp').hidden=!d.parent;$('pickerChoose').disabled=!d.selectable;$('pickerChoose').textContent=pickerMode==='new'?'Pilih lokasi ini':'Pilih folder ini';$('pickerRoots').replaceChildren();for(const item of d.roots){const b=document.createElement('button');b.type='button';b.textContent=item.name;b.setAttribute('aria-pressed',item.path===d.path);b.onclick=()=>{if(item.permission_needed)location.href='qpeo://storage';else browse(item.path)};$('pickerRoots').append(b)}if(!offset)$('pickerItems').replaceChildren();for(const item of d.items){const b=document.createElement('button');b.type='button';b.className='change';const t=document.createElement('span');t.textContent=item.name;const e=document.createElement('em');e.textContent='Buka';b.append(t,e);b.onclick=()=>browse(item.path);$('pickerItems').append(b)}$('pickerEmpty').hidden=d.items.length>0||offset>0;$('pickerMore').hidden=d.next_offset===null;}catch(e){message(e.message);if(!pickerData){const failedMode=pickerMode;closePicker();if(failedMode==='new')setSelected('new','~/Projects','Projects (disarankan)');else if(failedMode==='existing')setSelected('existing','','Pilih folder');}}finally{busy(false);if(pickerData)$('pickerChoose').disabled=!pickerData.selectable;}}
function androidStorageReady(path,label){choose('existing');setSelected('existing',path,label);closePicker();}
$('pickParent').onclick=()=>{pickerMode='new';browse($('parent').value||'~/Projects')};$('pickFolder').onclick=()=>{pickerMode='existing';browse($('folder').value||'~/Projects')};$('pickerCancel').onclick=closePicker;
$('folderUp').onclick=()=>{if(pickerData?.parent)browse(pickerData.parent)};$('pickerMore').onclick=()=>{if(pickerData?.next_offset!==null)browse(pickerData.path,pickerData.next_offset)};$('pickerChoose').onclick=()=>{if(pickerData?.selectable){setSelected(pickerMode,pickerData.path,pickerData.label);closePicker()}};
$('manualUse').onclick=()=>{const value=$('manualPath').value.trim();if(value)setSelected(mode,value,value)};
$('prepareForm').onsubmit=e=>{e.preventDefault();if(mode==='existing'&&!$('folder').value){message('Pilih folder proyek terlebih dahulu.');return}act('prepare',{mode,name:$('name').value,parent:$('parent').value,path:$('folder').value,scope:Number($('scope').value),readonly:$('readonly').checked,share:$('share').value.split('\n').map(s=>s.trim()).filter(Boolean)})};
$('back').onclick=()=>act('discard');$('start').onclick=()=>act('start');$('cancelConnecting').onclick=$('stop').onclick=()=>act('stop');$('discard').onclick=()=>act('discard');$('apply').onclick=()=>{if(confirm('Simpan perubahan yang ditinjau ke folder asli?'))act('apply')};$('next').onclick=()=>act('reset');$('undo').onclick=()=>{if(confirm('Kembalikan perubahan dari backup? File yang sudah berubah setelahnya tidak akan ditimpa.'))act('rollback')};
$('preview').onclick=async()=>{await act('preview');if(current?.preview_url){$('previewLink').focus();}};
$('exit').onclick=async()=>{if(!confirm('Tutup Qpeo? Perubahan yang belum disimpan dibuang.'))return;if(!await act('exit'))return;document.body.textContent='Qpeo ditutup. Jalankan qpeo-chat untuk membukanya lagi.'};
async function showDiff(path,offset){if(locked)return;busy(true);try{const r=await api('diff',{path,offset});$('diffBox').hidden=false;text('diffName',path);if(!offset)text('diff',r.text);else $('diff').textContent+=r.text;requestedDiff=path;diffOffset=r.next_offset;$('moreDiff').hidden=diffOffset===null}catch(e){message(e.message)}finally{busy(false)}}
$('moreDiff').onclick=()=>showDiff(requestedDiff,diffOffset);
async function copy(id,button){const el=$(id);try{if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(el.value);else throw Error('No clipboard');button.textContent='Tersalin';setTimeout(()=>{button.textContent='Salin'},1500)}catch(_){const before=el.type;el.type='text';el.focus();el.select();try{if(document.execCommand('copy')){button.textContent='Tersalin';el.type=before;return}}catch(_){}message('Tekan lama teks yang dipilih untuk menyalin.');}}
$('copyUrl').onclick=()=>copy('url',$('copyUrl'));$('copyKey').onclick=()=>copy('key',$('copyKey'));
$('hubProvider').onchange=()=>act('hub_select',{provider:$('hubProvider').value});
$('hubConnect').onclick=()=>act('hub_connect');
$('hubCopyUrl').onclick=()=>{location.href='qpeo://copy-url'};
$('hubCopyKey').onclick=()=>{location.href='qpeo://copy-key'};
$('hubRevoke').onclick=()=>{if(confirm('Cabut izin AI ini? Connector perlu dihubungkan ulang.'))act('hub_revoke')};
$('hubStop').onclick=()=>{if(confirm('Tutup tunnel? URL konektor akan berubah saat dibuka lagi.'))act('hub_stop')};
if(!secret)message('Buka Qpeo dari tautan lokal yang ditampilkan Termux.');else refresh();
</script></html>"""

class LocalPanel:
    def __init__(self):
        import threading
        self.lock=threading.RLock();self.project=None;self.temp=None;self.thread=None;self.stop_event=None
        self.phase='idle';self.endpoint=None;self.key=None;self.notice='';self.changes=[];self.result=None;self.folder=None;self.exit_requested=False;self.preview_http=None;self.preview_thread=None;self.preview_paths=[];self.preview_url=None
    def status(self):
        with self.lock:
            d={'phase':self.phase,'folder':str(self.folder) if self.folder else None,'notice':self.notice}
            if self.phase=='idle':
                default=Path.home()/'Projects';recent=[]
                if default.is_dir() and not default.is_symlink():
                    for p in sorted(default.iterdir())[:80]:
                        try:
                            if p.is_dir() and not p.is_symlink():recent.append({'name':p.name,'path':str(remote_project_root(p))})
                        except (Fail,OSError):continue
                if os.environ.get('QPEO_ANDROID_HOME'):
                    try:
                        last=BASE/'android-last-project.json'
                        if last.is_symlink() or last.stat().st_size>4096:fail('Invalid recent')
                        previous=remote_project_root(Path(json.loads(last.read_text())['path']))
                        if all(x['path']!=str(previous) for x in recent):recent.insert(0,{'name':previous.name,'path':str(previous)})
                        d['last_parent']=str(previous.parent)
                        d['last_parent_label']='Projects'+(' / '+' / '.join(previous.parent.relative_to(default).parts) if previous.parent!=default else '')
                    except (Fail,OSError,ValueError,KeyError,TypeError):pass
                d['recent']=recent
            if self.phase=='prepared':d['files']=list(self.project.baseline)
            if self.phase=='active':d.update(url=self.endpoint,key=self.key,calls=self.project.session.calls)
            if self.phase=='review':d['changes']=[{'path':label,'new':before is None} for label,before,after in self.changes]
            if self.phase=='complete':d.update(result=self.result,preview_available='index.html' in self.preview_paths and bool(self.result and self.result.get('verified')),preview_url=self.preview_url)
            return d
    def stop_preview(self):
        if self.preview_http:
            self.preview_http.shutdown();self.preview_http.server_close();self.preview_http=None
        self.preview_thread=None;self.preview_url=None;self.preview_paths=[]
    def clear(self):
        if self.thread is not None and self.thread.is_alive():fail('Wait for the connection to stop')
        self.stop_preview()
        if self.temp:self.temp.cleanup()
        self.project=None;self.temp=None;self.thread=None;self.stop_event=None;self.endpoint=None;self.key=None;self.changes=[];self.result=None;self.folder=None;self.notice='';self.phase='idle'
    def browse(self,a):
        if self.phase!='idle':fail('Selesaikan proyek saat ini dahulu')
        home=Path.home().resolve();default=home/'Projects'
        android=bool(os.environ.get('QPEO_ANDROID_HOME'))
        roots=[{'name':'Projects','path':str(default)}]
        shared=None
        if android:
            roots.append({'name':'Penyimpanan HP','path':'@android-storage','permission_needed':True})
        else:
            roots.append({'name':'Home Termux','path':str(home)})
            try:
                candidate=(home/'storage/shared').resolve(strict=True)
                if candidate.is_dir() and candidate!=home and not candidate.is_relative_to(home) and os.access(candidate,os.R_OK|os.X_OK):
                    shared=candidate;roots.append({'name':'Penyimpanan HP','path':str(shared)})
            except OSError:pass
        given=Path(string(a.get('path','~/Projects'),1024)).expanduser()
        if not given.is_absolute():given=home/given
        path=given.resolve()
        anchor=default if android else (shared if shared is not None and path.is_relative_to(shared) else home)
        if not path.is_relative_to(anchor):fail('Lokasi di luar pemilih folder; gunakan path manual untuk lokasi lain')
        rel=path.relative_to(anchor)
        if any(x.startswith('.') or x in SKIP or blocked(x) or not x.isprintable() for x in rel.parts):fail('Lokasi pribadi atau tersembunyi tidak ditampilkan')
        if path!=anchor and path!=default:remote_project_root(path)
        if path==default and path.is_symlink():fail('Lokasi Projects berupa link')
        offset=integer(a.get('offset',0),0,10000);for_new=a.get('for_new')
        if type(for_new) is not bool:fail('Invalid picker mode')
        items=[]
        if path.exists():
            if not path.is_dir():fail('Bukan folder')
            # Limit local enumeration to ordinary directories; no reading file contents.
            with os.scandir(path) as entries:
                for count,entry in enumerate(entries):
                    if count>=10000:break
                    name=entry.name
                    if name.startswith('.') or blocked(name) or name in SKIP or not name.isprintable() or entry.is_symlink():continue
                    try:
                        if entry.is_dir(follow_symlinks=False):items.append({'name':name,'path':str(Path(entry.path))})
                    except OSError:continue
        elif path!=default:fail('Folder tidak ditemukan')
        items.sort(key=lambda item:item['name'].casefold());total=len(items);page=items[offset:offset+80]
        if path==anchor:label='Projects' if anchor==default else ('Penyimpanan HP' if anchor==shared else 'Home Termux')
        elif path==default:label='Projects'
        else:label=('Penyimpanan HP' if anchor==shared else 'Projects' if anchor==default else 'Home Termux')+' / '+' / '.join(rel.parts)
        selectable=(path==default and not path.exists() and for_new) or (path.is_dir() and (for_new or path!=anchor))
        if selectable and not for_new:
            try:remote_project_root(path)
            except (Fail,OSError):selectable=False
        return {'path':str(path),'label':label,'parent':str(path.parent) if path!=anchor else None,'roots':roots,'items':page,'next_offset':offset+len(page) if offset+len(page)<total else None,'selectable':bool(selectable)}
    def new_workspace_temp(self):return tempfile.TemporaryDirectory(prefix='qpeo-panel-')
    def prepare(self,a):
        if self.phase!='idle':fail('Finish the current project first')
        mode=a.get('mode');scope=integer(a.get('scope',64),1,512);readonly=a.get('readonly',False);share=a.get('share',[])
        if type(readonly) is not bool or not isinstance(share,list) or len(share)>10000 or any(not isinstance(x,str) for x in share):fail('Invalid scope options')
        created=False
        if mode=='new':
            name=string(a.get('name'),80)
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}',name) or name in ('.','..'):fail('Gunakan nama folder sederhana, tanpa slash')
            parent=Path(string(a.get('parent'),1024)).expanduser()
            if not parent.is_absolute():parent=Path.home()/parent
            root=parent/name
            if root.exists() or root.is_symlink():fail('Folder sudah ada. Pilih Folder yang ada.')
            # Validate the proposed path before creating a user-requested directory.
            root=remote_project_root(root,require_exists=False)
            root.mkdir(parents=True,exist_ok=False);created=True
        elif mode=='existing':
            root=Path(string(a.get('path'),1024)).expanduser()
            if not root.is_absolute():root=Path.home()/root
            root=remote_project_root(root)
        else:fail('Pilih jenis folder')
        self.temp=self.new_workspace_temp()
        try:
            selected=share or chat_share(root,scope)
            self.project=RemoteProject(Engine(root,BASE,False),selected,Path(self.temp.name),not readonly,scope)
        except BaseException:
            self.temp.cleanup();self.temp=None;self.project=None
            if created:
                try:root.rmdir()
                except OSError:pass
            raise
        self.folder=root;self.phase='prepared';self.notice=''
        if os.environ.get('QPEO_ANDROID_HOME'):
            try:
                fd,tmp=tempfile.mkstemp(prefix='.recent-',dir=BASE)
                try:
                    with os.fdopen(fd,'w') as f:f.write(compact({'path':str(root)}))
                    os.replace(tmp,BASE/'android-last-project.json')
                finally:Path(tmp).unlink(missing_ok=True)
            except OSError:pass
    def start(self):
        import threading
        if self.phase!='prepared':fail('Pilih folder dulu')
        # Check dependency in the local control plane, not by an AI tool.
        binary=tunnel_binary(False);self.stop_event=threading.Event();self.phase='connecting';self.notice=''
        project=self.project;base=Path(self.temp.name);project.refresh()
        def ready(endpoint,key):
            with self.lock:
                if self.stop_event.is_set():return
                self.endpoint=endpoint;self.key=key;self.phase='active'
        def worker():
            try:serve_remote_session(project,base,0,binary,False,self.stop_event,ready)
            except (Fail,OSError,ValueError,subprocess.SubprocessError) as ex:
                with self.lock:self.notice='Koneksi berhenti: '+str(ex)[:200]
            finally:
                with self.lock:
                    self.endpoint=None;self.key=None
                    try:self.changes=project.changed();self.phase='review'
                    except (Fail,OSError,ValueError) as ex:self.notice='Tinjauan gagal: '+str(ex)[:200];self.result={'error':self.notice};self.phase='complete'
        self.thread=threading.Thread(target=worker,daemon=True);self.thread.start()
    def stop(self):
        if self.phase not in ('active','connecting','stopping'):fail('Tidak ada koneksi aktif')
        self.phase='stopping';self.endpoint=None;self.key=None;self.stop_event.set()
    def diff(self,label,offset):
        import difflib,itertools
        if self.phase!='review':fail('Tutup tunnel sebelum melihat perubahan')
        offset=integer(offset,0,4*MAX_FILE);match=next((row for row in self.changes if row[0]==label),None)
        if not match:fail('Path tidak ada dalam perubahan')
        label,before,after=match;raw,txt=self.project.e.data(self.project.e.path(label))
        if digest(raw)!=after:fail('Staged revision changed')
        path=remote_project_path(self.project.original,label,create=before is None)
        current,old=self.project.original.data(path) if before is not None else (None,'')
        if before is not None and digest(current)!=before:fail('Folder asli berubah; mulai sesi baru')
        diff='\n'.join(difflib.unified_diff(old.splitlines(),txt.splitlines(),fromfile=label,tofile=label+' (staged)',n=2,lineterm=''))
        if not diff:diff='(Perubahan whitespace atau newline; checksum berubah.)'
        segment=diff[offset:offset+20000];end=offset+len(segment)
        return {'text':segment,'next_offset':end if end<len(diff) else None}
    def action(self,a):
        if not isinstance(a,dict) or not isinstance(a.get('action'),str):fail('Invalid request')
        name=a['action']
        with self.lock:
            if name=='status':return self.status()
            if name=='browse':return self.browse(a)
            if name=='prepare':self.prepare(a)
            elif name=='start':self.start()
            elif name=='stop':self.stop()
            elif name=='diff':return self.diff(string(a.get('path'),240),a.get('offset',0))
            elif name=='apply':
                if self.phase!='review':fail('Tutup koneksi dan tinjau perubahan dulu')
                self.result=self.project.apply(self.changes);self.preview_paths=list(self.project.baseline) if self.result.get('verified') else [];self.phase='complete';self.temp.cleanup();self.temp=None;self.project=None
            elif name=='rollback':
                if self.phase!='complete' or not self.result or not self.result.get('backup') or self.result.get('undone'):fail('Tidak ada backup untuk dipulihkan')
                self.stop_preview();self.result=remote_rollback(self.folder,self.result['backup'],confirmed=True)
            elif name=='preview':
                if self.phase!='complete' or not self.result.get('verified') or 'index.html' not in self.preview_paths:fail('Tidak ada hasil web yang bisa dibuka')
                if not self.preview_http:self.preview_http,self.preview_thread,self.preview_url=preview_server(self.folder,self.preview_paths)
            elif name in ('discard','reset'):
                if self.phase not in ('prepared','review','complete','idle'):fail('Hentikan koneksi dulu')
                self.clear()
            elif name=='exit':
                self.exit_requested=True
                if self.stop_event:self.stop_event.set()
            else:fail('Unknown local action')
            return self.status()
    def close(self):
        self.stop_preview()
        if self.stop_event:self.stop_event.set()
        if self.thread and self.thread.is_alive():self.thread.join(timeout=18)
        if self.temp and (not self.thread or not self.thread.is_alive()):self.temp.cleanup()

def preview_server(root,paths):
    """Read-only static preview of selected source, isolated from panel origin."""
    from http.server import BaseHTTPRequestHandler,HTTPServer
    import threading,mimetypes
    from urllib.parse import urlsplit,unquote
    token=secrets.token_urlsafe(24);allowed=set(paths);engine=Engine(root,BASE,False)
    class Handler(BaseHTTPRequestHandler):
        timeout=5
        def log_message(self,*args):pass
        def do_GET(self):
            try:
                if self.headers.get('Host')!=host:fail('Local preview only')
                uri=urlsplit(self.path);prefix='/'+token+'/'
                if not uri.path.startswith(prefix):fail('Invalid preview path')
                label=unquote(uri.path[len(prefix):]) or 'index.html'
                if label not in allowed:fail('File not selected')
                path=remote_project_path(engine,label);raw,txt=engine.data(path);remote_secret_guard(txt)
                ctype=mimetypes.guess_type(str(path))[0] or 'text/plain'
                self.send_response(200);self.send_header('Content-Type',ctype+'; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; form-action 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(raw)
            except (Fail,OSError,ValueError):self.send_error(404)
    http=HTTPServer(('127.0.0.1',0),Handler);host='127.0.0.1:'+str(http.server_port)
    thread=threading.Thread(target=http.serve_forever,kwargs={'poll_interval':.25},daemon=True);thread.start()
    return http,thread,'http://'+host+'/'+token+'/index.html'

def panel_server(panel,port=0):
    from http.server import BaseHTTPRequestHandler,HTTPServer
    import hmac
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        timeout=8
        def log_message(self,*args):pass
        def reply(self,status,body,ctype='application/json; charset=utf-8'):
            data=body.encode();self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':self.reply(404,'{"error":"Not found"}');return
            html=PANEL_HTML.replace('__VERSION__',VERSION)
            if os.environ.get('QPEO_ANDROID_HOME'):
                html=(html.replace('Biarkan Termux berjalan.','Qpeo berjalan di latar belakang.')
                      .replace('Jalankan qpeo-chat untuk membukanya lagi.','Buka aplikasi Qpeo lagi.')
                      .replace('Buka Qpeo dari tautan lokal yang ditampilkan Termux.','Buka aplikasi Qpeo lagi.')
                      .replace('<div class="row"><button id="undo"', '<a class="action wide" href="qpeo://export" style="margin-bottom:12px">Ekspor proyek ZIP</a><div class="row"><button id="undo"'))
            self.reply(200,html,'text/html; charset=utf-8')
        def do_POST(self):
            if self.path!='/control' or self.headers.get('Host')!=host or self.headers.get('Origin')!=origin or not hmac.compare_digest(self.headers.get('X-Qpeo-Local','').encode(),token.encode()):self.reply(403,'{"error":"Akses panel lokal ditolak"}');return
            try:
                lengths=self.headers.get_all('Content-Length',[])
                if len(lengths)!=1 or self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,6}',lengths[0]) or not 1<=int(lengths[0])<=MAX_REQUEST:fail('Invalid request size')
                if self.headers.get('Content-Type','').split(';')[0]!='application/json':fail('JSON required')
                body=json.loads(self.rfile.read(int(lengths[0])));result=panel.action(body);self.reply(200,compact(result))
            except (Fail,OSError,ValueError,TypeError,subprocess.SubprocessError,RecursionError) as ex:self.reply(400,compact({'error':str(ex)[:250]}))
    http=HTTPServer(('127.0.0.1',port),Handler);http.timeout=.5;host='127.0.0.1:'+str(http.server_port);origin='http://'+host
    return http,origin+'/#'+token

def open_local_panel(url):
    print('Qpeo panel siap: '+url,flush=True)
    print('Biarkan Termux berjalan. Jangan bagikan URL panel pribadi.',flush=True)
    opener=shutil.which('termux-open-url')
    if opener:
        try:subprocess.Popen([opener,url],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:pass

def launch_app():
    # One local panel instance per Termux home; a second launch reopens it.
    BASE.mkdir(parents=True,exist_ok=True)
    if BASE.is_symlink():fail('Unsafe runtime directory')
    lockpath=BASE/'panel.lock';sessionpath=BASE/'panel-session.json'
    fd=os.open(lockpath,os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            for _ in range(12):
                try:
                    if sessionpath.is_symlink() or sessionpath.stat().st_size>1024:fail('Unsafe panel session file')
                    url=json.loads(sessionpath.read_text())['url']
                    if re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/#[A-Za-z0-9_-]{40,60}',url):
                        open_local_panel(url);return
                except (OSError,ValueError,KeyError):pass
                time.sleep(.1)
            print('Panel Qpeo sedang berjalan. Buka tab sebelumnya.',flush=True);return
        panel=LocalPanel();http,url=panel_server(panel)
        fd,tmp=tempfile.mkstemp(prefix='.panel-',dir=BASE)
        try:
            with os.fdopen(fd,'w') as f:f.write(compact({'url':url}))
            os.replace(tmp,sessionpath);open_local_panel(url)
            old_signal=signal.getsignal(signal.SIGTERM)
            def terminate(*_):raise KeyboardInterrupt
            signal.signal(signal.SIGTERM,terminate)
            try:
                while not panel.exit_requested:http.handle_request()
            except KeyboardInterrupt:pass
            finally:signal.signal(signal.SIGTERM,old_signal)
        finally:
            panel.close();http.server_close();sessionpath.unlink(missing_ok=True);Path(tmp).unlink(missing_ok=True);print('Qpeo ditutup.',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--workspace',type=Path,default=None); p.add_argument('--trusted-exec',action='store_true',help='Enable shell commands with Termux UID. NOT a sandbox. Trusted code only.'); p.add_argument('--self-test',action='store_true'); p.add_argument('--phone-trial',action='store_true',help='Disposable local action-link trial; no model or production changes'); p.add_argument('--webmcp-trial',action='store_true',help='Disposable browser-native WebMCP test; no production changes'); p.add_argument('--webmcp-workspace',action='store_true',help='Scoped WebMCP project mode; requires explicit project path'); p.add_argument('--remote-trial',action='store_true',help='Disposable authenticated fixture via temporary tunnel'); p.add_argument('--remote-trial-local',action='store_true',help='Offline loopback-only remote trial protocol test'); p.add_argument('--app',action='store_true',help='Launch the local project panel in your browser'); p.add_argument('--chat',action='store_true',help='Use the current ordinary folder or --workspace PATH; no git required'); p.add_argument('--cleanup-trial',action='store_true',help='Locally remove only known echo-drift trial folder after confirmation'); p.add_argument('--scope-mib',type=int,default=64,help='Snapshot disk budget in MiB (default 64, max 512)'); p.add_argument('--read-only',action='store_true',help='Disable staging edits in --chat'); p.add_argument('--remote-project',action='store_true',help='Remote selected-file snapshots with local review'); p.add_argument('--share',action='append',default=[],help='Explicit source file relative to selected project'); p.add_argument('--stage-edits',action='store_true',help='Allow edits to temporary snapshots, requires local approval to apply'); p.add_argument('--remote-rollback',help='Local restore of remote project backup ID'); p.add_argument('--desk',action='store_true',help='Start manual Local Desk on 127.0.0.1 only'); p.add_argument('--desk-links',action='store_true',help='Optional experimental local action links; requires --desk, no shell'); p.add_argument('--port',type=int); p.add_argument('--http',action='store_true',help='Authenticated Streamable HTTP on 127.0.0.1 (read-only by default)'); p.add_argument('--http-write',action='store_true',help='Allow workspace mutations over HTTP'); p.add_argument('--http-compact',action='store_true',help='Expose one budget-limited MCP tool over local HTTP; no shell'); p.add_argument('--http-test',action='store_true',help='Run local HTTP protocol/security tests'); p.add_argument('--context-preview',action='store_true',help='Read context args JSON from stdin; local only'); p.add_argument('--version',action='version',version=VERSION); args=sys.argv[1:]
    if Path(sys.argv[0]).name=='qpeo-chat' and not args:args=['--app']
    if Path(sys.argv[0]).name=='qpeo-chat' and not any(x in args for x in ('--app','--chat','--cleanup-trial','--remote-project','--remote-rollback','--version','--help','-h')):args=['--chat',*args]
    a=p.parse_args(args)
    if a.app:
        if any(x not in ('--app',) for x in args):p.error('--app is a standalone local panel')
        launch_app();return
    if a.cleanup_trial:
        if len(args)!=1:p.error('--cleanup-trial is a standalone local operation')
        try:cleanup_trial()
        except (Fail,OSError,ValueError,EOFError) as ex:
            print('Qpeo: '+str(ex)[:240],file=sys.stderr);sys.exit(1)
        except KeyboardInterrupt:print('Cancelled.',flush=True)
        return
    if a.chat:
        if any((a.remote_project,a.remote_rollback,a.remote_trial,a.remote_trial_local,a.webmcp_workspace,a.webmcp_trial,a.phone_trial,a.http,a.desk,a.desk_links,a.trusted_exec,a.http_write,a.http_compact,a.self_test,a.http_test,a.context_preview,a.stage_edits)):p.error('--chat is standalone; edit staging is default, use --read-only to disable')
        try:
            scope=integer(a.scope_mib,1,512);workspace=chat_project(a.workspace);share=a.share or chat_share(workspace,scope)
            print('Qpeo Chat v'+VERSION+' | Folder: '+str(workspace),flush=True)
            remote_project(workspace,share,not a.read_only,integer(a.port if a.port is not None else 8780,1024,65535),scope)
        except (Fail,OSError,ValueError,EOFError) as ex:
            print('Qpeo Chat: '+str(ex)[:240],file=sys.stderr);sys.exit(1)
        except KeyboardInterrupt:print('Cancelled.',flush=True)
        return
    if a.read_only:p.error('--read-only requires --chat')
    if a.workspace is None:a.workspace=Path.cwd() if a.remote_project or a.remote_rollback else BASE/'workspace'
    if a.remote_project or a.remote_rollback:
        if (a.remote_project and a.remote_rollback) or any((a.remote_trial,a.remote_trial_local,a.webmcp_workspace,a.webmcp_trial,a.phone_trial,a.http,a.desk,a.desk_links,a.trusted_exec,a.http_write,a.http_compact,a.self_test,a.http_test,a.context_preview)):p.error('Remote project mode is standalone')
        if a.remote_rollback:remote_rollback(a.workspace,a.remote_rollback)
        else:remote_project(a.workspace,a.share,a.stage_edits,integer(a.port if a.port is not None else 8780,1024,65535),integer(a.scope_mib,1,512))
        return
    if a.share or a.stage_edits:p.error('--share and --stage-edits require --remote-project')
    if a.remote_trial or a.remote_trial_local:
        if (a.remote_trial and a.remote_trial_local) or any((a.webmcp_workspace,a.webmcp_trial,a.phone_trial,a.http,a.desk,a.desk_links,a.trusted_exec,a.http_write,a.http_compact,a.self_test,a.http_test,a.context_preview)):p.error('Remote trial is standalone')
        remote_trial(integer(a.port if a.port is not None else 8780,1024,65535),a.remote_trial_local);return
    if a.webmcp_workspace:
        if any((a.webmcp_trial,a.phone_trial,a.http,a.desk,a.desk_links,a.trusted_exec,a.http_write,a.http_compact,a.self_test,a.http_test,a.context_preview)):p.error('--webmcp-workspace is standalone')
        webmcp_workspace(a.workspace,integer(a.port if a.port is not None else 8770,1024,65535));return
    if a.webmcp_trial:
        if any((a.phone_trial,a.http,a.desk,a.desk_links,a.trusted_exec,a.http_write,a.http_compact,a.self_test,a.http_test,a.context_preview)):p.error('--webmcp-trial is standalone')
        webmcp_trial(integer(a.port if a.port is not None else 8770,1024,65535));return
    if a.phone_trial:
        if any((a.http,a.desk,a.desk_links,a.trusted_exec,a.http_write,a.http_compact,a.self_test,a.http_test,a.context_preview)):p.error('--phone-trial is standalone')
        phone_trial(integer(a.port if a.port is not None else 8769,1024,65535));return
    if a.self_test: selftest(); http_selftest(); return
    if a.http_test: http_selftest(); return
    if a.http and a.desk: p.error('Choose --http or --desk')
    if a.desk_links and (not a.desk or a.trusted_exec):p.error('--desk-links requires --desk and disallows shell')
    if a.http_write and not a.http: p.error('--http-write requires --http')
    if a.http_compact and (not a.http or a.trusted_exec): p.error('--http-compact requires --http and disallows shell')
    if a.http and a.trusted_exec and not a.http_write: p.error('HTTP shell requires --http-write too')
    e=Engine(a.workspace,BASE,a.trusted_exec)
    if a.context_preview:
        try:
            raw=sys.stdin.buffer.read(8193)
            if len(raw)>8192:fail('Preview too large')
            args=json.loads(raw)
            with e.lock():result=e.invoke('context',args)
            print(compact(result))
        except (Fail,OSError,ValueError,TypeError) as ex:
            print(compact({'error':str(ex)[:300]}));sys.exit(1)
        return
    if a.http: serve_http(e,integer(a.port if a.port is not None else 8766,1024,65535),a.http_write,a.http_compact)
    elif a.desk: desk(e,integer(a.port if a.port is not None else 8765,1024,65535),a.desk_links)
    else: Server(e).serve()
if __name__=='__main__': main()
