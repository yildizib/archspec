import json
import tempfile
import unittest
from pathlib import Path

from archspec import SpecError, canonical, compile_file, verify
from archspec.plugins import render


class ReportSummaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.model = compile_file(Path("examples/vehicle/architecture/system.arch"))
        self.evidence = {"backend": "jdk-compiler", "covered_modes": [], "relations": [],
                         "scanned_files": 79, "discovered_files": 80,
                         "excluded_file_paths": ["DoubleMetaphone.java"]}

    def report(self, **config):
        source = self.root / "input.json"
        source.write_text(json.dumps(self.evidence))
        outputs = render("html_report", self.model, {"evidence": str(source), "render_graphs": False, **config})
        self.assertEqual(outputs["source-evidence.json"], canonical(self.evidence))
        self.assertEqual(outputs["report.json"], canonical(verify(self.model, self.evidence)))
        return outputs["report.html"]

    def test_scope_and_missing_bytecode(self):
        html = self.report()
        self.assertIn("WorkshopIndependent: NOT_RUN", html)
        self.assertIn("79 of 80 source files", html)
        self.assertIn("excluded: DoubleMetaphone.java", html)
        self.assertNotIn("ArchUnit JUnit:", html)
        self.evidence["covered_modes"] = ["dependency"]
        self.assertIn("WorkshopIndependent: PASS", self.report())

    def test_all_origins_preserved_for_rule_and_independent_junit(self):
        for line in range(1, 34):
            self.evidence["relations"].append({"from": "Workshop", "to": "Reception", "mode": "dependency",
                "origins": [{"file": f"Source{line}.java", "line": line}]})
        xml = self.root / "junit.xml"
        xml.write_text('<testsuite><testcase classname="ArchitectureConformanceTest" name="rule_4_WorkshopIndependent()"/></testsuite>')
        html = self.report(archunit_junit_xml=str(xml))
        row = html.split('<tr><td>WorkshopIndependent</td>', 1)[1].split('</tr>', 1)[0]
        for snippet in ("WorkshopIndependent: FAIL", "Source1.java:1", "Source locations (33)",
                        "Source33.java", "ArchUnit JUnit: PASS", "FORBID Workshop", "dependency"):
            self.assertIn(snippet, row)
        self.assertEqual(html, self.report(archunit_junit_xml=str(xml)))
        xml.write_text("<not-junit/>")
        with self.assertRaises(SpecError):
            self.report(archunit_junit_xml=str(xml))

    def test_schema_summary_and_original_detail(self):
        config = {"sources": {}, "comparisons": [{"expected": "contract", "actual": "db"}]}
        for key, col in (("contract", "telephone"), ("db", "phone")):
            path = self.root / (key + ".sql")
            path.write_text(f"CREATE TABLE owners (id INT PRIMARY KEY, {col} VARCHAR(20));")
            config["sources"][key] = {"kind": "sql", "dialect": "mysql", "path": str(path)}
        out = render("schema_verify", self.model, config)
        self.assertIn("COLUMN_EXISTS on owners.telephone returned FAIL", out["schema-verification.md"])
        self.assertIn("| FAIL | COLUMN_EXISTS | owners.telephone", out["schema-verification.md"])
        self.assertEqual(json.loads(out["schema-verification.json"])["status"], "FAIL")
