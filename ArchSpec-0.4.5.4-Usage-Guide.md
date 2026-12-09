# ArchSpec 0.4.5.4 — Usage Guide

**Architecture as code · CLI · CI/CD · AI-assisted development**

This guide explains how to integrate ArchSpec into an existing software project. It uses a fictional Java application and project-relative paths. For complete language syntax and all plugin options, see the **ArchSpec 0.4.5.4 Complete Language Reference**.

## 1. What ArchSpec does

ArchSpec defines the expected architecture as a versioned contract and compares independently collected evidence with that contract. It can generate architecture views, executable test sources and reports.

```mermaid
flowchart TD
    A["Architecture contract"] --> B["Validate and compile"]
    B --> C["Collect source evidence"]
    C --> D["Verify architecture rules"]
    C --> E["Verify schema"]
    D --> F{"Quality gate"}
    E --> F
    F -->|PASS| G["Continue delivery"]
    F -->|FAIL| H["Stop and correct drift"]
    F -->|NOT_RUN| I["Review coverage"]
```

ArchSpec does not replace the application's compiler, integration tests, database validation or deployment tools. Static dependency evidence is not proof of runtime behavior.

## 2. Project structure and installation

Suggested repository layout:

```text
my-project/
  architecture/
    system.arch
    plugins.toml
  src/
    main/
      java/
      resources/
  db/
    schema.sql
  tools/
    archspec_experimental-0.4.5.4-py3-none-any.whl
  ci/
    architecture-check.sh
  .github/
    workflows/
      architecture.yml
  generated/
```

The wheel is included in the ArchSpec Python Library and CLI distributions. Place it under a versioned tools directory or obtain the same pinned artifact from an internal package registry. Use Python 3.11 or newer.

Install into a dedicated Python environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps \
  tools/archspec_experimental-0.4.5.4-py3-none-any.whl
.venv/bin/archspec --help
```

The example uses a POSIX shell. On other platforms use the corresponding virtual environment executable. In subsequent examples, activate the environment or put its executable directory on PATH.

Alternative without a global installation: from the extracted CLI source directory, run `python3 -m archspec --help`, or use the embedded skill launcher described in section 10.

Commit the approved architecture, configuration and CI scripts. Treat generated artifacts as build outputs, normally excluded from version control unless explicitly needed for a reviewed baseline. Pin the ArchSpec distribution version in CI.

## 3. Define an architecture contract

Create `architecture/system.arch`:

```arch
SYSTEM OrderService

COMPONENT Orders KIND module
COMPONENT Catalog KIND module
COMPONENT Database KIND database

OPERATION Orders.Create
OPERATION Catalog.Find
OPERATION Database.Save

RELATION ordersCatalog FROM Orders TO Catalog VIA dependency
RELATION lookup FROM Orders TO Catalog VIA call
RELATION persist FROM Orders TO Database VIA sql

FLOW CreateOrder
    STEP lookup CALL Catalog.Find
    STEP persist CALL Database.Save
END

ENTITY Customer OWNER Orders
FIELD Customer.id TYPE INT PK
FIELD Customer.email TYPE STRING UNIQUE
STORE Customer IN Database

RULE CatalogIndependent FORBID FROM Catalog TO Orders VIA dependency
RULE CatalogRequired REQUIRE RELATION ordersCatalog
RULE ClosedDependencies CLOSED DEPENDENCIES
RULE NoCycles ACYCLIC DEPENDENCIES
DECISION ModuleIsolation BECAUSE "Keep catalog independent of order processing" ENFORCED_BY CatalogIndependent,NoCycles
```

This contract allows Orders to depend on Catalog, prohibits the reverse dependency, requires the declared dependency to exist and prohibits unexpected dependencies and cycles.

The call and SQL relationships describe intended interactions, not runtime measurements. They are not required observations unless a corresponding rule explicitly requires them. The logical data entity does not itself check database contents.

Larger projects can split declarations into imported files, e.g. components.arch, relationships.arch, flows.arch, data.arch and rules.arch. SYSTEM remains in the root file.

## 4. Configure independent evidence collectors

Create `architecture/plugins.toml`:

```toml
[java_scanner]
backend = "lexical"
source_roots = ["src/main/java"]

[java_scanner.packages]
Orders = "example.orders"
Catalog = "example.catalog"

[java_jpa_scanner]
source_roots = ["src/main/java"]
naming = "snake_case"

