import copy,json,tempfile,unittest
from pathlib import Path
from archspec import compile_file,canonical,verify,SpecError
from archspec.plugins import render
from archspec.plugins.diff import compare
from archspec.__main__ import main

EXAMPLE=Path(__file__).resolve().parents[1]/"examples/vehicle"
BASE="""SYSTEM Demo
COMPONENT A KIND module
COMPONENT B KIND module
RELATION ab FROM A TO B VIA dependency
OPERATION B.Run
RULE Closed CLOSED DEPENDENCIES
RULE Required REQUIRE RELATION ab
RULE NoBack FORBID FROM B TO A VIA dependency
RULE NoCycle ACYCLIC DEPENDENCIES
"""
class CoreTests(unittest.TestCase):
    def model(self,s=BASE,files=None):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"system.arch"; p.write_text(s)
            for k,v in (files or {}).items():
                f=Path(d)/k; f.parent.mkdir(parents=True,exist_ok=True); f.write_text(v)
            return compile_file(p)
    def bad(self,s,pattern,files=None):
        with self.assertRaisesRegex(SpecError,pattern): self.model(s,files)
    def test_base(self): self.assertEqual(self.model()["system"],"Demo")
    def test_example(self): self.assertEqual(len(compile_file(EXAMPLE/"architecture/system.arch")["components"]),4)
    def test_deterministic_import_order(self):
        files={"a.arch":"COMPONENT A KIND module","b.arch":"COMPONENT B KIND module"}
        self.assertEqual(canonical(self.model('SYSTEM S\nIMPORT "a.arch"\nIMPORT "b.arch"',files)),canonical(self.model('SYSTEM S\nIMPORT "b.arch"\nIMPORT "a.arch"',files)))
    def test_split_equals_single(self):
        self.assertEqual(canonical(self.model(BASE)),canonical(self.model('SYSTEM Demo\nIMPORT "nested/model.arch"',{"nested/model.arch":BASE.split("\n",1)[1]})))
    def test_diamond_import(self):
        self.assertEqual(len(self.model('SYSTEM S\nIMPORT "a.arch"\nIMPORT "b.arch"',{"a.arch":'IMPORT "c.arch"',"b.arch":'IMPORT "c.arch"',"c.arch":"COMPONENT A KIND module"})["components"]),1)
    def test_relative_nested(self):
        self.assertEqual(self.model('SYSTEM S\nIMPORT "sub/a.arch"',{"sub/a.arch":'IMPORT "../b.arch"',"b.arch":"COMPONENT A KIND module"})["system"],"S")
    def test_cycle(self): self.bad('SYSTEM S\nIMPORT "a.arch"',"import cycle",{"a.arch":'IMPORT "system.arch"'})
    def test_outside(self): self.bad('SYSTEM S\nIMPORT "../escape.arch"',"inside the root")
    def test_missing_import(self): self.bad('SYSTEM S\nIMPORT "missing.arch"',"cannot read")
    def test_import_in_flow(self): self.bad(BASE+'FLOW F\nIMPORT "a.arch"\nEND',"IMPORT cannot",{"a.arch":"COMPONENT C KIND module"})
    def test_fragment_system(self): self.bad(BASE+'IMPORT "x.arch"',"SYSTEM belongs",{"x.arch":"SYSTEM X"})
    def test_duplicate(self): self.bad(BASE+"COMPONENT A KIND module","duplicate components")
    def test_duplicate_relation(self): self.bad(BASE+"RELATION ab2 FROM A TO B VIA dependency","duplicate relation triple")
    def test_forward_ref(self): self.assertEqual(self.model("SYSTEM S\nRELATION r FROM A TO B VIA call\nCOMPONENT A KIND module\nCOMPONENT B KIND module")["relations"]["r"]["to"],"B")
    def test_unknown_ref_location(self): self.bad(BASE+'IMPORT "x.arch"',"x.arch:1: unknown components",{"x.arch":"RELATION x FROM A TO C VIA call"})
    def test_containment_cycle(self): self.bad("SYSTEM S\nCOMPONENT A KIND module WITHIN B\nCOMPONENT B KIND module WITHIN A","containment cycle")
    def test_unknown_kind(self): self.bad(BASE+"COMPONENT C KIND random","unknown component kind")
    def test_wrong_operation(self): self.bad(BASE+"OPERATION C.Run","unknown components")
    def test_flow(self): self.assertEqual(self.model(BASE+"RELATION c FROM A TO B VIA call\nFLOW F\nSTEP c CALL B.Run\nEND")["flows"]["F"][0]["operation"],"B.Run")
    def test_flow_wrong_target(self): self.bad(BASE+"OPERATION A.Run\nRELATION c FROM A TO B VIA call\nFLOW F\nSTEP c CALL A.Run\nEND","relation target")
    def test_flow_dependency(self): self.bad(BASE+"FLOW F\nSTEP ab\nEND","dependency is static")
    def test_empty_flow(self): self.bad(BASE+"FLOW F\nEND","empty FLOW")
    def test_open_flow(self): self.bad(BASE+"FLOW F\nSTEP ab","unclosed FLOW")
    def test_conflict(self): self.bad(BASE+"RULE Conflict FORBID FROM A TO B VIA dependency","FORBID contradicts")
    def test_declared_cycle(self): self.bad(BASE.replace("RULE NoBack FORBID FROM B TO A VIA dependency\n","")+"RELATION ba FROM B TO A VIA dependency","declared dependency cycle")
    def test_missing_pk(self): self.bad(BASE+"ENTITY E OWNER A\nFIELD E.id TYPE UUID","exactly one PK")
    def test_optional_pk(self): self.bad(BASE+"ENTITY E OWNER A\nFIELD E.id TYPE UUID PK OPTIONAL","PK cannot")
    def test_bad_link(self): self.bad(BASE+"ENTITY E OWNER A\nFIELD E.id TYPE UUID PK\nFIELD E.a TYPE STRING\nLINK E.a REFERENCES E.id","types must match")
    def test_store(self): self.bad(BASE+"ENTITY E OWNER A\nFIELD E.id TYPE UUID PK\nSTORE E IN B","must be database")
    def test_quality(self): self.assertEqual(self.model(BASE+"QUALITY Q TARGET B.Run METRIC ERROR_RATE_PCT < 1")["quality"]["Q"]["threshold"],1)
    def test_bad_quality(self): self.bad(BASE+"QUALITY Q TARGET B.Run METRIC ERROR_RATE_PCT < 101","invalid metric threshold")
    def test_nonfinite(self): self.bad(BASE+"QUALITY Q TARGET B.Run METRIC P95_LATENCY_MS < nan","invalid metric threshold")
    def test_decision(self): self.bad(BASE+'DECISION D BECAUSE "a" ENFORCED_BY Missing',"unknown rule/quality")
    def test_evidence_pass(self):
        r=verify(self.model(),{"covered_modes":["dependency"],"relations":[{"from":"A","to":"B","mode":"dependency"}]})
        self.assertTrue(all(x["status"]=="PASS" for x in r["results"].values()))
    def test_evidence_fail(self):
        r=verify(self.model(),{"covered_modes":["dependency"],"relations":[{"from":"B","to":"A","mode":"dependency"}]})
        self.assertEqual(r["results"]["NoBack"]["status"],"FAIL")
        self.assertEqual(r["results"]["Closed"]["status"],"FAIL")
        self.assertEqual(r["results"]["Required"]["status"],"FAIL")
    def test_evidence_cycle(self):
        r=verify(self.model(),{"relations":[{"from":"A","to":"B","mode":"dependency"},{"from":"B","to":"A","mode":"dependency"}]})
        self.assertEqual(r["results"]["NoCycle"]["status"],"FAIL")
    def test_evidence_unknown(self):
        r=verify(self.model(),{"relations":[]})
        self.assertTrue(all(x["status"]=="NOT_RUN" for x in r["results"].values()))
    def test_invalid_evidence(self):
        with self.assertRaises(SpecError): verify(self.model(),{"relations":[{"from":"A","to":"UNKNOWN","mode":"dependency"}]})

