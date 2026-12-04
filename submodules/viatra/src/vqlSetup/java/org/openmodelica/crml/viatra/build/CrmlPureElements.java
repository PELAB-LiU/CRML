package org.openmodelica.crml.viatra.build;

import java.util.Arrays;
import java.util.Collection;

import org.eclipse.viatra.query.patternlanguage.emf.validation.whitelist.IPureElementProvider;
import org.eclipse.viatra.query.patternlanguage.emf.validation.whitelist.PureWhitelist.PureElement;
import org.openmodelica.crml.model.base.TypeSupport;
import org.openmodelica.crml.model.base.typing.ValueType;

/**
 * The methods of the CRML model that VQL patterns may call in check() and
 * eval() expressions: those without side effects whose result depends on
 * their arguments only. Found through META-INF/services, as VQL looks
 * whitelists up; without it, VQL warns of an impure method call.
 */
public class CrmlPureElements implements IPureElementProvider {

    @Override
    public Collection<PureElement> getPureElements() {
        try {
            return Arrays.asList(
                pureMethod(TypeSupport.class.getMethod("isParameter", String.class)),
                // An immutable value: all its methods depend on their arguments only.
                pureClass(ValueType.class));
        } catch (NoSuchMethodException e) {
            throw new IllegalStateException(e);
        }
    }
}