[schema_verify.sources.jpa]
kind = "evidence"
path = "generated/java_jpa_scanner/schema-evidence.json"

[schema_verify.sources.sql]
kind = "sql"
dialect = "postgresql"
path = "db/schema.sql"

[[schema_verify.comparisons]]
expected = "jpa"
actual = "sql"
strict_extra = false

[html_report]
evidence = "generated/java_scanner/evidence.json"
render_graphs = false

[ai_context]
component = "Orders"
evidence = "generated/java_scanner/evidence.json"
```

Replace package mappings and source roots with the application's actual structure. All required code-like architectural components must be mapped and observed to claim complete dependency coverage. A missing mapping or unresolved source can result in NOT_RUN.

- **Lexical Java scanner:** source imports and explicit references, no JVM or target compilation needed. May count unused imports; not semantic symbol resolution.
- **Compiler Java scanner:** JDK-based semantic source analysis; configure `backend = "compiler"`, classpath and appropriate release/profile if needed. Full JDK 17+ required. Do not use build resolution on untrusted code; the default manual mode does not execute the application.
- **Java JPA scanner:** independent source AST parser, Java 17+ with compiler support required. Does not compile target classes, execute annotation processors, invoke Maven/Gradle or connect to a database.

The naming configuration is explicit: snake_case transforms implicit names, not a discovery of provider-specific naming behavior.

### Optional sample source for a reproducible trial

Use these generic files only in a disposable sample project, not to overwrite existing application classes.

`src/main/java/example/catalog/Product.java`:

```java
package example.catalog;
public class Product {}
```

`src/main/java/example/orders/OrderService.java`:

```java
package example.orders;
import example.catalog.Product;
public class OrderService {
    private Product product;
}
```

`src/main/java/example/orders/Customer.java`:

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

`db/schema.sql`:

```sql
CREATE TABLE customers (
    id BIGINT PRIMARY KEY,
    email VARCHAR(200) NOT NULL UNIQUE
);
```

No JPA dependency is required to scan this sample, because the JPA plugin parses source syntax rather than building the application. Compiling the actual sample application would require the Java/JPA dependencies.

## 5. Local CLI workflow

### Validate, compile and visualize

```sh
archspec validate architecture/system.arch
archspec compile architecture/system.arch --out generated

archspec generate architecture/system.arch \
  --plugin mermaid --plugin likec4 --out generated
```

Outputs include:

- generated/ir.json
- generated/mermaid/architecture.mmd
- generated/mermaid/data.mmd
- generated/mermaid/flow_CreateOrder.mmd
- generated/likec4/architecture.c4

The diagram sources require compatible external renderers for graphical rendering.

### Inspect static dependencies and run architecture fitness checks

```sh
archspec generate architecture/system.arch \
  --plugin java_scanner \
  --config architecture/plugins.toml \
  --out generated

archspec verify architecture/system.arch \
  --evidence generated/java_scanner/evidence.json \
  --rule CatalogIndependent \
  --rule CatalogRequired \
  --rule ClosedDependencies \
  --rule NoCycles
```

Alternatively, collect and verify evidence in one command:

```sh
archspec verify architecture/system.arch \
  --plugin java_scanner --config architecture/plugins.toml \
  --rule ClosedDependencies
```

The first approach preserves evidence as an artifact. If Catalog starts depending on Orders, the forbidden dependency, closed-dependency and cycle rules can fail independently.

### Generate a conformance report

```sh
archspec generate architecture/system.arch \
  --plugin html_report --plugin ai_context \
  --config architecture/plugins.toml --out generated
```

Open generated/html_report/report.html. The report distinguishes declared and observed relations, known violations, missing observations and uncovered modes. The AI context file is generated/ai_context/Orders.md.

### Compare architecture versions

```sh
archspec diff architecture/system.arch baseline/system.arch
```

The baseline must be an independently retained architecture contract. This compares semantic declarations, not Git history or application behavior.

## 6. Schema verification

```mermaid
flowchart TD
    A["Java JPA source"] --> B["java_jpa_scanner"]
    B --> C["Schema evidence"]
    C --> F["schema_verify"]
    D["SQL schema or migration report"] --> F
    E["Optional Mermaid ERD"] --> F
    F --> G["Schema verification report"]
```

Run in two separate commands, because the verifier consumes a file produced by the scanner.

```sh
archspec generate architecture/system.arch \
  --plugin java_jpa_scanner \
  --config architecture/plugins.toml --out generated

archspec generate architecture/system.arch \
  --plugin schema_verify \
  --config architecture/plugins.toml --out generated