class PluginTests(unittest.TestCase):
    def setUp(self):
        import tomllib
        self.m=compile_file(EXAMPLE/"architecture/system.arch")
        self.config=tomllib.loads((EXAMPLE/"plugins.toml").read_text())
    def test_mermaid(self):
        sources=render("mermaid",self.m,{})
        self.assertIn("sequenceDiagram",sources["flow_VehicleAcceptance.mmd"])
        self.assertIn("Car",sources["data.mmd"])
    def test_likec4(self):
        s=render("likec4",self.m,{})["architecture.c4"]
        self.assertIn("c_ServiceApp.c_Reception -> c_ServiceApp.c_Workshop",s)
    def test_k6(self):
        s=render("k6",self.m,self.config["k6"])
        self.assertIn("p(95)<=200",s["IntakeLatency.js"])
        self.assertIn("rate<0.01",s["IntakeErrorRate.js"])
        self.assertIn("NOT_RUN",s["generation-report.json"])
    def test_k6_missing(self):
        s=render("k6",self.m,{})
        self.assertEqual(set(s),{"generation-report.json"})
    def test_k6_invalid(self):
        c=copy.deepcopy(self.config["k6"]); c["targets"]["Workshop.Accept"]["vus"]=0
        with self.assertRaises(SpecError): render("k6",self.m,c)
    def test_archunit(self):
        s=render("archunit",self.m,self.config["archunit"])
        self.assertIn('@javax.annotation.processing.Generated("ArchSpec")', s["ArchitectureConformanceTest.java"])
        self.assertIn("getDirectDependenciesFromSelf",s["ArchitectureConformanceTest.java"])
        self.assertIn("NOT_RUN",s["generation-report.json"])
        self.assertIn("not a static dependency rule",s["generation-report.json"])
    def test_archunit_missing_scope(self):
        s=render("archunit",self.m,{"packages":{"Workshop":"example.workshop"}})
        self.assertNotIn("ArchitectureConformanceTest.java",s)
    def test_archunit_overlap(self):
        with self.assertRaises(SpecError): render("archunit",self.m,{"packages":{"Workshop":"example","Reception":"example.reception"}})
    def test_plugin_unknown(self):
        with self.assertRaises(SpecError): render("not-present",self.m,{})
    def test_no_mutation(self):
        old=canonical(self.m)
        for name in ("mermaid","k6","likec4","archunit"): render(name,self.m,self.config.get(name,{}))
        self.assertEqual(old,canonical(self.m))
    def test_diff(self):
        n=copy.deepcopy(self.m); n["quality"]["IntakeLatency"]["threshold"]=100
        self.assertEqual(compare(self.m,n)["changes"][0]["id"],"IntakeLatency")
    def test_diff_unchanged(self): self.assertEqual(compare(self.m,copy.deepcopy(self.m))["changes"],[])
    def test_cli_generate(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(main(["generate",str(EXAMPLE/"architecture/system.arch"),"--plugin","mermaid","--out",d]),0)
            self.assertTrue((Path(d)/"mermaid/architecture.mmd").exists())

if __name__=="__main__": unittest.main()
