import json,tempfile,unittest
from pathlib import Path
from archspec import compile_file,SpecError
from archspec.plugins import render
from archspec.plugins.likec4_import import convert as like
from archspec.plugins.sql_ddl_import import convert as ddl
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"examples/erd-import/system.arch"
class LikeTests(unittest.TestCase):
    def compile(self,s):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"root.arch";p.write_text(s);return compile_file(p)
    def test_example(self):
        import tomllib
        p=ROOT/"examples/likec4-import"
        c=tomllib.loads((p/"plugins.toml").read_text())["likec4_import"];c["system"]="VehicleService"
        result=like((p/"model.c4").read_text(),None,c)
        m=self.compile(result["imported.arch"])
        self.assertEqual(m["components"]["reception"]["parent"],"service")
        self.assertEqual(m["relations"]["rel_workshop_db_sql"]["mode"],"sql")
    def test_export_roundtrip(self):
        m=self.compile('SYSTEM X\nCOMPONENT Parent KIND container\nCOMPONENT Child KIND module WITHIN Parent DESCRIPTION "hello world"\nCOMPONENT Db KIND database\nRELATION access FROM Child TO Db VIA sql\n')
        exported=render("likec4",m,{})["architecture.c4"]
        restored=self.compile(like(exported,None,{"system":"X","archspec_export":True})["imported.arch"])
        self.assertEqual(m["components"],restored["components"]);self.assertEqual(m["relations"],restored["relations"])
    def test_unknown_mode(self):
        with self.assertRaisesRegex(SpecError,"mode undefined"):like('model {\na = actor\nb = service\na -> b\n}',None,{"system":"X"})
    def test_duplicate_local_ids(self):
        src='model {\na = container {\ncomponent = module\n}\nb = container {\ncomponent = module\n}\n}'
        with self.assertRaisesRegex(SpecError,"collision"):like(src,None,{"system":"X"})
        result=like(src,None,{"system":"X","component_names":{"a.component":"AComponent","b.component":"BComponent"}})
        self.assertIn("COMPONENT BComponent KIND module WITHIN b",result["imported.arch"])
    def test_unknown_kind(self):
        with self.assertRaisesRegex(SpecError,"unsupported element kind"):like('model {\na = person\n}',None,{"system":"X"})
    def test_invalid_endpoint(self):
        with self.assertRaisesRegex(SpecError,"unresolved"):like('model {\na = actor\na -> b\n}',None,{"system":"X","default_mode":"call"})
    def test_base_plugin(self):
        m=compile_file(BASE)
        result=like('model {\na = actor\nb = service\na -> b\n}',m,{"default_mode":"call"})
        self.assertNotIn("SYSTEM",result["imported.arch"])
    def test_bidirectional_rejected(self):
        with self.assertRaisesRegex(SpecError,"bidirectional"):like('model {\na = actor\nb = service\na <-> b\n}',None,{"system":"X","default_mode":"call"})
    def test_relative_this(self):
        r=like('model {\na = container {\nb = module\n-> b\n}\n}',None,{"system":"X","default_mode":"call"})
        self.assertIn("FROM a TO b",r["imported.arch"])

