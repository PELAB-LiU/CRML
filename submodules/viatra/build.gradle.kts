/*
 * Demo: CRML validation with VIATRA Query, incremental (Rete), so that the
 * violations follow the model as it changes. Kept out of :model and
 * :language, which the web build compiles from source; :web uses this
 * project as a jar.
 *
 * The queries are written in VQL (src/main/vql); the Xtext builder generates
 * their Java code at build time, as it does for crml.xcore in :model.
 *
 * VIATRA 2.8.2 is the last release for Java 8. It is published on
 * repo.eclipse.org (declared in the root build), not on Maven Central, as
 * Tycho bundles whose POMs list no dependencies: the bundles this project
 * needs are listed here, through VIATRA's aggregate POM where there is one.
 */
plugins {
    id("java-library")
    id("org.xtext.builder") version "4.0.0"
}

val viatraVersion = "2.8.2"
val emfCoreVersion: String by rootProject.extra
val xtextVersion: String by rootProject.extra
val slf4jVersion: String by rootProject.extra

// The setup that runs VQL in the Xtext builder with the CRML metamodel
// registered (src/vqlSetup, CrmlPatternLanguageSetup), the @Constraint
// annotation known and the pure CRML methods listed. Build time only: its
// classes go on the builder's classpath, never on a runtime classpath. Not a
// source set: the Xtext plugin would give it a generate task of its own,
// which would need the setup compiled to run.
val vqlSetupClasspath: Configuration by configurations.creating

val compileVqlSetup by tasks.registering(JavaCompile::class) {
    source = fileTree("src/vqlSetup/java")
    classpath = vqlSetupClasspath
    destinationDirectory.set(layout.buildDirectory.dir("classes/java/vqlSetup"))
    // Runs in the builder, on Gradle's JVM, against Xtext jars built for Java 11+.
    options.release.set(17)
}

dependencies {
    api(project(":model"))

    // The incremental (Rete) query engine over EMF models, with Eclipse
    // Collections: VIATRA's aggregate of the query runtime bundles.
    api("org.eclipse.viatra:viatra-query-runtime:$viatraVersion") {
        // VIATRA logs with the log4j 1.2 API. Instead of log4j 1.2 itself
        // (end of life, with known vulnerabilities, and unconfigured here),
        // the API comes from SLF4J's bridge, which passes the messages on to
        // the SLF4J logging every project uses. Never together with an SLF4J
        // binding to log4j 1 (slf4j-log4j12, slf4j-reload4j): messages would
        // go round in circles.
        exclude(group = "log4j", module = "log4j")
    }
    api("org.slf4j:log4j-over-slf4j:$slf4jVersion")

    // ── VQL in the Xtext builder (build time only) ─────────────────────────
    // The language, the query runtime its generator and validator use, and
    // Xbase, which VQL is built on. The metamodel: the classes of :model,
    // without its runtime dependencies (EMF comes with Xtext, and xbase.lib,
    // which :model holds at 2.25 for Java 8, must not reach Xtext 2.33).
    // Not VIATRA's viatra-query-language aggregate: it brings Guice 3.0 and
    // guice-multibindings 3.0, whose classes clash with Xtext's newer Guice.
    vqlSetupClasspath("org.eclipse.viatra:org.eclipse.viatra.query.patternlanguage.emf:$viatraVersion")
    vqlSetupClasspath("org.eclipse.xtext:org.eclipse.xtext.xbase:$xtextVersion")
    vqlSetupClasspath("org.eclipse.viatra:viatra-query-runtime:$viatraVersion")
    vqlSetupClasspath(project(":model")) { isTransitive = false }

    xtextLanguages(files(compileVqlSetup))
    // Its service registrations: the @Constraint validator and the pure methods.
    xtextLanguages(files("src/vqlSetup/resources"))
    xtextLanguages(project(":model")) { isTransitive = false }
    xtextLanguages("org.eclipse.viatra:viatra-query-runtime:$viatraVersion")
    xtextLanguages("org.eclipse.viatra:org.eclipse.viatra.query.patternlanguage.emf:$viatraVersion")
    xtextLanguages("org.eclipse.xtext:org.eclipse.xtext.xbase:$xtextVersion")
    xtextLanguages("org.eclipse.emf:org.eclipse.emf.codegen.ecore:$emfCoreVersion")

    testImplementation(project(":language"))
    testImplementation(platform("org.junit:junit-bom:5.10.1"))
    testImplementation("org.junit.jupiter:junit-jupiter:5.10.1")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

xtext {
    // Must match the Xtext artifacts declared above.
    version.set(xtextVersion)

    languages {
        create("vql") {
            setup.set("org.openmodelica.crml.viatra.build.CrmlPatternLanguageSetup")
            // The name VQL registers itself under. The default, made from the
            // name of the setup class, would not match it, and the outlets
            // below would not apply.
            qualifiedName.set("org.eclipse.viatra.query.patternlanguage.emf.EMFPatternLanguage")
            generator {
                // Registers the outlet as a Java source root, so javac
                // compiles the generated query classes with the others.
                outlet {
                    producesJava.set(true)
                    cleanAutomatically.set(true)
                }
            }
        }
    }

    sourceSets {
        getByName("main") {
            srcDir("src/main/vql")
            // VQL's own default is ./src-gen in the project.
            output.dir(languages.getByName("vql").generator.outlet, layout.buildDirectory.dir("vql/main"))
        }
    }
}

tasks.test {
    useJUnitPlatform()
}
