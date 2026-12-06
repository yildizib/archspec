import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from archspec import compile_file,verify,SpecError
from archspec.plugins import render
from archspec.plugins import java_build

ROOT=Path(__file__).resolve().parents[1]
MODEL=ROOT/"examples/vehicle/architecture/system.arch"
PACKAGES={"Reception":"example.reception","Workshop":"example.workshop"}

class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.model=compile_file(MODEL)
        for module,pkg,cls,code in [
            ("reception","reception","Intake","package example.reception; public class Intake { public example.workshop.Service service(){ return new example.workshop.Service(); } }"),
            ("workshop","workshop","Service","package example.workshop; public class Service {}")]:
            p=self.root/module/"src/main/java/example"/pkg
            p.mkdir(parents=True); (p/f"{cls}.java").write_text(code)
            (self.root/module/"pom.xml").touch()
        (self.root/"pom.xml").touch(); (self.root/"settings.gradle").touch()
        self.output=self.root/"classes"; self.output.mkdir()
    def config(self,kind,**kw):
        return {"build":kind,"project_dir":str(self.root),"build_executable":"fake-build-tool","packages":PACKAGES,**kw}
    def compile_workshop(self):
        if not shutil.which("java"): self.skipTest("JDK unavailable")
        # Real classpath dependency; compile via JDK API (no standalone javac needed).
        helper=self.root/"Compile.java"
        helper.write_text('import javax.tools.ToolProvider; class Compile { public static void main(String[] args){ var c=ToolProvider.getSystemJavaCompiler(); if(c==null) System.exit(2); System.exit(c.run(null,null,null,"-d",args[0],args[1])); }}')
        p=subprocess.run(["java",str(helper),str(self.output),str(next((self.root/"workshop").rglob("Service.java")))],capture_output=True,text=True)
        if p.returncode: self.fail("JDK compiler setup failed: "+p.stderr)
    def mock_maven(self,cmd,root,timeout):
        if "install" in cmd: return
        pom=Path(cmd[cmd.index("-f")+1])
        module=pom.parent.name
        if "help:effective-pom" in cmd:
            out=Path(next(x.split("=",1)[1] for x in cmd if x.startswith("-Doutput=")))
            data=('<project xmlns="http://maven.apache.org/POM/4.0.0"><packaging>pom</packaging><modules><module>workshop</module><module>reception</module></modules></project>' if pom.parent==self.root else
                  f'<project xmlns="http://maven.apache.org/POM/4.0.0"><build><sourceDirectory>{pom.parent}/src/main/java</sourceDirectory></build></project>')
            out.write_text(data)
        elif "dependency:build-classpath" in cmd:
            out=Path(next(x.split("=",1)[1] for x in cmd if x.startswith("-Dmdep.outputFile=")))
            out.write_text(str(self.output) if module=="reception" else "")
        else: raise AssertionError(cmd)
    def mock_gradle(self,cmd,root,timeout):
        out=Path(next(x.split("=",1)[1] for x in cmd if x.startswith("-Darchspec.model.output=")))
        modules=[]
        for name in ("workshop","reception"):
            folder=self.root/name/"src/main/java"
            modules.append({"id":":"+name,"directory":str(self.root/name),"source_roots":[str(folder)],"source_files":[str(x) for x in folder.rglob("*.java")],"classpath":[str(self.output)] if name=="reception" else []})
        out.write_text(json.dumps({"modules":modules,"skipped":[":"]}))
    def test_auto_ambiguity(self):
        with self.assertRaisesRegex(SpecError,"exactly one"): java_build.resolve(self.config("auto"))
    def test_maven_module_classpaths(self):
        with patch.object(java_build,"_run",side_effect=self.mock_maven) as run:
            b=java_build.resolve(self.config("maven",offline=True,build_args=["-Pprod"]))
        self.assertEqual(len(b["modules"]),2)
        self.assertEqual(b["modules"][0]["classpath"],[])
        self.assertEqual(b["modules"][1]["classpath"],[str(self.output)])
        self.assertTrue(all("-o" in x.args[0] and "-Pprod" in x.args[0] for x in run.call_args_list))
    def test_maven_prepare_opt_in(self):
        with patch.object(java_build,"_run",side_effect=self.mock_maven) as run:
            java_build.resolve(self.config("maven",prepare=True))
        self.assertIn("install",run.call_args_list[0].args[0])
        self.assertIn("-Dmaven.test.skip=true",run.call_args_list[0].args[0])
    def test_gradle_model_and_flags(self):
        with patch.object(java_build,"_run",side_effect=self.mock_gradle) as run:
            b=java_build.resolve(self.config("gradle",offline=True))
        self.assertEqual(len(b["modules"]),2)
        self.assertIn("--offline",run.call_args.args[0])
        self.assertIn("-Darchspec.model.prepare=false",run.call_args.args[0])
        self.assertIn(":archspecResolveJavaModel",run.call_args.args[0])
    def test_missing_classpath_rejected(self):
        self.output.rmdir()
        with patch.object(java_build,"_run",side_effect=self.mock_gradle):
            with self.assertRaisesRegex(SpecError,"missing compile classpath"): java_build.resolve(self.config("gradle"))
    def test_conflicting_manual_inputs(self):
        with self.assertRaisesRegex(SpecError,"derives source/classpath"):
            render("java_scanner",self.model,self.config("maven",classpath=[]))
    def test_lexical_build_rejected(self):
        with self.assertRaisesRegex(SpecError,"compiler backend"):
            render("java_scanner",self.model,self.config("gradle",backend="lexical"))
    def test_actual_jdk_maven_resolution_chain(self):
        self.compile_workshop()
        with patch.object(java_build,"_run",side_effect=self.mock_maven):
            out=render("java_scanner",self.model,self.config("maven"))
        ev=json.loads(out["evidence.json"])
        self.assertEqual(ev["covered_modes"],["dependency"])
        self.assertEqual(len(ev["modules"]),2)
        self.assertEqual(verify(self.model,ev)["results"]["ReceptionDependency"]["status"],"PASS")
        self.assertEqual(ev["relations"][0]["origins"][0]["module"],"reception")
    def test_actual_jdk_gradle_resolution_chain(self):
        self.compile_workshop()
        with patch.object(java_build,"_run",side_effect=self.mock_gradle):
            out=render("java_scanner",self.model,self.config("gradle"))
        ev=json.loads(out["evidence.json"])
        self.assertEqual(ev["covered_modes"],["dependency"])
        self.assertEqual(verify(self.model,ev)["results"]["ClosedDependencies"]["status"],"PASS")
        self.assertEqual(ev["relations"][0]["origins"][0]["module"],":reception")
    def test_unresolved_reactor_does_not_pass(self):
        # Classpath directory exists but lacks Workshop.class.
        with patch.object(java_build,"_run",side_effect=self.mock_gradle):
            ev=json.loads(render("java_scanner",self.model,self.config("gradle"))["evidence.json"])
        self.assertTrue(ev["compiler_errors"])
        self.assertEqual(ev["covered_modes"],[])
        self.assertEqual(verify(self.model,ev)["results"]["ClosedDependencies"]["status"],"NOT_RUN")
    def test_gradle_excluded_source_not_scanned(self):
        p=self.root/"reception/src/main/java/example/reception/Excluded.java"
        p.write_text("not valid Java")
        self.compile_workshop()
        def fake(cmd,root,timeout):
            self.mock_gradle(cmd,root,timeout)
            output=Path(next(x.split("=",1)[1] for x in cmd if x.startswith("-Darchspec.model.output=")))
            data=json.loads(output.read_text())
            for m in data["modules"]: m["source_files"]=[x for x in m["source_files"] if not x.endswith("Excluded.java")]
            output.write_text(json.dumps(data))
        with patch.object(java_build,"_run",side_effect=fake):
            ev=json.loads(render("java_scanner",self.model,self.config("gradle"))["evidence.json"])
        self.assertEqual(ev["covered_modes"],["dependency"])
        self.assertEqual(ev["scanned_files"],2)
