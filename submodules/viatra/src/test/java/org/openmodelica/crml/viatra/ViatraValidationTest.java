package org.openmodelica.crml.viatra;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import org.eclipse.emf.common.util.Diagnostic;
import org.eclipse.emf.common.util.URI;
import org.junit.jupiter.api.Test;
import org.openmodelica.crml.language.validation.CRMLValidator;
import org.openmodelica.crml.language.validation.rules.ConstructorArguments;
import org.openmodelica.crml.language.validation.rules.NameConflicts;
import org.openmodelica.crml.language.validation.rules.PartialClassInstantiation;
import org.openmodelica.crml.language.validation.rules.UnnamedOperatorHasKeyword;
import org.openmodelica.crml.language.validation.rules.types.PartialTypeAlias;
import org.openmodelica.crml.language.validation.rules.types.RateNotZero;
import org.openmodelica.crml.language.validation.rules.types.RootTypeHasSIUnit;
import org.openmodelica.crml.language.validation.rules.types.TypeParameterNames;
import org.openmodelica.crml.language.validation.rules.types.TypeParent;
import org.openmodelica.crml.language.workspace.CrmlResource;
import org.openmodelica.crml.language.workspace.CrmlWorkspace;

/**
 * TEMPORARY: the VIATRA constraints on the JVM; remove after review. Each
 * check also compares the objects the constraints report with those the batch
 * validator reports, by the code of its rule.
 */
class ViatraValidationTest {

    private static final URI URI_M = URI.createURI("inline:/m.crml");

    /** The batch rule each constraint mirrors. */
    private static final Map<String, Integer> RULE = new HashMap<>();
    static {
        RULE.put("nameConflict", NameConflicts.CODE);
        RULE.put("unnamedOperatorWithoutKeyword", UnnamedOperatorHasKeyword.CODE);
        RULE.put("partialClassInstantiation", PartialClassInstantiation.CODE);
        RULE.put("argumentsForBuiltinType", ConstructorArguments.CODE);
        RULE.put("memberBoundTwice", ConstructorArguments.CODE);
        RULE.put("unknownTypeParameter", TypeParameterNames.CODE);
        RULE.put("typeParameterGivenTwice", TypeParameterNames.CODE);
        RULE.put("rateIsZero", RateNotZero.CODE);
        RULE.put("partialTypeAlias", PartialTypeAlias.CODE);
        RULE.put("typeBasedOnClass", TypeParent.CODE);
        RULE.put("typeBasedOnItself", TypeParent.CODE);
        RULE.put("typeWithoutSIUnit", RootTypeHasSIUnit.CODE);
    }

    /** Rules where the batch validator reports only the later of two elements, the constraints both. */
    private static final Set<Integer> REPORTS_BOTH = new HashSet<>(
        Arrays.asList(NameConflicts.CODE, ConstructorArguments.CODE, TypeParameterNames.CODE));

    private static final String PRESSURE = "    partial type Pressure is Quantity (SIUnit = \"Pa\");\n";

    @Test
    void followsTheModelAcrossReloads() {
        CrmlWorkspace workspace = new CrmlWorkspace();
        ViatraValidation validation = new ViatraValidation(workspace.getResourceSet());

        load(workspace, validation, "model M is {\n  Boolean x is true;\n  Boolean x is false;\n  Boolean y is true;\n};");
        assertEquals(Arrays.asList("x is declared more than once in M", "x is declared more than once in M"),
            messages(validation));

        load(workspace, validation, "model M is {\n  Boolean x is true;\n  Boolean z is false;\n  Boolean y is true;\n};");
        assertEquals(Collections.emptyList(), messages(validation));

        load(workspace, validation, "model M is {\n  Boolean y is true;\n  Boolean z is false;\n  Boolean y is true;\n};");
        assertEquals(Arrays.asList("y is declared more than once in M", "y is declared more than once in M"),
            messages(validation));
        assertEquals(4, validation.appeared());
        assertEquals(2, validation.disappeared());
        validation.dispose();
    }

    @Test
    void aValidModelHasNoViolations() {
        assertEquals("[]", check("model BasicUnit is {\n" + PRESSURE
            + "    type PressurePa is Pressure (userUnit = \"Pa\", rate = 1, offset = 0) alias [Pa];\n"
            + "    type PressureBar is Pressure(userUnit = \"bar\", rate = 1.e5, offset = 0) alias [bar];\n"
            + "    type Hour is Quantity (SIUnit = \"s\", rate = 60 * 60, u = 3) alias [h];\n"
            + "    class Pump is { String id; };\n"
            + "    Pump p is new Pump (id is \"P1\");\n"
            + "    Operator [ Boolean ] Boolean a 'with' Boolean b = a and b;\n"
            + "    PressureBar P0 is 3;\n"
            + "};"));
    }

