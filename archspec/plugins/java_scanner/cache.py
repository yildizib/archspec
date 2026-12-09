"""Opt-in content-addressed cache; conservative compilation-unit/module granularity."""
import hashlib,json,os,shutil,tempfile
from pathlib import Path
from ...core import SpecError,canonical
def digest_file(h,p):
    h.update(str(p.absolute()).encode());h.update(b"\0")
    try:
        with p.open("rb") as f:
            for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    except OSError as e:raise SpecError(f"cannot fingerprint cache input: {p}: {e}") from e
    h.update(b"\0")
def digest_path(h,p):
    p=Path(p).resolve()
    if p.is_file():digest_file(h,p)
    elif p.is_dir():
        for f in sorted(p.rglob("*")):
            if f.is_symlink() and f.is_dir():raise SpecError("cache cannot fingerprint symlink directory in classpath")
            if f.is_file():digest_file(h,f)
    else:raise SpecError(f"cache input missing: {p}")
def fingerprint(m,c):
    h=hashlib.sha256()
    h.update(canonical({"model":m,"config":{k:v for k,v in c.items() if k!="cache_dir"}}).encode())
    folder=Path(__file__).parent
    # Invalidate cached evidence when the actual scanner implementation, assets,
    # shared package matcher or the frozen core moves or changes.
    files = [
        *folder.glob("*.py"), *folder.glob("*.java"), *folder.glob("*.gradle"),
        *(folder.parent / "java_jpa_scanner").glob("*.py"),
        folder.parent / "common" / "java_support.py",
    ]
    for p in sorted(files): digest_file(h,p)
    digest_file(h,folder.parent.parent/"core"/"__init__.py")
    roots=[Path(x).resolve() for x in c.get("source_roots",[])]
    # Include exact selected files as well as the inventory: changes, adds and removals invalidate.
    files=sorted({p.resolve() for r in roots for p in r.rglob("*.java") if p.resolve().is_relative_to(r)})
    if "source_files" in c:
        h.update(canonical([str(path) for path in files]).encode())
        selected={Path(x).resolve() for x in c["source_files"]}
        if not selected<=set(files):raise SpecError("source_files outside source roots")
        # Named compilation uses sourcepath roots for javac module resolution.
        # Any implicitly visible source can influence semantics, so hash the entire inventory.
        if not any(x.name=="module-info.java" for x in selected):files=sorted(selected)
    for p in files:digest_file(h,p)
    for key in ("classpath","module_path"):
        for p in c.get(key,[]):digest_path(h,p)
    if c.get("project_dir") and (Path(c["project_dir"])/"pom.xml").is_file():digest_file(h,Path(c["project_dir"])/"pom.xml")
    if c.get("backend","compiler")!="lexical":
        exe=shutil.which(c.get("java","java"))
        if not exe:raise SpecError("Java executable unavailable")
        exe=Path(exe).resolve();digest_file(h,exe)
        home=exe.parent.parent
        # Full runtime/compiler image plus release platform data. Never trust timestamp alone.
        for p in (home/"release",home/"lib/modules",home/"lib/ct.sym"):
            if p.is_file():digest_file(h,p)
        if not (home/"lib/modules").is_file():raise SpecError("cache requires identifiable JDK installation; use actual JDK java binary")
    return h.hexdigest()
def run_cached(m,c,scan):
    directory=c.get("cache_dir")
    if directory is None:return scan(m,c)
    if not isinstance(directory,str) or not directory:raise SpecError("cache_dir must be a nonempty path")
    p=Path(directory).resolve();p.mkdir(parents=True,exist_ok=True)
    cfg={k:v for k,v in c.items() if k!="cache_dir"}
    key=fingerprint(m,cfg);dest=p/(key+".json")
    try:
        record=json.loads(dest.read_text(encoding="utf-8"))
        if record.get("key")==key and record.get("checksum")==hashlib.sha256(record["evidence"].encode()).hexdigest():
            ev=json.loads(record["evidence"])
            if fingerprint(m,cfg)==key:
                ev["cache"]={"hit":True,"key":key,"granularity":"compilation-unit-group"}
                return {"evidence.json":canonical(ev)}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):pass
    output=scan(m,cfg);ev=json.loads(output["evidence.json"])
    stable=fingerprint(m,cfg)==key
    if not stable:raise SpecError("Java scan inputs changed during analysis; retry against stable sources/classpath")
    # Do not reuse compiler failures, skipped or unresolved records.
    stored=not any(ev.get(k) for k in ("compiler_errors","unmapped_files","unresolved_references","skipped_files"))
    if stored:
        value=output["evidence.json"];record={"key":key,"checksum":hashlib.sha256(value.encode()).hexdigest(),"evidence":value}
        with tempfile.NamedTemporaryFile(dir=p,mode="w",encoding="utf-8",delete=False) as f:
            json.dump(record,f);tmp=Path(f.name)
        try:os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
    ev["cache"]={"hit":False,"key":key,"stored":stored,"granularity":"compilation-unit-group"}
    return {"evidence.json":canonical(ev)}
