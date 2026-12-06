# ArchSpec 0.4.5.4 — source-only JPA and schema verification
Two independent optional plugins. The core, grammar, IR and existing plugin implementations are unchanged.

## Design and implementation plan

1. Collect source-declared mapping evidence using Java syntax-tree parsing, without resolving dependencies, compiling target application classes, loading ORM configuration or executing user code.
2. Normalize independent schema sources to a versioned plugin-local JSON contract.
3. Compare directed source pairs with explicit name mappings and coverage information. Missing or unsupported evidence must not silently become PASS.
4. Test positive, negative and incomplete cases; run against pinned open-source source/DDL snapshots; prove core and existing code unchanged.

## Java JPA Scanner

`java_jpa_scanner` reads Java source roots using the Java compiler **parse** API (JDK 17+ with source launcher/compiler module; syntax support depends on JDK version). It launches only the bundled parser helper; it does not build the repository, perform type attribution, run annotation processors or execute the application's classes. No Maven, Gradle, JPA library or JDBC connection is needed.

```toml
[java_jpa_scanner]
source_roots = ["src/main/java"]
naming = "snake_case" # explicit assumption: only implicit names transformed; identity is default
# default_schema = "public" # optional, only if appropriate
# timeout_seconds = 120
```

```sh
python3 /absolute/path/to/skill/assets/runtime/run.py generate architecture/system.arch \
  --plugin java_jpa_scanner --config plugins.toml --out generated
```

Output: `generated/java_jpa_scanner/schema-evidence.json`. It contains entities, tables, scalar mappings, keys, unique groups, FK tuples, JPA relation declarations, source origins (file/line/class/member), source path/SHA-256 manifest, parse diagnostics and unresolved mapping issues. It does not emit core `evidence.json`; a schema mapping is not a component dependency observation.

Supported initial subset:
- `jakarta.persistence` and `javax.persistence` annotations with explicitly imported or qualified names, including wildcard imports with lexical (not semantic) resolution.
- `Entity`, `Table` (literal name/schema), `MappedSuperclass`, inherited IDs/columns, field and basic JavaBean property access, `Id`, `Column`, `Basic(optional=false)`, `Transient`.
- Literal explicit nullability, positive uniqueness, length/precision/scale, table unique groups and common Java/SQL type families.
- `ManyToOne`, `OneToOne`, inverse `mappedBy`, `OneToMany` with explicit join column, explicit `JoinTable` joins, `JoinColumn(s)`, including FK source and target columns. Join tables need not have PKs; no artificial PKs are added.
- Simple literal standard `columnDefinition` types, enum STRING/ORDINAL.
- No unverified defaults are treated as explicit constraints. A default implicit column naming strategy is an assumption, not an observed provider configuration.

Unsupported/unresolved mapping cases remain PARTIAL: embedded IDs/objects, IdClass semantics, entity inheritance, secondary tables, attribute/association overrides, converters, element collections, LOB, complex columnDefinitions/constant expressions, custom FK policy, implicit join table names or columns, unresolved targets/access/superclasses, parser errors and missing entities. XML mappings, Hibernate extension semantics, custom naming strategies, generated schema semantics and annotation symbol resolution are outside the initial scope; choose source roots and reviewed name mappings appropriate to the application. COMPLETE means the supported scan subset emitted no detected issues, not that an ORM provider or a live database validated the model.

## Schema verifier

`schema_verify` accepts independent evidence producers; it never invokes the JPA scanner. Run scanner first, then verifier separately (generate plugins are independent and outputs are staged).

```toml
[schema_verify.sources.jpa]
kind = "evidence"
path = "generated/java_jpa_scanner/schema-evidence.json"

[schema_verify.sources.sql]
kind = "sql"
dialect = "postgresql"
path = "db/schema.sql"

[schema_verify.sources.erd]
kind = "erd"
path = "architecture/domain.mmd"

[[schema_verify.comparisons]]
expected = "jpa"
actual = "sql"
strict_extra = false
# table_map = { customers = "public.customers" }
# column_map = { "customers.name" = "display_name" }

[[schema_verify.comparisons]]
expected = "erd"
actual = "jpa"

[[schema_verify.comparisons]]
expected = "erd"
actual = "sql"
```

