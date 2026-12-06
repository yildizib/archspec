import json,tempfile,unittest,shutil
from pathlib import Path
from archspec import compile_file,verify,SpecError
from archspec.plugins import render
from archspec.plugins.mermaid_erd_import import convert as erd
from archspec.plugins.sql_ddl_import import convert as ddl
from archspec.plugins.java_support import PackageMatcher

ROOT=Path(__file__).resolve().parents[1]
def compile_text(src):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"a.arch";p.write_text(src);return compile_file(p)
MODEL="""SYSTEM T
COMPONENT Root KIND module
COMPONENT Child KIND module
RELATION r FROM Root TO Child VIA dependency
RULE closed CLOSED DEPENDENCIES
RULE required REQUIRE RELATION r
"""
class JavaMappingTests(unittest.TestCase):
    def setUp(self):
        self.m=compile_text(MODEL)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/"RootType.java").write_text("package a.b; import a.b.child.ChildType; public class RootType { ChildType value; }")
        (self.root/"ChildType.java").write_text("package a.b.child; public class ChildType {}")
        self.config={"source_roots":[str(self.root)],"packages":{"Root":"a.b","Child":"a.b.child"}}
    def scan(self,**opts):return json.loads(render("java_scanner",self.m,{**self.config,**opts})["evidence.json"])
    def test_strict_old_behavior(self):
        with self.assertRaisesRegex(SpecError,"overlapping"):self.scan()
    def test_longest_prefix_full_coverage(self):
        e=self.scan(package_matching="longest_prefix")
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertEqual([(r["from"],r["to"]) for r in e["relations"]],[("Root","Child")])
        self.assertEqual(e["discovered_files"],2)
    def test_exact_package_type_lookup(self):
        e=self.scan(package_matching="exact")
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertEqual(verify(self.m,e)["results"]["closed"]["status"],"PASS")
    def test_exact_root_child_prefix(self):
        e=self.scan(package_matching="longest_prefix",exact_packages=["Root"])
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertEqual(e["exact_packages"],["Root"])
    def test_exact_unknown_nested_import(self):
        p=self.root/"RootType.java";p.write_text("package a.b; import a.b.unknown.Ghost; public class RootType {}")
        e=self.scan(package_matching="exact")
        self.assertEqual(e["covered_modes"],[])
        self.assertEqual(e["unresolved_references"][0]["reference"],"a.b.unknown.Ghost")
        self.assertEqual(verify(self.m,e)["results"]["closed"]["status"],"NOT_RUN")
    def test_exact_unmapped_package_does_not_fallback(self):
        (self.root/"Other.java").write_text("package a.b.unknown; public class Other {}")
        e=self.scan(package_matching="exact")
        self.assertIn("Other.java",e["unmapped_files"]);self.assertEqual(e["covered_modes"],[])
    def test_boundary(self):
        m=PackageMatcher(self.m,{**self.config,"package_matching":"longest_prefix"})
        self.assertIsNone(m.package("a.bc"));self.assertEqual(m.package("a.b.child.deep"),"Child")
    def test_duplicate_bindings(self):
        with self.assertRaisesRegex(SpecError,"duplicate"):self.scan(package_matching="longest_prefix",packages={"Root":"a.b","Child":"a.b"})
    def test_archunit_consistent_mapping(self):
        out=render("archunit",self.m,{**self.config,"package_matching":"longest_prefix","exact_packages":["Root"]})["ArchitectureConformanceTest.java"]
        self.assertIn('Set.of("Root")',out);self.assertIn("e.getValue().length() > length",out)
    @unittest.skipUnless(shutil.which("java"),"JDK unavailable")
    def test_actual_compiler_exact(self):
        e=self.scan(backend="compiler",package_matching="exact")
        self.assertEqual(e["compiler_errors"],[])
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertEqual(verify(self.m,e)["results"]["required"]["status"],"PASS")
    def test_skipped_module_descriptor_withholds_coverage(self):
        (self.root/"module-info.java").write_text("module test {}")
        e=self.scan(package_matching="exact")
        self.assertEqual(e["skipped_files"],["module-info.java"]);self.assertEqual(e["covered_modes"],[])

