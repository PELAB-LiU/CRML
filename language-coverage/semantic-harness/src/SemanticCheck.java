import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import org.eclipse.emf.common.util.Diagnostic;
import org.eclipse.emf.ecore.EObject;
import org.openmodelica.crml.compiler.crmlcv2.OMCv2;
import org.openmodelica.crml.compiler.crmlcv2.TranslationResult;
import org.openmodelica.crml.language.workspace.CrmlDiagnostic;
import org.openmodelica.crml.language.workspace.CrmlResource;
import org.openmodelica.crml.language.workspace.CrmlWorkspace;
import org.openmodelica.crml.model.metamodel.Model;

/**
 * Semantic-validity probe for the language-coverage study.
 *
 * <p>Runs the unmodified CRML front end and compiler on each input file and
 * records, stage by stage, where the file stops: syntax, object-model
 * building/linking/operator resolution/dependencies, the CRML validation
 * rules, and the translation to Modelica. Errors from EMF's intrinsic
 * constraints (EObjectValidator, e.g. duplicate IDs) are recorded apart and
 * do not count against the CRML validation stage. It only calls public API
 * ({@link CrmlWorkspace}, {@link OMCv2}); nothing in the tooling is changed.
 *
 * <p>A file is first loaded on its own (as the CLI does). If that reports a
 * missing dependency, it is loaded again with its folder as library path (as
 * the library-loading tests do), so multi-file cases are judged fairly.
 *
 * <p>Usage: {@code java SemanticCheck <file-list> <output.jsonl>}; the file
 * list has one path per line. One JSON object per input line is written.
 */
public final class SemanticCheck {

    private static final long TIMEOUT_SECONDS = 30;

    public static void main(String[] args) throws Exception {
        List<String> files = Files.readAllLines(Paths.get(args[0]), StandardCharsets.UTF_8);
        // The pipeline logs freely on stdout/stderr; keep our output in a file.
        try (PrintStream out = new PrintStream(Files.newOutputStream(Paths.get(args[1])), true, "UTF-8")) {
            ExecutorService pool = Executors.newSingleThreadExecutor(r -> {
                Thread t = new Thread(null, r, "probe", 64L * 1024 * 1024);
                t.setDaemon(true);
                return t;
            });
            for (String line : files) {
                if (line.trim().isEmpty()) {
                    continue;
                }
                Path file = Paths.get(line.trim());
                Map<String, Object> rec;
                Future<Map<String, Object>> f = pool.submit(() -> probe(file));
                try {
                    rec = f.get(TIMEOUT_SECONDS, TimeUnit.SECONDS);
                } catch (TimeoutException e) {
                    f.cancel(true);
                    pool.shutdownNow();
                    pool = Executors.newSingleThreadExecutor(r -> {
                        Thread t = new Thread(null, r, "probe", 64L * 1024 * 1024);
                        t.setDaemon(true);
                        return t;
                    });
                    rec = new LinkedHashMap<>();
                    rec.put("file", file.toString());
                    rec.put("stage_reached", "TIMEOUT");
                } catch (Exception e) {
                    rec = new LinkedHashMap<>();
                    rec.put("file", file.toString());
                    rec.put("stage_reached", "HARNESS_EXCEPTION");
                    rec.put("exception", String.valueOf(e.getCause() != null ? e.getCause() : e));
                }
                out.println(toJson(rec));
            }
            pool.shutdownNow();
        }
        System.exit(0);
    }

