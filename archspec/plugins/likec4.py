def generate(m,c):
    import json
    q=lambda s: json.dumps(s,ensure_ascii=False)
    kinds=sorted({x["kind"] for x in m["components"].values()})
    lines=["specification {"]+[f"  element {k}" for k in kinds]+["}","model {"]
    paths={}
    def emit(parent,depth,prefix):
        for key,v in sorted(m["components"].items()):
            if v["parent"]!=parent: continue
            path=prefix+["c_"+key]; paths[key]=".".join(path)
            lines.append("  "*depth+f'c_{key} = {v["kind"]} {q(key)} {{')
            if v["description"]: lines.append("  "*(depth+1)+"description "+q(v["description"]))
            emit(key,depth+1,path)
            lines.append("  "*depth+"}")
    emit(None,1,[])
    for key,r in sorted(m["relations"].items()):
        lines.append(f'  {paths[r["from"]]} -> {paths[r["to"]]} {q(key+" / "+r["mode"])}')
    lines+=["}","views {","  view index {","    include *","  }","}"]
    return {"architecture.c4":"\n".join(lines)+"\n"}
