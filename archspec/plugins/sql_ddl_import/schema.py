"""Resolve deferred keys and final column nullability."""
from ...core import SpecError
from .lexer import error

def resolve_constraints(tables, pending, dialect, c):
    links={}; pk_order={}; composite_unique={}
    for table,cols,kind,value,ts in pending:
        fields=tables[table]["fields"]
        if any(col not in fields for col in cols):error(ts,"constraint column not declared")
        if kind=="PK":
            if table in pk_order or any(f["pk"] for f in fields.values()):error(ts,"duplicate primary key")
            pk_order[table]=cols
            for col in cols:fields[col]["pk"]=True
        elif kind=="UNIQUE":
            if len(cols)==1:fields[cols[0]]["unique"]=True
            else:composite_unique.setdefault(table,set()).add(tuple(sorted(cols)))
        elif kind=="FK":
            if (table,cols) in links:error(ts,"duplicate FK field tuple")
            links[table,cols]=(value,ts)
    for t,v in tables.items():
        keys=[k for k,f in v["fields"].items() if f["pk"]]
        if not keys:raise SpecError(f"{t}: at least one primary key required (previously exactly one primary key)")
        if t not in pk_order and len(keys)>1:raise SpecError(f"{t}: multiple inline primary key declarations")
        v["pk"]=keys[0] if len(keys)==1 else list(pk_order[t])
        for k,f in v["fields"].items():
            if f["pk"]:
                if f["nullable"] is True:raise SpecError(f"{t}.{k}: PK cannot be nullable")
                f["nullable"]=False
            elif f["nullable"] is None:
                if dialect=="mssql" and "default_nullable" not in c:
                    raise SpecError(f"{t}.{k}: SQL Server unspecified nullability depends on session; configure default_nullable or specify NULL/NOT NULL")
                # PostgreSQL SERIAL expands to NOT NULL.
                if dialect=="postgresql" and f["original_type"].lower() in {"serial","bigserial","smallserial"}:f["nullable"]=False
                else:f["nullable"]=c.get("default_nullable",True)
    return composite_unique, links
