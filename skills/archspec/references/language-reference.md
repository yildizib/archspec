# ArchSpec 0.4.5.4 — Complete Language & Plugin Reference

**Library/CLI: 0.4.5.4. Legacy DSL/IR 0.3; composite-key extension IR 0.4 when used.**

## 0.4.5.4 schema plugins

See [schema verification](schema-verification.md) for the authoritative optional plugin contract. Core DSL/IR are unchanged.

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


The 0.4.5.2 Java scanner section below supersedes all earlier Java profile/build/JPMS/lexical/cache limits. The 0.4.5.1 stabilization section remains authoritative for all P1/P2 changes. Earlier sections retain historical release notes and validation results; their old composite-key, Java release, and importer limitations are superseded by this section. The core grammar below is updated.

## Contents
1. Core DSL, compile/verification semantics (0.3 reference, unchanged)
2. Compiler-backed Java scanner, HTML reports, AI context, self-conformance (0.4 feature guide)
3. Maven and Gradle build resolver (0.4.1)
4. Mermaid ERD importer (0.4.2)
5. LikeC4 & four-dialect SQL DDL importer (0.4.3)
6. Project-local skill installer (0.4.4)
7. Correctness and stabilization (0.4.5, authoritative changes)

---

# ArchSpec 0.3 — Language & Plugin Reference

**Experimental version 0.3.0 (Python 3.11+)**

**Goal:** Simple to read. Precise to validate. Extensible through plugins.

---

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

---

# ArchSpec 0.4.5.2 — Java scanner reliability and scale

**Core and IR unchanged from 0.4.5.1.** All new semantics are in the Java scanner/build/evidence/report plugins.

## Compilation profiles
```toml
[java_scanner]
backend = "compiler"
source_roots = ["src/main/java"]
source = 8
target = 8
# java = "/path/to/full/jdk/bin/java"
[java_scanner.packages]
Domain = "example.domain"
```

Specify either release = 8 (javac --release, including platform API checks) OR source/target (javac -source/-target, current scanner JDK API). They are mutually exclusive. Source/target does not prove runtime compatibility with the target platform. Manual project_dir reads literal local POM configuration/properties; build mode uses effective Maven POM or Gradle JavaCompile options. Explicit global profile overrides inferred defaults; module_profiles may override it for specific build modules. Full JDK 17+ scanner runtime required; actual release platform data required for --release older than runtime. Do not silently substitute JDK default on a rejected profile. Old pom_release helper is a compatibility query, not a flag selector.

## Live build resolution and reproducible manifests
```toml
[java_scanner]
build = "maven" # or gradle, auto
project_dir = "."
prepare = false
offline = false
cache_dir = ".archspec/cache/java"
[java_scanner.packages]
Domain = "example.domain"
Adapter = "example.adapter"
[java_scanner.module_profiles."adapter"]
source = 8
target = 8
[java_scanner.module_classpaths]
adapter = ["/absolute/path/to/extra.jar"]
[java_scanner.module_paths]
adapter = ["/absolute/path/to/modular.jar"]
```

Live Maven resolves the effective POM and compile classpath separately per reactor module, with inheritance/profile selection; Gradle reads each Java project's main JavaCompile task (including compileOnly and generated source roots available to main). Build code may execute during model configuration/resolution; enable only on trusted projects. prepare=true explicitly runs Maven install / Gradle main classes to refresh artifacts. prepare=false requires existing dependency binaries, and does not assert their freshness relative to sources. Module-specific additional sources, classpaths and module paths are explicit. Source-set-specific custom/multi-release builds can use a supplied manifest with separate unique module IDs; live auto-resolution covers the configured production main source set and not every possible plugin-specific compilation execution.

Use build_model in place of build to read an existing JSON manifest without invoking a build tool:
```json
{
  "project_dir": "/path/to/repo",
  "modules": [
    {"id":"domain","directory":"domain","source_roots":["src/main/java"],
     "classpath":[],"release":11},
    {"id":"adapter","directory":"adapter","source_roots":["src/main/java"],
     "classpath":["/path/to/domain.jar"],"source":11,"target":11}
  ]
}
```
Paths are relative to module directory or absolute. Source roots must stay within project_dir; optional source_files explicitly limits compilation to chosen files. Each module can supply module_path, release OR source/target. A source file cannot belong to two modules in one scan. Evidence records module profiles, errors, artifact classpath freshness and cache hit state. The format is also returned as build-model.json after live resolution.

## JPMS
A single named module compilation may include module-info.java, analyzed through javac ModuleTree. For multiple modules use the live resolver or explicit build_model. Named source compilation receives sourcepath roots, with -implicit:none and -proc:none. Explicitly selected source files are the observed bodies; other visible sources may assist symbol resolution but are not observed. The cache hashes the whole visible source inventory for named sources. Classpath JARs containing module-info.class (including multi-release descriptors) or Automatic-Module-Name are moved to module path when a named source module is present. Supply module_path/manual module_paths for additional automatic modules or custom modular paths. No automatic Gradle/Maven toolchain execution beyond the chosen scanner JDK.

Evidence jpms_modules contains requires, exports, opens, uses, provides, qualifiers and source line; compiler validates module resolution. To additionally map requires into ordinary dependency rules, explicitly bind architectural IDs:
```toml
[java_scanner.jpms_modules]
Domain = "example.domain"
Adapter = "example.adapter"
```
Only mapped requires relationships are projected. Other declarations remain evidence metadata, not new core rules. Lexical backend still lists descriptors as skipped and withholds coverage; use compiler for JPMS semantic analysis.

## Unicode lexical processing
Eligible Java Unicode escapes are translated before lexical comment/string handling (including repeated u, raw backslash parity, no recursive interpretation and CR/LF normalization). Escapes creating comment boundaries are handled before imports; malformed eligible escapes reject. Non-ASCII code identifiers outside literals/comments remain conservative errors because the lexical tokenizer's identifier/package subset is ASCII. Unused imports still count and there is no symbol resolution: lexical coverage is not compiler coverage.

