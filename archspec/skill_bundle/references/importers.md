# ArchSpec 0.4.5.3 — importer P1

Core grammar, compiler and IR 0.3/0.4 are unchanged. The following plugin-only options supersede older importer restrictions where explicitly described. They do not execute SQL, load external LikeC4 dependencies or infer unknown physical schema.

## SQL migration state

Use an explicit ordered list; order is user-owned (no filename sort, no Flyway/Liquibase runtime semantics). Single-file `source` also works. `strict` and `ddl_only` remain their existing modes. Use a fresh output directory.

```toml
[sql_ddl_import]
dialect = "postgresql"
owner = "Domain"
store = "Database"
script_mode = "migration"
sources = ["db/V1.sql", "db/V2.sql", "db/V3.sql"]
```

The importer materializes the final modeled logical schema across the listed files: CREATE TABLE; ADD COLUMN; ADD named/table constraints; PostgreSQL-style ALTER COLUMN TYPE (USING expression retained, not evaluated), SET/DROP NOT NULL, SET/DROP DEFAULT; DROP named constraints, DROP unkeyed columns with no modeled FK/key dependency; comma-separated alterations. Existing index and CHECK support applies; nonunique and partial unique indexes are reported, never converted into unconditional uniqueness. DML statements (INSERT/UPDATE/DELETE) and COMMENT ON are retained as warnings; their effects are not executed. Constraints are checked against the final model. FK, PK, nullability and uniqueness must still satisfy the existing core. Physical types, defaults, CHECK predicates, index details and data validity are not verified.

PostgreSQL procedural/dollar-quoted SQL and unrecognized mutations fail closed. Dialect-specific ALTER syntaxes (e.g. MySQL MODIFY/CHANGE, SQL Server ALTER COLUMN, Oracle MODIFY), DROP TABLE/INDEX, RENAME and database-generated constraint names are not fully supported. No claim of SQL execution-equivalent state or all four dialects' migration grammar is made. Existing four-dialect strict DDL support remains.

If an engineer has independently reviewed procedural migrations, explicitly supply a static SQL projection tied to the original file's SHA-256. This is a conditional model, reported as REVIEWED_PROJECTION; a changed hash rejects the import. The plugin does not generate or approve this projection.

```toml
[sql_ddl_import.reviewed_projections."db/V2.sql"]
sha256 = "REPLACE_WITH_ACTUAL_SHA256"
projection = "reviewed/V2-schema.sql"
```

Every source file and SHA-256 (including projection file hash when applicable) is recorded in import-report.json. Use a full, verified ordered chain and check the report before merging imported.arch.

## LikeC4 multiple files and extend

```toml
[likec4_import]
sources = ["spec.c4", "context.c4", "components.c4", "views.c4"]
default_mode = "call"
note_kinds = ["note"]
merge_parallel_relations = true

[likec4_import.kinds]
component = "module"

[likec4_import.component_names]
"system.api-worker" = "ApiWorker"
```

The source list is explicit, not auto-discovered; forward extensions are resolved after base definitions, including chains of extensions, with full source paths. Top-level model `extend target { ... }` resolves exact element IDs/qualified paths; unresolved targets, duplicate definitions, ambiguous relationships and ArchSpec ID collisions fail closed. Use component_names for hyphenated IDs and repeated local names. Summary, metadata and named views are retained/reported rather than projected as runtime behavior. Explicit note_kinds excludes notes and their relationships from the compiled architecture while retaining them in the report. The importer still targets logical models, not deployment/views semantics or arbitrary LikeC4 syntax. Uses the existing line-oriented subset. Standalone CLI accepts repeated --source arguments.

## Mermaid relation-only ERD

```toml
[mermaid_erd_import]
source = "domain.mmd"
mode = "structural"
```

