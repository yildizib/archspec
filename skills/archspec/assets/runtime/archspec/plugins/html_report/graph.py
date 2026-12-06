"""Optional DOT/SVG rendering for architecture reports."""
import html
import json
import shutil
import subprocess

def render_graph(model, config, status, palette, edges, title):
    esc = lambda x: html.escape(str(x), quote=True)
    # IDs are validated by the compiler; JSON quoted DOT strings escape labels.
    lines=['digraph arch {','graph [rankdir=LR,bgcolor="transparent",pad=0.2];',
           'node [shape=box,style="rounded,filled",fillcolor="#f4f7fa",color="#b8c6d5",fontname="sans-serif",fontsize=11];',
           'edge [fontname="sans-serif",fontsize=10];']
    for key,v in sorted(model["components"].items()):
        lines.append(f'n_{key} [label={json.dumps(key+" / "+v["kind"])}];')
    for a,b,mode in sorted(edges):
        s=status[a,b,mode]
        style="dashed" if s in {"unknown","not_observed"} else "solid"
        lines.append(f'n_{a} -> n_{b} [label={json.dumps(mode)},color="{palette[s]}",style="{style}"];')
    lines.append("}")
    dot="\n".join(lines)+"\n"
    svg=""
    if config.get("render_graphs",True) and shutil.which("dot") and len(model["components"])<=80 and len(edges)<=300:
        try:
            p=subprocess.run(["dot","-Tsvg"],input=dot,text=True,capture_output=True,timeout=20)
            if p.returncode==0 and "<svg" in p.stdout:
                svg=p.stdout[p.stdout.index("<svg"):].replace("<svg ","<svg role=\"img\" aria-label=\""+esc(title)+"\" ",1)
        except (OSError,subprocess.TimeoutExpired): pass
    return dot,svg