```sh
python3 /absolute/path/to/skill/assets/runtime/run.py generate architecture/system.arch \
  --plugin schema_verify --config plugins.toml --out generated
```

Other supported input:
- `kind = "sql_import_report"`, `path = "generated/sql_ddl_import/import-report.json"`: read existing unchanged SQL importer output, including ordered migration materialization. Composite unique constraints, physical size and defaults unavailable in this report are NOT_RUN; reviewed projections never imply unconditional coverage. Existing importer limitations still apply.
- `kind = "sql"`: static CREATE TABLE and CREATE INDEX snapshot subset (PostgreSQL, MySQL, basic H2; H2 simple CREATE SEQUENCE accepted but generation not verified). PK-less tables are valid. Other DDL/migrations fail closed; use the existing migration importer. SQL never executes. SQL expressions, CHECK predicates, sequences, default expression semantics, FK actions and exact dialect-specific storage are not verified. Expression/partial unique indexes give partial coverage.
- `kind = "erd"`: direct Mermaid ERD source; uses existing structural parser. Explicit entity and column names, PK/UK/FK flags, types and direct FK adjacency can be compared. Relationship-only diagrams do not fabricate columns or exact FK tuples. Cardinality is retained but not proven; many-to-many adjacency remains NOT_RUN without a junction mapping.

Named pair checks are directional and configurable. Missing expected table/column, type-family disagreement, explicit nullability/size disagreement, missing positive unique requirement/PK/FK are FAIL when the relevant evidence is sufficient. Missing information is NOT_RUN. Additional tables/columns/FKs are allowed by default; opt into strict_extra to report them. Type-family equality is not physical type-width/precision/provider-equivalence proof (INT vs BIGINT are both INT); MySQL TINYINT vs Java BOOL is NOT_RUN without provider evidence. Names are exact after explicit optional mappings. ERD uses structural adjacency, not exact foreign-key reconstruction.

Outputs: `schema-verification.json` (checks, source hashes, status/counts, source issues and per-comparison results) and `schema-verification.md` (non-PASS findings). Report status is FAIL when any check fails, otherwise NOT_RUN for any unresolved coverage, otherwise PASS within configured comparison scope.

**CI:** Generate exit code only reports generation errors, not schema conformance. Read schema-verification.json status explicitly; do not call the core verify command for these plugins. For example:

```sh
python3 -c 'import json,sys; s=json.load(open(sys.argv[1]))["status"]; sys.exit({"PASS":0,"FAIL":1,"NOT_RUN":3}[s])' generated/schema_verify/schema-verification.json
```

## Evidence contract (plugin-local)

`format = "archspec.schema-evidence/v1"`, `producer`, `status` (COMPLETE/PARTIAL), `tables` dictionary keyed by physical name. Each table includes `columns` (name → type family, nullable/unique or null for unknown, origins), `primary_key` (column list, [] no declared PK, null unknown), `unique_groups` (list of column lists or null), `origins`. Foreign keys are a list of records with `from_table`, `from_columns`, `to_table`, `to_columns`, or null for unavailable. List ordering within FK tuples is significant. Optional per-facet coverage flags distinguish unsupported uniqueness from known table/column existence. An external producer can supply this neutral contract; it need not be a Java plugin.

## Tests

From a fresh extracted skill folder:
```sh
PYTHONPATH=assets/runtime python3 -m unittest discover -s assets/runtime/archspec/tests -v
```
The separate validation bundle contains pinned upstream commit IDs, reproducible configurations, a script and original generated reports. Neither repositories nor databases are modified.