Returns structural-draft.json and import-report.json with entity IDs, actual attribute declarations (if present), original relationships, labels, both cardinalities and missing-primary-key/unresolved relationship indicators. It intentionally does not return imported.arch: a relation-only ERD supplies no reliable types, keys, FK columns or ownership. Do not import this draft into the compiler. Enrich it from verified schema/source evidence, then use the default strict mode with explicit mappings. Many-to-many is valid as structural evidence, not silently converted to a fabricated junction table. Use a **fresh output directory**, because CLI generation does not delete stale artifacts from an earlier run.

All plugin modes retain their existing output directories and configuration mechanisms.

---

# 0.4.5.1 current behavior
Read [stabilization](stabilization.md) first; it supersedes the historical 0.4.5 and earlier constraints below.

# ArchSpec 0.4.3 — LikeC4 and SQL DDL import

Core grammar/IR 0.3 remains unchanged. Release 0.4.3 adds exactly two built-in plugins: likec4_import and sql_ddl_import. Other proposed import formats are deferred. Both emit imported.arch plus import-report.json. No original model is modified and no SQL is executed. The supported subset, not the full external language, is validated by the unchanged compiler.

## LikeC4

The line-oriented logical-model subset supports model blocks, nested element declarations in both `id = kind "Title"` and `kind id 'Title'` forms, descriptions, directed relationships and relative/qualified endpoints, including nested this/it and sourceless -> target. Opening and closing blocks should be on separate lines. Specification, views and deployment are skipped with explicit report warnings. Unrecognized model constructs, external imports, bidirectional edges and extended properties are rejected instead of silently translated.

LikeC4 kinds do not intrinsically carry ArchSpec semantics; use explicit kind and relation-mode mappings. A source ID must map to a unique global ArchSpec component ID; repeated nested IDs require component_names. Titles not equal to IDs and relation labels are retained in the report.

```toml
[likec4_import]
source = "architecture.c4"
default_mode = "call" # optional explicit interpretation

[likec4_import.kinds]
component = "module"

[likec4_import.component_names]
"shop.backend" = "ShopBackend"
"admin.backend" = "AdminBackend"

[likec4_import.relation_modes]
"shop.backend->db" = "sql"
# Key may be "source.path->target.path:exact label" for parallel edges.
[likec4_import.relation_ids]
"shop.backend->db" = "ShopStorageAccess"
```

Only use default_mode when semantically justified. Mode is not guessed from relationship captions. Explicit mappings refer to full source model paths. If archspec_export=true, the plugin interprets the existing ArchSpec exporter convention (c_ prefixes and "relationId / mode" labels); do not use this flag for arbitrary LikeC4 documents. Supported-subset export/import round-trip tested.

Standalone import (no base .arch required):

```sh
python3 -m archspec.plugins.likec4_import --source examples/likec4-import/model.c4 --system VehicleService --config examples/likec4-import/plugins.toml --out out/likec4
python3 -m archspec validate out/likec4/imported.arch
```

Or produce a fragment through the normal generate command with an existing base .arch, then review and import. Existing component IDs or relation collisions are rejected; no overwrite of base. Validation includes existing component, relationship and structural rule declarations.

## SQL DDL: PostgreSQL, MySQL, SQL Server, Oracle

Choose dialect explicitly: postgresql, mysql, mssql, oracle. All four have actual source examples and generated compiled ArchSpec fragments in examples/sql-ddl-import.

```toml
[sql_ddl_import]
source = "schema.sql"
dialect = "postgresql"
owner = "Workshop"
store = "Database"

[sql_ddl_import.owners]
"public.customer" = "CustomerModule"

[sql_ddl_import.entity_names]
"public.order_item" = "OrderItem"

[sql_ddl_import.field_names]
"public.order_item.item_id" = "itemId"

[sql_ddl_import.types]
"custom_type" = "STRING"
```

Owner/store components must already exist; store is optional and must be a database. Mappings refer to original parsed SQL names. Unquoted PostgreSQL identifiers fold lowercase and Oracle uppercase; quoted names retain case. MySQL/SQL Server identifiers are matched exactly (server collation/case configuration is not inferred). Qualified table names are accepted; entity defaults to final name segment, with schema collisions rejected unless explicitly mapped. Quoted names not valid ArchSpec IDs require names mappings.

