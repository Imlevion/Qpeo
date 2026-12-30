#!/usr/bin/env python3
"""Trusted local Linux execution companion. Never bind outside loopback."""
import argparse,base64,hashlib,hmac,json,os,platform,re,secrets,shutil,signal,stat,subprocess,tempfile,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

CHUNK=48*1024
MAX_INPUT=68*1024*1024
MAX_FILE=16*1024*1024
MAX_OUTPUT=8*1024*1024
ID=re.compile(r"[0-9a-f]{16,32}")
def validate_path(path):
    if not isinstance(path,str) or not 1<=len(path)<=240 or "\\" in path or any(not p or p.startswith(".") or not p.isprintable() or re.search(r"(?i)(credential|secret|password|token|private[_-]?key)",p) for p in path.split("/")):raise ValueError("Invalid path")
    return path
def check_id(s):
    if not isinstance(s,str) or not ID.fullmatch(s):raise ValueError("Invalid session identifier")
    return s
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bounded_file(root,name,limit):
    candidate=root/validate_path(name)
    if candidate.resolve()!=candidate or not candidate.is_relative_to(root):raise ValueError("Linked output forbidden")
    fd=os.open(candidate,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or not 0<s.st_size<=limit:raise ValueError("Invalid output file")
        data=f.read(limit+1)
    if len(data)>limit:raise ValueError("Output too large")
    return data
def kill(proc):
    if proc:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        try:proc.wait(timeout=3)
        except subprocess.TimeoutExpired:pass

class Session:
    def __init__(self,root):
        self.root=root; self.project=root/"project";self.outputs=root/"outputs";self.renders=root/"renders"
        for p in (self.project,self.outputs,self.renders):p.mkdir(parents=True)
        self.files={};self.total=0;self.proc=None;self.display=None;self.log=None;self.deadline=0;self.outputs_expected=[];self.result=None;self.export={};self.sequence=0;self.last=time.monotonic()
    def terminate(self):
        kill(self.proc);kill(self.display)
        if self.log:self.log.close();self.log=None
    def close(self):self.terminate();shutil.rmtree(self.root,ignore_errors=True)
    def env(self):
        e={k:v for k,v in os.environ.items() if k in ("PATH","HOME","LANG","LC_ALL","LD_LIBRARY_PATH","XDG_RUNTIME_DIR","TMPDIR")}
        e.update(QPEO_PROJECT=str(self.project),QPEO_OUTPUT_DIR=str(self.outputs),QPEO_RENDER_DIR=str(self.renders),QPEO_VISUAL_STATE=str(self.root/"visual-state.json"))
        return e
    def result_files(self,names):
        if not isinstance(names,list) or len(names)>8 or len(set(names))!=len(names):raise ValueError("Invalid output list")
        out={};total=0
        for name in names:
            data=bounded_file(self.outputs,name,MAX_OUTPUT);total+=len(data)
            if total>16*1024*1024:raise ValueError("Output budget exceeded")
            out[name]=data
        self.export=out
        return [{"name":n,"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()} for n,b in out.items()]
    def log_tail(self):
        p=self.root/"run.log"
        if not p.exists():return ""
        with p.open("rb") as f:f.seek(max(0,p.stat().st_size-12000));return f.read(12000).decode("utf-8","replace")
    def start(self,script,seconds,visual=False,width=720,height=480):
        if self.proc is not None or any(not r["done"] for r in self.files.values()):raise ValueError("Session not ready")
        if not isinstance(script,str) or not script.strip() or len(script.encode())>48000 or "\x00" in script:raise ValueError("Invalid script")
        if type(seconds) is not int or not 10<=seconds<=900:raise ValueError("Invalid duration")
        env=self.env()
        if visual:
            if not all(shutil.which(x) for x in ("Xvfb","ffmpeg","xdotool","xauth")):raise ValueError("Xvfb, ffmpeg and xdotool required")
            if any(type(x) is not int or not 320<=x<=900 for x in (width,height)):raise ValueError("Invalid dimensions")
            self.authority=self.root/"xauthority";self.authority.touch(mode=0o600);cookie=secrets.token_hex(16)
            subprocess.run(["xauth","-f",str(self.authority),"add",":0",".",cookie],check=True,capture_output=True,timeout=3)
            read,write=os.pipe();self.display=subprocess.Popen(["Xvfb","-displayfd",str(write),"-screen","0",f"{width}x{height}x24","-nolisten","tcp","-auth",str(self.authority)],pass_fds=(write,),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);os.close(write)
            try:
                import select
                if not select.select([read],[],[],8)[0]:raise ValueError("Virtual display startup timed out")
                n=os.read(read,16).decode().strip()
                if not n.isdigit():raise ValueError("Virtual display unavailable")
            finally:os.close(read)
            self.display_name=":"+n;self.width=width;self.height=height
            subprocess.run(["xauth","-f",str(self.authority),"add",self.display_name,".",cookie],check=True,capture_output=True,timeout=3)
            env["DISPLAY"]=self.display_name;env["XAUTHORITY"]=str(self.authority);env["LIBGL_ALWAYS_SOFTWARE"]="1"
        self.log=(self.root/"run.log").open("wb")
        self.proc=subprocess.Popen(["bash","-c",script],cwd=self.project,env=env,stdout=self.log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
        self.deadline=time.monotonic()+seconds
    def frame(self):
        if not self.display or self.display.poll() is not None:raise ValueError("Display closed")
        for q in (8,14,22,30):
            b=subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","x11grab","-video_size",f"{self.width}x{self.height}","-i",self.display_name,"-frames:v","1","-vf","scale=480:-2","-q:v",str(q),"-f","image2pipe","-vcodec","mjpeg","pipe:1"],capture_output=True,timeout=6,env={**self.env(),"XAUTHORITY":str(self.authority)})
            if b.returncode==0 and 4<len(b.stdout)<=42000 and b.stdout.startswith(b"\xff\xd8") and b.stdout.endswith(b"\xff\xd9"):
                self.sequence+=1
                state={}
                try:
                    state=json.loads(bounded_file(self.root,"visual-state.json",8192))
                    if not isinstance(state,dict):state={}
                except (OSError,ValueError):pass
                return {"phase":"running","sequence":self.sequence,"width":self.width,"height":self.height,"frame_width":480,"frame_height":round(self.height*480/self.width/2)*2,"input_coordinates":"display pixels, scale from frame size","frame":base64.b64encode(b.stdout).decode(),"project_state":state,"console":self.log_tail()[-2000:],"captured_monotonic":time.monotonic()}
        raise ValueError("Display capture failed")
    def input(self,a):
        if not self.display or self.display.poll() is not None:raise ValueError("Display closed")
        env=self.env();env["DISPLAY"]=self.display_name;env["XAUTHORITY"]=str(self.authority)
        def run(*args):subprocess.run(["xdotool",*map(str,args)],env=env,check=True,timeout=3,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def point(x,y):
            if type(x) not in (int,float) or type(y) not in (int,float) or not 0<=x<self.width or not 0<=y<self.height:raise ValueError("Input out of bounds")
            return int(x),int(y)
        action=a.get("action")
        if action=="tap":run("mousemove",*point(a["x"],a["y"]),"click","1")
        elif action=="swipe":
            start=point(a["x"],a["y"]);end=point(a["end_x"],a["end_y"])
            run("mousemove",*start,"mousedown","1")
            try:run("mousemove",*end)
            finally:run("mouseup","1")
        elif action=="key":
            name=a.get("key");keys={"ArrowLeft":"Left","ArrowRight":"Right","ArrowUp":"Up","ArrowDown":"Down","Enter":"Return","Space":"space","Escape":"Escape","Tab":"Tab"}
            if not isinstance(name,str) or (name not in keys and not re.fullmatch("[a-z]",name)):raise ValueError("Invalid key")
            hold=a.get("hold_ms",100)
            if type(hold) is not int or not 20<=hold<=1000:raise ValueError("Invalid key duration")
            key=keys.get(name,name);run("keydown",key)
            try:time.sleep(hold/1000)
            finally:run("keyup",key)
        else:raise ValueError("Invalid input")
        return {"accepted":True}

class Runner:
    def __init__(self,root):self.root=Path(root).resolve();self.root.mkdir(mode=0o700,parents=True,exist_ok=True);self.lock=threading.RLock();self.sessions={}
    def sweep(self):
        with self.lock:
            now=time.monotonic()
            for k,s in list(self.sessions.items()):
                if (s.deadline and now>s.deadline+30) or now-s.last>300:
                    s.close();del self.sessions[k]
    def call(self,a):
        op=a.get("op")
        with self.lock:
            if op=="capabilities":return {"protocol":"qpeo-native-v1","architecture":platform.machine(),"system":platform.system(),"execution":bool(shutil.which("bash")),"display":all(shutil.which(x) for x in ("Xvfb","ffmpeg","xdotool","xauth")),"installed":{x:bool(shutil.which(x)) for x in ("python3","bash","blender","godot","godot4","ffmpeg","gcc","node","libreoffice","Xvfb","xdotool")},"trusted_execution":True}
            wid=check_id(a.get("workspace"));jid=check_id(a.get("job"));key=(wid,jid)
            if op=="begin":
                if key in self.sessions or len(self.sessions)>=4:raise ValueError("Session capacity")
                s=Session(Path(tempfile.mkdtemp(prefix="session-",dir=self.root)));self.sessions[key]=s;return {"ok":True}
            if op=="close_workspace":
                for k,s in list(self.sessions.items()):
                    if k[0]==wid:s.close();del self.sessions[k]
                return {"ok":True}
            if op=="release":
                s=self.sessions.pop(key,None)
                if s:s.close()
                return {"ok":True}
            s=self.sessions.get(key)
            if not s:raise ValueError("Unknown session")
            s.last=time.monotonic()
            if op=="put":
                if s.proc:raise ValueError("Session started")
                name=validate_path(a.get("path"));offset=a.get("offset");size=a.get("size");sha=a.get("sha256")
                if type(offset) is not int or type(size) is not int or not 0<=size<=MAX_FILE or not re.fullmatch("[a-f0-9]{64}",str(sha)):raise ValueError("Invalid file metadata")
                data=base64.b64decode(a.get("data",""),validate=True)
                if len(data)>CHUNK or offset<0 or offset+len(data)>size or (not data and size):raise ValueError("Invalid chunk")
                p=s.project/name
                if name not in s.files:
                    if offset or s.total+size>MAX_INPUT or len(s.files)>=1128:raise ValueError("Input limit")
                    p.parent.mkdir(parents=True,exist_ok=True);s.files[name]={"size":size,"sha":sha,"offset":0,"done":False};s.total+=size
                r=s.files[name]
                if r["done"] or (r["size"],r["sha"],r["offset"])!=(size,sha,offset):raise ValueError("Input ordering")
                with p.open("xb" if offset==0 else "ab") as f:f.write(data)
                r["offset"]+=len(data)
                if r["offset"]==size:
                    if digest(p)!=sha:raise ValueError("Input checksum failed")
                    r["done"]=True
                return {"offset":r["offset"]}
            if op in ("start","visual_open"):
                s.outputs_expected=a.get("outputs",[]);s.start(a.get("script"),a.get("seconds"),op=="visual_open",a.get("width",720),a.get("height",480));return {"pending":True}
            if op=="cancel":s.terminate();return {"ok":True}
            if op=="poll":
                if not s.proc:raise ValueError("Not started")
                if s.proc.poll() is None:
                    if time.monotonic()>s.deadline:kill(s.proc)
                    else:return {"pending":True}
                if s.result is None:
                    rc=s.proc.returncode;s.result={"exit_code":rc,"output":s.log_tail(),"artifacts":s.result_files(s.outputs_expected) if rc==0 else []}
                return s.result
            if op=="status":return {"phase":"running" if s.display and s.display.poll() is None else "closed","process_exit":s.proc.poll() if s.proc else None,"sequence":s.sequence}
            if op=="observe":return s.frame()
            if op=="input":return s.input(a)
            if op=="export":return {"artifacts":s.result_files(a.get("outputs"))}
            if op=="read":
                data=s.export.get(a.get("name"));offset=a.get("offset")
                if data is None or type(offset) is not int or not 0<=offset<len(data):raise ValueError("Unknown output chunk")
                return {"data":base64.b64encode(data[offset:offset+CHUNK]).decode()}
            raise ValueError("Unknown operation")

def serve(root,port=38741,token=None):
    token=token or secrets.token_urlsafe(32);runner=Runner(root);seen={};auth_lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            try:
                if self.path!="/v1":self.send_error(403);return
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=100000:raise ValueError("Invalid request size")
                raw=self.rfile.read(size);nonce=self.headers.get("X-Qpeo-Nonce","");stamp=self.headers.get("X-Qpeo-Time","");proof=self.headers.get("X-Qpeo-Proof","")
                if not re.fullmatch("[a-f0-9]{32}",nonce) or not re.fullmatch("[0-9]{1,12}",stamp) or abs(time.time()-int(stamp))>60 or not hmac.compare_digest(proof,hmac.new(token.encode(),(stamp+"."+nonce+".").encode()+raw,hashlib.sha256).hexdigest()):self.send_error(403);return
                with auth_lock:
                    now=time.time()
                    for n,t in list(seen.items()):
                        if now-t>120:seen.pop(n,None)
                    if nonce in seen or len(seen)>=8192:self.send_error(403);return
                    seen[nonce]=now
                data=json.loads(raw);reply=runner.call(data)
            except Exception as e:
                if "nonce" not in locals():self.send_error(400);return
                reply={"error":str(e)[:180]}
            raw=json.dumps(reply,separators=(",",":")).encode();self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.send_header("X-Qpeo-Proof",hmac.new(token.encode(),(nonce+".response.").encode()+raw,hashlib.sha256).hexdigest());self.end_headers();self.wfile.write(raw)
        def setup(self):
            super().setup();self.connection.settimeout(15)
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    def reap():
        while True:
            time.sleep(5);runner.sweep()
    threading.Thread(target=reap,daemon=True).start()
    print("Qpeo local companion pairing key:",token,flush=True);print("Listening on 127.0.0.1 only",flush=True)
    try:server.serve_forever()
    finally:
        server.server_close()
        for s in runner.sessions.values():s.close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default=str(Path.home()/".qpeo-companion"));p.add_argument("--port",type=int,default=38741);args=p.parse_args();serve(args.root,args.port)
