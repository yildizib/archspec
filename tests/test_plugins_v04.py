import json,os,shutil,tempfile,tomllib,unittest
from pathlib import Path
from html.parser import HTMLParser
from archspec import compile_file,verify,SpecError,canonical
from archspec.plugins import render

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/"examples/vehicle"
SELF=ROOT/"examples/self"
PACKAGES={"Reception":"example.reception","Workshop":"example.workshop"}

class HTMLProbe(HTMLParser):
    def __init__(self): super().__init__(); self.tags=[]
    def handle_starttag(self,tag,attrs): self.tags.append(tag)

def scan(m,roots):
    return json.loads(render("java_scanner",m,{"backend":"compiler","source_roots":[str(r) for r in roots],"packages":PACKAGES})["evidence.json"])

@unittest.skipUnless(shutil.which("java"),"JDK required for compiler-mode integration tests")
class CompilerScannerTests(unittest.TestCase):
    def setUp(self): self.m=compile_file(EX/"architecture/system.arch")
    def test_real_pass(self):
        e=scan(self.m,[EX/"java/src/main/java"])
        self.assertEqual(e["backend"],"jdk-compiler")
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertEqual(e["compiler_errors"],[])
        self.assertEqual(verify(self.m,e)["results"]["ClosedDependencies"]["status"],"PASS")
        self.assertTrue(all(x["line"]>0 and x["column"]>0 for x in e["relations"][0]["origins"]))
    def test_real_violation(self):
        e=scan(self.m,[EX/"java_violation/src/main/java"])
        r=verify(self.m,e)
        self.assertEqual(r["results"]["NoCycles"]["status"],"FAIL")
        self.assertEqual(r["results"]["WorkshopIndependent"]["status"],"FAIL")
        self.assertEqual(r["results"]["ClosedDependencies"]["status"],"FAIL")
        self.assertEqual(r["comparison"]["unexpected"],[{"from":"Workshop","to":"Reception","mode":"dependency"}])
        origin=next(x for x in e["relations"] if x["from"]=="Workshop")["origins"][0]
        self.assertEqual(origin["file"],"example/workshop/Service.java")
        self.assertEqual(origin["line"],7)
    def custom(self,a,b,split=False,extra=None):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); aroot=p/"one"; broot=p/"two" if split else aroot
            aroot.mkdir(); broot.mkdir(exist_ok=True)
            (aroot/"A.java").write_text("package example.reception;\n"+a)
            (broot/"B.java").write_text("package example.workshop;\n"+b)
            for name,src in (extra or {}).items(): (broot/name).write_text(src)
            return scan(self.m,[aroot,broot] if split else [aroot])
    def test_unused_import_not_dependency(self):
        e=self.custom("import example.workshop.B; public class A {}","public class B {}")
        self.assertEqual(e["covered_modes"],["dependency"]); self.assertEqual(e["relations"],[])
        self.assertEqual(verify(self.m,e)["results"]["ReceptionDependency"]["status"],"FAIL")
    def test_type_member_generic_multi_root(self):
        e=self.custom("import example.workshop.B; import java.util.List; public class A implements B { List<B> values; public int f(){return B.CONSTANT;} }","public interface B { int CONSTANT=5; }",True)
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertTrue(any("B#CONSTANT" in x["reference"] for x in e["relations"][0]["origins"]))
        self.assertTrue(any(x["file"]=="root1/A.java" for x in e["relations"][0]["origins"]))
    def test_inferred_type_and_static_import(self):
        e=self.custom("import static example.workshop.B.make; public class A { void run(){ var b=make(); b.run(); } }","public class B { public static B make(){return new B();} public void run(){} }")
        self.assertEqual(e["covered_modes"],["dependency"])
        self.assertTrue(any("B#make" in x["reference"] for x in e["relations"][0]["origins"]))
    def test_source_errors_withhold_coverage(self):
        e=self.custom("public class A { MissingType field; }","public class B {}")
        self.assertTrue(e["compiler_errors"]); self.assertEqual(e["covered_modes"],[])
        self.assertEqual(verify(self.m,e)["results"]["ClosedDependencies"]["status"],"NOT_RUN")
    def test_unmapped_source_withholds_coverage(self):
        e=self.custom("public class A {}","public class B {}",extra={"Other.java":"package other; public class Other {}"})
        self.assertEqual(e["covered_modes"],[]); self.assertEqual(e["unmapped_files"],["Other.java"])
    def test_does_not_execute_target(self):
        e=self.custom("public class A { static { if(true) throw new RuntimeException(); } }","public class B {}")
        self.assertEqual(e["compiler_errors"],[]); self.assertEqual(e["covered_modes"],["dependency"])

