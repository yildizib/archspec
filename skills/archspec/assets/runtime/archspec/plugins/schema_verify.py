"""Technology-neutral schema evidence comparison. No source execution or core changes."""
import hashlib
import json
from pathlib import Path
from ..core import SpecError, canonical
from .schema_sources import sql_static, importer_report, erd_source

FORMAT="archspec.schema-evidence/v1"
def load_source(spec):
    if not isinstance(spec,dict) or not isinstance(spec.get("path"),str):raise SpecError("schema source needs kind and path")
    kind=spec.get("kind"); path=spec["path"]
    if kind=="sql":return sql_static(path,spec.get("dialect"))
    if kind=="erd":return erd_source(path)
    r=json.loads(Path(path).read_text(encoding="utf-8"))
    if kind=="sql_import_report":return importer_report(r)
    if kind=="evidence":
        if r.get("format")!=FORMAT:raise SpecError("unknown schema evidence format")
        return r
    raise SpecError("source kind must be evidence, sql, sql_import_report or erd")

def validate(e):
    if e.get("format")!=FORMAT or e.get("status") not in {"COMPLETE","PARTIAL"} or not isinstance(e.get("tables"),dict):raise SpecError("invalid schema evidence")
    for t,tb in e["tables"].items():
        if not isinstance(tb,dict) or "columns" not in tb or "primary_key" not in tb or "unique_groups" not in tb:raise SpecError("invalid schema table "+t)
        if tb["columns"] is not None:
            if not isinstance(tb["columns"],dict):raise SpecError("invalid columns "+t)
            for k,v in tb["columns"].items():
                if not isinstance(v,dict):raise SpecError("invalid column "+t+"."+k)
                if v.get("nullable") not in (None,True,False) or v.get("unique") not in (None,True,False):raise SpecError("invalid column constraint "+t+"."+k)
    if e.get("foreign_keys") is not None and not isinstance(e["foreign_keys"],list):raise SpecError("invalid foreign keys")

