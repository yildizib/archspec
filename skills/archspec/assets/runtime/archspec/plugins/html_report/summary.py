"""Human-readable annotations for existing verification decisions."""
import re
from xml.etree import ElementTree

from ...core import SpecError, triple


def junit_observations(path, rules):
    observations = {}
    if path is None:
        return observations
    try:
        root = ElementTree.parse(path).getroot()
    except (ElementTree.ParseError, OSError) as exc:
        raise SpecError(f"Cannot read ArchUnit JUnit XML: {exc}") from exc
    if root.tag not in {"testsuites", "testsuite"}:
        raise SpecError("Expected a JUnit testsuite or testsuites document")
    for case in root.iter("testcase"):
        if case.get("classname", "").split(".")[-1] != "ArchitectureConformanceTest":
            continue
        method = re.fullmatch(r"rule_\d+_(\w+)(?:\(\))?", case.get("name", ""))
        if not method or method[1] not in rules:
            continue
        outcome = next((child for child in case if child.tag in {"error", "failure", "skipped"}), None)
        status = "PASS" if outcome is None else {"error": "ERROR", "failure": "FAIL", "skipped": "NOT_RUN"}[outcome.tag]
        observations.setdefault(method[1], []).append({
            "status": status, "test": case.get("name"), "report": str(path),
            "message": "" if outcome is None else outcome.get("message", ""),
        })
    return observations


def scan_inventory(evidence):
    modules = evidence.get("modules", [])
    groups = modules or [evidence]
    omitted = list(evidence.get("excluded_modules", {}).values())
    excluded = [str(path) for group in [*groups, *omitted] for path in group.get("excluded_file_paths", [])]
    scanned = evidence.get("scanned_files")
    if all(isinstance(group.get("discovered_files"), int) for group in groups):
        total = sum(group["discovered_files"] for group in groups) + sum(len(g["excluded_file_paths"]) for g in omitted)
    else:
        total = None
    scope = f"{scanned} of {total} source files" if isinstance(scanned, int) and total is not None else evidence.get("scope", "supplied evidence")
    return scope, excluded


def explain(model, key, finding, evidence, origins, inventory):
    rule = model["rules"].get(key, {})
    kind = rule.get("kind")
    status = finding["status"]
    mode = rule.get("mode", "dependency")
    relevant = []
    if kind in {"forbid", "require"}:
        relation = rule if kind == "forbid" else model["relations"][rule["relation"]]
        edge = triple(relation)
        mode = edge[2]
        relevant = [edge]
        observed = edge in origins
        action = "forbidden" if kind == "forbid" else "required"
        decision = f"the {action} {mode} {edge[0]} → {edge[1]} was " + ("observed" if observed else "not observed")
    elif kind == "acyclic_dependencies":
        cycle = finding["violations"]
        decision = cycle[0] if cycle else "no dependency cycle was observed"
        if cycle:
            path = cycle[0].removeprefix("dependency cycle: ").split(" -> ")
            relevant = [(a, b, "dependency") for a, b in zip(path, path[1:])]
    elif kind == "closed_dependencies":
        relevant = [tuple(v) for v in finding["violations"]]
        decision = (f"undeclared dependency {relevant[0][0]} → {relevant[0][1]} was observed"
                    if relevant else "no undeclared dependency was observed")
    else:
        return f"{key}: NOT_RUN — no quality measurement was supplied for this target.", []
    scope, excluded = inventory
    producer = evidence.get("backend") or evidence.get("producer") or evidence.get("scope") or "supplied evidence"
    context = str(producer) if scope == producer else f"{producer} ({scope})"
    locations = [o for edge in relevant for o in origins.get(edge, []) if isinstance(o, dict)]
    if status == "NOT_RUN":
        decision = f"{decision}, but {mode} coverage is incomplete"
        if excluded and mode == "dependency":
            decision += f" (excluded: {excluded[0]})"
    elif locations and locations[0].get("file"):
        first = locations[0]
        decision += f" at {first['file']}" + (f":{first['line']}" if first.get("line") is not None else "")
    return f"{key}: {status} — {decision} using {context}.", locations
