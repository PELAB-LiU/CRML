package org.openmodelica.crml.viatra.derived;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EReference;
import org.eclipse.emf.ecore.EStructuralFeature;

/**
 * What the derived features of one kind of object are computed from, apart
 * from the object's own stored features, which always count:
 * <ul>
 * <li>{@link #getOperands() operands}: containment features, whose objects'
 *     derived features it reads (the operands of an operator);</li>
 * <li>{@link #getReferences() references}: references, whose targets'
 *     derived features it reads (the variable a reference names).</li>
 * </ul>
 * A kind that {@link #getComputes() computes} no derived feature of its own
 * passes changes on: it counts as changed when what it reads changes (an
 * operator, whose calls read its result domain).
 *
 * <p>The declarations of a class apply to its subclasses: the dependencies of
 * an object are those of all the kinds it is an instance of.
 *
 * <pre>{@code
 * Dependencies.of(BINARY_OPERATOR).computes(BINARY_OPERATOR__AGGREGATOR).reads(BINARY_OPERATOR__LHS, BINARY_OPERATOR__RHS)
 * }</pre>
 */
public final class Dependencies {

    private final EClass kind;
    private final List<EStructuralFeature> computes;
    private final List<EReference> operands;
    private final List<EReference> references;

    private Dependencies(EClass kind, List<EStructuralFeature> computes, List<EReference> operands,
            List<EReference> references) {
        this.kind = kind;
        this.computes = Collections.unmodifiableList(computes);
        this.operands = Collections.unmodifiableList(operands);
        this.references = Collections.unmodifiableList(references);
    }

    /** The dependencies of {@code kind}: none yet. */
    public static Dependencies of(EClass kind) {
        return new Dependencies(kind, new ArrayList<>(), new ArrayList<>(), new ArrayList<>());
    }

    /** These, and the derived features of the kind given. */
    public Dependencies computes(EStructuralFeature... features) {
        List<EStructuralFeature> more = new ArrayList<>(computes);
        for (EStructuralFeature feature : Arrays.asList(features)) {
            check(feature);
            if (!feature.isDerived() || feature.isMany()) {
                throw new IllegalArgumentException(feature.getName() + " is not a single-valued derived feature");
            }
            more.add(feature);
        }
        return new Dependencies(kind, more, operands, references);
    }

    /**
     * These, and the operands (containment features) and references whose
     * objects' derived features the kind reads.
     */
    public Dependencies reads(EReference... features) {
        List<EReference> moreOperands = new ArrayList<>(operands);
        List<EReference> moreReferences = new ArrayList<>(references);
        for (EReference feature : features) {
            check(feature);
            if (feature.isContainment()) {
                moreOperands.add(feature);
            } else if (feature.getEOpposite() == null && !feature.isDerived()) {
                moreReferences.add(feature);
            } else {
                // The objects that refer to a changed one are found with an
                // ECrossReferenceAdapter, which follows neither.
                throw new IllegalArgumentException(feature.getName() + " has an opposite or is derived");
            }
        }
        return new Dependencies(kind, computes, moreOperands, moreReferences);
    }

    /** The class these dependencies are declared for (and its subclasses). */
    public EClass getKind() {
        return kind;
    }

    /** The derived features of the kind. */
    public List<EStructuralFeature> getComputes() {
        return computes;
    }

    /** The containment features whose objects' derived features the kind reads. */
    public List<EReference> getOperands() {
        return operands;
    }

    /** The references whose targets' derived features the kind reads. */
    public List<EReference> getReferences() {
        return references;
    }

    private void check(EStructuralFeature feature) {
        if (!kind.getEAllStructuralFeatures().contains(feature)) {
            throw new IllegalArgumentException(feature.getName() + " is not a feature of " + kind.getName());
        }
    }

    @Override
    public String toString() {
        return kind.getName() + " computes " + names(computes) + ", reads " + names(operands) + " " + names(references);
    }

    private static String names(List<? extends EStructuralFeature> features) {
        List<String> names = new ArrayList<>();
        for (EStructuralFeature feature : features) {
            names.add(feature.getName());
        }
        return names.toString();
    }
}
