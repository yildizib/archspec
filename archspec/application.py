"""Application orchestration shared by entry points; independent of CLI parsing."""
import json
import tomllib

from .core import SpecError, verify
from .plugins import render


def read_config(path):
    return tomllib.loads(path.read_text(encoding="utf-8")) if path else {}


def generate_artifacts(model, plugins, config_path, out):
    config = read_config(config_path)
    # Generate in memory before writing. Each plugin gets a separate folder.
    outputs = {}
    for name in sorted(set(plugins)):
        if not name.replace("-", "").replace("_", "").isalnum():
            raise SpecError("invalid plugin name")
        outputs[name] = render(name, model, config.get(name, {}))

    for name, files in outputs.items():
        root = out / name
        root.mkdir(parents=True, exist_ok=True)
        if not root.resolve().is_relative_to(out.resolve()):
            raise SpecError("plugin output folder escapes output root")
        for filename, content in files.items():
            path = root / filename
            if not path.resolve().is_relative_to(root.resolve()):
                raise SpecError("plugin output escapes plugin folder")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")


def verification_report(model, evidence_path, plugin, config_path, rules):
    if evidence_path:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    else:
        config = read_config(config_path)
        generated = render(plugin, model, config.get(plugin, {}))
        if "evidence.json" not in generated:
            raise SpecError("plugin does not produce evidence.json")
        evidence = json.loads(generated["evidence.json"])

    report = verify(model, evidence)
    if evidence.get("backend") in {"jdk-compiler", "lexical"}:
        fields = ("backend", "source_roots", "discovered_files", "selected_files",
                  "scanned_files", "excluded_files", "excluded_file_paths", "modules",
                  "excluded_modules", "compiler_errors")
        report["source_coverage"] = {key: evidence[key] for key in fields if key in evidence}
    if rules:
        if not set(rules) <= report["results"].keys():
            raise SpecError("unknown verification rule")
        report["results"] = {
            k: v for k, v in report["results"].items() if k in rules
        }
        report["selected_rules"] = sorted(set(rules))
    return report
