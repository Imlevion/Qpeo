"""Deterministic real loopback HTTP/OAuth test, never uses remote AI or tunnel."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import http.client
from urllib.parse import urlencode,urlsplit,parse_qs

repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/"android/app/src/main/python"))
import qpeo_hub
spec=importlib.util.spec_from_file_location("qpeo_runtime",repo/"qpeo-universal.py")
runtime=importlib.util.module_from_spec(spec);sys.modules["qpeo_runtime"]=runtime;spec.loader.exec_module(runtime)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    hub=qpeo_hub.Hub(runtime,local_only=True)
    hub.start()
    try:
        end=time.monotonic()+5
        while not hub.origin and time.monotonic()<end:time.sleep(.025)
        assert hub.origin
        port=urlsplit(hub.origin).port
        def req(method,path,body=None,token=None,headers=None):
            c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
            h=dict(headers or {})
            if token:h["Authorization"]="Bearer "+token
            if isinstance(body,dict):
                if h.get("Content-Type")=="application/x-www-form-urlencoded":body=urlencode(body)
                else:h["Content-Type"]="application/json";body=json.dumps(body)
            try:
                c.request(method,path,body=body,headers=h)
                r=c.getresponse();raw=r.read()
                return r.status,dict(r.getheaders()),json.loads(raw) if raw and "application/json" in r.getheader("Content-Type","") else raw
            finally:c.close()
        import socket
        with socket.create_connection(("127.0.0.1",port),timeout=3) as half:
            half.sendall(b"GET /mcp HTTP/1.1\r\n")
            assert req("GET","/mcp")[0]==401
        print("Half-open connection does not block MCP PASS")
        def rpc(p,token,method,params=None,sid=None):
            h={"Mcp-Session-Id":sid,"MCP-Protocol-Version":"2025-06-18"} if sid else {}
            return req("POST",qpeo_hub.ROUTES[p],{"jsonrpc":"2.0","id":1,"method":method,"params":params or {}},token,h)
        def init(p,token):
            st,h,body=rpc(p,token,"initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}})
            assert st==200 and "result" in body,(st,body)
            return h["Mcp-Session-Id"]
        def tool(p,token,sid,ops):
            return rpc(p,token,"tools/call",{"name":"qpeo","arguments":{"ops":ops}},sid)
        assert req("POST","/mcp/claude",{})[0]==401
        assert req("HEAD","/mcp")[0]==401
        for provider in qpeo_hub.PROVIDERS:hub.probe_mcp(provider)
        assert not hub.checked
        assert req("GET","/.well-known/oauth-protected-resource/chatgpt/mcp")[2]["resource"]==hub.resource("chatgpt")
        assert req("GET","/.well-known/oauth-authorization-server/auth/chatgpt")[2]["code_challenge_methods_supported"]==["S256"]
        def oauth(p,redirect,method,manual=False,omit_state=False,state_value="client-state"):
            prefix="/auth/"+p
            form={"Content-Type":"application/x-www-form-urlencoded"}
            # DCR not enabled until the user opens setup.
            data={"redirect_uris":[redirect],"token_endpoint_auth_method":method}
            assert req("POST",prefix+"/register",data)[0]==400
            hub.allow_pairing(p)
            assert req("POST",prefix+"/register",{"redirect_uris":["https://evil.example/oauth"]})[0]==400
            if manual:
                try:hub.manual_client(p,"https://evil.example/oauth");raise AssertionError("wrong redirect accepted")
                except ValueError:pass
                hub.manual_client(p,redirect)
                client={k:hub.manual_value(p,k) for k in ("client_id","client_secret")}
                assert hub.status(p)["manual_registered"] and "client_secret" not in hub.status(p)
                hub.manual_client(p,redirect)
                assert hub.manual_value(p,"client_id")==client["client_id"]
            else:
                st,_,client=req("POST",prefix+"/register",data);assert st==201,client
            verifier="A"*43
            args={"client_id":client["client_id"],"response_type":"code","redirect_uri":redirect,"state":state_value,"code_challenge":qpeo_hub.challenge(verifier),"code_challenge_method":"S256","resource":hub.resource(p)}
            missing_state={k:v for k,v in args.items() if k!="state"}
            if p!="gemini":assert req("GET",prefix+"/authorize?"+urlencode(missing_state))[0]==400
            if omit_state:
                args=missing_state
                assert req("GET",prefix+"/authorize?"+urlencode({**args,"code_challenge_method":"plain"}))[0]==400
                assert req("GET",prefix+"/authorize?"+urlencode({**args,"redirect_uri":"https://evil.example/oauth"}))[0]==400
                assert req("GET",prefix+"/authorize?"+urlencode({**args,"state":"x"*16385}))[0]==400
            st,_,page=req("GET",prefix+"/authorize?"+urlencode(args));assert st==200
            pending=hub.status(p)["pending"][0]
            assert pending["code"].encode() in page
            wait=prefix+"/wait?"+urlencode({"id":pending["id"]})
            assert req("GET",wait)[0]==200
            hub.approve(p,pending["id"],True)
            st,h,_=req("GET",wait);assert st==303
            q=parse_qs(urlsplit(h["Location"]).query);assert ("state" not in q if omit_state else q["state"]==[state_value]);assert q["iss"]==[hub.issuer(p)]
            tokenargs={"grant_type":"authorization_code","code":q["code"][0],"code_verifier":"B"*43,"redirect_uri":redirect,"client_id":client["client_id"],"resource":hub.resource(p)}
            auth={}
            if method=="client_secret_post":tokenargs["client_secret"]=client["client_secret"]
            elif method=="client_secret_basic":
                import base64
                auth={"Authorization":"Basic "+base64.b64encode((client["client_id"]+":"+client["client_secret"]).encode()).decode()}
            form={**form,**auth}
            assert req("POST",prefix+"/token",tokenargs,headers=form)[0]==400
            tokenargs["code_verifier"]=verifier
            st,_,tokens=req("POST",prefix+"/token",tokenargs,headers=form);assert st==200,tokens
            assert req("POST",prefix+"/token",tokenargs,headers=form)[0]==400
            return client,tokens,form
        claude,ctokens,cform=oauth("claude","https://claude.ai/api/mcp/auth_callback","none")
        chat,tokens,form=oauth("chatgpt","https://chatgpt.com/connector_platform_oauth_redirect","none")
        gem,gtokens,gform=oauth("gemini","https://oauth-redirect.googleusercontent.com/r/abcd","client_secret_post")
        hub.revoke("gemini")
        gem,gtokens,gform=oauth("gemini","https://oauth-redirect.googleusercontent.com/r/manual123","client_secret_post",manual=True,omit_state=True)
        hub.revoke("gemini")
        gem,gtokens,gform=oauth("gemini","https://oauth-redirect.googleusercontent.com/r/manual123","client_secret_post",manual=True,state_value="opaque+%/=_-"+"x"*8192)
        # Actual OAuth token, chunked MCP initializer and generic content type:
        # emulate HTTPS relay framing without touching any external account.
        packet=json.dumps({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"Gemini transport fixture","version":"1"}}}).encode()
        def framed(data,headers,token=gtokens["access_token"],provider="gemini"):
            return req("POST",qpeo_hub.ROUTES[provider],data,token,headers)
        for mime in ("application/json","application/octet-stream","application/json-rpc",""):
            headers={"Content-Type":mime} if mime else {}
            chunks=[packet[:19],packet[19:]]
            wire=b"".join(("%x\r\n"%len(c)).encode()+c+b"\r\n" for c in chunks)+b"0\r\n\r\n"
            # Explicit TE avoids automatic Content-Length.
            st,h,r=framed(wire,{**headers,"Transfer-Encoding":"chunked"})
            assert st==200 and r["result"]["protocolVersion"]=="2025-11-25",(st,r)
            sid=h["Mcp-Session-Id"]
            st,h,r=req("POST",qpeo_hub.ROUTES["gemini"],{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}},gtokens["access_token"],{"Mcp-Session-Id":sid,"MCP-Protocol-Version":"2025-11-25"})
            assert st==200 and r["result"]["tools"][0]["name"]=="qpeo"
        assert framed(packet,{"Content-Type":"application/octet-stream"})[0]==200
        assert framed(wire,{"Content-Type":"application/json","Transfer-Encoding":"chunked","Content-Length":str(len(wire))})[0]==400
        assert framed(b"40001\r\n",{"Content-Type":"application/json","Transfer-Encoding":"chunked"})[0]==400
        assert framed(b"not-hex\r\n",{"Content-Type":"application/json","Transfer-Encoding":"chunked"})[0]==400
        assert framed(packet,{"Content-Type":"text/html"})[0]==400
        assert hub.status("gemini")["mcp_diagnostic"]=="MCP POST: HTTP 400 — Invalid content type"
        assert framed(packet,{"Content-Type":"application/octet-stream"},ctokens["access_token"],"claude")[0]==400
        assert framed(wire,{"Content-Type":"application/json","Transfer-Encoding":"chunked"},"wrong-token")[0]==401
        # Client secret only available locally; check both standard authentication methods.
        import base64
        secret=gem["client_secret"];cid=gem["client_id"]
        basic="Basic "+base64.b64encode((cid+":"+secret).encode()).decode()
        assert hub.client_auth("gemini",{"client_id":cid},basic)==cid
        try:hub.client_auth("chatgpt",{"client_id":cid},basic);raise AssertionError("cross-provider OAuth")
        except ValueError:pass
        saved=[]
        hub.save_oauth=saved.append
        hub.persist_oauth()
        clone=qpeo_hub.Hub(runtime)
        clone.origin=hub.origin;clone.load_oauth=lambda:saved[-1];clone.restore_oauth()
        assert clone.auth("gemini",gtokens["access_token"])
        assert clone.manual["gemini"]==cid and clone.keys["claude"]==hub.keys["claude"]
        other_origin=qpeo_hub.Hub(runtime)
        other_origin.origin="https://other.invalid";other_origin.load_oauth=lambda:saved[-1];other_origin.restore_oauth()
        assert not other_origin.auth("gemini",gtokens["access_token"])
        ckey=hub.keys["claude"];akey=tokens["access_token"];gkey=gtokens["access_token"]
        assert rpc("claude",akey,"initialize")[0]==401
        assert rpc("chatgpt",gkey,"initialize")[0]==401
        idle=init("chatgpt",akey)
        assert tool("chatgpt",akey,idle,[{"tool":"tree","args":{}}])[2]["result"]["isError"]
        project1=root/"one";project1.mkdir();(project1/"main.js").write_text("let score=1;")
        state=root/"state1";state.mkdir()
        p1=runtime.RemoteProject(runtime.Engine(project1,root/"base",False),["main.js"],state,True)
        url=hub.resource("chatgpt")
        # Four bounded JPEG frames can exceed the former relay's 64 KiB cap.
        # Use valid JPEG marker payloads to check exact transport, independent of rendering.
        encoded=base64.b64encode(b"\xff\xd8"+b"x"*36000+b"\xff\xd9").decode()
        class VisualFixture:
            def owner_requirement(self,name,args):return None
            def operation(self,name,args):
                if name=="runtime_status":raise RuntimeError("private test detail")
                assert name=="viewport_watch"
                return {"content":[{"type":"image","mimeType":"image/jpeg","data":encoded} for _ in range(4)],"isError":False}
            def close(self):pass
        p1.runtime_bridge=VisualFixture()
        p1.compact_mobile=True
        hub.attach("chatgpt",p1)
        assert tool("chatgpt",akey,idle,[{"tool":"tree","args":{}}])[0]==404
        active=init("chatgpt",akey)
        if os.getenv("QPEO_LONG_SESSION")=="1":
            started=time.monotonic()
            for second in (0,30,60,90,120,150,180,203,215):
                time.sleep(max(0,started+second-time.monotonic()))
                st,_,result=tool("chatgpt",akey,active,[{"tool":"read","args":{"path":"main.js"}}])
                assert st==200 and not result["result"]["isError"],result
                print("Same authenticated MCP session",round(time.monotonic()-started,1),"s",flush=True)
        for _ in range(24):init("chatgpt",akey)
        assert rpc("chatgpt",akey,"tools/list",sid=active)[0]==200
        assert "404" in hub.failures["chatgpt"]
        with socket.create_connection(("127.0.0.1",port),timeout=3) as stalled:
            stalled.sendall((f"POST {qpeo_hub.ROUTES['chatgpt']} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {akey}\r\nContent-Type: application/json\r\nContent-Length: 128\r\n\r\n"+"{").encode())
            time.sleep(.1)
            assert rpc("chatgpt",akey,"tools/list",sid=active)[0]==200
        print("Session survives initialization churn and stalled upload PASS")
        st,_,r=tool("chatgpt",akey,active,[{"tool":"viewport_watch","args":{"count":4}}])
        assert st==200 and len(r["result"]["content"])==4 and all(b["data"]==encoded for b in r["result"]["content"])
        st,_,failure=tool("chatgpt",akey,active,[{"tool":"runtime_status","args":{}}])
        assert st==200 and failure["result"]["isError"] and "RuntimeError" in str(failure) and "private test detail" not in str(failure)
        assert rpc("chatgpt",akey,"tools/list",sid=active)[0]==200
        assert hub.stats["tool_errors"]>=1 and hub.stats["tool_calls"]>=2
        assert hub.stats["last_tool_error_s"]>=0
        del p1.runtime_bridge
        st,_,r=tool("chatgpt",akey,active,[{"tool":"read","args":{"path":"main.js"}}]);assert st==200 and not r["result"]["isError"]
        rev=json.loads(r["result"]["content"][0]["text"])["results"][0]["result"]["sha256"]
        st,_,r=tool("chatgpt",akey,active,[{"tool":"edit","args":{"path":"main.js","sha256":rev,"changes":[{"old":"score=1","new":"score=2"}]}}]);assert st==200 and not r["result"]["isError"]
        assert (project1/"main.js").read_text()=="let score=1;"
        other=init("gemini",gkey)
        assert tool("gemini",gkey,other,[{"tool":"read","args":{"path":"main.js"}}])[2]["result"]["isError"]
        hub.switch_provider("gemini")
        assert hub.project is p1 and hub.provider=="gemini" and not p1.known
        assert tool("chatgpt",akey,active,[{"tool":"tree","args":{}}])[0]==404
        assert tool("gemini",gkey,other,[{"tool":"tree","args":{}}])[0]==404
        switched=init("gemini",gkey)
        st,_,r=tool("gemini",gkey,switched,[{"tool":"read","args":{"path":"main.js"}}])
        assert st==200 and "score=2" in r["result"]["content"][0]["text"]
        assert (project1/"main.js").read_text()=="let score=1;"
        hub.switch_provider("chatgpt")
        assert tool("chatgpt",akey,active,[{"tool":"tree","args":{}}])[0]==404
        hub.detach()
        assert p1.apply(p1.changed())["verified"] and (project1/"main.js").read_text()=="let score=2;"
        project2=root/"two";project2.mkdir();state2=root/"state2";state2.mkdir()
        p2=runtime.RemoteProject(runtime.Engine(project2,root/"base",False),[],state2,True)
        hub.attach("chatgpt",p2)
        assert hub.resource("chatgpt")==url
        assert tool("chatgpt",akey,active,[{"tool":"tree","args":{}}])[0]==404
        active2=init("chatgpt",akey)
        assert tool("chatgpt",akey,active2,[{"tool":"write","args":{"path":"index.html","text":"<h1>second</h1>"}}])[2]["result"]["isError"] is False
        hub.detach();assert p2.apply(p2.changed())["verified"]
        assert (project2/"index.html").exists() and not (project1/"index.html").exists()
        st,_,ref=req("POST","/auth/chatgpt/token",{"grant_type":"refresh_token","client_id":chat["client_id"],"refresh_token":tokens["refresh_token"]},headers=form)
        assert st==200 and rpc("chatgpt",akey,"initialize")[0]==401
        assert init("chatgpt",ref["access_token"])
        assert req("POST","/auth/chatgpt/revoke",{"client_id":chat["client_id"],"token":ref["access_token"]},headers=form)[0]==200
        assert rpc("chatgpt",ref["access_token"],"initialize")[0]==401
        assert req("POST","/auth/chatgpt/token",{"grant_type":"refresh_token","client_id":chat["client_id"],"refresh_token":ref["refresh_token"]},headers=form)[0]==400
        assert init("claude",ckey)
        hub.revoke("claude");assert rpc("claude",ckey,"initialize")[0]==401
        assert init("claude",hub.keys["claude"])
        print("Connection Hub: PASS (OAuth DCR/PKCE/local consent, provider isolation, reuse, verified apply, revocation; no model)")
    finally:hub.close()


# Simulate Cloudflare handing out a URL that cannot actually reach the server.
# TCP fails before readiness; QUIC forwards real HTTP requests to the loopback.
from unittest.mock import patch
import threading
class FakeTunnel:
    def __init__(self,args,stdout=None,**kwargs):
        self.dead=False
        self.protocol=args[args.index("--protocol")+1]
        attempts.append(self.protocol)
        self.host=self.protocol+"-probe-test-host.trycloudflare.com"
        stdout.write(("https://api.trycloudflare.com\nhttps://"+self.host+"\n").encode());stdout.flush()
    def poll(self):return 0 if self.dead else None
    def terminate(self):self.dead=True
    def wait(self,timeout=None):return 0
    def kill(self):self.dead=True

attempts=[];seen=[];probe_entered=threading.Event();proceed=threading.Event()
hub=None
def public_probe(address,method,token,body):
    parsed=urlsplit(address)
    assert parsed.scheme=="https" and parsed.hostname.endswith(".trycloudflare.com")
    if parsed.hostname.startswith("http2-"):
        probe_entered.set();proceed.wait(2)
        return 503,{},'unreachable'
    seen.append((method,parsed.path))
    conn=http.client.HTTPConnection("127.0.0.1",hub.http.server_port,timeout=3)
    h={"Host":parsed.hostname,"Accept":"application/json, text/event-stream"}
    if token:h["Authorization"]="Bearer "+token
    if body is not None:h["Content-Type"]="application/json"
    try:
        conn.request(method,parsed.path,body=body,headers=h)
        resp=conn.getresponse()
        return resp.status,dict(resp.getheaders()),resp.read().decode()
    finally:conn.close()

with patch.object(qpeo_hub.subprocess,"Popen",FakeTunnel),patch.object(runtime,"tunnel_binary",lambda _: "fake"):
    hub=qpeo_hub.Hub(runtime,probe=public_probe,attempt_seconds=2.4)
    hub.start()
    try:
        assert probe_entered.wait(3)
        assert hub.origin and not hub.status("claude")["ready"]
        assert hub.status("claude")["url"] is None and hub.status("claude")["key"] is None
        proceed.set()
        end=time.monotonic()+9
        while not hub.status("gemini")["ready"] and not hub.error and time.monotonic()<end:time.sleep(.05)
        assert hub.status("gemini")["ready"],hub.error
        assert attempts==["http2","quic"],attempts
        for p,path in qpeo_hub.ROUTES.items():
            assert ("GET",path) in seen and ("POST",path) in seen
            assert hub.status(p)["url"].endswith("/mcp")
            if p in qpeo_hub.OAUTH:assert ("GET","/.well-known/oauth-protected-resource"+path) in seen
        assert not hub.checked
    finally:hub.close()
    assert not hub.thread.is_alive()
    # A URL alone must never trigger ready or be shown after both failures.
    hub=qpeo_hub.Hub(runtime,probe=lambda *args:(503,{},"unreachable"),attempt_seconds=.65)
    hub.start();hub.thread.join(8)
    assert not hub.thread.is_alive() and not hub.status("chatgpt")["ready"]
    assert hub.status("chatgpt")["url"] is None and "503" in hub.error
print("Public tunnel readiness: PASS (unreachable assigned URL hidden, protocol fallback, real local MCP forwarding, all providers, failure cleanup)")
