"""Optional source-only JPA mapping evidence producer (not an ORM runtime)."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from ..core import SpecError, canonical


JPA = ("jakarta.persistence.", "javax.persistence.")
KINDS = {"Entity", "MappedSuperclass", "Embeddable"}
RELATIONS = {"ManyToOne", "OneToOne", "OneToMany", "ManyToMany"}
TYPES = {
    "String":"STRING", "char":"STRING", "Character":"STRING",
    "byte":"INT","Byte":"INT","short":"INT","Short":"INT","int":"INT","Integer":"INT","long":"INT","Long":"INT",
    "float":"DECIMAL","Float":"DECIMAL","double":"DECIMAL","Double":"DECIMAL","BigDecimal":"DECIMAL","BigInteger":"INT",
    "boolean":"BOOL","Boolean":"BOOL","UUID":"UUID","Date":"DATETIME","LocalDate":"DATETIME","LocalTime":"DATETIME",
    "LocalDateTime":"DATETIME","Instant":"DATETIME","OffsetDateTime":"DATETIME","ZonedDateTime":"DATETIME","Timestamp":"DATETIME",
}
def annotations(holder, context):
    result={}
    for a in holder["annotations"]:
        q=a["name"]; short=q.rsplit(".",1)[-1]
        if "." in q:
            valid=q in {p+short for p in JPA}
        else:
            explicit=[i for i in context["imports"] if i.endswith("."+short)]
            valid=any(i in {p+short for p in JPA} for i in explicit) if explicit else any(p+"*" in context["imports"] for p in JPA)
        if valid:
            result[short]=a["args"]
    return result

def extract(raw, naming="identity", default_schema=""):
    if naming not in {"identity","snake_case"}: raise SpecError("naming must be identity or snake_case")
    def implicit(s):
        if naming=="identity": return s
        return re.sub(r"([a-z0-9])([A-Z])",r"\1_\2",re.sub(r"([A-Z])([A-Z][a-z])",r"\1_\2",s)).lower()
    issues=[]; classes={}; tables={}; entities={}; relations=[]; foreign_keys=[]
    def origin(c,m=None): return {"file":c["file"],"line":(m or c)["line"],"class":c["name"],**({"member":m["name"]} if m else {})}
    def issue(code,c,m=None,detail=""):
        issues.append({"code":code,"detail":detail,"origin":origin(c,m)})
    for c in raw["classes"]:
        if c["name"] in classes: raise SpecError("duplicate Java type: "+c["name"])
        c["jpa"]=annotations(c,c); classes[c["name"]]=c
    def resolve(t,c):
        if not isinstance(t,str): return None
        t=t.strip().removesuffix(".class")
        if t in classes: return classes[t]
        candidates={i for i in c["imports"] if i.endswith("."+t) and i in classes}
        local=c["package"]+"."+t if c["package"] else t
        if local in classes: candidates.add(local)
        for i in c["imports"]:
            if i.endswith(".*") and i[:-1]+t in classes: candidates.add(i[:-1]+t)
        if len(candidates)==1:return classes[next(iter(candidates))]
        return None
    def literal(a,k,default,c,m=None):
        v=a.get(k,default)
        if type(v)!=type(default):
            issue("UNRESOLVED_ANNOTATION_VALUE",c,m,k);return None
        return v
    def name(a,k,default,c,m=None):
        v=literal(a,k,"",c,m)
        return (v or default) if v is not None else None
    def table_name(a,default,c,m=None):
        n=name(a,"name",default,c,m); schema=name(a,"schema",default_schema,c,m)
        if a.get("catalog"):issue("CATALOG_NOT_SUPPORTED",c,m)
        if not n or schema is None:return None
        return schema+"."+n if schema else n
    def table(t): return tables.setdefault(t,{"columns":{},"primary_key":[],"unique_groups":[],"origins":[]})
    def column(t,n,typ,nullable,unique,pk,c,m,**extra):
        if not t or not n:return
        tb=table(t); cols=tb["columns"]
        entry={"type":typ,"nullable":False if pk else nullable,"unique":unique,"origins":[origin(c,m)],**extra}
        if n in cols:
            old=cols[n]
            for key in ("type","nullable","unique"):
                if old.get(key) is not None and entry.get(key) is not None and old[key]!=entry[key]:
                    issue("CONFLICTING_COLUMN_MAPPING",c,m,t+"."+n+" "+key)
                    old[key]=None
                elif old.get(key) is None:old[key]=entry.get(key)
            old["origins"]+=entry["origins"]
        else:cols[n]=entry
        if pk and n not in tb["primary_key"]:tb["primary_key"].append(n)
    def unique_groups(t,a,c,m=None):
        constraints=a.get("uniqueConstraints",[])
        if isinstance(constraints,dict):constraints=[constraints]
        for uc in constraints:
            cols=uc.get("args",{}).get("columnNames",[]) if isinstance(uc,dict) else []
            if isinstance(cols,str):cols=[cols]
            if not cols or not all(isinstance(x,str) for x in cols):issue("UNRESOLVED_UNIQUE_CONSTRAINT",c,m);continue
            group=sorted(set(cols))
            if group not in table(t)["unique_groups"]:table(t)["unique_groups"].append(group)
    def hierarchy(c):
        chain=[c]; seen={c["name"]}
        while chain[-1]["extends"]:
            parent=resolve(chain[-1]["extends"],chain[-1])
            if not parent:
                # A non-persistent external superclass cannot be established from source alone.
                issue("UNRESOLVED_SUPERCLASS",chain[-1],detail=chain[-1]["extends"]);break
            if parent["name"] in seen:raise SpecError("cyclic JPA inheritance")
            if "Entity" in parent["jpa"]:
                issue("ENTITY_INHERITANCE_UNSUPPORTED",c,detail=parent["name"]);break
            if "MappedSuperclass" not in parent["jpa"]:break
            seen.add(parent["name"]);chain.append(parent)
        return list(reversed(chain))
    for c in sorted(classes.values(),key=lambda x:x["name"]):
        a=c["jpa"]
        if "Entity" not in a:continue
        en=name(a["Entity"],"name",c["name"].rsplit(".",1)[-1],c)
        t=table_name(a.get("Table",{}),implicit(en) if en else None,c)
        if not t:continue
        if t in tables:issue("MULTIPLE_ENTITIES_SAME_TABLE",c,detail=t)
        table(t)["origins"].append(origin(c))
        entities[c["name"]]={"table":t,"origin":origin(c),"id_members":{}}
        unique_groups(t,a.get("Table",{}),c)
        for unsupported in ("Inheritance","SecondaryTable","SecondaryTables","AttributeOverride","AttributeOverrides","AssociationOverride","AssociationOverrides","IdClass"):
            if unsupported in a:issue("UNSUPPORTED_"+unsupported.upper(),c)
    for q,e in entities.items():
        c=classes[q]; t=e["table"]; chain=hierarchy(c)
        # JPA access is selected by identifier location, unless explicitly overridden.
        access=set()
        for part in chain:
            for k,mode in (("fields","FIELD"),("methods","PROPERTY")):
                if any({"Id","EmbeddedId"} & annotations(m,part).keys() for m in part[k]):access.add(mode)
        explicit=c["jpa"].get("Access",{}).get("value")
        if isinstance(explicit,dict):access={explicit.get("expression","").rsplit(".",1)[-1]}
        if len(access)!=1 or not access<= {"FIELD","PROPERTY"}:
            issue("AMBIGUOUS_ACCESS",c);continue
        mode=next(iter(access))
        for part in chain:
            if part is not c and "Access" in part["jpa"]:issue("SUPERCLASS_ACCESS_OVERRIDE",part)
            opposite=part["methods" if mode=="FIELD" else "fields"]
            for member in opposite:
                if "Access" in annotations(member,part):issue("MEMBER_ACCESS_OVERRIDE",part,member)
            for m in part["fields" if mode=="FIELD" else "methods"]:
                a=annotations(m,part)
                if {"static","transient"} & set(m["flags"]) or "Transient" in a:continue
                prop=m["name"]
                if mode=="PROPERTY":
                    if m["parameters"] or m["type"]=="void":continue
                    mt=re.fullmatch(r"(?:get|is)([A-Z].*)",prop)
                    if not mt:continue
                    s=mt[1];prop=s if len(s)>1 and s[:2].isupper() else s[0].lower()+s[1:]
                if "Access" in a:issue("MEMBER_ACCESS_OVERRIDE",part,m);continue
                if any(k in a for k in ("Embedded","EmbeddedId","ElementCollection","MapsId","Convert","AttributeOverride","AttributeOverrides","AssociationOverride","AssociationOverrides","Lob")):
                    issue("UNSUPPORTED_MAPPING",part,m,",".join(sorted(a)));continue
                rel=RELATIONS & a.keys()
                if rel:
                    if len(rel)!=1:issue("AMBIGUOUS_RELATION",part,m);continue
                    kind=next(iter(rel)); ra=a[kind]; target_type=ra.get("targetEntity")
                    if isinstance(target_type,dict):target_type=target_type.get("expression")
                    elif target_type is None:
                        match=re.search(r"<\s*([\w.]+)\s*>",m["type"])
                        target_type=match[1] if match else m["type"]
                    target=resolve(target_type,part)
                    record={"entity":q,"member":prop,"kind":kind,"target":target["name"] if target else target_type,"mapped_by":ra.get("mappedBy",""),"annotations":a,"origin":origin(part,m)}
                    relations.append(record)
                    if not target or target["name"] not in entities:
                        issue("UNRESOLVED_RELATION_TARGET",part,m,str(target_type));continue
                    # Resolve after all scalar IDs have been scanned.
                    record["_pending"]=(part,m,target,prop,t)
                    continue
                ca=a.get("Column",{}); n=name(ca,"name",implicit(prop),part,m)
                if ca.get("table"):issue("SECONDARY_COLUMN_TABLE",part,m);continue
                typ=TYPES.get(m["type"].rsplit(".",1)[-1])
                if "Enumerated" in a:
                    enum=a["Enumerated"].get("value",{"expression":"ORDINAL"})
                    typ="STRING" if isinstance(enum,dict) and enum.get("expression","").endswith("STRING") else "INT" if isinstance(enum,dict) and enum.get("expression","").endswith("ORDINAL") else None
                if ca.get("columnDefinition"):
                    definition=ca["columnDefinition"]
                    mapped={"date":"DATETIME","timestamp":"DATETIME","datetime":"DATETIME","boolean":"BOOL","bool":"BOOL","int":"INT","integer":"INT","bigint":"INT","smallint":"INT","text":"STRING","varchar":"STRING","char":"STRING","uuid":"UUID","decimal":"DECIMAL","numeric":"DECIMAL"}.get(definition.strip().lower()) if isinstance(definition,str) else None
                    if mapped:typ=mapped
                    else:typ=None;issue("CUSTOM_COLUMN_DEFINITION",part,m,str(definition))
                if typ is None:issue("UNKNOWN_COLUMN_TYPE",part,m,m["type"])
                pk="Id" in a
                nullable=literal(ca,"nullable",True,part,m) if "nullable" in ca else None
                if a.get("Basic",{}).get("optional") is False:nullable=False
                unique=literal(ca,"unique",False,part,m) if "unique" in ca else None
                column(t,n,typ,nullable,unique,pk,part,m,java_type=m["type"],length=ca.get("length"),precision=ca.get("precision"),scale=ca.get("scale"))
                if pk and n:e["id_members"][prop]=n
                for key in ("length","precision","scale"):
                    if key in ca and type(ca[key])!=int:
                        issue("UNRESOLVED_ANNOTATION_VALUE",part,m,key)
                        if n and n in table(t)["columns"]:table(t)["columns"][n][key]=None
    def join_cols(a):
        if "JoinColumn" in a:return [a["JoinColumn"]]
        if "JoinColumns" in a:
            v=a["JoinColumns"].get("value",[])
            return [x["args"] for x in (v if isinstance(v,list) else [v]) if isinstance(x,dict) and "args" in x]
        return []
    def fk(source,target,joins,default,c,m,unique=False,required=False):
        dest=table(target)["primary_key"]
        if not joins:
            if len(dest)!=1:issue("UNRESOLVED_IMPLICIT_JOIN",c,m,target);return
            joins=[{"name":implicit(default+"_"+dest[0])}]
        sc=[];dc=[]
        for i,j in enumerate(joins):
            d=name(j,"referencedColumnName",dest[0] if len(dest)==1 else None,c,m)
            n=name(j,"name",implicit(default+"_"+d) if d else None,c,m)
            if not d or not n or d not in table(target)["columns"]:
                issue("UNRESOLVED_JOIN_COLUMN",c,m,str(j));return
            nullable=literal(j,"nullable",True,c,m) if "nullable" in j else False if required else None
            u=literal(j,"unique",False,c,m) if "unique" in j else True if unique and len(joins)==1 else None
            column(source,n,table(target)["columns"][d]["type"],nullable,u,False,c,m)
            sc.append(n);dc.append(d)
        if unique and len(sc)>1:table(source)["unique_groups"].append(sorted(sc))
        if any(j.get("foreignKey") for j in joins):
            issue("CUSTOM_FOREIGN_KEY_POLICY",c,m)
            return
        foreign_keys.append({"from_table":source,"from_columns":sc,"to_table":target,"to_columns":dc,"origin":origin(c,m)})
    for r in relations:
        pending=r.pop("_pending",None)
        if not pending:continue
        c,m,target,prop,t=pending; a=r["annotations"]; kind=r["kind"]; other=entities[target["name"]]["table"]
        if r["mapped_by"]:
            if not isinstance(r["mapped_by"],str) or not any(x["entity"]==target["name"] and x["member"]==r["mapped_by"] and x["target"]==r["entity"] and not x["mapped_by"] for x in relations):
                issue("UNRESOLVED_MAPPED_BY",c,m,str(r["mapped_by"]))
            continue
        joins=join_cols(a)
        if "JoinTable" in a or kind=="ManyToMany" or kind=="OneToMany" and not joins:
            jt=a.get("JoinTable",{})
            if not jt.get("name"):
                issue("IMPLICIT_JOIN_TABLE_NAME",c,m,prop);continue
            tn=table_name(jt,implicit(t.rsplit(".",1)[-1]+"_"+other.rsplit(".",1)[-1]),c,m)
            if not tn:continue
            table(tn)["origins"].append(origin(c,m));unique_groups(tn,jt,c,m)
            def nested(k):
                v=jt.get(k,[])
                return [x["args"] for x in (v if isinstance(v,list) else [v]) if isinstance(x,dict) and "args" in x]
            left=nested("joinColumns");right=nested("inverseJoinColumns")
            if not left or not right:issue("IMPLICIT_JOIN_TABLE_COLUMNS",c,m,tn);continue
            fk(tn,t,left,prop,c,m);fk(tn,other,right,prop,c,m,unique=kind in {"OneToMany","OneToOne"})
        elif kind=="OneToMany":fk(other,t,joins,prop,c,m)
        else:fk(t,other,joins,prop,c,m,unique=kind=="OneToOne",required=a[kind].get("optional") is False)
    for q,e in entities.items():
        if not table(e["table"])["primary_key"]:issue("MISSING_ENTITY_ID",classes[q])
    for t,tb in tables.items():
        if len(tb["primary_key"])==1:tb["columns"][tb["primary_key"][0]]["unique"]=True
        tb["primary_key"].sort();tb["unique_groups"]=sorted({tuple(x) for x in tb["unique_groups"]})
    return {"format":"archspec.schema-evidence/v1","producer":"java_jpa_scanner","status":"PARTIAL" if issues or raw["errors"] or not entities else "COMPLETE",
            "scope":"source-declared JPA mappings; not provider-resolved physical schema","naming":naming,"tables":tables,"entities":entities,"relationships":relations,"foreign_keys":foreign_keys,"issues":issues,"parse_errors":raw["errors"]}

def generate(model,c):
    roots=c.get("source_roots")
    if not isinstance(roots,list) or not roots or not all(isinstance(x,str) for x in roots):raise SpecError("java_jpa_scanner requires source_roots array")
    roots=[Path(x).resolve() for x in roots]
    if any(not r.is_dir() for r in roots):raise SpecError("JPA source root not found")
    files=sorted({p.resolve() for r in roots for p in r.rglob("*.java") if p.resolve().is_relative_to(r) and p.name not in {"module-info.java","package-info.java"}})
    if not files:raise SpecError("no Java sources found")
    if any("\n" in str(p) or "\r" in str(p) for p in files):raise SpecError("unsupported newline in Java path")
    timeout=c.get("timeout_seconds",120)
    if type(timeout)!=int or not 1<=timeout<=600:raise SpecError("timeout_seconds must be 1..600")
    def display(p):
        i=next(i for i,r in enumerate(roots) if p.is_relative_to(r))
        return (f"root{i+1}/" if len(roots)>1 else "")+p.relative_to(roots[i]).as_posix()
    hashes={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with tempfile.TemporaryDirectory() as d:
        manifest=Path(d)/"sources.txt";manifest.write_text("\n".join(map(str,files)),encoding="utf-8")
        try:
            proc=subprocess.run(["java",str(Path(__file__).with_name("JpaSourceScanner.java")),str(manifest)],capture_output=True,text=True,encoding="utf-8",timeout=timeout,check=True)
            raw=json.loads(proc.stdout)
        except (OSError,subprocess.SubprocessError,ValueError) as exc:raise SpecError("JPA source parsing failed (Java 17+ with compiler module required): "+str(exc)+(("\n"+exc.stderr[-1500:]) if isinstance(exc,subprocess.CalledProcessError) and exc.stderr else "")) from exc
    for x in raw["classes"]+raw["errors"]:
        if x["file"]:
            x["file"]=display(Path(x["file"]))
    schema=c.get("default_schema","")
    if not isinstance(schema,str):raise SpecError("default_schema must be a string")
    evidence=extract(raw,c.get("naming","identity"),schema)
    if any(hashlib.sha256(p.read_bytes()).hexdigest()!=digest for p,digest in hashes.items()):
        raise SpecError("Java source changed during scanning; rerun against a stable checkout")
    evidence["scanned_files"]=len(files)
    evidence["source_files"]=[{"path":display(p),"sha256":digest} for p,digest in hashes.items()]
    return {"schema-evidence.json":canonical(evidence)}
