package org.openmodelica.crml.model.base;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Arrays;

import org.junit.jupiter.api.Test;
import org.openmodelica.crml.model.metamodel.CRMLFactory;
import org.openmodelica.crml.model.metamodel.Library;
import org.openmodelica.crml.model.metamodel.Type;
import org.openmodelica.crml.model.metamodel.TypeParameter;

/** TEMPORARY: feature test for the Type model (step 2); remove after review. */
class TypeSupportTest {

    private static final CRMLFactory F = CRMLFactory.eINSTANCE;

    private static Type type(String name, Type parent) {
        Type type = F.createType();
        type.setName(name);
        type.setParent(parent);
        return type;
    }

    private static TypeParameter param(Type type, String name) {
        TypeParameter parameter = F.createTypeParameter();
        parameter.setName(name);
        type.getParameters().add(parameter);
        return parameter;
    }

    @Test
    void parametersAreInheritedFromTheNearestAncestor() {
        Type pressure = type("Pressure", null);
        TypeParameter siUnit = param(pressure, "SIUnit");
        TypeParameter baseRate = param(pressure, "rate");
        Type bar = type("PressureBar", pressure);
        TypeParameter ownRate = param(bar, "rate");

        assertSame(siUnit, bar.findParameter("SIUnit"));
        assertNull(bar.getParameter("SIUnit"));
        assertSame(ownRate, bar.findParameter("rate"));
        assertSame(baseRate, pressure.findParameter("rate"));
        assertNull(bar.findParameter("offset"));
        assertEquals(Arrays.asList(pressure), bar.getAncestors());
    }

    @Test
    void ancestorsStopAtACycle() {
        Type a = type("A", null);
        Type b = type("B", a);
        a.setParent(b);

        assertEquals(Arrays.asList(b), a.getAncestors());
        assertNull(a.findParameter("SIUnit"));
    }

    @Test
    void aliasNameDropsTheBrackets() {
        assertEquals("bar", TypeSupport.aliasName("[bar]"));
        assertEquals("bar", TypeSupport.aliasName("bar"));
        assertEquals("bar", TypeSupport.aliasName("[bar"));
        assertEquals("bar", TypeSupport.aliasName("bar]"));
        assertNull(TypeSupport.aliasName(null));
    }

    @Test
    void typesAreMembersOfTheirLibrary() {
        Library library = F.createLibrary();
        Type pressure = type("Pressure", null);
        library.getTypes().add(pressure);

        assertTrue(library.getOwnedMembers().contains(pressure));
        assertEquals(Arrays.asList(pressure), library.getAllTypes());
        assertEquals(MemberKind.TYPE, MemberKind.of(pressure));
    }
}
