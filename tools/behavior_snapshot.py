"""Capture deterministic public behavior from any ArchSpec checkout.

Run this script with --repo pointing to the baseline and refactored checkouts,
then compare the resulting JSON files. Requires Java 17+ compiler module.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib


def snapshot(repo, fixture):
    os.chdir(repo)
    sys.path.insert(0, str(repo))
    from archspec import SpecError, compile_file
    from archspec.plugins import BUILTINS, render

    model = compile_file("examples/vehicle/architecture/system.arch")
    base = compile_file("examples/erd-import/system.arch")
    vehicle = "examples/vehicle/plugins.toml"
    erd = "examples/erd-import/"
    sql = "examples/sql-ddl-import/"
    like = "examples/likec4-import/"
    results = {}

    def config(path, name):
        return tomllib.loads(Path(path).read_text(encoding="utf-8"))[name]

    def put(name, source):
        p = fixture / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(source, encoding="utf-8")
        return str(p)

    def capture(label, name, m, c):
        results[label] = render(name, m, c)

    def rejected(label, fn):
        try:
            fn()
        except SpecError as exc:
            results[label] = {"exception": type(exc).__name__, "message": str(exc)}
        else:
            raise AssertionError(f"{label} must reject invalid input")

    for name in ("mermaid", "likec4", "html_report"):
        capture(name, name, model, {})
    capture("ai_context", "ai_context", model, {"component": "Workshop"})
    for name in ("archunit", "k6", "python_imports", "java_scanner"):
        capture(name, name, model, config(vehicle, name))
    capture("java_compiler", "java_scanner", model, config("examples/vehicle/compiler-pass.toml", "java_scanner"))
    capture("diff", "diff", model, {"baseline": "examples/vehicle/baseline/system.arch"})
    capture("mermaid_erd_import", "mermaid_erd_import", base, config(erd + "plugins.toml", "mermaid_erd_import"))
    capture("likec4_import", "likec4_import", None, {**config(like + "plugins.toml", "likec4_import"), "system": "VehicleService"})
    for dialect in ("postgresql", "mysql", "mssql", "oracle"):
        capture("sql_" + dialect, "sql_ddl_import", base, config(sql + dialect + ".toml", "sql_ddl_import"))

    put("java/Model.java", 'package sample; import jakarta.persistence.*; @Entity @Table(name="person") class Person { @Id Long id; @Column(name="name", nullable=false) String name; }')
    capture("java_jpa_scanner", "java_jpa_scanner", model, {"source_roots": [str(fixture / "java")]})
    jpa = put("jpa.json", results["java_jpa_scanner"]["schema-evidence.json"])
    schema = put("schema.sql", "CREATE TABLE person (id BIGINT PRIMARY KEY, name TEXT NOT NULL);")
    drift = put("drift.sql", "CREATE TABLE person (id BIGINT PRIMARY KEY, renamed TEXT NOT NULL);")
    structural = put("structural.mmd", "erDiagram\n PERSON ||--o{ ORDERS : places\n")
    source = {"kind": "sql", "path": schema, "dialect": "postgresql"}
    def schema_pair(label, a, b, expected_status):
        capture(label, "schema_verify", model, {"sources": {"expected": a, "actual": b}, "comparisons": [{"expected": "expected", "actual": "actual"}]})
        report = json.loads(results[label]["schema-verification.json"])
        assert report["status"] == expected_status, (label, report["status"])
    schema_pair("schema_verify", source, source, "PASS")
    schema_pair("schema_jpa", {"kind": "evidence", "path": jpa}, source, "PASS")
    schema_pair("schema_drift", {"kind": "evidence", "path": jpa}, {"kind": "sql", "path": drift, "dialect": "postgresql"}, "FAIL")
    schema_pair("schema_partial", {"kind": "erd", "path": structural}, source, "FAIL")
    relation_only = put("relation-only.mmd", "erDiagram\n person ||--o{ orders : places\n")
    relation_sql = put("relation.sql", "CREATE TABLE person (id BIGINT PRIMARY KEY); CREATE TABLE orders (id BIGINT PRIMARY KEY, person_id BIGINT REFERENCES person(id));")
    schema_pair("schema_unknown", {"kind": "erd", "path": relation_only}, {"kind": "sql", "path": relation_sql, "dialect": "postgresql"}, "NOT_RUN")
    capture("erd_structural", "mermaid_erd_import", base, {"source": structural, "mode": "structural"})
    rejected("erd_strict_reject", lambda: render("mermaid_erd_import", base, {"source": structural}))

    v1 = put("migrations/V1.sql", "CREATE TABLE t(id int PRIMARY KEY, temp text);")
    v2 = put("migrations/V2.sql", "ALTER TABLE t DROP COLUMN temp; ALTER TABLE t ADD COLUMN code text NOT NULL UNIQUE;")
    migration_config = {"sources": [v1, v2], "dialect": "postgresql", "owner": "Workshop", "store": "Database", "script_mode": "migration"}
    capture("sql_migration", "sql_ddl_import", base, migration_config)
    rejected("sql_migration_order", lambda: render("sql_ddl_import", base, {**migration_config, "sources": [v2, v1]}))
    rejected("sql_duplicate_sources", lambda: render("sql_ddl_import", base, {**migration_config, "sources": [v1, v1]}))
    a = put("likec4/a.c4", "model {\n extend app {\n service api\n }\n}\n")
    b = put("likec4/b.c4", "model {\n system app\n}\n")
    capture("likec4_multi", "likec4_import", None, {"sources": [a, b], "system": "X"})
    rejected("likec4_unresolved", lambda: render("likec4_import", None, {"source": a, "system": "X"}))

    composite = put("composite.arch", "SYSTEM Composite\nCOMPONENT App KIND module\nCOMPONENT Db KIND database\nENTITY A OWNER App\nFIELD A.id TYPE INT PK\nFIELD A.code TYPE INT PK\nSTORE A IN Db\n")
    results["ir_models"] = {"ordinary": model, "composite": compile_file(composite)}
    assert model["version"] == "0.3" and results["ir_models"]["composite"]["version"] == "0.4"

    def cli(name, args, expected_rc):
        p = subprocess.run([sys.executable, "-m", "archspec", *args], capture_output=True, text=True)
        assert p.returncode == expected_rc, (name, p.returncode, p.stderr)
        results[name] = {"returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr}

    path = "examples/vehicle/architecture/system.arch"
    out = fixture / "out"
    cli("cli_validate", ["validate", path], 0)
    cli("cli_compile", ["compile", path, "--out", str(out / "compile")], 0)
    cli("cli_generate", ["generate", path, "--plugin", "mermaid", "--plugin", "likec4", "--plugin", "mermaid", "--out", str(out / "generate")], 0)
    results["cli_artifacts"] = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in sorted(out.rglob("*")) if p.is_file()}
    cli("cli_pass", ["verify", path, "--plugin", "python_imports", "--config", vehicle, "--rule", "ClosedDependencies"], 0)
    cli("cli_fail", ["verify", path, "--plugin", "python_imports", "--config", "examples/vehicle/violation-plugins.toml", "--rule", "ClosedDependencies"], 1)
    cli("cli_not_run", ["verify", path, "--plugin", "python_imports", "--config", vehicle, "--rule", "NoReceptionDatabase"], 3)
    cli("cli_invalid", ["validate", "missing.arch"], 2)
    cli("cli_invalid_rule", ["verify", path, "--plugin", "python_imports", "--config", vehicle, "--rule", "MissingRule"], 2)
    cli("cli_missing_evidence", ["verify", path, "--plugin", "mermaid"], 2)
    cli("cli_diff", ["diff", path, "examples/vehicle/baseline/system.arch"], 0)
    project = fixture / "skill-project"
    project.mkdir()
    cli("skill_dry_run", ["skills", "install", str(project), "--dry-run"], 0)
    cli("skill_install", ["skills", "install", str(project)], 0)
    cli("skill_reinstall", ["skills", "install", str(project)], 0)
    for agent in (".agents", ".opencode", ".claude"):
        launcher = project / agent / "skills/archspec/assets/runtime/run.py"
        p = subprocess.run([sys.executable, str(launcher), "validate", str(repo / path)], capture_output=True, text=True, cwd=project)
        assert p.returncode == 0, p.stderr
        results["portable_" + agent] = {"returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
    results["core_hash"] = hashlib.sha256(Path(sys.modules["archspec.core"].__file__).read_bytes()).hexdigest()
    results["plugin_names"] = sorted(BUILTINS)
    assert len(BUILTINS) == 14
    text = json.dumps(results, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return text.replace(str(repo), "<repo>").replace(str(fixture), "<fixture>"), len(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo, output = args.repo.resolve(), args.output.resolve()
    with tempfile.TemporaryDirectory(prefix="archspec-snapshot-") as d:
        data, cases = snapshot(repo, Path(d))
    output.write_text(data, encoding="utf-8")
    print(f"Captured {cases} behavior cases: {output}")


if __name__ == "__main__":
    main()
