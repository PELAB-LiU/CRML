package org.openmodelica.crml.viatra;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.stream.Collectors;

import org.eclipse.emf.common.util.URI;
import org.junit.jupiter.api.Test;
import org.openmodelica.crml.language.workspace.CrmlWorkspace;

/** Temporary: the VIATRA name-conflict constraint on the JVM, before the web build. */
class ViatraValidationTest {

    private static final URI URI_M = URI.createURI("inline:/m.crml");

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

    private static void load(CrmlWorkspace workspace, ViatraValidation validation, String text) {
        workspace.load(URI_M, text);
        workspace.resolve();
    }

    private static List<String> messages(ViatraValidation validation) {
        return validation.violations().stream().map(ViatraValidation.Violation::getMessage).sorted().collect(Collectors.toList());
    }
}
