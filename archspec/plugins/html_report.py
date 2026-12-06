"""Standalone architecture conformance report; optional Graphviz rendering."""
import html,json,subprocess,shutil
from ..core import canonical,compile_file,SpecError,triple
from .diff import compare
from .report_support import evidence_and_report,describe_rule

def generate(m,c):
    evidence, report=evidence_and_report(m,c)
    esc=lambda x:html.escape(str(x),quote=True)
    palette={"matched":"#23865e","unexpected":"#b73b3b","not_observed":"#b77a20","unknown":"#7890a5"}
    categories={"matched":"Matched","unexpected":"Unexpected","not_observed":"Not observed","unknown":"Unknown"}
    status={triple(v):k for k,vs in report["comparison"].items() for v in vs}
    origins={triple(v):v.get("origins",[]) for v in evidence["relations"]}
    expected=[triple(r) for r in m["relations"].values()]
    observed=sorted(set(triple(r) for r in evidence["relations"]))
    def graph(edges,title):
        # IDs are validated by the compiler; JSON quoted DOT strings escape labels.
        lines=['digraph arch {','graph [rankdir=LR,bgcolor="transparent",pad=0.2];',
               'node [shape=box,style="rounded,filled",fillcolor="#f4f7fa",color="#b8c6d5",fontname="sans-serif",fontsize=11];',
               'edge [fontname="sans-serif",fontsize=10];']
        for key,v in sorted(m["components"].items()):
            lines.append(f'n_{key} [label={json.dumps(key+" / "+v["kind"])}];')
        for a,b,mode in sorted(edges):
            s=status[a,b,mode]
            style="dashed" if s in {"unknown","not_observed"} else "solid"
            lines.append(f'n_{a} -> n_{b} [label={json.dumps(mode)},color="{palette[s]}",style="{style}"];')
        lines.append("}")
        dot="\n".join(lines)+"\n"
        svg=""
        if c.get("render_graphs",True) and shutil.which("dot") and len(m["components"])<=80 and len(edges)<=300:
            try:
                p=subprocess.run(["dot","-Tsvg"],input=dot,text=True,capture_output=True,timeout=20)
                if p.returncode==0 and "<svg" in p.stdout:
                    svg=p.stdout[p.stdout.index("<svg"):].replace("<svg ","<svg role=\"img\" aria-label=\""+esc(title)+"\" ",1)
            except (OSError,subprocess.TimeoutExpired): pass
        return dot,svg
    expected_dot,expected_svg=graph(expected,"Expected architecture")
    observed_dot,observed_svg=graph(observed,"Observed architecture")
    count={k:len(v) for k,v in report["comparison"].items()}
    rules=report["results"]
    counts={s:sum(v["status"]==s for v in rules.values()) for s in ("PASS","FAIL","NOT_RUN")}
    def rows(category):
        out=[]
        for v in report["comparison"][category]:
            o=origins.get(triple(v),[])
            details="<br>".join(esc(x.get("file",""))+(":"+esc(x.get("line")) if x.get("line") is not None else "")+" — "+esc(x.get("reference","")) for x in o[:30] if isinstance(x,dict))
            if len(o)>30: details+=f"<br>… {len(o)-30} more references in JSON"
            out.append(f'<tr><td>{esc(v["from"])}</td><td>{esc(v["to"])}</td><td>{esc(v["mode"])}</td><td>{details or "—"}</td></tr>')
        return "".join(out) or '<tr><td colspan="4">None</td></tr>'
    tables="".join(f'<section><h3>{categories[k]} <span class="count">{count[k]}</span></h3><div class="scroll"><table><thead><tr><th>From</th><th>To</th><th>Mode</th><th>Source evidence</th></tr></thead><tbody>{rows(k)}</tbody></table></div></section>' for k in categories)
    rule_rows=[]
    for k,r in sorted(rules.items(),key=lambda x:({"FAIL":0,"NOT_RUN":1,"PASS":2}[x[1]["status"]],x[0])):
        detail=describe_rule(m["rules"][k]) if k in m["rules"] else str(m["quality"][k])
        rule_rows.append(f'<tr><td>{esc(k)}</td><td><b class="{r["status"]}">{r["status"]}</b></td><td>{esc(detail)}</td><td>{esc(json.dumps(r["violations"],ensure_ascii=False))}</td></tr>')
    diagnostics=evidence.get("compiler_errors",[])
    diagnostic_html=""
    discovered=evidence.get("discovered_files")
    if discovered is None and evidence.get("modules"): discovered=sum(x.get("expected_files",0) for x in evidence["modules"])
    scanned=evidence.get("scanned_files")
    scan_summary=f"{scanned}/{discovered} files ({scanned/discovered:.1%})" if isinstance(scanned,int) and isinstance(discovered,int) and discovered>0 else "not measured"
    release=evidence.get("java_release")
    release_info=str(release) if release is not None else "JDK default / unspecified"
    if evidence.get("java_profile"):
        p=evidence["java_profile"];release_info=("release "+str(p["release"])) if p.get("release") else ("source "+str(p.get("source"))+" / target "+str(p.get("target"))) if p.get("source") or p.get("target") else release_info
    if evidence.get("modules"): release_info=", ".join(f"{x['id']}: {x.get('java_profile') or x.get('java_release') or 'default'}" for x in evidence["modules"])
    coverage_summary=f"<p><b>File coverage:</b> {esc(scan_summary)} (file count is not semantic coverage)<br><b>Java profile:</b> {esc(release_info)}</p>"
    if evidence.get("cache"): coverage_summary+="<p><b>Cache:</b> "+esc("hit" if evidence["cache"].get("hit") else "miss")+"</p>"
    if evidence.get("modules"):
        cache_reports=[x["cache"] for x in evidence["modules"] if x.get("cache")]
        if cache_reports:coverage_summary+=f"<p><b>Module cache:</b> {sum(bool(x.get('hit')) for x in cache_reports)}/{len(cache_reports)} hits</p>"
    if evidence.get("jpms_modules"):
        rows=""
        for mod in evidence["jpms_modules"]:
            for directive in mod.get("directives",[]):
                rows+="<tr><td>"+esc(mod["name"])+"</td><td>"+esc(directive["kind"])+"</td><td>"+esc(directive["subject"])+"</td><td>"+esc(directive.get("details",""))+"</td></tr>"
        coverage_summary+="<section><h2>JPMS descriptors</h2><p>Declared module directives; only explicitly bound requires edges are projected into the architecture graph.</p><table><thead><tr><th>Module</th><th>Directive</th><th>Subject</th><th>Details</th></tr></thead><tbody>"+rows+"</tbody></table></section>"
    if diagnostics or any(evidence.get(k) for k in ("unmapped_files","missing_components","unresolved_references","skipped_files")):
        diagnostic_html="<section><h2>Coverage limitations</h2><pre>"+esc(json.dumps({k:evidence.get(k,[]) for k in ("compiler_errors","unmapped_files","missing_components","unresolved_references","skipped_files")},ensure_ascii=False,indent=2))+"</pre></section>"
    baseline_html=""
    changes=None
    if c.get("baseline"):
        changes=compare(compile_file(c["baseline"]),m)
        baseline_html="<section><h2>Previous → Expected</h2><p>Semantic model changes (not source code drift).</p><div class='scroll'><table><thead><tr><th>Category</th><th>ID</th><th>Change</th><th>Previous</th><th>Expected</th></tr></thead><tbody>"
        for x in changes["changes"]:
            kind="Added" if x["before"] is None else "Removed" if x["after"] is None else "Modified"
            baseline_html+=f'<tr><td>{esc(x["category"])}</td><td>{esc(x["id"])}</td><td>{kind}</td><td><pre>{esc(json.dumps(x["before"],ensure_ascii=False))}</pre></td><td><pre>{esc(json.dumps(x["after"],ensure_ascii=False))}</pre></td></tr>'
        baseline_html+="</tbody></table></div></section>"
    doc=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(m["system"])} — Architecture report</title>
