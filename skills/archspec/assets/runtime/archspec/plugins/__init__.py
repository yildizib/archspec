"""Plugin contract: generate(model, config) -> dict[relative filename, text].
Plugin code executes only when explicitly selected; no plugin is run by compilation.
"""
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import PurePosixPath
from ..core import SpecError

BUILTINS={"mermaid","likec4","archunit","k6","diff","python_imports","java_scanner","html_report","ai_context","mermaid_erd_import","likec4_import","sql_ddl_import","java_jpa_scanner","schema_verify"}
def load(name):
    if name in BUILTINS: return import_module(f"archspec.plugins.{name}").generate
    matches=[ep for ep in entry_points(group="archspec.plugins") if ep.name==name]
    if len(matches)!=1: raise SpecError(f"unknown or ambiguous plugin: {name}")
    return matches[0].load()

def render(name, model, config):
    import copy
    output=load(name)(copy.deepcopy(model),copy.deepcopy(config))
    if not isinstance(output,dict): raise SpecError("plugin must return a dict of relative filenames to text")
    for p,text in output.items():
        if not isinstance(p,str) or not p or "\\" in p or ":" in p or PurePosixPath(p).is_absolute() or any(x in ("",".","..") for x in p.split("/")) or not isinstance(text,str):
            raise SpecError("invalid plugin output path or content")
    return output
