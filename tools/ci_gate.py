"""Check required rule results and a schema verification report in CI."""
import argparse
import json
import sys
from pathlib import Path


def check(architecture, schema, required):
    results = architecture["results"]
    errors = []
    for rule in sorted(set(required) - results.keys()):
        errors.append(f"{rule}: missing required rule")
    for rule, finding in results.items():
        status = finding["status"]
        if status == "NOT_RUN" and rule not in required:
            print(f"warning: optional rule {rule}: NOT_RUN", file=sys.stderr)
        elif status != "PASS":
            errors.append(f"{rule}: {status}")

    if schema["format"] != "archspec.schema-verification/v1" or not schema["comparisons"]:
        errors.append("missing or invalid schema comparisons")
    if schema["status"] != "PASS" or not schema["counts"]["PASS"]:
        errors.append(f"schema: {schema['status']} ({schema['counts']})")
    for comparison in schema["comparisons"]:
        for finding in comparison["checks"]:
            if finding["status"] != "PASS":
                errors.append(f"{finding['code']} {finding['subject']}: {finding['status']}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("architecture", type=Path)
    parser.add_argument("schema", type=Path)
    parser.add_argument("--rule", required=True, action="append")
    args = parser.parse_args()
    try:
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in (args.architecture, args.schema)]
        errors = check(*reports, args.rule)
    except (ValueError, TypeError, AttributeError, KeyError, OSError) as exc:
        print(f"Invalid verification report: {exc}", file=sys.stderr)
        return 2
    for message in errors:
        print(message, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
