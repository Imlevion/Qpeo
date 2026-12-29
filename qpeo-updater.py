#!/usr/bin/env python3
"""Qpeo on-demand updater. Stage, test, and install only with local consent."""
import argparse
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = "Imlevion/Qpeo"
API = "https://api.github.com/repos/" + REPO
RAW = "https://raw.githubusercontent.com/" + REPO
FILES = ("qpeo-universal.py", "qpeo-web.py")
STORAGE = Path.home() / ".qpeo-updater"
MAX = 512_000

class Failure(Exception):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Failure("Redirect jaringan ditolak.")

def get(url, max_bytes=MAX):
    if not (url.startswith(API + "/") or url.startswith(RAW + "/")):
        raise Failure("URL di luar repository ditolak.")
    req = urllib.request.Request(url, headers={"User-Agent":"QpeoUpdater/0.1", "Accept":"application/vnd.github+json" if url.startswith(API) else "text/plain"})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as r:
        data = r.read(max_bytes + 1)
    if len(data)>max_bytes:
        raise Failure("Respons melebihi batas.")
    return data

def blob_hash(data):
    return hashlib.sha1(("blob %d\0" % len(data)).encode()+data).hexdigest()

def version(data):
    m=re.search(rb"^VERSION\s*=\s*['\"]([0-9]+\.[0-9]+\.[0-9]+)['\"]",data,re.M)
    if not m:
        raise Failure("Versi source tidak dikenal.")
    return m.group(1).decode()

def stage(dest):
    meta=json.loads(get(API+"/commits/main"))
    commit=meta["sha"]
    tree_sha=meta["commit"]["tree"]["sha"]
    if not re.fullmatch("[a-f0-9]{40}",commit) or not re.fullmatch("[a-f0-9]{40}",tree_sha):
        raise Failure("Commit tidak valid.")
    tree=json.loads(get(API+"/git/trees/"+tree_sha))
    objects={x["path"]:x for x in tree["tree"]}
    result={}
    for name in FILES:
        obj=objects.get(name,{})
        if obj.get("type")!="blob" or obj.get("mode")!="100644":
            raise Failure("File release tidak valid: "+name)
        data=get(RAW+"/"+commit+"/"+name)
        if blob_hash(data)!=obj.get("sha") or len(data)!=obj.get("size"):
            raise Failure("Verifikasi blob gagal: "+name)
        ast.parse(data.decode("utf-8"),filename=name)
        result[name]=version(data)
        (dest/name).write_bytes(data)
    return commit,result

def run(args, timeout):
    env=os.environ.copy()
    for name in ("OPENAI_API_KEY","CODEX_API_KEY","AZURE_OPENAI_API_KEY"):
        env.pop(name,None)
    proc=subprocess.run([sys.executable,*map(str,args)],env=env,timeout=timeout)
    if proc.returncode:
        raise Failure("Pemeriksaan gagal (exit %d)." % proc.returncode)

BUGGY = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
TESTS = """import unittest
from calculator import add

class CalculatorTests(unittest.TestCase):
    def test_positive(self): self.assertEqual(add(2, 3), 5)
    def test_mixed(self): self.assertEqual(add(-5, 2), -3)
    def test_zero(self): self.assertEqual(add(0, 0), 0)
"""

