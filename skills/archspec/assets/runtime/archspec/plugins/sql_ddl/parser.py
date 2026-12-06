"""Token cursor for conservative SQL parsing."""
import re
from .lexer import error, is_word, text, word

class Cursor:
    def __init__(self,ts,dialect):self.ts=ts;self.i=0;self.dialect=dialect
    def rest(self):return self.ts[self.i:]
    def take(self,*words):
        if is_word(self.rest(),*words):self.i+=len(words);return True
        return False
    def need(self,*words):
        if not self.take(*words):error(self.rest() or self.ts,"expected "+" ".join(words))
    def ident(self):
        if not self.rest():error(self.ts,"expected identifier")
        kind,s,n=self.ts[self.i];self.i+=1
        if kind=="quoted":
            q=s[0]; s=s[1:-1]
            s=s.replace("]]","]") if q=="[" else s.replace(q+q,q)
        elif kind=="word" and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$#]*",s):
            if self.dialect=="postgresql":s=s.lower()
            elif self.dialect=="oracle":s=s.upper()
        else:error([(kind,s,n)],"expected identifier")
        if not s or "." in s or "\n" in s:error(self.ts,"empty/dotted quoted identifier unsupported")
        return s
    def qname(self):
        name=self.ident()
        while self.take("."):name+="."+self.ident()
        return name
    def group(self):
        self.need("(");start=self.i;depth=1
        while self.rest():
            w=word(self.ts[self.i])
            if w=="(":depth+=1
            elif w==")":depth-=1
            self.i+=1
            if not depth:return self.ts[start:self.i-1]
        error(self.ts,"unterminated parentheses")
    def done(self):
        if self.rest():error(self.rest(),"unsupported clause: "+text(self.rest())[:120])