## Incremental evidence cache
```toml
[java_scanner]
backend = "compiler"
cache_dir = ".archspec/cache/java"
```
Opt-in local trusted cache. Granularity is a complete compilation unit group (one module in build mode), **not per Java file for compiler evidence**: type resolution can change across files. Key includes ArchSpec Java implementation/core, canonical contract/config, source content and selected paths, classpath/module-path entries (actual JAR/directory content), JDK executable/runtime image and release platforms, POM used for inference. Rehash after scan and before returning a hit; changes invalidate. Corrupt checksum records miss; compiler failures, unmapped/skipped or unresolved records are not stored. Cache record writes are atomic. Module-level changed sources invalidate that module; dependent modules invalidate when their actual binary classpath changes. Rebuild reactor artifacts deliberately to observe upstream source changes in dependent modules. Cache is not authenticated; never use attacker-controlled or shared-untrusted cache directories. No source or binary execution by static scanner. Cache metadata is excluded when comparing semantic evidence/relations.

## Verification
Existing 0.4.5.1 core grammar, IR, rule semantics and CLI exit status remain unchanged. JPMS/Java profiles and cache hits appear in reports. Incomplete classpaths or module resolution still prevent full coverage. The scanner is not a build replacement or runtime behavior proof.

---

## 1. Scope

ArchSpec is a concise architecture contract, not an application implementation language. It describes components, boundaries, essential relationships, major flows, logical data ownership, enforceable architecture rules, quality targets and decisions. It compares this expected model to independently collected observations. Plugins generate views, executable test sources and evidence. Application correctness still requires independent functional and runtime tests.

Version 0.3 intentionally simplifies version 0.2. Typed flow, IF, variable expressions, contracts, transaction/event guarantees, complex types, state machines and deployment DSL are removed from the core for now. Old artifacts are preserved separately; no automatic migration is claimed.

## 2. Complete language grammar

One statement per line; case sensitive. Blank lines and # comments (outside quotes) are ignored. Indentation is cosmetic. Use quoted text and relative paths. Identifiers match [A-Za-z][A-Za-z0-9_]*. Qualified identifiers have exactly two parts separated by a dot.

```ebnf
document    = { statement | flow } ;
statement   = system | import | component | operation | relation | entity
            | field | unique | link | store | rule | quality | decision ;
system      = "SYSTEM" ID ;
import      = "IMPORT" TEXT ;
component   = "COMPONENT" ID "KIND" kind [ "WITHIN" ID ] [ "DESCRIPTION" TEXT ] ;
operation   = "OPERATION" QID ;
relation    = "RELATION" ID "FROM" ID "TO" ID "VIA" mode ;
flow        = "FLOW" ID NL step NL { step NL } "END" ;
step        = "STEP" ID [ "CALL" QID ] ;
entity      = "ENTITY" ID "OWNER" ID ;
field       = "FIELD" QID "TYPE" type { flag } ;
unique      = "UNIQUE" QID "," QID { "," QID } ;
link        = "LINK" fieldList "REFERENCES" fieldList ;
fieldList   = QID { "," QID } ;
store       = "STORE" ID "IN" ID ;
rule        = "RULE" ID ( "FORBID" "FROM" ID "TO" ID "VIA" mode
            | "REQUIRE" "RELATION" ID
            | "CLOSED" "DEPENDENCIES" | "ACYCLIC" "DEPENDENCIES" ) ;
quality     = "QUALITY" ID "TARGET" QID "METRIC" metric cmp number ;
decision    = "DECISION" ID "BECAUSE" TEXT [ "ENFORCED_BY" ruleList ] ;
kind        = "actor" | "system" | "container" | "module" | "service"
            | "adapter" | "port" | "database" | "queue" | "external" | "ui" | "worker" ;
mode        = "dependency" | "call" | "http" | "sql" | "publish" | "consume" ;
type        = "UUID" | "STRING" | "INT" | "DECIMAL" | "BOOL" | "DATETIME" ;
flag        = "PK" | "OPTIONAL" | "UNIQUE" ;
metric      = "P95_LATENCY_MS" | "ERROR_RATE_PCT" | "RECOVERY_SECONDS" | "MUTATION_SCORE_PCT" ;
cmp         = "<" | "<=" | "=" | "!=" | ">=" | ">" ;
ruleList    = ID { "," ID } ;
```

ID, QID, TEXT, number and NL are lexical tokens; quoted strings follow Python shlex tokenization. Number is finite and non-negative; percentages 0–100. Semantic constraints supplement grammar.

## 3. Modular compilation

```sql
SYSTEM VehicleService
IMPORT "vehicle.arch"
IMPORT "workshop.arch"
IMPORT "rules.arch"
IMPORT "flows.arch"
```

Only the root file owns SYSTEM. Imports resolve relative to the importing file and must remain in the root directory, including after resolving symlinks. Same file is included once; import cycles and invalid paths fail. No namespace/visibility rules: all definitions share a unified model with category-specific IDs; rules and quality share a collision-free ID space. Import order and physical file splitting do not change canonical IR bytes. A flow cannot span files. Semantic diagnostics include source file and line when applicable. The model is serialized with sorted keys; source paths do not contaminate semantic comparison.

## 4. Structure, data and behavior

```sql
COMPONENT ServiceApp KIND container
COMPONENT Reception KIND module WITHIN ServiceApp DESCRIPTION "Receive vehicles"
COMPONENT Workshop KIND module WITHIN ServiceApp
COMPONENT Database KIND database

OPERATION Workshop.Accept
OPERATION Database.SaveVisit

RELATION accept FROM Reception TO Workshop VIA call
RELATION save FROM Workshop TO Database VIA sql
RELATION reception_dep FROM Reception TO Workshop VIA dependency

FLOW VehicleAcceptance
    STEP accept CALL Workshop.Accept
    STEP save CALL Database.SaveVisit
END

ENTITY Visit OWNER Workshop
FIELD Visit.id TYPE UUID PK
FIELD Visit.mileage TYPE INT
STORE Visit IN Database
```

