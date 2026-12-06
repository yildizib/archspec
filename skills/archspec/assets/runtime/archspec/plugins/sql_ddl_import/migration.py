"""Load ordered SQL source manifests and reviewed projections."""
import hashlib
from pathlib import Path
from ...core import SpecError
from ..common.import_support import read_sources

def load_sources(c):
    _,paths=read_sources(c)
    migration=c.get("script_mode")=="migration"
    if len(paths)>1 and not migration:raise SpecError("multiple SQL sources require script_mode=migration")
    reviewed=c.get("reviewed_projections",{})
    if not isinstance(reviewed,dict) or set(reviewed)-set(paths) or reviewed and not migration:
        raise SpecError("reviewed_projections requires migration mode and exact sources keys")
    chunks=[];manifest=[]
    for path in paths:
        raw=Path(path).read_bytes();digest=hashlib.sha256(raw).hexdigest()
        source=raw.decode("utf-8-sig");entry={"path":path,"sha256":digest}
        if path in reviewed:
            item=reviewed[path]
            if not isinstance(item,dict) or set(item)!={"sha256","projection"} or item["sha256"]!=digest or not isinstance(item["projection"],str):
                raise SpecError(f"{path}: reviewed projection requires matching original SHA-256 and projection path")
            projected=Path(item["projection"]).read_bytes();source=projected.decode("utf-8-sig")
            entry.update(projection=item["projection"],projection_sha256=hashlib.sha256(projected).hexdigest())
        chunks.append(source);manifest.append(entry)
    # A source boundary is a statement boundary; prevent accidental concatenation.
    source="\n;\n".join(chunks)
    return source, manifest, reviewed
