package org.openmodelica.crml.viatra;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.Set;

import org.eclipse.viatra.query.runtime.api.IPatternMatch;
import org.eclipse.viatra.query.runtime.api.IQuerySpecification;
import org.eclipse.viatra.query.runtime.api.ViatraQueryMatcher;
import org.eclipse.viatra.query.runtime.emf.helper.ViatraQueryRuntimeHelper;
import org.eclipse.viatra.query.runtime.matchers.psystem.annotations.PAnnotation;
import org.eclipse.viatra.query.runtime.matchers.psystem.annotations.ParameterReference;

/**
 * A validation rule written as a VQL pattern annotated with {@code @Constraint}:
 * each match of the pattern is a problem, and the matches with the same values
 * of the key parameters are one violation.
 *
 * <pre>
 * &#64;Constraint(key = {member}, severity = "error", message = "$name$ is declared twice")
 * pattern nameConflict(member : NamedEntity, name : java String) { ... }
 * </pre>
 *
 * Attributes, all required: {@code key} (the parameters that identify a
 * violation), {@code message} (with {@code $param$} and
 * {@code $param.feature$} placeholders) and {@code severity}
 * ({@code "error"}, {@code "warning"} or {@code "info"}).
 *
 * <p>VIATRA's own code generators only know the annotation in Eclipse; the
 * generated query keeps it, and this class reads it from there.
 */
public final class Constraint {

    /** Severity of the violations of a constraint. */
    public enum Severity { ERROR, WARNING, INFO }

    /** Name of the annotation. */
    public static final String ANNOTATION = "Constraint";

    private static final Set<String> ATTRIBUTES = new HashSet<>(Arrays.asList("key", "message", "severity"));

    private final IQuerySpecification<? extends ViatraQueryMatcher<? extends IPatternMatch>> query;
    private final String message;
    private final Severity severity;
    private final List<String> keys;

    // Safe: the matchers of every query specification are ViatraQueryMatchers.
    @SuppressWarnings("unchecked")
    private Constraint(IQuerySpecification<?> query, String message, Severity severity, List<String> keys) {
        this.query = (IQuerySpecification<? extends ViatraQueryMatcher<? extends IPatternMatch>>) query;
        this.message = message;
        this.severity = severity;
        this.keys = Collections.unmodifiableList(keys);
    }

    /** The constraints of the queries annotated with {@code @Constraint}, in the order given. */
    public static List<Constraint> of(Collection<? extends IQuerySpecification<?>> queries) {
        List<Constraint> constraints = new ArrayList<>();
        for (IQuerySpecification<?> query : queries) {
            for (PAnnotation annotation : query.getAnnotationsByName(ANNOTATION)) {
                constraints.add(of(query, annotation));
            }
        }
        return constraints;
    }

    private static Constraint of(IQuerySpecification<?> query, PAnnotation annotation) {
        for (String attribute : annotation.getAllAttributeNames()) {
            if (!ATTRIBUTES.contains(attribute)) {
                throw invalid(query, "unknown attribute " + attribute);
            }
        }
        String message = string(query, annotation, "message");
        String severity = string(query, annotation, "severity");
        List<String> keys = parameters(query, annotation, "key");
        if (keys.isEmpty()) {
            throw invalid(query, "no key");
        }
        try {
            return new Constraint(query, message, Severity.valueOf(severity.toUpperCase(Locale.ROOT)), keys);
        } catch (IllegalArgumentException e) {
            throw invalid(query, "unknown severity " + severity);
        }
    }

    /** The query whose matches are the problems. */
    public IQuerySpecification<? extends ViatraQueryMatcher<? extends IPatternMatch>> getQuery() {
        return query;
    }

    public Severity getSeverity() {
        return severity;
    }

    /** The names of the key parameters. */
    public List<String> getKeys() {
        return keys;
    }

    /** The values of the key parameters in {@code match}: the violation it belongs to. */
    public List<Object> keyOf(IPatternMatch match) {
        List<Object> values = new ArrayList<>();
        for (String key : keys) {
            values.add(match.get(key));
        }
        return values;
    }

    /** The message for {@code match}, its placeholders filled in. */
    public String messageOf(IPatternMatch match) {
        return ViatraQueryRuntimeHelper.getMessage(match, message);
    }

    private static String string(IQuerySpecification<?> query, PAnnotation annotation, String attribute) {
        Optional<Object> value = annotation.getFirstValue(attribute);
        if (!value.isPresent() || !(value.get() instanceof String)) {
            throw invalid(query, attribute + " must be given, as a string");
        }
        return (String) value.get();
    }

    /** The names of the parameters an attribute lists; {@code {a, b}} is generated as a list. */
    private static List<String> parameters(IQuerySpecification<?> query, PAnnotation annotation, String attribute) {
        List<String> names = new ArrayList<>();
        for (Object value : annotation.getAllValues(attribute)) {
            for (Object item : value instanceof List ? (List<?>) value : Arrays.asList(value)) {
                if (!(item instanceof ParameterReference)) {
                    throw invalid(query, attribute + " must list parameters of the pattern");
                }
                names.add(((ParameterReference) item).getName());
            }
        }
        return names;
    }

    private static IllegalArgumentException invalid(IQuerySpecification<?> query, String problem) {
        return new IllegalArgumentException("@" + ANNOTATION + " of " + query.getFullyQualifiedName() + ": " + problem);
    }
}