    @Test
    void operators() {
        assertEquals("[An operator must have either a name or at least one keyword in its header, otherwise it cannot be called.]",
            check("model M is {\n"
                + "    Operator [ Boolean ] Boolean a Boolean b = a and b;\n"
                + "    Operator conj is Operator [ Boolean ] (Boolean a, Boolean b) = a and b;\n"
                + "};"));
    }

    @Test
    void constructors() {
        assertEquals("[Class Equipment is partial and cannot be instantiated., "
            + "Member y is bound more than once., Member y is bound more than once., "
            + "Only an object of a class can be constructed with an argument list; REAL is a built-in type.]",
            check("model M is {\n"
                + "    partial class Equipment is { String id; };\n"
                + "    class C is { Real x is external; Real y; };\n"
                + "    Equipment e is new Equipment (id is \"E1\");\n"
                + "    C q is new C (y is 1, y is 2);\n"
                + "    Real r is new Real (x is 1);\n"
                + "};"));
    }

    @Test
    void typeParameters() {
        assertEquals("[Parameter rate of type T is given more than once., "
            + "Parameter rate of type T is given more than once., "
            + "The rate of a type cannot be zero., The rate of a type cannot be zero., "
            + "Type T has no parameter unit; the parameters are SIUnit, userUnit, rate, offset, u.]",
            check("model M is {\n"
                + "    type T is Quantity (SIUnit = \"m\", unit = \"m\", rate = 1, rate = 2);\n"
                + "    type Z is Quantity (SIUnit = \"m\", rate = 0.0);\n"
                + "    type W is Quantity (SIUnit = \"m\", rate = 0);\n"
                + "};"));
    }

    @Test
    void typeHierarchy() {
        assertEquals("[Type A is based on itself., Type B is based on itself., "
            + "Type P is partial and cannot have an alias., "
            + "Type T can only be based on Quantity or on another type, not on class C., "
            + "Type U has no SIUnit: neither it nor a type it is based on gives one.]",
            check("model M is {\n" + PRESSURE
                + "    class C is { Real x; };\n"
                + "    type T is C (SIUnit = \"m\");\n"
                + "    type A is B (SIUnit = \"m\");\n"
                + "    type B is A;\n"
                + "    partial type P is Quantity (SIUnit = \"m\") alias [m];\n"
                + "    type U is Quantity (userUnit = \"m\");\n"
                + "    type PressureBar is Pressure (userUnit = \"bar\", rate = 1.e5) alias [bar];\n"
                + "};"));
    }

    /** The sorted messages of the constraints for {@code text}, checked against the batch validator. */
    private static String check(String text) {
        CrmlWorkspace workspace = new CrmlWorkspace();
        ViatraValidation validation = new ViatraValidation(workspace.getResourceSet());
        CrmlResource resource = workspace.load(URI_M, text);
        workspace.resolve();
        validation.refresh();
        // Linker errors are fine: new Real (x is 1) has one, x is not a member of Real.
        assertTrue(resource.getState() != CrmlResource.State.SYNTAX_ERRORS, resource.getErrors().toString());

        Map<Integer, Set<Object>> byViatra = new HashMap<>();
        for (ViatraValidation.Violation violation : validation.violations()) {
            String name = violation.getConstraint().getQuery().getFullyQualifiedName();
            Integer code = RULE.get(name.substring(name.lastIndexOf('.') + 1));
            byViatra.computeIfAbsent(code, c -> new HashSet<>()).add(violation.getKeyObjects().values().iterator().next());
        }
        Map<Integer, Set<Object>> byBatch = new HashMap<>();
        for (Diagnostic d : CRMLValidator.validate(resource.getRoot()).getChildren()) {
            if (CRMLValidator.DIAGNOSTIC_SOURCE.equals(d.getSource()) && d.getSeverity() == Diagnostic.ERROR
                    && RULE.containsValue(d.getCode())) {
                byBatch.computeIfAbsent(d.getCode(), c -> new HashSet<>()).add(d.getData().get(0));
            }
        }
        for (Integer code : new HashSet<>(RULE.values())) {
            Set<Object> viatra = byViatra.getOrDefault(code, Collections.emptySet());
            Set<Object> batch = byBatch.getOrDefault(code, Collections.emptySet());
            assertTrue(viatra.containsAll(batch), "rule " + code + ": batch " + batch + ", VIATRA " + viatra);
            if (!REPORTS_BOTH.contains(code)) {
                assertEquals(batch, viatra, "rule " + code);
            }
        }
        String messages = messages(validation).toString();
        validation.dispose();
        return messages;
    }

    private static void load(CrmlWorkspace workspace, ViatraValidation validation, String text) {
        workspace.load(URI_M, text);
        workspace.resolve();
        validation.refresh();
    }

    private static List<String> messages(ViatraValidation validation) {
        return validation.violations().stream().map(ViatraValidation.Violation::getMessage).sorted().collect(Collectors.toList());
    }
}
