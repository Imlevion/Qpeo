"""Qpeo's in-process, device-owned MCP relay. No model APIs or provider credentials.
One live Quick Tunnel, per-provider authorization, one explicitly activated project.
"""
import base64
import hashlib
import hmac
import html
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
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

PROVIDERS = {"claude":"Claude", "chatgpt":"ChatGPT", "gemini":"Gemini", "custom":"MCP lain"}
OAUTH = {"chatgpt", "gemini"}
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
    if provider=="chatgpt":
        return u.hostname=="chatgpt.com" and (u.path=="/connector_platform_oauth_redirect" or bool(re.fullmatch(r"/connector/oauth/[A-Za-z0-9_-]{1,240}",u.path)))
    if provider=="gemini":
        return u.hostname in {"oauth-redirect.googleusercontent.com","oauth-redirect-sandbox.googleusercontent.com","oauth-redirect-test.googleusercontent.com"} and bool(re.fullmatch(r"/[ra]/[A-Za-z0-9_./~-]{1,600}",u.path)) and ".." not in u.path.split("/")
    return False

class IdleProject:
    server_name="Qpeo Local"
    instructions="Qpeo is connected. The user must activate a local project in Qpeo before using tools."
    allow_create=True
    write_enabled=True
    public_host=None
    def __init__(self,runtime,root):
        self.e=runtime.Engine(root/"empty",root/"state",False)
        self.tool_description=runtime.RemoteProject.tool_description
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