Components may be nested; parent must exist; containment cycles fail. Operations name their owning component with QID, without implementation signatures. Relations have unique IDs and unique (from,to,mode) triples. Static dependency differs from runtime call. Self component dependency is invalid. A flow is an ordered list of architecturally significant relation steps; static dependency cannot execute; CALL operation must exist on relation target and be call/http/sql. Non-call relation steps may omit CALL, for example asynchronous publish. These are modeled interactions, not runtime proof.

Each entity must have at least one non-optional PK-marked field; multiple PK fields form one composite key. UNIQUE declares a tuple when needed. LINK maps equal-arity field lists to a complete unique target, with corresponding logical types. STORE references a database component; one store per entity. Entities/fields are logical models only; no ORM/schema enforcement is implied. See the authoritative 0.4.5.1 section for composite semantics and IR selection.

## 5. Rules, quality and decisions

```sql
RULE WorkshopIndependent FORBID FROM Workshop TO Reception VIA dependency
RULE ReceptionDependency REQUIRE RELATION reception_dep
RULE ClosedDependencies CLOSED DEPENDENCIES
RULE NoCycles ACYCLIC DEPENDENCIES

QUALITY IntakeLatency TARGET Workshop.Accept METRIC P95_LATENCY_MS <= 200
QUALITY IntakeErrorRate TARGET Workshop.Accept METRIC ERROR_RATE_PCT < 1

DECISION ModularMonolith BECAUSE "Keep boundaries clear" ENFORCED_BY ClosedDependencies,NoCycles
```

- FORBID: observed directed triple must not exist. A contradictory declared relation is a compile error.
- REQUIRE RELATION: observed triple must exist. A declared RELATION by itself does not demand existence.
- CLOSED DEPENDENCIES: all observed static dependency triples must be declared. Does not close HTTP/SQL/event modes.
- ACYCLIC DEPENDENCIES: dependency graph must be acyclic, including expected graph at compile time.
- QUALITY: target operation, single technology-neutral metric and threshold. No runtime claim at compile time.
- DECISION: nonempty reason and optional comma-separated rule/quality references.

## 6. Canonical model and conformance

`compile_file(path)` returns JSON-compatible dictionary: version, system, components, operations, relations, flows, entities, fields, links, stores, rules, quality, decisions. `canonical(model)` returns deterministic sorted JSON.

Evidence format:

```json
{
  "scope": "static source dependencies across bound packages",
  "covered_modes": ["dependency"],
  "relations": [{"from":"Reception","to":"Workshop","mode":"dependency"}]
}
```

Evidence may include origins and scanner metadata. Coverage is a claim made by the collector; it is not a proof of completeness. Evidence is checked for known component IDs and modes. Verification independently compares expected triples with observed triples:

| Comparison category | Meaning |
|---|---|
| matched | Declared and observed |
| unexpected | Observed but not declared |
| not_observed | Declared but absent in a covered mode |
| unknown | Declared but no evidence for its mode |

An unexpected relation only fails when a rule forbids it or closes that relation class. A not-observed relation only fails when required. PASS is limited to declared evidence scope; absence of coverage is NOT_RUN; known violations fail even with partial evidence. Invalid source/config/evidence is error exit 2. For CLI exit status: 0 all selected rules pass; 1 at least one fails; 3 no failures but at least one NOT_RUN. Quality stays NOT_RUN in this release; testers execute generated artifacts independently. Use repeatable --rule to select known rule IDs for scoped CI.

## 7. Plugins

| Plugin | Input | Output |
|---|---|---|
| mermaid | IR | architecture, ERD, sequence sources |
| likec4 | IR | nested model + view source |
| archunit | IR + Java package mapping | JUnit 5/ArchUnit source and generation status |
| k6 | IR + endpoint, fixture and workload | JavaScript test per supported metric + status |
| java_scanner | IR + Java source roots and packages | observed static dependency evidence |
| python_imports | IR + Python source root and packages | observed AST import evidence |
| diff | two models | structural semantic changes |

`plugins.toml` is independent of language syntax. Plugin paths in sample configs resolve to invocation working directory. Generate only explicitly chosen plugins (repeat --plugin); each output is placed in a separate subdirectory. Core compiler has no plugin dependency. Separate Python distribution can register an entry point:
```toml
[project.entry-points."archspec.plugins"]
my_view = "my_package:generate"
```
```python
def generate(model, config):
    return {"summary.txt": model["system"] + "\n"}
```
Plugins receive a deep copy of IR/config, return relative path/text dictionary; evidence-producing plugins must return JSON at evidence.json. Trusted installed plugin code runs in process, not in a sandbox. No remote plugin download is performed.

### Java source scanner

```toml
[java_scanner]
source_roots = ["src/main/java"]
[java_scanner.packages]
Reception = "com.company.reception"
Workshop = "com.company.workshop"
```

Run directly:
```sh
python3 -m archspec verify architecture/system.arch --plugin java_scanner --config plugins.toml --rule ClosedDependencies --rule NoCycles
```

The scanner reads .java files, detects import, static/wildcard imports, explicit dotted package references, records file/reference origins, ignores comments/strings/text blocks. Does not execute Java. Package prefixes must not overlap. Coverage withheld when required bindings are missing or source files unmapped. It is lexical analysis: unused imports count, dotted chains can be shadowed, no compiler symbol resolution, reflection, generated code, runtime HTTP/SQL, or transitive dependency proof. Unicode-escape translation is not supported and raises an error. A future compiler-backed scanner can conform to the same evidence contract.

