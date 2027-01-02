"""Qpeo's in-process, device-owned MCP relay. No model APIs or provider credentials.
One live Quick Tunnel, per-provider authorization, one explicitly activated project.
"""
import base64
import hashlib
import hmac
import html
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit

PROVIDERS = {"claude":"Claude", "chatgpt":"ChatGPT", "gemini":"Gemini", "custom":"Other MCP"}
OAUTH = {"claude", "chatgpt", "gemini"}
ROUTES = {"claude":"/mcp", "chatgpt":"/chatgpt/mcp", "gemini":"/gemini/mcp", "custom":"/custom/mcp"}
ORIGINS = {"claude":"https://claude.ai","chatgpt":"https://chatgpt.com","gemini":"https://gemini.google.com"}
SCOPE = "mcp"

def hash_token(value):
    return hashlib.sha256(value.encode()).hexdigest()

def challenge(value):
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip("=")

def one(value):
    parsed=parse_qs(value,keep_blank_values=True,max_num_fields=32,strict_parsing=True)
    if any(len(v)!=1 for v in parsed.values()):raise ValueError("duplicate parameter")
    return {k:v[0] for k,v in parsed.items()}

def callback_allowed(provider, uri):
    if not isinstance(uri,str) or len(uri)>1500:return False
    try:u=urlsplit(uri)
    except ValueError:return False
    if u.scheme!="https" or u.username or u.password or u.query or u.fragment or u.netloc!=u.hostname:return False
    if provider=="claude":
        return u.hostname=="claude.ai" and u.path=="/api/mcp/auth_callback"
    if provider=="chatgpt":
        return u.hostname=="chatgpt.com" and (u.path=="/connector_platform_oauth_redirect" or bool(re.fullmatch(r"/connector/oauth/[A-Za-z0-9_-]{1,240}",u.path)))
    if provider=="gemini":
        return u.hostname in {"oauth-redirect.googleusercontent.com","oauth-redirect-sandbox.googleusercontent.com","oauth-redirect-test.googleusercontent.com"} and bool(re.fullmatch(r"/[ra]/[A-Za-z0-9_./~-]{1,600}",u.path)) and ".." not in u.path.split("/")
    return False

class IdleProject:
    compact_mobile=True
    runtime_capable=True
    preview_capable=True
    server_name="Qpeo Local"
    instructions="Activate a local project first. Prefer native/GPU for games, visuals and VFX or Three.js/WebGL2 for interactive 3D. Avoid plain DOM and slow CPU. Batch probes/writes. Inspect multiple 3D angles before completion."
    allow_create=True
    write_enabled=True
    public_host=None
    def __init__(self,runtime,root):
        self.e=runtime.Engine(root/"empty",root/"state",False)
        self.tool_description=runtime.RemoteProject.tool_description
    def preview_content(self):
        return {"content":[{"type":"text","text":"No active project."}],"isError":True}
    def run(self,packet):
        return {"error":"No active project. Ask the user to select and activate a project in Qpeo."}

class Backend:
    def __init__(self,runtime,project):
        self.token=secrets.token_urlsafe(32)
        self.http=runtime.http_server(project.e,0,self.token,True,False,trial=project)
        self.thread=threading.Thread(target=self.http.serve_forever,kwargs={"poll_interval":.2},daemon=True)
        self.thread.start()
    def close(self):
        self.http.shutdown();self.http.server_close();self.thread.join(timeout=2)

