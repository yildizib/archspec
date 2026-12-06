"""Dependency-free compiler for ArchSpec 0.3."""
from pathlib import Path
import re, shlex, math, json

ID = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
QID = re.compile(r"[A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*\Z")
KINDS = set("actor system container module service adapter port database queue external ui worker".split())
MODES = set("dependency call http sql publish consume".split())
TYPES = set("UUID STRING INT DECIMAL BOOL DATETIME".split())
METRICS = {"P95_LATENCY_MS", "ERROR_RATE_PCT", "RECOVERY_SECONDS", "MUTATION_SCORE_PCT"}
OPS = {"<", "<=", "=", "!=", ">=", ">"}

class SpecError(ValueError): pass

def canonical(model):
    return json.dumps(model, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"

def compile_file(path):
    path = Path(path).resolve()
    root = path.parent
    seen, stack, lines = set(), [], []
    def visit(p, origin):
        if not p.is_relative_to(root) or p.suffix != ".arch":
            raise SpecError(f"{origin}: import must be a .arch file inside the root directory")
        if p in stack:
            raise SpecError(f"{origin}: import cycle: " + " -> ".join(x.name for x in stack+[p]))
        if p in seen: return
        stack.append(p)
        try:
            raw = p.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as e:
            raise SpecError(f"{origin}: cannot read {p.name}: {e}") from e
        for i, line in enumerate(raw.splitlines(),1):
            loc = f"{p.relative_to(root)}:{i}"
            try: t = shlex.split(line, comments=True)
            except ValueError as e: raise SpecError(f"{loc}: {e}") from e
            if not t: continue
            if t[0] == "IMPORT":
                if len(t)!=2 or Path(t[1]).is_absolute():
                    raise SpecError(f"{loc}: expected IMPORT relative-path")
                # Import statements occupy top-level positions only.
                lines.append((None,loc,p))
                visit((p.parent/t[1]).resolve(),loc)
            else: lines.append((t,loc,p))
        stack.pop(); seen.add(p)
    visit(path,str(path))
    return compile_lines(lines, path)

def compile_lines(lines, root):
    m = {"version":"0.3","system":None, **{k:{} for k in (
        "components","operations","relations","flows","entities","fields","links","stores","rules","quality","decisions")}}
    locs = {}
    active = None
    def fail(loc,msg): raise SpecError(f"{loc}: {msg}")
    def check(ok,loc,msg):
        if not ok: fail(loc,msg)
    def put(cat,key,value,loc):
        check(key not in m[cat],loc,f"duplicate {cat}: {key}")
        m[cat][key]=value; locs[cat,key]=loc
    def name(s,loc,q=False):
        check(bool((QID if q else ID).fullmatch(s)),loc,f"invalid identifier: {s}")
        return s
    for t,loc,p in lines:
        if active and p!=active[2]: fail(loc,"flow cannot cross file boundary")
        if t is None:
            check(active is None,loc,"IMPORT cannot be inside FLOW")
            continue
        k=t[0]
        if active:
            if t==["END"]:
                check(bool(m["flows"][active[0]]),loc,"empty FLOW")
                active=None; continue
            check(k=="STEP" and (len(t)==2 or (len(t)==4 and t[2]=="CALL")),loc,"expected STEP relation [CALL operation] or END")
            name(t[1],loc)
            if len(t)==4: name(t[3],loc,True)
            steps=m["flows"][active[0]]
            locs["step",active[0],len(steps)]=loc
            steps.append({"relation":t[1],"operation":t[3] if len(t)==4 else None})
            continue
        if k=="SYSTEM" and len(t)==2:
            check(p==root,loc,"SYSTEM belongs in root file")
            check(m["system"] is None,loc,"duplicate SYSTEM")
            m["system"]=name(t[1],loc)
        elif k=="COMPONENT" and len(t)>=4 and t[2]=="KIND":
            key=name(t[1],loc); check(t[3] in KINDS,loc,"unknown component kind")
            v={"kind":t[3],"parent":None,"description":""}; tail=t[4:]
            if tail[:1]==["WITHIN"] and len(tail)>=2:
                v["parent"]=name(tail[1],loc); tail=tail[2:]
            if tail[:1]==["DESCRIPTION"] and len(tail)==2:
                v["description"]=tail[1]; tail=[]
            check(not tail,loc,"expected [WITHIN component] [DESCRIPTION text]")
            put("components",key,v,loc)
        elif k=="OPERATION" and len(t)==2:
            put("operations",name(t[1],loc,True),{},loc)
        elif k=="RELATION" and len(t)==8 and t[2]=="FROM" and t[4]=="TO" and t[6]=="VIA":
            check(t[7] in MODES,loc,"unknown relation mode")
            put("relations",name(t[1],loc),{"from":name(t[3],loc),"to":name(t[5],loc),"mode":t[7]},loc)
        elif k=="FLOW" and len(t)==2:
            key=name(t[1],loc); put("flows",key,[],loc); active=(key,loc,p)
        elif k=="ENTITY" and len(t)==4 and t[2]=="OWNER":
            put("entities",name(t[1],loc),{"owner":name(t[3],loc)},loc)
        elif k=="FIELD" and len(t)>=4 and t[2]=="TYPE":
            check(t[3] in TYPES,loc,"unknown field type")
            flags=t[4:]; check(len(flags)==len(set(flags)) and set(flags)<= {"PK","OPTIONAL","UNIQUE"},loc,"invalid field flags")
            check(not ("PK" in flags and "OPTIONAL" in flags),loc,"PK cannot be optional")
            put("fields",name(t[1],loc,True),{"type":t[3],"flags":sorted(flags)},loc)
        elif k=="UNIQUE" and len(t)==2:
            fields=[name(x,loc,True) for x in t[1].split(",")]
            check(len(fields)>=2 and len(set(fields))==len(fields),loc,"UNIQUE requires distinct composite fields")
            m.setdefault("unique_keys",{})
            put("unique_keys",",".join(sorted(fields)),sorted(fields),loc)
        elif k=="LINK" and len(t)==4 and t[2]=="REFERENCES":
            src=[name(x,loc,True) for x in t[1].split(",")]
            dst=[name(x,loc,True) for x in t[3].split(",")]
            check(len(src)==len(dst) and len(set(src))==len(src) and len(set(dst))==len(dst),loc,"LINK requires equally sized distinct field lists")
            pairs=sorted(zip(src,dst))
            put("links",",".join(a for a,b in pairs),",".join(b for a,b in pairs),loc)
        elif k=="STORE" and len(t)==4 and t[2]=="IN":
            put("stores",name(t[1],loc),name(t[3],loc),loc)
        elif k=="RULE" and len(t)>=3:
            key=name(t[1],loc); cmd=t[2:]
            if len(cmd)==7 and cmd[0]=="FORBID" and cmd[1]=="FROM" and cmd[3]=="TO" and cmd[5]=="VIA":
                check(cmd[6] in MODES,loc,"unknown rule mode")
                v={"kind":"forbid","from":name(cmd[2],loc),"to":name(cmd[4],loc),"mode":cmd[6]}
            elif len(cmd)==3 and cmd[:2]==["REQUIRE","RELATION"]:
                v={"kind":"require","relation":name(cmd[2],loc)}
            elif cmd==["CLOSED","DEPENDENCIES"]: v={"kind":"closed_dependencies"}
            elif cmd==["ACYCLIC","DEPENDENCIES"]: v={"kind":"acyclic_dependencies"}
            else: fail(loc,"unknown RULE expression")
            put("rules",key,v,loc)
        elif k=="QUALITY" and len(t)==8 and t[2]=="TARGET" and t[4]=="METRIC":
            check(t[5] in METRICS and t[6] in OPS,loc,"unknown metric/operator")
            try: n=float(t[7])
            except ValueError: fail(loc,"invalid metric threshold")
            check(math.isfinite(n) and n>=0 and (not t[5].endswith("_PCT") or n<=100),loc,"invalid metric threshold")
            put("quality",name(t[1],loc),{"target":name(t[3],loc,True),"metric":t[5],"op":t[6],"threshold":n},loc)
        elif k=="DECISION" and len(t) in (4,6) and t[2]=="BECAUSE":
            check(bool(t[3].strip()),loc,"empty decision reason")
            refs=[]
            if len(t)==6:
                check(t[4]=="ENFORCED_BY",loc,"expected ENFORCED_BY")
                refs=[name(x,loc) for x in t[5].split(",")]
                check(len(refs)==len(set(refs)),loc,"duplicate rule reference")
            put("decisions",name(t[1],loc),{"reason":t[3],"rules":sorted(refs)},loc)
        else: fail(loc,f"invalid statement: {' '.join(t)}")
    if active: fail(active[1],"unclosed FLOW")
    check(m["system"] is not None,str(root),"missing SYSTEM")
    check(bool(m["components"]),str(root),"no components")
    def ref(cat,key,where): check(key in m[cat],where,f"unknown {cat}: {key}")
    def at(cat,key): return locs[cat,key]
    for key,v in m["components"].items():
        if v["parent"]: ref("components",v["parent"],at("components",key))
    for key in m["components"]:
        visited=set(); cur=key
        while cur:
            check(cur not in visited,at("components",key),"containment cycle")
            visited.add(cur); cur=m["components"][cur]["parent"]
    for key in m["operations"]: ref("components",key.split(".")[0],at("operations",key))
    triples=set()
    for key,v in m["relations"].items():
        for side in ("from","to"): ref("components",v[side],at("relations",key))
        tr=triple(v); check(not (tr[0]==tr[1] and tr[2]=="dependency"),at("relations",key),"component-level self dependency is not meaningful"); check(tr not in triples,at("relations",key),"duplicate relation triple"); triples.add(tr)
    for key,steps in m["flows"].items():
        for i,s in enumerate(steps):
            where=locs["step",key,i]
            ref("relations",s["relation"],where); r=m["relations"][s["relation"]]
            check(r["mode"]!="dependency",where,"dependency is static, not a flow step")
            if s["operation"]:
                ref("operations",s["operation"],where)
                check(r["mode"] in {"call","http","sql"} and s["operation"].split(".")[0]==r["to"],where,"CALL operation must belong to relation target and use call/http/sql")
    for key,v in m["entities"].items(): ref("components",v["owner"],at("entities",key))
    for key in m["fields"]: ref("entities",key.split(".")[0],at("fields",key))
    for key in m["entities"]:
        keys=[v for f,v in m["fields"].items() if f.split(".")[0]==key and "PK" in v["flags"]]
        check(bool(keys),at("entities",key),"entity must have at least one PK (previously exactly one PK)")
        if len(keys)>1:m["version"]="0.4"
    if m.get("unique_keys") or any("," in a for a in m["links"]):m["version"]="0.4"
    for key,fields in m.get("unique_keys",{}).items():
        where=at("unique_keys",key)
        for f in fields: ref("fields",f,where)
        check(len({f.split(".")[0] for f in fields})==1,where,"UNIQUE fields must belong to one entity")
    for key,v in m["links"].items():
        where=at("links",key); src=key.split(","); dst=v.split(",")
        for f in src+dst: ref("fields",f,where)
        check(len({f.split(".")[0] for f in src})==1 and len({f.split(".")[0] for f in dst})==1,where,"LINK each side must belong to one entity")
        check(all(m["fields"][a]["type"]==m["fields"][b]["type"] for a,b in zip(src,dst)) and unique_fields(m,dst),where,"LINK target must be unique and types must match")
    for key,v in m["stores"].items():
        where=at("stores",key); ref("entities",key,where); ref("components",v,where)
        check(m["components"][v]["kind"]=="database",where,"STORE target must be database")
    for key,v in m["rules"].items():
        where=at("rules",key)
        if v["kind"]=="forbid":
            for side in ("from","to"): ref("components",v[side],where)
            check(triple(v) not in triples,where,"FORBID contradicts declared relation")
        elif v["kind"]=="require": ref("relations",v["relation"],where)
        elif v["kind"]=="acyclic_dependencies": check(not cycle(triples),where,"declared dependency cycle")
    for key,v in m["quality"].items(): ref("operations",v["target"],at("quality",key))
    check(not (m["rules"].keys() & m["quality"].keys()),str(root),"rule/quality identifier collision")
    for key,v in m["decisions"].items():
        for r in v["rules"]: check(r in m["rules"] or r in m["quality"],at("decisions",key),f"unknown rule/quality: {r}")
    return m

def unique_fields(m,fields):
    """The complete PK or declared unique tuple, never an individual PK member."""
    keys=set(fields)
    if not keys: return False
    entity=fields[0].split(".")[0]
    pk={f for f,v in m["fields"].items() if f.split(".")[0]==entity and "PK" in v["flags"]}
    return keys==pk or len(keys)==1 and "UNIQUE" in m["fields"][fields[0]]["flags"] or any(keys==set(v) for v in m.get("unique_keys",{}).values())

def triple(v): return v["from"],v["to"],v["mode"]

def cycle(triples):
    # Kahn's topological test; no Python recursion limit on long graphs.
    from collections import deque
    edges={}; indegree={}
    for a,b,mode in triples:
        if mode!="dependency": continue
        indegree.setdefault(a,0)
        if b not in edges.setdefault(a,set()):
            edges[a].add(b); indegree[b]=indegree.get(b,0)+1
    ready=deque(n for n,deg in indegree.items() if deg==0)
    count=0
    while ready:
        n=ready.popleft(); count+=1
        for b in edges.get(n,()):
            indegree[b]-=1
            if indegree[b]==0: ready.append(b)
    return count!=len(indegree)

def cycle_path(triples):
    """Return a deterministic concrete cycle using iterative DFS."""
    graph={}
    for a,b,mode in sorted(triples):
        if mode=="dependency": graph.setdefault(a,[]).append(b); graph.setdefault(b,[])
    done=set()
    for start in sorted(graph):
        if start in done: continue
        path=[start]; active={start:0}; stack=[iter(graph[start])]
        while stack:
            try: nxt=next(stack[-1])
            except StopIteration:
                done.add(path[-1]); active.pop(path.pop()); stack.pop(); continue
            if nxt in active: return path[active[nxt]:]+[nxt]
            if nxt not in done:
                active[nxt]=len(path); path.append(nxt); stack.append(iter(graph[nxt]))
    return []

def verify(model, evidence):
    """Only evaluates the supplied evidence; coverage is declared, not inferred."""
    if not isinstance(evidence,dict) or not isinstance(evidence.get("relations"),list):
        raise SpecError("evidence requires relations array")
    modes=evidence.get("covered_modes",[])
    if not isinstance(modes,list) or any(not isinstance(x,str) or x not in MODES for x in modes): raise SpecError("invalid covered_modes")
    seen=set()
    for v in evidence["relations"]:
        if not isinstance(v,dict) or any(not isinstance(v.get(k),str) for k in ("from","to","mode")) or v["from"] not in model["components"] or v["to"] not in model["components"] or v["mode"] not in MODES:
            raise SpecError("invalid observed relation")
        if v["mode"]=="dependency" and v["from"]==v["to"]: raise SpecError("component-level self dependency is not meaningful")
        seen.add(triple(v))
    expected={triple(v) for v in model["relations"].values()}
    results={}
    for key,r in sorted(model["rules"].items()):
        kind=r["kind"]
        mode=r.get("mode", "dependency")
        violations=[]
        if kind=="forbid": violations=[triple(r)] if triple(r) in seen else []
        elif kind=="require":
            t=triple(model["relations"][r["relation"]]); mode=t[2]
            if mode in modes and t not in seen: violations=[t]
            if t in seen: results[key]={"status":"PASS","violations":[]}; continue
        elif kind=="closed_dependencies": violations=sorted(t for t in seen-expected if t[2]=="dependency")
        elif kind=="acyclic_dependencies": path=cycle_path(seen); violations=["dependency cycle: "+" -> ".join(path)] if path else []
        results[key]={"status":"FAIL" if violations else "PASS" if mode in modes else "NOT_RUN","violations":violations}
    for q in model["quality"]: results[q]={"status":"NOT_RUN","violations":[]}
    def relation(t):
        return dict(zip(("from","to","mode"),t))
    comparison={
        "matched":[relation(t) for t in sorted(expected & seen)],
        "unexpected":[relation(t) for t in sorted(seen-expected)],
        "not_observed":[relation(t) for t in sorted(expected-seen) if t[2] in modes],
        "unknown":[relation(t) for t in sorted(expected-seen) if t[2] not in modes]
    }
    return {"scope":"supplied observation only; covered_modes are caller assertions",
            "evidence_scope":evidence.get("scope","unspecified"),"covered_modes":sorted(set(modes)),
            "comparison":comparison,"results":results}