### ArchUnit
Configure [archunit.packages] for Java component package prefixes. Generated test imports classes from bound packages and checks direct inter-component dependencies via ArchUnit; missing bound package classes fail. Uses JUnit 5 and Java 11+ (java.util.Map.ofEntries and var). Put generated ArchitectureConformanceTest.java in src/test/java of your Maven/Gradle project and add JUnit Jupiter + ArchUnit test dependencies. This generation was tested for text/semantics but not compiled or executed here; status NOT_RUN until actually executed.
### k6
```toml
[k6]
base_url = "http://localhost:8080"
[k6.targets."Workshop.Accept"]
path = "/visits"
method = "POST"
body = { vin = "DEMO-VIN", mileage = 1000 }
expected_statuses = [201]
vus = 2
duration_seconds = 10
```
Generates threshold for p95 latency or error rate (percent converted to fraction).
Run in an authorized test environment with existing endpoint:
```sh
k6 run out/k6/IntakeLatency.js
```
RECOVERY_SECONDS and MUTATION_SCORE_PCT are currently declaration-only. External tool execution is not automatic. Generation report is NOT_RUN; test script syntax was checked with Node, not k6 runtime.
### Semantic diff
```sh
python3 -m archspec diff new.arch old.arch
```
Compares canonical semantic declarations (added/removed/changed via before/after). File movement/split alone does not produce a change. Full transitive impact analysis is future work.

## 8. Migration from v0.2
| v0.2 | v0.3 |
|---|---|
| ALLOW id FROM A TO B VIA mode | RELATION id FROM A TO B VIA mode |
| FORBID FROM A TO B VIA mode | RULE id FORBID FROM A TO B VIA mode |
| REQUIRE RELATION id | RULE ruleId REQUIRE RELATION id |
| POLICY CLOSED_DEPENDENCIES | RULE id CLOSED DEPENDENCIES |
| POLICY ACYCLIC_DEPENDENCIES | RULE id ACYCLIC DEPENDENCIES |
| OPERATION C.Op INPUT ... OUTPUT ... | OPERATION C.Op |
| STEP C.Op VIA relation LABEL ... | STEP relation CALL C.Op |
| END_FLOW | END |
| FIELD / ENTITY / STORE | retained simple form |
| LINK field REFERENCES field CARDINALITY ... | LINK field REFERENCES field (infer basic ERD cardinality from flags) |
| BIND | plugin config package mapping |
| PROFILE / QUALITY | quality threshold in core; workload in plugin config |
| DEFINE TYPE / CONTRACT / FLOW / EVENT / TRANSACTION / INVARIANT | removed from simplified core |

Migration requires architectural judgment: don't remove important guarantees solely to make compilation pass. Preserve necessary behavior in separate tests/specifications until explicit extensions are justified.

## 9. Validation results (this release)
63 automated Python tests passed, including actual Java source scanning and pass/fail conformance comparison. The example has 4 components, 3 declared relations, 1 flow, 2 entities, 5 architecture rules and 2 quality targets.
Correct Java source: 4 static dependency PASS, 3 NOT_RUN (SQL and two quality). Deliberate reverse dependency: 3 FAIL, 1 PASS, 3 NOT_RUN. Java scanner comparison marks reverse edge unexpected; two runtime relations unknown in both cases. Python import scanner demonstrates same result for actual Python source.
Mermaid/LikeC4 sources generated but renderers unavailable; k6 generated JS syntax validated with Node; no k6 runtime or JDK compiler/ArchUnit runtime available. See archive test-results.txt and actual reports. These are prototype tests, not production-readiness certification.


---

# ArchSpec 0.4 — Architecture Drift Detection

**Core language / canonical IR: 0.3 (unchanged). CLI / Python distribution: 0.4.0.**

v0.4 consolidates the proposed stabilization, compiler-backed source scanning, architecture report, AI context and self-conformance experiments. The complete core language grammar remains in `ArchSpec-0.3-Language-Reference.md`, bundled unchanged. No new DSL keyword, Java dependency or tool invocation was added to the core.

## 1. Core isolation

The frozen core implementation now lives in `archspec/core/__init__.py` with its original contents unchanged. CLI orchestration lives outside core. The compiler preserves both IR 0.3 and 0.4 contracts. The plugin loader registers optional plugins; Java is invoked only when explicitly selecting java_scanner with backend = "compiler". The basic parser requires Python 3.11+ and standard library only.

New plugin-local files:
- java_scanner/compiler.py / java_scanner/SourceScanner.java: JDK source AST + compiler semantic resolution.
- java_support.py: shared package-name helper for Java plugins.
- html_report.py: comparison graphs, coverage, rule results, origins, optional baseline diff.
- ai_context.py: small component-scoped Markdown context.
- report_support.py: evidence reader and rule formatting.

The bundled plugins are optional by invocation, but packaged together in this lab. Installed third-party plugins still use the entry-point contract from v0.3.

## 2. Java scanner: two backends

Existing configs without backend continue to select lexical scanning (backward compatible). Compiler mode is recommended when a compiler-capable JDK is available (17+, tested on 21).

```toml
[java_scanner]
backend = "compiler"
source_roots = ["module-a/src/main/java", "module-b/src/main/java"]
classpath = ["path/to/local/dependency.jar", "path/to/compiled/classes"]
timeout_seconds = 120
[java_scanner.packages]
ModuleA = "com.example.a"
ModuleB = "com.example.b"
```

Classpath is optional; explicitly empty if unspecified. Supply existing absolute or working-directory-relative paths. For 0.4.1, optional automatic Maven/Gradle resolution is available; see Part 3. Multiple ordinary source roots can be analyzed together; JPMS module-info is rejected rather than silently misanalyzed. This version uses JDK compiler APIs directly, rather than JavaParser, avoiding third-party dependencies. It parses and attributes source, scans resolved type and member references (type declarations, implements/extends, fields, generics, constructor, static/member calls and inferred variable types), and records file, line, column and reference. It does not execute target code, generate target classes or run annotation processors (-proc:none). No implicit fallback to lexical when compiler mode fails.

Compiler errors, unmapped source files, missing required package bindings or missing source units withhold dependency coverage. Observed positive edges may still be reported, but unknown absence is not a PASS. Unused imports are not compiler-mode semantic references. Classes outside mapped components are ignored; scope is bound packages, not the entire classpath. Reflection, dynamic runtime dependency injection, generated source absent from roots, runtime HTTP/SQL and whole-program behavior are not proven. Unmapped code inside roots prevents claiming complete covered_modes. For Lombok or other annotation-generated types, include already generated sources or treat unresolved diagnostics as incomplete.

