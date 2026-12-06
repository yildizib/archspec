"""Optional source-only JPA mapping evidence producer (not an ORM runtime)."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from ..core import SpecError, canonical


from .java_jpa_metadata import JPA, KINDS, RELATIONS, TYPES, annotations, extract

def generate(model,c):
    roots=c.get("source_roots")
    if not isinstance(roots,list) or not roots or not all(isinstance(x,str) for x in roots):raise SpecError("java_jpa_scanner requires source_roots array")
    roots=[Path(x).resolve() for x in roots]
    if any(not r.is_dir() for r in roots):raise SpecError("JPA source root not found")
    files=sorted({p.resolve() for r in roots for p in r.rglob("*.java") if p.resolve().is_relative_to(r) and p.name not in {"module-info.java","package-info.java"}})
    if not files:raise SpecError("no Java sources found")
    if any("\n" in str(p) or "\r" in str(p) for p in files):raise SpecError("unsupported newline in Java path")
    timeout=c.get("timeout_seconds",120)
    if type(timeout)!=int or not 1<=timeout<=600:raise SpecError("timeout_seconds must be 1..600")
    def display(p):
        i=next(i for i,r in enumerate(roots) if p.is_relative_to(r))
        return (f"root{i+1}/" if len(roots)>1 else "")+p.relative_to(roots[i]).as_posix()
    hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with tempfile.TemporaryDirectory() as d:
        manifest=Path(d)/"sources.txt";manifest.write_text("\n".join(map(str,files)),encoding="utf-8")
        try:
            proc=subprocess.run(["java",str(Path(__file__).with_name("JpaSourceScanner.java")),str(manifest)],capture_output=True,text=True,encoding="utf-8",timeout=timeout,check=True)
            raw=json.loads(proc.stdout)
        except (OSError,subprocess.SubprocessError,ValueError) as exc:raise SpecError("JPA source parsing failed (Java 17+ with compiler module required): "+str(exc)+(("\n"+exc.stderr[-1500:]) if isinstance(exc,subprocess.CalledProcessError) and exc.stderr else "")) from exc
    for x in raw["classes"]+raw["errors"]:
        if x["file"]:
            x["file"]=display(Path(x["file"]))
    schema=c.get("default_schema","")
    if not isinstance(schema,str):raise SpecError("default_schema must be a string")
    evidence=extract(raw,c.get("naming","identity"),schema)
    if any(hashlib.sha256(p.read_bytes()).hexdigest()!=digest for p,digest in hashes.items()):
        raise SpecError("Java source changed during scanning; rerun against a stable checkout")
    evidence["scanned_files"]=len(files)
    evidence["source_files"]=[{"path":display(p),"sha256":digest} for p,digest in hashes.items()]
    return {"schema-evidence.json":canonical(evidence)}
