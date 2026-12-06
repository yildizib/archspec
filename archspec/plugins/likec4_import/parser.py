"""LikeC4 tokenization and model/extension parsing."""
import re
from ...core import ID, SpecError

# Tokenize quoted multiline/triple-quoted text before processing logical statements.
TOK=re.compile('(?P<comment>//[^\\n]*|/\\*[\\s\\S]*?\\*/)|(?P<text>\'\'\'[\\s\\S]*?\'\'\'|"{3}[\\s\\S]*?"{3}|"(?:\\\\.|[^"\\\\])*"|\'(?:\\\\.|[^\'\\\\])*\')|(?P<newline>\\n)|(?P<word><->|->|-\\[[^\\]\\n]+\\]->|[{}=]|[^\\s{}=]+)|[ \\t\\r]+',re.S)
PATH=re.compile(r"[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z][A-Za-z0-9_-]*)*\Z")
def statements(source):
    row=[];line=1;start=1
    for mo in TOK.finditer(source.lstrip("\ufeff")):
        x=mo.group();kind=mo.lastgroup
        if kind=="newline":
            if row:yield start,row;row=[]
        elif kind=="text":
            if not row:start=line
            if x.startswith(("'''",'"""')):val=x[3:-3]
            else:val=re.sub(r"\\(['\"\\])",r"\1",x[1:-1])
            row.append(("text",val))
        elif kind=="word":
            if x.startswith(("'",'"')):raise SpecError(f"LikeC4 line {line}: invalid quoted string")
            if not row:start=line
            row.append(("word",x))
        line+=x.count("\n")
    if row:yield start,row

def parse(source):
    els={}; relations=[]; stack=[]; skipped=[]; ignore=0; model_seen=False
    # Defer top-level extensions until their targets exist.
    rows=list(statements(source)); deferred=[]; base=[]; depth=0; section=None; i=0
    while i<len(rows):
        no,t=rows[i]; w=[x[1] for x in t]
        delta=sum(x==("word","{") for x in t)-sum(x==("word","}") for x in t)
        if depth==0:section=w[0]
        if section=="model" and depth==1 and w[0]=="extend":
            if len(w)!=3 or w[-1]!="{" or not PATH.fullmatch(w[1]):
                raise SpecError(f"LikeC4 line {no}: unsupported extend syntax")
            block=[]; balance=1; i+=1
            while i<len(rows) and balance:
                n,ts=rows[i]; balance+=sum(x==("word","{") for x in ts)-sum(x==("word","}") for x in ts)
                if balance: block.append((n,ts))
                elif ts!=[("word","}")]:raise SpecError(f"LikeC4 line {n}: extend must close on its own line")
                i+=1
            if balance:raise SpecError(f"LikeC4 line {no}: unclosed extend")
            deferred.append((no,w[1],block));continue
        base.append((no,t));depth+=delta;i+=1
    from collections import deque
    queue=deque(base)
    while queue or deferred:
        if not queue:
            if stack or ignore:raise SpecError("incomplete LikeC4 model before extend")
            ready=None
            for j,(n,target,block) in enumerate(deferred):
                matches=[target] if target in els else []
                if matches:ready=(j,n,matches[0],block);break
            if ready is None:raise SpecError("unresolved LikeC4 extend target(s): "+", ".join(x[1] for x in deferred))
            j,n,target,block=ready;deferred.pop(j)
            stack=[None,target]
            queue.extend(block+[(n,[("word","}")]),(n,[("word","}")])])
        no,t=queue.popleft()
        w=[x[1] for x in t]
        def bad(x): raise SpecError(f"LikeC4 line {no}: {x}")
        delta=sum(x==("word","{") for x in t)-sum(x==("word","}") for x in t)
        if ignore:
            ignore+=delta
            if ignore<0:bad("unbalanced ignored block")
            continue
        if not stack:
            if len(w)>=2 and w[0] in {"specification","views","deployment"} and (w[1]=="{" or w[0]=="views" and len(t)==3 and t[1][0]=="text" and w[2]=="{"):
                ignore=delta
                if ignore<0:bad("unbalanced block")
                skipped.append({"section":w[0],"line":no});continue
            if w==["model","{"]:model_seen=True;stack.append(None);continue
            bad("expected model/specification/views/deployment block")
        if w==["}"]:stack.pop();continue
        parent=stack[-1]
        props={"description","title","technology","style","metadata","link","icon","tag","tags","navigateTo","notation","summary"}
        if parent and (w[0] in props or w[0].startswith("#")):
            e=els[parent]
            if w[0] in {"description","title"} and len(t)==2 and t[1][0]=="text":
                if w[0]=="description":e["description"]="\n".join(filter(None,[e["description"],w[1]]))
                else:e["title"]=w[1]
            else:
                e.setdefault("metadata",[]).append({"line":no,"property":w[0],"tokens":w[1:]})
                skipped.append({"section":"element property "+w[0],"line":no})
                ignore=max(0,delta)
            continue
        if "<->" in w:bad("bidirectional relationship requires explicit two directed relationships")
        arrows=[i for i,x in enumerate(w) if t[i][0]=="word" and (x=="->" or re.fullmatch(r"-\[[^\]]+\]->",x) or x.startswith(".") and PATH.fullmatch(x[1:]))]
        if arrows:
            i=arrows[0];block=t[-1]==("word","{");bare=t[:-1] if block else t
            if i not in (0,1) or len(bare) not in (i+2,i+3) or len(bare)==i+3 and bare[-1][0]!="text":bad("unsupported relationship syntax")
            a=w[0] if i else "this"; b=w[i+1]; label=w[i+2] if len(bare)>i+2 else ""
            if not PATH.fullmatch(a) or not PATH.fullmatch(b):bad("invalid relationship endpoint")
            relations.append({"from":a,"to":b,"label":label,"context":parent,"line":no,"relationship_kind":w[i] if w[i]!="->" else None})
            if block:skipped.append({"section":"relationship properties","line":no});ignore=1
            continue
        block=t[-1]==("word","{");bare=t[:-1] if block else t;plain=[x[1] for x in bare]
        if len(plain)>=3 and plain[1]=="=":name,kind=plain[0],plain[2];tail=bare[3:]
        elif len(plain)>=2:kind,name=plain[:2];tail=bare[2:]
        else:bad("unsupported model statement")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*",name) or not ID.fullmatch(kind) or len(tail)>2 or any(x[0]!="text" for x in tail):bad("unsupported element syntax")
        if kind in props|{"include","exclude","extend"}:bad("unsupported element property")
        full=f"{parent}.{name}" if parent else name
        if full in els:bad(f"duplicate element {full}")
        els[full]={"kind":kind,"name":name,"parent":parent,"title":tail[0][1] if tail else None,"description":tail[1][1] if len(tail)==2 else None,"line":no}
        if block:stack.append(full)
    if stack or ignore or not model_seen or not els:raise SpecError("incomplete or empty LikeC4 model")
    return els,relations,skipped
