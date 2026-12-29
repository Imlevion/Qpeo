"""Optional live smoke on a clean CI runner. No real project, model, account or credentials."""
import importlib.util
from pathlib import Path
import sys
import time

repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/"android/app/src/main/python"))
from qpeo_hub import Hub, PROVIDERS
spec=importlib.util.spec_from_file_location("qpeo_runtime",repo/"qpeo-universal.py")
runtime=importlib.util.module_from_spec(spec);sys.modules["qpeo_runtime"]=runtime;spec.loader.exec_module(runtime)
hub=Hub(runtime,attempt_seconds=45)
hub.start()
try:
    until=time.monotonic()+120
    while time.monotonic()<until and not hub.ready and not hub.error:time.sleep(.5)
    if not hub.ready:raise AssertionError(hub.error or "Public tunnel readiness timed out")
    assert all(hub.status(p)["ready"] for p in PROVIDERS)
    assert hub.provider is None and not hub.checked
    print("Live public tunnel MCP: PASS; transport="+str(hub.transport)+"; providers="+str(len(PROVIDERS)),flush=True)
finally:hub.close()
