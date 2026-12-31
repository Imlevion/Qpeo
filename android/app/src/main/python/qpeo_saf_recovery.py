"""Owner-approved SAF retry with write-ahead journal and revision preflight."""
import json,os,re,shutil,tempfile
from pathlib import Path

def records(runtime,engine,backup):
    if not isinstance(backup,str) or not re.fullmatch(r"[0-9a-f]{12}",backup):raise ValueError("Invalid backup ID")
    path=engine.state/"remote-project-backups"/backup/"manifest.json"
    if path.resolve()!=path or not path.is_file() or path.stat().st_size>8*runtime.MAX_FILE:raise ValueError("Recovery manifest unavailable")
    rows=json.loads(path.read_text())
    if not isinstance(rows,list) or not 1<=len(rows)<=10000:raise ValueError("Invalid recovery manifest")
    seen=set()
    for row in rows:
        label=row["path"]
        runtime.remote_project_path(engine,label)
        if label in seen or not re.fullmatch(r"[0-9]{1,5}",row["file"]):raise ValueError("Invalid recovery row")
        seen.add(label)
        for v in (row["before"],row["after"]):
            if v is not None and (not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{64}",v)):raise ValueError("Invalid recovery revision")
        if row["after"] is None:raise ValueError("Missing reviewed revision")
    return rows

def prepare(runtime,engine,backup):
    """Save only reviewed after-bytes prior to touching the external tree."""
    rows=records(runtime,engine,backup)
    root=runtime.BASE/"android-recovery";root.mkdir(mode=0o700,exist_ok=True)
    out=root/backup
    if out.exists():raise ValueError("Recovery ID already exists")
    tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=root))
    try:
        for row in rows:
            raw=engine.data(runtime.remote_project_path(engine,row["path"]))[0]
            if runtime.digest(raw)!=row["after"]:raise ValueError("Reviewed file changed")
            with (tmp/row["file"]).open("xb") as f:
                f.write(raw);f.flush();os.fsync(f.fileno())
        (tmp/"format").write_text("reviewed-bytes-v1")
        tmp.rename(out)
        return rows
    finally:
        if tmp.exists():shutil.rmtree(tmp)

def retry(runtime,engine,bridge,backup,read_doc,encoded):
    """Preflight every file before writing any. Retrying after a crash is safe."""
    rows=records(runtime,engine,backup)
    root=runtime.BASE/"android-recovery"/backup
    if not root.is_dir() or root.resolve()!=root:raise ValueError("Local recovery copy unavailable")
    modern=(root/"format").is_file()
    plans=[]
    for row in rows:
        target=root/(row["file"] if modern else row["path"])
        if target.resolve()!=target or not target.is_file() or target.stat().st_size>runtime.MAX_FILE:raise ValueError("Reviewed recovery file unavailable")
        after=target.read_bytes()
        if runtime.digest(after)!=row["after"]:raise ValueError("Recovery integrity failure")
        raw=read_doc(bridge,row["path"])
        actual=None if raw is None else runtime.digest(raw)
        if actual not in (row["before"],row["after"]):raise ValueError("External file changed; no retry writes: "+row["path"])
        if actual!=row["after"]:plans.append((row,raw,after))
    for row,before,after in plans:
        bridge.write(row["path"],encoded(after),encoded(before))
        actual=read_doc(bridge,row["path"])
        if actual is None or runtime.digest(actual)!=row["after"]:raise ValueError("External post-write verification failed: "+row["path"])
    # Verify both pre-existing completed rows and newly written rows.
    for row in rows:
        raw=read_doc(bridge,row["path"])
        if raw is None or runtime.digest(raw)!=row["after"]:raise ValueError("External file changed during retry: "+row["path"])
    return rows
