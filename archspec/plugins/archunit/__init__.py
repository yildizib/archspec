"""Generate an ArchUnit/JUnit 5 static dependency conformance test."""
import json
from ...core import SpecError, canonical

from ..common.java_support import PackageMatcher
def generate(m,c):
    matcher=PackageMatcher(m,c);mapping=matcher.bindings
    j=lambda v:json.dumps(v,ensure_ascii=True)
    pairs=lambda seq:", ".join(j(a+"->"+b) for a,b in sorted(seq))
    expected={(r["from"],r["to"]) for r in m["relations"].values() if r["mode"]=="dependency"}
    report={}; methods=[]
    for i,(key,r) in enumerate(sorted(m["rules"].items())):
        kind=r["kind"]; req=m["relations"].get(r.get("relation"))
        scope=set()
        if kind=="forbid" and r["mode"]=="dependency": scope={r["from"],r["to"]}; body=f'assertFalse(edges.contains({j(r["from"]+"->"+r["to"])}));'
        elif kind=="require" and req["mode"]=="dependency": scope={req["from"],req["to"]}; body=f'assertTrue(edges.contains({j(req["from"]+"->"+req["to"])}));'
        elif kind=="closed_dependencies":
            scope={a for pair in expected for a in pair}
            # Require explicit mapping for all code-like components, not infrastructure or actors.
            scope|={k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
            body=f'Set<String> allowed = Set.of({pairs(expected)});\n        Set<String> extra = new TreeSet<>(edges); extra.removeAll(allowed);\n        assertTrue(extra.isEmpty(), "Undeclared dependencies: " + extra);'
        elif kind=="acyclic_dependencies":
            scope={a for pair in expected for a in pair}|{k for k,v in m["components"].items() if v["kind"] in {"module","service","adapter","port","worker","ui"}}
            body='for (String node : PACKAGES.keySet()) assertFalse(cycle(node, edges, new HashSet<>(), new HashSet<>()), "Dependency cycle at " + node);'
        else:
            report[key]={"status":"NOT_RUN","reason":"not a static dependency rule"}; continue
        if not scope or not scope<=mapping.keys():
            report[key]={"status":"NOT_RUN","reason":"missing package bindings","missing":sorted(scope-mapping.keys())}; continue
        methods.append(f'    @Test void rule_{i}_{key}() {{\n        Set<String> edges = observed();\n        {body}\n    }}')
        report[key]={"status":"NOT_RUN","reason":"generated; run the JUnit test to obtain evidence","scope":"direct dependencies between bound packages"}
    entries=",\n        ".join(f'Map.entry({j(k)}, {j(v)})' for k,v in sorted(mapping.items()))
    code='''import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.domain.Dependency;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import org.junit.jupiter.api.Test;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;

@javax.annotation.processing.Generated("ArchSpec")
public class ArchitectureConformanceTest {
    static final Map<String,String> PACKAGES = Map.ofEntries(
        __ENTRIES__
    );
    static final Set<String> EXACT = Set.of(__EXACT__);
    static String component(JavaClass c) {
        String p = c.getPackageName();
        String match = null;
        int length = -1;
        for (Map.Entry<String,String> e : PACKAGES.entrySet())
            if ((p.equals(e.getValue()) || (!EXACT.contains(e.getKey()) && p.startsWith(e.getValue()+"."))) && e.getValue().length() > length) {
                match = e.getKey(); length = e.getValue().length();
            }
        return match;
    }
    static Set<String> observed() {
        var classes = new ClassFileImporter()
            .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
            .importPackages(PACKAGES.values().toArray(new String[0]));
        Set<String> seen = new HashSet<>();
        Set<String> edges = new TreeSet<>();
        for (JavaClass c : classes) {
            String from = component(c);
            if (from == null) continue;
            seen.add(from);
            for (Dependency d : c.getDirectDependenciesFromSelf()) {
                String to = component(d.getTargetClass());
                if (to != null && !to.equals(from)) edges.add(from+"->"+to);
            }
        }
        assertEquals(PACKAGES.keySet(), seen, "Missing bound package/classes");
        return edges;
    }
    static boolean cycle(String node, Set<String> edges, Set<String> active, Set<String> done) {
        if (active.contains(node)) return true;
        if (done.contains(node)) return false;
        active.add(node);
        for (String edge : edges) {
            String[] pair = edge.split("->", 2);
            if (pair[0].equals(node) && cycle(pair[1], edges, active, done)) return true;
        }
        active.remove(node);
        done.add(node);
        return false;
    }
__METHODS__
}
'''
    out={"generation-report.json":canonical(report)}
    if methods: out["ArchitectureConformanceTest.java"]=code.replace("__ENTRIES__",entries).replace("__EXACT__",", ".join(j(x) for x in sorted(matcher.exact))).replace("__METHODS__","\n\n".join(methods))
    return out
