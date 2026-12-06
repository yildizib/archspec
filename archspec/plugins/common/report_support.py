"""Shared optional-plugin input helpers; no changes to core or IR schema."""
import json
from pathlib import Path
from ...core import SpecError,verify

def evidence_and_report(model, config):
    if "evidence" in config:
        try: evidence=json.loads(Path(config["evidence"]).read_text(encoding="utf-8"))
        except (OSError,ValueError,TypeError) as e: raise SpecError(f"cannot read evidence: {e}") from e
    else:
        evidence={"relations":[],"covered_modes":[],"scope":"no evidence supplied"}
    return evidence,verify(model,evidence)

def describe_rule(r):
    if r["kind"]=="forbid": return f'FORBID {r["from"]} → {r["to"]} via {r["mode"]}'
    if r["kind"]=="require": return f'REQUIRE RELATION {r["relation"]}'
    return r["kind"].replace("_"," ").upper()
