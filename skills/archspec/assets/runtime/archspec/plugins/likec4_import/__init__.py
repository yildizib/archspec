"""Conservative LikeC4 logical-model importer, independent from core."""
import re,shlex,tempfile,argparse,tomllib,sys
from pathlib import Path
from ...core import ID,KINDS,MODES,SpecError,canonical,compile_file

from ..common.import_support import mapping, read_sources
from .parser import TOK, PATH, parse, statements

def _base_lines(model):
    if model is None: return []
    lines=[]
    for k,v in model["components"].items():
        s=f"COMPONENT {k} KIND {v['kind']}"
        if v["parent"]: s+=f" WITHIN {v['parent']}"
        lines.append(s)
    for k,v in model["relations"].items(): lines.append(f"RELATION {k} FROM {v['from']} TO {v['to']} VIA {v['mode']}")
    for k,v in model["rules"].items():
        if v["kind"]=="forbid": lines.append(f"RULE {k} FORBID FROM {v['from']} TO {v['to']} VIA {v['mode']}")
        elif v["kind"]=="require": lines.append(f"RULE {k} REQUIRE RELATION {v['relation']}")
        elif v["kind"]=="closed_dependencies": lines.append(f"RULE {k} CLOSED DEPENDENCIES")
        elif v["kind"]=="acyclic_dependencies": lines.append(f"RULE {k} ACYCLIC DEPENDENCIES")
    return lines