def compare(expected,actual,*,table_map=None,column_map=None,strict_extra=False):
    """Directed expected -> actual comparison; unknown remains NOT_RUN."""
    validate(expected);validate(actual)
    table_map=table_map or {};column_map=column_map or {}
    if set(table_map)-expected["tables"].keys():raise SpecError("unknown expected table mapping")
    if set(column_map)-{t+"."+k for t,v in expected["tables"].items() for k in (v["columns"] or {})}:raise SpecError("unknown expected column mapping")
    if any(not isinstance(v,str) or not v for v in [*table_map.values(),*column_map.values()]):raise SpecError("invalid name mapping")
    def tn(t):return table_map.get(t,t)
    def cn(t,k):return column_map.get(t+"."+k,k)
    if len({tn(t) for t in expected["tables"]})!=len(expected["tables"]):raise SpecError("colliding table mappings")
    for t,tb in expected["tables"].items():
        cols=tb["columns"] or {}
        if len({cn(t,k) for k in cols})!=len(cols):raise SpecError("colliding column mappings for "+t)
    checks=[]
    def check(code,subject,a,b,*,available=True,origin=None,notes=None):
        conditional=any(e.get("source_status")=="REVIEWED_PROJECTION" for e in (expected,actual))
        if conditional:
            available=False;notes=(notes+"; " if notes else "")+"reviewed procedural projection is conditional"
        status="NOT_RUN" if not available else "PASS" if a==b else "FAIL"
        checks.append({"code":code,"subject":subject,"status":status,"expected":a,"actual":b,
                       **({"origins":origin} if origin else {}),**({"note":notes} if notes else {})})
    et=expected["tables"];at=actual["tables"]
    def covered(e,facet):return e.get("coverage",{}).get(facet,e["status"]=="COMPLETE")
    for t,v in sorted(et.items()):
        dest=tn(t);w=at.get(dest)
        check("TABLE_EXISTS",t,True,w is not None,available=w is not None or covered(actual,"tables"),origin=v.get("origins"))
        if w is None:continue
        ec=v["columns"];ac=w["columns"]
        if ec is None or ac is None:
            check("COLUMN_COVERAGE",t,True,None,available=False);continue
        for k,f in sorted(ec.items()):
            d=cn(t,k);g=ac.get(d);subject=t+"."+k
            check("COLUMN_EXISTS",subject,True,g is not None,available=g is not None or covered(actual,"columns"),origin=f.get("origins"))
            if g is None:continue
            for key in ("type","nullable","length","precision","scale"):
                if f.get(key) is not None:
                    ambiguous=key=="type" and f[key]=="BOOL" and g.get("type")=="INT" and actual.get("dialect")=="mysql" and str(g.get("original_type","")).lower().startswith("tinyint")
                    check(key.upper(),subject,f[key],g.get(key),available=g.get(key) is not None and not ambiguous,origin=f.get("origins"),
                          notes="MySQL TINYINT can represent boolean or numeric data; provider conversion not proven" if ambiguous else None)
            # Only positive uniqueness declarations are requirements; extra DB constraints are allowed.
            if f.get("unique") is True:check("UNIQUE",subject,True,g.get("unique"),available=g.get("unique") is True or g.get("unique") is not None and covered(actual,"unique"),origin=f.get("origins"))
        if v["primary_key"] is not None and v["primary_key"]:
            a=sorted(cn(t,k) for k in v["primary_key"]);b=sorted(w["primary_key"]) if w["primary_key"] is not None else None
            check("PRIMARY_KEY",t,a,b,available=b is not None,origin=v.get("origins"))
        for group in v["unique_groups"] or []:
            target=sorted(cn(t,k) for k in group)
            known=w["unique_groups"]
            ok=(known is not None and target in [sorted(g) for g in known]) or target==sorted(w["primary_key"] or []) or len(target)==1 and ac.get(target[0],{}).get("unique") is True
            check("UNIQUE_GROUP",t+"."+",".join(group),True,ok,available=ok or known is not None and covered(actual,"unique"))
        if strict_extra:
            for k in sorted(ac.keys()-{cn(t,k) for k in ec}):check("EXTRA_COLUMN",dest+"."+k,False,True,available=covered(expected,"columns"))
    if strict_extra:
        for t in sorted(at.keys()-{tn(t) for t in et}):check("EXTRA_TABLE",t,False,True,available=covered(expected,"tables"))
    def fk_tuple(f,mapped=False):
        s=f["from_table"];t=f["to_table"]
        return (tn(s) if mapped else s,tuple(cn(s,k) if mapped else k for k in f["from_columns"]),
                tn(t) if mapped else t,tuple(cn(t,k) if mapped else k for k in f["to_columns"]))
    ef=expected.get("foreign_keys");af=actual.get("foreign_keys")
    known={fk_tuple(f) for f in af or []}
    for f in ef or []:
        val=fk_tuple(f,True);exists=val in known
        check("FOREIGN_KEY",f["from_table"]+"."+",".join(f["from_columns"]),list(val),list(val) if exists else None,
              available=af is not None and (exists or covered(actual,"foreign_keys")),origin=[f["origin"]] if "origin" in f else None)
    if ef is None or af is None:check("FOREIGN_KEY_COVERAGE","schema",True,None,available=False)
    if strict_extra and ef is not None and af is not None:
        wanted={fk_tuple(f,True) for f in ef}
        for f in sorted(known-wanted):check("EXTRA_FOREIGN_KEY",f[0]+"."+(",".join(f[1])),False,True,available=covered(expected,"foreign_keys"))
    for t,tb in et.items():
        for k,col in (tb["columns"] or {}).items():
            if col.get("foreign_key") is True:
                exists=any(f[0]==tn(t) and cn(t,k) in f[1] for f in known)
                check("ERD_FK_COLUMN",t+"."+k,True,exists,available=af is not None and (exists or covered(actual,"foreign_keys")))
    # ERD relations establish table adjacency, not physical cardinality or exact FK columns.
    if expected.get("producer")=="mermaid_erd":
        pairs={frozenset((f["from_table"],f["to_table"])) for f in af or []}
        for r in expected.get("relationships",[]):
            pair=frozenset((tn(r["left"]),tn(r["right"])))
            many_to_many=r["left_card"].startswith("}") and r["right_card"].endswith("{")
            check("RELATION_ADJACENCY",r["left"]+" -> "+r["right"],True,pair in pairs,available=not many_to_many and (pair in pairs or af is not None and covered(actual,"foreign_keys")),notes="many-to-many may use an intermediate join table; explicit mapping needed" if many_to_many else "direct FK adjacency only; cardinality is not verified")
    for side,e in (("expected",expected),("actual",actual)):
        if e["status"]!="COMPLETE":check("SOURCE_COVERAGE",side,True,None,available=False,notes="source has unresolved or unsupported mappings")
    if not checks:check("NO_COMPARABLE_EVIDENCE","schema",True,None,available=False)
    counts={s:sum(x["status"]==s for x in checks) for s in ("PASS","FAIL","NOT_RUN")}
    return {"status":"FAIL" if counts["FAIL"] else "NOT_RUN" if counts["NOT_RUN"] else "PASS","counts":counts,"checks":checks}

