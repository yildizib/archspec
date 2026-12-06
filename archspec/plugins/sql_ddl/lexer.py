"""SQL tokenization and statement boundaries."""
import re
from ...core import SpecError

LEX=re.compile(r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`(?:``|[^`])*`|\[(?:\]\]|[^\]])*\]|[A-Za-z_][A-Za-z0-9_$#]*|[0-9]+(?:\.[0-9]+)?|\s+|.",re.S)
def lex(source,dialect):
    out=[];line=1
    for m in (re.compile(r"#[^\n]*|"+LEX.pattern,re.S) if dialect=="mysql" else LEX).finditer(source):
        s=m.group(); n=line; line+=s.count("\n")
        if s.isspace() or s.startswith(("--","/*")) and len(s)>1 or dialect=="mysql" and s.startswith("#"): continue
        if s in {"'",'"',"`","["} or s=="/" and source[m.start():m.start()+2]=="/*":
            raise SpecError(f"SQL line {n}: unterminated literal/comment/identifier")
        if s.startswith("'"): kind="literal"
        elif s.startswith(('"',"`","[")):
            if s.startswith("`") and dialect!="mysql" or s.startswith("[") and dialect!="mssql":
                raise SpecError(f"SQL line {n}: identifier quoting not supported in {dialect}")
            kind="quoted"
        else: kind="word"
        out.append((kind,s,n))
    return out

def word(t):return t[1].upper() if t[0]=="word" else ""
def text(ts):return " ".join(t[1] for t in ts)
def error(ts,msg):raise SpecError(f"SQL line {ts[0][2] if ts else '?'}: {msg}")
def is_word(ts,*words):return len(ts)>=len(words) and all(word(t)==w for t,w in zip(ts,words))
def split_top(ts,separator):
    groups=[];start=depth=0
    for i,t in enumerate(ts):
        w=word(t)
        if w=="(":depth+=1
        elif w==")":depth-=1
        if depth<0:error(ts,"unbalanced parentheses")
        if w==separator and depth==0:
            groups.append(ts[start:i]);start=i+1
    if depth:error(ts,"unbalanced parentheses")
    groups.append(ts[start:]);return groups

def statements(ts,dialect):
    result=[];current=[];depth=0
    for i,t in enumerate(ts):
        w=word(t)
        alone=(i==0 or ts[i-1][2]!=t[2]) and (i==len(ts)-1 or ts[i+1][2]!=t[2])
        if depth==0 and (w==";" or alone and (dialect=="mssql" and w=="GO" or dialect=="oracle" and w=="/")):
            if current:result.append(current);current=[]
            continue
        if w=="(":depth+=1
        elif w==")":depth-=1
        if depth<0:error(current+[t],"unbalanced parentheses")
        current.append(t)
    if depth:error(current,"unbalanced parentheses")
    if current:result.append(current)
    return result

