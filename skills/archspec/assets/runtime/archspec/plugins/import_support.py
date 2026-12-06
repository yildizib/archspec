"""Shared configuration and ordered source loading for importers."""
from pathlib import Path
from ..core import SpecError

def mapping(c,key):
    v=c.get(key,{})
    if not isinstance(v,dict) or any(not isinstance(a,str) or not isinstance(b,str) for a,b in v.items()): raise SpecError(f"{key} must be string mapping")
    return v

def read_sources(c):
    if "source" in c and "sources" in c:raise SpecError("choose source or sources")
    paths=c.get("sources",[c.get("source")])
    if not isinstance(paths,list) or not paths or any(not isinstance(p,str) or not p for p in paths):
        raise SpecError("sources must be a nonempty ordered list of paths")
    if len({Path(p).resolve() for p in paths})!=len(paths):raise SpecError("duplicate source file")
    return "\n".join(Path(p).read_text(encoding="utf-8-sig") for p in paths),paths

