package org.openmodelica.crml.viatra.build;

import org.eclipse.emf.ecore.EPackage;
import org.eclipse.viatra.query.patternlanguage.emf.EMFPatternLanguageStandaloneSetup;
import org.openmodelica.crml.model.metamodel.CRMLPackage;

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
 */
public class CrmlPatternLanguageSetup extends EMFPatternLanguageStandaloneSetup {

    @Override
    public Injector createInjectorAndDoEMFRegistration() {
        EPackage.Registry.INSTANCE.put(CRMLPackage.eNS_URI, CRMLPackage.eINSTANCE);
        return super.createInjectorAndDoEMFRegistration();
    }
}
