"""Java plugin-local helpers; deliberately outside the core."""
import re
from ...core import SpecError
PKG=re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z")

class PackageMatcher:
    def __init__(self,model,config):
        bindings=config.get("packages",{})
        if not isinstance(bindings,dict) or not bindings:raise SpecError("Java package bindings required")
        for k,v in bindings.items():
            if k not in model["components"] or not isinstance(v,str) or not PKG.fullmatch(v):raise SpecError(f"invalid Java package binding: {k}")
        mode=config.get("package_matching","strict")
        if mode not in {"strict","longest_prefix","exact"}:raise SpecError("package_matching must be strict, longest_prefix or exact")
        exact=config.get("exact_packages",[])
        if not isinstance(exact,list) or any(not isinstance(k,str) or k not in bindings for k in exact):raise SpecError("exact_packages must contain mapped component IDs")
        if len(set(bindings.values()))!=len(bindings):raise SpecError("duplicate Java package binding")
        if mode=="strict" and any(a!=b and a.startswith(b+".") for a in bindings.values() for b in bindings.values()):
            raise SpecError("overlapping Java package bindings; select longest_prefix or exact explicitly")
        self.bindings=bindings;self.mode=mode
        self.exact=set(bindings) if mode=="exact" else set(exact)
        self.ordered=sorted(bindings.items(),key=lambda item:(-len(item[1]),item[0]))
    def package(self,pkg):
        return next((k for k,p in self.ordered if pkg==p or k not in self.exact and pkg.startswith(p+".")),None)
    def reference(self,q,known_types,wildcard=False):
        # Recognize actual source type roots for exact-package bindings; avoid
        # treating the suffix of a longer, unbound package as an exact match.
        parts=q.split(".")
        for length in range(len(parts),0,-1):
            prefix=".".join(parts[:length])
            if prefix in known_types:return self.package(known_types[prefix])
        if wildcard:return self.package(q)
        return next((k for k,p in self.ordered if k not in self.exact and q.startswith(p+".")),None)
    def possibly_exact(self,q):
        return any(k in self.exact and q.startswith(p+".") for k,p in self.ordered)
