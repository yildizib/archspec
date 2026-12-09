"""Lexical Java source dependency scanner. Does not compile or execute Java."""
import re
from pathlib import Path
from ...core import SpecError,canonical
from ..common.java_support import PKG,PackageMatcher

# Ignore comments, ordinary literals and text blocks. Keep punctuation/tokens
# for package/import detection. Fail conservatively on unterminated literals.
TOKEN=re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"""(?:\\[\s\S]|(?!""")[\s\S])*?"""|"(?:\\[^\n]|[^"\\\n])*"|\'(?:\\[^\n]|[^\'\\\n])*\'|[A-Za-z_$][A-Za-z0-9_$]*|\s+|.',re.S)
def translate_unicode(src,filename):
    """JLS 3.3: eligible raw backslashes, one translation pass, before lexing."""
    out=[];i=0;slashes=0;escaped=False
    while i<len(src):
        ch=src[i]
        if ch=="\\" and (escaped or slashes%2==0) and i+1<len(src) and src[i+1]=="u":
            end=i+1
            while end<len(src) and src[end]=="u":end+=1
            digits=src[end:end+4]
            if len(digits)!=4 or not re.fullmatch(r"[0-9a-fA-F]{4}",digits):
                raise SpecError(f"{filename}: malformed Java Unicode escape")
            ch=chr(int(digits,16));i=end+4;escaped=True
        else:
            i+=1;escaped=False
        out.append(ch)
        slashes=slashes+1 if ch=="\\" else 0
    return "".join(out).replace("\r\n","\n").replace("\r","\n")

def tokens(src,filename):
    src=translate_unicode(src,filename)
    output=[]
    for mo in TOKEN.finditer(src):
        t=mo.group()
        if t.isspace() or t.startswith(("//","/*",'"',"'")) and len(t)>1: continue
        if t in ('"',"'") or t=="/" and src[mo.start():mo.start()+2]=="/*":
            raise SpecError(f"{filename}: unterminated comment/literal")
        if any(ord(ch)>127 for ch in t):raise SpecError(f"{filename}: non-ASCII Java identifier/token outside literal; use backend=compiler")
        output.append(t)
    return output

def _generate(m,c):
    if type(c.get("require_full_roots", False)) is not bool:
        raise SpecError("require_full_roots must be boolean")
    if "build" in c or "build_model" in c:
        if c.get("backend","compiler") not in {"compiler","auto"}: raise SpecError("build resolution requires compiler backend")
        from .build import scan_build
        return scan_build(m,c)
    backend=c.get("backend","lexical")
    if backend in {"compiler","auto"}:
        from .compiler import generate as compiler_generate
        return compiler_generate(m,c)
    if backend!="lexical": raise SpecError("unknown Java scanner backend")
    if "source_files" in c:
        raise SpecError("source_files selection requires compiler backend")
    raw=c.get("source_roots")
    if not isinstance(raw,list) or not raw or not all(isinstance(x,str) for x in raw):
        raise SpecError("java_scanner requires source_roots array")
    roots=[Path(x).resolve() for x in raw]
    if any(not r.is_dir() for r in roots): raise SpecError("Java source root not found")
    matcher=PackageMatcher(m,c);bindings=matcher.bindings
    match=matcher.package
    edges={}; found=set(); scanned=0; unmapped=[]
    allfiles=set()
    for root in roots:
        for p in sorted(root.rglob("*.java")):
            if p.resolve().is_relative_to(root): allfiles.add(p.resolve())
    parsed=[]; known_types={}; unresolved=[]; skipped=[]
    for p in sorted(allfiles):
        try: tok=tokens(p.read_text(encoding="utf-8"),p)
        except (OSError,UnicodeError) as e: raise SpecError(f"{p}: {e}") from e
        ix=next(i for i,r in enumerate(roots) if p.is_relative_to(r))
        root=roots[ix];display=(f"root{ix+1}/" if len(roots)>1 else "")+str(p.relative_to(root))
        if p.name=="module-info.java": skipped.append(display);continue
        pkg=""; pos=0
        # Package declarations may follow package annotations.
        if "package" in tok:
            i=tok.index("package")+1
            try: end=tok.index(";",i)
            except ValueError: raise SpecError(f"{p}: malformed package declaration")
            pkg="".join(tok[i:end]); pos=end+1
            if not PKG.fullmatch(pkg): raise SpecError(f"{p}: invalid package declaration")
        # Record source-declared top-level type names, including package-private
        # classes; filename is not necessarily a declared type.
        depth=0
        for i,t in enumerate(tok[pos:],pos):
            if t=="{":depth+=1
            elif t=="}":depth-=1
            elif depth==0 and t in {"class","interface","enum","record"} and i+1<len(tok) and re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*",tok[i+1]):
                if i and tok[i-1]==".":continue
                known_types[(pkg+"." if pkg else "")+tok[i+1]]=pkg
        parsed.append((tok,pkg,pos,display))
    for tok,pkg,pos,display in parsed:
        comp=match(pkg)
        if not comp:
            unmapped.append(display); continue
        found.add(comp); scanned+=1
        def record(other,kind,ref):
            if other and other!=comp: edges.setdefault((comp,other),set()).add((display,kind,ref))
        # Import declarations (including static imports and wildcards).
        while pos<len(tok) and tok[pos]=="import":
            i=pos+1; static=False
            if i<len(tok) and tok[i]=="static": i+=1;static=True
            try: end=tok.index(";",i)
            except ValueError: raise SpecError(f"{p}: malformed import")
            raw_q="".join(tok[i:end]); wildcard=raw_q.endswith(".*") and not static
            q=raw_q.removesuffix(".*")
            if not PKG.fullmatch(q): raise SpecError(f"{p}: invalid import")
            other=matcher.reference(q,known_types,wildcard)
            if not other and matcher.possibly_exact(q) and not any(q==t or q.startswith(t+".") for t in known_types):
                unresolved.append({"file":display,"reference":q})
            record(other,"import",q); pos=end+1
        # Detect dotted source chains matching a declared package prefix;
        # this is lexical, not compiler-resolved (shadowing is possible).
        i=pos
        while i<len(tok):
            if not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*",tok[i]):
                i+=1; continue
            j=i+1; pieces=[tok[i]]
            while j+1<len(tok) and tok[j]=="." and re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*",tok[j+1]):
                pieces.append(tok[j+1]); j+=2
            if len(pieces)>1:
                q=".".join(pieces); other=matcher.reference(q,known_types)
                if other and q!=bindings[other]: record(other,"qualified_reference",q)
            i=j
    required={k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
    required|={r[s] for r in m["relations"].values() if r["mode"]=="dependency" for s in ("from","to")}
    required|={r[s] for r in m["rules"].values() if r["kind"]=="forbid" and r["mode"]=="dependency" for s in ("from","to")}
    missing=(required|set(bindings))-found
    evidence={"covered_modes":["dependency"] if not missing and not unmapped and not unresolved and not skipped and scanned else [],
              "relations":[{"from":a,"to":b,"mode":"dependency","origins":[{"file":f,"kind":k,"reference":r} for f,k,r in sorted(v)]} for (a,b),v in sorted(edges.items())],
              "scope":"lexical Java source imports and explicit qualified references between mapped packages; unused imports count; no symbol resolution, reflection or runtime calls",
              "backend":"lexical","source_roots":list(map(str,roots)),"excluded_file_paths":[],"excluded_files":0,"selected_files":len(allfiles),"discovered_files":len(allfiles),"scanned_file_paths":sorted(display for _,pkg,_,display in parsed if match(pkg)),"scanned_files":scanned,"mapped_components":sorted(found),"missing_components":sorted(missing),"unmapped_files":unmapped,"unresolved_references":unresolved,"skipped_files":skipped,"package_matching":matcher.mode,"exact_packages":sorted(matcher.exact)}
    return {"evidence.json":canonical(evidence)}


def generate(m,c):
    if c.get("backend","lexical")=="lexical" and "build" not in c and "build_model" not in c:
        from .cache import run_cached
        return run_cached(m,{"backend":"lexical",**c},_generate)
    return _generate(m,c)