### Supported common schema subset

- CREATE TABLE, optional IF NOT EXISTS; ALTER TABLE ... ADD constraints for previously declared tables. Semicolon separators; standalone GO (SQL Server) and / (Oracle) accepted.
- Single-column PK, UNIQUE, FK inline or table-level; names can optionally follow CONSTRAINT. PostgreSQL/Oracle/SQL Server inline REFERENCES; MySQL requires table-level FOREIGN KEY (inline REFERENCES may be ignored by engines).
- Compatible FK field types and unique referenced field required. Referenced table must be part of input. Omitted referenced column maps to single parent PK. An unqualified target must resolve to exactly one declared table; no search-path inference.
- Logical types UUID, STRING, INT, DECIMAL, BOOL, DATETIME. Typical dialect-specific aliases:
  - PostgreSQL uuid, serial/bigserial, varchar/text, timestamptz, timestamp with/without time zone.
  - MySQL bigint/int/tinyint/mediumint, varchar/text/longtext, datetime/timestamp.
  - SQL Server uniqueidentifier, nvarchar/nchar/ntext, bit, datetime2/datetimeoffset, money. SQL Server timestamp (rowversion) is deliberately not interpreted as datetime; explicit mapping is required.
  - Oracle NUMBER, VARCHAR2/NVARCHAR2, CLOB/NCLOB, DATE, TIMESTAMP. NUMBER maps to logical DECIMAL, including integer scale, rather than guessing a bounded integer.
- NULL/NOT NULL, primary-key non-nullability, default nullable where grammar specifies it. SQL Server unspecified nullability depends on settings; specify NULL/NOT NULL or configure default_nullable = true/false for mssql only.
- Identity/generation (PostgreSQL SERIAL and GENERATED AS IDENTITY, MySQL AUTO_INCREMENT, SQL Server IDENTITY, Oracle GENERATED AS IDENTITY), defaults, CHECK, common FK actions, clustering, common physical storage options and comments are reported as losses/warnings, not encoded into core.
- Field type size, precision, collation, charset, storage engine and constraint names cannot be expressed in DSL; original DDL preserved in report. Logical type compatibility is not proof of database-specific physical compatibility.

### Explicit limits

Full database grammars, SQL dumps containing procedural scripts, CREATE INDEX, ALTER COLUMN, DROP/DML, composite keys, foreign keys referencing existing external models, disabled/deferrable constraints, partitioning, array/LOB/binary/custom types without a mapping, and vendor-specific advanced options are outside the subset. Unsupported syntax raises an error. MySQL backslash-escaped string literal modes and PostgreSQL dollar-quoted bodies are not supported. SQL input is treated as text, never sent to a database. The importer is not an engine-level SQL validator or migration tool.

```sh
python3 -m archspec generate examples/sql-ddl-import/system.arch --plugin sql_ddl_import --config examples/sql-ddl-import/postgresql.toml --out out
```

Replace postgresql.toml with mysql.toml, mssql.toml or oracle.toml to test variants. Review import-report.json, then put generated fragment under architecture root and add IMPORT. All four sample merged roots were compiled. Explicitly inspect omissions before accepting a contract.

### Validation

139 automated tests passed (112 previous + 27 new test methods, including four SQL dialect subtests). LikeC4 supported exporter subset produces equal component/relationship IR. Four vendor DDL samples generate and compile. No databases or full LikeC4 runtime installed/tested; these are parser and compiler validations, not vendor execution. Older Maven/Gradle actual-runtime and renderer constraints remain. Core and CLI byte-identical to 0.4.2; self architecture conformance passes.

Official references:
- https://likec4.dev/dsl/model/
- https://likec4.dev/dsl/relationships/
- https://www.postgresql.org/docs/current/sql-createtable.html
- https://dev.mysql.com/doc/refman/8.4/en/create-table.html
- https://learn.microsoft.com/sql/t-sql/statements/create-table-transact-sql
- https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/sql-language-reference.pdf
