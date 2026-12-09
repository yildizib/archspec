"""Optional JDK-backed source scanner. Only this plugin launches Java."""
import base64, os, subprocess, tempfile
from pathlib import Path
from ..common.java_support import PackageMatcher
from ...core import SpecError,canonical

from .profile import (
    release_value, pom_release, document_profile, document_release,
    pom_profile, compilation_profile,
)

def _generate(m,c):
    raw=c.get("source_roots")
    if not isinstance(raw,list) or not raw or not all(isinstance(x,str) for x in raw):
        raise SpecError("source_roots must be a nonempty array")
    roots=[Path(x).resolve() for x in raw]
    if any(not r.is_dir() for r in roots): raise SpecError("source root missing")
    matcher=PackageMatcher(m,c);bindings=matcher.bindings;match=matcher.package
    files=sorted({f.resolve() for r in roots for f in r.rglob("*.java") if f.resolve().is_relative_to(r)})
    candidates = set(files)
    if "source_files" in c:
        requested=c["source_files"]
        if not isinstance(requested,list) or any(not isinstance(x,str) for x in requested): raise SpecError("invalid source_files")
        chosen={Path(x).resolve() for x in requested}
        if not chosen<=set(files): raise SpecError("source_files must be within source_roots")
        files=sorted(chosen)
    if not files: raise SpecError("no Java source files")
    descriptors=[f for f in files if f.name=="module-info.java"]
    if len(descriptors)>1:raise SpecError("multiple JPMS descriptors in one compilation; use per-module build_model or build resolver")
    if any("\n" in str(f) or "\r" in str(f) for f in files): raise SpecError("source path contains a newline")
    cp=c.get("classpath",[])
    if not isinstance(cp,list) or any(not isinstance(x,str) or not Path(x).exists() or os.pathsep in str(Path(x).resolve()) for x in cp):
        raise SpecError("classpath entries must be existing paths")
    timeout=c.get("timeout_seconds",120)
    if type(timeout)!=int or not 1<=timeout<=900: raise SpecError("timeout_seconds must be 1..900")
    java=c.get("java","java")
    if not isinstance(java,str): raise SpecError("java must be executable path/name")
    profile,release_source=compilation_profile(c)
    release=profile["release"]
    mp=c.get("module_path",[])
    if not isinstance(mp,list) or any(not isinstance(x,str) or not Path(x).exists() or os.pathsep in str(Path(x).resolve()) for x in mp):raise SpecError("module_path entries must be existing paths")
    jpms=c.get("jpms_modules",{})
    if not isinstance(jpms,dict) or any(k not in m["components"] or not isinstance(v,str) or not v for k,v in jpms.items()) or len(set(jpms.values()))!=len(jpms):raise SpecError("jpms_modules must bind distinct module names to component IDs")
    module_component={v:k for k,v in jpms.items()}
    helper=Path(__file__).with_name("SourceScanner.java")
    with tempfile.TemporaryDirectory() as temp:
        manifest=Path(temp)/"sources.txt"
        manifest.write_text("\n".join(map(str,files))+"\n",encoding="utf-8")
        # Explicit empty classpath if none configured. Disable environment-injected JVM options.
        env={k:v for k,v in os.environ.items() if k not in {"JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS","_JAVA_OPTIONS","CLASSPATH"}}
        try:
            proc=subprocess.run([java,str(helper),str(manifest),os.pathsep.join(str(Path(x).resolve()) for x in cp) or temp,str(release) if release is not None else "",str(profile["source"] or ""),str(profile["target"] or ""),os.pathsep.join(str(Path(x).resolve()) for x in mp),os.pathsep.join(str(x) for x in roots) if descriptors else ""],
                                text=True,encoding="utf-8",errors="replace",capture_output=True,timeout=timeout,env=env,cwd=temp)
        except (OSError,subprocess.TimeoutExpired) as e: raise SpecError(f"Java compiler scanner unavailable: {e}") from e
    if proc.returncode!=0 and release is not None and "release version" in proc.stderr and "not supported" in proc.stderr:
        raise SpecError(f"Java release {release} unsupported by selected runtime; select a full JDK with ct.sym via java config. No fallback to incompatible API.")
    if proc.returncode!=0: raise SpecError("Java compiler scanner failed: "+proc.stderr[-3000:])
    def display(path):
        p=Path(path)
        for i,r in enumerate(roots):
            if p.is_relative_to(r): return (f"root{i+1}/" if len(roots)>1 else "")+str(p.relative_to(r))
        return p.name if path else ""
    units={}; edges={}; errors=[]; modules={}; directives=[]; descriptor_files=set()
    try:
        for line in proc.stdout.splitlines():
            kind,*args=line.split("\t")
            args=[base64.b64decode(x,validate=True).decode("utf-8") for x in args]
            if kind=="UNIT":
                f,pkg=args; units[f]=match(pkg)
            elif kind=="EDGE":
                f,src,tgt,ref,ln,col=args
                a,b=match(src),match(tgt)
                if a and b and a!=b: edges.setdefault((a,b),set()).add((display(f),int(ln),int(col),ref))
            elif kind=="MODULE":
                f,name,opened=args;descriptor_files.add(f);modules[name]={"name":name,"open":opened=="true","file":display(f),"directives":[]}
            elif kind=="DIRECTIVE":
                f,name,directive,subject,details,ln=args
                directives.append((f,name,directive,subject,details,int(ln)))
            elif kind=="ERROR":
                f,ln,msg=args; errors.append({"file":display(f),"line":int(ln),"message":msg})
            else: raise ValueError("unknown record")
    except (ValueError,UnicodeError) as e: raise SpecError("invalid compiler scanner output") from e
    for f,name,kind,subject,details,ln in directives:
        modules[name]["directives"].append({"kind":kind,"subject":subject,"details":details,"line":ln})
        a,b=module_component.get(name),module_component.get(subject)
        if kind=="requires" and a and b and a!=b:
            edges.setdefault((a,b),set()).add((display(f),ln,1,"JPMS requires "+subject))
    found={x for x in units.values() if x}|{module_component[n] for n in modules if n in module_component}
    unmapped=sorted(display(f) for f,v in units.items() if not v)
    required={k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
    required|={r[s] for r in m["relations"].values() if r["mode"]=="dependency" for s in ("from","to")}
    required|={r[s] for r in m["rules"].values() if r["kind"]=="forbid" and r["mode"]=="dependency" for s in ("from","to")}
    missing=(required|set(bindings))-found
    complete=not errors and not missing and not unmapped and len(units)+len(descriptor_files)==len(files)
    excluded = sorted(display(f) for f in candidates.difference(files))
    if c.get("require_full_roots", False) and excluded:
        complete = False
    evidence={"source_roots":list(map(str, roots)), "selected_files":len(files),
              "excluded_file_paths":excluded, "excluded_files":len(excluded), "scope":"JDK compiler-resolved Java source type/member references among mapped packages; no annotation processing, reflection, DI runtime or generated code; unused imports excluded",
              "backend":"jdk-compiler","java_release":release,"java_profile":profile,"release_source":release_source,"jpms_modules":list(modules.values()),"jpms_binding":jpms,"module_path_entries":len(mp),"jpms_source_path":bool(descriptors),"package_matching":matcher.mode,"exact_packages":sorted(matcher.exact),"covered_modes":["dependency"] if complete else [],
              "discovered_files":len(candidates),"scanned_file_paths":sorted(display(f) for f in set(units)|descriptor_files),"scanned_files":len(units)+len(descriptor_files),"mapped_components":sorted(found),"missing_components":sorted(missing),
              "unmapped_files":unmapped,"compiler_errors":errors,
              "relations":[{"from":a,"to":b,"mode":"dependency","origins":[{"file":f,"line":ln,"column":col,"reference":ref} for f,ln,col,ref in sorted(v)]} for (a,b),v in sorted(edges.items())]}
    return {"evidence.json":canonical(evidence)}


def generate(m,c):
    from .cache import run_cached
    return run_cached(m,c,_generate)
