import contextlib,io,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from archspec.__main__ import main
from archspec.skill_install import install,skill_files,InstallError,MANIFEST

class SkillInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"project with spaces";self.root.mkdir()
    def path(self,a):return self.root/{"codex":".agents","opencode":".opencode","claude":".claude"}[a]/"skills"/"archspec"
    def test_dry_run_writes_nothing(self):
        result=install(self.root,dry_run=True)
        self.assertEqual([x["action"] for x in result["results"]],["install"]*3)
        self.assertEqual(list(self.root.iterdir()),[])
    def test_all_agents(self):
        result=install(self.root)
        self.assertEqual([x["action"] for x in result["results"]],["installed"]*3)
        for a in ("codex","opencode","claude"):
            p=self.path(a)
            self.assertTrue((p/"SKILL.md").is_file())
            self.assertTrue((p/"references/language-reference.md").is_file())
            self.assertTrue((p/"assets/runtime/archspec/plugins/java_scanner/SourceScanner.java").is_file())
            self.assertTrue((p/"assets/runtime/archspec/plugins/java_scanner/gradle_model.init.gradle").is_file())
            self.assertTrue((p/MANIFEST).is_file())
    def test_selective(self):
        install(self.root,["claude"])
        self.assertTrue(self.path("claude").exists())
        self.assertFalse(self.path("codex").exists())
        self.assertFalse(self.path("opencode").exists())
    def test_repeat_noop(self):
        install(self.root)
        r=install(self.root)
        self.assertTrue(all(x["action"]=="unchanged" for x in r["results"]))
        self.assertFalse((self.root/".archspec").exists())
    def test_conflict_preflight_no_partial_install(self):
        p=self.path("claude");p.mkdir(parents=True);(p/"SKILL.md").write_text("custom")
        with self.assertRaisesRegex(InstallError,"customized or unmanaged"):install(self.root)
        self.assertEqual((p/"SKILL.md").read_text(),"custom")
        self.assertFalse(self.path("codex").exists())
        self.assertFalse(self.path("opencode").exists())
    def test_force_preserves_backup(self):
        p=self.path("codex");p.mkdir(parents=True);(p/"SKILL.md").write_text("custom")
        result=install(self.root,["codex"],force=True)
        backup=Path(result["results"][0]["backup"])
        self.assertEqual((backup/"SKILL.md").read_text(),"custom")
        self.assertIn("name: archspec",(p/"SKILL.md").read_text())
        self.assertTrue(backup.is_relative_to(self.root/".archspec/skill-backups"))
    def test_clean_managed_upgrade(self):
        real=skill_files()
        with patch("archspec.skill_install.skill_files",return_value={**real,"SKILL.md":b"old installed version"}):
            install(self.root,["codex"])
        result=install(self.root,["codex"])
        self.assertEqual(result["results"][0]["action"],"updated")
        self.assertEqual((Path(result["results"][0]["backup"])/"SKILL.md").read_bytes(),b"old installed version")
    def test_customized_managed_rejected(self):
        install(self.root,["codex"])
        (self.path("codex")/"SKILL.md").write_text("edited by user")
        with self.assertRaisesRegex(InstallError,"customized"):install(self.root,["codex"])
    def test_symlink_rejected(self):
        outside=Path(self.temp.name)/"outside";outside.mkdir()
        (self.root/".agents").symlink_to(outside,target_is_directory=True)
        with self.assertRaisesRegex(InstallError,"symlink"):install(self.root,["codex"])
        self.assertEqual(list(outside.iterdir()),[])
    def test_invalid_project(self):
        with self.assertRaisesRegex(InstallError,"does not exist"):install(self.root/"missing")
    def test_cli(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(main(["skills","install","--project",str(self.root),"--agent","opencode"]),0)
        self.assertEqual(json.loads(buf.getvalue())["results"][0]["agent"],"opencode")
    def test_bundled_runtime_cli_and_reinstall(self):
        install(self.root,["codex"])
        src=self.root/"demo.arch";src.write_text("SYSTEM Example\nCOMPONENT App KIND service\n")
        launcher=self.path("codex")/"assets/runtime/run.py"
        proc=subprocess.run([sys.executable,str(launcher),"validate",str(src)],cwd=self.root,capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertIn("Valid ArchSpec",proc.stdout)
        self.assertEqual(install(self.root,["codex"])["results"][0]["action"],"unchanged")
