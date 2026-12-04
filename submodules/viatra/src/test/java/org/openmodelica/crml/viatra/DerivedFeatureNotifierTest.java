package org.openmodelica.crml.viatra;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Supplier;
import java.util.stream.Collectors;

import org.eclipse.emf.common.util.TreeIterator;
import org.eclipse.emf.common.util.URI;
import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.util.EcoreUtil;
import org.junit.jupiter.api.Test;
import org.openmodelica.crml.language.workspace.CrmlResource;
import org.openmodelica.crml.language.workspace.CrmlWorkspace;
import org.openmodelica.crml.model.base.typing.TypeInference;
import org.openmodelica.crml.model.base.typing.ValueType;
import org.openmodelica.crml.model.metamodel.BuiltinType;
import org.openmodelica.crml.model.metamodel.BuiltinTypeReference;
import org.openmodelica.crml.model.metamodel.CRMLPackage;
import org.openmodelica.crml.model.metamodel.Model;
import org.openmodelica.crml.model.metamodel.Variable;
import org.openmodelica.crml.model.metamodel.VariableReference;
import org.openmodelica.crml.viatra.derived.Dependencies;
import org.openmodelica.crml.viatra.derived.DerivedFeatureNotifier;
import org.openmodelica.crml.viatra.derived.PropagatingNotifier;
import org.openmodelica.crml.viatra.derived.RecomputingNotifier;
import org.openmodelica.crml.viatra.derived.TypingDependencies;

/**
 * TEMPORARY: the derived features made well-behaving for VIATRA, by
 * recomputing (option 1) and by propagating changes (option 2); remove after
 * review.
 */
class DerivedFeatureNotifierTest {

    private static final Path MODELS = Paths.get("../test-resources/src/main/resources/testModels");
    private static final String TEXT = "model M is {\n    Integer y is external;\n    Integer x is y + 1;\n};";
    private static final String MISMATCH = "x is declared INTEGER, but its value is REAL.";

    @Test
    void recomputingNotifiesTheChangesOnRefresh() {
        CrmlWorkspace workspace = new CrmlWorkspace();
        ViatraValidation validation = new ViatraValidation(workspace.getResourceSet(), new RecomputingNotifier());
        Model model = load(workspace, TEXT);
        validation.refresh();
        assertEquals(Collections.emptyList(), mismatches(validation));

        domain(model, "y").setBuiltinType(BuiltinType.REAL);
        assertEquals(Collections.emptyList(), mismatches(validation), "out of date until the refresh");
        assertFalse(validation.getNotifier().stale().isEmpty());
        validation.refresh();
        assertEquals(Arrays.asList(MISMATCH), mismatches(validation));

        domain(model, "y").setBuiltinType(BuiltinType.INTEGER);
        validation.refresh();
        assertEquals(Collections.emptyList(), mismatches(validation));
        validation.dispose();
    }

    @Test
    void propagatingNotifiesTheChangesAtOnce() {
        CrmlWorkspace workspace = new CrmlWorkspace();
        ViatraValidation validation = new ViatraValidation(workspace.getResourceSet(), new PropagatingNotifier());
        Model model = load(workspace, TEXT);
        assertEquals(Collections.emptyList(), mismatches(validation));
        int appeared = validation.appeared();

        domain(model, "y").setBuiltinType(BuiltinType.REAL);
        assertEquals(Arrays.asList(MISMATCH), mismatches(validation));
        assertEquals(appeared + 1, validation.appeared(), "the violation event, without a refresh");
        assertTrue(validation.getNotifier().stale().isEmpty());

        domain(model, "y").setBuiltinType(BuiltinType.INTEGER);
        assertEquals(Collections.emptyList(), mismatches(validation));
        assertTrue(validation.getNotifier().stale().isEmpty());

        // The recorded values go with the objects: reloading the text leaves
        // none on the objects of the old model, and disposing none at all.
        DerivedFeatureNotifier notifier = validation.getNotifier();
        List<EObject> old = all(model, EObject.class);
        assertTrue(old.stream().anyMatch(o -> EcoreUtil.getExistingAdapter(o, notifier) != null));
        Model reloaded = load(workspace, TEXT);
        assertTrue(old.stream().allMatch(o -> EcoreUtil.getExistingAdapter(o, notifier) == null));
        validation.dispose();
        assertTrue(all(reloaded, EObject.class).stream().allMatch(o -> EcoreUtil.getExistingAdapter(o, notifier) == null));
    }

    /** A kind TypeInference types is a kind TypingDependencies declares (and the reverse). */
    @Test
    void typingDependenciesFollowTheCasesOfTypeInference() {
        Set<String> cases = new HashSet<>();
        for (java.lang.reflect.Method method : TypeInference.class.getDeclaredMethods()) {
            if (method.getName().startsWith("case")) {
                cases.add(method.getName().substring("case".length()));
            }
        }
        Set<String> declared = new HashSet<>();
        for (Dependencies dependencies : TypingDependencies.ALL) {
            declared.add(dependencies.getKind().getName());
        }
        for (String kind : cases) {
            assertTrue(CRMLPackage.eINSTANCE.getEClassifier(kind) instanceof EClass, kind);
        }
        Set<String> missing = new HashSet<>(cases);
        missing.removeAll(declared);
        assertEquals(Collections.emptySet(), missing, "typed by TypeInference, not declared");
        // Declared beyond the cases: the kinds whose features are computed
        // elsewhere (declaredType, toType) or that pass changes on.
        Set<String> extra = new HashSet<>(declared);
        extra.removeAll(cases);
        assertEquals(new HashSet<>(Arrays.asList("Value", "CustomOperator", "Variable", "TypeReference",
            "IndirectTypeReference")), extra);
    }