```

The schema verifier produces:

- generated/schema_verify/schema-verification.json
- generated/schema_verify/schema-verification.md

The directed comparison checks source-declared JPA columns, table and key mappings against SQL evidence. Explicit nullability, length, precision, scale and supported uniqueness/FK requirements are compared when sufficient evidence exists. Additional actual tables, columns and FKs are permitted by default; enable strict_extra deliberately if full parity is intended.

A missing mapping is not automatically a contradiction, and a logical type-family match is not proof of exact physical storage compatibility. Unsupported mappings and unknown physical facts can produce NOT_RUN. Embedded mappings, advanced inheritance, custom converters and provider-specific implicit relationships remain limited in this version.

### Optional Mermaid ERD comparison

Save a separately reviewed logical diagram as `architecture/schema.mmd`:

```mermaid
erDiagram
    customers {
        int id PK
        string email UK
    }
```

Add to the existing TOML:

```toml
[schema_verify.sources.erd]
kind = "erd"
path = "architecture/schema.mmd"

[[schema_verify.comparisons]]
expected = "erd"
actual = "jpa"

[[schema_verify.comparisons]]
expected = "erd"
actual = "sql"
```

ERD checks are limited to facts actually present in the diagram. A partial diagram may produce NOT_RUN even when the JPA-to-SQL comparison passes. Do not treat an incomplete ERD as the physical database definition.

### Optional migration-chain evidence

If the project uses ordered SQL migrations instead of a static snapshot, configure sql_ddl_import with the intended explicit migration order and existing owner/store components. For example:

```toml
[sql_ddl_import]
dialect = "postgresql"
owner = "Orders"
store = "Database"
script_mode = "migration"
sources = ["db/V1.sql", "db/V2.sql"]
```

Create an import base (without the already declared entities) as `architecture/import-base.arch`:

```arch
SYSTEM OrderService
COMPONENT Orders KIND module
COMPONENT Database KIND database
```

Generate against this base contract:

```sh
archspec generate architecture/import-base.arch \
  --plugin sql_ddl_import \
  --config architecture/plugins.toml --out generated
```

Replace the SQL source section under schema_verify with:

```toml
[schema_verify.sources.sql]
kind = "sql_import_report"
path = "generated/sql_ddl_import/import-report.json"
```

When using this option in CI, add the importer generation command before schema verification and use the ordered migration configuration. The importer materializes the supported logical migration subset without executing SQL. Unsupported procedural changes, keyless core entities and certain vendor-specific alterations remain limitations. Reviewed procedural projections are conditional; migration report metadata may not contain all composite unique or physical size information.

## 7. Continuous integration: a reusable quality gate

### Exit-code contract

| Exit code | Meaning |
|---:|---|
| 0 | Selected core rules pass within supplied coverage |
| 1 | One or more selected rules fail |
| 2 | Invalid input, configuration, evidence or tool error |
| 3 | No failure, but at least one selected rule is NOT_RUN |

Important: **generate exit 0 means the output was generated successfully, not that a schema or generated test passed.** Read the schema-verification report status explicitly. Core verify cannot consume plugin-local schema evidence.

### A CI-independent shell script

Create `ci/architecture-check.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

MODEL="architecture/system.arch"
CONFIG="architecture/plugins.toml"
OUT="generated"
mkdir -p "$OUT"

archspec validate "$MODEL"
archspec compile "$MODEL" --out "$OUT"

archspec generate "$MODEL" \
  --plugin mermaid --plugin likec4 \
  --plugin java_scanner --plugin java_jpa_scanner \
  --config "$CONFIG" --out "$OUT"

# Generation consumes the previous evidence outputs.
archspec generate "$MODEL" \
  --plugin schema_verify --plugin html_report --plugin ai_context \
  --config "$CONFIG" --out "$OUT"

# Preserve output even if a quality gate fails.
architecture_rc=0
archspec verify "$MODEL" \
  --evidence "$OUT/java_scanner/evidence.json" \
  --rule CatalogIndependent \
  --rule CatalogRequired \
  --rule ClosedDependencies --rule NoCycles \
  > "$OUT/architecture-verification.json" || architecture_rc=$?

schema_rc=0
python3 - "$OUT/schema_verify/schema-verification.json" <<'PYCODE' || schema_rc=$?
import json
import sys

with open(sys.argv[1], encoding="utf-8") as file:
    report = json.load(file)

