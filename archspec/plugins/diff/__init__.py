from ...core import compile_file, canonical, SpecError

def compare(old,new):
    changes=[]
    if old["system"]!=new["system"]: changes.append({"category":"system","id":"system","before":old["system"],"after":new["system"]})
    for cat in sorted((set(new)|set(old))-{"version","system"}):
        for key in sorted(old.get(cat,{}).keys() | new.get(cat,{}).keys()):
            a,b=old.get(cat,{}).get(key),new.get(cat,{}).get(key)
            if a!=b: changes.append({"category":cat,"id":key,"before":a,"after":b})
    return {"changes":changes}
def generate(m,c):
    if not c.get("baseline"): raise SpecError("diff plugin requires baseline .arch path")
    return {"diff.json":canonical(compare(compile_file(c["baseline"]),m))}
