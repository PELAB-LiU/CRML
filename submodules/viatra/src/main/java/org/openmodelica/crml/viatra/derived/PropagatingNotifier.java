package org.openmodelica.crml.viatra.derived;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.eclipse.emf.common.notify.Notification;
import org.eclipse.emf.ecore.EClass;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EReference;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.emf.ecore.resource.ResourceSet;
import org.eclipse.emf.ecore.util.ECrossReferenceAdapter;

/**
 * Option 2: on each change of the model, recomputes the derived features the
 * change can affect, and notifies those that changed, as it happens: no
 * refresh is needed, and the work is proportional to the change.
 *
 * <p>What can be affected comes from {@link Dependencies} declarations, by
 * default {@link TypingDependencies}; this class only follows them, the other
 * way round. When the derived features of an object change, or a kind that
 * computes none is reached, the change goes on to:
 * <ul>
 * <li>its container, if the container reads it as an operand;</li>
 * <li>the objects that refer to it, with a reference they read (found with an
 *     {@link ECrossReferenceAdapter}).</li>
 * </ul>
 * A change of an object's own stored features starts there. A dependency
 * missing from the declarations is a change that goes unnotified;
 * {@link #stale()} finds those.
 */
public class PropagatingNotifier extends DerivedFeatureNotifier {

    /** The features of {@link TypingDependencies}, which this notifier keeps notified by default. */
    public static final List<EStructuralFeature> FEATURES = Collections.unmodifiableList(TypingDependencies.features());

    private final List<Dependencies> dependencies;
    private final ECrossReferenceAdapter crossReferences = new ECrossReferenceAdapter();
    /** By class: the dependencies of its objects, merged. */
    private final Map<EClass, Kind> kinds = new HashMap<>();
    /** By class: the references of the dependencies that can refer to its objects. */
    private final Map<EClass, List<EReference>> referredBy = new HashMap<>();

    /** Notifies the typing features ({@link TypingDependencies}). */
    public PropagatingNotifier() {
        this(TypingDependencies.ALL);
    }

    /** Notifies the features that {@code dependencies} compute, following them. */
    public PropagatingNotifier(List<Dependencies> dependencies) {
        super(computed(dependencies));
        this.dependencies = new ArrayList<>(dependencies);
    }

    private static List<EStructuralFeature> computed(List<Dependencies> dependencies) {
        Set<EStructuralFeature> features = new LinkedHashSet<>();
        for (Dependencies d : dependencies) {
            features.addAll(d.getComputes());
        }
        return new ArrayList<>(features);
    }

    /**
     * Installs the notifier, after the cross referencer it finds referring
     * objects with: adapters are notified in order, so the cross referencer is
     * up to date when the notifier asks it.
     */
    @Override
    public void install(ResourceSet resourceSet) {
        resourceSet.eAdapters().add(crossReferences);
        super.install(resourceSet);
    }

    @Override
    public void uninstall(ResourceSet resourceSet) {
        super.uninstall(resourceSet);
        resourceSet.eAdapters().remove(crossReferences);
    }

    @Override
    protected void changed(EObject object, Notification notification) {
        Kind kind = kind(object.eClass());
        // A kind that computes nothing passes on the changes of what it reads only.
        boolean passedOn = kind.computes.isEmpty() && kind.reads(notification.getFeature());
        propagate(object, passedOn);
    }

    /** Recomputes {@code start}, and what depends on what changes, transitively. */
    private void propagate(EObject start, boolean passedOn) {
        Deque<EObject> pending = new ArrayDeque<>();
        Deque<Boolean> passing = new ArrayDeque<>();
        pending.add(start);
        passing.add(passedOn);
        while (!pending.isEmpty()) {
            EObject object = pending.poll();
            boolean passes = passing.poll();
            if (!recompute(object, passes)) {
                continue;
            }
            EObject container = object.eContainer();
            if (container != null && kind(container.eClass()).operands.contains(object.eContainmentFeature())) {
                pending.add(container);
                passing.add(true);
            }
            for (EReference reference : referredBy(object.eClass())) {
                for (EStructuralFeature.Setting setting : crossReferences.getInverseReferences(object, false)) {
                    if (setting.getEStructuralFeature() == reference) {
                        pending.add(setting.getEObject());
                        passing.add(true);
                    }
                }
            }
        }
    }

    /**
     * Updates the derived features of {@code object}; true if one changed, or
     * if its kind computes none and a change {@code passes} through it.
     */
    private boolean recompute(EObject object, boolean passes) {
        Kind kind = kind(object.eClass());
        if (kind.computes.isEmpty()) {
            return passes;
        }
        boolean changed = false;
        for (EStructuralFeature feature : kind.computes) {
            changed |= update(object, feature);
        }
        return changed;
    }

    /** The dependencies of the objects of {@code eClass}: those of the kinds it is a subclass of. */
    private Kind kind(EClass eClass) {
        return kinds.computeIfAbsent(eClass, c -> {
            Kind kind = new Kind();
            for (Dependencies d : dependencies) {
                if (d.getKind().isSuperTypeOf(c)) {
                    kind.computes.addAll(d.getComputes());
                    kind.operands.addAll(d.getOperands());
                    kind.references.addAll(d.getReferences());
                }
            }
            return kind;
        });
    }

    /** The references, read by some kind, that can refer to the objects of {@code eClass}. */
    private List<EReference> referredBy(EClass eClass) {
        return referredBy.computeIfAbsent(eClass, c -> {
            List<EReference> references = new ArrayList<>();
            for (Dependencies d : dependencies) {
                for (EReference reference : d.getReferences()) {
                    if (reference.getEReferenceType().isSuperTypeOf(c) && !references.contains(reference)) {
                        references.add(reference);
                    }
                }
            }
            return references;
        });
    }

    /** The dependencies of one class, merged from those of the kinds it is a subclass of. */
    private static final class Kind {
        final Set<EStructuralFeature> computes = new LinkedHashSet<>();
        final Set<EReference> operands = new LinkedHashSet<>();
        final Set<EReference> references = new LinkedHashSet<>();

        boolean reads(Object feature) {
            return operands.contains(feature) || references.contains(feature);
        }
    }
}