Run from extracted project:
```sh
python3 -m archspec generate examples/vehicle/architecture/system.arch --plugin java_scanner --config examples/vehicle/compiler-fail.toml --out examples/vehicle/compiler-fail
python3 -m archspec verify examples/vehicle/architecture/system.arch --plugin java_scanner --config examples/vehicle/compiler-pass.toml --rule ClosedDependencies --rule NoCycles --rule WorkshopIndependent --rule ReceptionDependency
```

Second command exits 0 on compliant source; swap to compiler-fail.toml and it exits 1. Full rule set also includes SQL + performance goals, which remain NOT_RUN with source-only evidence.

## 3. Architecture health report

```toml
[html_report]
evidence = "output/java_scanner/evidence.json"
baseline = "architecture-previous/system.arch" # optional
render_graphs = true # optional; default true
```

Generate with --plugin html_report and --out output. It reads independently collected evidence (or reports no evidence if omitted). Outputs report.html, report.json, source-evidence.json, expected.dot, observed.dot; changes.json when baseline is supplied. Graphviz dot optionally embeds SVG; without it or on large graphs, the relation tables are still available. No web server, network request, browser JS or database is needed.

Three models:
1. Previous -> expected: semantic definition changes, such as quality threshold tightening.
2. Expected vs observed: matched, unexpected, not_observed, unknown relations.
3. Rule results: PASS / FAIL / NOT_RUN with evidence scope; unexpected is a difference, not necessarily a violation unless a rule forbids/closes it. Source locations shown for observed edges. Compiler diagnostics and missing coverage displayed.

This is a static HTML prototype, not a browser application. Full transitive impact analysis or history across commits is not yet implemented.

## 4. AI context

```toml
[ai_context]
component = "Workshop"
evidence = "output/java_scanner/evidence.json" # optional
```

Generate with --plugin ai_context. The Markdown output intentionally includes relevant responsibility, operations, incident relations, applicable rules, owned data, quality goals, critical flows, linked ADRs and observed differences. Global graph rules are included. No LLM or MCP integration is required; output can be consumed by any agent. It is a scoped model summary, not a substitute for the global model, and no AI comprehension benchmark has been run.

## 5. Dogfooding and CI

```sh
python3 -m archspec verify examples/self/architecture/system.arch --plugin python_imports --config examples/self/plugins.toml
```

The architecture model covers three mapped Python implementation areas: archspec.core, archspec.plugins, archspec.__main__. Public package facade and sample/test code are outside this declared scope. All 5 rules pass; adding a reverse dependency from Core to PluginRuntime in a temporary copy causes 3 rules to fail. Core and CLI source files have not been modified. `.github/workflows/ci.yml` is a sample GitHub Actions workflow, not deployed to any repository. Tests and source-conformance checks execute locally.

## 6. Measured results

| Check | Actual status |
|---|---|
| Original 63 tests + 17 new tests | 80/80 passed |
| Java compiler AST+symbol resolution, correct source | 4 static dependency PASS; 3 runtime/quality NOT_RUN |
| Java compiler AST+symbol resolution, intentional reverse dependency | 3 FAIL, 1 PASS, 3 runtime/quality NOT_RUN |
| Java missing symbol / unmapped scope | coverage withheld, NOT_RUN when no violation seen |
| Java multi-root, inherited interface, generic type, static member and inferred type | tests passed |
| Java target initializer execution | target not executed; test passed |
| Core self-conformance | 5 PASS |
| Temporary core reverse-import mutation | 3 rule failures detected |
| HTML outputs | parsed structurally; two Graphviz SVGs rendered per report |
| Previous-vs-expected sample | quality threshold 250 -> 200 ms detected |
| k6 JavaScript | Node syntax checks passed; actual k6 runtime unavailable |
| Mermaid sources | bundled parser accepted ERD and sequence; architecture parse blocked by DOM dependency; rendering not verified |
| LikeC4 / ArchUnit / k6 execution | actual external runners unavailable |
| HTML browser visual inspection | Chromium executable absent behind wrapper; not performed |

No production or external user's Java repository was scanned; Java integration experiments are controlled source samples, including multi-root and compiler-error cases. Spring runtime wiring and external test execution are deferred. Maven/Gradle resolution is added in 0.4.1; see Part 3. Test results and generated evidence/report artifacts are included in the archive. Core SHA-256: 78e3824a12f3fbb9cc11b8516794fe04785b4dbf3a39676d4d6e5c0dbcb1e378 (same as v0.3). 


---

# ArchSpec 0.4.1 — Java build resolver

**Core language and IR: 0.3, unchanged. Python library and CLI: 0.4.1.**

The Java scanner can ask Maven or Gradle for production-source and compile-classpath metadata before JDK semantic analysis. It does not merge classpaths: each build module is analyzed separately, then architecture observations are aggregated. Core and CLI orchestration source are unchanged from v0.4.

## Configuration

```toml
[java_scanner]
backend = "compiler"
build = "maven"            # "gradle" or "auto" also supported
project_dir = "."
offline = false
prepare = false
build_timeout_seconds = 180
timeout_seconds = 120

[java_scanner.packages]
Reception = "com.example.reception"
Workshop = "com.example.workshop"
```

- Without build, prior lexical/compiler behavior is unchanged. With build, compiler is selected by default; lexical is rejected.
- auto detects pom.xml or Gradle build/settings files. If both exist, select explicitly.
- Uses executable mvnw/gradlew in project_dir when available, otherwise mvn/gradle on PATH. Optional build_executable overrides it. POSIX wrappers must be executable.
- build_args supplies literal additional trusted arguments, e.g. Maven ["-Pprod"] or Gradle ["-Penv=dev"]. Paths and project_dir resolve relative to current working directory; module_source_roots resolves relative to project_dir.
- offline passes the build tool's offline flag; cached plugins, artifacts and wrapper distribution must already be available. Default allows normal build-tool network behavior. No network is used by the scanner itself.
- prepare=false is metadata-only intent. Maven/Gradle configuration and plugin code may still execute; run only trusted builds. prepare=true explicitly runs Maven install (including local repository writes and normal lifecycle/plugin execution, tests skipped) or Gradle main classes tasks. This may compile/generate code, run processors, download dependencies or update build caches. No auto-build is performed by default.
- Multi-module sibling artifacts must be current and available on the module compile classpath. If they are absent, build/install manually or enable prepare. Maven/Gradle builds are not sandboxed by ArchSpec.
- No manual source_roots/classpath in build mode; use manual compiler mode for explicit custom classpaths.

