"""Extract static Python source import relations without executing source code."""
import ast
from pathlib import Path
from ...core import SpecError,canonical

def generate(m,c):
    root=Path(c.get("source_root",".")).resolve()
    bindings=c.get("packages",{})
    if not isinstance(bindings,dict) or not bindings: raise SpecError("python_imports requires packages")
    for k,v in bindings.items():
        if k not in m["components"] or not isinstance(v,str) or not all(s.isidentifier() for s in v.split(".")): raise SpecError("invalid Python package binding")
    values=list(bindings.values())
    if len(set(values))!=len(values) or any(a!=b and a.startswith(b+".") for a in values for b in values): raise SpecError("overlapping bindings")
    def match(module):
        return next((k for k,p in bindings.items() if module==p or module.startswith(p+".")),None)
    modules={}; seen=set()
    for f in sorted(root.rglob("*.py")):
        if not f.resolve().is_relative_to(root): continue
        parts=list(f.relative_to(root).with_suffix("").parts)
        if parts[-1]=="__init__": parts.pop()
        mod=".".join(parts)
        comp=match(mod)
        if comp:
            if mod in modules: raise SpecError(f"ambiguous module {mod}")
            modules[mod]=(comp,f); seen.add(comp)
    edges=set()
    for mod,(comp,f) in modules.items():
        try: tree=ast.parse(f.read_text(encoding="utf-8"),filename=str(f))
        except (SyntaxError,UnicodeError,OSError) as e: raise SpecError(f"cannot parse {f}: {e}") from e
        package=mod if f.name=="__init__.py" else mod.rpartition(".")[0]
        for n in ast.walk(tree):
            candidates=[]
            if isinstance(n,ast.Import): candidates=[a.name for a in n.names]
            elif isinstance(n,ast.ImportFrom):
                base=n.module or ""
                if n.level:
                    parts=package.split(".") if package else []
                    if n.level>len(parts): raise SpecError(f"{f}:{n.lineno}: relative import escapes package")
                    base=".".join(parts[:len(parts)-n.level+1]+([base] if base else []))
                if base: candidates=[base]+[base+"."+a.name for a in n.names if base+"."+a.name in modules]
            for target in candidates:
                other=match(target)
                if other and other!=comp: edges.add((comp,other))
    # Coverage means static imports among the configured packages only. Missing
    # code-like component bindings or directories prevent a complete claim.
    required={k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
    required|={r[s] for r in m["relations"].values() if r["mode"]=="dependency" for s in ("from","to")}
    required|={r[s] for r in m["rules"].values() if r["kind"]=="forbid" and r["mode"]=="dependency" for s in ("from","to")}
    evidence={"covered_modes":["dependency"] if required<=seen and seen==set(bindings) else [],
              "relations":[{"from":a,"to":b,"mode":"dependency"} for a,b in sorted(edges)],
              "scope":"static AST imports between bound packages; no dynamic imports or runtime calls",
              "mapped_components":sorted(seen),"missing_components":sorted((required|set(bindings))-seen)}
    return {"evidence.json":canonical(evidence)}
