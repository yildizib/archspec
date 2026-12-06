"""Compatibility and consistency checks for the refactored module boundaries."""
import importlib
import json
from pathlib import Path
import tempfile
import unittest

from archspec import compile_file, SpecError
from archspec.application import generate_artifacts, verification_report
from archspec.plugins import (
    java_compiler, java_profile, java_jpa_scanner, java_jpa_metadata,
    sql_ddl_import, likec4_import, likec4_parser,
    mermaid_erd_import, mermaid_erd_parser, schema_verify, schema_comparison,
    import_support,
)
from archspec.plugins.sql_ddl import lexer, parser, dialects
from archspec.skill_install import MANIFEST, _files, _manifest, skill_files

ROOT = Path(__file__).resolve().parents[1]


class RefactorContractTests(unittest.TestCase):
    def test_every_builtin_has_a_canonical_package(self):
        from archspec.plugins import BUILTINS, load
        plugins = ROOT / "archspec/plugins"
        self.assertEqual({p.name for p in plugins.glob("*.py")}, {"__init__.py"})
        for name in BUILTINS:
            with self.subTest(name=name):
                package = importlib.import_module(f"archspec.plugins.{name}")
                self.assertEqual(Path(package.__file__).resolve(), (plugins / name / "__init__.py").resolve())
                self.assertIs(load(name), package.generate)

    def test_existing_import_paths(self):
        pairs = (
            (sql_ddl_import.lex, lexer.lex),
            (sql_ddl_import.Cursor, parser.Cursor),
            (sql_ddl_import.COMMON, dialects.COMMON),
            (likec4_import.mapping, import_support.mapping),
            (likec4_import.read_sources, import_support.read_sources),
            (likec4_import.parse, likec4_parser.parse),
            (mermaid_erd_import.parse_erd, mermaid_erd_parser.parse_erd),
            (java_compiler.compilation_profile, java_profile.compilation_profile),
            (java_jpa_scanner.extract, java_jpa_metadata.extract),
            (schema_verify.compare, schema_comparison.compare),
        )
        for old, new in pairs:
            self.assertIs(old, new)

    def test_generation_collects_before_writing(self):
        model = compile_file(ROOT / "examples/vehicle/architecture/system.arch")
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "output"
            with self.assertRaises(SpecError):
                generate_artifacts(model, ["mermaid", "unknown"], None, output)
            self.assertFalse(output.exists())

    def test_application_rule_selection_preserves_report(self):
        model = compile_file(ROOT / "examples/vehicle/architecture/system.arch")
        evidence = ROOT / "examples/vehicle/observed-pass.json"
        self.assertTrue(evidence.is_file())
        report = verification_report(model, evidence, None, None, ["ClosedDependencies", "ClosedDependencies"])
        self.assertEqual(report["selected_rules"], ["ClosedDependencies"])
        self.assertEqual(list(report["results"]), ["ClosedDependencies"])
        with self.assertRaisesRegex(SpecError, "unknown verification rule"):
            verification_report(model, evidence, None, None, ["MissingRule"])

    def test_portable_skill_matches_canonical_generator(self):
        target = ROOT / "skills/archspec"
        manifest = _manifest(skill_files())
        self.assertEqual(_files(target), manifest["files"])
        self.assertEqual(json.loads((target / MANIFEST).read_text(encoding="utf-8")), manifest)


if __name__ == "__main__":
    unittest.main()
