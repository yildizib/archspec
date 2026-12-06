"""Import a conservative Mermaid ERD subset into an ArchSpec fragment."""
import re, tempfile
from pathlib import Path
from ..core import ID,TYPES,SpecError,canonical,compile_file

NAME=r"[A-Za-z][A-Za-z0-9_-]*"
REL=re.compile(rf'({NAME})\s+(\|\||\|[oO]|[oO]\||\}}[oO]|\}}\|)\s*(--|\.\.)\s*(\|\||[oO]\||\|[oO]|[oO]\{{|\|\{{)\s+({NAME})\s*:\s*(.+)')
ENTITY=re.compile(rf'({NAME})(?:\[(?:"([^"]*)"|([^\]]+))\])?\s*\{{')
ATTR=re.compile(rf'([A-Za-z][A-Za-z0-9_\-]*(?:\([0-9, ]+\))?\??)\s+(\*?{NAME})(?:\s+(.*))?')
TYPEMAP={"uuid":"UUID","string":"STRING","text":"STRING","varchar":"STRING","char":"STRING",
         "int":"INT","integer":"INT","bigint":"INT","smallint":"INT","long":"INT",
         "decimal":"DECIMAL","numeric":"DECIMAL","bool":"BOOL","boolean":"BOOL",
         "datetime":"DATETIME","timestamp":"DATETIME","str":"STRING","date":"DATETIME","double":"DECIMAL","float":"DECIMAL"}
def fail(line,msg): raise SpecError(f"Mermaid ERD line {line}: {msg}")

def parse_erd(source, *, structural=False):
    """Line-oriented subset, no implicit entity or fields."""
    entities={}; relations=[]; active=None; header=False; fenced=False; closed=False; front=False
    for n,raw in enumerate(source.lstrip("\ufeff").splitlines(),1):
        line=raw.strip()
        if not header and line=="---": front=not front; continue
        if front: continue
        if not line or line.startswith("%%"): continue
        if not header and line.lower() in {"```mermaid","```mermaid-example"}:
            if fenced: fail(n,"duplicate fence")
            fenced=True; continue
        if closed: fail(n,"content after closing fence")
        if fenced and line=="```":
            if active or not header: fail(n,"premature closing fence")
            closed=True; continue
        if not header:
            if line!="erDiagram": fail(n,"expected erDiagram")
            header=True; continue
        if active:
            if line=="}":
                active=None; continue
            match=ATTR.fullmatch(line)
            if not match: fail(n,"unsupported attribute declaration")
            typ,name,rest=match.groups(); pk=name.startswith("*"); name=name.lstrip("*")
            flags=set(); comment=None
            if rest:
                q=re.fullmatch(r'(.*?)\s*"([^"]*)"',rest)
                if q: rest,comment=q.groups()
                rest=rest.strip()
                if rest:
                    vals=[x.strip() for x in rest.split(",")]
                    if len(vals)!=len(set(vals)) or not set(vals)<={"PK","FK","UK"}:
                        fail(n,"expected PK, FK, UK or trailing quoted comment")
                    flags.update(vals)
            if pk: flags.add("PK")
            fields=entities[active]["fields"]
            if name in fields: fail(n,f"duplicate field {active}.{name}")
            fields[name]={"type":typ,"flags":sorted(flags),"comment":comment,"line":n}
            continue
        if re.match(r"^(?:classDef|class|style)\s+",line):continue
        if line.startswith("direction "):
            if line not in {"direction TB","direction TD","direction BT","direction LR","direction RL"}: fail(n,"invalid direction")
            continue
        m=ENTITY.fullmatch(line)
        if m:
            name,alias1,alias2=m.groups()
            if name in entities:
                if (alias1 or alias2) and entities[name]["alias"]!=(alias1 or alias2):fail(n,f"conflicting alias {name}")
            else:entities[name]={"alias":alias1 or alias2,"fields":{},"line":n}
            active=name; continue
        # Standard textual cardinality aliases, normalized before parsing.
        alias={"only one":"||","exactly one":"||","zero or one":"|o","one or zero":"|o","zero or more":"}o","one or more":"}|","one or many":"}|"}
        words=re.fullmatch(rf"({NAME})\s+(only one|exactly one|zero or one|one or zero|zero or more|one or more|one or many)\s+(to|optionally to)\s+(only one|exactly one|zero or one|one or zero|zero or more|one or more|one or many)\s+({NAME})\s*:\s*(.*)",line,re.I)
        if words:
            a,l,style,r,b,label=words.groups(); right={"||":"||","|o":"o|","}o":"o{","}|":"|{"}[alias[r.lower()]]
            line=f"{a} {alias[l.lower()]}{'--' if style.lower()=='to' else '..'}{right} {b} : {label}"
        m=REL.fullmatch(line)
        if m:
            a,ca,style,cb,b,label=m.groups();ca,cb=ca.lower(),cb.lower()
            if label.startswith('"') or label.endswith('"'):
                if len(label)<2 or not label.startswith('"') or not label.endswith('"') or '"' in label[1:-1]: fail(n,"invalid relationship label")
                label=label[1:-1]
            relations.append({"left":a,"left_card":ca,"style":style,"right_card":cb,"right":b,"label":label,"line":n}); continue
        fail(n,"unsupported ERD syntax (entity block or symbolic relationship expected)")
    if not header or active or front or fenced and not closed: raise SpecError("Mermaid ERD incomplete")
    if structural:
        for r in relations:
            for k in ("left","right"):
                entities.setdefault(r[k],{"alias":None,"fields":{},"line":r["line"]})
        if not entities:raise SpecError("Mermaid ERD contains no entities")
        return entities,relations
    if not entities: raise SpecError("Mermaid ERD has no attribute-bearing entities")
    for r in relations:
        for k in ("left","right"):
            if r[k] not in entities: fail(r["line"],f"entity {r[k]} needs an attribute block")
    return entities,relations