class Hub:
    def __init__(self,runtime,local_only=False):
        self.runtime=runtime;self.local_only=local_only
        self.lock=threading.RLock()
        self.keys={p:secrets.token_urlsafe(32) for p in PROVIDERS}
        self.clients={};self.pending={};self.codes={};self.access={};self.refresh={};self.windows={}
        self.provider=None;self.backend=None;self.project=None;self.idle=None
        self.public_host=None;self.origin=None;self.error=None;self.thread=None
        self.stop_event=threading.Event();self.temp=None;self.http=None;self.child=None;self.checked=set()
    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                if self.stop_event.is_set():raise self.runtime.Fail("Tunggu koneksi berhenti")
                return
            self.stop_event.clear();self.error=None;self.origin=None;self.public_host=None
            self.keys={p:secrets.token_urlsafe(32) for p in PROVIDERS}
            self.clients.clear();self.pending.clear();self.codes.clear();self.access.clear();self.refresh.clear();self.windows.clear();self.checked.clear()
            self.thread=threading.Thread(target=self.serve,daemon=True,name="qpeo-connection-hub");self.thread.start()
    def serve(self):
        try:
            self.temp=tempfile.TemporaryDirectory(prefix="qpeo-hub-")
            root=Path(self.temp.name);self.idle=Backend(self.runtime,IdleProject(self.runtime,root))
            self.http=HTTPServer(("127.0.0.1",0),self.handler());self.http.timeout=.25
            if self.local_only:
                self.origin=f"http://127.0.0.1:{self.http.server_port}"
            else:
                binary=self.runtime.tunnel_binary(False)
                conf=root/"cloudflared.yml";conf.write_text("{}\n")
                with (root/"tunnel.log").open("wb") as log:
                    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("TUNNEL_","CLOUDFLARED_","QUICK_TUNNEL_"))};env["HOME"]=str(root)
                    self.child=subprocess.Popen([binary,"tunnel","--config",str(conf),"--no-autoupdate","--url",f"http://127.0.0.1:{self.http.server_port}"],stdout=log,stderr=subprocess.STDOUT,env=env)
                    deadline=time.monotonic()+60
                    while not self.stop_event.is_set() and time.monotonic()<deadline:
                        if self.child.poll() is not None:raise RuntimeError("Tunnel berhenti sebelum siap")
                        with (root/"tunnel.log").open("rb") as f:
                            match=re.search(rb"https://([a-z0-9-]+\.trycloudflare\.com)(?![a-z0-9.\-])",f.read(131072))
                        if match:
                            self.public_host=match.group(1).decode();self.origin="https://"+self.public_host;break
                        self.stop_event.wait(.25)
                    if not self.origin and not self.stop_event.is_set():raise RuntimeError("Tunnel belum siap dalam 60 detik")
            while not self.stop_event.is_set():
                if self.child and self.child.poll() is not None:raise RuntimeError("Tunnel terputus")
                self.http.handle_request()
        except Exception as ex:self.error=str(ex)[:150]
        finally:
            with self.lock:
                self.origin=None
                self.detach()
                if self.http:self.http.server_close();self.http=None
                if self.idle:self.idle.close();self.idle=None
                if self.child and self.child.poll() is None:
                    self.child.terminate()
                    try:self.child.wait(timeout=5)
                    except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
                self.child=None
                if self.temp:self.temp.cleanup();self.temp=None
    def close(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive():self.thread.join(timeout=25)
    def attach(self,provider,project):
        with self.lock:
            if not self.origin or self.stop_event.is_set():raise self.runtime.Fail("Koneksi belum siap")
            if self.backend:raise self.runtime.Fail("Selesaikan proyek aktif dulu")
            project.refresh()
            self.backend=Backend(self.runtime,project);self.project=project;self.provider=provider
    def detach(self):
        with self.lock:
            if self.project:self.project.session.stop()
            old=self.backend;self.backend=None;self.project=None;self.provider=None
            if old:old.close()
    def resource(self,p):return self.origin+"/mcp/"+p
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
            return {"provider":p,"label":PROVIDERS[p],"ready":bool(self.origin and not self.stop_event.is_set()),"running":bool(self.thread and self.thread.is_alive()),"url":self.resource(p) if self.origin else None,"key":self.keys[p] if self.origin else None,"oauth":p in OAUTH,"verified":p in self.checked,"pending":rows,"error":self.error,"pairing":self.windows.get(p,0)>time.monotonic()}
    def approve(self,p,ident,approve):
        with self.lock:
            self.purge();rec=self.pending.get(ident)
            if not rec or rec["provider"]!=p or rec["decision"] is not None:raise self.runtime.Fail("Permintaan sudah kedaluwarsa")
            rec["decision"]=bool(approve)
    def revoke(self,p):
        with self.lock:
            self.keys[p]=secrets.token_urlsafe(32);self.checked.discard(p);self.windows.pop(p,None)
            for table in (self.pending,self.codes,self.access,self.refresh,self.clients):
                for k,v in list(table.items()):
                    if v["provider"]==p:table.pop(k,None)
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
        return response
    def start_auth(self,p,v):
        if self.windows.get(p,0)<=time.monotonic():raise ValueError("Open setup in Qpeo first")
        client=self.clients.get(v.get("client_id"))
        if not client or client["provider"]!=p or v.get("redirect_uri") not in client["redirect"]:raise ValueError("Invalid client or redirect")
        if v.get("response_type")!="code" or v.get("code_challenge_method")!="S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43}",v.get("code_challenge","")):raise ValueError("S256 PKCE required")
        if v.get("resource",self.resource(p))!=self.resource(p) or v.get("scope",SCOPE) not in ("",SCOPE):raise ValueError("Invalid MCP resource or scope")
        if not v.get("state") or len(v["state"])>1024:raise ValueError("OAuth state required")
        self.purge()
        if len(self.pending)>=8:raise ValueError("Too many pending approvals")
        ident=secrets.token_urlsafe(24)
        self.pending[ident]={"provider":p,"until":time.monotonic()+300,"client":v["client_id"],"redirect":v["redirect_uri"],"state":v["state"],"challenge":v["code_challenge"],"decision":None,"display":secrets.token_hex(3).upper()}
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
        elif (client["method"]=="client_secret_basic")!=bool(header) or not secret or not hmac.compare_digest(client["secret"],secret):raise ValueError("Invalid client secret")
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
        self.refresh[hash_token(refresh)]={"provider":p,"client":cid,"until":time.monotonic()+8*3600}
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
                try:self.wfile.write(body)
                except OSError:pass
                self.close_connection=True
            def body(self,typ,limit):
                lengths=self.headers.get_all("Content-Length",[])
                if len(lengths)!=1 or self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,8}",lengths[0]) or not 0<int(lengths[0])<=limit:raise ValueError("Invalid request size")
                if self.headers.get("Content-Type","").split(";")[0].strip().lower()!=typ:raise ValueError("Invalid content type")
                b=self.rfile.read(int(lengths[0]))
                if len(b)!=int(lengths[0]):raise ValueError("Incomplete request")
                return b
            def wait_page(self,p,ident,rec):
                if rec["decision"] is False:
                    hub.pending.pop(ident,None);self.reply(403,{"error":"Denied in Qpeo"});return
                if rec["decision"] is True:
                    hub.pending.pop(ident,None);code=secrets.token_urlsafe(32);hub.codes[hash_token(code)]={**rec,"until":time.monotonic()+60}
                    target=rec["redirect"]+"?"+urlencode({"code":code,"state":rec["state"],"iss":hub.issuer(p)})
                    self.reply(303,headers={"Location":target});return
                link="/auth/"+p+"/wait?"+urlencode({"id":ident})
                page='<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="2;url='+html.escape(link,quote=True)+'"><title>Qpeo approval</title><body style="font:18px system-ui;padding:24px;background:#11252f;color:#e8f7f2"><h1>Hubungkan '+PROVIDERS[p]+'</h1><p>Buka Qpeo. Cocokkan kode ini, lalu izinkan koneksi.</p><h2>'+rec["display"]+'</h2><p>Halaman akan lanjut otomatis setelah disetujui.</p></body>'
                self.reply(200,raw=page.encode(),ctype="text/html; charset=utf-8")
            def dispatch(self):
                with hub.lock:
                    hosts={f"127.0.0.1:{self.server.server_port}",hub.public_host}
                    if len(self.headers.get_all("Host",[]))!=1 or self.headers.get("Host") not in hosts or not hub.origin:
                        self.reply(403,{"error":"Invalid host"});return
                    if len(self.path)>4096:raise ValueError("Request path too long")
                    u=urlsplit(self.path)
                    if u.scheme or u.netloc or u.fragment:raise ValueError("Invalid path")
                    path=u.path
                    if path=="/mcp":path="/mcp/claude"
                    m=re.fullmatch(r"/mcp/(claude|chatgpt|gemini|custom)",path)
                    if m:
                        p=m.group(1)
                        if u.query:raise ValueError("No credentials in URL")
                        origins=self.headers.get_all("Origin",[])
                        if len(origins)>1 or (origins and origins[0] not in {hub.origin,ORIGINS.get(p)}):self.reply(403,{"error":"Invalid origin"});return
                        auth=self.headers.get_all("Authorization",[])
                        hub.purge()
                        if len(auth)!=1 or not auth[0].startswith("Bearer ") or not hub.auth(p,auth[0][7:]):
                            hdr='Bearer realm="Qpeo Local"'
                            if p in OAUTH:hdr+=', resource_metadata="'+hub.origin+'/.well-known/oauth-protected-resource/mcp/'+p+'"'
                            self.reply(401,{"error":"Authorization required"},{"WWW-Authenticate":hdr});return
                        backend=hub.backend if hub.provider==p and hub.project and hub.project.deadline>time.monotonic() else hub.idle
                        if not backend:self.reply(503,{"error":"No local backend"});return
                        if self.command not in ("POST","GET","DELETE"):self.reply(405,headers={"Allow":"POST, GET, DELETE"});return
                        b=self.body("application/json",hub.runtime.MAX_REQUEST) if self.command=="POST" else None
                        forwarded={"Authorization":"Bearer "+backend.token}
                        for name in ("Content-Type","Accept","Mcp-Session-Id","MCP-Protocol-Version","Mcp-Method","Mcp-Name"):
                            values=self.headers.get_all(name,[])
                            if len(values)>1:raise ValueError("Duplicate header")
                            if values:forwarded[name]=values[0]
                        c=http.client.HTTPConnection("127.0.0.1",backend.http.server_port,timeout=12)
                        try:
                            c.request(self.command,"/mcp",body=b,headers=forwarded)
                            r=c.getresponse();data=r.read(65537)
                            if len(data)>65536:raise ValueError("Response too large")
                            headers={k:v for k,v in r.getheaders() if k.lower() in ("mcp-session-id","allow")}
                            if r.status in (200,202) and self.command=="POST":hub.checked.add(p)
                            self.reply(r.status,raw=data,headers=headers,ctype=r.getheader("Content-Type","application/json"))
                        finally:c.close()
                        return
                    if self.command=="GET":
                        m=re.fullmatch(r"/\.well-known/oauth-protected-resource/mcp/(chatgpt|gemini)",path)
                        if m:
                            p=m.group(1);self.reply(200,{"resource":hub.resource(p),"authorization_servers":[hub.issuer(p)],"scopes_supported":[SCOPE],"bearer_methods_supported":["header"]});return
                        m=re.fullmatch(r"/(?:\.well-known/oauth-authorization-server/auth/(chatgpt|gemini)|auth/(chatgpt|gemini)/\.well-known/oauth-authorization-server)",path)
                        if m:
                            p=m.group(1) or m.group(2);issuer=hub.issuer(p)
                            self.reply(200,{"issuer":issuer,"authorization_endpoint":issuer+"/authorize","token_endpoint":issuer+"/token","registration_endpoint":issuer+"/register","revocation_endpoint":issuer+"/revoke","response_types_supported":["code"],"grant_types_supported":["authorization_code","refresh_token"],"code_challenge_methods_supported":["S256"],"token_endpoint_auth_methods_supported":["none","client_secret_basic","client_secret_post"],"scopes_supported":[SCOPE],"authorization_response_iss_parameter_supported":True});return
                        m=re.fullmatch(r"/auth/(chatgpt|gemini)/(authorize|wait)",path)
                        if m:
                            p,step=m.groups();hub.purge();v=one(u.query)
                            ident=hub.start_auth(p,v) if step=="authorize" else v.get("id","");rec=hub.pending.get(ident)
                            if not rec or rec["provider"]!=p:raise ValueError("Approval expired")
                            self.wait_page(p,ident,rec);return
                    if self.command=="POST" and not u.query:
                        m=re.fullmatch(r"/auth/(chatgpt|gemini)/(register|token|revoke)",path)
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
                            self.reply(200);return
                    self.reply(404,{"error":"Not found"})
            def handle_safe(self):
                try:self.dispatch()
                except (ValueError,TypeError,UnicodeError,OSError,http.client.HTTPException,RecursionError) as ex:self.reply(400,{"error":"invalid_request","error_description":str(ex)[:120]})
            do_GET=do_POST=do_DELETE=do_OPTIONS=handle_safe
        return Handler
