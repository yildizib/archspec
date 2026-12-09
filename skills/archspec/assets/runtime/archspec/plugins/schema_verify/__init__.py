"""Technology-neutral schema evidence comparison. No source execution or core changes."""
import hashlib
import json
from pathlib import Path
from ...core import SpecError, canonical
from .sources import sql_static, importer_report, erd_source

from .comparison import FORMAT, validate, compare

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
        representative = next((x for x in r["checks"] if x["status"] == r["status"]), None)
        decision = (f"{representative['code']} on {representative['subject']} returned {r['status']}"
                    if representative and r["status"] != "PASS" else f"{r['counts']['PASS']} configured checks passed")
        summary = f"{decision} comparing {r['expected']} ({loaded[r['expected']]['producer']}) to {r['actual']} ({loaded[r['actual']]['producer']})."
        md += [f"## {r['expected']} → {r['actual']}: {r['status']}","",summary,"", "| Status | Check | Subject | Expected | Actual |","|---|---|---|---|---|"]
        def cell(v):return str(v).replace("|","\\|").replace("\n"," ")
        for x in r["checks"]:
            if x["status"]!="PASS":md.append("| "+" | ".join(cell(x[k]) for k in ("status","code","subject","expected","actual"))+" |")
        md.append("")
    return {"schema-verification.json":canonical(report),"schema-verification.md":"\n".join(md)+"\n"}
