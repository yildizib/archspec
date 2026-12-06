import json,tempfile,unittest
from pathlib import Path
from archspec import compile_file,SpecError
from archspec.plugins import render
from archspec.plugins.mermaid_erd_import import convert

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/"examples/erd-import"
BASE="""erDiagram
    Parent ||--o{ Child : has
    Parent {
        uuid id PK
        varchar(20) code UK
    }
    Child {
        uuid id PK
        uuid parentId FK
    }
"""
class ErImportTests(unittest.TestCase):
    def setUp(self):
        self.model=compile_file(EX/"system.arch")
        self.cfg={"owner":"Workshop","store":"Database"}
    def convert(self,s=BASE,**cfg): return convert(s,self.model,{**self.cfg,**cfg})
    def test_valid_fragment(self):
        out=self.convert()
        self.assertIn("LINK Child.parentId REFERENCES Parent.id",out["imported.arch"])
        self.assertIn("FIELD Parent.code TYPE STRING UNIQUE",out["imported.arch"])
        self.assertIn("STORE Child IN Database",out["imported.arch"])
        self.assertIn("WITH_WARNINGS",json.loads(out["import-report.json"])["status"])
    def test_optional_relationship(self):
        r=self.convert(BASE.replace("||--","|o--"))
        self.assertIn("FIELD Child.parentId TYPE UUID OPTIONAL",r["imported.arch"])
    def test_reverse_relationship(self):
        r=self.convert(BASE.replace("Parent ||--o{ Child : has","Child }o--|| Parent : belongs"))
        self.assertIn("LINK Child.parentId REFERENCES Parent.id",r["imported.arch"])
    def test_one_to_one(self):
        r=self.convert(BASE.replace("||--o{","||--o|"))
        self.assertIn("FIELD Child.parentId TYPE UUID UNIQUE",r["imported.arch"])
    def test_many_to_many_rejected(self):
        with self.assertRaisesRegex(SpecError,"many-to-many"): self.convert(BASE.replace("||--o{","}o--o{"))
    def test_ambiguous_key_rejected(self):
        with self.assertRaisesRegex(SpecError,"unique FK mapping"):
            self.convert(BASE.replace("uuid parentId FK","uuid parentId FK\n        uuid otherId FK"))
    def test_explicit_non_pk_reference(self):
        s=BASE.replace("uuid parentId FK","string parentId FK")
        r=self.convert(s,links={"Child.parentId":"Parent.code"})
        self.assertIn("LINK Child.parentId REFERENCES Parent.code",r["imported.arch"])
    def test_no_implicit_fk(self):
        with self.assertRaisesRegex(SpecError,"unique FK mapping"): self.convert(BASE.replace("parentId FK","parentId"))
    def test_explicit_without_fk_flag(self):
        r=self.convert(BASE.replace("parentId FK","parentId"),links={"Child.parentId":"Parent.id"})
        self.assertIn("LINK Child.parentId REFERENCES Parent.id",r["imported.arch"])
    def test_unknown_type(self):
        with self.assertRaisesRegex(SpecError,"unsupported type"): self.convert(BASE.replace("varchar(20)","custom"))
        r=self.convert(BASE.replace("varchar(20)","custom"),types={"custom":"STRING"})
        self.assertIn("TYPE STRING",r["imported.arch"])
    def test_composite_pk(self):
        with self.assertRaisesRegex(SpecError,"unique FK mapping"):
            self.convert(BASE.replace("code UK","code PK"))
    def test_dangling_fk(self):
        with self.assertRaisesRegex(SpecError,"unmapped FK"): self.convert(BASE.replace("    Parent ||--o{ Child : has\n",""))
    def test_wrong_store(self):
        with self.assertRaisesRegex(SpecError,"store must be"): self.convert(store="Workshop")
    def test_missing_owner(self):
        with self.assertRaisesRegex(SpecError,"owner component"): self.convert(owner="Unknown")
    def test_comments_alias_fence(self):
        source='```mermaid\n'+BASE.replace("Parent {",'Parent["Parents"] {').replace("uuid id PK","uuid id PK \"ID\"")+ '```\n'
        rep=json.loads(self.convert(source)["import-report.json"])
        self.assertEqual(rep["entities"]["Parent"]["alias"],"Parents")
        self.assertEqual(rep["entities"]["Parent"]["fields"]["id"]["comment"],"ID")
    def test_rename_hyphens(self):
        s=BASE.replace("Parent","PARENT-ENTITY").replace("parentId","parent-id")
        r=self.convert(s,entity_names={"PARENT-ENTITY":"Parent"},field_names={"Child.parent-id":"parentId"})
        self.assertIn("LINK Child.parentId REFERENCES Parent.id",r["imported.arch"])
    def test_conflicting_nullability(self):
        with self.assertRaisesRegex(SpecError,"nullable attribute contradicts"):
            self.convert(BASE.replace("uuid parentId FK","uuid? parentId FK"))
    def test_roundtrip_supported_export(self):
        # Generate actual Mermaid from an ArchSpec model, then re-import the ERD
        # into an empty architecture using explicit label inference and E_ stripping.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"system.arch"
            p.write_text((EX/"system.arch").read_text()+self.convert()["imported.arch"])
            original=compile_file(p)
        exported=render("mermaid",original,{})["data.mmd"]
        r=self.convert(exported,strip_export_prefix=True,infer_label_links=True)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"system.arch";p.write_text((EX/"system.arch").read_text()+r["imported.arch"])
            restored=compile_file(p)
        for key in ("entities","fields","links","stores"):
            self.assertEqual(original[key],restored[key])
    def test_parallel_links_require_labels(self):
        s=BASE.replace("Parent ||--o{ Child : has","Parent ||--o{ Child : parentId\n    Parent |o--o{ Child : otherId").replace("uuid parentId FK","uuid parentId FK\n        uuid otherId FK")
        with self.assertRaisesRegex(SpecError,"multiple relationships"): self.convert(s)
        r=self.convert(s,infer_label_links=True)
        self.assertIn("FIELD Child.otherId TYPE UUID OPTIONAL",r["imported.arch"])
        self.assertIn("LINK Child.otherId REFERENCES Parent.id",r["imported.arch"])
    def test_existing_entity_collision(self):
        m={**self.model,"entities":{"Parent":{}}}
        with self.assertRaisesRegex(SpecError,"existing entity"): convert(BASE,m,self.cfg)
    def test_plugin_integration(self):
        r=render("mermaid_erd_import",self.model,{**self.cfg,"source":str(EX/"vehicle.mmd")})
        self.assertIn("LINK VISIT.vin REFERENCES CAR.vin",r["imported.arch"])
        self.assertEqual(json.loads(r["import-report.json"])["entity_count"],2)
