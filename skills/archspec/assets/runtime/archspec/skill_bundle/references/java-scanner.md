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
