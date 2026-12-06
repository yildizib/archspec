"""Render and validate an ArchSpec fragment from resolved SQL schema facts."""
import tempfile
from pathlib import Path
from ...core import ID, SpecError, canonical, compile_file
from ..common.import_support import mapping
from .lexer import error

def render_schema(tables, composite_unique, links, model, c, warnings, dialect, original_source, script_mode):
    entity_names=mapping(c,"entity_names");field_names=mapping(c,"field_names");owners=mapping(c,"owners");stores=mapping(c,"stores")
    if not (set(entity_names)|set(owners)|set(stores))<=tables.keys():raise SpecError("unknown table mapping")
    if not set(field_names)<={t+"."+f for t,v in tables.items() for f in v["fields"]}:raise SpecError("unknown field_names mapping")
    ids={};fids={};lines=[]
    for t,v in tables.items():
        name=entity_names.get(t,t.rsplit(".",1)[-1])
        if not ID.fullmatch(name) or name in ids.values() or name in model["entities"]:raise SpecError(f"{t}: invalid/colliding entity ID; configure entity_names")
        ids[t]=name;owner=owners.get(t,c.get("owner"));store=stores.get(t,c.get("store"))
        if owner not in model["components"]:raise SpecError(f"{t}: configure existing owner")
        if store is not None and (store not in model["components"] or model["components"][store]["kind"]!="database"):raise SpecError(f"{t}: configure existing database store")
        lines+=["",f"ENTITY {name} OWNER {owner}"]
        seen=set()
        for k,f in v["fields"].items():
            q=field_names.get(t+"."+k,k)
            if not ID.fullmatch(q) or q in seen:raise SpecError(f"{t}.{k}: invalid/colliding field ID")
            seen.add(q);fids[t,k]=name+"."+q
            flags=[flag for flag,on in (("PK",f["pk"]),("UNIQUE",f["unique"]),("OPTIONAL",f["nullable"])) if on]
            lines.append(f"FIELD {name}.{q} TYPE {f['type']}"+(" "+" ".join(flags) if flags else ""))
        if store:lines.append(f"STORE {name} IN {store}")
    for t,groups in sorted(composite_unique.items()):
        for cols in sorted(groups):lines.append("UNIQUE "+",".join(fids[t,f] for f in cols))
    resolved=[]
    for (a,cols),((target,column_names),ts) in links.items():
        if "." not in target:
            same=(a.rpartition(".")[0]+"."+target).lstrip(".")
            candidates=[x for x in tables if x==target or x==same or x.rsplit(".",1)[-1]==target]
            if len(candidates)!=1:error(ts,"unqualified FK target ambiguous or missing")
            target=candidates[0]
        if target not in tables:error(ts,"FK target table not declared")
        default=tables[target]["pk"]
        dest=column_names or ((default,) if isinstance(default,str) else tuple(default))
        if len(cols)!=len(dest) or any(f not in tables[target]["fields"] for f in dest):error(ts,"FK target columns missing or arity differs")
        target_pk={f for f,v in tables[target]["fields"].items() if v["pk"]}
        unique=set(dest)==target_pk or len(dest)==1 and tables[target]["fields"][dest[0]]["unique"] or tuple(sorted(dest)) in composite_unique.get(target,set())
        if not unique or any(tables[a]["fields"][f]["type"]!=tables[target]["fields"][d]["type"] for f,d in zip(cols,dest)):error(ts,"FK types differ or target is not unique")
        lines.append("LINK "+",".join(fids[a,f] for f in cols)+" REFERENCES "+",".join(fids[target,d] for d in dest))
        resolved.append({"from":",".join(a+"."+f for f in cols),"to":",".join(target+"."+d for d in dest)})
    fragment="\n".join(lines).lstrip()+"\n"
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"root.arch";p.write_text("\n".join(["SYSTEM DDLValidation"]+[f"COMPONENT {k} KIND {v['kind']}" for k,v in model["components"].items()])+"\n"+fragment)
        compile_file(p)
    return {"imported.arch":fragment,"import-report.json":canonical({"status":"CONVERTED_WITH_WARNINGS" if warnings else "CONVERTED","dialect":dialect,"source_ddl":original_source,"script_mode":script_mode,"tables":tables,"entity_ids":ids,"links":resolved,"warnings":warnings,"validation":"generated fragment compiled with base component kinds; base unchanged"})}