    @Test
    void propagationKeepsUpWithChangesToTestModels() throws Exception {
        changeTestModels(PropagatingNotifier::new);
    }

    @Test
    void recomputingKeepsUpWithChangesToTestModels() throws Exception {
        changeTestModels(RecomputingNotifier::new);
    }

    /**
     * Loads test models and changes them in place; after each change, the
     * notifier has notified every change (after a refresh), and the
     * violations of the type rule are those computed from the derived
     * features directly.
     */
    private static void changeTestModels(Supplier<DerivedFeatureNotifier> notifiers) throws Exception {
        for (String file : new String[] {
                "use-cases/CoolingSystem_flattened_simple.crml",
                "use-cases/ICS_educational/Reqs_sri_CRML.crml",
                "crml-modelica-library-examples/TrafficLight/Spec_simplified.crml" }) {
            CrmlWorkspace workspace = new CrmlWorkspace(Collections.singletonList(MODELS.resolve("libraries")));
            ViatraValidation validation = new ViatraValidation(workspace.getResourceSet(), notifiers.get());
            workspace.loadLibraryPath();
            String text = new String(Files.readAllBytes(MODELS.resolve(file)), StandardCharsets.UTF_8);
            CrmlResource resource = workspace.load(URI.createURI("inline:/" + file), text);
            workspace.resolve();
            Checker check = new Checker(file, validation, resource.getRoot());
            check.run("loaded");

            List<BuiltinTypeReference> builtins = all(resource.getRoot(), BuiltinTypeReference.class);
            for (BuiltinTypeReference reference : builtins) {
                BuiltinType original = reference.getBuiltinType();
                for (BuiltinType other : new BuiltinType[] { BuiltinType.REAL, BuiltinType.BOOLEAN, BuiltinType.INTEGER }) {
                    reference.setBuiltinType(other);
                    check.run("builtin type set to " + other);
                }
                reference.setBuiltinType(original);
                check.run("builtin type restored");
            }
            List<Variable> variables = all(resource.getRoot(), Variable.class);
            List<VariableReference> uses = all(resource.getRoot(), VariableReference.class);
            for (int i = 0; i < Math.min(uses.size(), 30); i++) {
                VariableReference use = uses.get(i);
                Variable original = use.getVariable();
                use.setVariable(variables.get(i % variables.size()));
                check.run("reference retargeted");
                use.setVariable(original);
                check.run("reference restored");
            }
            for (int i = 0; i < Math.min(variables.size(), 30); i++) {
                Variable variable = variables.get(i);
                Boolean original = variable.getCollection();
                variable.setCollection(!Boolean.TRUE.equals(original));
                check.run("collection flipped");
                variable.setCollection(original);
                check.run("collection restored");
            }
            assertTrue(check.checks > 10, file + ": " + check.checks + " checks");
            System.out.println(file + ": " + check.checks + " changes checked, " + validation.violations().size() + " violations");
            validation.dispose();
        }
    }

    /** After a change: nothing stale, and the violations of the type rule as computed directly. */
    private static final class Checker {
        final String file;
        final ViatraValidation validation;
        final EObject root;
        int checks;

        Checker(String file, ViatraValidation validation, EObject root) {
            this.file = file;
            this.validation = validation;
            this.root = root;
        }

        void run(String step) {
            validation.refresh();
            checks++;
            String where = file + ", " + step;
            assertEquals(Collections.emptySet(), validation.getNotifier().stale(), where + ": not notified");
            Set<Object> expected = new HashSet<>();
            for (Variable variable : all(root, Variable.class)) {
                if (variable.getDefinition() != null
                        && mismatch(variable.getDeclaredType(), variable.getDefinition().getInferredType())) {
                    expected.add(variable);
                }
            }
            Set<Object> found = new HashSet<>();
            for (ViatraValidation.Violation violation : validation.violations()) {
                if (violation.getConstraint().getQuery().getFullyQualifiedName().endsWith(".definitionTypeMismatch")) {
                    found.add(violation.getKeyObjects().get("variable"));
                }
            }
            assertEquals(names(expected), names(found), where + ": type rule");
        }
    }

    /** The condition of definitionTypeMismatch, in Java. */
    private static boolean mismatch(ValueType declared, ValueType inferred) {
        return !declared.isUnknown() && !inferred.isUnknown() && !declared.equals(inferred)
            && !(declared.isSingle(BuiltinType.REAL) && inferred.isSingle(BuiltinType.INTEGER));
    }

    private static List<String> names(Set<Object> variables) {
        return variables.stream().map(v -> ((Variable) v).getName()).sorted().collect(Collectors.toList());
    }

    private static <T> List<T> all(EObject root, Class<T> type) {
        List<T> found = new ArrayList<>();
        for (TreeIterator<EObject> it = root.eAllContents(); it.hasNext();) {
            EObject next = it.next();
            if (type.isInstance(next)) {
                found.add(type.cast(next));
            }
        }
        return found;
    }

    private static Model load(CrmlWorkspace workspace, String text) {
        CrmlResource resource = workspace.load(URI.createURI("inline:/m.crml"), text);
        workspace.resolve();
        return (Model) resource.getRoot();
    }

    private static BuiltinTypeReference domain(Model model, String name) {
        for (Variable variable : model.getVariables()) {
            if (name.equals(variable.getName())) {
                return (BuiltinTypeReference) variable.getDomain();
            }
        }
        throw new AssertionError("no variable " + name);
    }

    private static List<String> mismatches(ViatraValidation validation) {
        return validation.violations().stream()
            .filter(v -> v.getConstraint().getQuery().getFullyQualifiedName().endsWith(".definitionTypeMismatch"))
            .map(ViatraValidation.Violation::getMessage).sorted().collect(Collectors.toList());
    }
}
