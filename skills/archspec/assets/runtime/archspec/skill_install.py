"""Install the project-local ArchSpec skill; never changes user/global settings."""
from pathlib import Path
import hashlib,json,os,shutil,tempfile,uuid
from datetime import datetime,timezone
from . import __version__

AGENTS={"codex":".agents","opencode":".opencode","claude":".claude"}
MANIFEST=".archspec-install.json"
PACKAGE=Path(__file__).resolve().parent

class InstallError(ValueError): pass

def _sha(data):return hashlib.sha256(data).hexdigest()

def _files(root):
    """Return hashes of regular files; reject symlinks and non-regular entries."""
    if root.is_symlink() or not root.is_dir():raise InstallError(f"not a regular skill directory: {root}")
    result={}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():raise InstallError(f"symlink in skill: {p}")
        if p.is_dir():continue
        if not p.is_file():raise InstallError(f"non-regular file in skill: {p}")
        rel=p.relative_to(root).as_posix()
        if rel.startswith("assets/runtime/") and ("__pycache__" in p.relative_to(root).parts or p.suffix==".pyc"):continue
        if rel!=MANIFEST:result[rel]=_sha(p.read_bytes())
    return result

def _check_path(root,relative):
    """Refuse to traverse symlinks or non-directory ancestors."""
    p=root
    for part in relative.parts:
        p=p/part
        if p.is_symlink():raise InstallError(f"refusing symlink target/ancestor: {p}")
        if p.exists() and not p.is_dir():raise InstallError(f"not a directory: {p}")
    return p

def skill_files():
    """Self-contained source-only runtime without recursive wheel embedding."""
    bundle=PACKAGE/"skill_bundle"
    if not (bundle/"SKILL.template.md").is_file():raise InstallError("skill bundle missing; install the full ArchSpec distribution")
    files={}
    for p in sorted(bundle.rglob("*")):
        if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts:
            rel=p.relative_to(bundle).as_posix()
            files["SKILL.md" if rel=="SKILL.template.md" else rel]=p.read_bytes()
    for p in sorted(PACKAGE.rglob("*")):
        if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts and p.suffix in {".py",".java",".gradle",".md",".yaml",".toml"}:
            rel=p.relative_to(PACKAGE).as_posix()
            files["assets/runtime/archspec/"+rel]=p.read_bytes()
    files["assets/runtime/run.py"]=b'import sys\nsys.dont_write_bytecode = True\nfrom archspec.__main__ import main\nif __name__ == "__main__":\n    raise SystemExit(main())\n'
    return files

def _manifest(files):
    return {"format":1,"version":__version__,"files":{k:_sha(v) for k,v in sorted(files.items())}}

def _managed_unchanged(target,actual):
    p=target/MANIFEST
    try:
        if p.is_symlink() or not p.is_file():return False
        old=json.loads(p.read_text(encoding="utf-8"))
        return old.get("format")==1 and old.get("files")==actual
    except (OSError,ValueError,AttributeError):return False

def _write_stage(folder,files,manifest):
    for name,data in files.items():
        p=folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    (folder/MANIFEST).write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")

def install(project,agents=None,force=False,dry_run=False):
    """Return a deterministic plan/result; preserve changed installations in backups."""
    root=Path(project).expanduser().resolve()
    if not root.is_dir():raise InstallError(f"project directory does not exist: {root}")
    agents=list(agents or ["all"])
    if any(a not in {*AGENTS,"all"} for a in agents):raise InstallError("unknown agent")
    selected=list(AGENTS) if "all" in agents else [a for a in AGENTS if a in agents]
    files=skill_files();manifest=_manifest(files);expected=manifest["files"]
    plan=[]
    for agent in selected:
        relative=Path(AGENTS[agent])/"skills"/"archspec"
        target=_check_path(root,relative)
        actual=None
        if not target.exists():status="install"
        else:
            try:actual=_files(target)
            except InstallError:
                if not force:raise
            if actual==expected:status="unchanged"
            elif actual is not None and _managed_unchanged(target,actual):status="update"
            elif force:status="replace"
            else:raise InstallError(f"existing customized or unmanaged skill: {target}; use --force to preserve it in a backup before replacing")
        plan.append({"agent":agent,"path":str(target),"action":status})
    # Validate all destinations and backup paths before any writes.
    if any(x["action"] in {"update","replace"} for x in plan):
        backup_root=_check_path(root,Path(".archspec")/"skill-backups")
    else:backup_root=None
    if dry_run:return {"project":str(root),"version":__version__,"dry_run":True,"results":plan}
    # Staging on the same filesystem and rollback across destinations on error.
    stages=[];completed=[]
    try:
        for item in plan:
            if item["action"]=="unchanged":continue
            dest=Path(item["path"])
            _check_path(root,dest.relative_to(root))
            dest.parent.mkdir(parents=True,exist_ok=True)
            stage=Path(tempfile.mkdtemp(prefix=".archspec-stage-",dir=dest.parent))
            stages.append(stage);_write_stage(stage,files,manifest)
            backup=None
            if dest.exists():
                if item["action"]=="install":raise InstallError(f"destination appeared during install: {dest}")
                _check_path(root,backup_root.relative_to(root))
                backup_root.mkdir(parents=True,exist_ok=True)
                stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:8]
                backup=backup_root/(item["agent"]+"-"+stamp)
                dest.rename(backup)
            try:stage.rename(dest)
            except OSError:
                if backup is not None:backup.rename(dest)
                raise
            completed.append((dest,backup))
            if backup is not None:item["backup"]=str(backup)
            item["action"]={"install":"installed","update":"updated","replace":"replaced"}[item["action"]]
    except (OSError,InstallError):
        for dest,backup in reversed(completed):
            if dest.is_dir() and not dest.is_symlink():shutil.rmtree(dest)
            if backup is not None:backup.rename(dest)
        raise
    finally:
        for stage in stages:
            if stage.is_dir():shutil.rmtree(stage)
    return {"project":str(root),"version":__version__,"dry_run":False,"results":plan}
