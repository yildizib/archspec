# ArchSpec 0.4.5.4 — Complete Language and Plugin Reference

**Release:** 0.4.5.4 · **Language/IR:** 0.3 (legacy), 0.4 (composite keys) · **Runtime:** Python 3.11+ · **Built-in plugins:** 14

ArchSpec is a concise, declarative architecture contract language. It describes software structure, logical data ownership, relationships, important flows, architecture rules, quality targets and decisions. The compiler checks internal consistency and produces a canonical intermediate representation (IR). Independent plugins generate artifacts or collect and compare implementation evidence.

This reference describes the current release, not a roadmap. All examples use fictional systems, generic identifiers and project-relative paths. Unless otherwise noted, commands run from the project root.

## Contents

**Part I — Language reference**
1. Language principles and lexical rules
2. Keywords and symbols
3. Complete grammar
4. Statement reference and examples
5. Complete working architecture example
6. Modular compilation and canonical IR
7. Conformance and fitness functions
8. Language boundaries

**Part II — Plugin reference**
9. Plugin architecture and CLI
10. Built-in plugin inventory
11. Visualization and conversion: Mermaid, LikeC4, ERD import, LikeC4 import, SQL DDL import
12. Source analysis and schema verification: Java Scanner, Python Imports, Java JPA Scanner, Schema Verify
13. Fitness test generation: ArchUnit, k6
14. Reporting and context: Diff, HTML Report, AI Context
15. External plugin development

**Part III — Using the tool**
16. Python library and CLI quick reference
17. Skill installation and use

---

# Part I — Language reference

## 1. Language principles and lexical rules

- One statement per line, using UTF-8 text files with the `.arch` extension.
- Keywords and identifiers are case-sensitive. Keywords are uppercase; component kinds and relation modes are lowercase.
- Blank lines and `#` comments outside quoted strings are ignored. Indentation is cosmetic.
- Identifiers (`ID`) match `[A-Za-z][A-Za-z0-9_]*`. Qualified identifiers (`QID`) have exactly two ID parts separated by one dot, e.g. `Orders.Create`.
- Text literals use shell-style quoting (Python `shlex`); quote strings containing spaces. Prefer double quotes.
- Comma-separated identifier lists form a single token; do not put spaces around commas.
- Numeric thresholds must be finite and nonnegative. Percentage thresholds must be in 0–100.
- Exactly one SYSTEM statement belongs in the root file; the compiled system must contain at least one component. Referenced declarations may appear later in the model.
- The language is declarative: it does not execute flows, deploy applications, query databases or run tests.

## 2. Keywords and symbols

### 2.1 Statement keywords

| Keyword | Purpose |
|---|---|
| SYSTEM | Name the architecture contract |
| IMPORT | Include another local architecture file |
| COMPONENT | Declare a software or infrastructure element |
| OPERATION | Name an operation owned by a component |
| RELATION | Declare a typed directed relationship |
| FLOW | Begin an ordered interaction flow |
| STEP | Add a declared relation to a flow |
| END | End a flow |
| ENTITY | Declare a logical data entity |
| FIELD | Declare an entity field |
| UNIQUE | Declare composite uniqueness |
| LINK | Declare foreign-key-like reference |
| STORE | Associate an entity with a database component |
| RULE | Declare an architectural fitness rule |
| QUALITY | Declare a measurable quality target |
| DECISION | Record an architectural decision and its enforcement references |

### 2.2 Clause keywords and field flags

| Keyword | Used in |
|---|---|
| KIND, WITHIN, DESCRIPTION | COMPONENT |
| FROM, TO, VIA | RELATION and FORBID rule |
| CALL | STEP |
| OWNER | ENTITY |
| TYPE | FIELD |
| PK, OPTIONAL, UNIQUE | FIELD flags |
| REFERENCES | LINK |
| IN | STORE |
| FORBID, REQUIRE, RELATION | RULE |
| CLOSED, ACYCLIC, DEPENDENCIES | RULE |
| TARGET, METRIC | QUALITY |
| BECAUSE, ENFORCED_BY | DECISION |

### 2.3 Component kinds

| Kind | Intended meaning |
|---|---|
| actor | Human or external participant represented as an actor |
| system | System-level component |
| container | Application or logical container boundary |
| module | Internal module |
| service | Service |
| adapter | Adapter to another boundary |
| port | Interface boundary |
| database | Logical database component |
| queue | Messaging infrastructure |
| external | External component |
| ui | User interface |
| worker | Background worker |

Kinds describe architecture; they do not imply deployment or framework behavior.

### 2.4 Relation modes

| Mode | Meaning |
|---|---|
| dependency | Static code or architectural dependency |
| call | Modeled operation call |
| http | HTTP interaction |
| sql | SQL/database interaction |
| publish | Message or event publication |
| consume | Message or event consumption |

A static dependency is not a runtime interaction. Declared relationships are expectations, not observed evidence. RELATION alone does not require an observed edge; specify REQUIRE RELATION if existence is mandatory.

### 2.5 Logical field types and flags

| Type | Meaning |
|---|---|
| UUID | Universally unique identifier |
| STRING | Text |
| INT | Integer family |
| DECIMAL | Decimal/numeric family |
| BOOL | Boolean |
| DATETIME | Date/time family |

These are logical types, not database-specific storage definitions. Length, precision, scale, collation, defaults and ORM semantics are not part of the core DSL.

| Flag | Meaning |
|---|---|
| PK | Member of the entity's primary key |
| OPTIONAL | Nullable/optional logical field |
| UNIQUE | Independently unique field |

Multiple PK fields define one composite primary key; its individual members are not automatically unique. PK and OPTIONAL cannot be combined.

### 2.6 Metrics and operators

| Metric | Unit |
|---|---|
| P95_LATENCY_MS | Milliseconds |
| ERROR_RATE_PCT | Percentage |
| RECOVERY_SECONDS | Seconds |
| MUTATION_SCORE_PCT | Percentage |

Comparison operators: `<`, `<=`, `=`, `!=`, `>=`, `>`.

## 3. Complete grammar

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

Each top-level statement terminates at the end of its line; flow steps and END occupy separate lines. ID, QID, TEXT, number and NL are lexical tokens. Semantic constraints below supplement the grammar.

## 4. Statement reference and examples

### 4.1 SYSTEM and IMPORT

```arch
SYSTEM OrderService
IMPORT "components.arch"
IMPORT "data.arch"
IMPORT "rules.arch"
```

Only the root may declare SYSTEM. Imports resolve relative to the file containing IMPORT. The referenced files must remain inside the root directory after resolving symbolic links and must have the `.arch` extension. Duplicate imports are included once, cycles are rejected, and IMPORT cannot occur inside FLOW. There is no namespace/visibility system; declarations share one model.

### 4.2 COMPONENT

```arch
COMPONENT StoreApp KIND container
COMPONENT Orders KIND module WITHIN StoreApp DESCRIPTION "Order processing"
COMPONENT Database KIND database
```

A component ID is unique. WITHIN refers to an existing component. Containment cycles fail compilation. DESCRIPTION is optional. A component's kind is not an implementation or deployment guarantee.

### 4.3 OPERATION

```arch
OPERATION Orders.Create
OPERATION Database.Save
```

The operation ID has two parts: owner component and operation name. The owner must exist. Signatures, parameters, return types, exceptions and HTTP routes are not modeled in the DSL.

### 4.4 RELATION

```arch
RELATION ordersDb FROM Orders TO Database VIA sql
RELATION ordersCatalog FROM Orders TO Catalog VIA call
RELATION ordersCatalogDep FROM Orders TO Catalog VIA dependency
```

Each relation ID and directed `(from,to,mode)` triple must be unique; both components must exist. A static dependency from a component to itself is rejected. Different modes between the same components are distinct relationships. Do not substitute a dependency edge for a runtime interaction.

