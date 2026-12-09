"""Resolve trusted Maven/Gradle build metadata; never invoked by the core."""
import json, os, shutil, subprocess, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from ...core import SpecError,canonical
from .profile import document_profile, release_value

def _run(cmd,root,timeout):
    try:
        r=subprocess.run(cmd,cwd=root,text=True,encoding="utf-8",errors="replace",capture_output=True,timeout=timeout)
    except (OSError,subprocess.TimeoutExpired) as e:
        raise SpecError(f"Java build resolver could not run {Path(cmd[0]).name}: {e}") from e
    if r.returncode:
        # Build output can include sensitive settings; do not copy it into evidence.
        raise SpecError(f"{Path(cmd[0]).name} metadata resolution failed (exit {r.returncode}); run the corresponding build tool locally to inspect diagnostics. For reactor dependencies, prepare current artifacts first.")
    return r

def _executable(kind,root,c):
    specified=c.get("build_executable")
    if specified is not None:
        if not isinstance(specified,str) or not specified: raise SpecError("build_executable must be a nonempty string")
        p=Path(specified)
        if p.is_absolute() or "/" in specified or "\\" in specified:
            return str((root/p).resolve())
        return specified
    wrapper=root/("mvnw" if kind=="maven" else "gradlew")
    if wrapper.is_file():
        if not os.access(wrapper,os.X_OK): raise SpecError(f"wrapper not executable: {wrapper.name}; set build_executable or fix permissions")
        return str(wrapper)
    exe=shutil.which("mvn" if kind=="maven" else "gradle")
    if not exe: raise SpecError(f"{kind} executable/wrapper unavailable")
    return exe

def _settings(c):
    root=Path(c.get("project_dir",".")).resolve()
    if not root.is_dir(): raise SpecError("project_dir not found")
    kind=c.get("build")
    maven=(root/"pom.xml").is_file()
    gradle=any((root/x).is_file() for x in ("build.gradle","build.gradle.kts","settings.gradle","settings.gradle.kts"))
    if kind=="auto":
        if maven==gradle: raise SpecError("build auto requires exactly one detected Maven or Gradle build")
        kind="maven" if maven else "gradle"
    if kind not in {"maven","gradle"}: raise SpecError("build must be maven, gradle or auto")
    if (kind=="maven" and not maven) or (kind=="gradle" and not gradle): raise SpecError(f"{kind} build file not found")
    args=c.get("build_args",[])
    if not isinstance(args,list) or any(not isinstance(x,str) or not x or "\n" in x for x in args):
        raise SpecError("build_args must contain command arguments")
    offline=c.get("offline",False)
    if type(offline)!=bool: raise SpecError("offline must be boolean")
    if type(c.get("prepare",False))!=bool: raise SpecError("prepare must be boolean")
    timeout=c.get("build_timeout_seconds",180)
    if type(timeout)!=int or not 1<=timeout<=1800: raise SpecError("build_timeout_seconds must be 1..1800")
    return root,kind,_executable(kind,root,c),args,offline,timeout

def _custom_roots(root,c,module_id):
    extras=c.get("module_source_roots",{})
    if not isinstance(extras,dict): raise SpecError("module_source_roots must be a table of module IDs to arrays")
    values=extras.get(module_id,[])
    if not isinstance(values,list) or any(not isinstance(x,str) for x in values):
        raise SpecError("module_source_roots values must be arrays of paths relative to project_dir")
    paths=[(root/x).resolve() for x in values]
    if any(not p.is_dir() or not p.is_relative_to(root) for p in paths): raise SpecError(f"{module_id}: extra source roots must exist inside project_dir")
    return paths

