package org.openmodelica.crml.model.base.typing;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;
import org.openmodelica.crml.model.metamodel.BuiltinType;
import org.openmodelica.crml.model.metamodel.CRMLFactory;
import org.openmodelica.crml.model.metamodel.IntegerConstant;
import org.openmodelica.crml.model.metamodel.StringConstant;
import org.openmodelica.crml.model.metamodel.Type;
import org.openmodelica.crml.model.metamodel.TypeParameter;
import org.openmodelica.crml.model.metamodel.UnitCast;
import org.openmodelica.crml.model.metamodel.UserTypereference;
import org.openmodelica.crml.model.metamodel.Variable;
import org.openmodelica.crml.model.metamodel.VariableReference;

/** TEMPORARY: feature test for units on values (step 3); remove after review. */
class UnitInferenceTest {

    private static final CRMLFactory F = CRMLFactory.eINSTANCE;

    private static Type pressure() {
        Type pressure = F.createType();
        pressure.setName("Pressure");
        TypeParameter siUnit = F.createTypeParameter();
        siUnit.setName("SIUnit");
        StringConstant pa = F.createStringConstant();
        pa.setRawString("Pa");
        siUnit.setValue(pa);
        pressure.getParameters().add(siUnit);
        return pressure;
    }

    private static Type bar(Type parent) {
        Type bar = F.createType();
        bar.setName("PressureBar");
        bar.setParent(parent);
        bar.setAlias("[bar]");
        return bar;
    }

    private static IntegerConstant three() {
        IntegerConstant three = F.createIntegerConstant();
        three.setValue(3);
        return three;
    }

    @Test
    void aUnitWrittenAfterANumberIsItsTypeAndMakesItReal() {
        Type bar = bar(pressure());
        UnitCast cast = F.createUnitCast();
        cast.setValue(three());
        cast.setAlias("[bar]");
        cast.setUnit(bar);

        assertSame(bar, cast.getInferredUnit().getType());
        assertEquals("Pa", cast.getInferredUnit().getSIUnit());
        assertEquals(ValueType.of(BuiltinType.REAL), cast.getInferredType());
        assertEquals(Integer.valueOf(1), cast.getInferredSize());
    }

    @Test
    void aVariableOfAUserTypeIsARealInThatUnit() {
        Type bar = bar(pressure());
        UserTypereference ref = F.createUserTypereference();
        ref.setDomain(bar);
        Variable p0 = F.createVariable();
        p0.setName("P0");
        p0.setDomain(ref);
        VariableReference use = F.createVariableReference();
        use.setVariable(p0);

        assertEquals(ValueType.of(BuiltinType.REAL), p0.getDeclaredType());
        assertEquals(ValueType.of(BuiltinType.REAL), use.getInferredType());
        assertSame(bar, use.getInferredUnit().getType());
    }

    @Test
    void everythingElseIsUnknownForNow() {
        UnitCast unresolved = F.createUnitCast();
        unresolved.setValue(three());

        assertTrue(three().getInferredUnit().isUnknown());
        assertTrue(unresolved.getInferredUnit().isUnknown());
        assertNull(Unit.UNKNOWN.getSIUnit());
    }
}
