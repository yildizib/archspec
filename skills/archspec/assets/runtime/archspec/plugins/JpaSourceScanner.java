import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.tools.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Parse only: no attribution, annotation processing, build or application execution. */
class JpaSourceScanner {
    static String json(Object o) {
        if (o == null) return "null";
        if (o instanceof Boolean || o instanceof Number) return o.toString();
        if (o instanceof Map<?,?> m) {
            var a = new ArrayList<String>();
            for (var e : m.entrySet()) a.add(json(e.getKey().toString())+":"+json(e.getValue()));
            return "{"+String.join(",",a)+"}";
        }
        if (o instanceof Iterable<?> it) {
            var a = new ArrayList<String>();
            for (var e : it) a.add(json(e));
            return "["+String.join(",",a)+"]";
        }
        StringBuilder b=new StringBuilder("\"");
        for(char c:o.toString().toCharArray()) {
            if(c=='"'||c=='\\') b.append('\\').append(c);
            else if(c<32) b.append(String.format("\\u%04x",(int)c));
            else b.append(c);
        }
        return b.append('"').toString();
    }
    static Map<String,Object> map(Object... pairs) {
        var m=new LinkedHashMap<String,Object>();
        for(int i=0;i<pairs.length;i+=2) m.put((String)pairs[i],pairs[i+1]);
        return m;
    }
    static Object value(ExpressionTree t) {
        if(t instanceof LiteralTree l) return l.getValue();
        if(t instanceof NewArrayTree a && a.getInitializers()!=null)
            return a.getInitializers().stream().map(JpaSourceScanner::value).toList();
        if(t instanceof AnnotationTree a) return annotation(a);
        return map("expression",t.toString());
    }
    static Object annotation(AnnotationTree a) {
        var args=new LinkedHashMap<String,Object>();
        for(var x:a.getArguments()) {
            if(x instanceof AssignmentTree at) args.put(at.getVariable().toString(),value(at.getExpression()));
            else args.put("value",value(x));
        }
        return map("name",a.getAnnotationType().toString(),"args",args);
    }
    static Object annotations(ModifiersTree m) {
        return m.getAnnotations().stream().map(JpaSourceScanner::annotation).toList();
    }
    static Object flags(ModifiersTree m) { return m.getFlags().stream().map(Object::toString).sorted().toList(); }
    public static void main(String[] args) throws Exception {
        var paths=Files.readAllLines(Path.of(args[0]),StandardCharsets.UTF_8);
        var compiler=ToolProvider.getSystemJavaCompiler();
        if(compiler==null) throw new IllegalStateException("JDK compiler module unavailable");
        var diag=new DiagnosticCollector<JavaFileObject>();
        var classes=new ArrayList<Object>();
        try(var fm=compiler.getStandardFileManager(diag,Locale.ROOT,StandardCharsets.UTF_8)) {
            var task=(JavacTask)compiler.getTask(null,fm,diag,List.of("-proc:none"),null,fm.getJavaFileObjectsFromStrings(paths));
            var trees=Trees.instance(task);
            for(var unit:task.parse()) {
                var pkg=unit.getPackageName()==null?"":unit.getPackageName().toString();
                var imports=unit.getImports().stream().filter(i->!i.isStatic()).map(i->i.getQualifiedIdentifier().toString()).toList();
                var file=Path.of(unit.getSourceFile().toUri()).toString();
                var positions=trees.getSourcePositions();
                new TreeScanner<Void,String>() {
                    long line(Tree t) {
                        long p=positions.getStartPosition(unit,t);
                        return p<0?0:unit.getLineMap().getLineNumber(p);
                    }
                    @Override public Void visitClass(ClassTree c,String outer) {
                        String shortName=c.getSimpleName().toString();
                        if(shortName.isEmpty()) return null;
                        String name=outer.isEmpty()?shortName:outer+"."+shortName;
                        var fields=new ArrayList<Object>();
                        var methods=new ArrayList<Object>();
                        for(var member:c.getMembers()) {
                            if(member instanceof VariableTree v && v.getType()!=null)
                                fields.add(map("name",v.getName().toString(),"type",v.getType().toString(),"annotations",annotations(v.getModifiers()),"flags",flags(v.getModifiers()),"line",line(v)));
                            else if(member instanceof MethodTree m && m.getReturnType()!=null)
                                methods.add(map("name",m.getName().toString(),"type",m.getReturnType().toString(),"parameters",m.getParameters().size(),"annotations",annotations(m.getModifiers()),"flags",flags(m.getModifiers()),"line",line(m)));
                        }
                        classes.add(map("name",name,"package",pkg,"imports",imports,"file",file,"line",line(c),
                            "kind",c.getKind().toString(),"annotations",annotations(c.getModifiers()),
                            "extends",c.getExtendsClause()==null?null:c.getExtendsClause().toString(),"fields",fields,"methods",methods));
                        // Only direct nested types, not local/anonymous classes in methods.
                        for(var member:c.getMembers()) if(member instanceof ClassTree nested) visitClass(nested,name);
                        return null;
                    }
                }.scan(unit,pkg);
            }
        }
        var errors=diag.getDiagnostics().stream().filter(d->d.getKind()==Diagnostic.Kind.ERROR)
            .map(d->map("file",d.getSource()==null?null:Path.of(d.getSource().toUri()).toString(),"line",d.getLineNumber(),"message",d.getMessage(Locale.ROOT))).toList();
        System.out.println(json(map("classes",classes,"errors",errors)));
    }
}
