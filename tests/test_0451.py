import json,tempfile,unittest
from pathlib import Path
from archspec.core import compile_file,SpecError,verify
from archspec.plugins import mermaid,mermaid_erd_import,sql_ddl_import,likec4_import
from archspec.plugins.diff import compare
from archspec.plugins.java_compiler import pom_release,release_value
BASE="SYSTEM Demo\nCOMPONENT Domain KIND module\nCOMPONENT Database KIND database\n"
def compile_text(s):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"root.arch";p.write_text(s);return compile_file(p)
def sql(source,**cfg):
    return sql_ddl_import.convert(source,compile_text(BASE),{"dialect":"postgresql","owner":"Domain","store":"Database",**cfg})
class PatchTests(unittest.TestCase):
    def test_single_pk_ir_unchanged(self):
        m=compile_text(BASE+"ENTITY T OWNER Domain\nFIELD T.id TYPE INT PK\n")
        self.assertNotIn("unique_keys",m);self.assertEqual(m["version"],"0.3")
    def test_tuple_foreign_key(self):
        s="CREATE TABLE p(a int,b int,PRIMARY KEY(b,a));CREATE TABLE c(id int PRIMARY KEY,x int,y int,FOREIGN KEY(x,y) REFERENCES p);"
        r=sql(s);m=compile_text(BASE+r["imported.arch"]);self.assertEqual(m["version"],"0.4");self.assertEqual(m["links"]["c.x,c.y"],"p.b,p.a")
    def test_pk_member_not_unique(self):
        with self.assertRaisesRegex(SpecError,"target is not unique"):
            sql("CREATE TABLE p(a int,b int,PRIMARY KEY(a,b));CREATE TABLE c(id int PRIMARY KEY,x int REFERENCES p(a));")
    def test_composite_unique(self):
        r=sql("CREATE TABLE p(id int PRIMARY KEY,a int,b int,UNIQUE(a,b)); CREATE TABLE c(id int PRIMARY KEY,x int,y int,FOREIGN KEY(x,y) REFERENCES p(a,b));")
        m=compile_text(BASE+r["imported.arch"]);self.assertEqual(m["unique_keys"]["p.a,p.b"],["p.a","p.b"])
        self.assertEqual(m["links"]["c.x,c.y"],"p.a,p.b")
        self.assertEqual(compare(compile_text(BASE),m)["changes"][-1]["category"],"unique_keys")
    def test_composite_roundtrip(self):
        s="CREATE TABLE p(a int,b int,PRIMARY KEY(a,b)); CREATE TABLE c(id int PRIMARY KEY,x int NOT NULL,y int,UNIQUE(x,y),FOREIGN KEY(x,y) REFERENCES p(a,b));"
        m=compile_text(BASE+sql(s)["imported.arch"])
        erd=mermaid.generate(m,{})["data.mmd"]
        r=mermaid_erd_import.convert(erd,compile_text(BASE),{"owner":"Domain","store":"Database","strip_export_prefix":True,"infer_label_links":True,"read_archspec_metadata":True})
        self.assertEqual(m,compile_text(BASE+r["imported.arch"]))
    def test_composite_junction_roundtrip(self):
        m=compile_text(BASE+sql("CREATE TABLE a(id int PRIMARY KEY);CREATE TABLE b(id int PRIMARY KEY);CREATE TABLE j(a int REFERENCES a(id),b int REFERENCES b(id),PRIMARY KEY(a,b));")["imported.arch"])
        erd=mermaid.generate(m,{})["data.mmd"];self.assertIn("E_a ||--o{ E_j",erd)
        r=mermaid_erd_import.convert(erd,compile_text(BASE),{"owner":"Domain","store":"Database","strip_export_prefix":True,"infer_label_links":True,"read_archspec_metadata":True})
        self.assertEqual(m,compile_text(BASE+r["imported.arch"]))
    def test_multiple_pk_clauses(self):
        with self.assertRaisesRegex(SpecError,"multiple inline primary key"):sql("CREATE TABLE t(a int PRIMARY KEY,b int PRIMARY KEY);")
    def test_cross_entity_unique_rejected(self):
        with self.assertRaisesRegex(SpecError,"one entity"):
            compile_text(BASE+"ENTITY A OWNER Domain\nFIELD A.a TYPE INT PK\nENTITY B OWNER Domain\nFIELD B.b TYPE INT PK\nUNIQUE A.a,B.b\n")
    def test_script_opt_in(self):
        source="\ufeffDROP TABLE IF EXISTS t; CREATE TABLE t(id int PRIMARY KEY); INSERT INTO t VALUES (1);"
        with self.assertRaises(SpecError):sql(source)
        r=sql(source,script_mode="ddl_only");rep=json.loads(r["import-report.json"])
        self.assertEqual(rep["source_ddl"],source);self.assertEqual(sum("excluded" in x["message"] for x in rep["warnings"]),2)
    def test_script_unknown_alter_rejected(self):
        with self.assertRaises(SpecError):sql("CREATE TABLE t(id int PRIMARY KEY); ALTER TABLE t DROP COLUMN id;",script_mode="ddl_only")
    def test_oracle_add_parentheses(self):
        r=sql("CREATE TABLE t(id NUMBER); ALTER TABLE t ADD (CONSTRAINT t_pk PRIMARY KEY(id));",dialect="oracle")
        self.assertIn("FIELD T.ID TYPE DECIMAL PK",r["imported.arch"])
    def test_erd_frontmatter_and_split_blocks(self):
        src="---\ntitle: Example\n---\nerDiagram\nA {\nint id PK\n}\nA {\nstr text\n}\n"
        r=mermaid_erd_import.convert(src,compile_text(BASE),{"owner":"Domain"})
        self.assertIn("FIELD A.text TYPE STRING",r["imported.arch"])
    def test_likec4_metadata_and_named_rels(self):
        src="model {\na = system 'A' 'Description' {\n  component b 'B' {\n    technology 'Java'\n    style {\n       shape person\n    }\n  }\n}\nc = actor 'C'\nc .uses b 'uses'\n}"
        r=likec4_import.convert(src,None,{"system":"Demo","default_mode":"call","kinds":{"component":"module"}})
        m=compile_text(r["imported.arch"]);self.assertEqual(m["components"]["b"]["parent"],"a");self.assertIn("FROM c TO b",r["imported.arch"])
        self.assertIn("element property style",r["import-report.json"])
    def test_likec4_ambiguous_leaf(self):
        src="model {\na = system {\nx = module\n}\nb = system {\nx = module\n}\nc = actor\nc -> x\n}"
        with self.assertRaisesRegex(SpecError,"ambiguous"):likec4_import.convert(src,None,{"system":"Demo","default_mode":"call","component_names":{"a.x":"X1","b.x":"X2"}})
    def test_cycle_path(self):
        m=compile_text(BASE+"COMPONENT A KIND module\nCOMPONENT B KIND module\nRULE cycles ACYCLIC DEPENDENCIES\n")
        e={"covered_modes":[],"relations":[{"from":"A","to":"B","mode":"dependency"},{"from":"B","to":"A","mode":"dependency"}]}
        r=verify(m,e)["results"]["cycles"];self.assertEqual(r["status"],"FAIL");self.assertEqual(r["violations"],["dependency cycle: A -> B -> A"])
    def test_pom_release(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"pom.xml";p.write_text("<project xmlns='http://maven.apache.org/POM/4.0.0'><properties><maven.compiler.target>1.8</maven.compiler.target></properties></project>")
            self.assertEqual(pom_release(p),8)
        self.assertEqual(release_value("17"),17)
        with self.assertRaises(SpecError):release_value("8 --bad")
    def test_real_jdk_release_matrix(self):
        import shutil
        from archspec.plugins.java_compiler import generate
        if not shutil.which("javac"):self.skipTest("full JDK required for --release matrix")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"a").mkdir();(root/"b").mkdir()
            (root/"a/A.java").write_text("package a; public class A { b.B b; }")
            (root/"b/B.java").write_text("package b; public class B {}")
            m=compile_text("SYSTEM Demo\nCOMPONENT A KIND module\nCOMPONENT B KIND module\n")
            for release in (8,17,21):
                with self.subTest(release=release):
                    e=json.loads(generate(m,{"source_roots":[d],"packages":{"A":"a","B":"b"},"release":release})["evidence.json"])
                    self.assertEqual(e["java_release"],release);self.assertEqual(e["covered_modes"],["dependency"]);self.assertEqual(len(e["relations"]),1)
            (root/"a/A.java").write_text("package a; public class A { Object a = java.util.List.of(1); b.B b; }")
            e=json.loads(generate(m,{"source_roots":[d],"packages":{"A":"a","B":"b"},"release":8})["evidence.json"])
            self.assertEqual(e["covered_modes"],[]);self.assertTrue(e["compiler_errors"])