<style>
:root{{font-family:system-ui,sans-serif;color:#182536;background:#f5f7fa;line-height:1.5}}body{{max-width:1200px;margin:auto;padding:24px}}header,section,.metric{{background:white;border:1px solid #dce3eb;border-radius:12px;padding:18px;margin:12px 0}}h1,h2,h3{{line-height:1.2;margin-top:0}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}}.metric{{margin:0}}.metric strong{{display:block;font-size:2rem}}.PASS{{color:#18704a}}.FAIL{{color:#a62828}}.NOT_RUN{{color:#735c26}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;text-align:left}}th,td{{border-bottom:1px solid #e2e7ef;padding:9px;vertical-align:top;overflow-wrap:anywhere}}th{{background:#f4f7fa}}svg{{max-width:100%;height:auto}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}.muted{{color:#526175}}.count{{font-size:.85em;color:#526175}}.legend{{display:flex;gap:15px;flex-wrap:wrap}}@media(max-width:500px){{body{{padding:12px}}section,header{{padding:12px}}}}@media print{{body{{background:white}}section{{break-inside:avoid}}}}
</style></head><body>
<header><p class="muted">ARCHSPEC · CONFORMANCE REPORT</p><h1>{esc(m["system"])}</h1><p>Expected architecture compared with independently collected evidence.</p><p><b>Scope:</b> {esc(report["evidence_scope"])}<br><b>Covered modes:</b> {esc(", ".join(report["covered_modes"]) or "none")}</p><p class="muted">PASS is evidence-scoped, not a proof of full application correctness. An unexpected edge is a difference; only a violated rule makes it a failure.</p></header>
<div class="metrics">{''.join(f'<div class="metric"><span>{esc(k)}</span><strong style="color:{palette[k]}">{v}</strong></div>' for k,v in count.items())}{''.join(f'<div class="metric"><span>Rules {k}</span><strong class="{k}">{v}</strong></div>' for k,v in counts.items())}</div>
<div class="grid"><section><h2>Expected architecture</h2>{expected_svg or "<p>Graph rendering unavailable; use the relation tables below or expected.dot.</p>"}</section><section><h2>Observed architecture</h2><p class="muted">Only observed edges shown.</p>{observed_svg or "<p>Graph rendering unavailable; use the relation tables below or observed.dot.</p>"}</section></div>
<div class="legend">{''.join(f'<span style="color:{palette[k]}">● {categories[k]}</span>' for k in categories)}</div>
<section><h2>Rule results</h2><div class="scroll"><table><thead><tr><th>Rule</th><th>Status</th><th>Contract</th><th>Violations</th></tr></thead><tbody>{''.join(rule_rows)}</tbody></table></div></section>
{coverage_summary}{diagnostic_html}{tables}{baseline_html}</body></html>'''
    out={"report.html":doc,"expected.dot":expected_dot,"observed.dot":observed_dot,"report.json":canonical(report),"evidence.json":canonical(evidence)}
    if changes is not None: out["changes.json"]=canonical(changes)
    # report is not an evidence-producing scanner; avoid ambiguity of verify --plugin.
    out["source-evidence.json"]=out.pop("evidence.json")
    return out