def convert(source,model,c):
    els,rels,skipped=parse(source)
    kinds=mapping(c,"kinds"); names=mapping(c,"component_names"); modes=mapping(c,"relation_modes"); rids=mapping(c,"relation_ids")
    exported=c.get("archspec_export",False)
    if type(exported)!=bool: raise SpecError("archspec_export must be boolean")
    if not set(names)<=els.keys(): raise SpecError("unknown component_names key")
    system=model["system"] if model else c.get("system")
    if not isinstance(system,str) or not ID.fullmatch(system): raise SpecError("standalone import requires valid system ID")
    existing=set(model["components"]) if model else set()
    ids={}; actual_kinds={}; warnings=[]; lines=[]
    note_kinds=c.get("note_kinds",[])
    if not isinstance(note_kinds,list) or any(not isinstance(k,str) for k in note_kinds):raise SpecError("note_kinds must be a list of kind names")
    notes={p for p,e in els.items() if e["kind"] in note_kinds}
    for p,e in els.items():
        if e["parent"] in notes and p not in notes:raise SpecError(f"{p}: runtime element cannot be nested in a note")
    if set(names)&notes:raise SpecError("component_names cannot map report-only notes")
    for path,e in els.items():
        if path in notes:
            warnings.append({"line":e["line"],"message":f"note {path} retained in report only"});continue
        name=names.get(path,e["name"][2:] if exported and e["name"].startswith("c_") else e["name"])
        if not ID.fullmatch(name) or name in existing or name in ids.values(): raise SpecError(f"{path}: component ID collision/invalid; configure component_names")
        kind=kinds.get(e["kind"],e["kind"])
        if kind not in KINDS: raise SpecError(f"{path}: unsupported element kind {e['kind']}; configure kinds")
        ids[path]=name; actual_kinds[path]=kind
        if e["title"] and e["title"]!=name: warnings.append({"line":e["line"],"message":"display title kept in report only"})
    for path,e in els.items():
        if path in notes:continue
        s=f"COMPONENT {ids[path]} KIND {actual_kinds[path]}"
        if e["parent"]: s+=f" WITHIN {ids[e['parent']]}"
        if e["description"]: s+=" DESCRIPTION "+shlex.quote(" ".join(e["description"].splitlines()))
        lines.append(s)
    def locate(name,ctx):
        if name in {"this","it"}:
            if not ctx: raise SpecError("this/it requires nested element")
            return ctx
        while ctx:
            candidate=ctx+"."+name
            if candidate in els:return candidate
            ctx=ctx.rpartition(".")[0]
        if name in els:return name
        matches=[k for k in els if k.endswith("."+name)]
        if len(matches)==1:return matches[0]
        if matches:raise SpecError(f"ambiguous LikeC4 endpoint {name}; use qualified path")
        raise SpecError(f"unresolved LikeC4 endpoint {name}")
    edges=[]; ext=dict(model["relations"]) if model else {}; triples={(v["from"],v["to"],v["mode"]) for v in ext.values()}
    used_mode=set(); used_id=set()
    for r in rels:
        a,b=locate(r["from"],r["context"]),locate(r["to"],r["context"])
        if a in notes or b in notes:
            warnings.append({"line":r["line"],"message":"note relationship retained in report only"})
            edges.append(dict(r,resolved_from=a,resolved_to=b,report_only=True));continue
        key=a+"->"+b
        qualified=key+":"+r["label"]
        mode_key=qualified if qualified in modes else key if key in modes else None
        id_key=qualified if qualified in rids else key if key in rids else None
        if mode_key: used_mode.add(mode_key)
        if id_key: used_id.add(id_key)
        mode=modes.get(mode_key,c.get("default_mode")); rid=rids.get(id_key)
        if exported:
            match=re.fullmatch(r"([A-Za-z][A-Za-z0-9_]*) / ([a-z]+)",r["label"])
            if match:
                if not mode_key:mode=match[2]
                if not id_key:rid=match[1]
        if mode not in MODES: raise SpecError(f"LikeC4 line {r['line']}: relation mode undefined; configure relation_modes or default_mode")
        rid=rid or f"rel_{ids[a]}_{ids[b]}_{mode}"
        triple=(ids[a],ids[b],mode)
        if triple in triples and c.get("merge_parallel_relations",False) and not id_key and any(x.get("archspec_id") in ext and x["resolved_from"]==a and x["resolved_to"]==b and x["mode"]==mode for x in edges):
            existing_id=next(k for k,v in ext.items() if (v["from"],v["to"],v["mode"])==triple)
            edges.append(dict(r,resolved_from=a,resolved_to=b,archspec_id=existing_id,mode=mode))
            warnings.append({"line":r["line"],"message":"parallel relationship aggregated by explicitly configured mode; original preserved in report"})
            continue
        if not ID.fullmatch(rid) or rid in ext or triple in triples: raise SpecError("duplicate relation ID or triple")
        ext[rid]={"from":ids[a],"to":ids[b],"mode":mode}; triples.add(triple)
        lines.append(f"RELATION {rid} FROM {ids[a]} TO {ids[b]} VIA {mode}")
        edges.append(dict(r,resolved_from=a,resolved_to=b,archspec_id=rid,mode=mode))
        if r["label"] and not exported:warnings.append({"line":r["line"],"message":"relationship label kept in report only"})
    if set(modes)-used_mode or set(rids)-used_id: raise SpecError("unused relationship mapping")
    for x in skipped:warnings.append({"line":x["line"],"message":f"{x['section']} skipped; logical model only"})
    content=("\n".join([f"SYSTEM {system}"]+lines) if model is None else "\n".join(lines))+"\n"
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"root.arch";p.write_text("\n".join([f"SYSTEM {system}"]+_base_lines(model)+lines)+"\n")
        compile_file(p)
    report={"status":"CONVERTED_WITH_WARNINGS" if warnings else "CONVERTED","system":system,"source_likec4":source,"components":els,"component_ids":ids,"relationships":edges,"warnings":warnings,"skipped":skipped,"validation":"generated declarations compiled with base component/relation/rule declarations; base unchanged"}
    return {"imported.arch":content,"import-report.json":canonical(report)}

def generate(model,c):
    import json
    source,paths=read_sources(c);out=convert(source,model,c)
    report=json.loads(out["import-report.json"]);report["source_files"]=paths
    out["import-report.json"]=canonical(report);return out

def main():
    p=argparse.ArgumentParser(description="Standalone LikeC4 model import");p.add_argument("--source",required=True,action="append");p.add_argument("--system",required=True);p.add_argument("--config");p.add_argument("--out",required=True);a=p.parse_args()
    try:
        config=tomllib.loads(Path(a.config).read_text()) if a.config else {}
        config=config.get("likec4_import",config);config["system"]=a.system
        outputs=generate(None,{**config,"sources":a.source})
        out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
        for name,value in outputs.items():(out/name).write_text(value,encoding="utf-8")
    except (OSError,ValueError,KeyError) as e: print(e,file=sys.stderr);return 2
    return 0

if __name__=="__main__":sys.exit(main())
