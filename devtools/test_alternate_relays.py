"""Public smoke, disposable idle MCP only; no project, user key or model."""
import concurrent.futures
import importlib.util
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo / "android/app/src/main/python"))
from qpeo_hub import Hub, PROVIDERS
spec = importlib.util.spec_from_file_location("qpeo_runtime", repo / "qpeo-universal.py")
runtime = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runtime
spec.loader.exec_module(runtime)

CANDIDATES = [
    ("localhost.run", "localhost.run", 22, "nokey", 80, "ed25519",
     "SHA256:pG6qrBxubYfWa1Zadu/V0NUgjEDiBds/7e2xzte/QNM",
     r"[a-z0-9-]+\.(?:lhr\.life|localhost\.run|lhr\.rocks)"),
    ("Pinggy", "free.pinggy.io", 443, "http", 0, "rsa",
     "SHA256:nFd5rfJMGuZXvfeRzJ/BtT3TfksAxTWMajcrHRcI7AM",
     r"[a-z0-9.-]+\.(?:a\.pinggy\.link|run\.pinggy-free\.link|free\.pinggy\.net|pinggy\.link)"),
]

def run(candidate):
    name, host, port, user, forward, kind, fingerprint, domain = candidate
    hub = Hub(runtime, local_only=True)
    proc = None
    phase = "host key"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            known = root / "known_hosts"
            keys = subprocess.run(["ssh-keyscan", "-T", "8", "-p", str(port), "-t", kind, host],
                                  capture_output=True, timeout=12).stdout
            known.write_bytes(keys)
            check = subprocess.run(["ssh-keygen", "-lf", str(known)], capture_output=True, timeout=5)
            fingerprints = {line.split()[1] for line in check.stdout.decode().splitlines() if len(line.split()) > 1}
            if fingerprints != {fingerprint}:
                raise RuntimeError("Pinned host key missing or different")
            phase = "local MCP"
            hub.start()
            until = time.monotonic() + 8
            while not hub.ready and time.monotonic() < until:
                time.sleep(.1)
            if not hub.ready:
                raise RuntimeError("Local startup failed")
            local_port = hub.http.server_port
            key = root / "identity"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True, timeout=5)
            phase = "SSH tunnel"
            log = root / "relay.log"
            with log.open("wb") as out:
                proc = subprocess.Popen(["ssh", "-T", "-p", str(port), "-o", "StrictHostKeyChecking=yes",
                    "-o", "UserKnownHostsFile="+str(known), "-o", "BatchMode=yes",
                    "-o", "IdentitiesOnly=yes", "-i", str(key), "-o", "ConnectTimeout=8",
                    "-o", "ServerAliveInterval=15", "-o", "ExitOnForwardFailure=yes",
                    "-R", f"{forward}:127.0.0.1:{local_port}", user+"@"+host],
                    stdin=subprocess.DEVNULL, stdout=out, stderr=out)
                until = time.monotonic()+25
                match = None
                while time.monotonic() < until:
                    raw = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", log.read_text(errors="replace"))
                    match = re.search(r"https?://("+domain+r")(?=[/\s\x1b]|$)", raw, re.I)
                    if match or proc.poll() is not None: break
                    time.sleep(.3)
                if not match:
                    raise RuntimeError("No relay hostname")
                origin = "https://"+match.group(1).lower()
                with hub.lock:
                    hub.public_host = urlsplit(origin).hostname
                    hub.origin = origin
                    hub.ready = False
                phase = "public HTTPS MCP"
                until = time.monotonic()+35
                last = None
                while time.monotonic() < until:
                    try:
                        for p in PROVIDERS: hub.probe_mcp(p)
                        assert hub.provider is None and not hub.checked
                        print(name+": PASS (TLS, auth, initialize, OAuth discovery, all four MCP routes; idle only)", flush=True)
                        return True
                    except Exception as ex:
                        last = ex
                        time.sleep(2)
                raise RuntimeError(type(last).__name__+(": "+str(last) if isinstance(last, RuntimeError) and str(last).startswith(("MCP HTTP", "OAuth discovery HTTP")) else ""))
    except Exception as ex:
        print(name+": FAIL at "+phase+" ("+type(ex).__name__+
              (": "+str(ex) if isinstance(ex,RuntimeError) else "")+")", flush=True)
        return False
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
        hub.close()

with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    passed = list(pool.map(run, CANDIDATES))
sys.exit(0 if any(passed) else 1)
