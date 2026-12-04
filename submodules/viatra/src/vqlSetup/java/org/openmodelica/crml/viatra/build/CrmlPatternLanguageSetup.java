package org.openmodelica.crml.viatra.build;

import java.util.HashMap;
import java.util.Map;
import java.util.ServiceLoader;

import org.eclipse.emf.ecore.EPackage;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.viatra.query.patternlanguage.emf.EMFPatternLanguageRuntimeModule;
import org.eclipse.viatra.query.patternlanguage.emf.EMFPatternLanguageStandaloneSetup;
import org.eclipse.viatra.query.patternlanguage.emf.annotations.IAnnotationValidatorLoader;
import org.eclipse.viatra.query.patternlanguage.emf.annotations.IPatternAnnotationValidator;
import org.eclipse.viatra.query.patternlanguage.emf.validation.whitelist.IPureElementProvider;
import org.eclipse.viatra.query.patternlanguage.emf.validation.whitelist.IPureWhitelistExtensionProvider;
import org.eclipse.viatra.query.runtime.base.comprehension.WellbehavingDerivedFeatureRegistry;
import org.openmodelica.crml.model.metamodel.CRMLPackage;

import com.google.inject.Guice;
import com.google.inject.Inject;
import com.google.inject.Injector;

/**
 * The VIATRA query language (VQL) as the Xtext Gradle builder runs it, with
 * the CRML metamodel known. Build time only: on the classpath of the builder
 * (the xtextLanguages configuration), never on a runtime classpath.
 *
 * <p>Outside Eclipse, VQL finds the metamodel a {@code .vql} file imports
 * (by its nsURI) in the global {@link EPackage.Registry} only. The generated
 * {@link CRMLPackage} registers itself there when it is first accessed, and it
 * gives each EClass its Java class, from which the generated query code takes
 * the class names; no .ecore or .genmodel file is needed.
 *
 * <p>The derived features that a notifier of org.openmodelica.crml.viatra.derived
 * keeps notified are registered as well-behaving, so that VQL accepts them in
 * path expressions: those of PropagatingNotifier, which both notifiers cover.
 * VQL warns of any other derived feature in a pattern, as the incremental
 * engine would not see its changes.
 *
 * <p>VQL looks up annotation validators ({@link ConstraintAnnotationValidator})
 * and lists of pure methods ({@link CrmlPureElements}) with
 * {@link ServiceLoader}, in the class loader of the current thread. In the
 * builder, that is not the class loader of the language, so neither VIATRA's
 * own nor these would be found: {@link Module} looks them up in the class
 * loader of this class.
 */
public class CrmlPatternLanguageSetup extends EMFPatternLanguageStandaloneSetup {

    /** As PropagatingNotifier.FEATURES, which this build-time class cannot refer to. */
    private static final EStructuralFeature[] WELL_BEHAVING = {
        CRMLPackage.Literals.VALUE__INFERRED_TYPE,
        CRMLPackage.Literals.VALUE__COLLECTION,
        CRMLPackage.Literals.BINARY_OPERATOR__AGGREGATOR,
        CRMLPackage.Literals.VARIABLE__DECLARED_TYPE,
        CRMLPackage.Literals.TYPE_REFERENCE__VALUE_TYPE };

    @Override
    public Injector createInjectorAndDoEMFRegistration() {
        EPackage.Registry.INSTANCE.put(CRMLPackage.eNS_URI, CRMLPackage.eINSTANCE);
        for (EStructuralFeature feature : WELL_BEHAVING) {
            WellbehavingDerivedFeatureRegistry.registerWellbehavingDerivedFeature(feature);
        }
        return super.createInjectorAndDoEMFRegistration();
    }

    @Override
    public Injector createInjector() {
        return Guice.createInjector(new Module());
    }

    /** VQL, with its services looked up in the class loader of the language. */
    public static class Module extends EMFPatternLanguageRuntimeModule {

        @Override
        public Class<? extends IAnnotationValidatorLoader> bindAnnotationValidatorLoader() {
            return AnnotationValidators.class;
        }

        @Override
        public Class<? extends IPureWhitelistExtensionProvider> bindIPureWhitelistExtensionProvider() {
            return PureElements.class;
        }
    }

    /** The annotation validators registered in META-INF/services. */
    public static class AnnotationValidators implements IAnnotationValidatorLoader {

        @Inject
        private Injector injector;

        @Override
        public Map<String, IPatternAnnotationValidator> getKnownValidators() {
            Map<String, IPatternAnnotationValidator> validators = new HashMap<>();
            for (IPatternAnnotationValidator validator : load(IPatternAnnotationValidator.class)) {
                injector.injectMembers(validator);
                validators.put(validator.getAnnotationName(), validator);
            }
            return validators;
        }
    }

    /** The lists of pure methods registered in META-INF/services. */
    public static class PureElements implements IPureWhitelistExtensionProvider {

        @Override
        public Iterable<IPureElementProvider> getPureElementExtensions() {
            return load(IPureElementProvider.class);
        }
    }

    private static <T> ServiceLoader<T> load(Class<T> service) {
        return ServiceLoader.load(service, CrmlPatternLanguageSetup.class.getClassLoader());
    }
}
