import json
from ...core import unique_fields

def generate(m,c):
    def label(s): return str(s).replace("&","&amp;").replace('"',"&quot;").replace("<","&lt;").replace(">","&gt;").replace("\n"," ")
    lines=["flowchart TD"]
    for key,v in sorted(m["components"].items()):
        lines.append(f'    c_{key}["{label(key)} ({v["kind"]})"]')
    for key,v in sorted(m["relations"].items()):
        lines.append(f'    c_{v["from"]} -->|{label(key)}: {v["mode"]}| c_{v["to"]}')
    out={"architecture.mmd":"\n".join(lines)+"\n"}
    if m["entities"]:
        lines=["erDiagram"]
        for key in sorted(m["entities"]):
            lines.append(f"    E_{key} {{")
            for f,v in sorted(m["fields"].items()):
                if f.split(".")[0]==key:
                    flags=[x for x,on in (("PK","PK" in v["flags"]),("UK","UNIQUE" in v["flags"]),("FK",any(f in a.split(",") for a in m["links"]))) if on]
                    flag=" "+", ".join(flags) if flags else ""
                    typ=v["type"]+("?" if "OPTIONAL" in v["flags"] else "")
                    lines.append(f'        {typ} {f.split(".")[1]}{flag}')
            lines.append("    }")
        for fields in m.get("unique_keys",{}).values():
            lines.append("    %% archspec-unique "+",".join("E_"+f for f in fields))
        for a,b in sorted(m["links"].items()):
            src=a.split(","); dst=b.split(",")
            left,right=src[0].split(".")[0],dst[0].split(".")[0]
            one="|o" if any("OPTIONAL" in m["fields"][f]["flags"] for f in src) else "||"
            many="o|" if unique_fields(m,src) else "o{"
            label=",".join(f.split(".")[1] for f in src)
            lines.append(f'    E_{right} {one}--{many} E_{left} : "{label}"')
            lines.append("    %% archspec-link "+",".join("E_"+f for f in src)+" REFERENCES "+",".join("E_"+f for f in dst))
        out["data.mmd"]="\n".join(lines)+"\n"
    for key,steps in sorted(m["flows"].items()):
        lines=["sequenceDiagram"]
        for s in steps:
            r=m["relations"][s["relation"]]
            lines.append(f'    c_{r["from"]}->>c_{r["to"]}: {s["operation"] or s["relation"]}')
        out[f"flow_{key}.mmd"]="\n".join(lines)+"\n"
    return out
