import json,shutil,subprocess,tempfile,unittest
from pathlib import Path
from archspec.core import compile_file,SpecError
from archspec.plugins.java_scanner import translate_unicode,tokens,generate
from archspec.plugins.java_compiler import compilation_profile
BASE="SYSTEM Demo\nCOMPONENT A KIND module\nCOMPONENT B KIND module\nRELATION ab FROM A TO B VIA dependency\n"
class Java452(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        p=self.root/"db.arch";p.write_text(BASE);self.model=compile_file(p)
        self.a=self.root/"a";self.b=self.root/"b";self.a.mkdir();self.b.mkdir()
        self.af=self.a/"A.java";self.bf=self.b/"B.java"
        self.af.write_text("package a; public class A { b.B dep; }");self.bf.write_text("package b; public class B {}")
        self.cfg={"source_roots":[str(self.root)],"packages":{"A":"a","B":"b"}}
    def ev(self,**kwargs):return json.loads(generate(self.model,{**self.cfg,**kwargs})["evidence.json"])
    def test_unicode_translation_eligibility(self):
        self.assertEqual(translate_unicode(r"\u0061","x"),"a")
        self.assertEqual(translate_unicode(r"\\u0061","x"),r"\\u0061")
        self.assertEqual(translate_unicode(r"\uuuu0061","x"),"a")
        self.assertEqual(translate_unicode(r"\u005cu0061","x"),r"\u0061")
        self.assertEqual(translate_unicode(r"\u005c\u0061","x"),"\\a")
        with self.assertRaisesRegex(SpecError,"malformed"):translate_unicode(r"\u00z1","x")
    def test_unicode_comment_preprocessing(self):
        self.af.write_text(r"package a; // \u000a import b.B; public class A { B b; }")
        e=self.ev(backend="lexical");self.assertEqual(e["covered_modes"],["dependency"]);self.assertEqual(len(e["relations"]),1)
    def test_unicode_literal_not_edge(self):
        self.af.write_text(r'package a; public class A { String s="\u0062.B"; }')
        self.assertEqual(self.ev(backend="lexical")["relations"],[])
    def test_source_target_not_release(self):
        p=self.root/"pom.xml";p.write_text("<project><properties><maven.compiler.source>1.8</maven.compiler.source><maven.compiler.target>1.8</maven.compiler.target></properties></project>")
        profile,origin=compilation_profile({"project_dir":str(self.root)})
        self.assertEqual(profile,{"release":None,"source":8,"target":8});self.assertEqual(origin,"pom.xml")
        with self.assertRaises(SpecError):compilation_profile({"release":8,"source":8})
    def test_real_profile_semantics(self):
        if not shutil.which("javac"):self.skipTest("full JDK needed")
        self.af.write_text("package a; public class A { Object x=java.util.List.of(1); b.B dep; }")
        e=self.ev(backend="compiler",release=8);self.assertTrue(e["compiler_errors"]);self.assertFalse(e["covered_modes"])
        e=self.ev(backend="compiler",source=8,target=8);self.assertFalse(e["compiler_errors"]);self.assertEqual(e["covered_modes"],["dependency"])
    def test_jpms_directives(self):
        if not shutil.which("javac"):self.skipTest("full JDK needed")
        (self.root/"module-info.java").write_text("module demo { requires java.logging; exports a; opens b; uses b.B; }")
        e=self.ev(backend="compiler",release=11,jpms_modules={"A":"demo"})
        self.assertEqual(e["scanned_files"],3);self.assertEqual(e["covered_modes"],["dependency"])
        self.assertEqual({x["kind"] for x in e["jpms_modules"][0]["directives"]},{"requires","exports","opens","uses"})
    def test_multiple_jpms_descriptors_rejected(self):
        (self.a/"module-info.java").write_text("module a {}");(self.b/"module-info.java").write_text("module b {}")
        with self.assertRaisesRegex(SpecError,"multiple JPMS"):self.ev(backend="compiler")
    def test_lexical_cache_invalidation(self):
        c=str(self.root/"cache")
        a=self.ev(backend="lexical",cache_dir=c);b=self.ev(backend="lexical",cache_dir=c)
        self.assertFalse(a["cache"]["hit"]);self.assertTrue(b["cache"]["hit"])
        self.af.write_text("package a; public class A {}")
        d=self.ev(backend="lexical",cache_dir=c);self.assertFalse(d["cache"]["hit"]);self.assertFalse(d["relations"])
    def test_compiler_cache_classpath_change(self):
        if not shutil.which("javac"):self.skipTest("full JDK needed")
        c=str(self.root/"cache");cp=self.root/"cp";cp.mkdir()
        cfg={"backend":"compiler","cache_dir":c,"classpath":[str(cp)],"release":11}
        a=self.ev(**cfg);b=self.ev(**cfg);self.assertFalse(a["cache"]["hit"]);self.assertTrue(b["cache"]["hit"])
        (cp/"marker").write_text("changed");d=self.ev(**cfg);self.assertFalse(d["cache"]["hit"])
    def test_cache_errors_not_reused(self):
        if not shutil.which("javac"):self.skipTest("full JDK needed")
        self.af.write_text("package a; public class A { Missing x; }");c=str(self.root/"cache")
        a=self.ev(backend="compiler",cache_dir=c);b=self.ev(backend="compiler",cache_dir=c)
        self.assertFalse(a["cache"]["stored"]);self.assertFalse(b["cache"]["hit"]);self.assertFalse(b["covered_modes"])
    def test_module_manifest_cache(self):
        javac=shutil.which("javac")
        if not javac:self.skipTest("full JDK needed")
        cp=self.root/"compiled";cp.mkdir()
        subprocess.run([javac,"-d",str(cp),str(self.bf)],check=True)
        p=self.root/"modules.json";p.write_text(json.dumps({"project_dir":str(self.root),"modules":[{"id":"B","directory":".","source_roots":["b"],"classpath":[],"release":11},{"id":"A","directory":".","source_roots":["a"],"classpath":["compiled"],"release":11}]}))
        cfg={"build_model":str(p),"packages":{"A":"a","B":"b"},"cache_dir":str(self.root/"cache")}
        def go():return json.loads(generate(self.model,cfg)["evidence.json"])
        a=go();b=go();self.assertEqual(a["covered_modes"],["dependency"]);self.assertTrue(all(x["cache"]["hit"] for x in b["modules"]))
        self.af.write_text("package a; public class A { b.B changed; }")
        d=go();self.assertEqual({x["id"]:x["cache"]["hit"] for x in d["modules"]},{"B":True,"A":False})
    def test_jpms_module_manifest_real(self):
        javac=shutil.which("javac")
        if not javac:self.skipTest("full JDK needed")
        ad=self.a/"module-info.java";bd=self.b/"module-info.java";ad.write_text("module demo.a { requires demo.b; exports a; }");bd.write_text("module demo.b { exports b; }")
        cp=self.root/"compiled";cp.mkdir();subprocess.run([javac,"-d",str(cp),str(self.bf),str(bd)],check=True)
        p=self.root/"modules.json";p.write_text(json.dumps({"project_dir":str(self.root),"modules":[{"id":"B","directory":".","source_roots":["b"],"classpath":[],"release":11},{"id":"A","directory":".","source_roots":["a"],"classpath":["compiled"],"release":11}]}))
        e=json.loads(generate(self.model,{"build_model":str(p),"packages":{"A":"a","B":"b"},"jpms_modules":{"A":"demo.a","B":"demo.b"}})["evidence.json"])
        self.assertEqual(e["covered_modes"],["dependency"]);self.assertEqual(e["scanned_files"],4)
        self.assertEqual(len(e["jpms_modules"]),2);self.assertTrue(any("JPMS requires" in o["reference"] for o in e["relations"][0]["origins"]))