### 4.5 FLOW, STEP and END

```arch
FLOW CreateOrder
    STEP ordersCatalog CALL Catalog.Find
    STEP ordersDb CALL Database.Save
END
```

Flows are ordered, nonempty lists of relations. STEP references an existing RELATION. A CALL operation, when present, must belong to the relation's target and use mode call, http or sql. A publish or consume step can be represented without CALL. Dependency relations are not valid flow steps. Flows cannot span files. The compiler validates individual steps; it does not execute them or prove end-to-end continuity, timing or business preconditions.

### 4.6 ENTITY, FIELD and STORE

```arch
ENTITY Customer OWNER Orders
FIELD Customer.id TYPE UUID PK
FIELD Customer.email TYPE STRING UNIQUE
FIELD Customer.displayName TYPE STRING OPTIONAL
STORE Customer IN Database
```

OWNER identifies a declared component. FIELD identifies a declared entity and field name. Every entity needs at least one non-optional PK member. Flags must be distinct. STORE is optional, one per entity; its target must be a database component. Ownership is logical responsibility, distinct from persistence.

### 4.7 LINK and composite keys

```arch
ENTITY Purchase OWNER Orders
FIELD Purchase.id TYPE UUID PK
FIELD Purchase.customerId TYPE UUID
LINK Purchase.customerId REFERENCES Customer.id
STORE Purchase IN Database
```

The referencing and referenced field types must match. Referenced fields must form the complete primary key, one independently UNIQUE field, or a declared composite UNIQUE tuple.

Composite key example:

```arch
ENTITY Parent OWNER Orders
FIELD Parent.tenant TYPE INT PK
FIELD Parent.id TYPE INT PK
ENTITY Child OWNER Orders
FIELD Child.id TYPE INT PK
FIELD Child.tenant TYPE INT
FIELD Child.parentId TYPE INT
LINK Child.tenant,Child.parentId REFERENCES Parent.tenant,Parent.id
UNIQUE Child.tenant,Child.parentId
```

UNIQUE requires at least two distinct fields from one entity. LINK requires equal-length lists of distinct fields, with each side belonging to one entity. Field pairs are preserved; primary-key and unique identity are logical/set-based. The canonical IR sorts pairs by the source field and sorts tuple UNIQUE identifiers. A composite PK member alone is not unique unless it also has an independent UNIQUE declaration. Do not invent surrogate keys for keyless tables. Keyless tables may be represented in plugin-local schema evidence, not as core entities.

### 4.8 RULE

```arch
RULE CatalogIndependent FORBID FROM Catalog TO Orders VIA dependency
RULE OrdersCatalogRequired REQUIRE RELATION ordersCatalogDep
RULE ClosedDependencies CLOSED DEPENDENCIES
RULE NoCycles ACYCLIC DEPENDENCIES
```

| Rule | Compilation checks | Evidence checks |
|---|---|---|
| FORBID | Known component IDs; declaration must not contradict it | The forbidden directed triple must not exist |
| REQUIRE RELATION | Referenced relation must exist in the contract | That triple must be observed |
| CLOSED DEPENDENCIES | Valid rule syntax | Every observed dependency triple must be declared |
| ACYCLIC DEPENDENCIES | Declared dependency graph must be acyclic | Observed dependency graph must be acyclic |

CLOSED and ACYCLIC concern static dependency mode only; they do not close HTTP, SQL or message relationships. A known violation can fail even under partial evidence. See section 7 for coverage behavior.

### 4.9 QUALITY

```arch
QUALITY OrderLatency TARGET Orders.Create METRIC P95_LATENCY_MS <= 200
QUALITY OrderErrors TARGET Orders.Create METRIC ERROR_RATE_PCT < 1
```

TARGET must identify an existing operation. Rules and quality targets share an ID space. QUALITY describes a threshold, not a measured result. Core verification returns NOT_RUN for quality targets in this release. External tests must execute independently; k6 can generate tests for supported metrics.

### 4.10 DECISION

```arch
DECISION ModularDesign BECAUSE "Preserve independent module boundaries" ENFORCED_BY ClosedDependencies,NoCycles
```

BECAUSE must contain nonempty text. ENFORCED_BY is optional and references existing distinct RULE or QUALITY IDs. Decisions associate rationale with enforceable expectations; they do not create new rule semantics.

## 5. Complete working architecture example

Save the following as `architecture/system.arch`:

```arch
SYSTEM OrderService
COMPONENT CustomerActor KIND actor
COMPONENT StoreApp KIND container
COMPONENT Orders KIND module WITHIN StoreApp DESCRIPTION "Order processing"
COMPONENT Catalog KIND module WITHIN StoreApp DESCRIPTION "Product information"
COMPONENT Database KIND database
COMPONENT Events KIND queue

OPERATION Orders.Create
OPERATION Catalog.Find
OPERATION Database.Save

RELATION submit FROM CustomerActor TO Orders VIA http
RELATION findProduct FROM Orders TO Catalog VIA call
RELATION saveOrder FROM Orders TO Database VIA sql
RELATION orderCreated FROM Orders TO Events VIA publish
RELATION ordersCatalogDep FROM Orders TO Catalog VIA dependency

FLOW CreateOrder
    STEP submit CALL Orders.Create
    STEP findProduct CALL Catalog.Find
    STEP saveOrder CALL Database.Save
    STEP orderCreated
END

ENTITY Customer OWNER Orders
FIELD Customer.id TYPE UUID PK
FIELD Customer.email TYPE STRING UNIQUE
FIELD Customer.displayName TYPE STRING OPTIONAL
STORE Customer IN Database

ENTITY Purchase OWNER Orders
FIELD Purchase.id TYPE UUID PK
FIELD Purchase.customerId TYPE UUID
FIELD Purchase.total TYPE DECIMAL
LINK Purchase.customerId REFERENCES Customer.id
STORE Purchase IN Database

RULE CatalogIndependent FORBID FROM Catalog TO Orders VIA dependency
RULE OrdersCatalogRequired REQUIRE RELATION ordersCatalogDep
RULE ClosedDependencies CLOSED DEPENDENCIES
RULE NoCycles ACYCLIC DEPENDENCIES
QUALITY OrderLatency TARGET Orders.Create METRIC P95_LATENCY_MS <= 200
QUALITY OrderErrors TARGET Orders.Create METRIC ERROR_RATE_PCT < 1
DECISION ModularDesign BECAUSE "Preserve independent module boundaries" ENFORCED_BY ClosedDependencies,NoCycles
```

Validate and compile:

```sh
python3 -m archspec validate architecture/system.arch
python3 -m archspec compile architecture/system.arch --out generated
```

The compiler writes `generated/ir.json`. A successful compilation proves contract consistency, not implementation conformance.

## 6. Modular compilation and canonical IR

A modular project may use:

```text
architecture/
  system.arch
  components.arch
  interactions.arch
  data.arch
  rules.arch
```

`system.arch`:

```arch
SYSTEM OrderService
IMPORT "components.arch"
IMPORT "interactions.arch"
IMPORT "data.arch"
IMPORT "rules.arch"
```

Move declarations from the complete example to their corresponding files without duplicating SYSTEM. Import order and file splitting do not change the canonical model when semantics are identical.

The public Python function `compile_file(path)` returns a JSON-compatible dictionary. `canonical(model)` returns deterministic sorted JSON. Standard keys: version, system, components, operations, relations, flows, entities, fields, links, stores, rules, quality, decisions.

- Models with only single-column keys use IR version `0.3`.
- Models using a composite PK, UNIQUE tuple or LINK tuple use IR version `0.4`.
- IR 0.4 optionally includes `unique_keys`, a map of canonical comma-joined qualified names to arrays.
- Link pairs remain a string-key/string-value map; tuple field IDs are comma-joined.
- Source paths and line numbers are diagnostics, not semantic IR content.
- Core requires Python's standard library only. No plugin executes during compilation.