## Maven

Effective POM is requested per reactor module (including inherited and profile-expanded model). Module discovery follows effective modules. Production sourceDirectory is used; packaging pom is not scanned. dependency:build-classpath with includeScope=compile resolves the module's compile-scope dependencies (including transitive resolution by Maven). The resolver checks every classpath entry exists. Additional source directories added dynamically by plugins are not automatically discovered; explicitly configure existing generated/custom roots:

```toml
[java_scanner.module_source_roots]
"module-a" = ["module-a/target/generated-sources/annotations"]
```

Maven module IDs are project-relative directory paths; root ID ".". Custom compiler include/exclude filters, toolchains, release flags, annotation-generated sources, and JPMS are not mirrored automatically. Use the same JDK/source scope as the build. Maven dependency resolution normally relies on installed reactor artifacts when per-module metadata is requested. Use prepare=true or prepare externally.

## Gradle

A bundled init script registers an ArchSpec metadata task that reads Java plugin main.allJava.srcDirs, main.allJava.files and main.compileClasspath.files for each Java project. It uses the build model rather than parsing Groovy/Kotlin DSL. Actual main source-file selection is preserved. Tests are excluded. Gradle module IDs are Gradle paths, e.g. ":reception". For generated/custom Java sources outside source-set discovery use module_source_roots, keyed by Gradle IDs. Non-Java projects are recorded as skipped. Composite included builds and Android/JPMS/custom non-main source sets are not scanned automatically; use manual compiler mode or additional explicit projects. Project dependency classes/JARs may need preparation. A modern Gradle 8.x/9.x is expected; configuration cache and configure-on-demand disabled for the metadata request.

## CLI

From extracted release root:

```sh
python3 -m archspec generate examples/vehicle/architecture/system.arch --plugin java_scanner --config examples/build-system/maven.toml --out out
python3 -m archspec verify examples/vehicle/architecture/system.arch --plugin java_scanner --config examples/build-system/maven.toml --rule ClosedDependencies --rule NoCycles --rule WorkshopIndependent --rule ReceptionDependency
```

Use examples/build-system/gradle.toml to select Gradle. Example configs have prepare=true for the self-contained two-module example and therefore intentionally run real builds when invoked.

Generated files:
- java_scanner/build-model.json: module IDs, source roots/files, compile classpath and skipped modules, preparation/offline flags. Absolute paths are local metadata; do not publish without review.
- java_scanner/evidence.json: mapped static edges, per-origin module/file/line/column/reference, per-module statistics, diagnostics and covered_modes.

Resolver failures, unavailable tools and missing classpath entries are errors (CLI exit 2), not a silently successful scan. Compiler errors prevent full dependency coverage; known violations can still fail, unknown absence is NOT_RUN. Coverage remains scoped to production Java source in mapped packages. It is not proof of all runtime/framework interactions.

## Validation and limitations

91/91 automated tests passed: 80 inherited + 11 new build resolver tests. The Maven and Gradle processes were simulated with controlled metadata responses because neither executable nor wrapper distribution is installed in this environment. The subsequent JDK compiler analysis is real: tests compile a separate Workshop class with JDK API and resolve it from Reception's module classpath; missing classes yield compiler diagnostics and withhold coverage. Tests also verify per-module separation, Gradle source exclusions, offline/prepare options, missing paths, and rejection of ambiguous/conflicting settings. Real Maven/Gradle smoke tests are supplied in examples/build-system and CI but not executed here. The sample CI workflow is not deployed. Existing external renderer, ArchUnit and k6 runtime limits from 0.4 remain.

Official API references:
- Maven effective POM: https://maven.apache.org/plugins/maven-help-plugin/effective-pom-mojo.html
- Maven compile classpath: https://maven.apache.org/plugins/maven-dependency-plugin/build-classpath-mojo.html
- Gradle Java source sets and compile classpath: https://docs.gradle.org/current/userguide/java_plugin.html


---

# ArchSpec 0.4.2 — Mermaid ERD import

Core language/IR remains 0.3. Library/CLI 0.4.2 adds the optional mermaid_erd_import plugin. No core/CLI grammar changes.

## Purpose

Import existing database diagrams as reviewable ArchSpec fragments, rather than require retyping. Mermaid's ERD is a visual data model, not a complete architecture or database schema. Do not infer service ownership, storage component, missing keys or ambiguous relationship targets. The importer only converts a documented subset.

## Use

First declare a base system with owner/storage components. Example:

```arch
SYSTEM VehicleService
COMPONENT Workshop KIND module
COMPONENT Database KIND database
```

Create plugins.toml:

```toml
[mermaid_erd_import]
source = "examples/erd-import/vehicle.mmd"
owner = "Workshop"
store = "Database"
```

```sh
python3 -m archspec generate examples/erd-import/system.arch --plugin mermaid_erd_import --config examples/erd-import/plugins.toml --out examples/erd-import/generated
```

The plugin emits imported.arch and import-report.json. The fragment is compiled with the preexisting owner/storage component kinds in an isolated validation root; the base model is not changed. Review report warnings, then include or copy the fragment under your architecture root and add IMPORT "path/imported.arch". Existing entity collisions are rejected; no overwrite of the base architecture. See the example merged.arch for a real compiled result.

## Supported input

