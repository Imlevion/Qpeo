#!/usr/bin/env python3
"""Trusted local Linux execution companion. Never bind outside loopback."""
import select,argparse,base64,hashlib,hmac,io,json,os,platform,re,secrets,shutil,signal,stat,subprocess,sys,tempfile,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

CHUNK=48*1024
MAX_INPUT=260*1024*1024
MAX_FILE=128*1024*1024
MAX_OUTPUT=128*1024*1024
MAX_OUTPUT_TOTAL=256*1024*1024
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

def graphics_probe(env,profile="software"):
    """Report actual GLX renderer, not a GPU claim inferred from installation."""
    result={"requested_profile":profile,"status":"unavailable","hardware_accelerated":None,"bridge_verified":False}
    # VirGL's GLX info path can fail with X_GetImage BadMatch even when
    # ordinary GL windows work. Probe a real, running GL window instead.
    if profile=="virgl":
        binary=shutil.which("glxgears",path="/usr/bin:/bin")
        stdbuf=shutil.which("stdbuf",path="/usr/bin:/bin")
        if not binary or not stdbuf:return {**result,"reason":"GL window probe not installed"}
        try:
            r=subprocess.run([stdbuf,"-oL",binary,"-info","-geometry","128x128+0+0"],env=env,timeout=9,capture_output=True,text=True)
            return {**result,"reason":"GL window exited prematurely","diagnostic":r.stderr[-400:].strip()}
        except subprocess.TimeoutExpired as e:
            # subprocess.run kills and reaps the probe on timeout; a running
            # window must also have emitted its actual OpenGL identity.
            output=(e.stdout or b"").decode("utf-8","replace")
            diagnostic=(e.stderr or b"").decode("utf-8","replace")
            if diagnostic.strip():result["diagnostic"]=diagnostic[-400:].strip()
        except OSError:return {**result,"reason":"GL window probe unavailable"}
        keys={"GL_RENDERER":"renderer","GL_VENDOR":"vendor","GL_VERSION":"version"}
        separator="="
    else:
        binary=shutil.which("glxinfo",path="/usr/bin:/bin")
        if not binary:return {**result,"reason":"glxinfo not installed"}
        try:
            r=subprocess.run([binary,"-B"],env=env,timeout=6,capture_output=True,text=True)
            if r.returncode:return {**result,"reason":"GLX probe failed","diagnostic":r.stderr[-400:].strip()}
            if r.stderr.strip():result["diagnostic"]=r.stderr[-400:].strip()
            output=r.stdout
        except (OSError,subprocess.TimeoutExpired):return {**result,"reason":"GLX probe unavailable"}
        keys={"OpenGL renderer string":"renderer","OpenGL vendor string":"vendor","OpenGL version string":"version"}
        separator=":"
    for line in output.splitlines():
        key,sep,value=line.partition(separator)
        if sep and key.strip() in keys:result[keys[key.strip()]]=value.strip()[:240]
    if "renderer" not in result:result["reason"]="GL renderer identity not emitted before probe deadline"
    if "renderer" in result:
        result["status"]="verified"
        result["bridge_verified"]=profile=="virgl" and "virgl" in result["renderer"].casefold()
        # LIBGL_ALWAYS_SOFTWARE explicitly requests software. Never infer
        # hardware acceleration from an unrecognized driver string.
        result["hardware_accelerated"]=False if re.search(r"llvmpipe|softpipe|swrast|software",result["renderer"],re.I) else None
    return result

TOOLS=Path(__file__).resolve().parent
if (TOOLS/"tools").is_dir():TOOLS=TOOLS/"tools"
def tools_env(env):
    env["QPEO_TOOLS"]=str(TOOLS)
    # Blender 3.4 with --factory-startup may skip extra startup folders.
    # Only the distro executable gets a launcher, never a custom Blender.
    shim=TOOLS/"blender_compat/bin"
    if (shutil.which("blender",path=env["PATH"])=="/usr/bin/blender"
            and Path("/etc/debian_version").is_file() and not Path("/usr/share/blender/scripts/addons_core").is_dir()
            and os.access(shim/"blender",os.X_OK)):
        env["PATH"]=str(shim)+os.pathsep+env["PATH"]
    env["PATH"]=str(TOOLS/"oidn/bin")+":"+env["PATH"]
    return env

def package_env(packages):
    return tools_env(dict(os.environ,PATH=str(packages/"venv/bin")+":"+str(packages/"bin")+":"+os.environ["PATH"]))