class RelayServer(ThreadingHTTPServer):
    # A half-open client must not monopolize the accept loop. Actual project
    # calls remain serialized by the hub lock across workspace transfers.
    request_queue_size=24
    def __init__(self,*args):
        self.slots=threading.BoundedSemaphore(12)
        super().__init__(*args)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:super().process_request(request,address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

class Hub:
    def __init__(self,runtime,local_only=False,probe=None,attempt_seconds=90):
        self.runtime=runtime;self.local_only=local_only;self.probe=probe or self.request_public;self.attempt_seconds=attempt_seconds
        self.lock=threading.RLock()
        self.keys={p:secrets.token_urlsafe(32) for p in PROVIDERS}
        self.manual={};self.clients={};self.pending={};self.codes={};self.access={};self.refresh={};self.windows={}
        self.provider=None;self.backend=None;self.project=None;self.idle=None
        self.reconnecting=False
        self.last_success=0
        self.attached_at=None
        self.stats={}
        self.loss_at=None
        self.retry_delays=(1,3,8,15,30)
        self.public_host=None;self.origin=None;self.error=None;self.thread=None;self.ready=False;self.progress="";self.http_thread=None;self.transport=None;self.probe_token=secrets.token_urlsafe(32)
        self.stop_event=threading.Event();self.temp=None;self.http=None;self.child=None;self.checked=set();self.diagnostics={};self.failures={};self.inflight=0
    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                if self.stop_event.is_set():raise self.runtime.Fail("Tunggu koneksi berhenti")
                return
            self.reconnecting=False;self.last_success=0
            self.stop_event.clear();self.error=None;self.origin=None;self.public_host=None;self.ready=False;self.progress="Menyiapkan server lokal…";self.transport=None;self.probe_token=secrets.token_urlsafe(32)
            self.keys={p:secrets.token_urlsafe(32) for p in PROVIDERS}
            self.manual.clear();self.clients.clear();self.pending.clear();self.codes.clear();self.access.clear();self.refresh.clear();self.windows.clear();self.checked.clear();self.diagnostics.clear();self.failures.clear()
            self.thread=threading.Thread(target=self.serve,daemon=True,name="qpeo-connection-hub");self.thread.start()
    def request_public(self,url,method,token=None,body=None):
        u=urlsplit(url)
        conn=(http.client.HTTPSConnection if u.scheme=="https" else http.client.HTTPConnection)(u.hostname,u.port,timeout=5)
        headers={"Accept":"application/json, text/event-stream"}
        if token:headers["Authorization"]="Bearer "+token
        if body is not None:headers["Content-Type"]="application/json"
        try:
            conn.request(method,u.path,body=body,headers=headers)
            res=conn.getresponse();raw=res.read(65537)
            if len(raw)>65536:raise RuntimeError("Respons probe terlalu besar")
            return res.status,dict(res.getheaders()),raw.decode("utf-8","replace")
        finally:conn.close()
    def probe_mcp(self,p):
        url=self.resource(p)
        status,headers,raw=self.probe(url,"GET",None,None)
        if status!=401 or not any(k.lower()=="www-authenticate" and v.startswith("Bearer ") for k,v in headers.items()):raise RuntimeError("MCP HTTP "+str(status)+" (auth probe)")
        self.probe_initialize(p)
        if p in OAUTH:
            metadata=self.origin+"/.well-known/oauth-protected-resource"+ROUTES[p]
            status,_,raw=self.probe(metadata,"GET",None,None)
            if status!=200 or json.loads(raw).get("resource")!=url:raise RuntimeError("OAuth discovery HTTP "+str(status))
    def probe_initialize(self,p):
        url=self.resource(p)
        ident=secrets.token_hex(8)
        body=json.dumps({"jsonrpc":"2.0","id":ident,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"Qpeo self-check","version":"1"}}})
        status,headers,raw=self.probe(url,"POST",self.probe_token,body)
        try:value=json.loads(raw)
        except ValueError:raise RuntimeError("MCP HTTP "+str(status)+" (non-JSON)")
        if status!=200 or value.get("id")!=ident or "protocolVersion" not in value.get("result",{}):raise RuntimeError("MCP HTTP "+str(status)+" (initialize)")
    def terminate_child(self):
        child=self.child;self.child=None
        if child and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=4)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=4)
    def connect_public(self,root,binary):
        conf=root/"cloudflared.yml";conf.write_text("{}\n")
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("TUNNEL_","CLOUDFLARED_","QUICK_TUNNEL_"))};env["HOME"]=str(root)
        # Try TCP first, then QUIC on UDP if the public MCP checks fail.
        last="Tunnel tidak memperoleh URL publik"
        for protocol in ("http2","quic"):
            if self.stop_event.is_set():return
            self.progress="Membuka tunnel "+protocol.upper()+"…";self.transport=protocol
            with (root/"tunnel.log").open("wb") as log:
                self.child=subprocess.Popen([binary,"tunnel","--config",str(conf),"--no-autoupdate","--protocol",protocol,"--url",f"http://127.0.0.1:{self.http.server_port}"],stdout=log,stderr=subprocess.STDOUT,env=env)
                deadline=time.monotonic()+self.attempt_seconds
                while not self.stop_event.is_set() and time.monotonic()<deadline:
                    if self.child.poll() is not None:
                        last="Proses tunnel berhenti ("+protocol+")";break
                    with (root/"tunnel.log").open("rb") as f:
                        raw=f.read(131072)
                    match=re.search(rb"(?:^|[\s|])https://([a-z0-9]+(?:-[a-z0-9]+){2,}\.trycloudflare\.com)(?![a-z0-9.\-])",raw)
                    if match:
                        with self.lock:self.public_host=match.group(1).decode();self.origin="https://"+self.public_host
                        self.progress="Memeriksa MCP publik ("+protocol.upper()+")…"
                        try:
                            # Probe all providers against the public address, not loopback.
                            for p in PROVIDERS:
                                if self.stop_event.is_set():return
                                self.probe_mcp(p)
                            with self.lock:self.ready=True;self.error=None;self.progress="MCP publik terverifikasi";self.probe_token=secrets.token_urlsafe(32)
                            return
                        except Exception as ex:
                            # Never display potentially sensitive raw URL/headers.
                            last=str(ex)[:125] if isinstance(ex,RuntimeError) else type(ex).__name__
                            if "UnknownHost" in last:
                                last="DNS domain publik belum tersedia";self.progress="Menunggu registrasi DNS "+protocol.upper()+"…"
                    self.stop_event.wait(2.0)
            self.terminate_child()
            with self.lock:self.origin=None;self.public_host=None
        if not self.stop_event.is_set():raise RuntimeError("MCP publik belum bisa dijangkau: "+last+". Coba jaringan lain atau siapkan koneksi lagi.")
    def event(self,reason):
        self.last_transport=reason
        if not hasattr(self,"event_path"):return
        try:
            path=self.event_path
            if path.exists() and path.stat().st_size>32768:path.replace(path.with_suffix(".previous"))
            with path.open("a") as f:f.write(str(int(time.time()))+" "+reason+"\n")
        except OSError:pass
    def age(self):
        return int(time.monotonic()-self.attached_at) if self.attached_at is not None else None
    def trace_call(self,body,data):
        # Keep counters and a digest only. Never persist job IDs, paths or payloads.
        if not self.stats:return
        try:
            req=json.loads(body)
            if req.get("method")!="tools/call":return
            args=req["params"]["arguments"]
            fingerprint=hashlib.sha256(json.dumps(args,sort_keys=True).encode()).digest()
            self.stats["tool_calls"]+=1
            if fingerprint==self.last_packet:self.stats["repeated_calls"]+=1
            self.last_packet=fingerprint
            if any(x.get("tool")=="runtime_poll" for x in args.get("ops",[])):self.stats["polls"]+=1
            reply=json.loads(data)
            if reply.get("error") or reply.get("result",{}).get("isError"):
                self.stats["tool_errors"]+=1
                self.stats["last_tool_error_s"]=self.age()
        except (KeyError,ValueError,TypeError,AttributeError,RecursionError):pass
    def confirm_loss(self,started):
        # An unauthenticated GET may fail while the POST transport still works.
        # The probe credential is accepted only for initialize on the idle backend.
        if self.stop_event.is_set() or self.inflight or self.last_success>=started:return False
        try:
            self.probe_initialize(self.target)
            self.event("MCP POST healthy after GET failures")
            return False
        except Exception:
            return not self.stop_event.is_set() and not self.inflight and self.last_success<started
    def monitor(self,root):
        failures=0;next_check=time.monotonic()+45
        while not self.stop_event.wait(.5):
            # Restart a dead listener on its original socket and keep the same grant.
            with self.lock:
                for server in (self,self.backend,self.idle):
                    if not server:continue
                    attr="http_thread" if server is self else "thread"
                    if not getattr(server,attr).is_alive():
                        self.event("MCP listener stopped, restarting")
                        t=threading.Thread(target=server.http.serve_forever,kwargs={"poll_interval":.2},daemon=True)
                        setattr(server,attr,t);t.start()
            if self.transport!="ngrok":
                if self.child and self.child.poll() is not None:raise RuntimeError("Tunnel disconnected. Reconnect in Settings.")
                continue
            if self.child and self.child.poll() is None:
                if time.monotonic()<next_check:continue
                started=time.monotonic()
                if self.inflight or started-self.last_success<30:
                    failures=0;next_check=started+30;continue
                try:
                    code,_,_=self.probe(self.resource(self.target),"GET",None,None)
                    if code!=401:raise RuntimeError("MCP auth probe")
                    failures=0
                except Exception as ex:
                    if self.inflight or self.last_success>=started:failures=0
                    else:
                        failures+=1;self.event("ngrok health failure "+type(ex).__name__)
                next_check=time.monotonic()+(8 if failures else 45)
                if failures<3:continue
                if not self.confirm_loss(started):
                    failures=0;next_check=time.monotonic()+45;continue
            self.loss_at=self.age()
            original=self.public_host
            self.event("ngrok disconnected")
            self.reconnecting=True
            attempt=0
            while not self.stop_event.is_set():
                pause=self.retry_delays[min(attempt,len(self.retry_delays)-1)]
                attempt+=1
                self.progress=f"Reconnecting ngrok · {attempt} · {pause}s"
                self.terminate_child()
                if self.stop_event.wait(pause):return
                if self.project and self.project.deadline<=time.monotonic():return
                try:
                    self.connect_account(root,original)
                    if self.stop_event.is_set():return
                    failures=0;next_check=time.monotonic()+45
                    if self.stats:self.stats["restores"]+=1
                    self.reconnecting=False;self.event("ngrok restored");break
                except Exception as ex:
                    self.event("ngrok retry "+type(ex).__name__)
                    if isinstance(ex,PermissionError):raise
                    if attempt>=4 and not self.project:
                        raise RuntimeError("No active project. Check network and reconnect.")
    def connect_account(self,root,expected_host=None):
        import selectors
        token=self.credential()
        if not token:raise RuntimeError("Sign in to ngrok in Settings first.")
        binary=os.environ["QPEO_ANDROID_TUNNEL_BINARY"]
        if Path(binary).name!="libqpeorelay.so" or not Path(binary).is_absolute():raise RuntimeError("Missing relay")
        self.transport="ngrok"
        self.progress="Connecting to ngrok…"
        self.child=subprocess.Popen([binary,str(self.http.server_port)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.child.stdin.write(token.encode()+b"\n");self.child.stdin.close()
        del token
        deadline=time.monotonic()+25
        with selectors.DefaultSelector() as selector:
            selector.register(self.child.stdout,selectors.EVENT_READ)
            while not self.stop_event.is_set():
                if time.monotonic()>deadline:raise RuntimeError("ngrok connection timed out. Check network access.")
                if not selector.select(.25):continue
                host=self.child.stdout.readline(256).decode("ascii").strip()
                if not re.fullmatch(r"[a-z0-9-]+\.ngrok(?:-free)?\.(?:dev|app|io)",host):
                    code=host if re.fullmatch("ERR_NGROK_[0-9]+",host) else ""
                    raise RuntimeError("ngrok unavailable. Check your authtoken and active endpoints. "+code)
                if expected_host and host!=expected_host:raise PermissionError("ngrok address changed. Reconnect in Settings.")
                with self.lock:self.public_host=host;self.origin="https://"+host
                self.progress="Checking public MCP…"
                for attempt in range(2):
                    if self.stop_event.is_set():return
                    try:
                        self.probe_mcp(self.target)
                        with self.lock:
                            if not expected_host:self.restore_oauth()
                            self.ready=True;self.progress="Public MCP verified";self.probe_token=secrets.token_urlsafe(32)
                        return
                    except Exception as ex:
                        if attempt:raise RuntimeError("MCP check failed. "+(str(ex)[:100] if isinstance(ex,RuntimeError) else type(ex).__name__)) from None
                        self.stop_event.wait(1)
    def serve(self):
        try:
            self.temp=tempfile.TemporaryDirectory(prefix="qpeo-hub-")
            root=Path(self.temp.name);self.idle=Backend(self.runtime,IdleProject(self.runtime,root))
            self.http=RelayServer(("127.0.0.1",0),self.handler());self.http.timeout=.25
            self.http_thread=threading.Thread(target=self.http.serve_forever,kwargs={"poll_interval":.2},daemon=True);self.http_thread.start()
            if self.local_only:
                with self.lock:self.origin=f"http://127.0.0.1:{self.http.server_port}";self.ready=True;self.progress="MCP lokal siap"
            elif hasattr(self,"credential"):self.connect_account(root)
            else:self.connect_public(root,self.runtime.tunnel_binary(False))
            self.monitor(root)
        except Exception as ex:
            self.event("MCP stopped "+type(ex).__name__)
            self.error=str(ex)[:180]
        finally:
            with self.lock:
                self.reconnecting=False;self.ready=False;self.origin=None;self.public_host=None
                self.detach(preserve_runtime=not self.stop_event.is_set())
            # Never wait on the HTTP worker while holding the request lock.
            if self.http:
                if self.http_thread and self.http_thread.is_alive():self.http.shutdown()
                self.http.server_close();self.http=None
            if self.idle:self.idle.close();self.idle=None
            self.terminate_child()
            if self.temp:self.temp.cleanup();self.temp=None
    def close(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive():self.thread.join(timeout=25)
    def attach(self,provider,project):
        with self.lock:
            if not self.ready or not self.origin or self.stop_event.is_set():raise self.runtime.Fail("Koneksi belum siap")
            if self.backend:raise self.runtime.Fail("Selesaikan proyek aktif dulu")
            project.refresh()
            self.attached_at=time.monotonic()
            self.last_success=0
            self.stats=dict(tool_calls=0,tool_errors=0,polls=0,repeated_calls=0,restores=0,client_disconnects=0)
            self.last_packet=None
            self.loss_at=None
            self.backend=Backend(self.runtime,project);self.project=project;self.provider=provider
    def switch_provider(self,provider):
        # dispatch holds this same lock through completion of every forwarded RPC.
        # Rotate MCP sessions, without stopping the staged workspace.
        with self.lock:
            if provider not in PROVIDERS or not self.ready or not self.backend or not self.project or self.stop_event.is_set() or self.project.deadline<=time.monotonic():
                raise self.runtime.Fail("No active workspace to transfer")
            if provider==self.provider:return
            replacement=Backend(self.runtime,self.project)
            old=self.backend
            self.project.known.clear()
            self.project.preview_frame=None
            if hasattr(self.project,"clear_visual_request"):self.project.clear_visual_request()
            if hasattr(self.project,"runtime_bridge"):
                bridge=self.project.runtime_bridge
                # An owner-approved local workspace transfer includes its current
                # local compute session; do not silently carry cloud upload consent.
                if not hasattr(bridge,"local") or bridge.active is not bridge.local:bridge.close()
            self.project.refresh()
            self.backend=replacement;self.provider=provider
            old.close()
    def detach(self,preserve_runtime=False):
        with self.lock:
            if self.project:
                if hasattr(self.project,"clear_visual_request"):self.project.clear_visual_request()
                self.project.session.stop()
                if not preserve_runtime and hasattr(self.project,"runtime_bridge"):self.project.runtime_bridge.close()
            old=self.backend;self.backend=None;self.project=None;self.provider=None
            if old:old.close()
    def resource(self,p):return self.origin+ROUTES[p]
    def issuer(self,p):return self.origin+"/auth/"+p
    def allow_pairing(self,p):
        with self.lock:self.windows[p]=time.monotonic()+600
    def purge(self):
        now=time.monotonic()
        for table in (self.pending,self.codes,self.access,self.refresh):
            for k,v in list(table.items()):
                if v["until"]<=now:table.pop(k,None)
    def status(self,p):
        with self.lock:
            self.purge()
            rows=[{"id":k,"code":v["display"],"provider":PROVIDERS[p]} for k,v in self.pending.items() if v["provider"]==p and v["decision"] is None]
            return {"provider":p,"label":PROVIDERS[p],"ready":bool(self.ready and self.origin and not self.stop_event.is_set()),"progress":self.progress,"reconnecting":self.reconnecting,"transport":self.transport,"running":bool(self.thread and self.thread.is_alive()),"url":self.resource(p) if self.ready and self.origin else None,"key":self.keys[p] if self.ready and self.origin else None,"oauth":p in OAUTH,"bearer":p in ("claude","custom"),"verified":p in self.checked,"pending":rows,"error":self.error,"pairing":self.windows.get(p,0)>time.monotonic(),"manual_registered":p in self.manual,"credential_warning":getattr(self,"storage_error",None),"mcp_diagnostic":self.diagnostics.get(p)}
    def persist_oauth(self):
        if not hasattr(self,"save_oauth") or not self.origin:return
        try:
            now=time.monotonic();wall=time.time()
            tables={name:{k:{**v,"until":wall+v["until"]-now} for k,v in getattr(self,name).items() if v["until"]>now} for name in ("access","refresh")}
            self.save_oauth(json.dumps({"origin":self.origin,"keys":self.keys,"clients":self.clients,"manual":self.manual,**tables},separators=(",",":")))
        except Exception as ex:
            self.storage_error="Could not save OAuth credentials securely. Pair again after restarting."
    def restore_oauth(self):
        self.storage_error=None
        if not hasattr(self,"load_oauth"):return
        try:
            saved=json.loads(self.load_oauth() or "{}")
            if saved.get("origin")!=self.origin:return
            self.keys.update(saved["keys"]);self.clients.update(saved["clients"]);self.manual.update(saved.get("manual",{}))
            now=time.monotonic();wall=time.time()
            for name in ("access","refresh"):
                for k,v in saved[name].items():
                    if v["until"]>wall and v["client"] in self.clients:
                        getattr(self,name)[k]={**v,"until":now+min(v["until"]-wall,30*86400)}
        except Exception:
            self.storage_error="Saved OAuth credentials could not be loaded. Pair again if necessary."
    def manual_client(self,p,redirect):
        with self.lock:
            if p not in ("gemini","chatgpt") or not self.ready or self.stop_event.is_set():raise ValueError("Connect the selected AI first")
            if not callback_allowed(p,redirect):raise ValueError("Paste the exact redirect URI from your AI connector settings")
            self.allow_pairing(p)
            cid=self.manual.get(p)
            if cid and self.clients.get(cid,{}).get("redirect")==[redirect]:return
            if cid and self.clients.get(cid,{}).get("redirect")== (redirect,):return
            if cid:raise ValueError("Revoke this AI before replacing its manual OAuth client")
            if sum(c["provider"]==p for c in self.clients.values())>=16:raise ValueError("Revoke old connector first")
            cid=secrets.token_urlsafe(24)
            self.clients[cid]={"provider":p,"redirect":[redirect],"method":"manual_secret","secret":secrets.token_urlsafe(32)}
            self.manual[p]=cid
            self.persist_oauth()
    def manual_value(self,p,kind):
        with self.lock:
            if not self.ready or self.stop_event.is_set():raise ValueError("Connect the selected AI first")
            cid=self.manual.get(p)
            if not cid or cid not in self.clients:raise ValueError("Create OAuth credentials first")
            return cid if kind=="client_id" else self.clients[cid]["secret"]
    def approve(self,p,ident,approve):
        with self.lock:
            self.purge();rec=self.pending.get(ident)
            if not rec or rec["provider"]!=p or rec["decision"] is not None:raise self.runtime.Fail("Permintaan sudah kedaluwarsa")
            rec["decision"]=bool(approve)
    def revoke(self,p):
        with self.lock:
            self.keys[p]=secrets.token_urlsafe(32);self.checked.discard(p);self.windows.pop(p,None);self.manual.pop(p,None)
            for table in (self.pending,self.codes,self.access,self.refresh,self.clients):
                for k,v in list(table.items()):
                    if v["provider"]==p:table.pop(k,None)
            self.persist_oauth()
    def auth(self,provider,token):
        if hmac.compare_digest(token,self.keys[provider]):return True
        record=self.access.get(hash_token(token))
        return bool(record and record["provider"]==provider and record["until"]>time.monotonic())
    def register(self,p,v):
        if self.windows.get(p,0)<=time.monotonic():raise ValueError("Open setup in Qpeo first")
        redir=v.get("redirect_uris")
        if not isinstance(redir,list) or not 1<=len(redir)<=4 or not all(callback_allowed(p,u) for u in redir):raise ValueError("Unsupported redirect URI")
        method=v.get("token_endpoint_auth_method","client_secret_basic")
        if method not in {"none","client_secret_basic","client_secret_post"}:raise ValueError("Unsupported client authentication")
        if sum(c["provider"]==p for c in self.clients.values())>=16:raise ValueError("Revoke old connector in Qpeo first")
        ident=secrets.token_urlsafe(24);secret=secrets.token_urlsafe(32) if method!="none" else None
        self.clients[ident]={"provider":p,"redirect":tuple(redir),"method":method,"secret":secret}
        response={"client_id":ident,"redirect_uris":redir,"token_endpoint_auth_method":method,"grant_types":["authorization_code","refresh_token"],"response_types":["code"],"scope":SCOPE}
        if secret:response.update(client_secret=secret,client_secret_expires_at=0)
        self.persist_oauth()
        return response
    def start_auth(self,p,v):
        if self.windows.get(p,0)<=time.monotonic():raise ValueError("Open setup in Qpeo first")
        client=self.clients.get(v.get("client_id"))
        if not client or client["provider"]!=p or v.get("redirect_uri") not in client["redirect"]:raise ValueError("Invalid client or redirect")
        if v.get("response_type")!="code" or v.get("code_challenge_method")!="S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43}",v.get("code_challenge","")):raise ValueError("S256 PKCE required")
        if v.get("resource",self.resource(p))!=self.resource(p) or v.get("scope",SCOPE) not in ("",SCOPE):raise ValueError("Invalid MCP resource or scope")
        # Gemini may omit state when using PKCE (RFC 9700 section 4.7.1).
        # All clients still require S256, exact redirect and local user approval.
        state=v.get("state")
        if p!="gemini" and (not state or len(state)>1024):raise ValueError("OAuth state required or invalid")
        # Gemini sends opaque state; its size is bounded by the authorization URL,
        # not an arbitrary field limit. Preserve it exactly on the callback.
        self.purge()
        if len(self.pending)>=8:raise ValueError("Too many pending approvals")
        ident=secrets.token_urlsafe(24)
        self.pending[ident]={"provider":p,"until":time.monotonic()+300,"client":v["client_id"],"redirect":v["redirect_uri"],"state":state,"challenge":v["code_challenge"],"decision":None,"display":secrets.token_hex(3).upper()}
        return ident
    def client_auth(self,p,v,header):
        cid=v.get("client_id");secret=v.get("client_secret")
        if header:
            if not header.startswith("Basic ") or secret is not None:raise ValueError("Invalid client authentication")
            try:
                cid2,secret=base64.b64decode(header[6:],validate=True).decode().split(":",1)
                if cid and cid!=cid2:raise ValueError()
                cid=cid2
            except Exception:raise ValueError("Invalid client authentication")
        client=self.clients.get(cid)
        if not client or client["provider"]!=p:raise ValueError("Unknown OAuth client")
        if client["method"]=="none":
            if secret is not None:raise ValueError("Unexpected client secret")
        elif (client["method"]!="manual_secret" and (client["method"]=="client_secret_basic")!=bool(header)) or not secret or not hmac.compare_digest(client["secret"],secret):raise ValueError("Invalid client secret")
        return cid
    def exchange(self,p,v,header):
        self.purge();cid=self.client_auth(p,v,header)
        if v.get("resource",self.resource(p))!=self.resource(p):raise ValueError("Invalid resource")
        grant=v.get("grant_type")
        if grant=="authorization_code":
            key=hash_token(v.get("code",""));rec=self.codes.get(key);verifier=v.get("code_verifier","")
            if not rec or rec["provider"]!=p or rec["client"]!=cid or rec["redirect"]!=v.get("redirect_uri") or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}",verifier) or not hmac.compare_digest(challenge(verifier),rec["challenge"]):raise ValueError("Invalid code, redirect or PKCE")
            self.codes.pop(key)
        elif grant=="refresh_token":
            key=hash_token(v.get("refresh_token",""));rec=self.refresh.get(key)
            if not rec or rec["provider"]!=p or rec["client"]!=cid:raise ValueError("Invalid refresh token")
            self.refresh.pop(key)
        else:raise ValueError("Unsupported grant")
        # Only one active token pair for each registered client; rotation revokes old tokens.
        for table in (self.access,self.refresh):
            for k,r in list(table.items()):
                if r["provider"]==p and r["client"]==cid:table.pop(k,None)
        access=secrets.token_urlsafe(32);refresh=secrets.token_urlsafe(32)
        self.access[hash_token(access)]={"provider":p,"client":cid,"until":time.monotonic()+3600}
        self.refresh[hash_token(refresh)]={"provider":p,"client":cid,"until":time.monotonic()+30*86400}
        self.persist_oauth()
        return {"access_token":access,"refresh_token":refresh,"token_type":"Bearer","expires_in":3600,"scope":SCOPE}
    def handler(self):
        hub=self
        class Handler(BaseHTTPRequestHandler):
            timeout=8
            def log_message(self,*args):pass
            def reply(self,code,data=None,headers=None,raw=None,ctype="application/json"):
                body=raw if raw is not None else json.dumps(data,separators=(",",":")).encode() if data is not None else b""
                self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(body)))
                self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer");self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY");self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'");self.send_header("Connection","close")
                for k,v in (headers or {}).items():self.send_header(k,v)
                self.end_headers()
                try:
                    if self.command!="HEAD":self.wfile.write(body)
                except OSError:
                    if getattr(self,"diag_provider",None) and hub.stats:
                        hub.stats["client_disconnects"]+=1
                self.close_connection=True
            def body(self,typ,limit,gemini_json=False):
                lengths=self.headers.get_all("Content-Length",[])
                encodings=self.headers.get_all("Transfer-Encoding",[])
                types=self.headers.get_all("Content-Type",[])
                if len(types)>1:raise ValueError("Invalid content type")
                mime=(types[0] if types else "").split(";")[0].strip().lower()
                # Some authenticated MCP clients send JSON with a generic MIME
                # type. The local JSON-RPC parser still validates the entire body.
                if mime!=typ and not (gemini_json and mime in ("","application/octet-stream","application/json-rpc","application/jsonrequest")):
                    raise ValueError("Invalid content type")
                if encodings:
                    # Reverse proxies may legitimately reframe HTTP bodies as
                    # chunked. Reject ambiguous CL+TE, trailers and unbounded
                    # chunks. The connection is never reused.
                    if lengths or len(encodings)!=1 or encodings[0].strip().lower()!="chunked":
                        raise ValueError("Invalid request size")
                    data=bytearray()
                    deadline=time.monotonic()+8
                    for _ in range(4096):
                        if time.monotonic()>deadline:raise ValueError("Request body timeout")
                        line=self.rfile.readline(128)
                        if not re.fullmatch(rb"[0-9a-fA-F]{1,8}\r\n",line):raise ValueError("Invalid chunk framing")
                        n=int(line[:-2],16)
                        if n==0:
                            if self.rfile.readline(128)!=b"\r\n" or not data:raise ValueError("Invalid chunk framing")
                            return bytes(data)
                        if len(data)+n>limit:raise ValueError("Invalid request size")
                        chunk=self.rfile.read(n)
                        if len(chunk)!=n or self.rfile.read(2)!=b"\r\n":raise ValueError("Invalid chunk framing")
                        data.extend(chunk)
                    raise ValueError("Too many chunks")
                if len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,8}",lengths[0]) or not 0<int(lengths[0])<=limit:raise ValueError("Invalid request size")
                b=self.rfile.read(int(lengths[0]))
                if len(b)!=int(lengths[0]):raise ValueError("Incomplete request")
                return b
            def wait_page(self,p,ident,rec):
                if rec["decision"] is False:
                    hub.pending.pop(ident,None);self.reply(403,{"error":"Denied in Qpeo"});return
                if rec["decision"] is True:
                    hub.pending.pop(ident,None);code=secrets.token_urlsafe(32);hub.codes[hash_token(code)]={**rec,"until":time.monotonic()+60}
                    response={"code":code,"iss":hub.issuer(p)}
                    if rec["state"] is not None:response["state"]=rec["state"]
                    target=rec["redirect"]+"?"+urlencode(response)
                    self.reply(303,headers={"Location":target});return
                link="/auth/"+p+"/wait?"+urlencode({"id":ident})
                page='<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="2;url='+html.escape(link,quote=True)+'"><title>Qpeo approval</title><body style="font:18px system-ui;padding:24px;background:#11252f;color:#e8f7f2"><h1>Hubungkan '+PROVIDERS[p]+'</h1><p>Cocokkan kode ini di notifikasi Qpeo lalu pilih Izinkan. Jika notifikasi tidak muncul, buka Qpeo.</p><h2>'+rec["display"]+'</h2><p>Halaman akan lanjut otomatis setelah disetujui.</p></body>'
                self.reply(200,raw=page.encode(),ctype="text/html; charset=utf-8")
            def record(self,p,code,reason=""):
                hub.diagnostics[p]=f"MCP POST: HTTP {code}"+reason
                if code>=400:
                    hub.failures[p]=hub.diagnostics[p]
                    hub.event("MCP HTTP "+str(code)+reason)
            def dispatch(self):
                with hub.lock:
                    hosts={f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}",hub.public_host}
                    if len(self.headers.get_all("Host",[]))!=1 or self.headers.get("Host") not in hosts or not hub.origin:
                        self.reply(403,{"error":"Invalid host"});return
                    limit=16384 if self.command=="GET" and self.path.startswith("/auth/gemini/authorize?") else 4096
                    if len(self.path)>limit:raise ValueError("Request path too long")
                    u=urlsplit(self.path)
                    if u.scheme or u.netloc or u.fragment:raise ValueError("Invalid path")
                    path=u.path
                    p=next((p for p in PROVIDERS if path in (ROUTES[p],"/mcp/"+p)),None)
                    if p:
                        if u.query:raise ValueError("No credentials in URL")
                        origins=self.headers.get_all("Origin",[])
                        if len(origins)>1 or (origins and origins[0] not in {hub.origin,ORIGINS.get(p)}):self.reply(403,{"error":"Invalid origin"});return
                        auth=self.headers.get_all("Authorization",[])
                        hub.purge()
                        probe=bool(len(auth)==1 and self.command=="POST" and hmac.compare_digest(auth[0].encode(),("Bearer "+hub.probe_token).encode()))
                        if len(auth)!=1 or not auth[0].startswith("Bearer ") or not (probe or hub.auth(p,auth[0][7:])):
                            if self.command=="POST":self.record(p,401," — auth required")
                            hdr='Bearer realm="Qpeo Local"'
                            if p in OAUTH:hdr+=', resource_metadata="'+hub.origin+'/.well-known/oauth-protected-resource'+ROUTES[p]+'"'
                            self.reply(401,{"error":"Authorization required"},{"WWW-Authenticate":hdr});return
                        if self.command=="HEAD":self.reply(200);return
                        backend=hub.backend if not probe and hub.provider==p and hub.project and hub.project.deadline>time.monotonic() else hub.idle
                        if not backend:self.reply(503,{"error":"No local backend"});return
                        if self.command not in ("POST","GET","DELETE"):self.reply(405,headers={"Allow":"POST, GET, DELETE"});return
                        if self.command=="POST" and not probe:self.diag_provider=p
                        b=None
                        if self.command=="POST":
                            # Never hold the workspace lock waiting for a client upload.
                            # Recheck both grant and target before dispatching any bytes.
                            hub.lock.release()
                            try:b=self.body("application/json",hub.runtime.MAX_REQUEST,gemini_json=p=="gemini" and not probe)
                            finally:hub.lock.acquire()
                            current=hub.backend if not probe and hub.provider==p and hub.project and hub.project.deadline>time.monotonic() else hub.idle
                            if hub.stop_event.is_set() or current is not backend:
                                self.record(p,409," — workspace changed")
                                self.reply(409,{"error":"Workspace changed. Reinitialize MCP."});return
                            if not (hmac.compare_digest(auth[0][7:],hub.probe_token) if probe else hub.auth(p,auth[0][7:])):
                                self.record(p,401," — grant expired")
                                self.reply(401,{"error":"Authorization required"},{"WWW-Authenticate":'Bearer realm="Qpeo Local"'});return
                        if probe:
                            packet=json.loads(b)
                            if not isinstance(packet,dict) or packet.get("method")!="initialize":self.reply(403,{"error":"Probe only"});return
                        forwarded={"Authorization":"Bearer "+backend.token}
                        for name in ("Content-Type","Accept","Mcp-Session-Id","MCP-Protocol-Version","Mcp-Method","Mcp-Name"):
                            values=self.headers.get_all(name,[])
                            if len(values)>1:raise ValueError("Duplicate header")
                            if values:forwarded[name]=values[0]
                        if b is not None:forwarded["Content-Type"]="application/json"
                        c=http.client.HTTPConnection("127.0.0.1",backend.http.server_port,timeout=45)
                        hub.inflight+=1
                        try:
                            c.request(self.command,"/mcp",body=b,headers=forwarded)
                            r=c.getresponse();data=r.read(262145)
                            if len(data)>262144:raise ValueError("Response too large")
                            headers={k:v for k,v in r.getheaders() if k.lower() in ("mcp-session-id","allow")}
                            if not probe and self.command=="POST":
                                # Never store request strings, IDs, headers or tool data.
                                reason=""
                                if r.status==400:
                                    try:
                                        err=json.loads(data).get("error",{})
                                        msg=err.get("message","") if isinstance(err,dict) else ""
                                        safe={"Parse error","Invalid request","Protocol version required","New initialization requires no session","Unsupported protocol version","Initialize first; session required","Protocol version mismatch","Request required","HeaderMismatch","Client capabilities required"}
                                        if msg in safe:reason=" — "+msg
                                    except (ValueError,TypeError,AttributeError):pass
                                if r.status==404 and b"Session not found" in data:reason=" — session expired or changed"
                                if backend is hub.backend:hub.trace_call(b,data)
                                self.record(p,r.status,reason)
                                if r.status in (200,202):hub.checked.add(p);hub.last_success=time.monotonic()
                            # A slow downstream socket must not block the next MCP request.
                            # Dispatch and authorization completed before releasing this lock.
                            hub.lock.release()
                            try:
                                self.reply(r.status,raw=data,headers=headers,ctype=r.getheader("Content-Type","application/json"))
                            except OSError:
                                self.close_connection=True
                            finally:hub.lock.acquire()
                        except (OSError,http.client.HTTPException) as ex:
                            self.record(p,504 if isinstance(ex,TimeoutError) else 502," — backend "+type(ex).__name__)
                            self.reply(504 if isinstance(ex,TimeoutError) else 502,{"error":"MCP backend "+type(ex).__name__+". Inspect runtime_status before retrying a job."})
                        finally:
                            hub.inflight-=1;c.close()
                        return
                    if self.command=="GET":
                        p=next((p for p in OAUTH if path in ("/.well-known/oauth-protected-resource"+ROUTES[p],"/.well-known/oauth-protected-resource/mcp/"+p)),None)
                        if p:
                            self.reply(200,{"resource":hub.resource(p),"authorization_servers":[hub.issuer(p)],"scopes_supported":[SCOPE],"bearer_methods_supported":["header"]});return
                        m=re.fullmatch(r"/(?:\.well-known/oauth-authorization-server/auth/(claude|chatgpt|gemini)|auth/(claude|chatgpt|gemini)/\.well-known/oauth-authorization-server)",path)
                        if m:
                            p=m.group(1) or m.group(2);issuer=hub.issuer(p)
                            self.reply(200,{"issuer":issuer,"authorization_endpoint":issuer+"/authorize","token_endpoint":issuer+"/token","registration_endpoint":issuer+"/register","revocation_endpoint":issuer+"/revoke","response_types_supported":["code"],"grant_types_supported":["authorization_code","refresh_token"],"code_challenge_methods_supported":["S256"],"token_endpoint_auth_methods_supported":["none","client_secret_basic","client_secret_post"],"scopes_supported":[SCOPE],"authorization_response_iss_parameter_supported":True});return
                        m=re.fullmatch(r"/auth/(claude|chatgpt|gemini)/(authorize|wait)",path)
                        if m:
                            p,step=m.groups();hub.purge();v=one(u.query)
                            ident=hub.start_auth(p,v) if step=="authorize" else v.get("id","");rec=hub.pending.get(ident)
                            if not rec or rec["provider"]!=p:raise ValueError("Approval expired")
                            self.wait_page(p,ident,rec);return
                    if self.command=="POST" and not u.query:
                        m=re.fullmatch(r"/auth/(claude|chatgpt|gemini)/(register|token|revoke)",path)
                        if m:
                            p,step=m.groups()
                            if step=="register":
                                v=json.loads(self.body("application/json",8192))
                                if not isinstance(v,dict):raise ValueError("Invalid OAuth registration")
                                self.reply(201,hub.register(p,v));return
                            v=one(self.body("application/x-www-form-urlencoded",8192).decode())
                            header=self.headers.get("Authorization")
                            if step=="token":self.reply(200,hub.exchange(p,v,header));return
                            cid=hub.client_auth(p,v,header);key=hash_token(v.get("token",""))
                            if any((rec:=table.get(key)) and rec["provider"]==p and rec["client"]==cid for table in (hub.access,hub.refresh)):
                                for table in (hub.access,hub.refresh):
                                    for k,row in list(table.items()):
                                        if row["provider"]==p and row["client"]==cid:table.pop(k,None)
                            hub.persist_oauth();self.reply(200);return
                    self.reply(404,{"error":"Not found"})
            def handle_safe(self):
                try:self.dispatch()
                except (ValueError,TypeError,UnicodeError,OSError,http.client.HTTPException,RecursionError) as ex:
                    p=getattr(self,"diag_provider",None)
                    if p:
                        reason=str(ex)
                        safe={"Invalid request size","Invalid content type","Incomplete request","Invalid chunk framing","Request body timeout","Too many chunks","Duplicate header","Response too large"}
                        with hub.lock:self.record(p,400," — "+(reason if reason in safe else "Transport error"))
                    self.reply(400,{"error":"invalid_request","error_description":str(ex)[:120]})
            do_GET=do_POST=do_DELETE=do_OPTIONS=do_HEAD=handle_safe
        return Handler
