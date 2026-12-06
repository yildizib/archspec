[TR](#turkce) | [ENG](#english)

# ArchSpec

*Architecture as Code · Continuous Architecture Governance*
## TURKCE

**ArchSpec**, yazılım mimarisini tanımlamak, belgelemek ve uygulamanın mimariye uyumunu sürekli doğrulamak için geliştirilmiş, eklenti tabanlı bir deklaratif DSL ve araç setidir.

### Neden ArchSpec?

Mimari dokümanlar zamanla kaynak koddan uzaklaşabilir. Mimari kararların gerçekten uygulanıp uygulanmadığını manuel olarak denetlemek ise özellikle büyük projelerde zordur.

ArchSpec, mimariyi versiyonlanabilir bir sözleşme olarak tanımlamayı ve bu sözleşmeyi kaynak koddan elde edilen kanıtlarla karşılaştırmayı sağlar. Böylece mimari kurallar CI/CD sürecinde kontrol edilebilir.

### Neler sunar?

- Bileşenler, ilişkiler, veri modelleri, akışlar, mimari kararlar ve fitness function'lar için sade bir dil.
- Java ve Python statik bağımlılık analizi.
- JPA, SQL ve ERD şema karşılaştırması.
- Mermaid ve LikeC4 mimari diyagramları ve desteklenen modellerin içe aktarılması.
- ArchUnit ve k6 test kaynakları, mimari fark raporları ve AI agent bağlamı.
- CLI, Python kütüphanesi ve proje içi AI agent skill desteği.

### Nasıl çalışır?

```arch
SYSTEM OrderService

COMPONENT Orders KIND module
COMPONENT Catalog KIND module

RELATION OrdersCatalog FROM Orders TO Catalog VIA dependency

RULE CatalogIndependent FORBID FROM Catalog TO Orders VIA dependency
RULE NoCycles ACYCLIC DEPENDENCIES
```

```bash
archspec validate architecture/system.arch
archspec generate architecture/system.arch --plugin mermaid --out generated
```

Mimariyi tanımla → kanıt topla → kuralları doğrula → sapmaları raporla. Doğrulama sonuçları CI/CD kalite kapısına bağlanabilir; AI agent'lar da aynı sözleşmeyi gelişim sürecinde kullanabilir.

### Kaynak kod yapısı

- `archspec/core/`: bağımsız DSL derleyicisi ve doğrulama motoru.
- `archspec/plugins/<plugin_name>/`: her yerleşik plugin için ayrı paket ve kendi yardımcıları.
- `archspec/plugins/common/`: birden fazla plugin'in kullandığı ortak yardımcılar.
- `archspec/plugins/_compat/`: eski Python import yollarını koruyan ince uyumluluk katmanı.
- `archspec/application.py`, `archspec/__main__.py`: ortak iş akışı ve CLI adaptörü.

### Dokümantasyon

- [Dil Referansı](ArchSpec-0.4.5.4-Complete-Language-Reference.md)
- [Kullanım Kılavuzu — CLI, CI/CD ve Skill](ArchSpec-0.4.5.4-Usage-Guide.md)

**Durum:** 0.4.5.4, 14 yerleşik plugin. Deneysel bir sürümdür. Doğrulama desteklenen kanıtlarla sınırlıdır; statik analiz çalışma zamanı davranışını kanıtlamaz. ArchUnit ve k6 eklentileri test kaynakları üretir, testleri çalıştırmaz.

---

## ENGLISH

**ArchSpec** is a plugin-based declarative DSL and toolset for defining, documenting and continuously verifying software architecture.

### Why ArchSpec?

Architecture documentation can drift away from the implementation. Manually checking whether architectural decisions are actually enforced becomes increasingly difficult as a system grows.

ArchSpec turns architectural expectations into versioned contracts and compares them with independently collected source-code evidence. Architecture rules can then become part of the CI/CD process.

### What does it offer?

- A concise language for components, relationships, data models, flows, architectural decisions and fitness functions.
- Static Java and Python dependency analysis.
- JPA, SQL and ERD schema comparison.
- Mermaid and LikeC4 diagram generation and supported model imports.
- ArchUnit and k6 test sources, architecture diff reports and AI agent context.
- CLI, Python library and project-local AI agent skill support.

### How does it work?

```arch
SYSTEM OrderService

COMPONENT Orders KIND module
COMPONENT Catalog KIND module

RELATION OrdersCatalog FROM Orders TO Catalog VIA dependency

RULE CatalogIndependent FORBID FROM Catalog TO Orders VIA dependency
RULE NoCycles ACYCLIC DEPENDENCIES
```

```bash
archspec validate architecture/system.arch
archspec generate architecture/system.arch --plugin mermaid --out generated
```

Define the architecture → collect evidence → verify rules → report drift. Verification results can become CI/CD quality gates; AI agents can use the same contract during development.

### Source layout

- `archspec/core/`: independent DSL compiler and verification engine.
- `archspec/plugins/<plugin_name>/`: one package per built-in plugin, with its own helpers.
- `archspec/plugins/common/`: helpers shared by multiple plugins.
- `archspec/plugins/_compat/`: thin compatibility aliases for previous Python import paths.
- `archspec/application.py`, `archspec/__main__.py`: application orchestration and CLI adapter.

### Documentation

- [Language Reference](ArchSpec-0.4.5.4-Complete-Language-Reference.md)
- [Usage Guide — CLI, CI/CD and Skill](ArchSpec-0.4.5.4-Usage-Guide.md)

**Status:** 0.4.5.4, 14 built-in plugins. Experimental release. Verification is limited to supported evidence; static analysis does not prove runtime behavior. ArchUnit and k6 plugins generate test sources rather than executing them.
