package org.openmodelica.crml.viatra.derived;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

import org.eclipse.emf.common.notify.Notification;
import org.eclipse.emf.common.notify.Notifier;
import org.eclipse.emf.common.notify.impl.AdapterImpl;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.emf.ecore.InternalEObject;
import org.eclipse.emf.ecore.impl.ENotificationImpl;
import org.eclipse.emf.ecore.resource.ResourceSet;
import org.eclipse.emf.ecore.util.EContentAdapter;
import org.eclipse.emf.ecore.util.EcoreUtil;
import org.eclipse.viatra.query.runtime.base.comprehension.WellbehavingDerivedFeatureRegistry;

/**
 * Makes derived features of the CRML metamodel well-behaving for VIATRA: it
 * sends a SET notification, with the exact old and new value, whenever the
 * value of one of {@link #getFeatures() its features} changes, so that
 * VIATRA's incremental (Rete) queries can use them in path expressions.
 *
 * <p>The derived features themselves are unchanged: computed on every read,
 * they send no notification. This adapter, installed on a resource set, adds
 * the notifications for those who need them:
 * <ul>
 * <li>it records the value of each feature of each object when the object
 *     enters the resource set, as VIATRA's index reads it then, in an adapter
 *     of the object ({@link Recorded}), which lives and goes with it;</li>
 * <li>when the value read from the feature differs from the one recorded, it
 *     records the new one and notifies the change ({@link #update}).</li>
 * </ul>
 * When to compare is the subclasses': {@link RecomputingNotifier} compares
 * everything on {@link #refresh()}, {@link PropagatingNotifier} what each
 * change of the model can affect, as it happens.
 *
 * <p>Install it before VIATRA's engine is created and before the models are
 * loaded, so that both see the objects at the same time.
 */
public abstract class DerivedFeatureNotifier extends EContentAdapter {

    private final Set<EStructuralFeature> features;
    private ResourceSet resourceSet;

    /**
     * The values of the features of one object, as last notified (or read
     * when the object entered the resource set): an adapter of the object,
     * found by its notifier ({@link EcoreUtil#getExistingAdapter}). Only an
     * object that has one of the features has one.
     */
    private final class Recorded extends AdapterImpl {
        final Map<EStructuralFeature, Object> values = new HashMap<>();

        @Override
        public boolean isAdapterForType(Object type) {
            return type == DerivedFeatureNotifier.this;
        }
    }

    protected DerivedFeatureNotifier(List<EStructuralFeature> features) {
        this.features = Collections.unmodifiableSet(new LinkedHashSet<>(features));
        for (EStructuralFeature feature : features) {
            if (!feature.isDerived() || feature.isMany()) {
                throw new IllegalArgumentException(feature.getName() + " is not a single-valued derived feature");
            }
            WellbehavingDerivedFeatureRegistry.registerWellbehavingDerivedFeature(feature);
        }
    }

    /** Starts following the objects of {@code resourceSet}. */
    public void install(ResourceSet resourceSet) {
        this.resourceSet = resourceSet;
        resourceSet.eAdapters().add(this);
    }

    /** Stops following the objects of {@code resourceSet}. */
    public void uninstall(ResourceSet resourceSet) {
        resourceSet.eAdapters().remove(this);
    }

    /** The derived features this notifier makes well-behaving. */
    public Set<EStructuralFeature> getFeatures() {
        return features;
    }

    /** Brings the notifications up to date with the model; a no-op if they always are. */
    public void refresh() {
    }

    /**
     * The objects whose recorded value of a feature is no longer the one the
     * feature gives: those whose change was not notified. Empty when the
     * notifier is up to date; for tests.
     */
    public Set<EObject> stale() {
        Set<EObject> stale = new LinkedHashSet<>();
        for (EObject object : objects()) {
            for (Map.Entry<EStructuralFeature, Object> value : recorded(object).values.entrySet()) {
                if (!Objects.equals(value.getValue(), object.eGet(value.getKey()))) {
                    stale.add(object);
                }
            }
        }
        return stale;
    }

    /** The objects of the resource set that have one of the features, in a list of their own. */
    protected List<EObject> objects() {
        List<EObject> objects = new ArrayList<>();
        if (resourceSet == null) {
            return objects;
        }
        for (Iterator<Notifier> it = resourceSet.getAllContents(); it.hasNext();) {
            Notifier next = it.next();
            if (next instanceof EObject && recorded((EObject) next) != null) {
                objects.add((EObject) next);
            }
        }
        return objects;
    }

    /**
     * Reads {@code feature} of {@code object}, an object of the resource set;
     * if it differs from the value recorded, records it and notifies the
     * change.
     *
     * @return true if the value changed
     */
    protected boolean update(EObject object, EStructuralFeature feature) {
        return live(object) && notifyChange(object, feature);
    }

    /**
     * As {@link #update}, also for an object no longer in the resource set,
     * whose features still read the model as it was when it left.
     */
    protected boolean notifyChange(EObject object, EStructuralFeature feature) {
        Recorded recorded = recorded(object);
        if (recorded == null || !recorded.values.containsKey(feature)) {
            return false;
        }
        Map<EStructuralFeature, Object> values = recorded.values;
        Object old = values.get(feature);
        Object now = object.eGet(feature);
        if (Objects.equals(old, now)) {
            return false;
        }
        values.put(feature, now);
        object.eNotify(new ENotificationImpl((InternalEObject) object, Notification.SET, feature, old, now));
        return true;
    }

    /** Called for each change of a feature that is not one of {@link #getFeatures()}. */
    protected abstract void changed(EObject object, Notification notification);

    @Override
    public void notifyChanged(Notification notification) {
        super.notifyChanged(notification);
        if (notification.isTouch() || !(notification.getNotifier() instanceof EObject)
                || features.contains(notification.getFeature())) {
            return;
        }
        changed((EObject) notification.getNotifier(), notification);
    }

    /**
     * Records the values of the features of an object that enters the
     * resource set; they are those VIATRA reads at the same time. Adding the
     * adapter while EMF adds this one to the same list is safe: EMF calls
     * setTarget once the list is updated.
     */
    @Override
    protected void setTarget(EObject target) {
        super.setTarget(target);
        Recorded recorded = null;
        for (EStructuralFeature feature : features) {
            if (feature.getEContainingClass().isSuperTypeOf(target.eClass())) {
                if (recorded == null) {
                    recorded = new Recorded();
                }
                recorded.values.put(feature, target.eGet(feature));
            }
        }
        if (recorded != null) {
            Recorded previous = recorded(target);
            if (previous != null) {
                target.eAdapters().remove(previous);
            }
            target.eAdapters().add(recorded);
        }
    }

    /** Forgets the values of an object that leaves the resource set. */
    @Override
    protected void unsetTarget(EObject target) {
        super.unsetTarget(target);
        Recorded recorded = recorded(target);
        if (recorded != null) {
            target.eAdapters().remove(recorded);
        }
    }

    /** The values recorded for {@code object}, or null if it has none of the features or is not followed. */
    private Recorded recorded(EObject object) {
        return (Recorded) EcoreUtil.getExistingAdapter(object, this);
    }

    /** False for an object of an unloaded resource, whose features are no longer read. */
    private static boolean live(EObject object) {
        return !object.eIsProxy() && object.eResource() != null;
    }
}
