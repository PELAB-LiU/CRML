package org.openmodelica.crml.viatra;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.eclipse.emf.ecore.resource.ResourceSet;
import org.eclipse.viatra.query.runtime.api.AdvancedViatraQueryEngine;
import org.eclipse.viatra.query.runtime.api.IPatternMatch;
import org.eclipse.viatra.query.runtime.api.MatchUpdateAdapter;
import org.eclipse.viatra.query.runtime.api.ViatraQueryMatcher;
import org.eclipse.viatra.query.runtime.emf.EMFScope;
import org.openmodelica.crml.model.metamodel.CRMLPackage;
import org.openmodelica.crml.viatra.derived.DerivedFeatureNotifier;
import org.openmodelica.crml.viatra.derived.RecomputingNotifier;
import org.openmodelica.crml.viatra.queries.CrmlConstraints;

/**
 * Incremental validation of all CRML files of a resource set with VIATRA.
 * The engine follows the resource set from its creation on: the matches of
 * the constraint patterns are updated as the model changes, without
 * validating it again.
 *
 * <pre>{@code
 * ViatraValidation validation = new ViatraValidation(workspace.getResourceSet());
 * workspace.load(uri, text);
 * workspace.resolve();
 * for (ViatraValidation.Violation violation : validation.violations()) { ... }
 * }</pre>
 *
 * The constraints are the patterns of {@code CrmlConstraints.vql} annotated
 * with {@code @Constraint} (see {@link Constraint}); adding a rule is adding
 * such a pattern. Changes are propagated as they happen, so the model is also
 * validated in the states it goes through while it is loaded and resolved.
 */
public final class ViatraValidation {

    /** The matches of a constraint with the same key values. */
    public static final class Violation {
        private final Constraint constraint;
        private final Map<String, Object> keyObjects;
        private final String message;

        Violation(Constraint constraint, IPatternMatch match) {
            this.constraint = constraint;
            Map<String, Object> keys = new LinkedHashMap<>();
            for (String key : constraint.getKeys()) {
                keys.put(key, match.get(key));
            }
            this.keyObjects = Collections.unmodifiableMap(keys);
            this.message = constraint.messageOf(match);
        }

        public Constraint getConstraint() {
            return constraint;
        }

        /** The values of the key parameters, by name. */
        public Map<String, Object> getKeyObjects() {
            return keyObjects;
        }

        /** The message, made from one of the matches. */
        public String getMessage() {
            return message;
        }
    }

    /** The constraints of the generated queries of {@code CrmlConstraints.vql}. */
    public static List<Constraint> constraints() {
        return Constraint.of(CrmlConstraints.instance().getSpecifications());
    }

    private final ResourceSet resourceSet;
    private final DerivedFeatureNotifier notifier;
    private final AdvancedViatraQueryEngine engine;
    private final Map<Constraint, ViatraQueryMatcher<?>> matchers = new LinkedHashMap<>();
    /** By constraint and key: the number of matches of the violation. */
    private final Map<Constraint, Map<List<Object>, Integer>> matchCounts = new HashMap<>();
    private int appeared;
    private int disappeared;

    /** Validation with the derived features notified on {@link #refresh()} ({@link RecomputingNotifier}). */
    public ViatraValidation(ResourceSet resourceSet) {
        this(resourceSet, new RecomputingNotifier());
    }

    /**
     * Validation with the derived features made well-behaving by
     * {@code notifier}, which is installed on {@code resourceSet} here,
     * before the engine: the resource set should still be empty.
     */
    public ViatraValidation(ResourceSet resourceSet, DerivedFeatureNotifier notifier) {
        // The generated queries look the metamodel up by its nsURI in the
        // package registry, where the package registers itself when first used.
        CRMLPackage.eINSTANCE.getNsURI();
        this.resourceSet = resourceSet;
        this.notifier = notifier;
        notifier.install(resourceSet);
        engine = AdvancedViatraQueryEngine.createUnmanagedEngine(new EMFScope(resourceSet));
        for (Constraint constraint : constraints()) {
            ViatraQueryMatcher<? extends IPatternMatch> matcher = engine.getMatcher(constraint.getQuery());
            matchers.put(constraint, follow(constraint, matcher));
        }
    }

    /** Counts the violations of {@code constraint} that appear and disappear. */
    private <M extends IPatternMatch> ViatraQueryMatcher<M> follow(Constraint constraint, ViatraQueryMatcher<M> matcher) {
        Map<List<Object>, Integer> counts = new HashMap<>();
        matchCounts.put(constraint, counts);
        engine.addMatchUpdateListener(matcher, new MatchUpdateAdapter<M>(
            match -> {
                if (counts.merge(constraint.keyOf(match), 1, Integer::sum) == 1) {
                    appeared++;
                }
            },
            match -> {
                if (counts.merge(constraint.keyOf(match), -1, Integer::sum) == 0) {
                    counts.remove(constraint.keyOf(match));
                    disappeared++;
                }
            }), true);
        return matcher;
    }

    /**
     * Brings the constraints that use derived features up to date with the
     * changes of the model since the last refresh; needed after each change
     * with a {@link RecomputingNotifier}, a no-op with others.
     */
    public void refresh() {
        notifier.refresh();
    }

    /** The notifier of the derived features. */
    public DerivedFeatureNotifier getNotifier() {
        return notifier;
    }

    /** The current violations of all constraints. */
    public List<Violation> violations() {
        List<Violation> violations = new ArrayList<>();
        for (Map.Entry<Constraint, ViatraQueryMatcher<?>> entry : matchers.entrySet()) {
            Map<List<Object>, Violation> byKey = new LinkedHashMap<>();
            for (IPatternMatch match : entry.getValue().getAllMatches()) {
                byKey.computeIfAbsent(entry.getKey().keyOf(match), key -> new Violation(entry.getKey(), match));
            }
            violations.addAll(byKey.values());
        }
        return violations;
    }

    /** Number of violations that appeared since the engine was created. */
    public int appeared() {
        return appeared;
    }

    /** Number of violations that disappeared since the engine was created. */
    public int disappeared() {
        return disappeared;
    }

    /** Detaches the engine and the notifier from the resource set. */
    public void dispose() {
        // VIATRA takes the values out of its index by reading them: they
        // must be those it was notified of.
        notifier.refresh();
        engine.dispose();
        notifier.uninstall(resourceSet);
    }
}