- erDiagram, one statement per line, optional Markdown mermaid fence, full-line %% comments, direction directives.
- Entity blocks with explicit attributes; basic identifiers including hyphens (hyphens need explicit ArchSpec name mapping). Optional display aliases are retained in report only.
- Field attributes type name [PK, FK, UK] ["comment"], *name notation for PK, and nullable type? notation.
- Exactly one primary key per entity. Unknown or composite/missing keys are errors, never invented.
- Logical types UUID/STRING/INT/DECIMAL/BOOL/DATETIME; common aliases e.g. varchar, text, integer, bigint, numeric, boolean, timestamp. Numeric/string precision and physical constraints are not encoded, with loss warning. Other types require explicit config mapping.
- Symbolic cardinality and --/.. relationship styles with labels. Parent endpoint max-one (required or optional); dependent endpoint 0..1/1/0..many/1..many.
- FK mapping: explicit links first; otherwise a unique FK-marked field with matching type and valid cardinality can link to parent's PK. Optional label-field inference is off by default; enable it for Mermaid exported by ArchSpec (labels name FK fields). Multiple relationships between one pair require distinct field-name labels and infer_label_links=true; ambiguous mappings fail.
- OPTIONAL inferred from optional parent endpoint and UNIQUE from max-one child endpoint. Minimum-one dependent participation and identifying/non-identifying style do not fit the core; report warns and keeps original relation/label. Comments and aliases are report-only. No claim of lossless round trip for all diagrams.
- Many-to-many needs explicit junction entity; bare entities or unbound FK markers are errors. Unsupported syntax (flowchart, sequence diagram, textual cardinality aliases, arrays, multi-line content inside attributes, etc.) is rejected.

## Optional configuration

```toml
[mermaid_erd_import]
source = "schema.mmd"
owner = "Workshop"
store = "Database"
strip_export_prefix = false
infer_label_links = false

[mermaid_erd_import.owners]
CAR = "Vehicle"

[mermaid_erd_import.stores]
CAR = "VehicleDatabase"

[mermaid_erd_import.entity_names]
"ORDER-ITEM" = "OrderItem"

[mermaid_erd_import.field_names]
"ORDER-ITEM.order-id" = "orderId"

[mermaid_erd_import.types]
"date" = "DATETIME"

[mermaid_erd_import.links]
"ORDER-ITEM.order-id" = "ORDER.id"
```

Mappings refer to original Mermaid entity and field IDs; mapped owners/stores must exist in the base model. Explicit links still require a matching ERD relationship, compatible field types and a unique referenced key. To import the project's own ERD use strip_export_prefix=true and infer_label_links=true. Non-FK OPTIONAL fields are not emitted by existing Mermaid exporter, so their original optionality cannot be recovered automatically. Review the report for all lost information.

## Output and validation

import-report.json includes original entities/attributes/comments/aliases, original relationships/cardinalities/styles/labels, mapped names, link mapping method, warning locations and conversion outcome. A successful conversion means the generated subset is valid ArchSpec, not that the DB schema or business rules have been verified.

112 automated tests (91 inherited + 21 importer tests), including genuine compile of merged example, supported-subset export/import IR equality, ambiguous and parallel FK rejection/disambiguation, renamed fields, reverse/optional/unique relations, unknown types, missing/composite keys, invalid owners/stores. Mermaid ERD syntax reference: https://mermaid.js.org/syntax/entityRelationshipDiagram.html

LikeC4 and other Mermaid diagram imports are not included yet. Each can be developed as a separate plugin using the same reviewable fragment/report pattern.


---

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


---

# ArchSpec 0.4.4 — Project-local skill installer

CLI/library version is 0.4.4. Core DSL and IR remain 0.3. The new skills subcommand delegates to a separate SkillInstaller adapter; core compiler is unchanged.

## Installation

Install the supplied wheel in your chosen Python environment, or run Python from the extracted CLI source directory:

```sh
archspec skills install --project /path/to/project
python3 -m archspec skills install /path/to/project
```

The target project directory must already exist. Default installs all three native project-level skill paths:

| Agent | Destination |
|---|---|
| Codex | .agents/skills/archspec/SKILL.md |
| OpenCode | .opencode/skills/archspec/SKILL.md |
| Claude Code | .claude/skills/archspec/SKILL.md |

OpenCode also discovers Codex/Claude-compatible project skill directories; installing all three writes identical native copies, so OpenCode may discover more than one equivalent location. For a single-agent project, select only that agent.

```sh
archspec skills install /path/to/project --agent codex
archspec skills install /path/to/project --agent opencode --agent claude
archspec skills install /path/to/project --dry-run
archspec skills install /path/to/project --force
```

--agent accepts all (default), codex, opencode, claude. --dry-run reports planned actions without writing. --force replaces existing customized/unmanaged skill only after moving it to a retained backup. Unchanged installations do nothing. A clean previously managed installation updates automatically with backup. Conflicting edits block normal installation across all selected agents, before any destination is written. Backups go under .archspec/skill-backups/, not a skill discovery directory. Symlink destination/ancestor is rejected. Existing unrelated skills and global settings, AGENTS.md, CLAUDE.md and agent configuration files are not modified. No agent process is launched, no network call or Python install is required by this command. Output is JSON with action/path and optional backup; errors return exit 2.

## Embedded runtime

Each installed skill contains SKILL.md, agent metadata, references and assets/runtime/run.py plus ArchSpec Python package and Java/Gradle helpers. The source-only runtime is copied from the installed ArchSpec distribution, so there is no recursive wheel embedding. Run directly with Python 3.11+ in the target project's working directory, e.g.:

```sh
python3 .agents/skills/archspec/assets/runtime/run.py validate architecture/system.arch
```

Use the same relative path under .opencode or .claude for those agents. If ArchSpec is already installed in the agent's active environment, use archspec or python3 -m archspec instead. Java compiler, Maven/Gradle and external runtime tools still have their own requirements. This installs project files for native agent discovery; agent apps/CLIs were not launched in this environment. Open a new session in the target project if skill discovery is cached.

## Release validation
Tests exercise real filesystem installation into isolated temporary projects, selective installs, no-op, dry-run, customized conflict, managed upgrades, preserved backups, symlink refusal, and the embedded runtime launcher. The ArchSpec self-conformance model now includes SkillInstaller separately; Core cannot depend on it. No new DSL keyword or plugin import format was added.

Vendor references: https://developers.openai.com/api/reference/cli ; https://opencode.ai/docs/skills ; https://code.claude.com/docs/en/skills .


---