status = report["status"]
print("Schema verification:", status)
sys.exit({"PASS": 0, "FAIL": 1, "NOT_RUN": 3}.get(status, 2))
PYCODE

printf 'Architecture exit: %s; schema exit: %s\n' \
  "$architecture_rc" "$schema_rc"

# Strict policy: invalid/unknown execution status is an error,
# then confirmed failure, then incomplete evidence.
for rc in "$architecture_rc" "$schema_rc"; do
  case "$rc" in
    0|1|3) ;;
    *) exit 2 ;;
  esac
done
if [ "$architecture_rc" = 1 ] || [ "$schema_rc" = 1 ]; then
  exit 1
fi
if [ "$architecture_rc" = 3 ] || [ "$schema_rc" = 3 ]; then
  exit 3
fi
exit 0
```

Run:

```sh
bash ci/architecture-check.sh
```

Use a clean generated directory in CI. In existing local projects archive old results if needed before generating new outputs. A generation failure stops the pipeline because its evidence is unavailable. Strict mode rejects both actual drift and incomplete coverage; it does not label NOT_RUN as a passed test.

### Rollout policy

| Stage | PASS | FAIL | NOT_RUN |
|---|---|---|---|
| Observation | Report | Report and investigate | Report coverage gaps |
| Enforced supported rules | Accept | Block | Review or block according to explicit policy |
| Strict quality gate | Accept | Block | Block |

Start with selected dependency rules and a supported JPA/SQL pair. Expand enforcement only as coverage becomes sufficiently dependable. Never silently suppress a known failure, and do not edit the approved architecture simply to turn a failing check green.

## 8. CI/CD example: GitHub Actions

The following example uses the reusable script from section 7. Place the pinned wheel under tools/ and configure the actual source roots and package mappings before enabling it.

`.github/workflows/architecture.yml`:

```yaml
name: Architecture Quality Gate

on:
  push:
  pull_request:

jobs:
  architecture:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: "21"

      - name: Install pinned ArchSpec release
        run: |
          python -m pip install --no-index --no-deps \
            tools/archspec_experimental-0.4.5.4-py3-none-any.whl

      - name: Run architecture and schema gates
        run: bash ci/architecture-check.sh

      - name: Publish architecture evidence
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: architecture-evidence
          path: generated/
          if-no-files-found: warn
```

This pipeline does not need to launch the application. It may run before the application build when using lexical dependency scanning and the source-only JPA scanner. If the compiler scanner depends on generated sources or compiled dependency binaries, provision those inputs first.

Make this CI check required in the repository's pull-request policy if it should block merges. Configure the ordinary build, integration tests and deployment job to run only after a successful gate. Do not upload evidence to unintended audiences: reports from actual projects can contain source paths, model identifiers and other internal data.

### Other CI environments

ArchSpec is independent of the CI provider. In an existing Jenkins, GitLab CI, Azure Pipelines or other build job:

1. Check out the source and approved architecture contract.
2. Provide pinned Python/Java runtimes and the pinned ArchSpec wheel.
3. Run the shell script (or equivalent commands).
4. Retain generated evidence and report artifacts even when the gate fails.
5. Gate later build/deployment stages on the exit status.

No provider-specific ArchSpec server is required.

## 9. When to run each plugin

| Plugin | Recommended use |
|---|---|
| java_scanner | Pull-request static dependency verification |
| python_imports | Equivalent static gate for Python projects |
| java_jpa_scanner | Generate source-declared schema evidence |
| schema_verify | Check supported schema expectations in CI |
| mermaid | Generate architecture, ERD and sequence views |
| likec4 | Generate logical architecture views |
| diff | Detect intentional changes between approved contracts |
| html_report | Publish architecture conformance diagnostics |
| ai_context | Provide scoped architecture context to a coding agent |
| archunit | Generate JUnit/ArchUnit tests; execute with the Java test suite separately |
| k6 | Generate performance tests; execute in an authorized test environment separately |
| mermaid_erd_import | Convert a reviewed existing ERD into a fragment or structural draft |
| likec4_import | Convert a reviewed existing LikeC4 model into a fragment |
| sql_ddl_import | Convert supported SQL DDL/migrations into reviewable logical schema evidence |

Importers do not automatically overwrite approved architecture. Review imported fragments and their reports before merging them. ArchUnit and k6 are test generators; successful generation is not evidence that the tests executed.

## 10. AI-assisted development and the ArchSpec skill

Install the project-local skill into the agent directory of your choice:

```sh
archspec skills install . --agent codex
archspec skills install . --agent claude
archspec skills install . --agent opencode
```

Or install all supported agent variants:

```sh
archspec skills install .
```

To inspect planned changes without writing:

```sh
archspec skills install . --dry-run
```

The standalone skill ZIP can also be extracted into the native project-relative skill directory. Preserve the complete folder, including references and runtime.

| Agent | Skill path |
|---|---|
| Codex | .agents/skills/archspec/SKILL.md |
| OpenCode | .opencode/skills/archspec/SKILL.md |
| Claude Code | .claude/skills/archspec/SKILL.md |

If the wheel is not installed, the embedded source-only launcher is available, for example from the project root with a Codex installation:

```sh
python3 .agents/skills/archspec/assets/runtime/run.py validate architecture/system.arch
```

The skill guides the agent but is not an enforcement boundary. The deterministic verification command and independently approved CI rules remain the gate.

Example agent workflow:

```mermaid
flowchart TD
    A["Read approved contract"] --> B["Implement authorized change"]
    B --> C["Collect evidence"]
    C --> D["Run verification"]
    D --> E{"Conformance"}
    E -->|PASS| F["Review and commit"]
    E -->|FAIL| B
    E -->|NOT_RUN| G["Explain missing coverage"]
