package org.openmodelica.crml.viatra.derived;

import static org.openmodelica.crml.model.metamodel.CRMLPackage.Literals.*;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

import org.eclipse.emf.ecore.EStructuralFeature;

/**
 * What the typing features of each kind of object are computed from: the
 * dependencies that {@link PropagatingNotifier} follows. One entry per kind,
 * in the order of the cases of {@code TypeInference}, which these must match:
 * a dependency missing here is a change that goes unnotified. An object's own
 * stored features (an operator's kind, the lifts of an application) always
 * count, and are not listed.
 */
public final class TypingDependencies {

    private TypingDependencies() {
    }

    /** The dependencies, kind by kind. */
    public static final List<Dependencies> ALL = Collections.unmodifiableList(Arrays.asList(

        // Any value: its type, and whether that type is a set.
        Dependencies.of(VALUE).computes(VALUE__INFERRED_TYPE, VALUE__COLLECTION),

        // Constants and time: typed by their kind alone.
        Dependencies.of(BOOLEAN_CONSTANT),
        Dependencies.of(INTEGER_CONSTANT),
        Dependencies.of(REAL_CONSTANT),
        Dependencies.of(STRING_CONSTANT),
        Dependencies.of(TIME_VALUE),

        // x: the declared type of the variable it names.
        Dependencies.of(VARIABLE_REFERENCE).reads(VARIABLE_REFERENCE__VARIABLE),

        // e [u]: the type of the value.
        Dependencies.of(UNIT_CAST).reads(UNIT_CAST__VALUE),

        // new T ...: the type T names.
        Dependencies.of(CONSTRUCTOR_VALUE).reads(CONSTRUCTOR_VALUE__DOMAIN),

        // A call: the result domain of the operator it calls (not its arguments).
        Dependencies.of(COMPUTED_VALUE).reads(COMPUTED_VALUE__OPERATOR),
        // The operator passes a change of its result domain on to its calls.
        Dependencies.of(CUSTOM_OPERATOR).reads(OPERATOR__DOMAIN),

        // { a, b }, or a set declared with a domain.
        Dependencies.of(SET).reads(SET__DOMAIN, SET__ELEMENTS),

        // x.element: the type of x.
        Dependencies.of(SCATTERED_VALUE).reads(SCATTERED_VALUE__DATA),

        // A unary operator: its operand.
        Dependencies.of(UNARY_OPERATOR).reads(UNARY_OPERATOR__VALUE),

        // A binary operator: its operands; whether it aggregates, also from
        // them (the right one being a set).
        Dependencies.of(BINARY_OPERATOR).computes(BINARY_OPERATOR__AGGREGATOR)
            .reads(BINARY_OPERATOR__LHS, BINARY_OPERATOR__RHS),

        // Other expressions: their operands.
        Dependencies.of(PERIODS_VALUE).reads(PERIODS_VALUE__START_VALUE, PERIODS_VALUE__END_VALUE),
        Dependencies.of(INTEGRATE_VALUE).reads(INTEGRATE_VALUE__INTEGRAND, INTEGRATE_VALUE__INTERVAL),
        Dependencies.of(DURATION_VALUE).reads(DURATION_VALUE__EXP1, DURATION_VALUE__EXP2),
        Dependencies.of(PROJECTION_VALUE).reads(PROJECTION_VALUE__P1, PROJECTION_VALUE__P2),
        Dependencies.of(IF_VALUE).reads(IF_VALUE__CONDITION, IF_VALUE__THEN, IF_VALUE__OTHERVISE),

        // Declared types: of a variable, from its domain (and its own
        // collection flag); of a type reference, from what it names.
        Dependencies.of(VARIABLE).computes(VARIABLE__DECLARED_TYPE).reads(VARIABLE__DOMAIN),
        Dependencies.of(TYPE_REFERENCE).computes(TYPE_REFERENCE__VALUE_TYPE),
        Dependencies.of(INDIRECT_TYPE_REFERENCE).reads(INDIRECT_TYPE_REFERENCE__REFERRED_TYPE)));

    /** The features the dependencies compute. */
    public static List<EStructuralFeature> features() {
        List<EStructuralFeature> features = new ArrayList<>();
        for (Dependencies dependencies : ALL) {
            features.addAll(dependencies.getComputes());
        }
        return features;
    }
}