class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.m=compile_file(EX/"architecture/system.arch")
        self.e=EX/"compiler-fail/java_scanner/evidence.json"
    def test_report_trust_scope_and_origins(self):
        out=render("html_report",self.m,{"evidence":str(self.e)})
        html=out["report.html"]; p=HTMLProbe(); p.feed(html)
        self.assertIn("Expected architecture",html); self.assertIn("Observed architecture",html)
        self.assertIn("Service.java:7",html); self.assertIn("FAIL",html); self.assertIn("NOT_RUN",html)
        self.assertIn("table",p.tags); self.assertNotIn("script",p.tags)
        if shutil.which("dot"): self.assertEqual(p.tags.count("svg"),2)
    def test_report_no_graphviz_fallback(self):
        out=render("html_report",self.m,{"evidence":str(self.e),"render_graphs":False})
        self.assertIn("Graph rendering unavailable",out["report.html"]); self.assertIn("expected.dot",out)
    def test_report_no_evidence_unknown(self):
        r=json.loads(render("html_report",self.m,{})["report.json"])
        self.assertEqual(len(r["comparison"]["unknown"]),3)
        self.assertTrue(all(x["status"]=="NOT_RUN" for x in r["results"].values()))
    def test_html_escaped_untrusted_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"e.json"
            p.write_text(json.dumps({"relations":[],"covered_modes":[],"scope":"<script>alert(1)</script>"}))
            h=render("html_report",self.m,{"evidence":str(p)})["report.html"]
            self.assertNotIn("<script>alert",h); self.assertIn("&lt;script&gt;",h)
    def test_ai_context_relevant(self):
        t=render("ai_context",self.m,{"component":"Workshop","evidence":str(self.e)})["Workshop.md"]
        self.assertIn("WorkshopIndependent",t); self.assertIn("unexpected: Workshop → Reception",t)
        self.assertIn("IntakeLatency",t); self.assertNotIn("NoReceptionDatabase",t)
        self.assertIn("VehicleAcceptance",t)
    def test_ai_context_invalid(self):
        with self.assertRaises(SpecError): render("ai_context",self.m,{"component":"Missing"})
    def test_baseline_comparison(self):
        path=EX/"architecture/system.arch"
        result=render("html_report",self.m,{"baseline":str(path)})
        self.assertIn("Previous → Expected",result["report.html"]); self.assertEqual(json.loads(result["changes.json"]),{"changes":[]})

class DogfoodTests(unittest.TestCase):
    def setUp(self):
        self.m=compile_file(SELF/"architecture/system.arch")
        self.bindings=tomllib.loads((SELF/"plugins.toml").read_text(encoding="utf-8"))["python_imports"]["packages"]
    def test_self_pass(self):
        e=json.loads(render("python_imports",self.m,{"source_root":str(ROOT),"packages":self.bindings})["evidence.json"])
        self.assertTrue(all(x["status"]=="PASS" for x in verify(self.m,e)["results"].values()))
    def test_core_plugin_mutation_detected(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"archspec"; shutil.copytree(ROOT/"archspec",dest,ignore=shutil.ignore_patterns("__pycache__"))
            core=dest/"core"/"__init__.py"; core.write_text(core.read_text()+"\nfrom ..plugins import render\n")
            e=json.loads(render("python_imports",self.m,{"source_root":d,"packages":self.bindings})["evidence.json"])
            r=verify(self.m,e)
            self.assertEqual(r["results"]["NoPluginInCore"]["status"],"FAIL")
            self.assertEqual(r["results"]["NoCycles"]["status"],"FAIL")
            self.assertEqual(r["results"]["ClosedDependencies"]["status"],"FAIL")

    def test_core_application_mutation_detected(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"archspec"; shutil.copytree(ROOT/"archspec",dest,ignore=shutil.ignore_patterns("__pycache__"))
            core=dest/"core"/"__init__.py"; core.write_text(core.read_text()+"\nfrom ..application import verification_report\n")
            e=json.loads(render("python_imports",self.m,{"source_root":d,"packages":self.bindings})["evidence.json"])
            r=verify(self.m,e)
            self.assertEqual(r["results"]["NoApplicationInCore"]["status"],"FAIL")
            self.assertEqual(r["results"]["NoCycles"]["status"],"FAIL")
            self.assertEqual(r["results"]["ClosedDependencies"]["status"],"FAIL")

if __name__=="__main__": unittest.main()