## 7. Conformance and fitness functions

The model is the expected architecture. Evidence is independently collected observation; it is never an automatic rewrite of the model.

### 7.1 Core evidence contract

```json
{
  "scope": "Static dependency analysis of selected source packages",
  "covered_modes": ["dependency"],
  "relations": [
    {"from": "Orders", "to": "Catalog", "mode": "dependency"}
  ]
}
```

Each observed relation uses known component IDs and a supported mode. Optional collector metadata may include source origins and diagnostics. covered_modes records asserted coverage; it is not proof of completeness.

### 7.2 Comparison categories

| Category | Meaning |
|---|---|
| matched | Expected and observed |
| unexpected | Observed but not declared |
| not_observed | Expected but absent in a covered mode |
| unknown | Expected but absent in an uncovered mode |

An unexpected relation is not automatically a failure: an applicable forbidden or closed rule must be violated. An absent declared relation is not automatically a failure: REQUIRE must demand it.

### 7.3 Fitness rule evaluation and status

| Status | Meaning |
|---|---|
| PASS | Supported rule satisfied within available evidence |
| FAIL | Known violation, even if unrelated evidence is partial |
| NOT_RUN | Missing coverage or unsupported evaluation |

A positively observed required edge can satisfy REQUIRE even under partial coverage. Absence-based rules need covered modes to pass. A dependency cycle is a concrete failure and its path is reported. Core quality targets remain NOT_RUN. A generator's successful execution is not test success.

For the complete example, save the evidence above as `evidence.json`:

```sh
python3 -m archspec verify architecture/system.arch --evidence evidence.json \
  --rule CatalogIndependent --rule OrdersCatalogRequired \
  --rule ClosedDependencies --rule NoCycles
```

All four selected dependency rules pass in that evidence scope. Adding an observed Catalog → Orders dependency creates known violations including the forbidden edge, closed dependency violation and dependency cycle. Omitting dependency coverage and observations leaves absence-based checks NOT_RUN.

### 7.4 CLI exit status for verify

| Code | Meaning |
|---|---|
| 0 | All selected rules PASS |
| 1 | At least one selected rule FAIL |
| 2 | Invalid arguments, specification, configuration or evidence; tool error |
| 3 | No FAIL but at least one NOT_RUN |

Repeat `--rule` to select known rule/quality IDs. Without selections, all rules and quality goals are considered. Schema verification has its own report and status; see section 12.4.

## 8. Language boundaries

Not part of the 0.4.5.4 core: typed operation signatures, variables, expressions, conditional flows, state machines, transaction/event delivery guarantees, deployment topology, REST API contracts, arbitrary database DDL, physical data types, concrete DI wiring or actual runtime behavior. Represent these separately or validate them with appropriate independent evidence. Older DSL syntax is not automatically migrated. Do not weaken an approved architecture simply to obtain a passing result.

---

# Part II — Plugin reference

## 9. Plugin architecture and CLI

Plugins operate on compiled IR and a separate configuration dictionary. They are opt-in; each gets a deep copy of the model and configuration. Plugin execution neither edits the input architecture nor creates new core keywords. Plugin-specific evidence and metadata stay outside the core IR.

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin mermaid --plugin likec4 --out generated

python3 -m archspec generate architecture/system.arch \
  --plugin java_scanner --config plugins.toml --out generated
