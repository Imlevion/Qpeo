"""Exercise Android private stdin relay protocol with mock helper and real local MCP."""
import importlib.util, os, sys, tempfile, time, subprocess
from pathlib import Path
from urllib.parse import urlsplit
repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/"android/app/src/main/python"))
from qpeo_settings import panel_html
from qpeo_hub import Hub,PROVIDERS
spec=importlib.util.spec_from_file_location("qpeo_runtime",repo/"qpeo-universal.py")
runtime=importlib.util.module_from_spec(spec);sys.modules[spec.name]=runtime;spec.loader.exec_module(runtime)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for language in ("en","id"):
        html=panel_html(runtime.PANEL_HTML,language)
        assert html.count('id="settings"')==1 and 'qpeo://token' in html
        subprocess.run(["node","--check"],input=html.split("<script>")[1].split("</script>")[0],text=True,check=True)
    binary=root/"libqpeorelay.so"
    os.environ["QPEO_ANDROID_TUNNEL_BINARY"]=str(binary)
    for p in [*PROVIDERS,"invalid"]:
        host="sample.ngrok-free.dev" if p!="invalid" else "example.invalid"
        binary.write_text("#!/usr/bin/env python3\nimport time,sys\nassert len(sys.argv)==2 and sys.stdin.readline().strip()=='mock'\nprint("+repr(host)+",flush=True)\ntime.sleep(20)\n")
        binary.chmod(0o700)
        hub=Hub(runtime)
        hub.credential=lambda:"mock"
        hub.target=p if p!="invalid" else "claude"
        def probe(url,method,token,body):
            assert urlsplit(url).hostname=="sample.ngrok-free.dev"
            return hub.request_public("http://127.0.0.1:"+str(hub.http.server_port)+urlsplit(url).path,method,token,body)
        hub.probe=probe
        hub.start()
        try:
            until=time.monotonic()+6
            while time.monotonic()<until and not (hub.ready or hub.error):time.sleep(.05)
            if p=="invalid":assert hub.error and not hub.ready and not hub.status("claude")["url"]
            else:assert hub.ready and hub.status(p)["url"].endswith("/mcp"),hub.error
            if p=="claude":
                # POST can be healthy even after multiple failed GET health checks.
                assert not hub.confirm_loss(time.monotonic())
                original_probe=hub.probe
                def disconnected(*args):raise OSError("offline")
                hub.probe=disconnected
                assert hub.confirm_loss(time.monotonic())
                hub.inflight=1
                assert not hub.confirm_loss(time.monotonic())
                hub.inflight=0;hub.probe=original_probe
                # Same host and session after a loss longer than the first four attempts.
                from types import SimpleNamespace
                project=SimpleNamespace(deadline=time.monotonic()+20,session=SimpleNamespace(stop=lambda:None))
                with hub.lock:hub.project=project
                connect=hub.connect_account
                failures=[]
                def reconnect(folder,host):
                    if len(failures)<5:
                        failures.append(host);raise OSError("simulated signal loss")
                    return connect(folder,host)
                hub.connect_account=reconnect
                hub.retry_delays=(.02,.04)
                token=hub.keys["claude"]
                first=hub.child;first.kill();first.wait(timeout=3)
                until=time.monotonic()+10
                while time.monotonic()<until and getattr(hub,"last_transport",None)!="ngrok restored":time.sleep(.1)
                assert hub.ready and hub.child is not first and hub.last_transport=="ngrok restored"
                assert hub.project is project and hub.keys["claude"]==token and len(failures)==5
                assert not hub.status("claude")["reconnecting"]
                hub.project=None
                print("Prolonged relay reconnect preserves grant and token PASS")
                hub.http.shutdown()
                until=time.monotonic()+5
                while time.monotonic()<until and not hub.http_thread.is_alive():time.sleep(.1)
                hub.probe_mcp("claude")
        finally:hub.close()
print("Account helper protocol and local MCP: PASS (simulated relay)")

if __name__=="__main__":
    from test_studio import check
    check()
