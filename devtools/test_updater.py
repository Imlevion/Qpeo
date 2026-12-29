import importlib.util
import tempfile
import json
from pathlib import Path

spec=importlib.util.spec_from_file_location("qpeo_updater",Path("qpeo-updater.py"))
u=importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
code={name:("VERSION='0.7.0'\n# "+name).encode() for name in u.FILES}
commit="a"*40; tree="b"*40
def fetch(url, max_bytes=u.MAX):
    if url.endswith("/commits/main"):
        return json.dumps({"sha":commit,"commit":{"tree":{"sha":tree}}}).encode()
    if url.endswith("/git/trees/"+tree):
        return json.dumps({"tree":[{"path":n,"type":"blob","mode":"100644","size":len(data),"sha":u.blob_hash(data)} for n,data in code.items()]}).encode()
    return code[url.rsplit("/",1)[-1]]
u.get=fetch
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);src=root/"src";src.mkdir();home=root/"home";home.mkdir()
    c,v=u.stage(src)
    assert c==commit and all(x=="0.7.0" for x in v.values())
    first=home/u.FILES[0];first.write_bytes(b"VERSION='0.6.0'\n")
    u.install(home,src,root/"backup")
    assert first.read_bytes()==code[u.FILES[0]]
    assert (home/u.FILES[1]).read_bytes()==code[u.FILES[1]]
    u.restore(home,root/"backup")
    assert first.read_bytes()==b"VERSION='0.6.0'\n" and not (home/u.FILES[1]).exists()
    def tampered(url,max_bytes=u.MAX):
        data=fetch(url,max_bytes)
        return data+b"bad" if url.endswith(u.FILES[0]) else data
    u.get=tampered
    try:u.stage(src)
    except u.Failure:pass
    else:raise AssertionError("Tampered file accepted")
def approval(tool,args):
    return {"method":"mcpServer/elicitation/request","kind":"mcp","tool":"qpeo."+tool,"arguments":json.dumps(args)}
assert u.allowed(approval("read",{"path":"calculator.py"}))
assert u.allowed(approval("edit",{"path":"calculator.py","changes":[{"old":"a - b","new":"a + b"}]}))
assert not u.allowed(approval("edit",{"path":"calculator.py","changes":[{"old":"a - b","new":"bad"}]}))
assert not u.allowed(approval("read",{"path":"/etc/passwd"}))
assert not u.allowed(approval("bash_run",{"script":"pwd"}))
assert not u.allowed(approval("batch",{"ops":[{"tool":"read","args":{"path":"calculator.py"}},{"tool":"write","args":{"path":"other.txt","text":"abc"}}]}))
print("PASS updater pin, Git blob verification, backup/restore, fixture-only consent")