```

Example prompts:

- "Read the ArchSpec contract before modifying the implementation. Preserve approved architecture rules."
- "Run the Java static dependency gate and explain any observed violation using source evidence."
- "Compare JPA source mappings with SQL schema evidence. Report PASS, FAIL and NOT_RUN separately."
- "If the planned architecture intentionally changes, propose a separate contract revision and semantic diff for review."

## 11. Recommended adoption checklist

- [ ] Add and validate the initial architecture contract.
- [ ] Configure source roots and package-to-component bindings.
- [ ] Generate evidence locally and inspect scope and coverage.
- [ ] Introduce dependency fitness checks on pull requests.
- [ ] Add source-only JPA-to-SQL checks where supported.
- [ ] Preserve JSON evidence and HTML reports for review.
- [ ] Introduce strict merge/deployment gates for supported rules.
- [ ] Run generated ArchUnit/k6 tests independently when appropriate.
- [ ] Keep the contract and evidence separate during AI-assisted development.
- [ ] Review intentional architecture changes through the semantic diff.

ArchSpec's purpose is to make architectural expectations explicit, reviewable and continuously verifiable. Verification is always limited to the supplied evidence and supported plugin capabilities.

### Require architectural and schema checks in CI

Run both producers in a fresh output directory, then evaluate their JSON reports.
Use the same explicit rule names in both steps. In a shell with `set -e`:

```sh
out=$(mktemp -d)
python -m archspec verify architecture/system.arch --plugin java_scanner \
  --config plugins.toml --rule NoCycles > "$out/architecture.json"
python -m archspec generate architecture/system.arch --plugin schema_verify \
  --config plugins.toml --out "$out"
python tools/ci_gate.py "$out/architecture.json" \
  "$out/schema_verify/schema-verification.json" --rule NoCycles
```

A required rule must be present and PASS. Every schema check in this configuration
is required. Missing reports and empty results block the gate. To verify the full
inventory under the configured Java source roots, set `require_full_roots = true`
under `[java_scanner]`. The compiler otherwise verifies the selected sources.
Inspect `source_coverage` for the backend, roots, file counts and exclusions.
The lexical backend counts imports, including unused imports. The compiler backend
reports resolved uses. The roots define the boundary of both checks.

The ArchUnit generator writes `<out>/archunit/ArchitectureConformanceTest.java`.
Copy it into the target project's `src/test/java/` and commit the generated source.
The class carries `@javax.annotation.processing.Generated("ArchSpec")`. Regenerate
after changes to the applicable contract or package bindings, and run the committed
test on ordinary application changes.

### Reading rule explanations

Each HTML rule row begins with a summary of the decision and available scope.
Expand the source locations to inspect the complete origin list. The contract,
violations, graphs, coverage diagnostics and JSON artifacts remain available.
Schema verification adds a summary above each comparison's existing findings.

To show executed bytecode checks alongside the source decisions, set
`archunit_junit_xml = "build/test-results/test/TEST-ArchitectureConformanceTest.xml"`
under `[html_report]`. Supply JUnit XML produced for the same contract and
application revision. Matching generated test names appear as separate observations.
The report does not infer test execution or explain differences without evidence.