class DataStabilityTests(unittest.TestCase):
    def setUp(self):
        self.base="SYSTEM T\nCOMPONENT Owner KIND module\nCOMPONENT Db KIND database\n"
        self.m=compile_text(self.base)
        self.cfg={"owner":"Owner","store":"Db"}
    def test_erd_optional_and_referenced_unique_roundtrip(self):
        src=self.base+"""ENTITY A OWNER Owner
FIELD A.id TYPE STRING PK UNIQUE
FIELD A.code TYPE STRING UNIQUE
FIELD A.note TYPE STRING OPTIONAL
STORE A IN Db
ENTITY B OWNER Owner
FIELD B.id TYPE STRING PK
FIELD B.aCode TYPE STRING OPTIONAL
STORE B IN Db
LINK B.aCode REFERENCES A.code
"""
        original=compile_text(src)
        diagram=render("mermaid",original,{})["data.mmd"]
        self.assertIn("STRING? note",diagram);self.assertIn("PK, UK",diagram);self.assertIn("STRING? aCode FK",diagram);self.assertIn("|o--o{",diagram)
        config={**self.cfg,"strip_export_prefix":True,"infer_label_links":True,"read_archspec_metadata":True}
        converted=erd(diagram,self.m,config)["imported.arch"]
        restored=compile_text(self.base+converted)
        for k in ("entities","fields","links","stores"):self.assertEqual(original[k],restored[k])
        with self.assertRaisesRegex(SpecError,"metadata differs"):erd(diagram,self.m,{**config,"read_archspec_metadata":False})
    def test_erd_conflicting_metadata(self):
        s="""erDiagram
    A ||--o{ B : aid
    %% archspec-link B.aid REFERENCES A.id
    A {
      uuid id PK
      uuid code UK
    }
    B {
      uuid id PK
      uuid aid FK
    }
"""
        with self.assertRaisesRegex(SpecError,"conflicting"):erd(s,self.m,{**self.cfg,"links":{"B.aid":"A.code"},"read_archspec_metadata":True})
    def sql(self,source,dialect="postgresql"):
        return ddl(source,self.m,{**self.cfg,"dialect":dialect})
    def test_pg_nonunique_index_report(self):
        out=self.sql("CREATE TABLE t(id int PRIMARY KEY, v text); CREATE INDEX IF NOT EXISTS idx ON t (v);")
        self.assertIn("nonunique physical index omitted",out["import-report.json"])
        self.assertNotIn("UNIQUE",out["imported.arch"])
    def test_mysql_inline_index(self):
        out=self.sql("CREATE TABLE t(id int PRIMARY KEY, v varchar(20), INDEX(v));","mysql")
        self.assertIn("nonunique physical index omitted",out["import-report.json"])
        self.assertIn("FIELD t.v TYPE STRING OPTIONAL",out["imported.arch"])
    def test_unique_index_not_discarded(self):
        out=self.sql("CREATE TABLE t(id int PRIMARY KEY, v text); CREATE UNIQUE INDEX idx ON t (v);")
        self.assertIn("FIELD t.v TYPE STRING UNIQUE OPTIONAL",out["imported.arch"])
    def test_composite_unique_index(self):
        r=self.sql("CREATE TABLE t(id int PRIMARY KEY, v text); CREATE UNIQUE INDEX idx ON t (id,v);")
        self.assertIn("UNIQUE t.id,t.v",r["imported.arch"])
    def test_expression_unique_index_rejected(self):
        with self.assertRaisesRegex(SpecError,"cannot drop logical uniqueness"):
            self.sql("CREATE TABLE t(id int PRIMARY KEY, v text); CREATE UNIQUE INDEX idx ON t (LOWER(v));")
    def test_partial_unique_index_rejected(self):
        with self.assertRaisesRegex(SpecError,"cannot drop logical uniqueness"):
            self.sql("CREATE TABLE t(id int PRIMARY KEY, v text); CREATE UNIQUE INDEX idx ON t (v) WHERE v IS NOT NULL;")
    def test_keyless_rejected(self):
        with self.assertRaisesRegex(SpecError,"exactly one primary key"):self.sql("CREATE TABLE t (v text); CREATE INDEX idx ON t (v);")
    def test_core_partial_violation_is_fail(self):
        m=compile_text(MODEL+"RULE forbidden FORBID FROM Child TO Root VIA dependency\n")
        r=verify(m,{"covered_modes":[],"relations":[{"from":"Child","to":"Root","mode":"dependency"}]})
        self.assertEqual(r["results"]["forbidden"]["status"],"FAIL")
        self.assertEqual(r["results"]["closed"]["status"],"FAIL")
        self.assertEqual(r["results"]["required"]["status"],"NOT_RUN")
