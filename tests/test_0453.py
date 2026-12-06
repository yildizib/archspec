import json,tempfile,unittest,hashlib
from pathlib import Path
from archspec import compile_file,SpecError
from archspec.plugins import render
from archspec.plugins.likec4_import import convert as like
from archspec.plugins.sql_ddl_import import convert as ddl
from archspec.plugins.mermaid_erd_import import convert as erd

BASE=Path(__file__).resolve().parents[1]/"examples/erd-import/system.arch"
class ImporterP1Tests(unittest.TestCase):
    def setUp(self):
        self.base=compile_file(BASE)
        self.cfg={"dialect":"postgresql","owner":"Workshop","store":"Database","script_mode":"migration"}
    def model(self,result):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"root.arch";p.write_text(result["imported.arch"]);return compile_file(p)
    def test_extend_forward_chain(self):
        s="""model {
  extend app.api {
    module worker
  }
}
model {
  extend app {
    service api {
      summary 'summary'
    }
  }
}
model {
  system app
  app.api -> app.api.worker
}
"""
        m=self.model(like(s,None,{"system":"X","default_mode":"call"}))
        self.assertEqual(m["components"]["worker"]["parent"],"api")
        self.assertEqual(m["components"]["api"]["parent"],"app")
        self.assertEqual(len(m["relations"]),1)
    def test_extend_unresolved(self):
        with self.assertRaisesRegex(SpecError,"unresolved.*extend"):like("model {\n system app\n extend missing {\n module worker\n }\n}",None,{"system":"X"})
    def test_extend_duplicate(self):
        with self.assertRaisesRegex(SpecError,"duplicate element"):like("model {\n system app {\n module x\n }\n extend app {\n module x\n }\n}",None,{"system":"X"})
    def test_extend_files_and_notes(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a.c4";b=Path(d)/"b.c4"
            a.write_text("model {\n extend app {\n note info\n service api\n info -> api\n }\n}")
            b.write_text("model {\n system app\n}")
            r=render("likec4_import",self.base,{"sources":[str(a),str(b)],"note_kinds":["note"],"default_mode":"call"})
            self.assertIn("COMPONENT api KIND service WITHIN app",r["imported.arch"])
            self.assertNotIn("COMPONENT info",r["imported.arch"])
            self.assertEqual(json.loads(r["import-report.json"])["source_files"],[str(a),str(b)])
    def test_structural_erd(self):
        s="erDiagram\n CUSTOMER ||--o{ ORDERS : places\n ORDERS }o--o{ PRODUCT : includes\n"
        result=erd(s,self.base,{"mode":"structural"})
        self.assertNotIn("imported.arch",result)
        d=json.loads(result["structural-draft.json"])
        self.assertEqual(len(d["entities"]),3);self.assertEqual(len(d["relationships"]),2)
        self.assertEqual(d["relationships"][0]["right_card"],"o{")
        self.assertFalse(d["complete"])
        with self.assertRaises(SpecError):erd(s,self.base,{})
    def test_structural_keeps_actual_fields(self):
        d=json.loads(erd("erDiagram\n A {\n int id PK\n }\n A ||--o{ B : has\n",self.base,{"mode":"structural"})["structural-draft.json"])
        self.assertEqual(d["missing_primary_keys"],["B"])
        self.assertEqual(d["entities"]["A"]["fields"]["id"]["flags"],["PK"])
    def test_migration_order_and_constraints(self):
        s="""CREATE TABLE t(id int PRIMARY KEY, code uuid CONSTRAINT uq UNIQUE, temp text);
ALTER TABLE t ADD COLUMN version int NOT NULL DEFAULT 0, ADD COLUMN nullable text;
ALTER TABLE t DROP CONSTRAINT uq;
ALTER TABLE t ALTER COLUMN code TYPE varchar(40) USING code::varchar(40);
ALTER TABLE t ALTER COLUMN nullable SET NOT NULL, ALTER COLUMN version DROP DEFAULT;
ALTER TABLE t DROP COLUMN temp;
ALTER TABLE t ADD CONSTRAINT uq2 UNIQUE(code);
"""
        r=ddl(s,self.base,self.cfg)
        self.assertIn("FIELD t.code TYPE STRING UNIQUE OPTIONAL",r["imported.arch"])
        self.assertIn("FIELD t.nullable TYPE STRING\n",r["imported.arch"])
        self.assertNotIn("FIELD t.temp",r["imported.arch"])
    def test_partial_index_not_unique(self):
        r=ddl("CREATE TABLE t(id int PRIMARY KEY,x text); CREATE UNIQUE INDEX ix ON t(x) WHERE x IS NOT NULL;",self.base,self.cfg)
        self.assertNotIn("TYPE STRING UNIQUE",r["imported.arch"])
        self.assertIn("partial UNIQUE INDEX",r["import-report.json"])
    def test_drop_named_fk(self):
        r=ddl("CREATE TABLE p(id int PRIMARY KEY); CREATE TABLE t(id int PRIMARY KEY,pid int, CONSTRAINT fk FOREIGN KEY(pid) REFERENCES p(id)); ALTER TABLE t DROP CONSTRAINT fk; ALTER TABLE t DROP COLUMN pid;",self.base,self.cfg)
        self.assertNotIn("LINK",r["imported.arch"]);self.assertNotIn("t.pid",r["imported.arch"])
    def test_procedural_and_unknown_rejected(self):
        for s in ["DO $$ BEGIN ALTER TABLE t ADD COLUMN y int; END $$;","ALTER TABLE t DROP CONSTRAINT missing;","ALTER TABLE t DROP COLUMN id;"]:
            with self.subTest(s=s),self.assertRaises(SpecError):
                ddl("CREATE TABLE t(id int PRIMARY KEY);"+s,self.base,self.cfg)
    def test_ordered_sources_and_reviewed_projection(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"V1.sql";g=Path(d)/"V2.sql";p=Path(d)/"review.sql"
            f.write_text("CREATE TABLE t(id int PRIMARY KEY)")
            g.write_text("DO $$ BEGIN ALTER TABLE t ADD COLUMN x int; END $$;")
            p.write_text("ALTER TABLE t ADD COLUMN x int;")
            c={**self.cfg,"sources":[str(f),str(g)]}
            with self.assertRaises(SpecError):render("sql_ddl_import",self.base,c)
            c["reviewed_projections"]={str(g):{"sha256":hashlib.sha256(g.read_bytes()).hexdigest(),"projection":str(p)}}
            r=render("sql_ddl_import",self.base,c)
            self.assertEqual(json.loads(r["import-report.json"])["status"],"REVIEWED_PROJECTION")
            self.assertIn("FIELD t.x TYPE INT OPTIONAL",r["imported.arch"])
            g.write_text("changed")
            with self.assertRaisesRegex(SpecError,"SHA-256"):render("sql_ddl_import",self.base,c)