def probe_environment(packages):
    env=package_env(packages)
    deadline=time.monotonic()+23
    def probe(*cmd):
        try:
            r=subprocess.run(cmd,env=env,timeout=max(.1,min(13,deadline-time.monotonic())),
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,errors="replace")
            return r.stdout
        except (OSError,subprocess.TimeoutExpired):return ""
    modules=("numpy","PIL","cv2","scipy")
    found=probe("python3","-c","import importlib.util as u,json;print(json.dumps({m:bool(u.find_spec(m)) for m in "+repr(modules)+"}))")
    try:python=json.loads(found)
    except ValueError:python=None
    blender=probe("blender","-b","-t","1","--factory-startup","--disable-autoexec","--python-expr",
        "import bpy,json;print('QPEO_VERSION',bpy.app.version_string);"
        "o=bpy.app.build_options;print('QPEO_FEATURES',json.dumps({k:getattr(o,k) for k in dir(o) if not k.startswith('_') and type(getattr(o,k))==bool}));"
        "import _cycles;print('QPEO_OIDN',getattr(_cycles,'with_openimagedenoise',None))")
    oidn=re.search(r"QPEO_OIDN (True|False)",blender)
    version=re.search(r"QPEO_VERSION (.*)",blender)
    opts=re.search(r"QPEO_FEATURES (\{.*\})",blender)
    features=json.loads(opts[1]) if opts else {}
    ff=probe("ffmpeg","-version").split()
    enc=probe("ffmpeg","-hide_banner","-encoders") if ff else ""
    filters=probe("ffmpeg","-hide_banner","-filters") if ff else ""
    def support(raw,names):
        if not raw:return None
        return {k:bool(re.search(r"(?m)^\s*\S+\s+"+k+r"\s",raw)) for k in names.split()}
    devices=probe("oidnDenoise","--list_devices")
    inventory={kind:set(re.findall(r"(?m)^\s*\S+\s+([a-zA-Z0-9_-]+)\s",raw)) if raw else None
               for kind,raw in (("encoder",enc),("filter",filters))}
    paths={k:shutil.which(k,path=env["PATH"]) for k in ("godot","godot4","godot3","godot3-server","magick","convert","ffprobe","gcc","node","python3","libreoffice")}
    return dict(_inventory=inventory,arch=platform.machine(),cores=os.cpu_count(),python=python,commands={k:v for k,v in paths.items() if v},
        blender=version[1] if version else None,oidn_native=oidn[1]=="True" if oidn else None,
        blender_build={str(flag).lower():[k for k,v in features.items() if v==flag] for flag in (True,False)} if opts else None,
        oidn_cpu_cli=bool(re.search(r"CPU",devices,re.I)) if devices else (False if not shutil.which("oidnDenoise",path=env["PATH"]) else None),
        ffmpeg=ff[2] if len(ff)>2 else None,encoders=support(enc,"libx264 libx265 libvpx-vp9 libaom-av1 aac libopus"),
        filters=support(filters,"hqdn3d nlmeans minterpolate zscale loudnorm alimiter amix"),
        audio="PulseAudio installed" if all(shutil.which(x) for x in ("pulseaudio","parec","pactl")) else "FIFO only. For native app playback install via apt: pulseaudio pulseaudio-utils libasound2-plugins",
        apt="Debian /usr/bin/python3: apt-get install -y python3-numpy python3-pil python3-opencv python3-scipy procps (select missing packages)",
        usage="null=unknown. env_snapshot checks=[cmd:name,py:module,blender:feature,encoder:name,filter:name,deb:package]. Presence is not feature parity. Prefer Cycles OIDN then CPU CLI. $QPEO_TOOLS has qpeo_denoise.render, qpeo_vfx.demo and qpeo_sfx.mix (8 CC0 samples).")