# ArchSpec 0.4.5 — Correctness and stabilization

**Application/library/CLI: 0.4.5. Core DSL and canonical IR: 0.3, unchanged.**
No new DSL keywords, core/CLI behavior changes, plugin formats or Spring DI feature. The compiler, verification semantics and public CLI remain byte-identical to 0.4.4. This release fixes observed field-experiment problems without broadening the language.

## Java package mapping

Existing strict mapping remains default for backwards compatibility. It rejects equal/overlapping prefixes. Opt into nested mappings explicitly:

```toml
[java_scanner]
backend = "lexical" # or compiler; build mode implies compiler
source_roots = ["src/main/java"]
package_matching = "longest_prefix"
exact_packages = ["Bootstrap"]

[java_scanner.packages]
Bootstrap = "com.app"
Owner = "com.app.owner"
Vet = "com.app.vet"
```

- strict: old nonoverlapping prefix behavior.
- longest_prefix: deterministic most-specific matching package prefix, on dot boundaries. Nested bindings supported. Equal package claims always rejected.
- exact: all bindings match the exact package only, not descendant packages.
- exact_packages: mapped component IDs that should match exact package even in longest_prefix mode. In strict mode overlap still rejected; use longest_prefix or exact to permit nested bindings.

Lexical scanner gathers locally declared top-level type names before matching references to actual known packages. Explicit qualified references and imports remain lexical evidence; not all symbols are resolved. Unresolved imports that could belong to exact mappings withhold complete coverage, and JPMS module-info is reported skipped (coverage withheld). Compiler mode uses resolved actual package names. Maven/Gradle forwards the same configuration to each module. ArchUnit generated classifier uses longest package length and exact binding policies; generated test sources still require a real JUnit/ArchUnit runtime.

Evidence now includes backend, package_matching, exact_packages, discovered_files/scanned_file_paths, missing/unmapped and unresolved/skipped paths where applicable. Build-mode evidence includes per-module file lists. HTML report exposes unresolved/skipped diagnostics. Coverage remains scoped: positive observed matches can satisfy required relations despite unrelated incomplete coverage; absence-based rules are NOT_RUN when coverage is absent. An observed forbidden edge still fails under partial evidence.

## Mermaid ERD round-trip

Optional fields now emit TYPE? according to Mermaid 11.16.0+ ERD syntax. PK, UK and FK markers are preserved together, and optional left-side cardinality uses |o. Mermaid rendering of the new syntax requires a compatible renderer; an older Mermaid installation may not accept TYPE?. We verified the ArchSpec parser/importer, not a live compatible external Mermaid renderer.

ArchSpec export also emits a comment of the form:
```text
%% archspec-link E_Order.customerCode REFERENCES E_Customer.code
```

This preserves referenced UNIQUE non-PK field identity. For trusted ArchSpec-generated ERD use:

```toml
[mermaid_erd_import]
source = "generated/mermaid/data.mmd"
owner = "Domain"
store = "Database"
strip_export_prefix = true
infer_label_links = true
read_archspec_metadata = true
```

Owner/store still require explicit mapping as before. Metadata is narrowly parsed and validated; conflicting duplicate metadata/explicit mappings are rejected. If metadata opt-in is absent inferred mappings must agree with comment metadata or import fails rather than silently selecting a different PK. External arbitrary Mermaid still uses its documented subset; titles, identifying roles and unsupported cardinality semantics may remain report-only.

## SQL indexes

- CREATE INDEX with a declared target and basic index column/expression group: nonunique physical index omitted from logical contract; warning preserves original SQL. IF NOT EXISTS and basic USING method syntax supported.
- MySQL inline INDEX / KEY clauses (optional index name, USING): treated as nonunique physical index and documented in import report.
- Single-column unconditional CREATE UNIQUE INDEX on an existing column maps to UNIQUE; physical index properties omitted with warning.
- Composite, expression or partial UNIQUE INDEX cannot be encoded in current DSL and is rejected explicitly. Do not silently remove uniqueness.
- Complex index clauses/dialect-specific options outside this subset remain errors. SQL is never executed or engine-validated. Composite keys and keyless junction tables remain unsupported; do not manufacture synthetic keys. Full original Petclinic DDL still rejected on composite uniqueness.

## Verified results

172 automated tests passed (151 inherited + 21 stabilization tests). These include real JDK exact package resolution, overlap/duplicate/boundary/partial coverage tests, consistent generated ArchUnit mapping, OPTIONAL + non-PK FK + multiple key marker round-trip, nonunique and unique index tests, negative composite/partial/expression/PKless checks and core incomplete-evidence negative control.

Real Spring Petclinic regression, tree SHA 1a87d2987d2cb7bd4247859db286b068cad1c40c (public upstream unchanged):
- Previous v0.4.4 mapped 27 of 30 source files, with 3 bootstrap files unmapped when scanning whole root.
- v0.4.5 proposed expanded contract + explicit exact-root/prefix-child mapping: 30/30 mapped, 0 unmapped and 0 unresolved references, 4 static lexical dependency edges, 7 selected rules PASS. The two additional bootstrap edges were explicitly admitted in the expanded experimental contract; not upstream ADRs.
- PostgreSQL/MySQL original schemas now reach precise composite-key diagnostic after physical nonunique indexes handled. Reduced projections omit the original junction table and unrepresentable uniqueness constraint only; retain 7 PostgreSQL and 5 MySQL nonunique indexes as warnings. Both yield identical IR of 6 entities, 22 fields, 3 FK links.
- Previously 13 OPTIONAL attributes were lost on Mermaid round-trip; now entities, fields, links and stores IR all identical (0 attribute differences).
- Java compiler full Petclinic classpath, external Maven/Gradle/ArchUnit/k6 execution and Mermaid/LikeC4 rendering are not available here; do not claim those tests passed. No DI plugin. Existing source scanner lexical evidence is not runtime conformance.

Read examples/petclinic-stabilization/README.md for reproduced evidence and precise limits. Source snapshot manifest included, original upstream Java files not redistributed. This release is the planned stopping point, not a new round of feature development.
