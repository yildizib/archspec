"""Plugin-private adapters. Never execute SQL or infer undocumented ERD fields."""
import re
from pathlib import Path
from ...core import SpecError
from ..sql_ddl_import.dialects import COMMON, VENDOR, DIALECTS
from ..sql_ddl_import.lexer import lex, statements, split_top, word, text
from ..sql_ddl_import.parser import Cursor
from ..mermaid_erd_import.parser import TYPEMAP, parse_erd

def sql_static(path,dialect):
    """CREATE TABLE snapshots (including PK-less associations); no migration execution."""
    if dialect not in {"postgresql","mysql","h2"}:raise SpecError("sql snapshot supports postgresql/mysql/h2; use importer_report for other dialects or migrations")
    tables={}; fks=[]; issues=[]
    def issue(code,ts,detail): issues.append({"code":code,"line":ts[0][2],"file":str(path),"detail":detail})
    def cols(cur):
        names=[]
        for part in split_top(cur.group(),","):
            x=Cursor(part,dialect);names.append(x.ident());x.done()
        if len(set(names))!=len(names):raise SpecError("duplicate SQL key columns")
        return names
    def ref(cur,table,sc):
        target=cur.qname();dc=cols(cur) if cur.rest() and word(cur.rest()[0])=="(" else []
        while cur.take("ON"):
            if not(cur.take("DELETE") or cur.take("UPDATE")):raise SpecError("unsupported FK action")
            if not(cur.take("CASCADE") or cur.take("RESTRICT") or cur.take("NO","ACTION") or cur.take("SET","NULL") or cur.take("SET","DEFAULT")):raise SpecError("unsupported FK action")
        fks.append({"from_table":table,"from_columns":sc,"to_table":target,"to_columns":dc})
    for ts in statements(lex(Path(path).read_text(encoding="utf-8-sig"),dialect),dialect):
        cur=Cursor(ts,dialect)
        if cur.take("CREATE","TABLE"):
            cur.take("IF","NOT","EXISTS");t=cur.qname()
            if t in tables:raise SpecError("duplicate SQL table "+t)
            tb={"columns":{},"primary_key":[],"unique_groups":[],"origins":[{"file":str(path),"line":ts[0][2]}]}
            tables[t]=tb
            for part in split_top(cur.group(),","):
                x=Cursor(part,dialect)
                if x.take("CONSTRAINT"):x.ident()
                if x.take("PRIMARY","KEY"):
                    if tb["primary_key"]:raise SpecError("duplicate SQL primary key "+t)
                    tb["primary_key"]=cols(x);x.done();continue
                if x.take("UNIQUE"):
                    x.take("KEY") or x.take("INDEX")
                    if x.rest() and word(x.rest()[0])!="(":x.ident()
                    tb["unique_groups"].append(cols(x));x.done();continue
                if x.take("FOREIGN","KEY"):
                    if x.rest() and word(x.rest()[0])!="(":x.ident()
                    sc=cols(x);x.need("REFERENCES");ref(x,t,sc);x.done();continue
                if x.take("INDEX") or x.take("KEY") or x.take("CHECK"):
                    # Non-unique index/check does not affect compared schema properties.
                    continue
                n=x.ident()
                if n in tb["columns"]:raise SpecError("duplicate SQL column "+t+"."+n)
                starts={"PRIMARY","UNIQUE","NOT","NULL","REFERENCES","CONSTRAINT","DEFAULT","CHECK","IDENTITY","AUTO_INCREMENT","GENERATED","COMMENT","COLLATE","UNSIGNED","ZEROFILL","ON"}
                typ=[];depth=0
                while x.rest():
                    w=word(x.rest()[0])
                    if not depth and w in starts:break
                    tok=x.rest()[0];x.i+=1
                    if w=="(":depth+=1
                    elif w==")":depth-=1
                    typ.append(tok)
                if not typ:raise SpecError("missing SQL type "+t+"."+n)
                base=[];depth=0
                for tok in typ:
                    w=word(tok)
                    if w=="(":depth+=1
                    elif w==")":depth-=1
                    elif not depth:base.append(tok[1].lower())
                key=" ".join(base);logical=VENDOR.get(dialect,{}).get(key,COMMON.get(key))
                if logical is None:issue("UNKNOWN_SQL_TYPE",part,t+"."+n+" "+key)
                nullable=True;unique=False;default=None
                while x.rest():
                    if x.take("CONSTRAINT"):x.ident()
                    elif x.take("PRIMARY","KEY"):
                        if tb["primary_key"]:raise SpecError("duplicate SQL primary key "+t)
                        tb["primary_key"].append(n);nullable=False
                    elif x.take("NOT","NULL"):nullable=False
                    elif x.take("NULL"):nullable=True
                    elif x.take("UNIQUE"):unique=True
                    elif x.take("REFERENCES"):
                        if dialect=="mysql":issue("MYSQL_INLINE_REFERENCES",part,t+"."+n);target=x.qname();cols(x) if x.rest() and word(x.rest()[0])=="(" else None
                        else:ref(x,t,[n])
                    elif x.take("GENERATED"):
                        if not(x.take("ALWAYS") or x.take("BY","DEFAULT")):raise SpecError("unsupported GENERATED")
                        x.need("AS","IDENTITY")
                        if x.rest() and word(x.rest()[0])=="(":x.group()
                        nullable=False
                    elif x.take("AUTO_INCREMENT"):nullable=False
                    elif x.take("UNSIGNED") or x.take("ZEROFILL"):pass
                    elif x.take("DEFAULT"):
                        start=x.i
                        if not x.take("NULL"):
                            depth=0
                            while x.rest():
                                w=word(x.rest()[0])
                                if not depth and w in starts:break
                                x.i+=1
                                if w=="(":depth+=1
                                elif w==")":depth-=1
                        if start==x.i:raise SpecError("missing SQL default")
                        default=text(x.ts[start:x.i])
                    elif x.take("CHECK"):x.group()
                    elif x.take("COLLATE"):x.qname()
                    elif x.take("COMMENT"):
                        if not x.rest() or x.rest()[0][0]!="literal":raise SpecError("invalid SQL comment")
                        x.i+=1
                    else:raise SpecError("unsupported SQL column clause: "+text(x.rest()))
                if key in {"serial","bigserial","smallserial"}:nullable=False
                size=re.fullmatch(r"(?:varchar|char|character varying|character)\s*\(\s*(\d+)\s*\)",text(typ),re.I)
                numeric=re.fullmatch(r"(?:decimal|numeric)\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)",text(typ),re.I)
                tb["columns"][n]={"type":logical,"nullable":nullable,"unique":unique,"original_type":text(typ),"default":default,
                    "length":int(size[1]) if size else None,"precision":int(numeric[1]) if numeric else None,"scale":int(numeric[2]) if numeric else None,
                    "origins":[{"file":str(path),"line":part[0][2]}]}
            if dialect=="mysql" and cur.take("ENGINE"):cur.need("=");cur.ident()
            cur.done()
        elif dialect=="h2" and cur.take("CREATE","SEQUENCE"):
            # Sequence generation is outside the compared schema; validate the bounded simple syntax.
            cur.take("IF","NOT","EXISTS");cur.qname()
            for tokens in (("START","WITH"),("INCREMENT","BY")):
                if cur.take(*tokens):
                    if not cur.rest() or not re.fullmatch(r"[0-9]+",cur.rest()[0][1]):raise SpecError("unsupported sequence argument")
                    cur.i+=1
            cur.done()
        elif cur.take("CREATE"):
            unique=cur.take("UNIQUE");cur.need("INDEX");cur.take("IF","NOT","EXISTS")
            if not cur.take("ON"):cur.ident();cur.need("ON")
            t=cur.qname()
            if t not in tables:raise SpecError("unknown index table "+t)
            group=cur.group()
            if unique:
                try:
                    cc=[]
                    for part in split_top(group,","):
                        x=Cursor(part,dialect);cc.append(x.ident());x.done()
                    cur.done();tables[t]["unique_groups"].append(cc)
                except SpecError:issue("UNSUPPORTED_UNIQUE_INDEX",ts,t)
            else:cur.done()
        else:raise SpecError("SQL snapshot requires CREATE TABLE/INDEX only; use existing migration importer report")
    if not tables:raise SpecError("no SQL tables")
    for t,tb in tables.items():
        for k in tb["primary_key"]:
            if k not in tb["columns"]:raise SpecError("unknown PK column "+t+"."+k)
            tb["columns"][k]["nullable"]=False
        for k,v in tb["columns"].items():
            if v["unique"]:tb["unique_groups"].append([k])
        if len(tb["primary_key"])==1:tb["columns"][tb["primary_key"][0]]["unique"]=True
        for g in tb["unique_groups"]:
            if not set(g)<=tb["columns"].keys():raise SpecError("unknown UNIQUE column "+t)
            if len(g)==1:tb["columns"][g[0]]["unique"]=True
        tb["unique_groups"]=[sorted(g) for g in tb["unique_groups"]]
    for f in fks:
        t=f["to_table"];s=f["from_table"]
        if t not in tables:raise SpecError("unknown FK table "+t)
        if not f["to_columns"]:f["to_columns"]=tables[t]["primary_key"][:]
        if not f["to_columns"] or len(f["from_columns"])!=len(f["to_columns"]) or not set(f["from_columns"])<=tables[s]["columns"].keys() or not set(f["to_columns"])<=tables[t]["columns"].keys():raise SpecError("invalid FK "+str(f))
        # Target uniqueness is required in PostgreSQL; MySQL historically allows some non-unique index targets.
        target=sorted(f["to_columns"]);tb=tables[t]
        if dialect=="postgresql" and target!=sorted(tb["primary_key"]) and target not in tb["unique_groups"]:
            raise SpecError("PostgreSQL FK does not reference a known unique key: "+str(f))
    return {"format":"archspec.schema-evidence/v1","producer":"sql_snapshot","dialect":dialect,"status":"PARTIAL" if issues else "COMPLETE","tables":tables,"foreign_keys":fks,"issues":issues,"coverage":{"tables":True,"columns":True,"foreign_keys":not any(i["code"]=="MYSQL_INLINE_REFERENCES" for i in issues),"unique":not any(i["code"]=="UNSUPPORTED_UNIQUE_INDEX" for i in issues)}}