def _maven(root,exe,args,offline,timeout,c,temp):
    # Resolve the effective POM of each module with Maven itself (inheritance,
    # properties and active profiles). Resolve dependency classpath per module.
    base=[exe,"-B","-N"]+(["-o"] if offline else [])+args
    if c.get("prepare",False):
        _run([exe,"-B"]+(["-o"] if offline else [])+args+["-f",str(root/"pom.xml"),"-Dmaven.test.skip=true","install"],root,timeout)
    queue=[root/"pom.xml"]; visited=set(); modules=[]; skipped=[]
    while queue:
        pom=queue.pop(0).resolve()
        if pom in visited: continue
        if not pom.is_file() or not pom.is_relative_to(root): raise SpecError("Maven reactor module outside project_dir or missing POM")
        visited.add(pom)
        index=len(visited)
        ep=temp/f"effective-{index}.xml"
        _run(base+["-f",str(pom),"help:effective-pom",f"-Doutput={ep}"],root,timeout)
        try:
            document=ET.parse(ep).getroot()
        except (OSError,ET.ParseError) as e: raise SpecError("Maven did not produce readable effective POM") from e
        for node in document.iter(): node.tag=node.tag.rsplit("}",1)[-1]
        if document.tag!="project": raise SpecError("expected one Maven effective POM per module")
        module_id=str(pom.parent.relative_to(root))
        for item in document.findall("./modules/module"):
            if not item.text: raise SpecError("empty Maven module declaration")
            p=(pom.parent/item.text.strip()).resolve()
            queue.append(p/"pom.xml" if p.is_dir() else p)
        if document.findtext("packaging","jar")=="pom":
            skipped.append(module_id); continue
        source=document.findtext("./build/sourceDirectory")
        if not source: raise SpecError(f"{module_id}: Maven effective POM missing sourceDirectory")
        src=(pom.parent/source).resolve()
        roots=([src] if src.is_dir() else [])+_custom_roots(root,c,module_id)
        if any(not p.is_relative_to(root) for p in roots): raise SpecError(f"{module_id}: Maven source root outside project_dir")
        if not roots: skipped.append(module_id); continue
        cpfile=temp/f"classpath-{index}.txt"
        _run(base+["-f",str(pom),"dependency:build-classpath","-DincludeScope=compile",f"-Dmdep.outputFile={cpfile}"],root,timeout)
        if cpfile.is_file():
            cp=cpfile.read_text(encoding="utf-8").strip()
            entries=cp.split(os.pathsep) if cp else []
        elif not document.findall("./dependencies/dependency"):
            # dependency plugin may omit output when no dependencies exist
            entries=[]
        else: raise SpecError(f"{module_id}: Maven did not produce classpath")
        modules.append({"id":module_id,"directory":str(pom.parent),"source_roots":list(map(str,roots)),"classpath":entries,**document_profile(document)})
    return modules,skipped

def _gradle(root,exe,args,offline,timeout,c,temp):
    output=temp/"gradle-model.json"
    script=Path(__file__).with_name("gradle_model.init.gradle")
    cmd=[exe,"--no-daemon","--no-configuration-cache","--no-configure-on-demand","--console=plain"]+(["--offline"] if offline else [])+args
    _run(cmd+["-I",str(script),f"-Darchspec.model.output={output}",f"-Darchspec.model.prepare={str(c.get('prepare',False)).lower()}",":archspecResolveJavaModel"],root,timeout)
    try: result=json.loads(output.read_text(encoding="utf-8"))
    except (OSError,ValueError) as e: raise SpecError("Gradle did not produce readable source-set model") from e
    if not isinstance(result,dict) or not isinstance(result.get("modules"),list) or not isinstance(result.get("skipped"),list):
        raise SpecError("invalid Gradle model")
    for module in result["modules"]:
        extras=_custom_roots(root,c,module["id"])
        module["source_roots"]+=list(map(str,extras))
        module["source_files"] += [str(f.resolve()) for p in extras for f in p.rglob("*.java") if f.resolve().is_relative_to(p)]
    return result["modules"],result["skipped"]

