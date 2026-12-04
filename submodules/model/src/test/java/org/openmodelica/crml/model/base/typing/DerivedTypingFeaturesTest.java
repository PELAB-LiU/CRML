package org.openmodelica.crml.model.base.typing;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

import org.eclipse.emf.common.notify.Notification;
import org.eclipse.emf.common.notify.Notifier;
import org.eclipse.emf.common.notify.impl.AdapterImpl;
import org.eclipse.emf.common.util.EList;
import org.eclipse.emf.ecore.EReference;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.junit.jupiter.api.Test;
import org.openmodelica.crml.model.metamodel.BuiltinType;
import org.openmodelica.crml.model.metamodel.BuiltinTypeReference;
import org.openmodelica.crml.model.metamodel.CRMLFactory;
import org.openmodelica.crml.model.metamodel.CRMLPackage;
import org.openmodelica.crml.model.metamodel.Type;
import org.openmodelica.crml.model.metamodel.Variable;
import org.openmodelica.crml.model.metamodel.VariableReference;

/**
 * TEMPORARY: the derived typing features keep the contract of derived
 * features stated in crml.xcore; remove after review.
 */
class DerivedTypingFeaturesTest {

    private static final CRMLFactory F = CRMLFactory.eINSTANCE;

    private static final List<EStructuralFeature> DERIVED = Arrays.asList(
        CRMLPackage.Literals.VALUE__INFERRED_TYPE,
        CRMLPackage.Literals.VALUE__INFERRED_SIZE,
        CRMLPackage.Literals.VALUE__INFERRED_UNIT,
        CRMLPackage.Literals.VALUE__COLLECTION,
        CRMLPackage.Literals.VARIABLE__DECLARED_TYPE,
        CRMLPackage.Literals.TYPE_REFERENCE__VALUE_TYPE,
        CRMLPackage.Literals.BINARY_OPERATOR__AGGREGATOR,
        CRMLPackage.Literals.TYPE__ANCESTORS);

    @Test
    void areDerivedTransientVolatileAndReadOnly() {
        for (EStructuralFeature feature : DERIVED) {
            String name = feature.getEContainingClass().getName() + "." + feature.getName();
            assertTrue(feature.isDerived(), name);
            assertTrue(feature.isTransient(), name);
            assertTrue(feature.isVolatile(), name);
            assertFalse(feature.isChangeable(), name);
            if (feature instanceof EReference) {
                assertFalse(((EReference) feature).isContainment(), name);
            }
        }
    }

    @Test
    void followTheStoredFeaturesAndSendNoNotificationOfTheirOwn() {
        BuiltinTypeReference domain = F.createBuiltinTypeReference();
        domain.setBuiltinType(BuiltinType.REAL);
        Variable x = F.createVariable();
        x.setDomain(domain);
        VariableReference use = F.createVariableReference();
        use.setVariable(x);
        List<EStructuralFeature> notified = record(domain, x, use);

        assertEquals(ValueType.of(BuiltinType.REAL), use.getInferredType());
        assertEquals(use.getInferredType(), use.eGet(CRMLPackage.Literals.VALUE__INFERRED_TYPE));
        assertEquals(x.getDeclaredType(), x.eGet(CRMLPackage.Literals.VARIABLE__DECLARED_TYPE));
        assertFalse(use.isCollection());

        domain.setBuiltinType(BuiltinType.INTEGER);
        x.setCollection(true);

        assertEquals(ValueType.setOf(BuiltinType.INTEGER), use.getInferredType());
        assertEquals(ValueType.setOf(BuiltinType.INTEGER), x.getDeclaredType());
        assertTrue(use.isCollection());
        assertEquals(Arrays.asList(CRMLPackage.Literals.BUILTIN_TYPE_REFERENCE__BUILTIN_TYPE,
            CRMLPackage.Literals.VARIABLE__COLLECTION), notified);
    }

    @Test
    void ancestorsAreAnUnmodifiableListOfTheirFeature() {
        Type quantity = F.createType();
        Type pressure = F.createType();
        Type bar = F.createType();
        pressure.setParent(quantity);
        bar.setParent(pressure);

        EList<Type> ancestors = bar.getAncestors();

        assertEquals(Arrays.asList(pressure, quantity), ancestors);
        assertEquals(ancestors, bar.eGet(CRMLPackage.Literals.TYPE__ANCESTORS));
        assertTrue(ancestors instanceof EStructuralFeature.Setting);
        assertSame(bar, ((EStructuralFeature.Setting) ancestors).getEObject());
        assertSame(CRMLPackage.Literals.TYPE__ANCESTORS, ((EStructuralFeature.Setting) ancestors).getEStructuralFeature());
        assertThrows(UnsupportedOperationException.class, () -> ancestors.add(quantity));
    }

    /** The features of the notifications the notifiers send from now on. */
    private static List<EStructuralFeature> record(Notifier... notifiers) {
        List<EStructuralFeature> features = new ArrayList<>();
        for (Notifier notifier : notifiers) {
            notifier.eAdapters().add(new AdapterImpl() {
                @Override
                public void notifyChanged(Notification notification) {
                    if (!notification.isTouch()) {
                        features.add((EStructuralFeature) notification.getFeature());
                    }
                }
            });
        }
        return features;
    }
}