```

Each plugin writes into `generated/<plugin>/`. Configuration lives in a TOML section named after the plugin. Paths in configuration are relative to the invocation working directory unless the individual option says otherwise. Use separate generation invocations when a later plugin consumes earlier output; generation stages all selected outputs before writing. Use fresh output directories so older files do not remain and masquerade as current artifacts.

Only a plugin emitting compatible core `evidence.json` can be passed to core verify with `--plugin`. Schema plugins deliberately do not emit that format.

## 10. Built-in plugin inventory

| Plugin | Category | Principal output |
|---|---|---|
| mermaid | Diagram generation | Mermaid architecture, ERD and sequence diagram sources |
| likec4 | Diagram generation | LikeC4 architecture source |
| mermaid_erd_import | Model conversion | Reviewable ArchSpec fragment or structural draft + report |
| likec4_import | Model conversion | Reviewable architecture fragment + report |
| sql_ddl_import | Model conversion | Reviewed logical schema fragment + report |
| java_scanner | Source analysis | Static component dependency evidence |
| python_imports | Source analysis | Static import dependency evidence |
| java_jpa_scanner | Source analysis | Plugin-local schema evidence |
| schema_verify | Evidence verification | Directed schema verification JSON and Markdown |
| archunit | Fitness test generation | JUnit/ArchUnit Java test source + status |
| k6 | Fitness test generation | k6 JavaScript test source + status |
| diff | Semantic comparison | Canonical model differences |
| html_report | Reporting | HTML/JSON conformance report |
| ai_context | Context generation | Component-scoped Markdown |

## 11. Visualization and conversion plugins

### 11.1 mermaid — Mermaid diagram generator

**Input:** compiled IR. No configuration needed.

**Features:**
- Architecture flowchart with component kinds and relation IDs/modes.
- ERD when entities exist; PK, UK and FK flags, OPTIONAL type suffix (`TYPE?`), composite-aware relationship projection.
- One sequence diagram per modeled flow.
- Metadata comments preserve exact foreign-key target fields (including non-PK UNIQUE keys) and composite unique tuples for supported reimport.

```sh
python3 -m archspec generate architecture/system.arch --plugin mermaid --out generated
```

Output:
- `generated/mermaid/architecture.mmd`
- `generated/mermaid/data.mmd` (when entities are present)
- `generated/mermaid/flow_CreateOrder.mmd` (for the example flow).

Illustrative ERD extract:

```mermaid
erDiagram
    E_Customer {
        UUID id PK
        STRING email UK
        STRING? displayName
    }
    E_Purchase {
        UUID id PK
        UUID customerId FK
        DECIMAL total
    }
    E_Customer ||--o{ E_Purchase : "customerId"
    %% archspec-link E_Purchase.customerId REFERENCES E_Customer.id
```

OPTIONAL field rendering requires a Mermaid renderer supporting `TYPE?` syntax (11.16.0+). The plugin generates diagram text; rendering is external. Diagram cardinality is a logical projection and does not prove SQL constraints or runtime interactions.

### 11.2 likec4 — LikeC4 architecture generator

**Input:** compiled IR. No configuration needed.

**Features:**
- Emits specification element kinds, nested model containment, descriptions and directed relationships.
- Uses `c_` prefixes and relationship labels `relationId / mode`.
- Generates an index view including the model.

```sh
python3 -m archspec generate architecture/system.arch --plugin likec4 --out generated
```

Output: `generated/likec4/architecture.c4`. The plugin generates source, not a rendered diagram. It does not add deployment or runtime facts to the model.

### 11.3 mermaid_erd_import — Mermaid ERD importer

**Input:** Mermaid ERD and a base ArchSpec contract declaring owner/store components.

#### Strict logical-schema mode (default)

Create a base `architecture/import-base.arch`:

```arch
SYSTEM OrderService
COMPONENT Orders KIND module
COMPONENT Database KIND database
```

Create `schema/domain.mmd`:

```mermaid
erDiagram
    CUSTOMER {
        uuid id PK
        string email UK
    }
    PURCHASE {
        uuid id PK
        uuid customerId FK
    }
    CUSTOMER ||--o{ PURCHASE : "customerId"
```

`plugins.toml`:

```toml
[mermaid_erd_import]
source = "schema/domain.mmd"
owner = "Orders"
store = "Database"
```

```sh
python3 -m archspec generate architecture/import-base.arch \
  --plugin mermaid_erd_import --config plugins.toml --out generated
```

Outputs `imported.arch` and `import-report.json` under `generated/mermaid_erd_import/`. Review the report, copy the fragment under the architecture root, add an IMPORT of that relative file, and validate the merged contract. The base is not modified. Existing entity collisions are rejected.

**Supported input:** `erDiagram`, optional Markdown fence/BOM/frontmatter, full-line comments, direction directives, entity blocks and distinct repeated attributes, display aliases (report only), PK/FK/UK markers, starred PK names, nullable types, composite PKs, standard symbolic and textual cardinality aliases, uppercase O markers, presentation styles/classes and common logical type aliases. Explicit types may be mapped. Physical size/precision is not represented in core.

FK mapping is explicit first; otherwise a unique compatible FK-marked field and cardinality may allow inference. Label-field inference is opt-in. Multiple relationships between a pair need distinct field-name labels and inference or unambiguous explicit mappings. A relationship's required/optional parent and max-one child can imply OPTIONAL/UNIQUE; minimum-one child participation and identifying styles are report-only. Ambiguous mappings, missing PKs, unbound FK markers, unsupported syntax and many-to-many without an explicit junction are rejected in strict mode. Composite mappings require explicit field tuples (or trusted exporter metadata); implicit inference is limited to single-column targets. Optional composite FKs require explicit nullable attributes; no SQL MATCH semantics are inferred.

Configuration options:
| Option | Purpose |
|---|---|
| source | Input ERD path |
| mode | strict (default) or structural |
| owner, store | Default existing owner and optional database storage |
| owners, stores | Per-entity overrides using original entity IDs |
| entity_names, field_names | Rename source IDs (e.g. hyphenated names) |
| types | Explicit Mermaid-type to ArchSpec-type mapping |
| links | Explicit original FK field or tuple to target field or tuple |
| strip_export_prefix | Strip ArchSpec-generated E_ prefix |
| infer_label_links | Enable FK label inference |
| read_archspec_metadata | Read validated ArchSpec link/unique comments |

Example mapping:

```toml
[mermaid_erd_import.entity_names]
"ORDER-ITEM" = "OrderItem"
[mermaid_erd_import.field_names]
"ORDER-ITEM.order-id" = "orderId"
[mermaid_erd_import.types]
date = "DATETIME"
[mermaid_erd_import.links]
"ORDER-ITEM.order-id" = "ORDER.id"
```

Mappings use original ERD identifiers; owners/stores must exist in the base model; explicit FK mapping still needs compatible types and a unique target. To reimport an ArchSpec-generated ERD with full available metadata:

```toml
[mermaid_erd_import]
source = "generated/mermaid/data.mmd"
owner = "Orders"
store = "Database"
strip_export_prefix = true
infer_label_links = true
read_archspec_metadata = true
```

Example metadata:

```text
%% archspec-link E_Child.tenant,E_Child.parentId REFERENCES E_Parent.tenant,E_Parent.id
%% archspec-unique E_Child.tenant,E_Child.parentId
```

Metadata is validated; conflicting declarations fail rather than silently selecting a different target. Without opt-in, inferred mappings must agree with link metadata.

#### Structural mode — relationship-only diagrams

```toml
[mermaid_erd_import]
source = "schema/relationships.mmd"
mode = "structural"
```

```mermaid
erDiagram
    CUSTOMER ||--o{ PURCHASE : places
    PURCHASE }o--o{ PRODUCT : contains
```

Returns `structural-draft.json` and `import-report.json`, retaining actual declared attributes, both cardinalities, labels and unresolved relationships. Does **not** emit `imported.arch`. It does not fabricate columns, PKs, FK tuples or ownership. A structural draft is not a verified physical schema. Enrich it before strict import; many-to-many is permitted as structural information.

### 11.4 likec4_import — LikeC4 logical-model importer

**Features:** converts a supported line-oriented logical-model subset into reviewable ArchSpec components and relations. Nested elements, relative/qualified endpoints, multiline and triple-quoted descriptions, named arrows, relationship property blocks and unique descendant resolution are supported. Presentation properties, specifications, views, deployment and notes are reported or skipped, not interpreted as verified runtime behavior. External imports, ambiguous IDs/relations, unsupported model syntax and collisions fail.

Example `architecture/model.c4`:

```text
model {
    shop = container "Store" {
        backend = module "Orders"
        db = database "Database"
    }
    shop.backend -> shop.db "Persists orders"
}
```

Create a separate base `architecture/likec4-base.arch` with non-colliding component IDs:

```arch
SYSTEM OrderService
COMPONENT Existing KIND module
```

Example TOML:

```toml
[likec4_import]
source = "architecture/model.c4"
default_mode = "call"
[likec4_import.kinds]
component = "module"
[likec4_import.component_names]
"shop.backend" = "Orders"
[likec4_import.relation_modes]
"shop.backend->shop.db" = "sql"
[likec4_import.relation_ids]
"shop.backend->shop.db" = "PersistOrders"
```

```sh
python3 -m archspec generate architecture/likec4-base.arch \
  --plugin likec4_import --config plugins.toml --out generated
```

For this import, use a base architecture with a non-colliding existing component, or use standalone mode:

```sh
python3 -m archspec.plugins.likec4_import --source architecture/model.c4 \
  --system OrderService --config plugins.toml --out generated/likec4_import
python3 -m archspec validate generated/likec4_import/imported.arch
```

The normal generate path emits a fragment plus `import-report.json`; standalone mode emits a root with SYSTEM. Full source IDs must map to unique ArchSpec component IDs. A relationship mode must be explicitly mapped or provided by the configured default; labels do not determine the mode. Relationship mappings may use source path, target path and exact label for parallel relationships.

#### Multiple files and extend

```toml
[likec4_import]
sources = ["architecture/spec.c4", "architecture/context.c4", "architecture/components.c4", "architecture/views.c4"]
default_mode = "call"
note_kinds = ["note"]
merge_parallel_relations = true
[likec4_import.kinds]
component = "module"
[likec4_import.component_names]
"shop.api-worker" = "ApiWorker"
```

The order and source list are explicit; forward extensions resolve after base definitions, including extension chains. Top-level model `extend target { ... }` supports exact qualified target IDs. Unresolved targets, duplicate definitions, ambiguous relationships and ID collisions fail. Selected note kinds exclude note elements and their relationships from compiled architecture while retaining them in the report. Parallel same-mode relationships may be aggregated with merge_parallel_relations; original relations are retained. Use `archspec_export = true` only for the known ArchSpec exporter conventions (c_ prefixes and relation ID/mode labels). Standalone CLI supports repeated `--source`.

### 11.5 sql_ddl_import — SQL DDL and migration importer

**Input:** SQL text plus base contract with owner/store components. Supports PostgreSQL, MySQL, SQL Server (`mssql`) and Oracle in the documented logical-schema subset. Never executes SQL, reads an external SOURCE include, or connects to a database.

Example `db/schema.sql`:

```sql
CREATE TABLE customers (
    id BIGINT PRIMARY KEY,
    email VARCHAR(200) NOT NULL UNIQUE
);
CREATE TABLE purchases (
    id BIGINT PRIMARY KEY,
    customer_id BIGINT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);
```

```toml
[sql_ddl_import]
source = "db/schema.sql"
dialect = "postgresql"
owner = "Orders"
store = "Database"
script_mode = "strict"
```

```sh
python3 -m archspec generate architecture/import-base.arch \
  --plugin sql_ddl_import --config plugins.toml --out generated
```

The output `imported.arch` is compiled against isolated existing owner/store component kinds. Review `import-report.json` before importing the fragment. It contains source DDL, logical/physical type metadata, table/key mappings, links, warnings and validation status. Successful conversion proves the modeled fragment compiles, not DB engine equivalence.

#### Supported types, identifiers and constraints

- CREATE TABLE (including IF NOT EXISTS) and supported ALTER TABLE ADD declarations; statement delimiters including standalone GO (SQL Server) and / (Oracle).
- Single/composite PK, unique fields and composite UNIQUE, inline/table-level FKs. Omitted referenced columns map to the parent PK in stored source order. MySQL requires table-level FOREIGN KEY because inline REFERENCES may not enforce a constraint.
- FK arity, field existence, logical type compatibility and referenced uniqueness are checked. Referenced target must be uniquely resolved within input; no search-path inference.
- PostgreSQL unquoted identifiers fold to lowercase, Oracle to uppercase, quoted identifiers keep case. MySQL/SQL Server identifier case is matched as parsed. Qualified table names are supported; default entity ID is final name segment; collisions require explicit mapping.
- NULL/NOT NULL, PK non-nullability, logical default nullable. SQL Server unspecified nullability requires explicit assumption `default_nullable = true` or `false` (mssql only).
- Identity/generation, defaults, CHECK, common FK actions, clustering, storage options and comments are accepted only in their supported subset and reported as physical omissions.
- Nonunique CREATE INDEX and MySQL inline INDEX/KEY are retained in report, not logical keys. Unconditional UNIQUE INDEX on one or several columns maps to logical uniqueness. Partial unique indexes in migration mode are recorded without unconditional uniqueness; expression/partial cases outside supported modes are rejected.
- Unknown/binary/custom types require an explicit supported logical mapping. Size, collation, charset, storage engine, constraint names and width are not part of core.

| Dialect | Example logical aliases |
|---|---|
| PostgreSQL | uuid, serial/bigserial, varchar/text, timestamp/timestamptz |
| MySQL | bigint/int/tinyint/mediumint, varchar/text/longtext, datetime/timestamp |
| SQL Server | uniqueidentifier, nvarchar/nchar/ntext, bit, datetime2/datetimeoffset, money |
| Oracle | NUMBER, VARCHAR2/NVARCHAR2, CLOB/NCLOB, DATE, TIMESTAMP |

SQL Server timestamp/rowversion is not interpreted as DATETIME without explicit mapping. Oracle NUMBER uses logical DECIMAL, not inferred bounded integer. Logical compatibility is not proof of physical width or precision compatibility.

Optional mappings:

```toml
[sql_ddl_import.owners]
"public.customers" = "Orders"
[sql_ddl_import.stores]
"public.customers" = "Database"
[sql_ddl_import.entity_names]
"public.order_item" = "OrderItem"
[sql_ddl_import.field_names]
"public.order_item.item_id" = "itemId"
[sql_ddl_import.types]
custom_type = "STRING"
```

Mappings use original SQL names. Existing components must be specified; optional storage must be a database.

#### Script modes

| Mode | Scope |
|---|---|
| strict | Supported schema DDL; unsupported statements fail |
| ddl_only | Project explicitly recognized DDL while reporting omitted setup/DML/view/drop/client statements; not migration-state reconstruction |
| migration | Materialize supported final logical schema across explicitly ordered sources |

Migration example:

```toml
[sql_ddl_import]
dialect = "postgresql"
owner = "Orders"
store = "Database"
script_mode = "migration"
sources = ["db/V1.sql", "db/V2.sql", "db/V3.sql"]
```

The source list is explicit, not filename-sorted. Single-file source also works. Supports CREATE TABLE, ADD COLUMN, ADD named/table constraints, PostgreSQL-style ALTER COLUMN TYPE (USING retained but not evaluated), SET/DROP NOT NULL, SET/DROP DEFAULT, DROP named constraints, DROP unkeyed columns without modeled dependencies, comma-separated alterations. Supported DML and COMMENT ON are warnings, not executed. Constraints must satisfy core rules in the final projected schema.

Dialect-specific ALTER constructs (MySQL MODIFY/CHANGE, SQL Server ALTER COLUMN, Oracle MODIFY), DROP TABLE/INDEX, RENAME, database-assigned constraint names, procedural SQL and advanced storage features are not fully supported. Unsupported mutations fail closed. Keyless tables cannot become core entities; do not manufacture keys. For keyless static schema comparison use schema_verify instead.

When a procedural migration has been independently reviewed, a manually supplied static projection can be tied to the original SHA-256:

```toml
[sql_ddl_import.reviewed_projections."db/V2.sql"]
sha256 = "REPLACE_WITH_ACTUAL_SHA256"
projection = "reviewed/V2-schema.sql"
```

The importer does not create or approve the projection. Original and projected source hashes are recorded. A changed hash rejects the import. REVIEWED_PROJECTION is conditional, not unconditional migration correctness. Composite unique groups/physical sizes/defaults are not fully available in the current report for schema verification.

## 12. Source analysis and schema verification plugins

### 12.1 java_scanner — Java static dependency scanner

**Purpose:** derive observed component dependencies from Java source. The scanner is independent of the core compiler and does not establish runtime HTTP, SQL, messaging or DI behavior.

#### Lexical backend

Default (also selected with `backend = "lexical"`). No target build/JVM needed for lexical analysis.

```toml
[java_scanner]
backend = "lexical"
source_roots = ["src/main/java"]
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

Recognizes imports, static/wildcard imports and explicit qualified references, ignoring comments, literals and text blocks. Records source origins. Locally declared types assist package mapping. Unused imports count as lexical references; shadowing and unresolved symbols prevent claims of semantic type resolution. Eligible Java Unicode escapes are translated before tokenization, including repeated u, backslash parity and CR/LF normalization; malformed escapes or unsupported non-ASCII code identifiers are rejected. JPMS descriptors are reported as skipped and withhold complete coverage; use compiler mode instead.

#### Compiler backend

```toml
[java_scanner]
backend = "compiler"
source_roots = ["src/main/java"]
classpath = ["lib/dependency.jar", "build/classes"]
timeout_seconds = 120
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

Uses the JDK compiler API to parse and attribute Java source, detecting resolved type/member references in declarations, extends/implements, fields, generics, constructor/member/static calls and inferred variable types. Origins include file, line, column and reference. No application code execution, target class emission or annotation processor execution. Requires a full compiler-capable JDK 17+; older release profiles need corresponding platform data. The classpath is optional and empty by default. `backend = "auto"` selects compiler; no silent fallback if compiler analysis fails. Configure `java = "java"` or a trusted executable override if needed.

Compiler errors, missing/unmapped packages or source files, unresolved classpaths and skipped units can withhold coverage. Positive evidence may still be reported. Reflection, runtime DI, generated code outside the scanned source scope and transitive runtime behavior are not proved. Include existing generated sources explicitly when needed.

#### Package matching (both backends)

```toml
[java_scanner]
backend = "lexical"
source_roots = ["src/main/java"]
package_matching = "longest_prefix"
exact_packages = ["Bootstrap"]
[java_scanner.packages]
Bootstrap = "example.app"
Orders = "example.app.orders"
Catalog = "example.app.catalog"
```

| Setting | Behavior |
|---|---|
| strict (default) | Reject equal/overlapping package prefixes |
| longest_prefix | Most specific package match on dot boundaries; nested mappings allowed |
| exact | All mappings match the exact package |
| exact_packages | Listed component IDs match only their exact package |

Equal package claims are always rejected. In strict mode, overlapping prefixes remain invalid even with exact_packages; opt into longest_prefix/exact. Lexical unresolved references that may belong to exact mappings withhold coverage. Compiler mapping uses resolved package names. ArchUnit shares the mapping policy.

#### Compilation profiles

Choose either release or source/target:

```toml
[java_scanner]
backend = "compiler"
source_roots = ["src/main/java"]
release = 8
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

Alternative:

```toml
[java_scanner]
backend = "compiler"
source_roots = ["src/main/java"]
source = 8
target = 8
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

release selects javac --release and platform API checks; source/target select syntax/class version with current JDK APIs and do not prove runtime compatibility. Profiles are mutually exclusive. Common values include 8, 17, 21 and Maven 1.8 notation. Explicit global profiles override inference. A manual project_dir may read literal local POM properties, not effective parent/profile expansion. Unsupported platform/profile is an error, not a default fallback. Evidence records profiles and release source.

#### Build metadata resolution

Optional Maven/Gradle build mode resolves production sources and compile classpath separately per module; it does not merge all module classpaths. A source file cannot belong to multiple analyzed modules.

```toml
[java_scanner]
backend = "compiler"
build = "maven"
project_dir = "."
prepare = false
offline = false
build_timeout_seconds = 180
timeout_seconds = 120
cache_dir = ".archspec/cache/java"
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

build accepts maven, gradle or auto; auto rejects ambiguous simultaneous Maven/Gradle detection. Executable wrappers are preferred where available, otherwise tools on PATH; build_executable overrides this. build_args supplies trusted literal arguments. offline passes the tool's offline flag. With build, compiler is selected by default and lexical is rejected; manual source_roots/classpath are not used in live build mode.

**Trust boundary:** metadata configuration/resolution may execute build/plugin code; use live build mode only with trusted projects. prepare=false does not automatically build but also cannot guarantee freshness of existing binaries. prepare=true explicitly runs Maven install (tests skipped) or Gradle main classes and may compile, generate code, execute processors, download artifacts or write build caches. The JPA scanner in section 12.3 does not use this build resolver.

- Maven: effective POM per reactor module, inherited/profile-expanded model, sourceDirectory and compile-scope dependency classpath. Packaging pom is not scanned. Module IDs are relative directories, root ".". Reactor artifacts must be available.
- Gradle: bundled init script collects main Java source roots/files and compileClasspath per Java project, preserving actual main source selection. Module IDs are Gradle paths, e.g. ":orders". Non-Java projects skipped; tests excluded. Composite builds, Android/custom source sets and toolchains are not automatically reproduced.
- Generated/custom roots may be added explicitly. Build manifests record skipped modules and binary artifact freshness; resolution errors are errors, not PASS.

Optional per-module overrides, keyed by actual module ID:

```toml
[java_scanner.module_source_roots]
orders = ["orders/target/generated-sources/annotations"]
[java_scanner.module_profiles.orders]
source = 8
target = 8
[java_scanner.module_classpaths]
orders = ["lib/extra.jar"]
[java_scanner.module_paths]
orders = ["lib/modular.jar"]
```

module_source_roots are relative to project_dir. Module-specific classpath/module-path and compiler settings refine module analysis.

#### Read-only build manifest

Instead of live build invocation, supply a manifest:

```toml
[java_scanner]
backend = "compiler"
build_model = "build-model.json"
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

```json
{
  "project_dir": ".",
  "modules": [
    {
      "id": "catalog",
      "directory": "catalog",
      "source_roots": ["src/main/java"],
      "classpath": [],
      "release": 11
    },
    {
      "id": "orders",
      "directory": "orders",
      "source_roots": ["src/main/java"],
      "classpath": ["lib/catalog.jar"],
      "source": 11,
      "target": 11
    }
  ]
}
```

Use existing artifacts; paths in module manifests resolve relative to module directory unless specified otherwise. Source roots must remain within project_dir. Optional source_files restricts selected units; module_path may identify additional modular artifacts. build_model is read-only and cannot be combined with live build/prepare. Live build generation produces build-model.json alongside evidence.

#### JPMS

Compiler mode can analyze module-info.java and records requires, exports, opens, uses, provides, qualifiers and source lines. Named modules receive sourcepath roots and separate compiler invocations when using build manifests. JARs with module descriptors (including multi-release descriptors) or Automatic-Module-Name may be moved to module path for named source modules; supply explicit module_path for other automatic modules.

```toml
[java_scanner.jpms_modules]
Orders = "example.orders"
Catalog = "example.catalog"
```

Only explicitly mapped requires edges are projected into ordinary dependency evidence. Other directives remain metadata. Visible sources may assist symbol resolution without becoming selected observed source bodies. JPMS resolution errors withhold coverage.

#### Incremental evidence cache

```toml
[java_scanner]
backend = "compiler"
source_roots = ["src/main/java"]
cache_dir = ".archspec/cache/java"
[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

Opt-in trusted local content-addressed cache, scoped to a full compilation group (one module in build mode), not independent file-level semantic guesses. Key includes implementation/core fingerprint, contract/config, source content and selection, classpath/module-path contents, JDK runtime/platforms and POM inference input. Input changes are rechecked, corrupt records miss, incomplete/error evidence is not reused, writes are atomic. Named module cache includes visible source inventory. Dependent modules invalidate when actual binary classpaths change; rebuild those artifacts deliberately. Do not use untrusted shared cache directories.

#### CLI and output

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin java_scanner --config plugins.toml --out generated
python3 -m archspec verify architecture/system.arch \
  --plugin java_scanner --config plugins.toml \
  --rule ClosedDependencies --rule NoCycles
```

- `evidence.json`: observed static edges, origins, scope, covered_modes, backend, mapped/unmapped components, diagnostics, file inventory and profile information; module and cache metadata where applicable.
- `build-model.json`: manifest for build mode.
- Full dependency coverage is scoped to the configured roots and required component bindings. No source scanning proves runtime interactions. Quality and uncovered modes remain NOT_RUN.

### 12.2 python_imports — Python static dependency scanner

**Features:** parses mapped Python modules using the standard AST, detects absolute imports and resolvable relative imports, maps cross-component references to dependency edges, does not execute modules. Package bindings must be nonoverlapping and unique. Missing required code-like component coverage withholds covered dependency mode.

```toml
[python_imports]
source_root = "src"
[python_imports.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin python_imports --config plugins.toml --out generated
python3 -m archspec verify architecture/system.arch \
  --plugin python_imports --config plugins.toml --rule ClosedDependencies
```

Output: `generated/python_imports/evidence.json`. Dynamic imports, reflection, monkey-patching and runtime behavior are not established. Unsupported/invalid syntax produces an error rather than running the module.

### 12.3 java_jpa_scanner — Java JPA source scanner

`java_jpa_scanner` reads Java source roots using the Java compiler **parse** API (JDK 17+ with source launcher/compiler module; syntax support depends on JDK version). It launches only the bundled parser helper; it does not build the repository, perform type attribution, run annotation processors or execute the application's classes. No Maven, Gradle, JPA library or JDBC connection is needed.

```toml
[java_jpa_scanner]
source_roots = ["src/main/java"]
naming = "snake_case" # explicit assumption: only implicit names transformed; identity is default
# default_schema = "public" # optional, only if appropriate
# timeout_seconds = 120
```

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin java_jpa_scanner --config plugins.toml --out generated
```

Output: `generated/java_jpa_scanner/schema-evidence.json`. It contains entities, tables, scalar mappings, keys, unique groups, FK tuples, JPA relation declarations, source origins (file/line/class/member), source path/SHA-256 manifest, parse diagnostics and unresolved mapping issues. It does not emit core `evidence.json`; a schema mapping is not a component dependency observation.

Example Java entity:

```java
package example.orders;

import jakarta.persistence.Entity;
import jakarta.persistence.Table;
import jakarta.persistence.Id;
import jakarta.persistence.Column;

@Entity
@Table(name = "customers")
class Customer {
    @Id
    Long id;
    @Column(nullable = false, unique = true, length = 200)
    String email;
}
```

The scanner records the declared table, columns, identifier, explicit nullability, uniqueness and length without launching the application.

Supported initial subset:
- `jakarta.persistence` and `javax.persistence` annotations with explicitly imported or qualified names, including wildcard imports with lexical (not semantic) resolution.
- `Entity`, `Table` (literal name/schema), `MappedSuperclass`, inherited IDs/columns, field and basic JavaBean property access, `Id`, `Column`, `Basic(optional=false)`, `Transient`.
- Literal explicit nullability, positive uniqueness, length/precision/scale, table unique groups and common Java/SQL type families.
- `ManyToOne`, `OneToOne`, inverse `mappedBy`, `OneToMany` with explicit join column, explicit `JoinTable` joins, `JoinColumn(s)`, including FK source and target columns. Join tables need not have PKs; no artificial PKs are added.
- Simple literal standard `columnDefinition` types, enum STRING/ORDINAL.
- No unverified defaults are treated as explicit constraints. A default implicit column naming strategy is an assumption, not an observed provider configuration.

Unsupported/unresolved mapping cases remain PARTIAL: embedded IDs/objects, IdClass semantics, entity inheritance, secondary tables, attribute/association overrides, converters, element collections, LOB, complex columnDefinitions/constant expressions, custom FK policy, implicit join table names or columns, unresolved targets/access/superclasses, parser errors and missing entities. XML mappings, Hibernate extension semantics, custom naming strategies, generated schema semantics and annotation symbol resolution are outside the initial scope; choose source roots and reviewed name mappings appropriate to the application. COMPLETE means the supported scan subset emitted no detected issues, not that an ORM provider or a live database validated the model.

### 12.4 schema_verify — Independent schema verification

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
path = "schema/customer.mmd"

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
python3 -m archspec generate architecture/system.arch \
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

#### Plugin-local evidence contract

`format = "archspec.schema-evidence/v1"`, `producer`, `status` (COMPLETE/PARTIAL), `tables` dictionary keyed by physical name. Each table includes `columns` (name → type family, nullable/unique or null for unknown, origins), `primary_key` (column list, [] no declared PK, null unknown), `unique_groups` (list of column lists or null), `origins`. Foreign keys are a list of records with `from_table`, `from_columns`, `to_table`, `to_columns`, or null for unavailable. List ordering within FK tuples is significant. Optional per-facet coverage flags distinguish unsupported uniqueness from known table/column existence. An external producer can supply this neutral contract; it need not be a Java plugin.


#### Example: comparing JPA and SQL

Save the generic Customer entity above with JPA imports in the configured source root. For matching SQL save the following as `db/schema.sql`:

```sql
CREATE TABLE customers (
    id BIGINT PRIMARY KEY,
    email VARCHAR(200) NOT NULL UNIQUE
);
```

For the direct ERD comparison, save this independently specified logical projection as `schema/customer.mmd`:

```mermaid
erDiagram
    customers {
        int id PK
        string email UK
    }
```

Run the JPA scanner first, then schema verification using the named source config. The SQL pair can pass while the partial ERD pair has NOT_RUN checks.

A matching SQL snapshot supplies table, column, primary-key and unique/nullability/type-family evidence. A changed column name or incompatible known type produces FAIL; a missing physical fact with insufficient evidence remains NOT_RUN. JPA and schema verification run independently of architecture relation verification.

## 13. Fitness test generation plugins

### 13.1 archunit — JUnit/ArchUnit test generator

**Purpose:** translate static architecture dependency rules into Java test code. It generates tests but does not compile or execute them.

```toml
[archunit]
package_matching = "strict"
[archunit.packages]
Orders = "example.orders"
Catalog = "example.catalog"
```

The package matching options follow section 12.1, including longest_prefix and exact_packages. Supported rules: dependency FORBID/REQUIRE, CLOSED and ACYCLIC dependencies. Tests inspect actual classes from bound packages; missing bound classes cause an assertion failure. Rules without sufficient mappings or unsupported interaction/quality rules receive NOT_RUN generation status.

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin archunit --config plugins.toml --out generated
```

Output: `ArchitectureConformanceTest.java` when supported test methods exist; `generation-report.json` with per-rule generation status.

Copy the generated source into the intended project's test source set, add JUnit Jupiter and ArchUnit test dependencies, and run the trusted project's test suite. Generated source uses Java 11+ constructs. Test execution and interpreting its results are separate from ArchSpec generation and the source-only Java scanner. No automatic Java test runtime is invoked.

### 13.2 k6 — Performance fitness test generator

**Purpose:** transform supported QUALITY targets into k6 scripts. Supports P95_LATENCY_MS and ERROR_RATE_PCT for configured operation endpoints; percent error threshold is converted to a fraction. RECOVERY_SECONDS and MUTATION_SCORE_PCT remain declaration-only.

```toml
[k6]
base_url = "http://localhost:8080"
[k6.targets."Orders.Create"]
path = "/orders"
method = "POST"
body = { productId = "DEMO", quantity = 1 }
expected_statuses = [201]
vus = 2
duration_seconds = 10
```

Use positive integer virtual users/duration, nonempty expected HTTP status list, valid HTTP(S) base URL and relative endpoint path starting with "/". Supported HTTP methods: GET, POST, PUT, PATCH, DELETE, HEAD. Non-GET/HEAD operations require explicit body configuration. A target can override base_url. No request is performed by generation.

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin k6 --config plugins.toml --out generated
```

Outputs a JavaScript file per supported metric (e.g. `OrderLatency.js`) and `generation-report.json`. Unsupported/missing targets and generated-but-not-executed checks remain NOT_RUN.

Execute the generated script only against a suitable authorized test environment, with appropriate test data:

```sh
k6 run generated/k6/OrderLatency.js
```

The external k6 execution determines performance results. Core QUALITY checks remain NOT_RUN in this release; generation success is not an observed performance result.

## 14. Reporting and context plugins

### 14.1 diff — Semantic model comparison

Compares two compiled contracts and emits changes by category and ID, with before/after values.

```sh
python3 -m archspec diff architecture/system.arch baseline/system.arch
```

Or generate a file:

```toml
[diff]
baseline = "baseline/system.arch"
```

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin diff --config plugins.toml --out generated
```

Output: `generated/diff/diff.json`. File moves or import restructuring alone do not create semantic changes. This is neither Git history inspection nor transitive impact analysis.

### 14.2 html_report — Architecture conformance report

**Features:** shows expected architecture, observed relations, comparison categories, scoped architecture-rule results, source origins, evidence coverage and scanner diagnostics. An optional baseline comparison shows architecture changes independently of implementation drift.

```toml
[html_report]
evidence = "generated/java_scanner/evidence.json"
baseline = "baseline/system.arch"
render_graphs = true
```

Both evidence and baseline are optional. Without supplied evidence, no observed coverage is invented. Graphviz dot is optional; when available and graph size is within supported bounds, SVG diagrams can be embedded. Tables remain useful without Graphviz.

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin html_report --config plugins.toml --out generated
```

Outputs report.html, report.json, source-evidence.json, expected.dot, observed.dot; changes.json if baseline provided. Open report.html in a browser. No server is needed. The report uses core architecture relation evidence, not schema-evidence JSON.

An unexpected edge is a difference, not necessarily a rule violation. Coverage limits, selected Java backend/profile, module inventory, JPMS directives, skipped/unmapped files, compiler diagnostics and cache state are shown where present. Reported source origins may contain environment-specific data when generated from a real project; review/redact before sharing.

### 14.3 ai_context — Scoped architecture context generator

**Purpose:** provide compact Markdown context for a selected component. No external AI API or model is invoked.

```toml
[ai_context]
component = "Orders"
evidence = "generated/java_scanner/evidence.json"
```

```sh
python3 -m archspec generate architecture/system.arch \
  --plugin ai_context --config plugins.toml --out generated
```

Output: `generated/ai_context/Orders.md`. Contains component responsibility, operations, incident declared relations, applicable rules and global dependency constraints, quality targets, critical flows, owned entities/storage, linked decisions, observed differences and verification scope. Evidence is optional. This is a scoped model summary; consult the full architecture when changing cross-component contracts.

## 15. External plugin development

Third-party plugins are registered through Python package entry points:

```toml
[project.entry-points."archspec.plugins"]
my_view = "example_plugin:generate"
```

Implement the following contract:

```python
def generate(model, config):
    return {"summary.txt": model["system"] + "\n"}
```

Plugins receive deep copies of the canonical IR and their config, and return a dictionary of relative output file names to UTF-8 text. The registry rejects invalid/escaping output paths and unknown or ambiguous entry points. Plugins are trusted installed local code, executed in-process when explicitly selected; they are not sandboxed or downloaded by the compiler.

Core-compatible evidence producers return `evidence.json` in the format from section 7. Plugins may instead define independent data formats (e.g. schema-evidence/v1) with their own verifier and status. Do not treat plugin-specific metadata as fields of the canonical core IR.

---

# Part III — Using the tool

## 16. Python library and CLI quick reference

### 16.1 Install and run

Requires Python 3.11+. The core and ordinary Python runtime have no third-party runtime dependencies. Java compiler/JPA parsing, live build resolution, diagram rendering and external test execution have separate tool requirements.

From the extracted source distribution with local build tooling available:

```sh
python3 -m pip install --no-build-isolation --no-deps --no-index .
archspec --help
```

Or install the supplied wheel from its distribution:

```sh
python3 -m pip install --no-deps --no-index dist/archspec_experimental-0.4.5.4-py3-none-any.whl
```

The `archspec` command and `python3 -m archspec` are equivalent entry points. Use the latter directly from the extracted CLI source directory without installation.

### 16.2 Commands and arguments

| Command | Required/optional arguments | Output |
|---|---|---|
| validate | source | Validate contract syntax/semantics |
| compile | source --out directory | ir.json |
| generate | source --plugin name (repeatable) --out directory [--config file] | Per-plugin artifact directories |
| verify | source (--evidence file or --plugin name) [--config file] [--rule ID ...] | Core conformance JSON; exit status 0/1/2/3 |
| diff | source baseline | Semantic differences JSON |
| skills install | project path or --project path, optional --agent, --dry-run, --force | Project-local skill installation JSON |

Example end-to-end workflow:

```sh
python3 -m archspec validate architecture/system.arch
python3 -m archspec compile architecture/system.arch --out generated
python3 -m archspec generate architecture/system.arch --plugin mermaid --plugin likec4 --out generated
python3 -m archspec generate architecture/system.arch --plugin java_scanner --config plugins.toml --out generated
python3 -m archspec verify architecture/system.arch --evidence generated/java_scanner/evidence.json --rule ClosedDependencies
python3 -m archspec generate architecture/system.arch --plugin html_report --config plugins.toml --out generated
```

For schema verification, separately generate java_jpa_scanner and schema_verify, then inspect the schema report status. Core verify does not consume schema evidence. For imported models, review fragments and reports before merging under the architecture root.

### 16.3 Library API

```python
from archspec import compile_file, canonical, verify
from archspec.plugins import render

model = compile_file("architecture/system.arch")
ir_text = canonical(model)

artifacts = render("mermaid", model, {})
diagram = artifacts["architecture.mmd"]

evidence = {
    "scope": "Selected component dependency observations",
    "covered_modes": ["dependency"],
    "relations": [
        {"from": "Orders", "to": "Catalog", "mode": "dependency"}
    ]
}
report = verify(model, evidence)
```

The library returns model dictionaries, canonical JSON strings or artifact dictionaries. Callers control persistence and orchestration. SpecError represents a rejected contract/configuration/evidence, not a runtime test failure.

## 17. Skill installation and use

### 17.1 What the ArchSpec skill provides

A portable, project-local set of instructions, references and embedded source runtime for coding agents. It explains how to define, validate, generate, analyze and compare architecture contracts. It includes SKILL.md, agent metadata, reference documents, Python source-only runtime and bundled Java/Gradle helpers. It does not add language keywords or a fifteenth plugin. It does not require an installed wheel when using the embedded launcher.

### 17.2 Installation

Install directly using the CLI from the intended project directory:

```sh
python3 -m archspec skills install .
```

The target directory must already exist. Default installs all three native project-local paths:

| Agent | Project-local skill path |
|---|---|
| Codex | .agents/skills/archspec/SKILL.md |
| OpenCode | .opencode/skills/archspec/SKILL.md |
| Claude Code | .claude/skills/archspec/SKILL.md |

Select only the desired agents, if preferred:

```sh
python3 -m archspec skills install . --agent codex
python3 -m archspec skills install . --agent opencode --agent claude
python3 -m archspec skills install . --dry-run
```

The standalone skill ZIP can also be extracted so its archspec directory sits beneath the intended agent's native skills directory. Preserve the complete folder structure.

OpenCode may discover compatible skills from multiple native locations; install only the intended agent(s) when duplicate discovery is undesirable. The installer does not modify global configuration, unrelated skills, AGENTS.md or CLAUDE.md. It does not launch an agent, execute a build or install Python packages.

### 17.3 Updating an installed skill

Unchanged managed installs are no-ops. A clean older managed installation updates with a retained backup. Customized/unmanaged conflicts block normal installation across chosen targets. Symlink destinations or ancestors are rejected.

```sh
python3 -m archspec skills install . --dry-run
python3 -m archspec skills install . --agent codex --force
```

Use --force only for an intentional replacement after reviewing the customization; backups remain under `.archspec/skill-backups/`. Installation returns JSON with action, destination and backup when applicable. Start a fresh agent session if its discovery cache does not pick up the new skill.

### 17.4 Embedded CLI (no wheel installation required)

From the target project's root, for a Codex-native installation:

```sh
python3 .agents/skills/archspec/assets/runtime/run.py validate architecture/system.arch
python3 .agents/skills/archspec/assets/runtime/run.py compile architecture/system.arch --out generated
python3 .agents/skills/archspec/assets/runtime/run.py generate architecture/system.arch --plugin mermaid --out generated
```

For OpenCode or Claude Code, use the corresponding project-relative skill directory from section 17.2. If the active environment already has ArchSpec installed, `archspec` or `python3 -m archspec` is also valid. External tools still require their own installation and trusted configuration.

### 17.5 Example instructions for a coding agent

- "Use ArchSpec to inspect the system architecture and validate its contract. Do not modify the approved architecture."
- "Generate Mermaid and LikeC4 views from the existing contract."
- "Run Java source dependency analysis for the configured packages and report any declared-rule violations with evidence. Do not execute the application."
- "Use java_jpa_scanner and schema_verify to compare source-declared JPA mappings with the existing SQL and ERD. Report PASS, FAIL and NOT_RUN separately; do not invent missing mappings."
- "After an intentional architecture change, compare the old and new contracts, validate the new root and regenerate the affected artifacts."

### 17.6 Recommended skill workflow

1. Read the existing .arch root, imported files and plugin TOML; identify the approved expected model.
2. Define or revise only authorized architecture declarations; keep expected and observed evidence separate.
3. Validate and compile the contract before generating artifacts.
4. Run selected source scanners or importers; review scope, diagnostic messages and unsupported features.
5. Run the appropriate core or independent plugin-local verification. Never interpret NOT_RUN as PASS.
6. Correct implementation drift or separately propose an intentional architecture change.
7. Produce scoped diagrams/reports/context and summarize evidence, limitations and changes.

The skill guides repeatable architecture work; it is not a substitute for engineering review or actual functional/runtime testing.