def generate(model,c):
    sources=c.get("sources")
    if not isinstance(sources,dict) or len(sources)<2:raise SpecError("schema_verify requires at least two named sources")
    loaded={}
    manifests={}
    for k,v in sorted(sources.items()):
        if not isinstance(v,dict) or not isinstance(v.get("path"),str):raise SpecError("schema source needs kind and path")
        path=Path(v["path"]);digest=hashlib.sha256(path.read_bytes()).hexdigest()
        loaded[k]=load_source(v)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise SpecError("schema source changed during verification: "+str(path))
        manifests[k]={"path":v["path"],"kind":v.get("kind"),"sha256":digest}
    pairs=c.get("comparisons")
    if not isinstance(pairs,list) or not pairs:raise SpecError("schema_verify requires explicit comparisons array")
    results=[]
    for pair in pairs:
        a=pair["expected"];b=pair["actual"]
        if a==b or a not in loaded or b not in loaded:raise SpecError("invalid schema comparison")
        strict=pair.get("strict_extra",False)
        if type(strict)!=bool:raise SpecError("strict_extra must be boolean")
        results.append({"expected":a,"actual":b,**compare(loaded[a],loaded[b],table_map=pair.get("table_map"),column_map=pair.get("column_map"),strict_extra=strict)})
    totals={s:sum(r["counts"][s] for r in results) for s in ("PASS","FAIL","NOT_RUN")}
    status="FAIL" if totals["FAIL"] else "NOT_RUN" if totals["NOT_RUN"] else "PASS"
    report={"format":"archspec.schema-verification/v1","status":status,"counts":totals,"comparisons":results,
            "sources":{k:{"producer":v["producer"],"status":v["status"],**manifests[k],"issues":v.get("issues",[]),"parse_errors":v.get("parse_errors",[])} for k,v in loaded.items()},
            "scope":"directed schema evidence checks only; no database connection or application execution"}
    md=["# Schema verification",f"**{status}** — {totals['PASS']} PASS / {totals['FAIL']} FAIL / {totals['NOT_RUN']} NOT_RUN","",
        "Schema verification is separate from core architecture-rule verification.",""]
    for r in results:
        md += [f"## {r['expected']} → {r['actual']}: {r['status']}","", "| Status | Check | Subject | Expected | Actual |","|---|---|---|---|---|"]
        def cell(v):return str(v).replace("|","\\|").replace("\n"," ")
        for x in r["checks"]:
            if x["status"]!="PASS":md.append("| "+" | ".join(cell(x[k]) for k in ("status","code","subject","expected","actual"))+" |")
        md.append("")
    return {"schema-verification.json":canonical(report),"schema-verification.md":"\n".join(md)+"\n"}
