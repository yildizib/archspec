"""Mermaid ERD syntax and structural parsing."""
import re
from ..core import SpecError

NAME=r"[A-Za-z][A-Za-z0-9_-]*"
REL=re.compile(rf'({NAME})\s+(\|\||\|[oO]|[oO]\||\}}[oO]|\}}\|)\s*(--|\.\.)\s*(\|\||[oO]\||\|[oO]|[oO]\{{|\|\{{)\s+({NAME})\s*:\s*(.+)')
ENTITY=re.compile(rf'({NAME})(?:\[(?:"([^"]*)"|([^\]]+))\])?\s*\{{')
ATTR=re.compile(rf'([A-Za-z][A-Za-z0-9_\-]*(?:\([0-9, ]+\))?\??)\s+(\*?{NAME})(?:\s+(.*))?')
TYPEMAP={"uuid":"UUID","string":"STRING","text":"STRING","varchar":"STRING","char":"STRING",
         "int":"INT","integer":"INT","bigint":"INT","smallint":"INT","long":"INT",
         "decimal":"DECIMAL","numeric":"DECIMAL","bool":"BOOL","boolean":"BOOL",
         "datetime":"DATETIME","timestamp":"DATETIME","str":"STRING","date":"DATETIME","double":"DECIMAL","float":"DECIMAL"}
def fail(line,msg): raise SpecError(f"Mermaid ERD line {line}: {msg}")

def parse_erd(source, *, structural=False):
    """Line-oriented subset, no implicit entity or fields."""
    entities={}; relations=[]; active=None; header=False; fenced=False; closed=False; front=False
    for n,raw in enumerate(source.lstrip("\ufeff").splitlines(),1):
        line=raw.strip()
        if not header and line=="---": front=not front; continue
        if front: continue
        if not line or line.startswith("%%"): continue
        if not header and line.lower() in {"```mermaid","```mermaid-example"}:
            if fenced: fail(n,"duplicate fence")
            fenced=True; continue
        if closed: fail(n,"content after closing fence")
        if fenced and line=="```":
            if active or not header: fail(n,"premature closing fence")
            closed=True; continue
        if not header:
            if line!="erDiagram": fail(n,"expected erDiagram")
            header=True; continue
        if active:
            if line=="}":
                active=None; continue
            match=ATTR.fullmatch(line)
            if not match: fail(n,"unsupported attribute declaration")
            typ,name,rest=match.groups(); pk=name.startswith("*"); name=name.lstrip("*")
            flags=set(); comment=None
            if rest:
                q=re.fullmatch(r'(.*?)\s*"([^"]*)"',rest)
                if q: rest,comment=q.groups()
                rest=rest.strip()
                if rest:
                    vals=[x.strip() for x in rest.split(",")]
                    if len(vals)!=len(set(vals)) or not set(vals)<={"PK","FK","UK"}:
                        fail(n,"expected PK, FK, UK or trailing quoted comment")
                    flags.update(vals)
            if pk: flags.add("PK")
            fields=entities[active]["fields"]
            if name in fields: fail(n,f"duplicate field {active}.{name}")
            fields[name]={"type":typ,"flags":sorted(flags),"comment":comment,"line":n}
            continue
        if re.match(r"^(?:classDef|class|style)\s+",line):continue
        if line.startswith("direction "):
            if line not in {"direction TB","direction TD","direction BT","direction LR","direction RL"}: fail(n,"invalid direction")
            continue
        m=ENTITY.fullmatch(line)
        if m:
            name,alias1,alias2=m.groups()
            if name in entities:
                if (alias1 or alias2) and entities[name]["alias"]!=(alias1 or alias2):fail(n,f"conflicting alias {name}")
            else:entities[name]={"alias":alias1 or alias2,"fields":{},"line":n}
            active=name; continue
        # Standard textual cardinality aliases, normalized before parsing.
        alias={"only one":"||","exactly one":"||","zero or one":"|o","one or zero":"|o","zero or more":"}o","one or more":"}|","one or many":"}|"}
        words=re.fullmatch(rf"({NAME})\s+(only one|exactly one|zero or one|one or zero|zero or more|one or more|one or many)\s+(to|optionally to)\s+(only one|exactly one|zero or one|one or zero|zero or more|one or more|one or many)\s+({NAME})\s*:\s*(.*)",line,re.I)
        if words:
            a,l,style,r,b,label=words.groups(); right={"||":"||","|o":"o|","}o":"o{","}|":"|{"}[alias[r.lower()]]
            line=f"{a} {alias[l.lower()]}{'--' if style.lower()=='to' else '..'}{right} {b} : {label}"
        m=REL.fullmatch(line)
        if m:
            a,ca,style,cb,b,label=m.groups();ca,cb=ca.lower(),cb.lower()
            if label.startswith('"') or label.endswith('"'):
                if len(label)<2 or not label.startswith('"') or not label.endswith('"') or '"' in label[1:-1]: fail(n,"invalid relationship label")
                label=label[1:-1]
            relations.append({"left":a,"left_card":ca,"style":style,"right_card":cb,"right":b,"label":label,"line":n}); continue
        fail(n,"unsupported ERD syntax (entity block or symbolic relationship expected)")
    if not header or active or front or fenced and not closed: raise SpecError("Mermaid ERD incomplete")
    if structural:
        for r in relations:
            for k in ("left","right"):
                entities.setdefault(r[k],{"alias":None,"fields":{},"line":r["line"]})
        if not entities:raise SpecError("Mermaid ERD contains no entities")
        return entities,relations
    if not entities: raise SpecError("Mermaid ERD has no attribute-bearing entities")
    for r in relations:
        for k in ("left","right"):
            if r[k] not in entities: fail(r["line"],f"entity {r[k]} needs an attribute block")
    return entities,relations

