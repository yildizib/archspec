"""Conservative LikeC4 logical-model importer, independent from core."""
import re,shlex,tempfile,argparse,tomllib,sys
from pathlib import Path
from ..core import ID,KINDS,MODES,SpecError,canonical,compile_file

# Tokenize quoted multiline/triple-quoted text before processing logical statements.
TOK=re.compile('(?P<comment>//[^\\n]*|/\\*[\\s\\S]*?\\*/)|(?P<text>\'\'\'[\\s\\S]*?\'\'\'|"{3}[\\s\\S]*?"{3}|"(?:\\\\.|[^"\\\\])*"|\'(?:\\\\.|[^\'\\\\])*\')|(?P<newline>\\n)|(?P<word><->|->|-\\[[^\\]\\n]+\\]->|[{}=]|[^\\s{}=]+)|[ \\t\\r]+',re.S)
PATH=re.compile(r"[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z][A-Za-z0-9_-]*)*\Z")
def statements(source):
    row=[];line=1;start=1
    for mo in TOK.finditer(source.lstrip("\ufeff")):
        x=mo.group();kind=mo.lastgroup
        if kind=="newline":
            if row:yield start,row;row=[]
        elif kind=="text":
            if not row:start=line
            if x.startswith(("'''",'"""')):val=x[3:-3]
            else:val=re.sub(r"\\(['\"\\])",r"\1",x[1:-1])
            row.append(("text",val))
        elif kind=="word":
            if x.startswith(("'",'"')):raise SpecError(f"LikeC4 line {line}: invalid quoted string")
            if not row:start=line
            row.append(("word",x))
        line+=x.count("\n")
    if row:yield start,row