class DDLTests(unittest.TestCase):
    def setUp(self):self.m=compile_file(BASE)
    def run_ddl(self,s,d="postgresql",**c):return ddl(s,self.m,{"dialect":d,"owner":"Workshop","store":"Database",**c})
    def test_four_dialects_examples(self):
        for d in ("postgresql","mysql","mssql","oracle"):
            with self.subTest(d=d):
                result=self.run_ddl((ROOT/f"examples/sql-ddl-import/{d}.sql").read_text(),d)
                rep=json.loads(result["import-report.json"])
                self.assertEqual(len(rep["tables"]),2);self.assertEqual(len(rep["links"]),1)
                self.assertIn("LINK",result["imported.arch"]);self.assertIn("OPTIONAL",result["imported.arch"])
    def test_pk_nullable_and_unique(self):
        r=self.run_ddl("CREATE TABLE t(id int PRIMARY KEY, email varchar(50) UNIQUE NOT NULL, note text);")
        self.assertIn("FIELD t.email TYPE STRING UNIQUE",r["imported.arch"])
        self.assertIn("FIELD t.note TYPE STRING OPTIONAL",r["imported.arch"])
    def test_composite_pk(self):
        r=self.run_ddl("CREATE TABLE t(a int,b int,PRIMARY KEY(a,b));")
        self.assertIn("FIELD t.a TYPE INT PK",r["imported.arch"]);self.assertIn("FIELD t.b TYPE INT PK",r["imported.arch"])
    def test_missing_pk_rejected(self):
        with self.assertRaisesRegex(SpecError,"exactly one"):self.run_ddl("CREATE TABLE t(a int);")
    def test_missing_reference_rejected(self):
        with self.assertRaisesRegex(SpecError,"target ambiguous or missing"):self.run_ddl("CREATE TABLE t(id int PRIMARY KEY,a int REFERENCES x(id));")
    def test_alter_pk_fk(self):
        r=self.run_ddl("CREATE TABLE p(id int); ALTER TABLE p ADD PRIMARY KEY(id); CREATE TABLE c(id int PRIMARY KEY,pid int); ALTER TABLE c ADD FOREIGN KEY(pid) REFERENCES p(id);")
        self.assertIn("LINK c.pid REFERENCES p.id",r["imported.arch"])
    def test_default_null_not_null(self):
        r=self.run_ddl("CREATE TABLE p(id int PRIMARY KEY, a int DEFAULT NULL, b int DEFAULT 7 NOT NULL);")
        self.assertIn("FIELD p.a TYPE INT OPTIONAL",r["imported.arch"])
        self.assertIn("FIELD p.b TYPE INT\n",r["imported.arch"])
    def test_vendor_types(self):
        r=self.run_ddl("CREATE TABLE [T] ([Id] UNIQUEIDENTIFIER PRIMARY KEY, [D] DATETIME2 NOT NULL, [B] BIT NULL);","mssql")
        self.assertIn("TYPE UUID PK",r["imported.arch"]);self.assertIn("TYPE DATETIME",r["imported.arch"]);self.assertIn("TYPE BOOL OPTIONAL",r["imported.arch"])
    def test_sql_server_timestamp_rejected(self):
        with self.assertRaisesRegex(SpecError,"unsupported mssql type"):self.run_ddl("CREATE TABLE t(id int PRIMARY KEY,v timestamp NOT NULL);","mssql")
    def test_mssql_unknown_nullability(self):
        with self.assertRaisesRegex(SpecError,"unspecified nullability"):self.run_ddl("CREATE TABLE t(id int PRIMARY KEY,v int);","mssql")
        r=self.run_ddl("CREATE TABLE t(id int PRIMARY KEY,v int);","mssql",default_nullable=False)
        self.assertNotIn("OPTIONAL",r["imported.arch"])
    def test_mysql_inline_fk_rejected(self):
        with self.assertRaisesRegex(SpecError,"inline REFERENCES"):self.run_ddl("CREATE TABLE p(id int PRIMARY KEY);CREATE TABLE c(id int PRIMARY KEY,pid int REFERENCES p(id));","mysql")
    def test_oracle_case_and_number(self):
        r=self.run_ddl('CREATE TABLE car(id NUMBER(10) PRIMARY KEY, "Description" VARCHAR2(30));',"oracle")
        self.assertIn("ENTITY CAR",r["imported.arch"]);self.assertIn("FIELD CAR.ID TYPE DECIMAL PK",r["imported.arch"])
    def test_non_ddl_rejected(self):
        with self.assertRaisesRegex(SpecError,"only CREATE"):self.run_ddl("DROP TABLE foo;")
    def test_schema_collision(self):
        s="CREATE TABLE a.t (id int PRIMARY KEY); CREATE TABLE b.t (id int PRIMARY KEY);"
        with self.assertRaisesRegex(SpecError,"colliding"):self.run_ddl(s)
        r=self.run_ddl(s,entity_names={"a.t":"AT","b.t":"BT"})
        self.assertIn("ENTITY AT",r["imported.arch"]);self.assertIn("ENTITY BT",r["imported.arch"])
    def test_explicit_type(self):
        r=self.run_ddl("CREATE TABLE t(id int PRIMARY KEY, value custom_type);",types={"custom_type":"STRING"})
        self.assertIn("FIELD t.value TYPE STRING OPTIONAL",r["imported.arch"])
    def test_fk_unique_target(self):
        r=self.run_ddl("CREATE TABLE p(id int PRIMARY KEY,code varchar(10) UNIQUE);CREATE TABLE c(id int PRIMARY KEY,code varchar(10) REFERENCES p(code));")
        self.assertIn("LINK c.code REFERENCES p.code",r["imported.arch"])
    def test_incompatible_fk(self):
        with self.assertRaisesRegex(SpecError,"FK types differ"):self.run_ddl("CREATE TABLE p(id int PRIMARY KEY);CREATE TABLE c(id int PRIMARY KEY,code text REFERENCES p(id));")
    def test_quoted_rename(self):
        r=self.run_ddl('CREATE TABLE "Order Item" ("Item ID" int PRIMARY KEY);',entity_names={"Order Item":"OrderItem"},field_names={"Order Item.Item ID":"id"})
        self.assertIn("FIELD OrderItem.id TYPE INT PK",r["imported.arch"])

if __name__=="__main__":unittest.main()
