"""Private durable workspace journals. Restoring a draft never grants remote access."""
import json,os,re,secrets,shutil,tempfile
from pathlib import Path

def atomic_json(path,data):
    fd,name=tempfile.mkstemp(prefix=".journal-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(data,f,ensure_ascii=False,separators=(",",":"))
            f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)

class Draft:
    def __init__(self,root,id=None):
        self.root=Path(root)
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.id=id or secrets.token_hex(12)
        if not re.fullmatch(r"[0-9a-f]{24}",self.id):raise ValueError("Invalid draft identifier")
        directory=self.root/self.id
        if id is None:directory.mkdir(mode=0o700)
        if not directory.is_dir() or directory.resolve()!=directory:raise ValueError("Invalid draft directory")
        self.name=str(directory)
        self.manifest=directory/"manifest.json"
    def cleanup(self):shutil.rmtree(self.name)
    def write(self,project,task):
        atomic_json(self.manifest,{"version":1,"folder":str(project.original.root),"workspace":project.workspace_id,
            "baseline":project.baseline,"scope_bytes":project.scope_bytes,"write":project.write_enabled,
            "revision":project.preview_revision,"task":task})
    def read(self):
        if self.manifest.is_symlink() or self.manifest.stat().st_size>4*1024*1024:raise ValueError("Invalid draft journal")
        data=json.loads(self.manifest.read_text())
        if data.get("version")!=1:raise ValueError("Unknown draft version")
        return data
    @classmethod
    def list(cls,root):
        result=[]
        if root.is_dir():
            for directory in sorted(root.iterdir())[:80]:
                try:
                    draft=cls(root,directory.name);row=draft.read()
                    result.append({"draft":draft.id,"path":row["folder"],"name":Path(row["folder"]).name})
                except (OSError,ValueError,KeyError,TypeError):continue
        return result

def restore(runtime,draft):
    row=draft.read()
    folder=runtime.remote_project_root(Path(row["folder"]))
    base=Path(draft.name)
    if not isinstance(row["baseline"],dict) or len(row["baseline"])>10000 or type(row["write"]) is not bool:raise ValueError("Invalid draft")
    project=runtime.RemoteProject.__new__(runtime.RemoteProject)
    project.original=runtime.Engine(folder,runtime.BASE,False)
    project.write_enabled=row["write"];project.public_host=None;project.known={};project.baseline=dict(row["baseline"])
    scope=row["scope_bytes"]
    if type(scope) is not int or not runtime.MAX_FILE<=scope<=512*runtime.MAX_FILE:raise ValueError("Invalid draft scope")
    project.scope_bytes=scope
    stage=base/"stage"
    if stage.resolve()!=stage or not stage.is_dir():raise ValueError("Missing draft source")
    project.e=runtime.Engine(stage,base/"state",False);project.e.transport="webmcp-workspace"
    # Recover a create that completed just before the journal was atomically updated.
    # Hidden/private paths and non-text files are never silently exposed.
    for p in stage.rglob("*"):
        if p.is_dir():continue
        label=p.relative_to(stage).as_posix()
        if label not in project.baseline:
            runtime.remote_project_path(project.e,label)
            project.baseline[label]=None
    total=0
    for label,before in project.baseline.items():
        if before is not None and (not isinstance(before,str) or not re.fullmatch("[0-9a-f]{64}",before)):raise ValueError("Invalid source baseline")
        path=runtime.remote_project_path(project.e,label)
        raw,txt=project.e.data(path);runtime.remote_secret_guard(txt);total+=len(raw)
    if len(project.baseline)>10000 or total>scope:raise ValueError("Draft exceeds project budget")
    project.stage_bytes=total
    project.session=runtime.WorkspaceSession(project.e,project.e.state/"staging-backups")
    project.session.arm(project.write_enabled);project.session.max_calls=None;project.session.stop()
    project.deadline=0;project.preview_revision=int(row["revision"]);project.preview_frame=None;project.preview_capable=True
    project.workspace_id=row["workspace"]
    if not re.fullmatch("[0-9a-f]{16}",project.workspace_id):raise ValueError("Invalid workspace ID")
    project.instructions=runtime.RemoteProject.instructions+" Restored staged workspace; read current files before editing."
    return folder,project,row.get("task","")