def allowed(approval):
    """Consent covers only the generated fixture and exact expected code repair."""
    if approval.get("method")!="mcpServer/elicitation/request" or approval.get("kind")!="mcp":
        return False
    try: args=json.loads(approval["arguments"])
    except (TypeError,ValueError,KeyError): return False
    if not isinstance(args,dict): return False
    def op(tool,a):
        if not isinstance(a,dict): return False
        if tool=="read":
            return a.get("path") in ("calculator.py","test_calculator.py") and set(a)<= {"path","start","lines"} and a.get("start",1)==1
        if tool=="edit":
            if a.get("path")!="calculator.py" or set(a)-{"path","changes","sha256"}: return False
            if "sha256" in a and a["sha256"]!=hashlib.sha256(BUGGY.encode()).hexdigest(): return False
            cs=a.get("changes")
            if not isinstance(cs,list) or len(cs)!=1 or not isinstance(cs[0],dict) or set(cs[0])!={"old","new"}:return False
            old,new=cs[0]["old"],cs[0]["new"]
            return isinstance(old,str) and isinstance(new,str) and bool(old) and BUGGY.count(old)==1 and BUGGY.replace(old,new,1)==FIXED
        return False
    tool=approval.get("tool","")
    if tool=="qpeo.batch":
        if set(args)!={"ops"} or not isinstance(args["ops"],list) or not 1<=len(args["ops"])<=3:
            return False
        return all(isinstance(x,dict) and set(x)=={"tool","args"} and op(x["tool"],x["args"]) for x in args["ops"])
    return tool.startswith("qpeo.") and op(tool[5:],args)

def live_test(src, fixture):
    if not shutil.which("codex"):
        raise Failure("Codex CLI belum tersedia.")
    (fixture/"calculator.py").write_text(BUGGY,encoding="utf-8")
    (fixture/"test_calculator.py").write_text(TESTS,encoding="utf-8")
    spec=importlib.util.spec_from_file_location("qpeo_candidate_web",src/"qpeo-web.py")
    w=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    d=w.Desk(fixture,src/"qpeo-universal.py",False)
    d.note_root=fixture.parent/"notes"
    approved=denied=0
    prompt="Use only qpeo.read to inspect calculator.py (and test_calculator.py if needed), then qpeo.edit to fix add so it sums a and b. Preserve all other code. Do not run shell or tests; the local harness runs them. No other files or tools. Reply briefly."
    try:
        d.start(prompt,".",effort="eco")
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            s=d.snapshot()
            for a in s.get("approvals",[]):
                decision=allowed(a)
                d.approve(a["id"],decision)
                approved+=int(decision);denied+=int(not decision)
            if not s["busy"]:break
            time.sleep(.15)
        else:
            raise Failure("Uji model melewati batas waktu; tidak diulang otomatis.")
        s=d.snapshot()
        result=fixture/"calculator.py"; tests=fixture/"test_calculator.py"
        activity=s.get("activity",[])
        names={a.get("name") for a in activity if a.get("status")=="completed"}
        code_ok=all(x.is_file() and not x.is_symlink() for x in (result,tests)) and result.read_bytes()==FIXED.encode() and tests.read_bytes()==TESTS.encode()
        tool_ok=({"qpeo.read","qpeo.edit"}.issubset(names) or "qpeo.batch" in names) and s.get("turn_mcp_failed",0)==0
        test_ok=False
        if code_ok and tool_ok and not denied and not s.get("error"):
            # Only execute the exact expected source and the unmodified local test fixture.
            test_ok=subprocess.run([sys.executable,"-m","unittest","discover","-s",str(fixture),"-v"],cwd=fixture,timeout=10).returncode==0
        passed=code_ok and tool_ok and test_ok and not denied and not s.get("error")
        print(json.dumps({"live_test":"PASS" if passed else "FAIL","actual_code_edit":code_ok,"unit_tests":"3/3" if test_ok else "not passed","model":s.get("model"),"reasoning":s.get("applied_effort"),"mcp_calls":s.get("turn_mcp_calls"),"approved_fixture_operations":approved,"denied_operations":denied,"usage":s.get("turn_usage"),"error":s.get("error"),"tools":[{"name":a.get("name"),"status":a.get("status")} for a in activity]},ensure_ascii=False),flush=True)
        if not passed:
            raise Failure("Uji AI nyata gagal; produksi tetap tidak berubah.")
    finally:
        d.disconnect()

