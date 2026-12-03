package org.openmodelica.crml.viatra.build;

import org.eclipse.viatra.query.patternlanguage.emf.annotations.PatternAnnotationParameter;
import org.eclipse.viatra.query.patternlanguage.emf.annotations.PatternAnnotationValidator;

/**
 * Makes {@code @Constraint} known to VQL in the build, so that its attributes
 * are checked there: an unknown or missing attribute, or a value of the wrong
 * kind, fails the build instead of the program that reads the constraints
 * (org.openmodelica.crml.viatra.Constraint, which checks the rest: that the
 * key lists parameters, and the severity). Found through
 * META-INF/services, as VQL looks annotation validators up.
 */
public class ConstraintAnnotationValidator extends PatternAnnotationValidator {

    public ConstraintAnnotationValidator() {
        super("Constraint", "A validation rule: each match of the pattern is a problem.",
            new PatternAnnotationParameter("key", PatternAnnotationParameter.LIST,
                "The parameters that identify a violation, as {a, b}: the matches with the same values are one violation.",
                false, true),
            new PatternAnnotationParameter("message", PatternAnnotationParameter.STRING,
                "The message, with $param$ and $param.feature$ placeholders.", false, true),
            new PatternAnnotationParameter("severity", PatternAnnotationParameter.STRING,
                "\"error\", \"warning\" or \"info\".", false, true));
    }
}