def resolve(c):
    if "build_model" in c:
        if "build" in c or c.get("prepare"):raise SpecError("build_model is read-only and cannot be combined with build/prepare")
        try: raw=json.loads(Path(c["build_model"]).read_text(encoding="utf-8"))
        except (OSError,ValueError,TypeError) as e:raise SpecError("cannot read build_model JSON") from e
        root=Path(c.get("project_dir",raw.get("project_dir","."))).resolve()
        kind=raw.get("build","manifest");modules=raw.get("modules");skipped=raw.get("skipped",[]);offline=True
        if not root.is_dir() or not isinstance(modules,list) or not isinstance(skipped,list):raise SpecError("invalid build_model")
    else:
        root,kind,exe,args,offline,timeout=_settings(c)
        with tempfile.TemporaryDirectory(prefix="archspec-build-") as d:
            temp=Path(d)
            modules,skipped=(_maven if kind=="maven" else _gradle)(root,exe,args,offline,timeout,c,temp)
    final=[]; used=set(); ids=set()
    excluded_modules = {}
    for mod in modules:
        mid=mod.get("id")
        if not isinstance(mid,str) or not mid or mid in ids: raise SpecError("invalid or duplicate build module")
        ids.add(mid)
        directory=(root/mod["directory"]).resolve()
        if not directory.is_relative_to(root): raise SpecError(f"{mid}: module outside project_dir")
        raw=mod["source_roots"]
        if not isinstance(raw,list) or any(not isinstance(x,str) for x in raw): raise SpecError("invalid source roots")
        roots=sorted({(directory/x).resolve() for x in raw if (directory/x).is_dir()})
        if any(not p.is_relative_to(root) for p in roots): raise SpecError(f"{mid}: source root outside project_dir")
        allfiles=sorted({f.resolve() for p in roots for f in p.rglob("*.java") if f.resolve().is_relative_to(p)})
        if "source_files" in mod:
            requested=mod["source_files"]
            if not isinstance(requested,list) or any(not isinstance(x,str) for x in requested): raise SpecError("invalid source_files")
            files=sorted({(directory/x).resolve() for x in requested})
            if not set(files)<=set(allfiles): raise SpecError(f"{mid}: invalid Gradle source file list")
        else: files=allfiles
        if not files:
            if allfiles:
                excluded_modules[mid] = {"source_roots":list(map(str, roots)), "excluded_file_paths":list(map(str, allfiles))}
            skipped.append(mid)
            continue
        if used.intersection(files): raise SpecError(f"{mid}: duplicate source file across modules")
        used.update(files)
        rawcp=mod["classpath"]
        if not isinstance(rawcp,list) or any(not isinstance(x,str) for x in rawcp): raise SpecError("invalid compile classpath")
        cp=[]
        for x in rawcp:
            p=(directory/x).resolve()
            if not p.exists(): raise SpecError(f"{mid}: missing compile classpath entry {p.name}; build/install current reactor artifacts first")
            if str(p) not in cp: cp.append(str(p))
        # Explicit per-module classpath and module-path additions (no guessing from imports).
        profiles=c.get("module_profiles",{}); extras_cp=c.get("module_classpaths",{}); extras_mp=c.get("module_paths",{})
        for value,label in ((profiles,"module_profiles"),(extras_cp,"module_classpaths"),(extras_mp,"module_paths")):
            if not isinstance(value,dict):raise SpecError(label+" must be a table")
        override=profiles.get(mid,{})
        if not isinstance(override,dict) or set(override)-{"release","source","target","java"}:raise SpecError(f"{mid}: invalid module profile")
        profile={k:release_value(mod.get(k)) for k in ("release","source","target")}
        if any(k in override for k in ("release","source","target")):profile={k:release_value(override.get(k)) for k in ("release","source","target")}
        if profile["release"] and (profile["source"] or profile["target"]):raise SpecError(f"{mid}: release or source/target, not both")
        def paths(values):
            if not isinstance(values,list) or any(not isinstance(x,str) for x in values):raise SpecError(f"{mid}: invalid module path list")
            result=[]
            for x in values:
                p=(directory/x).resolve()
                if not p.exists():raise SpecError(f"{mid}: missing path {p.name}")
                if str(p) not in result:result.append(str(p))
            return result
        cp=list(dict.fromkeys(cp+paths(extras_cp.get(mid,[]))))
        mp=paths(mod.get("module_path",[]))+paths(extras_mp.get(mid,[]))
        # Modular JARs/directories are automatically placed on module path for named sources.
        if any(f.name=="module-info.java" for f in files):
            import zipfile
            def modular(x):
                p=Path(x)
                if p.is_dir():return (p/"module-info.class").is_file()
                if p.suffix.lower()!=".jar":return False
                try:
                    with zipfile.ZipFile(p) as z:
                        return any(n=="module-info.class" or n.startswith("META-INF/versions/") and n.endswith("/module-info.class") for n in z.namelist()) or (b"Automatic-Module-Name:" in z.read("META-INF/MANIFEST.MF") if "META-INF/MANIFEST.MF" in z.namelist() else False)
                except (OSError,zipfile.BadZipFile):return False
            mp+= [x for x in cp if modular(x)]
        mp=list(dict.fromkeys(mp));cp=[x for x in cp if x not in mp]
        final.append({"id":mid,"directory":str(directory),"source_roots":list(map(str,roots)),"source_files":list(map(str,files)),"classpath":cp,"module_path":mp,**profile,"profile_override":bool(override.keys() & {"release","source","target"}),**({"java":override["java"]} if "java" in override else {})})
    extras=c.get("module_source_roots",{})
    if not isinstance(extras,dict) or not set(extras)<=ids:
        raise SpecError("module_source_roots contains unknown or non-Java module IDs")
    for key in ("module_profiles","module_classpaths","module_paths"):
        if not set(c.get(key,{}))<=ids:raise SpecError(key+" contains unknown module ID")
    if not final: raise SpecError("no production Java modules found")
    return {"excluded_modules":excluded_modules,"build":kind,"project_dir":str(root),"modules":final,"skipped":sorted(set(skipped)),"offline":offline,"prepared":c.get("prepare",False)}

