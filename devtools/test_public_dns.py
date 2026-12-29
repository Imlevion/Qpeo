"""Live public MCP smoke with a scoped DoH fallback equivalent to Android's.
Disposable idle project only; deliberately no model/account credentials.
"""
import http.client
import importlib.util
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import sys
import time
from urllib.parse import urlencode,urlsplit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"android/app/src/main/python"))
from qpeo_hub import Hub,PROVIDERS
spec=importlib.util.spec_from_file_location("qpeo_runtime",ROOT/"qpeo-universal.py")
runtime=importlib.util.module_from_spec(spec);sys.modules["qpeo_runtime"]=runtime;spec.loader.exec_module(runtime)
HOST=re.compile(r"[a-z0-9]+(?:-[a-z0-9]+){2,}\.trycloudflare\.com")
class VerifiedIPConnection(http.client.HTTPSConnection):
    def __init__(self,hostname,ip,timeout=5):
        super().__init__(hostname,443,timeout=timeout,context=ssl.create_default_context())
        self.ip=ip
    def connect(self):
        sock=socket.create_connection((self.ip,self.port),self.timeout)
        try:self.sock=self._context.wrap_socket(sock,server_hostname=self.host)
        except Exception:sock.close();raise

def fallback(host):
    outcomes=[]
    for resolver,ip,path in (("cloudflare-dns.com","1.1.1.1","/dns-query"),("dns.google","8.8.8.8","/resolve")):
        c=VerifiedIPConnection(resolver,ip)
        try:
            c.request("GET",path+"?"+urlencode({"name":host,"type":"A"}),headers={"Accept":"application/dns-json"})
            r=c.getresponse()
            if r.status!=200:outcomes.append(resolver+":"+str(r.status));continue
            data=json.loads(r.read(65536))
            iplist=[str(ipaddress.IPv4Address(a["data"])) for a in data.get("Answer",[]) if a.get("type")==1]
            if iplist:
                print("DoH fallback obtained a public DNS answer via "+resolver,flush=True)
                return iplist[0]
            outcomes.append(resolver+":DNS status "+str(data.get("Status")))
        except (OSError,ValueError) as ex:outcomes.append(resolver+":"+type(ex).__name__)
        finally:c.close()
    raise RuntimeError("Public DNS failed ("+", ".join(outcomes)+")")

cache={}
def probe(url,method,token,body):
    u=urlsplit(url)
    assert u.scheme=="https" and HOST.fullmatch(u.hostname) and not u.query and not u.username
    if u.hostname not in cache:
        try:cache[u.hostname]=socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)[0][4][0]
        except socket.gaierror:cache[u.hostname]=fallback(u.hostname)
    c=VerifiedIPConnection(u.hostname,cache[u.hostname])
    h={"Accept":"application/json, text/event-stream"}
    if token:h["Authorization"]="Bearer "+token
    if body is not None:h["Content-Type"]="application/json"
    try:
        c.request(method,u.path,body,headers=h)
        resp=c.getresponse()
        return resp.status,dict(resp.getheaders()),resp.read(65536).decode("utf-8","replace")
    finally:c.close()

hub=Hub(runtime,probe=probe,attempt_seconds=45)
hub.start()
try:
    until=time.monotonic()+125
    while time.monotonic()<until and not hub.ready and not hub.error:time.sleep(.5)
    if not hub.ready:raise AssertionError(hub.error or "Public DNS smoke timeout")
    assert all(hub.status(p)["ready"] for p in PROVIDERS)
    assert not hub.checked and hub.provider is None
    print("Live public DNS + MCP smoke: PASS, transport="+str(hub.transport),flush=True)
finally:hub.close()