def parse(source):
    els={}; relations=[]; stack=[]; skipped=[]; ignore=0; model_seen=False
    # Defer top-level extensions until their targets exist.
    rows=list(statements(source)); deferred=[]; base=[]; depth=0; section=None; i=0
    while i<len(rows):
        no,t=rows[i]; w=[x[1] for x in t]
        delta=sum(x==("word","{") for x in t)-sum(x==("word","}") for x in t)
        if depth==0:section=w[0]
        if section=="model" and depth==1 and w[0]=="extend":
            if len(w)!=3 or w[-1]!="{" or not PATH.fullmatch(w[1]):
                raise SpecError(f"LikeC4 line {no}: unsupported extend syntax")
            block=[]; balance=1; i+=1
            while i<len(rows) and balance:
                n,ts=rows[i]; balance+=sum(x==("word","{") for x in ts)-sum(x==("word","}") for x in ts)
                if balance: block.append((n,ts))
                elif ts!=[("word","}")]:raise SpecError(f"LikeC4 line {n}: extend must close on its own line")
                i+=1
            if balance:raise SpecError(f"LikeC4 line {no}: unclosed extend")
            deferred.append((no,w[1],block));continue
        base.append((no,t));depth+=delta;i+=1
    from collections import deque
    queue=deque(base)
    while queue or deferred:
        if not queue:
            if stack or ignore:raise SpecError("incomplete LikeC4 model before extend")
            ready=None
            for j,(n,target,block) in enumerate(deferred):
                matches=[target] if target in els else []
                if matches:ready=(j,n,matches[0],block);break
            if ready is None:raise SpecError("unresolved LikeC4 extend target(s): "+", ".join(x[1] for x in deferred))
            j,n,target,block=ready;deferred.pop(j)
            stack=[None,target]
            queue.extend(block+[(n,[("word","}")]),(n,[("word","}")])])
        no,t=queue.popleft()
        w=[x[1] for x in t]
        def bad(x): raise SpecError(f"LikeC4 line {no}: {x}")
        delta=sum(x==("word","{") for x in t)-sum(x==("word","}") for x in t)
        if ignore:
            ignore+=delta
            if ignore<0:bad("unbalanced ignored block")
            continue
        if not stack:
            if len(w)>=2 and w[0] in {"specification","views","deployment"} and (w[1]=="{" or w[0]=="views" and len(t)==3 and t[1][0]=="text" and w[2]=="{"):
                ignore=delta
                if ignore<0:bad("unbalanced block")
                skipped.append({"section":w[0],"line":no});continue
            if w==["model","{"]:model_seen=True;stack.append(None);continue
            bad("expected model/specification/views/deployment block")
        if w==["}"]:stack.pop();continue
        parent=stack[-1]
        props={"description","title","technology","style","metadata","link","icon","tag","tags","navigateTo","notation","summary"}
        if parent and (w[0] in props or w[0].startswith("#")):
            e=els[parent]
            if w[0] in {"description","title"} and len(t)==2 and t[1][0]=="text":
                if w[0]=="description":e["description"]="\n".join(filter(None,[e["description"],w[1]]))
                else:e["title"]=w[1]
            else:
                e.setdefault("metadata",[]).append({"line":no,"property":w[0],"tokens":w[1:]})
                skipped.append({"section":"element property "+w[0],"line":no})
                ignore=max(0,delta)
            continue
        if "<->" in w:bad("bidirectional relationship requires explicit two directed relationships")
        arrows=[i for i,x in enumerate(w) if t[i][0]=="word" and (x=="->" or re.fullmatch(r"-\[[^\]]+\]->",x) or x.startswith(".") and PATH.fullmatch(x[1:]))]
        if arrows:
            i=arrows[0];block=t[-1]==("word","{");bare=t[:-1] if block else t
            if i not in (0,1) or len(bare) not in (i+2,i+3) or len(bare)==i+3 and bare[-1][0]!="text":bad("unsupported relationship syntax")
            a=w[0] if i else "this"; b=w[i+1]; label=w[i+2] if len(bare)>i+2 else ""
            if not PATH.fullmatch(a) or not PATH.fullmatch(b):bad("invalid relationship endpoint")
            relations.append({"from":a,"to":b,"label":label,"context":parent,"line":no,"relationship_kind":w[i] if w[i]!="->" else None})
            if block:skipped.append({"section":"relationship properties","line":no});ignore=1
            continue
        block=t[-1]==("word","{");bare=t[:-1] if block else t;plain=[x[1] for x in bare]
        if len(plain)>=3 and plain[1]=="=":name,kind=plain[0],plain[2];tail=bare[3:]
        elif len(plain)>=2:kind,name=plain[:2];tail=bare[2:]
        else:bad("unsupported model statement")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*",name) or not ID.fullmatch(kind) or len(tail)>2 or any(x[0]!="text" for x in tail):bad("unsupported element syntax")
        if kind in props|{"include","exclude","extend"}:bad("unsupported element property")
        full=f"{parent}.{name}" if parent else name
        if full in els:bad(f"duplicate element {full}")
        els[full]={"kind":kind,"name":name,"parent":parent,"title":tail[0][1] if tail else None,"description":tail[1][1] if len(tail)==2 else None,"line":no}
        if block:stack.append(full)
    if stack or ignore or not model_seen or not els:raise SpecError("incomplete or empty LikeC4 model")
    return els,relations,skipped

def mapping(c,key):
    v=c.get(key,{})
    if not isinstance(v,dict) or any(not isinstance(a,str) or not isinstance(b,str) for a,b in v.items()): raise SpecError(f"{key} must be string mapping")
    return v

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

def read_sources(c):
    if "source" in c and "sources" in c:raise SpecError("choose source or sources")
    paths=c.get("sources",[c.get("source")])
    if not isinstance(paths,list) or not paths or any(not isinstance(p,str) or not p for p in paths):
        raise SpecError("sources must be a nonempty ordered list of paths")
    if len({Path(p).resolve() for p in paths})!=len(paths):raise SpecError("duplicate source file")
    return "\n".join(Path(p).read_text(encoding="utf-8-sig") for p in paths),paths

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
