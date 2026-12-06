# 0.4.5.2 Java scanner update
See [Java scanner](java-scanner.md) for the current authoritative profile/cache/JPMS/Unicode/build contract.

# ArchSpec 0.4.5.1 — P1/P2 stabilization

## Compatibility and scope
The application/library/CLI version is 0.4.5.1. Legacy contracts using single-column keys emit exactly the existing IR 0.3 shape. Contracts using a composite PK, UNIQUE tuple, or LINK tuple emit IR 0.4, so an older consumer cannot silently interpret a member of a composite key as uniquely identifying a row. Core remains dependency-free. Plugin-specific metadata stays outside core.

## Composite keys (the only new core statement)
Use multiple PK-marked fields to express one composite primary key. They are not separately unique. Every entity still needs a PK; do not invent a surrogate key for a keyless table.

```sql
ENTITY Parent OWNER Domain
FIELD Parent.tenant TYPE INT PK
FIELD Parent.id TYPE INT PK
ENTITY Child OWNER Domain
FIELD Child.id TYPE INT PK
FIELD Child.tenant TYPE INT
FIELD Child.parent_id TYPE INT
LINK Child.tenant,Child.parent_id REFERENCES Parent.tenant,Parent.id
UNIQUE Child.tenant,Child.parent_id
```

Comma-separated qualified identifiers contain no whitespace. UNIQUE takes two or more distinct fields of one entity. LINK takes equal-length lists, all fields on each side belonging to one entity. Types must match pairwise; target must be the complete PK, a single independently UNIQUE field, or an explicitly declared UNIQUE tuple. Compilation canonicalizes paired links by source field while preserving mapping; tuple UNIQUE uses sorted identifiers. IR 0.4 stores composite UNIQUE declarations in optional unique_keys (map canonical comma-joined field IDs to field arrays); links remains a string map with comma-separated field IDs when composite. Primary-key order is logical/set-based; SQL importer preserves source PK order for implicit FK resolution before canonicalization. A single member of a composite PK is not unique by itself. No migration/execution or physical database constraint guarantees.

## Java target release
```toml
[java_scanner]
backend = "compiler" # auto selects compiler, no silent fallback
release = 8
source_roots = ["src/main/java"]
# alternatively project_dir = "." infers literal target/release from local pom.xml
# java = "/path/to/full/jdk/bin/java"
[java_scanner.packages]
Domain = "example.domain"
```
A full JDK >=17 with ct.sym for older release targets is required. Explicit release overrides inference. Manual project_dir reads local Maven XML only, not parent/profile resolution; build mode reads effective POM/module metadata or Gradle compileJava options.release/targetCompatibility. It resolves classpath as before. release accepts 8, 17, 21 or Maven 1.8 notation. No untrusted build execution by default; do not use build mode on untrusted source. Incomplete/compiler-error coverage remains NOT_RUN as appropriate. Lexical Unicode escapes are rejected with compiler guidance. A missing release platform is an actionable error, not automatic fallback. Evidence reports java_release and release_source, module releases in build mode. The full JDK 21 --release 8, 17, 21 matrix is tested; Commons target 8 direct scans complete.

## LikeC4 logical-model importer
Supports multiline/triple-quoted descriptions, title + description on element declaration, nested model elements, recognized presentation properties (technology, style, metadata, icon, link, tags, title, notation, navigateTo), named arrows (.kind and -[kind]->), relationship property blocks, and unique unqualified descendant endpoint resolution. Ambiguity still errors. Original source and skipped marker locations remain in report; multiline description is flattened only to fit the one-line DSL. No GUI/deployment semantics claimed. Supply custom kind mapping and explicit relation modes or default_mode. Parallel same-mode relationships must either use differentiated modes, or set merge_parallel_relations=true to aggregate their component triple; the original individual relationships remain in report. No silent change of existing base relationships. Full LikeC4 grammar, external imports and extension constructs remain unsupported.

## Mermaid ERD
Adds optional BOM/frontmatter, standard textual cardinality aliases (only/exactly one, zero/one or one/zero, zero or more, one or more/one or many), uppercase O cardinality markers, repeated entity blocks with distinct fields, presentation styles/classes, str/date/float/double logical aliases (physical precision not guaranteed). Missing PK, ambiguous or unbound FK and unsupported semantic features remain errors. Multiple PK-marked members represent a composite key. Explicit tuple FK config uses comma-separated qualified field IDs on both sides; inference is limited to single-column destinations. Export uses composite-aware cardinalities and metadata:
```
%% archspec-link E_Child.tenant,E_Child.parent_id REFERENCES E_Parent.tenant,E_Parent.id
%% archspec-unique E_Child.tenant,E_Child.parent_id
```
For faithful reimport use read_archspec_metadata=true, strip_export_prefix=true, infer_label_links=true with explicit owner/store. Optional composite foreign keys require explicit nullable attributes; the model does not infer SQL MATCH semantics. Raw source and presentation omissions are retained in import-report.json.

## SQL DDL
Supports multiple-column PK, UNIQUE, FK and unconditional unique indexes, with arity and uniqueness checks. Expression and partial unique indexes remain rejected. SQL Server clustering and Oracle ADD (...) / ORGANIZATION INDEX supported where represented as logical keys/physical warnings. BOM is stripped and reported. MySQL # comments supported. Default remains strict; explicitly opt into script_mode = "ddl_only" to project recognized table CREATE/ALTER ADD/index statements, excluding and reporting recognized setup, view, insert, select, drop, comments and client commands. No statement or SOURCE include is executed/read; this is not final migration-state reconstruction. Review skipped statements and dependency scope before accepting. Unknown operations, semantic changes such as ALTER DROP COLUMN, procedures, disabled FK, unsupported types and keyless tables fail instead of being silently translated. SQL Server unspecified nullability still requires explicit default_nullable assumption. No database runtime is invoked.

## Conformance reporting
Observed dependency cycles now display a deterministic concrete path, not only a boolean. HTML reports show scanned/discovered files and release, separate from semantic coverage. Existing PASS/FAIL/NOT_RUN and CLI exit codes unchanged.
