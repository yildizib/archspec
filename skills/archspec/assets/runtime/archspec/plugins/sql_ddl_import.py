"""Conservative, non-executing SQL DDL importer for four dialects."""
import re,tempfile
from pathlib import Path
from ..core import ID,TYPES,SpecError,compile_file,canonical

from .import_support import mapping, read_sources
from .sql_ddl.dialects import COMMON, DIALECTS, VENDOR
from .sql_ddl.lexer import LEX, error, is_word, lex, split_top, statements, text, word
from .sql_ddl.parser import Cursor
from .sql_ddl.renderer import render_schema
from .sql_ddl.schema import resolve_constraints
from .sql_ddl.migration import load_sources

def convert(source,model,c):
    dialect=c.get("dialect")
    if dialect not in DIALECTS:raise SpecError("dialect must be postgresql, mysql, mssql or oracle")
    if "default_nullable" in c and (dialect!="mssql" or type(c["default_nullable"])!=bool):raise SpecError("default_nullable is boolean and only applies to mssql")
    tables={};pending=[];warnings=[]; named={}
    script_mode=c.get("script_mode","strict")
    migration=script_mode=="migration"
    def remember(table,name,record,ts):
        if name is not None:
            key=(table,name)
            if key in named:error(ts,"duplicate named constraint")
            named[key]=record

    def warn(ts,msg):warnings.append({"line":ts[0][2] if ts else None,"message":msg,"sql":text(ts)})
    def key_columns(cur):
        group=cur.group();parts=split_top(group,",");cols=[]
        for part in parts:
            x=Cursor(part,dialect);name=x.ident()
            if x.take("ASC") or x.take("DESC"):warn(part,"index ordering omitted")
            x.done();cols.append(name)
        if len(set(cols))!=len(cols):error(group,"duplicate key columns")
        return tuple(cols)
    def physical_index(part,table):
        cur=Cursor(part,dialect)
        if not(cur.take("INDEX") or cur.take("KEY")):error(part,"expected index")
        if not is_word(cur.rest(),"(") and not is_word(cur.rest(),"USING"):cur.ident()
        if cur.take("USING"):cur.ident()
        group=cur.group()
        if not group:error(part,"empty index")
        if cur.take("USING"):cur.ident()
        cur.done()
        warn(part,"nonunique physical index omitted; original SQL retained")
    def ref(cur):
        target=cur.qname();col=None
        if is_word(cur.rest(),"("):col=key_columns(cur)
        # common FK actions retained but not represented.
        while cur.take("ON"):
            if not(cur.take("DELETE") or cur.take("UPDATE")):error(cur.rest(),"expected DELETE/UPDATE")
            if not(cur.take("CASCADE") or cur.take("RESTRICT") or cur.take("NO","ACTION") or cur.take("SET","NULL") or cur.take("SET","DEFAULT")):error(cur.rest(),"unsupported FK action")
            warn(cur.ts,"referential action retained in report only")
        return target,col
    def constraint(ts,table):
        cur=Cursor(ts,dialect);name=None
        if cur.take("CONSTRAINT"):
            name=cur.ident();warn(ts,"constraint name retained in report only")
        if cur.take("PRIMARY","KEY"):
            kind="PK"
        elif cur.take("UNIQUE"):
            cur.take("KEY") or cur.take("INDEX")
            if not is_word(cur.rest(),"(") and not is_word(cur.rest(),"CLUSTERED") and not is_word(cur.rest(),"NONCLUSTERED"):
                cur.ident() # optional MySQL key name
            kind="UNIQUE"
        elif cur.take("FOREIGN","KEY"):
            if not is_word(cur.rest(),"("):cur.ident()
            col=key_columns(cur);cur.need("REFERENCES");target,targetcol=ref(cur);cur.done()
            record=(table,col,"FK",(target,targetcol),ts);pending.append(record);remember(table,name,record,ts);return
        elif cur.take("CHECK"):
            cur.group();cur.done();warn(ts,"CHECK expression omitted from logical model");remember(table,name,("CHECK",),ts);return
        else:error(ts,"unsupported table constraint")
        if cur.take("CLUSTERED") or cur.take("NONCLUSTERED"):warn(ts,"physical index clustering omitted")
        col=key_columns(cur);cur.done()
        record=(table,col,kind,None,ts);pending.append(record);remember(table,name,record,ts)
    # Atomic column constraints and type extraction.
    starts={"PRIMARY","UNIQUE","NOT","NULL","REFERENCES","CONSTRAINT","DEFAULT","CHECK","IDENTITY","AUTO_INCREMENT","GENERATED","COMMENT","COLLATE","UNSIGNED","ZEROFILL","FOREIGN","DISABLE","ENABLE","DEFERRABLE","INITIALLY","ON"}
    def column(ts,table):
        cur=Cursor(ts,dialect);col=cur.ident();start=cur.i;depth=0
        while cur.rest():
            w=word(cur.ts[cur.i])
            if depth==0 and w in starts:break
            if w=="(":depth+=1
            elif w==")":depth-=1
            cur.i+=1
        typ=cur.ts[start:cur.i]
        if not typ:error(ts,"missing data type")
        # Remove size/precision parentheses to obtain logical type key.
        base=[];depth=0
        for t in typ:
            w=word(t)
            if w=="(":depth+=1
            elif w==")":depth-=1
            elif not depth:base.append(t[1].lower())
        typekey=" ".join(base);original=text(typ)
        overrides=mapping(c,"types")
        logical=overrides.get(original,overrides.get(typekey,VENDOR[dialect].get(typekey,COMMON.get(typekey))))
        if dialect=="mssql" and typekey=="timestamp" and original not in overrides and typekey not in overrides:logical=None
        if logical not in TYPES:error(typ,f"unsupported {dialect} type {original}; configure explicit types mapping")
        if original.upper()!=logical:warn(typ,f"logical type {logical}; physical type/size/precision not preserved")
        if col in tables[table]["fields"]:error(ts,"duplicate column")
        field={"type":logical,"original_type":original,"nullable":None,"pk":False,"unique":False,"line":ts[0][2]}
        tables[table]["fields"][col]=field
        def null(v):
            if field["nullable"] is not None and field["nullable"]!=v:error(ts,"conflicting nullability")
            field["nullable"]=v
        cname=None
        while cur.rest():
            if cur.take("CONSTRAINT"):
                cname=cur.ident();warn(ts,"constraint name retained in report only");continue

            if cur.take("PRIMARY","KEY"):
                if field["pk"]:error(ts,"duplicate primary key")
                field["pk"]=True
                remember(table,cname,("inline",col,"pk"),ts);cname=None
                if cur.take("CLUSTERED") or cur.take("NONCLUSTERED"):warn(ts,"physical index clustering omitted")
            elif cur.take("UNIQUE"):
                if migration and field["unique"]:error(ts,"duplicate inline UNIQUE declaration")
                field["unique"]=True
                remember(table,cname,("inline",col,"unique"),ts);cname=None
                if cur.take("CLUSTERED") or cur.take("NONCLUSTERED"):warn(ts,"physical index clustering omitted")
            elif cur.take("NOT","NULL"):null(False)
            elif cur.take("NULL"):null(True)
            elif cur.take("REFERENCES"):
                if dialect=="mysql":error(ts,"MySQL inline REFERENCES may not enforce FK; use table-level FOREIGN KEY")
                target,targetcol=ref(cur);record=(table,(col,),"FK",(target,targetcol),ts);pending.append(record);remember(table,cname,record,ts);cname=None
            elif cur.take("DEFAULT"):
                start=cur.i
                # NULL literal is part of DEFAULT, not the column nullability.
                if cur.take("NULL"):pass
                else:
                    depth=0
                    while cur.rest():
                        w=word(cur.ts[cur.i])
                        if depth==0 and w in starts:break
                        if w=="(":depth+=1
                        elif w==")":depth-=1
                        cur.i+=1
                if cur.i==start:error(ts,"missing DEFAULT expression")
                warn(cur.ts[start:cur.i],"DEFAULT expression omitted")
            elif cur.take("CHECK"):
                group=cur.group();warn(group,"CHECK expression omitted");remember(table,cname,("CHECK",),ts);cname=None
            elif cur.take("IDENTITY"):
                if dialect!="mssql":error(ts,"IDENTITY shorthand only supported for mssql")
                if is_word(cur.rest(),"("):cur.group()
                warn(ts,"IDENTITY generation omitted")
                null(False)
            elif cur.take("AUTO_INCREMENT"):
                if dialect!="mysql":error(ts,"AUTO_INCREMENT only supported for mysql")
                warn(ts,"AUTO_INCREMENT generation omitted");null(False)
            elif cur.take("GENERATED"):
                if not(cur.take("ALWAYS") or cur.take("BY","DEFAULT")):error(ts,"unsupported generated clause")
                if dialect=="oracle":cur.take("ON","NULL")
                cur.need("AS","IDENTITY")
                if is_word(cur.rest(),"("):cur.group()
                null(False);warn(ts,"identity generation omitted")
            elif cur.take("UNSIGNED") or cur.take("ZEROFILL"):
                if dialect!="mysql":error(ts,"unexpected MySQL column modifier")
                warn(ts,"unsigned/zerofill physical modifier omitted")
            elif cur.take("COMMENT"):
                if not cur.rest() or cur.rest()[0][0]!="literal":error(ts,"expected quoted COMMENT")
                cur.i+=1;warn(ts,"column COMMENT kept in report only")
            elif cur.take("COLLATE"):
                cur.qname();warn(ts,"COLLATE omitted")
            else:error(cur.rest(),"unsupported column constraint")
            # Names on unsupported physical-only constraints are not guessed.
            if cname is not None:
                remember(table,cname,("physical",),ts);cname=None
    def alter_migration(part,table):
        cur=Cursor(part,dialect);fields=tables[table]["fields"]
        if cur.take("ADD"):
            cur.take("COLUMN")
            group=cur.group() if dialect=="oracle" and is_word(cur.rest(),"(") else None
            items=split_top(group,",") if group is not None else [cur.rest()]
            if group is not None:cur.done()
            for item in items:
                if not item:error(part,"empty ADD clause")
                if word(item[0]) in {"CONSTRAINT","PRIMARY","UNIQUE","FOREIGN","CHECK"}:constraint(item,table)
                else:column(item,table)
        elif cur.take("ALTER"):
            cur.take("COLUMN");col=cur.ident()
            if col not in fields:error(part,"ALTER COLUMN target not declared")
            field=fields[col]
            if cur.take("SET","NOT","NULL"):field["nullable"]=False;cur.done()
            elif cur.take("DROP","NOT","NULL"):field["nullable"]=True;cur.done()
            elif cur.take("SET","DEFAULT"):
                if not cur.rest():error(part,"missing DEFAULT value")
                warn(part,"DEFAULT expression omitted")
            elif cur.take("DROP","DEFAULT"):cur.done();warn(part,"DEFAULT removal omitted")
            elif cur.take("TYPE") or cur.take("SET","DATA","TYPE"):
                typ=cur.rest();depth=0;using=None
                for i,t in enumerate(typ):
                    w=word(t)
                    if w=="(":depth+=1
                    elif w==")":depth-=1
                    elif depth==0 and w=="USING":using=i;break
                if using is not None:
                    if not typ[using+1:]:error(part,"missing USING expression")
                    warn(typ[using:],"USING conversion expression not executed or validated");typ=typ[:using]
                if not typ or any(word(t) in starts for t in typ):error(part,"invalid ALTER COLUMN TYPE")
                # Reuse the type parser without modifying original key/nullability.
                del fields[col]
                column([("quoted",'"'+col.replace('"','""')+'"',part[0][2])]+typ,table)
                new=fields[col];field.update(type=new["type"],original_type=new["original_type"]);fields[col]=field
            else:error(part,"unsupported ALTER COLUMN migration")
        elif cur.take("DROP","CONSTRAINT"):
            name=cur.ident();cur.done()
            record=named.pop((table,name),None)
            if record is None:error(part,"unknown constraint name; implicit database-generated names are not inferred")
            if record[0]=="inline":
                fields[record[1]][record[2]]=False
            elif record[0] in {"CHECK","physical"}:warn(part,"physical constraint removal retained in report only")
            else:pending.remove(record)
        elif cur.take("DROP","COLUMN"):
            col=cur.ident();cur.done()
            if col not in fields:error(part,"DROP COLUMN target not declared")
            for t,cols,kind,value,ts in pending:
                if t==table and col in cols or kind=="FK" and value[0] in {table,table.rsplit(".",1)[-1]} and (value[1] is None or col in value[1]):
                    error(part,"DROP COLUMN has modeled constraints; drop constraints explicitly first")
            if fields[col]["pk"] or fields[col]["unique"]:error(part,"DROP COLUMN has modeled key; drop constraint explicitly first")
            if any(k[0]==table and v[0]=="inline" and v[1]==col for k,v in named.items()):error(part,"DROP COLUMN has named constraint")
            del fields[col]
        else:error(part,"unsupported ALTER TABLE migration clause")
    if script_mode not in {"strict","ddl_only","migration"}:raise SpecError("script_mode must be strict, ddl_only or migration")
    original_source=source
    source=source.lstrip("\ufeff")
    if source!=original_source: warn([],"UTF-8 BOM removed")
    if script_mode=="ddl_only":
        cleaned=[]
        for n,line in enumerate(source.splitlines(),1):
            # Recognised client directives only. Preserve line numbering.
            if re.match(r"(?i)^\s*(?:rem(?:\s|$)|prompt(?:\s|$)|set\s+(?:echo|feedback|numwidth|linesize|trimspool|tab|pagesize|define|verify)\b|\\(?:c|connect)\s)",line) and dialect in {"oracle","postgresql"}:
                warnings.append({"line":n,"message":"client directive excluded by ddl_only","sql":line});cleaned.append("")
            else:cleaned.append(line)
        source="\n".join(cleaned)
    if migration and dialect=="postgresql":
        # dollar quoted routines/DO blocks can contain DDL and dynamic SQL.
        if re.search(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$",source):
            raise SpecError("procedural/dollar-quoted SQL requires reviewed schema projection; migration state not inferred")
    for ts in statements(lex(source,dialect),dialect):
        cur=Cursor(ts,dialect)
        if migration and any(is_word(ts,*x) for x in (("INSERT","INTO"),("UPDATE",),("DELETE","FROM"),("COMMENT","ON"))):
            warn(ts,"data/comment statement not executed; logical schema projection only");continue
        if script_mode=="ddl_only" and any(is_word(ts,*x) for x in (("DROP","DATABASE"),("CREATE","DATABASE"),("DROP","TABLE"),("USE",),("SELECT",),("INSERT","INTO"),("CREATE","VIEW"),("CREATE","OR","REPLACE","VIEW"),("COMMENT","ON"),("SET",),("CREATE","SEQUENCE"),("DROP","SEQUENCE"),("EXECUTE","SP_ADDEXTENDEDPROPERTY"),("EXEC","SP_ADDEXTENDEDPROPERTY"),("FLUSH",),("SOURCE",))):
            # No statement is executed. Exclusion is explicit and reported.
            warn(ts,"non-table statement excluded by ddl_only");continue
        if cur.take("CREATE","TABLE"):
            cur.take("IF","NOT","EXISTS")
            table=cur.qname()
            if table in tables:error(ts,"duplicate table")
            body=cur.group();tail=cur.rest()
            if tail:
                if dialect=="mysql":
                    while cur.rest():
                        cur.take("DEFAULT")
                        if not(cur.take("ENGINE") or cur.take("CHARSET") or cur.take("CHARACTER","SET") or cur.take("COLLATE") or cur.take("AUTO_INCREMENT") or cur.take("ROW_FORMAT")):error(cur.rest(),"unsupported MySQL table option")
                        cur.take("=")
                        if not cur.rest():error(ts,"missing table option value")
                        cur.i+=1
                elif dialect in {"postgresql","oracle"} and cur.take("TABLESPACE"):cur.qname();cur.done()
                elif dialect=="oracle" and cur.take("ORGANIZATION","INDEX"):cur.done()
                elif dialect=="mssql" and cur.take("ON"):cur.ident();cur.done()
                else:error(tail,"unsupported physical table option")
                warn(tail,"physical table options omitted")
            tables[table]={"fields":{},"line":ts[0][2]}
            for part in split_top(body,","):
                if not part:error(ts,"empty table item")
                if word(part[0]) in {"CONSTRAINT","PRIMARY","UNIQUE","FOREIGN","CHECK"}:constraint(part,table)
                elif dialect=="mysql" and word(part[0]) in {"INDEX","KEY"}:physical_index(part,table)
                else:column(part,table)
        elif cur.take("ALTER","TABLE"):
            table=cur.qname()
            if table not in tables:error(ts,"ALTER TABLE source must already be declared")
            if dialect=="mssql" and cur.take("WITH"):cur.need("CHECK")
            if migration:
                for part in split_top(cur.rest(),","):alter_migration(part,table)
                continue
            cur.need("ADD")
            if dialect=="oracle" and is_word(cur.rest(),"("):
                group=cur.group();cur.done()
                for part in split_top(group,","): constraint(part,table)
            else: constraint(cur.rest(),table)
        elif cur.take("CREATE"):
            unique=cur.take("UNIQUE")
            if dialect=="mssql" and (cur.take("CLUSTERED") or cur.take("NONCLUSTERED")):warn(ts,"physical index clustering omitted")
            if not cur.take("INDEX"):error(ts,"only CREATE TABLE, CREATE INDEX and ALTER TABLE ADD constraints are supported")
            cur.take("IF","NOT","EXISTS");indexname=cur.qname();cur.need("ON");table=cur.qname()
            if table not in tables:error(ts,"index target must already be declared")
            if cur.take("USING"):cur.ident()
            if unique:
                try:
                    col=key_columns(cur)
                    if migration and cur.take("WHERE"):
                        if not cur.rest():error(ts,"missing partial index predicate")
                        warn(ts,"partial UNIQUE INDEX does not imply unconditional logical UNIQUE; predicate retained in report only");continue
                    cur.done()
                except SpecError as e:raise SpecError(f"SQL line {ts[0][2]}: unsupported UNIQUE INDEX (expression or partial); cannot drop logical uniqueness") from e
                record=(table,col,"UNIQUE",None,ts);pending.append(record)
                warn(ts,"unconditional UNIQUE INDEX mapped to UNIQUE; physical index properties omitted")
            else:
                group=cur.group()
                if not group:error(ts,"empty index")
                if migration and cur.take("WHERE"):
                    if not cur.rest():error(ts,"missing partial index predicate")
                else:cur.done()
                warn(ts,"nonunique physical index omitted; original SQL retained")
        else:error(ts,"only CREATE TABLE, CREATE INDEX and ALTER TABLE ADD constraints are supported")
    if not tables:raise SpecError("no tables found")
    composite_unique, links = resolve_constraints(tables, pending, dialect, c)
    return render_schema(tables, composite_unique, links, model, c, warnings, dialect, original_source, script_mode)

def generate(model,c):
    import json
    source, manifest, reviewed = load_sources(c)
    out=convert(source,model,c)
    report=json.loads(out["import-report.json"]);report["source_files"]=manifest
    if reviewed:
        report["status"]="REVIEWED_PROJECTION"
        report["warnings"].append({"line":None,"message":"Human-supplied static projections replaced original migrations; final schema is conditional, not verified against original procedural logic."})
    out["import-report.json"]=canonical(report);return out
