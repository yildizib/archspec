# 0.4.5.4 schema verification

See [schema verification](schema-verification.md) for Java JPA source evidence, schema verifier configuration, output statuses and CI integration.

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

# 0.4.5.2 Java scanner update
See [Java scanner](java-scanner.md) for the current authoritative profile/cache/JPMS/Unicode/build contract.

# 0.4.5.1 current behavior
Read [stabilization](stabilization.md) first; it supersedes the historical 0.4.5 and earlier constraints below.

# ArchSpec 0.4.5 — CLI and plugin recipes

## CLI

Use `python3 /absolute/path/to/skill/assets/runtime/run.py` instead of `python3 -m archspec` if the package is not installed. Run from project root (paths in TOML resolve relative to working directory). Replace paths/IDs with discovered project values.

```sh
python3 -m archspec validate architecture/system.arch
python3 -m archspec compile architecture/system.arch --out generated
python3 -m archspec diff architecture/system.arch previous/system.arch
python3 -m archspec generate architecture/system.arch --plugin mermaid --plugin likec4 --out generated
python3 -m archspec generate architecture/system.arch --plugin java_scanner --config plugins.toml --out generated
python3 -m archspec verify architecture/system.arch --evidence generated/java_scanner/evidence.json
python3 -m archspec verify architecture/system.arch --plugin java_scanner --config plugins.toml --rule ClosedDependencies
```

verify plugin must emit evidence.json, not a view/import/test source. Each generate plugin writes own subdirectory. Exit 0 all selected scoped rules pass; 1 failure; 2 error; 3 not run. For an evidence-dependent HTML report run scanner first, then report generation in a separate call.

## Plugin list

| Plugin | Purpose/config |
|---|---|
| mermaid | architecture.mmd, data.mmd, flow_*.mmd; no config |
| likec4 | architecture.c4; no config |
| java_scanner | Java static evidence; packages, backend, source_roots or build |
| python_imports | AST import evidence; source_root, packages |
| archunit | Generates JUnit/ArchUnit test sources, packages |
| k6 | Generates HTTP test scripts and NOT_RUN; target config |
| diff | Previous/expected model change; baseline |
| html_report | evidence path, optional baseline/Graphviz |
| ai_context | component, evidence optional |
| mermaid_erd_import | source, owner/store, optional maps |
| likec4_import | source, kinds, relation_modes, names |
| sql_ddl_import | source, dialect, owner/store, optional maps |

## Config snippets

```toml
[java_scanner]
backend = "compiler"
build = "maven" # gradle or auto; omit build for manual source_roots
project_dir = "."
prepare = false
offline = true
[java_scanner.packages]
Workshop = "com.example.workshop"
Reception = "com.example.reception"

[python_imports]
source_root = "."
[python_imports.packages]
Core = "app.core"
Adapters = "app.adapters"

[archunit.packages]
Workshop = "com.example.workshop"
Reception = "com.example.reception"

[html_report]
evidence = "generated/java_scanner/evidence.json"
baseline = "previous/system.arch"

[ai_context]
component = "Workshop"
evidence = "generated/java_scanner/evidence.json"

[diff]
baseline = "previous/system.arch"

[mermaid_erd_import]
source = "schema.mmd"
owner = "Workshop"
store = "Database"

[likec4_import]
source = "model.c4"
[likec4_import.kinds]
component = "module"
[likec4_import.relation_modes]
"reception->workshop" = "call"

[sql_ddl_import]
source = "schema.sql"
dialect = "postgresql" # mysql, mssql, oracle
owner = "Workshop"
store = "Database"
```

These are independent examples, not required all-at-once. For Java compiler direct mode, remove build/project_dir and use source_roots=["src/main/java"], optional classpath=["path/to.jar"]. Compiler scanner requires a JDK (17+, tested 21); build mode requires trusted Maven/Gradle executable or wrapper. No automatic build unless prepare=true. External runners unavailable or partial coverage must remain NOT_RUN.

Standalone LikeC4 full root:
```sh
python3 -m archspec.plugins.likec4_import --source model.c4 --system MySystem --config plugins.toml --out review
python3 -m archspec validate review/imported.arch
```

For k6 per-operation configuration, read the exact QUALITY and target section in language-reference.md; don't assume a default endpoint. Import limitations and mapping examples are in importers.md and the ERD section of language-reference.md.

## Python API

```python
import json
from archspec import compile_file, canonical, verify
from archspec.plugins import render

model = compile_file("architecture/system.arch")
outputs = render("mermaid", model, {})
observations = render("python_imports", model, {"source_root": ".", "packages": {"Core": "app.core", "Adapters": "app.adapters"}})
result = verify(model, json.loads(observations["evidence.json"]))
```

Treat examples as illustrative. An empty evidence graph does not establish full coverage; use an actual scanner and inspect evidence scope. Import plugin output is a textual fragment plus JSON diagnostic report, not observed evidence.

## Install project skill

```sh
python3 -m archspec skills install /path/to/project --dry-run
python3 -m archspec skills install /path/to/project --agent codex
```
The default selects all three agents; --force is an explicit replacement with retained backup. Only install into an authorized project.

## Stability configuration
For overlapping Java packages set package_matching = "longest_prefix" and exact_packages = ["Bootstrap"] where required. Use the same config for generated ArchUnit tests. For ArchSpec ERD output set read_archspec_metadata=true together with strip_export_prefix=true and infer_label_links=true. TYPE? requires Mermaid 11.16.0+. See stabilization.md.