def selected_features(info,checks,packages):
    if not isinstance(checks,list) or not 1<=len(checks)<=32:raise ValueError("Choose 1-32 feature checks")
    result={};env=package_env(packages)
    modules=[];debs=[]
    for key in checks:
        if not isinstance(key,str) or not re.fullmatch(r"(cmd|py|deb|blender|encoder|filter):[A-Za-z0-9_][A-Za-z0-9._+-]{0,70}",key):
            raise ValueError("Expected cmd:, py:, deb:, blender:, encoder: or filter: and a name")
        kind,name=key.split(":")
        result[key]=None
        if kind=="cmd":result[key]=bool(shutil.which(name,path=env["PATH"]))
        elif kind=="py":
            if not name.isidentifier():raise ValueError("Choose top-level Python modules")
            modules.append(name)
        elif kind=="deb":debs.append(name)
        elif kind=="blender":
            if name=="oidn":result[key]=info["oidn_native"]
            elif name=="oidn_cli":result[key]=info["oidn_cpu_cli"]
            else:
                for value,names in (info["blender_build"] or {}).items():
                    if name in names:result[key]=value=="true"
        else:
            known=info["_inventory"][kind]
            if known is not None:result[key]=name in known
    if modules:
        try:
            raw=subprocess.check_output(["python3","-c","import json,importlib.util as u,sys;print(json.dumps([bool(u.find_spec(x)) for x in sys.argv[1:]]))",*modules],
                timeout=3,env=env,stderr=subprocess.DEVNULL)
            for name,value in zip(modules,json.loads(raw)):result["py:"+name]=value
        except (ValueError,OSError,subprocess.SubprocessError):pass
    if debs and Path('/var/lib/dpkg/status').is_file():
        try:
            rows=subprocess.run(["dpkg-query","-W","-f=${Package}\t${Status}\t${Version}\n",*debs],
                timeout=3,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            if rows.returncode in (0,1):
                installed={k:v for k,state,v in (line.split("\t") for line in rows.stdout.splitlines()) if state.endswith(" ok installed")}
                for name in debs:result["deb:"+name]=installed.get(name,False)
        except (ValueError,OSError,subprocess.SubprocessError):pass
    return {"checks":result,"unknown":[k for k,v in result.items() if v is None],"missing":[k for k,v in result.items() if v is False]}

class Session:
    def __init__(self,root,packages):
        self.packages=packages;self.root=root; self.project=root/"project";self.outputs=root/"outputs";self.renders=root/"renders"
        for p in (self.project,self.outputs,self.renders):p.mkdir(parents=True)
        self.pulse=self.monitor=self.pulse_dir=None
        self.audio_fd=None
        self.audio_buffer=bytearray()
        self.audio_lock=threading.Lock()
        self.audio_stop=threading.Event()
        self.files={};self.total=0;self.proc=None;self.display=None;self.capture=None;self.frame_cv=threading.Condition();self.latest=None;self.last_delivered=0;self.log=None;self.deadline=0;self.outputs_expected=[];self.result=None;self.export={};self.sequence=0;self.last=time.monotonic()
    def stop_pulse(self):
        for proc in (self.monitor,self.pulse):
            if proc:
                if proc.poll() is None:kill(proc)
                if proc.stdout:proc.stdout.close()
        self.monitor=self.pulse=None
        if self.pulse_dir:self.pulse_dir.cleanup();self.pulse_dir=None
    def pulse_start(self,env):
        # A private playback-only server. No hardware discovery, network
        # listener, microphone, shared user daemon or machine-wide config.
        if not all(shutil.which(x) for x in ("pulseaudio","parec","pactl")):return
        try:
            self.pulse_dir=tempfile.TemporaryDirectory(prefix="qa")
            root=Path(self.pulse_dir.name)
            sock=root/"s"
            cookie=root/"cookie"
            cookie.write_bytes(os.urandom(256))
            settings=dict(PULSE_RUNTIME_PATH=str(root),PULSE_STATE_PATH=str(root),
                PULSE_COOKIE=str(cookie),PULSE_SERVER="unix:"+str(sock),PULSE_SINK="preview")
            args=["pulseaudio","-n","--daemonize=no","--use-pid-file=no","--exit-idle-time=-1",
                "--disable-shm=yes","--realtime=no","--high-priority=no",
                "-L","module-null-sink sink_name=preview format=s16le rate=24000 channels=1",
                "-L",f"module-native-protocol-unix socket={sock} auth-cookie={cookie}"]
            self.pulse_env={**env,**settings}
            log=sys.stderr if os.environ.get("QPEO_AUDIO_TEST") else subprocess.DEVNULL
            self.pulse=subprocess.Popen(args,env=self.pulse_env,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=log,start_new_session=True)
            limit=time.monotonic()+2
            while not sock.exists():
                if self.pulse.poll() is not None or time.monotonic()>limit:raise OSError()
                time.sleep(.02)
            subprocess.run(["pactl","info"],env=self.pulse_env,check=True,timeout=2,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if list(Path("/usr/lib").glob("*/alsa-lib/libasound_module_pcm_pulse.so")):
                conf=root/"alsa.conf"
                conf.write_text('</usr/share/alsa/alsa.conf>\npcm.!default { type pulse }\nctl.!default { type pulse }\n')
                settings["ALSA_CONFIG_PATH"]=str(conf)
            env.update(settings)
        except (OSError,subprocess.SubprocessError):
            self.stop_pulse()
    def audio_route(self):
        if self.pulse and self.pulse.poll() is None:return "PulseAudio + FIFO"
        return "FIFO" if self.audio_fd is not None else "unavailable"
    def pulse_read(self):
        # Begin pulling the sink monitor only when the owner enables playback.
        if not self.pulse or self.pulse.poll() is not None:return b""
        if not self.monitor or self.monitor.poll() is not None:
            if self.monitor:self.monitor.stdout.close()
            self.monitor=subprocess.Popen(["parec","-d","preview.monitor","--raw","--format=s16le",
                "--channels=1","--rate=24000","--latency-msec=40"],env=self.pulse_env,
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr if os.environ.get("QPEO_AUDIO_TEST") else subprocess.DEVNULL,start_new_session=True)
            os.set_blocking(self.monitor.stdout.fileno(),False)
        self.monitor_last=time.monotonic()
        return (os.read(self.monitor.stdout.fileno(),65536) if select.select([self.monitor.stdout],[],[],0)[0] else b"")[-9600:]
    def audio_start(self,env):
        # A private FIFO, drained even when the Android viewer is muted.
        # 24 kHz mono signed 16-bit PCM. Keep only the most recent 200 ms.
        pipe=self.root/"preview.pcm"
        try:
            os.mkfifo(pipe,0o600)
            fd=os.open(pipe,os.O_RDWR|os.O_NONBLOCK|os.O_NOFOLLOW)
        except OSError:return
        self.audio_fd=fd
        env["QPEO_AUDIO_FIFO"]=str(pipe)
        self.pulse_start(env)
        def drain():
            try:
                while not self.audio_stop.is_set():
                    if not select.select([fd],[],[],.15)[0]:continue
                    chunk=os.read(fd,16384)
                    with self.audio_lock:
                        self.audio_buffer.extend(chunk)
                        del self.audio_buffer[:max(0,len(self.audio_buffer)//2-4800)*2]
            finally:os.close(fd)
        threading.Thread(target=drain,daemon=True).start()
    def audio_read(self):
        if self.audio_fd is None or self.audio_stop.is_set():raise ValueError("No native audio pipe")
        with self.audio_lock:
            size=len(self.audio_buffer)//2*2
            raw=self.audio_buffer[:size]
            del self.audio_buffer[:size]
        try:system=self.pulse_read()
        except OSError:system=b""
        return {"pcm":base64.b64encode(raw or system).decode()}
    def terminate(self):
        self.audio_stop.set()
        self.stop_pulse()
        kill(self.proc);kill(self.capture);kill(self.display)
        if self.log:self.log.close();self.log=None
    def close(self):self.terminate();shutil.rmtree(self.root,ignore_errors=True)
    def env(self):
        e={k:v for k,v in os.environ.items() if k in ("PATH","HOME","LANG","LC_ALL","LD_LIBRARY_PATH","XDG_RUNTIME_DIR","TMPDIR")}
        e["PATH"]=str(self.packages/"venv/bin")+os.pathsep+str(self.packages/"bin")+os.pathsep+e.get("PATH","/usr/bin:/bin")
        e["QPEO_PACKAGE_DIR"]=str(self.packages)
        e.update(QPEO_PROJECT=str(self.project),QPEO_OUTPUT_DIR=str(self.outputs),QPEO_RENDER_DIR=str(self.renders),QPEO_VISUAL_STATE=str(self.root/"visual-state.json"))
        return tools_env(e)
    def collect_videos(self):
        # Only previously unstaged videos from this disposable job. Never walk
        # the user's project tree, private directories, links or input assets.
        locations={}
        count=0
        for root in (self.outputs,self.renders,self.project):
            if root.resolve()!=root:raise ValueError("Unsafe render directory")
            todo=[root]
            while todo:
                directory=todo.pop()
                with os.scandir(directory) as entries:
                    for entry in entries:
                        count+=1
                        if count>10000:
                            self.video_warning=True
                            return locations
                        path=Path(entry.path)
                        name=path.relative_to(root).as_posix()
                        if entry.is_symlink() or entry.name.startswith(".") or entry.name in {"node_modules","__pycache__","venv","vendor","site-packages","target","coverage","build","dist"}:continue
                        if entry.is_dir(follow_symlinks=False):
                            if len(path.relative_to(root).parts)<10:todo.append(path)
                            continue
                        if path.suffix.lower() not in {".mp4",".webm"} or not entry.is_file(follow_symlinks=False):continue
                        if root==self.project and name in self.files:continue
                        if len(name)>180 or re.search(r"(?i)auth[.]json",name):continue
                        try:validate_path(name)
                        except ValueError:continue
                        if entry.stat(follow_symlinks=False).st_nlink!=1 or not entry.stat().st_size:continue
                        locations.setdefault(name,path)
        return locations
    def finished_files(self):
        names=list(self.outputs_expected)
        locations={}
        self.video_warning=False
        if getattr(self,"collect_video",False):
            try:locations=self.collect_videos()
            except (OSError,ValueError):self.video_warning=True
            total=sum(locations.get(n,self.outputs/n).lstat().st_size for n in names)
            for name in sorted(locations):
                if name in names:continue
                try:size=locations[name].lstat().st_size
                except OSError:
                    self.video_warning=True
                    continue
                if len(names)>=8 or size>MAX_OUTPUT or total+size>MAX_OUTPUT_TOTAL:
                    self.video_warning=True
                    continue
                total+=size
                names.append(name)
        return self.result_files(names,locations)
    def result_files(self,names,locations=None):
        if not isinstance(names,list) or len(names)>8 or len(set(names))!=len(names):raise ValueError("Invalid output list")
        out={};total=0
        for name in names:
            candidate=(locations or {}).get(name,self.outputs/validate_path(name))
            if candidate.resolve()!=candidate or not any(candidate.is_relative_to(base) for base in (self.outputs,self.project,self.renders)):raise ValueError("Linked output forbidden")
            fd=os.open(candidate,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,"rb") as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or not 0<st.st_size<=MAX_OUTPUT:raise ValueError("Invalid output file")
                total+=st.st_size
                if total>MAX_OUTPUT_TOTAL:raise ValueError("Output budget exceeded")
                h=hashlib.sha256();count=0
                while block:=f.read(65536):
                    count+=len(block)
                    if count>st.st_size:raise ValueError("Output changed while hashing")
                    h.update(block)
                if count!=st.st_size:raise ValueError("Output changed while hashing")
                out[name]=(candidate,st.st_size,h.hexdigest())
        self.export=out
        return [{"name":n,"bytes":v[1],"sha256":v[2]} for n,v in out.items()]
    def render_frame(self,sequence=False):
        # A local viewer may follow Blender frame0001.png etc. MCP final
        # delivery always uses only the declared exact path.
        if not getattr(self,"frame_name",None):return None
        try:
            name=self.frame_name;latest=-1
            if sequence and name=="frame.png" and self.renders.resolve()==self.renders:
                with os.scandir(self.renders) as files:
                    for entry in files:
                        if not re.fullmatch(r"frame(?:[_-]?\d{1,10})?\.(?:png|jpe?g|webp)",entry.name,re.I):continue
                        if not entry.is_file(follow_symlinks=False):continue
                        stamp=entry.stat(follow_symlinks=False).st_mtime_ns
                        if stamp>latest:latest=stamp;name=entry.name
                if latest!=-1 and getattr(self,"peek_key",None)==(name,latest):return self.peek_frame
            data=bounded_file(self.renders,name,16*1024*1024)
            from PIL import Image
            with Image.open(io.BytesIO(data)) as image:
                if image.width*image.height>25_000_000:return None
                image.thumbnail((640,640))
                for quality in (80,65,45,30):
                    out=io.BytesIO();image.convert("RGB").save(out,"JPEG",quality=quality)
                    if len(out.getvalue())<=42000:
                        encoded=base64.b64encode(out.getvalue()).decode()
                        if sequence and latest!=-1:
                            self.peek_key=(name,latest);self.peek_frame=encoded
                        return encoded
        except (ImportError,OSError,ValueError):
            # A sequential PNG may still be open. Retain the last complete local image.
            if sequence:return getattr(self,"peek_frame",None)
        return None
    def metrics(self):
        now=time.monotonic()
        if now-self.sample_at>=1 and self.proc.poll() is None:
            rss=ticks=0
            try:
                # Sum the session, including children of shell pipelines.
                for path in Path("/proc").glob("[0-9]*/stat"):
                    try:
                        row=path.read_text().rsplit(")",1)[1].split()
                        if int(row[3])!=self.proc.pid:continue
                        rss+=int(row[21])*os.sysconf("SC_PAGE_SIZE")
                        ticks+=sum(map(int,row[11:15]))
                    except (OSError,ValueError,IndexError,UnicodeError):continue
                if rss:
                    self.peak=max(self.peak,rss)
                    self.cpu=round(max(0,ticks-self.ticks)*100/os.sysconf("SC_CLK_TCK")/(now-self.sample_at),1)
                    self.ticks=ticks
            except (OSError,ValueError):pass
            self.sample_at=now
        tail=self.log_tail()
        frames=re.findall(r"(?:Fra:|[Ff]rame[ =:]+)\s*(\d+)(?:\s*/\s*(\d+))?",tail)
        if frames:
            n,total=frames[-1]
            self.progress=n+("/"+total if total else "")
        return dict(raw_duration_s=round(now-self.started,2),timeout_s=self.timeout,
                    frame_progress=self.progress,peak_rss_bytes=self.peak or None,cpu_pct=self.cpu,
                    log_bytes=os.fstat(self.log.fileno()).st_size if self.log else 0)
    def log_tail(self):
        if not self.log:return ""
        fd=self.log.fileno()
        return os.pread(fd,12000,max(0,os.fstat(fd).st_size-12000)).decode("utf-8","replace")
    def start(self,script,seconds,visual=False,width=720,height=480):
        if self.proc is not None or any(not r["done"] for r in self.files.values()):raise ValueError("Session not ready")
        if not isinstance(script,str) or not script.strip() or len(script.encode())>48000 or "\x00" in script:raise ValueError("Invalid script")
        if type(seconds) is not int or not (10<=seconds<=(900 if visual else 86400) or (not visual and seconds==0)):raise ValueError("Invalid duration")
        env=self.env()
        if visual:
            if not all(shutil.which(x) for x in ("Xvfb","ffmpeg","xdotool","xauth")):raise ValueError("Xvfb, ffmpeg and xdotool required")
            if any(type(x) is not int or not 320<=x<=900 for x in (width,height)):raise ValueError("Invalid dimensions")
            self.authority=self.root/"xauthority";self.authority.touch(mode=0o600);cookie=secrets.token_hex(16)
            subprocess.run(["xauth","-f",str(self.authority),"add",":0",".",cookie],check=True,capture_output=True,timeout=3)
            read,write=os.pipe()
            display_log=self.root/"xvfb.log"
            try:
                with display_log.open("wb") as diagnostic:
                    self.display=subprocess.Popen(["Xvfb","-displayfd",str(write),"-screen","0",f"{width}x{height}x24","-nolisten","tcp","-auth",str(self.authority)],pass_fds=(write,),stdout=subprocess.DEVNULL,stderr=diagnostic,start_new_session=True)
            except BaseException:
                os.close(read)
                raise
            finally:os.close(write)
            def display_error(reason):
                with display_log.open("rb") as f:
                    f.seek(max(0,display_log.stat().st_size-400))
                    details=f.read(400).decode("utf-8","replace").strip()
                return ValueError(reason+(": "+details if details else ""))
            try:
                if not select.select([read],[],[],12)[0]:raise display_error("Virtual display startup timed out")
                n=os.read(read,16).decode().strip()
                if not n.isdigit():raise display_error("Virtual display unavailable")
            finally:os.close(read)
            self.display_name=":"+n;self.width=width;self.height=height
            subprocess.run(["xauth","-f",str(self.authority),"add",self.display_name,".",cookie],check=True,capture_output=True,timeout=3)
            env["DISPLAY"]=self.display_name;env["XAUTHORITY"]=str(self.authority);env["LIBGL_ALWAYS_SOFTWARE"]="1"
            self.graphics=graphics_probe(env)
            socket_path=os.environ.get("QPEO_VIRGL_SOCKET")
            if socket_path:
                print("Qpeo graphics requested",flush=True)
                limit=time.monotonic()+5
                while time.monotonic()<limit and not Path(socket_path).is_socket():time.sleep(.1)
                if Path(socket_path).is_socket():
                    attempt=dict(env,GALLIUM_DRIVER="virpipe",VTEST_SOCK=socket_path)
                    measured=graphics_probe(attempt,"virgl")
                    if measured["bridge_verified"]:
                        env=attempt;self.graphics=measured
                    else:
                        self.graphics["fallback_reason"]="VirGL GLX probe could not verify bridge"
                        self.graphics["bridge_probe"]=measured
                else:self.graphics["fallback_reason"]="VirGL server unavailable"

            self.start_capture(env)
            self.audio_start(env)
        self.log=(self.root/"run.log").open("w+b")
        env["PYTHONUNBUFFERED"]="1"
        cmd=["bash","-c",script]
        if shutil.which("stdbuf"):cmd=["stdbuf","-oL","-eL"]+cmd
        self.started=self.sample_at=time.monotonic()
        self.timeout=seconds;self.peak=self.ticks=0;self.cpu=self.progress=self.reason=None
        self.proc=subprocess.Popen(cmd,cwd=self.project,env=env,stdout=self.log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
        self.deadline=self.started+seconds if seconds else 0
    def start_capture(self,env):
        # A single continuous, bounded 5 fps capture process; observe never spawns a screenshot process.
        self.frame_width=480;self.frame_height=round(self.height*480/self.width/2)*2
        cmd=["ffmpeg","-nostdin","-loglevel","error","-f","x11grab","-framerate","5","-video_size",f"{self.width}x{self.height}","-i",self.display_name,"-vf",f"scale={self.frame_width}:{self.frame_height}","-q:v","22","-f","image2pipe","-vcodec","mjpeg","pipe:1"]
        self.capture=subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,start_new_session=True,bufsize=0)
        def read_frames():
            buf=bytearray()
            try:
                while True:
                    chunk=self.capture.stdout.read(16384)
                    if not chunk:break
                    buf.extend(chunk)
                    while True:
                        start=buf.find(b"\xff\xd8")
                        if start<0:
                            if len(buf)>1:del buf[:-1]
                            break
                        if start:del buf[:start]
                        end=buf.find(b"\xff\xd9",2)
                        if end<0:
                            if len(buf)>200000:del buf[:-1]
                            break
                        data=bytes(buf[:end+2]);del buf[:end+2]
                        if len(data)>42000:continue
                        with self.frame_cv:
                            self.sequence+=1;self.latest=(self.sequence,time.monotonic(),data);self.frame_cv.notify_all()
            finally:
                with self.frame_cv:self.frame_cv.notify_all()
        threading.Thread(target=read_frames,daemon=True,name="qpeo-native-capture").start()
    def frame(self,peek=False):
        if not self.display or self.display.poll() is not None or self.capture.poll() is not None:raise ValueError("Display capture closed")
        with self.frame_cv:
            if not peek:self.frame_cv.wait_for(lambda:self.latest and self.latest[0]>self.last_delivered or self.capture.poll() is not None,timeout=5)
            if not self.latest:raise ValueError("Display has not produced a frame")
            seq,stamp,frame=self.latest
            if not peek:self.last_delivered=seq
        state={}
        try:
            state=json.loads(bounded_file(self.root,"visual-state.json",8192))
            if not isinstance(state,dict):state={}
        except (OSError,ValueError):pass
        return {"phase":"running","sequence":seq,"width":self.width,"height":self.height,"frame_width":self.frame_width,"frame_height":self.frame_height,"input_coordinates":"display pixels, scale from frame size","frame":base64.b64encode(frame).decode(),"project_state":state,"console":self.log_tail()[-2000:],"captured_monotonic":stamp,"frame_age_ms":round((time.monotonic()-stamp)*1000),"capture_mode":"continuous","capture_target_fps":5,"graphics":self.graphics}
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
    def __init__(self,root):self.root=Path(root).resolve();self.root.mkdir(mode=0o700,parents=True,exist_ok=True);self.packages=self.root/"packages";self.packages.mkdir(mode=0o700,exist_ok=True);(self.packages/"bin").mkdir(mode=0o700,exist_ok=True);self.lock=threading.RLock();self.sessions={};self.probe_lock=threading.Lock();self.cache=None
    def sweep(self):
        with self.lock:
            now=time.monotonic()
            for k,s in list(self.sessions.items()):
                if s.monitor and now-s.monitor_last>1:
                    if s.monitor.poll() is None:kill(s.monitor)
                    s.monitor.stdout.close();s.monitor=None
                if s.display and s.deadline and now>s.deadline+30:
                    s.close();del self.sessions[k];continue
                if s.proc and s.proc.poll() is None and not s.display:
                    if not s.deadline or now<=s.deadline:continue
                    s.reason="timeout";kill(s.proc);s.last=now
                if now-s.last>300:
                    s.close();del self.sessions[k]
    def call(self,a):
        op=a.get("op")
        if op=="env_snapshot":
            with self.probe_lock:
                paths=[TOOLS/"oidn/bin/oidnDenoise",Path("/usr/local/bin"),Path("/usr/bin"),Path("/var/lib/dpkg/status"),self.packages/"bin",*self.packages.glob("venv/lib/python*/site-packages"),*Path("/usr/local/lib").glob("python*/dist-packages"),*Path("/usr/local/lib").glob("python*/site-packages")]
                key=[(str(p),p.stat().st_mtime_ns) for p in paths if p.exists()]
                if a.get("refresh") is True or not self.cache or self.cache[0]!=key or time.monotonic()-self.cache[1]>300:
                    self.cache=(key,time.monotonic(),probe_environment(self.packages))
                if "checks" in a:return selected_features(self.cache[2],a["checks"],self.packages)
                public={k:v for k,v in self.cache[2].items() if not k.startswith("_")}
                return dict(public,disk_free_bytes=shutil.disk_usage(self.root).free)
        with self.lock:
            if op=="capabilities":return {"protocol":"qpeo-native-v1","architecture":platform.machine(),"system":platform.system(),"execution":bool(shutil.which("bash")),"display":all(shutil.which(x) for x in ("Xvfb","ffmpeg","xdotool","xauth")),"installed":{x:bool(shutil.which(x)) for x in ("python3","bash","blender","godot","godot4","godot3","godot3-server","ffmpeg","gcc","node","libreoffice","Xvfb","xdotool")},"trusted_execution":True,"persistent_package_directory":True,"python_venv":(self.packages/"venv/bin/python").is_file()}
            if op=="packages":
                query=a.get("query","");offset=a.get("offset",0)
                if not isinstance(query,str) or len(query)>80 or type(offset) is not int or not 0<=offset<=5000:raise ValueError("Invalid package query")
                rows=[]
                if shutil.which("dpkg-query"):
                    r=subprocess.run(["dpkg-query","-W","-f=${Package}\t${Version}\n"],capture_output=True,text=True,timeout=5)
                    for line in r.stdout.splitlines():
                        if "\t" in line:
                            name,version=line.split("\t",1)
                            if query.casefold() in name.casefold():rows.append({"name":name,"version":version,"manager":"dpkg","installed":True})
                return {"packages":rows[offset:offset+50],"next_offset":offset+50 if offset+50<len(rows) else None,"registry":"installed native distro packages"}
            wid=check_id(a.get("workspace"));jid=check_id(a.get("job"));key=(wid,jid)
            if op=="begin":
                if key in self.sessions or len(self.sessions)>=4:raise ValueError("Session capacity")
                s=Session(Path(tempfile.mkdtemp(prefix="session-",dir=self.root)),self.packages);self.sessions[key]=s;return {"ok":True}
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
                    if offset or s.total+size>MAX_INPUT or len(s.files)>=1128 or shutil.disk_usage(s.root).free<size+64*1024*1024:raise ValueError("Input limit")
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
                s.collect_video=op=="start" and a.get("collect_video") is True
                s.outputs_expected=a.get("outputs",[]);s.frame_name=None
                if not isinstance(s.outputs_expected,list) or len(s.outputs_expected)>8 or any(not isinstance(n,str) for n in s.outputs_expected) or len(set(s.outputs_expected))!=len(s.outputs_expected):raise ValueError("Invalid output list")
                for n in s.outputs_expected:validate_path(n)
                frame=a.get("frame_path")
                if frame:
                    if not isinstance(frame,str) or not frame.startswith("renders/") or not re.search(r"\.(png|jpe?g|webp)$",frame,re.I):raise ValueError("Invalid render path")
                    s.frame_name=validate_path(frame.removeprefix("renders/"))
                s.start(a.get("script"),a.get("seconds"),op=="visual_open",a.get("width",720),a.get("height",480));return {"pending":True}
            if op=="cancel":
                s.reason="cancelled";kill(s.proc);kill(s.display);kill(s.capture)
                return {"ok":True}
            if op=="audio_read":return s.audio_read()
            if op=="render_peek":
                frame=s.render_frame(sequence=True)
                return {"frame":frame}
            if op=="log":
                offset=a.get("offset")
                if not s.result or not s.log or type(offset)!=int or not 0<=offset<s.result["log_bytes"]:raise ValueError("Invalid log cursor")
                data=os.pread(s.log.fileno(),min(CHUNK,s.result["log_bytes"]-offset),offset)
                return {"data":base64.b64encode(data).decode()}
            if op=="poll":
                if not s.proc:raise ValueError("Not started")
                if s.proc.poll() is None:
                    if s.deadline and time.monotonic()>s.deadline:s.reason="timeout";kill(s.proc)
                    else:return {"pending":True,**s.metrics(),"tail":s.log_tail()[-480:]}
                if s.result is None:
                    rc=s.proc.returncode
                    reason=s.reason or ("SIGKILL_unknown" if rc==-9 else "signal_"+str(-rc) if rc<0 else None)
                    s.result={**s.metrics(),"kill_reason":reason,"exit_code":rc,"output":s.log_tail(),"artifacts":s.finished_files() if rc==0 else []}
                    if rc==0 and s.video_warning:s.result["video_warning"]="Video discovery incomplete. Declare final outputs within file and job limits."
                    frame=s.render_frame() if rc==0 else None
                    if frame:s.result["frame"]=frame
                return s.result
            if op=="status":return {"phase":"running" if s.display and s.display.poll() is None else "closed","process_exit":s.proc.poll() if s.proc else None,"sequence":s.sequence,"audio":s.audio_route(),"graphics":getattr(s,"graphics",None)}
            if op in ("observe","peek"):return s.frame(peek=op=="peek")
            if op=="input":return s.input(a)
            if op=="export":return {"artifacts":s.result_files(a.get("outputs"))}
            if op=="read":
                record=s.export.get(a.get("name"));offset=a.get("offset")
                if record is None or type(offset) is not int or not 0<=offset<record[1]:raise ValueError("Unknown output chunk")
                path,size,_=record
                if path.resolve()!=path:raise ValueError("Output path changed")
                fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                with os.fdopen(fd,"rb") as f:
                    st=os.fstat(f.fileno())
                    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size!=size:raise ValueError("Output changed")
                    f.seek(offset);data=f.read(min(CHUNK,size-offset))
                return {"data":base64.b64encode(data).decode()}
            raise ValueError("Unknown operation")

def serve(root,port=38741,token=None,stop_on_stdin=False):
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
                    # Preserve the replay window for every authenticated chunk.
                    # A single 128 MiB output and reuse takes >8192 requests.
                    # Insertion-ordered expiry avoids scanning the entire cache
                    # for each chunk, and the hard cap bounds memory.
                    now=time.monotonic()
                    while seen:
                        oldest=next(iter(seen))
                        if now-seen[oldest]<=120:break
                        seen.pop(oldest)
                    if nonce in seen:self.send_error(403);return
                    if len(seen)>=65536:self.send_error(429);return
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
    # When the Android host requests graceful stop, exit the serving loop off-thread.
    def stop_signal(signum,frame):
        threading.Thread(target=server.shutdown,daemon=True).start()
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM,stop_signal);signal.signal(signal.SIGINT,stop_signal)
    if stop_on_stdin:
        # Managed host owns this anonymous pipe. No remote shutdown endpoint.
        # EOF also stops the guest if its owning service disappears.
        def owner_pipe():
            while True:
                line=sys.stdin.buffer.readline(64)
                if not line or line==b"STOP\n":
                    server.shutdown()
                    return
        threading.Thread(target=owner_pipe,daemon=True,name="qpeo-owner-stop").start()
    try:server.serve_forever()
    finally:
        server.server_close()
        for s in runner.sessions.values():s.close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default=str(Path.home()/".qpeo-companion"));p.add_argument("--port",type=int,default=38741);p.add_argument("--stop-on-stdin",action="store_true");args=p.parse_args();serve(args.root,args.port,stop_on_stdin=args.stop_on_stdin)
