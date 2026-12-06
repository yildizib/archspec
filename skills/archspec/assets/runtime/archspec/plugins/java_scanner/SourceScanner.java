import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.*;
import javax.lang.model.util.Elements;
import javax.tools.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/** Source analysis only: no annotation processing, class generation or target execution. */
class SourceScanner {
    static String enc(String value) {
        return Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_8));
    }
    static void emit(String kind, String... vals) {
        var out = new StringJoiner("\t");
        out.add(kind);
        for (String v : vals) out.add(enc(v));
        System.out.println(out);
    }
    public static void main(String[] args) throws Exception {
        if (args.length != 7) throw new IllegalArgumentException("manifest, classpath, release, source, target, module path and source path required");
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if (compiler == null) throw new IllegalStateException("JDK compiler API unavailable");
        List<Path> paths = Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8).stream()
            .map(Path::of).toList();
        DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
        try (StandardJavaFileManager fm = compiler.getStandardFileManager(diagnostics, Locale.ROOT, StandardCharsets.UTF_8)) {
            List<String> options = new ArrayList<>(List.of("-proc:none", "-implicit:none", "-classpath", args[1], "-sourcepath", args[6]));
            if (!args[2].isEmpty()) { options.add("--release"); options.add(args[2]); }
            if (!args[3].isEmpty()) { options.add("-source"); options.add(args[3]); }
            if (!args[4].isEmpty()) { options.add("-target"); options.add(args[4]); }
            if (!args[5].isEmpty()) { options.add("--module-path"); options.add(args[5]); }
            JavacTask task = (JavacTask) compiler.getTask(null, fm, diagnostics, options, null, fm.getJavaFileObjectsFromPaths(paths));
            List<CompilationUnitTree> units = new ArrayList<>();
            task.parse().forEach(units::add);
            task.analyze();
            Trees trees = Trees.instance(task);
            Elements elements = task.getElements();
            for (CompilationUnitTree unit : units) {
                String file = Path.of(unit.getSourceFile().toUri()).toAbsolutePath().normalize().toString();
                if (unit.getModule() != null) {
                    ModuleTree module = unit.getModule();
                    String name = module.getName().toString();
                    emit("MODULE", file, name, Boolean.toString(module.getModuleType() == ModuleTree.ModuleKind.OPEN));
                    for (DirectiveTree directive : module.getDirectives()) {
                        String kind = "", subject = "", details = "";
                        switch (directive.getKind()) {
                            case REQUIRES -> { RequiresTree r=(RequiresTree)directive; kind="requires"; subject=r.getModuleName().toString(); details=(r.isStatic()?"static ":"")+(r.isTransitive()?"transitive":""); }
                            case EXPORTS -> { ExportsTree r=(ExportsTree)directive; kind="exports"; subject=r.getPackageName().toString(); details=r.getModuleNames()==null?"":r.getModuleNames().toString(); }
                            case OPENS -> { OpensTree r=(OpensTree)directive; kind="opens"; subject=r.getPackageName().toString(); details=r.getModuleNames()==null?"":r.getModuleNames().toString(); }
                            case USES -> { UsesTree r=(UsesTree)directive; kind="uses"; subject=r.getServiceName().toString(); }
                            case PROVIDES -> { ProvidesTree r=(ProvidesTree)directive; kind="provides"; subject=r.getServiceName().toString(); details=r.getImplementationNames().toString(); }
                            default -> { }
                        }
                        long pos=trees.getSourcePositions().getStartPosition(unit,directive);
                        emit("DIRECTIVE",file,name,kind,subject,details,Long.toString(pos<0?0:unit.getLineMap().getLineNumber(pos)));
                    }
                    continue;
                }
                String pkg = unit.getPackageName() == null ? "" : unit.getPackageName().toString();
                emit("UNIT", file, pkg);
                new TreePathScanner<Void, Void>() {
                    void record(Element element, Tree node) {
                        if (element == null || element.getKind() == ElementKind.PACKAGE || element.getKind() == ElementKind.MODULE) return;
                        Element owner = element;
                        while (owner != null && !(owner instanceof TypeElement)) owner = owner.getEnclosingElement();
                        if (!(owner instanceof TypeElement type)) return;
                        PackageElement target = elements.getPackageOf(type);
                        if (target == null || target.isUnnamed() || target.getQualifiedName().contentEquals(pkg)) return;
                        long pos = trees.getSourcePositions().getStartPosition(unit, node);
                        if (pos < 0) return; // generated AST node
                        String ref = type.getQualifiedName().toString();
                        if (element != owner) ref += "#" + element.getSimpleName();
                        emit("EDGE", file, pkg, target.getQualifiedName().toString(), ref,
                            Long.toString(unit.getLineMap().getLineNumber(pos)),
                            Long.toString(unit.getLineMap().getColumnNumber(pos)));
                    }
                    void recordType(TypeMirror mirror, Tree node, Set<String> seen) {
                        if (mirror == null || !seen.add(mirror.toString())) return;
                        switch (mirror.getKind()) {
                            case DECLARED -> {
                                DeclaredType d = (DeclaredType) mirror;
                                record(d.asElement(), node);
                                for (TypeMirror arg : d.getTypeArguments()) recordType(arg, node, seen);
                            }
                            case ARRAY -> recordType(((ArrayType)mirror).getComponentType(), node, seen);
                            default -> { }
                        }
                    }
                    void inspect(Tree node) {
                        TreePath p = getCurrentPath();
                        record(trees.getElement(p), node);
                        recordType(trees.getTypeMirror(p), node, new HashSet<>());
                    }
                    @Override public Void visitImport(ImportTree node, Void p) {
                        // An unused import is not a semantic dependency in this backend.
                        return null;
                    }
                    @Override public Void visitIdentifier(IdentifierTree node, Void p) { inspect(node); return super.visitIdentifier(node,p); }
                    @Override public Void visitMemberSelect(MemberSelectTree node, Void p) { inspect(node); return super.visitMemberSelect(node,p); }
                    @Override public Void visitMemberReference(MemberReferenceTree node, Void p) { inspect(node); return super.visitMemberReference(node,p); }
                    @Override public Void visitMethodInvocation(MethodInvocationTree node, Void p) { inspect(node); return super.visitMethodInvocation(node,p); }
                    @Override public Void visitNewClass(NewClassTree node, Void p) { inspect(node); return super.visitNewClass(node,p); }
                    @Override public Void visitVariable(VariableTree node, Void p) {
                        Element el = trees.getElement(getCurrentPath());
                        if (el != null) recordType(el.asType(),node,new HashSet<>());
                        return super.visitVariable(node,p);
                    }
                }.scan(unit,null);
            }
        }
        for (Diagnostic<? extends JavaFileObject> d : diagnostics.getDiagnostics()) {
            if (d.getKind() == Diagnostic.Kind.ERROR)
                emit("ERROR", d.getSource() == null ? "" : d.getSource().getName(),
                    Long.toString(d.getLineNumber()), d.getMessage(Locale.ROOT));
        }
    }
}
