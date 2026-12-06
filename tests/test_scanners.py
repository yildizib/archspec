import json,tempfile,unittest
from pathlib import Path
from archspec import compile_file,verify,SpecError
from archspec.plugins import render
from archspec.__main__ import main
from contextlib import redirect_stdout
from io import StringIO

EX=Path(__file__).resolve().parents[1]/"examples/vehicle"
class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.m=compile_file(EX/"architecture/system.arch")
        self.packages={"Reception":"example.reception","Workshop":"example.workshop"}
    def java(self,root):
        return json.loads(render("java_scanner",self.m,{"source_roots":[str(root)],"packages":self.packages})["evidence.json"])
    def test_java_actual_pass(self):
        e=self.java(EX/"java/src/main/java"); r=verify(self.m,e)
        self.assertEqual(r["results"]["ClosedDependencies"]["status"],"PASS")
        self.assertEqual(r["results"]["NoCycles"]["status"],"PASS")
        self.assertEqual(r["results"]["ReceptionDependency"]["status"],"PASS")
        self.assertEqual(r["results"]["WorkshopIndependent"]["status"],"PASS")
        self.assertEqual(r["results"]["NoReceptionDatabase"]["status"],"NOT_RUN")
        self.assertEqual(len(r["comparison"]["matched"]),1)
        self.assertEqual(len(r["comparison"]["unknown"]),2)
    def test_java_actual_fail(self):
        r=verify(self.m,self.java(EX/"java_violation/src/main/java"))
        self.assertEqual(r["results"]["WorkshopIndependent"]["status"],"FAIL")
        self.assertEqual(r["results"]["NoCycles"]["status"],"FAIL")
        self.assertEqual(r["results"]["ClosedDependencies"]["status"],"FAIL")
        self.assertEqual(r["comparison"]["unexpected"],[{"from":"Workshop","to":"Reception","mode":"dependency"}])
    def custom(self,source,extra=None):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"A.java").write_text("package example.reception;\n"+source)
            (p/"B.java").write_text("package example.workshop; public class B {}")
            for k,v in (extra or {}).items(): (p/k).write_text(v)
            return self.java(p)
    def test_java_no_fake_comments_or_strings(self):
        e=self.custom('''// import example.workshop.B;
        public class A { String a = "example.workshop.B";
        /* example.workshop.B */ String b = """
        example.workshop.B
        """; }''')
        self.assertEqual(e["relations"],[])
        self.assertEqual(verify(self.m,e)["results"]["ReceptionDependency"]["status"],"FAIL")
    def test_java_fqn(self):
        e=self.custom("public class A { example.workshop.B b; }")
        self.assertEqual(e["relations"][0]["origins"][0]["kind"],"qualified_reference")
    def test_java_static_wildcard(self):
        e=self.custom("import static example.workshop.B.*; public class A {}")
        self.assertEqual(e["relations"][0]["to"],"Workshop")
    def test_java_unmapped_no_coverage(self):
        e=self.custom("public class A {}",{"C.java":"package unknown; class C {}"})
        self.assertEqual(e["covered_modes"],[])
    def test_java_bad_source(self):
        with self.assertRaises(SpecError): self.custom("/* broken")
    def test_java_partial_binding(self):
        e=json.loads(render("java_scanner",self.m,{"source_roots":[str(EX/"java/src/main/java")],"packages":{"Reception":"example.reception"}})["evidence.json"])
        self.assertEqual(e["covered_modes"],[])
        self.assertEqual(e["missing_components"],["Workshop"])
    def test_python_actual_pass(self):
        e=json.loads(render("python_imports",self.m,{"source_root":str(EX/"code"),"packages":self.packages})["evidence.json"])
        self.assertEqual(verify(self.m,e)["results"]["ClosedDependencies"]["status"],"PASS")
    def test_python_actual_fail(self):
        e=json.loads(render("python_imports",self.m,{"source_root":str(EX/"code_violation"),"packages":self.packages})["evidence.json"])
        self.assertEqual(verify(self.m,e)["results"]["ClosedDependencies"]["status"],"FAIL")
    def test_cli_dependency_gate(self):
        with redirect_stdout(StringIO()):
            cp=main(["verify",str(EX/"architecture/system.arch"),"--plugin","java_scanner","--config",str(EX/"plugins.toml"),"--rule","ClosedDependencies","--rule","NoCycles","--rule","ReceptionDependency","--rule","WorkshopIndependent"])
        self.assertEqual(cp,0)
    def test_cli_gate_fails(self):
        with redirect_stdout(StringIO()):
            cp=main(["verify",str(EX/"architecture/system.arch"),"--plugin","java_scanner","--config",str(EX/"violation-plugins.toml"),"--rule","ClosedDependencies"])
        self.assertEqual(cp,1)
