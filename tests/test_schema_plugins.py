import copy
import json
import tempfile
import unittest
from pathlib import Path
from archspec.core import SpecError, compile_file
from archspec.plugins import render
from archspec.plugins.schema_verify import compare
from archspec.plugins.schema_sources import sql_static, erd_source, importer_report

JAVA = """
package sample;
import jakarta.persistence.*;
import java.util.Set;
@MappedSuperclass class Base { @Id private Long id; @Transient String ignored; }
@Entity @Table(name="customers") class Customer extends Base {
 @Column(name="email", nullable=false, unique=true, length=80) String mail;
 @OneToMany(mappedBy="customer") Set<Order> orders;
}
@Entity @Table(name="orders", uniqueConstraints=@UniqueConstraint(columnNames={"customer_id","code"}))
class Order extends Base {
 @ManyToOne(optional=false) @JoinColumn(name="customer_id") Customer customer;
 @Column(name="code",nullable=false) String code;
}
"""
SQL = """
CREATE TABLE customers (id BIGINT PRIMARY KEY, email VARCHAR(80) NOT NULL UNIQUE);
CREATE TABLE orders (id BIGINT PRIMARY KEY, customer_id BIGINT NOT NULL REFERENCES customers(id), code TEXT NOT NULL, UNIQUE(customer_id,code));
"""
class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        p=self.root/"base.arch";p.write_text("SYSTEM Test\nCOMPONENT App KIND module\nCOMPONENT DB KIND database\n")
        self.model=compile_file(p)
    def write(self,name,text):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding="utf-8");return p
    def scan(self,src=JAVA):
        self.write("java/Model.java",src)
        return json.loads(render("java_jpa_scanner",self.model,{"source_roots":[str(self.root/"java")],"naming":"snake_case"})["schema-evidence.json"])
    def sql(self,src=SQL,dialect="postgresql"):
        return sql_static(self.write("schema.sql",src),dialect)
    def test_inherited_id_join_unique(self):
        e=self.scan();self.assertEqual(e["status"],"COMPLETE")
        self.assertEqual(set(e["tables"]),{"customers","orders"})
        self.assertNotIn("ignored",e["tables"]["customers"]["columns"])
        self.assertEqual(e["tables"]["orders"]["primary_key"],["id"])
        self.assertEqual(e["tables"]["orders"]["unique_groups"],[["code","customer_id"]])
        self.assertEqual(e["foreign_keys"][0]["to_table"],"customers")
        self.assertEqual(compare(e,self.sql())["status"],"PASS")
    def test_real_jpa_not_same_name_fake_annotation(self):
        e=self.scan("package sample; @interface Entity {} @Entity class Fake {}")
        self.assertFalse(e["tables"]);self.assertEqual(e["status"],"PARTIAL")
    def test_property_access_and_javax(self):
        e=self.scan('''package sample; import javax.persistence.*;
        @Entity @Table(name="person") class Person {
        @Id public Long getId(){return 0L;}
        @Column(name="display_name") public String getName(){return "";}
        @Transient public String getIgnored(){return "";}
        public void setName(String x){}
        }''')
        self.assertEqual(e["status"],"COMPLETE")
        self.assertEqual(set(e["tables"]["person"]["columns"]),{"id","display_name"})
    def test_qualified_annotation(self):
        e=self.scan('''package sample; @jakarta.persistence.Entity class Person {
        @jakarta.persistence.Id Long id; }''')
        self.assertEqual(e["tables"]["person"]["primary_key"],["id"])
    def test_join_table_without_pk(self):
        e=self.scan('''package sample; import jakarta.persistence.*; import java.util.Set;
        @Entity @Table(name="a") class A { @Id Long id;
        @ManyToMany @JoinTable(name="ab",joinColumns=@JoinColumn(name="a_id"),inverseJoinColumns=@JoinColumn(name="b_id")) Set<B> bs; }
        @Entity @Table(name="b") class B { @Id Long id; }''')
        self.assertEqual(e["status"],"COMPLETE")
        self.assertEqual(e["tables"]["ab"]["primary_key"],[])
        sql=self.sql("CREATE TABLE a(id BIGINT PRIMARY KEY); CREATE TABLE b(id BIGINT PRIMARY KEY); CREATE TABLE ab(a_id BIGINT REFERENCES a(id), b_id BIGINT REFERENCES b(id), UNIQUE(a_id,b_id));")
        self.assertEqual(compare(e,sql)["status"],"PASS")
    def test_unidirectional_one_to_many_fk_on_child(self):
        e=self.scan('''package sample; import jakarta.persistence.*; import java.util.Set;
        @Entity @Table(name="a") class A { @Id Long id; @OneToMany @JoinColumn(name="a_id") Set<B> bs; }
        @Entity @Table(name="b") class B { @Id Long id; }''')
        self.assertEqual(e["foreign_keys"][0]["from_table"],"b")
        self.assertIn("a_id",e["tables"]["b"]["columns"])
    def test_unsupported_embedded_id_not_complete(self):
        e=self.scan('''package sample; import jakarta.persistence.*;
        @Entity class A { @EmbeddedId Key key; } @Embeddable class Key { Long id; }''')
        self.assertEqual(e["status"],"PARTIAL")
        self.assertIn("UNSUPPORTED_MAPPING",{x["code"] for x in e["issues"]})
    def test_nonliteral_annotation_not_guessed(self):
        e=self.scan('''package sample; import jakarta.persistence.*;
        @Entity @Table(name=Names.T) class A { @Id Long id; }''')
        self.assertFalse(e["tables"]);self.assertEqual(e["status"],"PARTIAL")
    def test_syntax_error_partial(self):
        e=self.scan("package sample; import jakarta.persistence.*; @Entity class A { @Id Long id; bad ? }")
        self.assertEqual(e["status"],"PARTIAL");self.assertTrue(e["parse_errors"])
    def test_mutations_detect_drift(self):
        e=self.scan()
        mutations=[
            (SQL.replace("email VARCHAR(80)","mail VARCHAR(80)"),"COLUMN_EXISTS"),
            (SQL.replace("email VARCHAR(80)","email INTEGER"),"TYPE"),
            (SQL.replace("VARCHAR(80) NOT NULL","VARCHAR(80) NULL"),"NULLABLE"),
            (SQL.replace("VARCHAR(80)","VARCHAR(10)"),"LENGTH"),
            (SQL.replace("NOT NULL UNIQUE","NOT NULL"),"UNIQUE"),
            (SQL.replace(" REFERENCES customers(id)",""),"FOREIGN_KEY"),
            (SQL.replace(", UNIQUE(customer_id,code)",""),"UNIQUE_GROUP"),
            (SQL.replace("orders (id BIGINT PRIMARY KEY","orders (id BIGINT"),"PRIMARY_KEY"),
        ]
        for raw,code in mutations:
            with self.subTest(code=code):
                r=compare(e,self.sql(raw))
                self.assertEqual(r["status"],"FAIL")
                self.assertIn(code,{x["code"] for x in r["checks"] if x["status"]=="FAIL"})
    def test_erd_relation_only_never_pass(self):
        e=self.scan();erd=erd_source(self.write("x.mmd","erDiagram\n customers ||--o{ orders : owns\n"))
        r=compare(erd,e);self.assertEqual(r["status"],"NOT_RUN")
        self.assertTrue(any(x["code"]=="RELATION_ADJACENCY" and x["status"]=="PASS" for x in r["checks"]))
    def test_erd_missing_relation_fails(self):
        e=self.scan();e["foreign_keys"]=[]
        erd=erd_source(self.write("x.mmd","erDiagram\n customers ||--o{ orders : owns\n"))
        self.assertEqual(compare(erd,e)["status"],"FAIL")
    def test_erd_many_to_many_is_not_direct_fk_requirement(self):
        a=self.sql()
        erd=erd_source(self.write("m.mmd","erDiagram\n customers }o--o{ orders : associations\n"))
        r=compare(erd,a)
        self.assertEqual(r["status"],"NOT_RUN")
        self.assertTrue(any(x["code"]=="RELATION_ADJACENCY" and x["status"]=="NOT_RUN" for x in r["checks"]))
    def test_reviewed_projection_is_conditional(self):
        a=self.sql();b=copy.deepcopy(a)
        b["source_status"]="REVIEWED_PROJECTION";b["status"]="PARTIAL"
        b["tables"]["customers"]["columns"]["email"]["type"]="INT"
        r=compare(a,b);self.assertEqual(r["status"],"NOT_RUN")
        self.assertEqual(r["counts"]["FAIL"],0)
    def test_migration_importer_report(self):
        p=self.write("migration.sql","CREATE TABLE customers (id BIGINT PRIMARY KEY, email VARCHAR(80) NOT NULL UNIQUE); CREATE TABLE orders (id BIGINT PRIMARY KEY, customer_id BIGINT NOT NULL, code TEXT NOT NULL); ALTER TABLE orders ADD FOREIGN KEY (customer_id) REFERENCES customers(id); ALTER TABLE orders ADD UNIQUE (customer_id,code);")
        r=json.loads(render("sql_ddl_import",self.model,{"source":str(p),"dialect":"postgresql","script_mode":"migration","owner":"App","store":"DB"})["import-report.json"])
        adapted=importer_report(r);self.assertEqual(len(adapted["foreign_keys"]),1)
        self.assertEqual(compare(self.scan(),adapted)["status"],"NOT_RUN")
    def test_sql_unsupported_migration_fails(self):
        with self.assertRaises(SpecError):self.sql(SQL+"ALTER TABLE orders DROP COLUMN code;")
    def test_boolean_mysql_ambiguous(self):
        e=self.scan('''package sample; import jakarta.persistence.*; @Entity class A { @Id Long id; boolean enabled; }''')
        r=compare(e,self.sql("CREATE TABLE a(id BIGINT PRIMARY KEY, enabled TINYINT NOT NULL);","mysql"))
        self.assertEqual(r["status"],"NOT_RUN")
    def test_extra_columns_are_opt_in(self):
        e=self.scan();a=self.sql(SQL.replace("code TEXT NOT NULL","code TEXT NOT NULL, audit TEXT"))
        self.assertEqual(compare(e,a)["status"],"PASS")
        self.assertEqual(compare(e,a,strict_extra=True)["status"],"FAIL")
    def test_mapping_collision_rejected(self):
        e=self.scan()
        with self.assertRaises(SpecError):compare(e,self.sql(),table_map={"orders":"customers"})
    def test_unknown_sql_type_and_missing_column_independent(self):
        e=self.scan();a=self.sql(SQL.replace("email VARCHAR(80) NOT NULL UNIQUE","other CUSTOMTYPE"))
        r=compare(e,a);self.assertEqual(r["status"],"FAIL")
        self.assertTrue(any(x["subject"]=="customers.email" and x["status"]=="FAIL" for x in r["checks"]))
    def test_technology_neutral_no_jpa_metadata_needed(self):
        a=self.sql();b=copy.deepcopy(a)
        self.assertEqual(compare(a,b)["status"],"PASS")
    def test_empty_evidence_not_pass(self):
        e={"format":"archspec.schema-evidence/v1","producer":"other","status":"COMPLETE","tables":{},"foreign_keys":[]}
        self.assertEqual(compare(e,e)["status"],"NOT_RUN")
    def test_plugin_model_not_mutated(self):
        m=copy.deepcopy(self.model);self.scan();self.assertEqual(self.model,m)

if __name__=="__main__":unittest.main()
