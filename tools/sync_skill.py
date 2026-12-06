"""Regenerate or check the checked-in skill using the installer as source of truth."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from archspec.skill_install import MANIFEST, _files, _manifest, skill_files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without writing")
    args = parser.parse_args()
    target = ROOT / "skills" / "archspec"
    files = skill_files()
    manifest = _manifest(files)
    actual = _files(target)
    extra = set(actual) - set(files)
    if extra:
        print("Unexpected portable skill files: " + ", ".join(sorted(extra)), file=sys.stderr)
        return 1
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    manifest_path = target / MANIFEST
    if args.check:
        equal = actual == manifest["files"] and manifest_path.is_file() and manifest_path.read_bytes() == manifest_bytes
        if not equal:
            print("Portable skill is not synchronized", file=sys.stderr)
            return 1
        print("Portable skill is synchronized")
        return 0
    for name, data in files.items():
        path = target / name
        if not path.is_file() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    manifest_path.write_bytes(manifest_bytes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