def atomic_write(path,data,mode=0o700):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise Failure("Target tidak aman: "+path.name)
    fd,t=tempfile.mkstemp(prefix=".qpeo-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(t,mode)
        os.replace(t,path)
    finally:
        if os.path.exists(t):os.unlink(t)

def snapshot(home, backup):
    backup.mkdir(parents=True,mode=0o700)
    records={}
    for name in FILES:
        p=home/name
        if p.is_symlink() or (p.exists() and not p.is_file()):
            raise Failure("File produksi tidak aman: "+name)
        if p.exists():
            data=p.read_bytes()
            (backup/name).write_bytes(data)
            records[name]={"present":True,"sha256":hashlib.sha256(data).hexdigest(),"mode":p.stat().st_mode&0o777}
        else:records[name]={"present":False}
    (backup/"backup.json").write_text(json.dumps(records))
    return records

def restore(home,backup):
    rec=json.loads((backup/"backup.json").read_text())
    for n in FILES:
        p=home/n
        if p.is_symlink() or (p.exists() and not p.is_file()):
            raise Failure("Target rollback tidak aman: "+n)
        v=rec[n]
        if v["present"]:
            data=(backup/n).read_bytes()
            if hashlib.sha256(data).hexdigest()!=v["sha256"]:
                raise Failure("Backup rusak: "+n)
    for n in FILES:
        if rec[n]["present"]:
            atomic_write(home/n,(backup/n).read_bytes(),rec[n]["mode"])
        else:(home/n).unlink(missing_ok=True)

def install(home,src,backup):
    snapshot(home,backup)
    try:
        for name in FILES:atomic_write(home/name,(src/name).read_bytes())
    except BaseException:
        restore(home,backup)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true",help="Offer real authenticated AI smoke test (uses provider quota)")
    p.add_argument("--rollback",action="store_true",help="Restore most recent backup after approval")
    a=p.parse_args()
    os.umask(0o077)
    home=Path.home()
    if STORAGE.is_symlink():raise Failure("Storage updater tidak aman.")
    STORAGE.mkdir(exist_ok=True)
    backups=STORAGE/"backups"
    if backups.is_symlink():raise Failure("Storage backup tidak aman.")
    backups.mkdir(exist_ok=True)
    if a.rollback:
        choices=sorted(p for p in backups.iterdir() if p.is_dir() and not p.is_symlink() and (p/"backup.json").is_file())
        if not choices:raise Failure("Tidak ada backup.")
        if input("Pulihkan backup terakhir? [y/N] ").strip().lower()=="y":
            restore(home,choices[-1]);print("Rollback selesai. Restart Workbench bila berjalan.")
        return
    with tempfile.TemporaryDirectory(prefix="qpeo-update-") as tmp:
        src=Path(tmp)/"source";src.mkdir()
        fixture=Path(tmp)/"fixture";fixture.mkdir()
        commit,versions=stage(src)
        print("Qpeo GitHub development:",commit[:12],versions)
        print("Tes ini hanya menggunakan fixture sementara, tanpa file proyek pribadi.")
        if a.live:print("Uji AI nyata akan menggunakan satu turn Codex dengan reasoning hemat; dapat melibatkan beberapa panggilan model dan memakai kuota.")
        if input("Setujui jalankan pemeriksaan kandidat ini? [y/N] ").strip().lower()!="y":
            print("Dibatalkan; tidak ada perubahan produksi.");return
        run([src/"qpeo-universal.py","--self-test"],120)
        run([src/"qpeo-web.py","--engine",src/"qpeo-universal.py","--workspace",fixture,"--doctor"],180)
        if a.live:live_test(src,fixture)
        print("Pemeriksaan kandidat selesai.")
        if input("Pasang kedua file ke HOME setelah backup? [y/N] ").strip().lower()!="y":
            print("Produksi tetap tidak berubah.");return
        for n in FILES:
            target=home/n
            if target.exists() and tuple(map(int,version(target.read_bytes()).split("."))) > tuple(map(int,versions[n].split("."))):
                raise Failure("Menolak downgrade: "+n)
        backup=backups/(time.strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(3))
        install(home,src,backup)
        print("Update selesai. Backup:",backup.name)
        print("Restart Workbench bila sedang berjalan; updater tidak mematikan proses aktif.")
if __name__=="__main__":
    try:main()
    except (Failure, OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt, EOFError) as ex:
        print("Qpeo updater:",str(ex),file=sys.stderr);sys.exit(1)
