"""Plugin contract: generate(model, config) -> dict[relative filename, text].
Plugin code executes only when explicitly selected; no plugin is run by compilation.
"""
import copy
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path, PurePosixPath

from ..core import SpecError

# The secondary path contains only lazy legacy aliases; built-ins stay in their
# canonical directories, and importing the registry does not load plugins.
__path__.append(str(Path(__file__).with_name("_compat")))

BUILTINS = {
    "mermaid",
    "likec4",
    "archunit",
    "k6",
    "diff",
    "python_imports",
    "java_scanner",
    "html_report",
    "ai_context",
    "mermaid_erd_import",
    "likec4_import",
    "sql_ddl_import",
    "java_jpa_scanner",
    "schema_verify",
}


def load(name):
    if name in BUILTINS:
        return import_module(f"archspec.plugins.{name}").generate

    matches = [ep for ep in entry_points(group="archspec.plugins") if ep.name == name]
    if len(matches) != 1:
        raise SpecError(f"unknown or ambiguous plugin: {name}")
    return matches[0].load()


def _valid_output_path(path):
    return (
        isinstance(path, str)
        and bool(path)
        and "\\" not in path
        and ":" not in path
        and not PurePosixPath(path).is_absolute()
        and all(part not in ("", ".", "..") for part in path.split("/"))
    )


def render(name, model, config):
    output = load(name)(copy.deepcopy(model), copy.deepcopy(config))
    if not isinstance(output, dict):
        raise SpecError("plugin must return a dict of relative filenames to text")

    for path, content in output.items():
        if not _valid_output_path(path) or not isinstance(content, str):
            raise SpecError("invalid plugin output path or content")
    return output