def scan_build(m,c):
    from .compiler import generate as compile_scan
    if "source_roots" in c or "classpath" in c or "source_files" in c or "module_path" in c:
        raise SpecError("build mode derives source/classpath; use module_source_roots for extra generated sources or manual compiler mode")
    build=resolve(c)
    reports=[]; all_edges={}; mapped=set(); errors=[]; unmapped=[]; count=0; jpms=[]
    for mod in build["modules"]:
        cfg={k:v for k,v in c.items() if k in {"packages","java","timeout_seconds","package_matching","exact_packages","release","source","target","jpms_modules","cache_dir"}}
        cfg.update({k:mod[k] for k in ("source_roots","source_files","classpath","module_path")})
        if mod.get("profile_override"):
            for k in ("release","source","target"):cfg.pop(k,None)
        if not {"release","source","target"} & cfg.keys():
            cfg.update({k:mod[k] for k in ("release","source","target") if mod.get(k) is not None})
        if mod.get("java"):cfg["java"]=mod["java"]
        ev=json.loads(compile_scan(m,cfg)["evidence.json"])
        mid=mod["id"]
        mapped.update(ev["mapped_components"]); count+=ev["scanned_files"];jpms.extend(dict(x,build_module=mid) for x in ev.get("jpms_modules",[]))
        errors.extend(dict(x,module=mid) for x in ev["compiler_errors"])
        unmapped.extend(f"{mid}:{x}" for x in ev["unmapped_files"])
        for r in ev["relations"]:
            key=r["from"],r["to"],r["mode"]
            origins=all_edges.setdefault(key,[])
            origins.extend(dict(x,module=mid) for x in r["origins"])
        reports.append({**{key:ev[key] for key in ("source_roots","discovered_files","selected_files","excluded_files","excluded_file_paths")}, "id":mid,"scanned_files":ev["scanned_files"],"expected_files":len(mod["source_files"]),"classpath_entries":len(mod["classpath"]),"java_release":ev.get("java_release"),"java_profile":ev.get("java_profile"),"module_path_entries":len(mod["module_path"]),"cache":ev.get("cache"),"compiler_error_count":len(ev["compiler_errors"]),"scanned_file_paths":ev.get("scanned_file_paths",[])})
    required={k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
    required|={r[s] for r in m["relations"].values() if r["mode"]=="dependency" for s in ("from","to")}
    required|={r[s] for r in m["rules"].values() if r["kind"]=="forbid" and r["mode"]=="dependency" for s in ("from","to")}
    missing=(required|set(c.get("packages",{})))-mapped
    complete=not errors and not unmapped and not missing and all(x["scanned_files"]==x["expected_files"] for x in reports)
    if c.get("require_full_roots") and (build["excluded_modules"] or any(x["excluded_files"] for x in reports)):
        complete = False
    evidence={"excluded_modules":build["excluded_modules"],"scope":"JDK source semantic references among mapped packages, resolved separately per Maven/Gradle production module; no annotation processing or runtime execution",
              "backend":"jdk-compiler","build":build["build"],"jpms_modules":jpms,"reactor_artifact_freshness":"prepared by build" if build["prepared"] else "provided binary classpath; source freshness not verified","package_matching":c.get("package_matching","strict"),"exact_packages":sorted(c.get("packages",{})) if c.get("package_matching")=="exact" else sorted(c.get("exact_packages",[])),"covered_modes":["dependency"] if complete else [],
              "scanned_files":count,"mapped_components":sorted(mapped),"missing_components":sorted(missing),
              "unmapped_files":unmapped,"compiler_errors":errors,"modules":reports,"skipped_modules":build["skipped"],
              "relations":[{"from":a,"to":b,"mode":mode,"origins":sorted(o,key=lambda x:(x["module"],x["file"],x["line"],x["column"],x["reference"]))} for (a,b,mode),o in sorted(all_edges.items())]}
    return {"evidence.json":canonical(evidence),"build-model.json":canonical(build)}