def importer_report(r):
    """Adapt the original SQL importer report without modifying the importer."""
    if r.get("dialect") not in DIALECTS or not isinstance(r.get("tables"),dict):raise SpecError("expected SQL importer report")
    tables={}
    for t,tb in r["tables"].items():
        pk=tb["pk"];pk=[pk] if isinstance(pk,str) else pk
        cols={k:{"type":v["type"],"nullable":v["nullable"],"unique":v["unique"] or pk==[k],"original_type":v["original_type"],"origins":[{"line":v["line"]}]} for k,v in tb["fields"].items()}
        tables[t]={"columns":cols,"primary_key":pk,"unique_groups":None,"origins":[]}
    fks=[]
    for link in r["links"]:
        a=[x.rsplit(".",1) for x in link["from"].split(",")];b=[x.rsplit(".",1) for x in link["to"].split(",")]
        fks.append({"from_table":a[0][0],"from_columns":[x[1] for x in a],"to_table":b[0][0],"to_columns":[x[1] for x in b]})
    return {"format":"archspec.schema-evidence/v1","producer":"sql_ddl_import","dialect":r["dialect"],"status":"PARTIAL","tables":tables,"foreign_keys":fks,
        "issues":[{"code":"IMPORTER_REPORT_LIMITATION","detail":"Composite UNIQUE constraints and physical size/default evidence unavailable in report; reviewed projections are conditional."}],"source_status":r.get("status"),"coverage":{"tables":r.get("status")!="REVIEWED_PROJECTION","columns":r.get("status")!="REVIEWED_PROJECTION","foreign_keys":r.get("status")!="REVIEWED_PROJECTION","unique":False}}

def erd_source(path):
    entities,relations=parse_erd(Path(path).read_text(encoding="utf-8"),structural=True)
    tables={}
    for name,e in entities.items():
        cols={};pk=[]
        for k,f in e["fields"].items():
            typ=f["type"];base=typ.rstrip("?").split("(")[0].lower()
            cols[k]={"type":TYPEMAP.get(base),"nullable":False if "PK" in f["flags"] else True if typ.endswith("?") else None,"unique":True if "UK" in f["flags"] else None,"foreign_key":True if "FK" in f["flags"] else None,"origins":[{"file":str(path),"line":f["line"]}]}
            if "PK" in f["flags"]:pk.append(k)
        tables[name]={"columns":cols if cols else None,"primary_key":pk if pk else None,"unique_groups":None,"origins":[{"file":str(path),"line":e["line"]}]}
    return {"format":"archspec.schema-evidence/v1","producer":"mermaid_erd","status":"PARTIAL","tables":tables,"foreign_keys":None,"relationships":relations,
        "issues":[{"code":"ERD_LOGICAL_ONLY","detail":"ERD does not establish physical FK columns, full nullability or composite constraints; relationship cardinalities are retained."}]}