    private static Map<String, Object> probe(Path file) {
        Map<String, Object> rec = new LinkedHashMap<>();
        rec.put("file", file.toString());
        try {
            Attempt a = attempt(file, Collections.<Path>emptyList());
            rec.put("load_mode", "alone");
            if (a.kinds.containsKey("MISSING_DEPENDENCY")) {
                Attempt b = attempt(file, Collections.singletonList(file.toAbsolutePath().getParent()));
                a = b;
                rec.put("load_mode", "folder_as_library_path");
            }
            rec.put("state", a.resource.getState().name());
            EObject root = a.resource.getRoot();
            rec.put("root_kind", root == null ? "none" : root.eClass().getName());
            rec.put("frontend_error_kinds", a.kinds);
            rec.put("validation_errors", a.validationMessages);
            rec.put("frontend_messages", a.messages);
            rec.put("emf_intrinsic_errors", a.emfMessages.size());
            rec.put("emf_intrinsic_example", a.emfMessages.isEmpty() ? "" : a.emfMessages.get(0));

            boolean syntaxOk = a.resource.getState() != CrmlResource.State.SYNTAX_ERRORS;
            boolean frontOk = syntaxOk && nonSyntaxKinds(a.kinds) == 0;
            boolean validOk = frontOk && a.validationMessages.isEmpty();
            rec.put("syntax_ok", syntaxOk);
            rec.put("frontend_ok", frontOk);
            rec.put("validation_ok", validOk);

            String stage = !syntaxOk ? "SYNTAX" : !frontOk ? "FRONTEND" : !validOk ? "VALIDATION" : "VALID";
            if (validOk && root instanceof Model) {
                try {
                    TranslationResult t = new OMCv2().translateModel((Model) root);
                    Map<String, Integer> cats = new TreeMap<>();
                    List<String> msgs = new ArrayList<>();
                    int warnings = 0;
                    for (org.openmodelica.crml.compiler.crmlcv2.Diagnostic d : t.diagnostics()) {
                        if (d.severity() == org.openmodelica.crml.compiler.crmlcv2.Diagnostic.Severity.ERROR) {
                            cats.merge(d.category().name(), 1, Integer::sum);
                            if (msgs.size() < 5) {
                                msgs.add(d.constructKind() + ": " + d.message());
                            }
                        } else if (d.severity() == org.openmodelica.crml.compiler.crmlcv2.Diagnostic.Severity.WARNING) {
                            warnings++;
                        }
                    }
                    rec.put("translation_ok", !t.hasErrors());
                    rec.put("translation_error_categories", cats);
                    rec.put("translation_messages", msgs);
                    rec.put("translation_warnings", warnings);
                    stage = t.hasErrors() ? "TRANSLATION" : "TRANSLATED";
                } catch (Throwable e) {
                    rec.put("translation_ok", false);
                    rec.put("translation_exception", String.valueOf(e));
                    stage = "TRANSLATION";
                }
            }
            rec.put("stage_reached", stage);
        } catch (Throwable e) {
            rec.put("stage_reached", "EXCEPTION");
            rec.put("exception", String.valueOf(e));
        }
        return rec;
    }

    private static int nonSyntaxKinds(Map<String, Integer> kinds) {
        int n = 0;
        for (Map.Entry<String, Integer> e : kinds.entrySet()) {
            if (!e.getKey().equals("SYNTAX")) {
                n += e.getValue();
            }
        }
        return n;
    }

    private static final class Attempt {
        CrmlResource resource;
        Map<String, Integer> kinds = new TreeMap<>();
        List<String> messages = new ArrayList<>();
        List<String> validationMessages = new ArrayList<>();
        /** EMF's intrinsic constraints (e.g. ID uniqueness), reported apart from the CRML rules. */
        List<String> emfMessages = new ArrayList<>();
    }

    private static Attempt attempt(Path file, List<Path> libraryPath) throws IOException {
        CrmlWorkspace ws = new CrmlWorkspace(libraryPath);
        if (!libraryPath.isEmpty()) {
            ws.loadLibraryPath();
        }
        Attempt a = new Attempt();
        a.resource = ws.load(file.toAbsolutePath());
        ws.resolve();
        collect(ws.validate(a.resource), a);
        return a;
    }

    private static void collect(Diagnostic d, Attempt a) {
        if (d.getChildren().isEmpty()) {
            if (d.getSeverity() < Diagnostic.ERROR) {
                return;
            }
            List<?> data = d.getData();
            Object first = data.isEmpty() ? null : data.get(0);
            if (first instanceof CrmlDiagnostic) {
                CrmlDiagnostic cd = (CrmlDiagnostic) first;
                a.kinds.merge(cd.getKind().name(), 1, Integer::sum);
                if (a.messages.size() < 5) {
                    a.messages.add(cd.getKind() + ": " + cd.getMessage());
                }
            } else if ("org.eclipse.emf.ecore".equals(d.getSource())) {
                a.emfMessages.add(d.getMessage());
            } else if (d.getMessage() != null && !d.getMessage().startsWith("Validation of")) {
                a.validationMessages.add(d.getMessage());
            }
            return;
        }
        for (Diagnostic c : d.getChildren()) {
            collect(c, a);
        }
    }

    // --- minimal JSON writer --------------------------------------------------

    private static String toJson(Object o) {
        if (o == null) {
            return "null";
        }
        if (o instanceof Boolean || o instanceof Number) {
            return o.toString();
        }
        if (o instanceof Map) {
            StringBuilder b = new StringBuilder("{");
            boolean firstEntry = true;
            for (Map.Entry<?, ?> e : ((Map<?, ?>) o).entrySet()) {
                if (!firstEntry) {
                    b.append(',');
                }
                firstEntry = false;
                b.append(quote(String.valueOf(e.getKey()))).append(':').append(toJson(e.getValue()));
            }
            return b.append('}').toString();
        }
        if (o instanceof List) {
            StringBuilder b = new StringBuilder("[");
            boolean firstItem = true;
            for (Object x : (List<?>) o) {
                if (!firstItem) {
                    b.append(',');
                }
                firstItem = false;
                b.append(toJson(x));
            }
            return b.append(']').toString();
        }
        return quote(o.toString());
    }

    private static String quote(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (c < 0x20) {
                        b.append(String.format("\\u%04x", (int) c));
                    } else {
                        b.append(c);
                    }
            }
        }
        return b.append('"').toString();
    }
}
