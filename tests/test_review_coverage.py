import json
import tempfile
import unittest
from pathlib import Path

from archspec import compile_file, verify
from archspec.plugins import render


class CoverageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.model = compile_file(Path("examples/vehicle/architecture/system.arch"))
        self.packages = {"Workshop": "app.a", "Reception": "app.b"}

    def scan(self, plugin, config):
        output = render(plugin, self.model, {"packages": self.packages, **config})
        evidence = json.loads(output["evidence.json"])
        decision = verify(self.model, evidence)["results"]["WorkshopIndependent"]["status"]
        return decision, evidence

    def test_namespace_import(self):
        for package in ("a", "b"):
            (self.root / "app" / package).mkdir(parents=True)
        caller = self.root / "app/a/service.py"
        caller.write_text("from app import b")
        (self.root / "app/b/data.py").touch()
        config = {"source_root": str(self.root)}
        status, evidence = self.scan("python_imports", config)
        self.assertEqual(status, "FAIL")
        self.assertEqual(evidence["relations"][0]["origins"][0]["line"], 1)
        (self.root / "app/__init__.py").write_text("b = 42")
        self.assertEqual(self.scan("python_imports", config)[0], "NOT_RUN")
        caller.write_text("import app.b as b")
        self.assertEqual(self.scan("python_imports", config)[0], "FAIL")
        caller.write_text("import math")
        self.assertEqual(self.scan("python_imports", config)[0], "PASS")

    def test_java_selected_and_full_scope(self):
        sources = {"A": "package app.a; public class A {}",
                   "B": "package app.b; public class B {}",
                   "C": "package app.a; public class C { app.b.B b; }"}
        files = []
        for name, code in sources.items():
            path = self.root / (name + ".java")
            path.write_text(code)
            files.append(str(path))
        config = {"source_roots": [str(self.root)], "backend": "compiler"}
        self.assertEqual(self.scan("java_scanner", config)[0], "FAIL")
        config["source_files"] = files[:2]
        self.assertEqual(self.scan("java_scanner", config)[0], "PASS")
        config["require_full_roots"] = True
        status, evidence = self.scan("java_scanner", config)
        self.assertEqual(status, "NOT_RUN")
        self.assertEqual(evidence["excluded_file_paths"], ["C.java"])
        config["source_files"] = files[1:]
        self.assertEqual(self.scan("java_scanner", config)[0], "FAIL")


    def test_cached_inventory_and_unused_import(self):
        (self.root / "A.java").write_text("package app.a; import app.b.B; public class A {}")
        (self.root / "B.java").write_text("package app.b; public class B {}")
        config = {"source_roots": [str(self.root)]}
        self.assertEqual(self.scan("java_scanner", config)[0], "FAIL")
        config.update(backend="compiler", require_full_roots=True,
                      source_files=sorted(map(str, self.root.glob("*.java"))),
                      cache_dir=str(self.root / "cache"))
        self.assertEqual(self.scan("java_scanner", config)[0], "PASS")
        self.assertTrue(self.scan("java_scanner", config)[1]["cache"]["hit"])
        (self.root / "Extra.java").write_text("package app.a; class Extra {}")
        status, evidence = self.scan("java_scanner", config)
        self.assertEqual(status, "NOT_RUN")
        self.assertFalse(evidence["cache"]["hit"])
        self.assertEqual(evidence["discovered_files"], 3)
        self.assertEqual(evidence["selected_files"], 2)


class GateTests(unittest.TestCase):
    def test_required_results_and_schema(self):
        from tools.ci_gate import check
        good = {"format": "archspec.schema-verification/v1", "status": "PASS",
                "counts": {"PASS": 1}, "comparisons": [{"checks": [{"status": "PASS"}]}]}
        passing = {"results": {"A": {"status": "PASS"}}}
        self.assertFalse(check(passing, good, ["A"]))
        self.assertTrue(check({"results": {}}, good, ["A"]))
        self.assertTrue(check(passing, good, ["A", "B"]))
        self.assertTrue(check({"results": {"A": {"status": "NOT_RUN"}}}, good, ["A"]))
        self.assertFalse(check({"results": {**passing["results"], "B": {"status": "NOT_RUN"}}}, good, ["A"]))
        bad = {**good, "status": "FAIL", "comparisons": [{"checks": [
            {"code": "COLUMN_EXISTS", "subject": "owners.telephone", "status": "FAIL"}]}]}
        self.assertIn("COLUMN_EXISTS owners.telephone: FAIL", check(passing, bad, ["A"]))
