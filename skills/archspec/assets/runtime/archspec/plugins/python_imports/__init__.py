"""Extract static Python source import relations without executing source code."""
import ast
from functools import lru_cache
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
    # A namespace package may have descendants but no __init__.py of its own.
    importable = set(modules)
    for name in modules:
        parts = name.split(".")
        importable.update(".".join(parts[:end]) for end in range(1, len(parts)))

    @lru_cache(maxsize=None)
    def may_shadow_child(base):
        parent = root.joinpath(*base.split("."))
        init = parent / "__init__.py"
        if not init.is_file():
            return parent.with_suffix(".py").is_file()
        if not init.resolve().is_relative_to(root):
            return True
        # Executable package initializers may export or synthesize attributes.
        try:
            statements = ast.parse(init.read_text(encoding="utf-8")).body
        except (OSError, ValueError, SyntaxError):
            return True
        return any(not isinstance(node, ast.Pass) and not (
            isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)) for node in statements)

    edges = {}
    unresolved = []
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
                if base:
                    candidates = [base]
                    for alias in n.names:
                        child = base + "." + alias.name
                        owner = match(child)
                        if child not in importable or owner in (None, comp, match(base)):
                            continue
                        if may_shadow_child(base):
                            unresolved.append({"file": str(f.relative_to(root)), "line": n.lineno, "reference": child})
                        else:
                            candidates.append(child)
            for target in candidates:
                other=match(target)
                if other and other!=comp: edges.setdefault((comp,other), set()).add((str(f.relative_to(root)), n.lineno, target))
    # Coverage means static imports among the configured packages only. Missing
    # code-like component bindings or directories prevent a complete claim.
    required={k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
    required|={r[s] for r in m["relations"].values() if r["mode"]=="dependency" for s in ("from","to")}
    required|={r[s] for r in m["rules"].values() if r["kind"]=="forbid" and r["mode"]=="dependency" for s in ("from","to")}
    evidence={"covered_modes":["dependency"] if not unresolved and required<=seen and seen==set(bindings) else [],
              "relations":[{"from":a,"to":b,"mode":"dependency","origins":[{"file":path,"line":line,"reference":ref} for path,line,ref in sorted(edges[a,b])]} for a,b in sorted(edges)],
              "scope":"static AST imports between bound packages; no dynamic imports or runtime calls",
              "unresolved_references":unresolved,"mapped_components":sorted(seen),"missing_components":sorted((required|set(bindings))-seen)}
    return {"evidence.json":canonical(evidence)}