def _mapping(c,key):
    val=c.get(key,{})
    if not isinstance(val,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in val.items()):
        raise SpecError(f"{key} must be a string mapping")
    return val

def convert(source,model,c):
    mode=c.get("mode","strict")
    if mode not in {"strict","structural"}:raise SpecError("mode must be strict or structural")
    raw,rels=parse_erd(source,structural=mode=="structural")
    if mode=="structural":
        # A relationship-only diagram is not a physical schema. Never invent
        # fields, keys, FK direction, ownership or types just to compile it.
        missing=[name for name,e in raw.items() if not any("PK" in f["flags"] for f in e["fields"].values())]
        draft={"status":"STRUCTURAL_DRAFT","complete":False,"entities":raw,"relationships":rels,
               "missing_primary_keys":missing,"unresolved_relationships":len(rels),
               "notes":["Structural projection only; cardinalities and labels are preserved, but no FK mapping is inferred.",
                        "Supply real attributes, PKs and explicit FK mappings before strict import."]}
        report={**draft,"source_erd":source,"warnings":[{"line":None,"message":"structural draft is not a compilable ArchSpec schema; no imported.arch emitted"}]}
        return {"structural-draft.json":canonical(draft),"import-report.json":canonical(report)}

    names=_mapping(c,"entity_names"); fields_map=_mapping(c,"field_names")
    owners=_mapping(c,"owners"); stores=_mapping(c,"stores"); type_map=_mapping(c,"types"); explicit=_mapping(c,"links")
    if type(c.get("read_archspec_metadata",False))!=bool:raise SpecError("read_archspec_metadata must be boolean")
    metadata={}; unique_groups=[]
    qid=r"[A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*"
    qlist=qid+r"(?:,"+qid+r")*"
    for n,line in enumerate(source.splitlines(),1):
        if line.strip().startswith("%% archspec-link"):
            found=re.fullmatch(r"%% archspec-link ("+qlist+r") REFERENCES ("+qlist+r")",line.strip())
            if not found:fail(n,"invalid ArchSpec link metadata")
            a,b=found.groups()
            if a in metadata or a in explicit and explicit[a]!=b:fail(n,"duplicate or conflicting ArchSpec link metadata")
            metadata[a]=b
        elif line.strip().startswith("%% archspec-unique"):
            found=re.fullmatch(r"%% archspec-unique ("+qlist+r")",line.strip())
            if not found:fail(n,"invalid ArchSpec unique metadata")
            if not c.get("read_archspec_metadata"):fail(n,"composite unique metadata requires read_archspec_metadata")
            unique_groups.append(found.group(1).split(","))
    if c.get("read_archspec_metadata"):
        explicit={**metadata,**explicit}
    if not set(names)<=raw.keys() or not set(owners)<=raw.keys() or not set(stores)<=raw.keys():
        raise SpecError("entity_names/owners/stores contains unknown ERD entity")
    if not set(fields_map)<= {f"{e}.{f}" for e,v in raw.items() for f in v["fields"]}:
        raise SpecError("field_names contains unknown ERD field")
    if type(c.get("strip_export_prefix",False))!=bool or type(c.get("infer_label_links",False))!=bool:
        raise SpecError("strip_export_prefix/infer_label_links must be boolean")
    warnings=[]; ids={}; data={}; field_ids={}; raw_fields={}
    for n,line in enumerate(source.splitlines(),1):
        if re.match(r"^\s*(?:---|classDef\s|class\s|style\s)",line):warnings.append({"line":n,"message":"diagram presentation metadata retained in report only"})
    def warn(line,text): warnings.append({"line":line,"message":text})
    for name,e in raw.items():
        ident=names.get(name,name[2:] if c.get("strip_export_prefix") and name.startswith("E_") else name)
        if not ID.fullmatch(ident): fail(e["line"],f"entity {name} needs entity_names mapping to valid ArchSpec ID")
        if ident in ids.values() or ident in model["entities"]: fail(e["line"],f"duplicate/existing entity {ident}")
        ids[name]=ident
        owner=owners.get(name,c.get("owner")); store=stores.get(name,c.get("store"))
        if not isinstance(owner,str) or owner not in model["components"]: fail(e["line"],f"{name}: configure existing owner component")
        if store is not None and (not isinstance(store,str) or store not in model["components"] or model["components"][store]["kind"]!="database"):
            fail(e["line"],f"{name}: store must be existing database component")
        data[name]={"owner":owner,"store":store}
        if e["alias"] is not None: warn(e["line"],"entity display alias retained in report only")
        seen=set(); pk=[]
        for field,v in e["fields"].items():
            q=f"{name}.{field}"; fid=fields_map.get(q,field)
            if not ID.fullmatch(fid) or fid in seen: fail(v["line"],f"{q}: invalid or duplicate ArchSpec field ID")
            seen.add(fid); field_ids[q]=f"{ident}.{fid}"
            typ=v["type"]; nullable=typ.endswith("?"); base=typ.rstrip("?")
            converted=type_map.get(base,TYPEMAP.get(base.lower().split("(")[0]))
            if converted not in TYPES: fail(v["line"],f"unsupported type {base}; provide explicit types mapping")
            if "(" in base or base.upper()!=converted: warn(v["line"],f"logical type mapping {base} → {converted}; physical type constraints are not preserved")
            flags=set(v["flags"]); is_fk="FK" in flags
            flags.discard("FK")
            if "UK" in flags: flags.remove("UK"); flags.add("UNIQUE")
            if nullable: flags.add("OPTIONAL")
            if "PK" in flags:
                pk.append(q)
                if nullable: fail(v["line"],"primary key cannot be nullable")
            if v["comment"]: warn(v["line"],"attribute comment retained in report only")
            raw_fields[q]={"type":converted,"flags":flags,"fk":is_fk,"line":v["line"]}
        if not pk: fail(e["line"],f"{name}: at least one primary key required (previously exactly one primary key)")
        data[name]["pk"]=pk
    # Tuple mapping is explicit; infer only uniquely identifiable single-column FK.
    def valid_tuple(q):
        return q and len(set(q))==len(q) and all(f in raw_fields for f in q) and len({f.split(".")[0] for f in q})==1
    def unique(q):
        return valid_tuple(q) and (set(q)==set(data[q[0].split(".")[0]]["pk"]) or len(q)==1 and "UNIQUE" in raw_fields[q[0]]["flags"] or any(set(q)==set(g) for g in unique_groups))
    if any(not valid_tuple(g) or len(g)<2 for g in unique_groups):raise SpecError("invalid composite unique metadata")
    for a,b in explicit.items():
        if not valid_tuple(a.split(",")) or not valid_tuple(b.split(",")) or len(a.split(","))!=len(b.split(",")):raise SpecError("links contains unknown or invalid ERD field tuple")
    assigned={}; rel_report=[]
    from collections import Counter
    pairs=Counter(tuple(sorted((r["left"],r["right"]))) for r in rels)
    def max_one(card): return card in {"||","o|","|o"}
    def optional(card): return card in {"o|","|o"}
    for rel in rels:
        a,b=rel["left"],rel["right"]; ca,cb=rel["left_card"],rel["right_card"]
        if not max_one(ca) and not max_one(cb):fail(rel["line"],"many-to-many requires an explicit junction entity")
        multi=pairs[tuple(sorted((a,b)))]>1
        if multi and not c.get("infer_label_links"):fail(rel["line"],"multiple relationships between same entities require distinct field-name labels and infer_label_links=true")
        candidates=[]
        for parent,child,pc,cc in ((a,b,ca,cb),(b,a,cb,ca)):
            if not max_one(pc):continue
            def candidate(rank,src,dst):
                if src in assigned:return
                ss,ds=src.split(","),dst.split(",")
                if ss[0].split(".")[0]!=child or ds[0].split(".")[0]!=parent:return
                label=",".join(f.split(".")[1] for f in ss)
                if multi and label!=rel["label"]:return
                if src==dst or not unique(ds) or any(raw_fields[x]["type"]!=raw_fields[y]["type"] for x,y in zip(ss,ds)):return
                if not max_one(cc) and unique(ss):return
                candidates.append((rank,src,dst,pc,cc))
            for src,dst in explicit.items():candidate(3,src,dst)
            if len(data[parent]["pk"])!=1:continue
            dst=data[parent]["pk"][0]
            for src,f in raw_fields.items():
                if any(src in k.split(",") for k in explicit):continue
                if f["fk"]:candidate(2,src,dst)
                elif c.get("infer_label_links") and src.split(".")[1]==rel["label"]:candidate(1,src,dst)
        if candidates:
            high=max(x[0] for x in candidates);candidates=list(dict.fromkeys(x for x in candidates if x[0]==high))
            if len(candidates)>1 and c.get("infer_label_links"):
                matched=[x for x in candidates if ",".join(f.split(".")[1] for f in x[1].split(","))==rel["label"]]
                if len(matched)==1:candidates=matched
        if len(candidates)!=1:fail(rel["line"],"cannot determine a unique FK mapping; configure links (and distinct field-naming labels if needed)")
        rank,src,dst,pc,cc=candidates[0];ss=src.split(",")
        if optional(pc):
            if len(ss)==1:
                if "PK" in raw_fields[src]["flags"]:fail(rel["line"],"optional relationship cannot use primary key FK")
                raw_fields[src]["flags"].add("OPTIONAL")
            elif not any("OPTIONAL" in raw_fields[f]["flags"] for f in ss):fail(rel["line"],"optional composite FK requires explicit nullable attributes")
        elif any("OPTIONAL" in raw_fields[f]["flags"] for f in ss):fail(rel["line"],"nullable attribute contradicts mandatory parent")
        if max_one(cc) and not unique(ss):
            if len(ss)==1:raw_fields[src]["flags"].add("UNIQUE")
            else:unique_groups.append(ss)
        assigned[src]=dst
        if cc in {"||","}|","|{"}:warn(rel["line"],"minimum-one participation on child side is not representable in ArchSpec")
        warn(rel["line"],"relationship label and identifying/non-identifying style retained in report only")
        rel_report.append(dict(rel,**{"from":src,"to":dst,"mapping":"explicit" if rank==3 else "FK-inferred" if rank==2 else "label-inferred"}))
    if metadata and not c.get("read_archspec_metadata"):
        if any(assigned.get(a)!=b for a,b in metadata.items()):
            raise SpecError("ArchSpec link metadata differs from inferred links; enable read_archspec_metadata or supply matching explicit links")
        warn(None,"ArchSpec link metadata checked against inferred links; enable read_archspec_metadata for explicit target conversion")
    dangling={q for q,v in raw_fields.items() if v["fk"] and q not in {f for a in assigned for f in a.split(",")}}|(set(explicit)-assigned.keys())
    if dangling: raise SpecError("unmapped FK or explicit link: "+", ".join(sorted(dangling)))
    lines=["# Imported Mermaid ERD fragment; review import-report.json before merging."]
    for name,e in raw.items():
        ident=ids[name]; d=data[name]
        lines+=["",f"ENTITY {ident} OWNER {d['owner']}"]
        for field in e["fields"]:
            q=f"{name}.{field}"; f=raw_fields[q]
            flags=" ".join(x for x in ("PK","UNIQUE","OPTIONAL") if x in f["flags"])
            lines.append(f"FIELD {field_ids[q]} TYPE {f['type']}"+(" "+flags if flags else ""))
        if d["store"]: lines.append(f"STORE {ident} IN {d['store']}")
    for g in sorted(unique_groups):
        lines.append("UNIQUE "+",".join(field_ids[f] for f in g))
    if assigned:
        lines.append("")
        for a,b in sorted(assigned.items()): lines.append("LINK "+",".join(field_ids[f] for f in a.split(","))+" REFERENCES "+",".join(field_ids[f] for f in b.split(",")))
    fragment="\n".join(lines)+"\n"
    # Validate actual fragment with untouched core in an isolated root and
    # existing owner/storage component kinds (not a mutation of base spec).
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp); (folder/"imported.arch").write_text(fragment,encoding="utf-8")
        stub=["SYSTEM ERDImportValidation"]+[f"COMPONENT {k} KIND {v['kind']}" for k,v in model["components"].items()]+['IMPORT "imported.arch"']
        (folder/"root.arch").write_text("\n".join(stub)+"\n",encoding="utf-8")
        compile_file(folder/"root.arch")
    report={"status":"CONVERTED_WITH_WARNINGS" if warnings else "CONVERTED","validation":"fragment compiled with existing component kinds; base model unchanged",
            "source_erd":source,"entity_count":len(raw),"field_count":len(raw_fields),"link_count":len(assigned),"warnings":warnings,
            "entities":raw,"entity_ids":ids,"field_ids":field_ids,"relationships":rel_report,
            "notes":["Review data ownership, physical constraints and discarded diagram semantics before importing."]}
    return {"imported.arch":fragment,"import-report.json":canonical(report)}

def generate(model,c):
    path=c.get("source")
    if not isinstance(path,str): raise SpecError("mermaid_erd_import requires source path")
    try: source=Path(path).read_text(encoding="utf-8")
    except (OSError,UnicodeError) as e: raise SpecError(f"cannot read Mermaid ERD: {e}") from e
    return convert(source,model,c)
