package org.openmodelica.crml.viatra.derived;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.Iterator;

import org.eclipse.emf.common.notify.Notification;
import org.eclipse.emf.ecore.EObject;
import org.eclipse.emf.ecore.EReference;
import org.eclipse.emf.ecore.resource.Resource;
import org.eclipse.emf.ecore.EStructuralFeature;
import org.eclipse.emf.ecore.util.EcoreUtil;
import org.openmodelica.crml.model.metamodel.CRMLPackage;

/**
 * Option 1: compares every feature of every object on {@link #refresh()}, and
 * notifies the differences. Between a change of the model and the next
 * refresh, VIATRA's results that use these features are out of date.
 *
 * <p>Correct by construction: it reads the derived features as anyone does,
 * and needs to know nothing of what they depend on. A refresh costs one read
 * of each feature of each object of the resource set.
 *
 * <p>Objects also leave the model between refreshes (the workspace replaces
 * parsed sequences while it resolves, and unloads a file to load it again).
 * VIATRA removes an object from its index by reading its values, which must
 * then be those it was notified of: before VIATRA handles the removal (this
 * adapter comes first, being installed first), the changes of the objects
 * removed are notified.
 */
public class RecomputingNotifier extends DerivedFeatureNotifier {

    /** The single-valued derived features of the CRML metamodel. */
    public static final java.util.List<EStructuralFeature> FEATURES = Arrays.asList(
        CRMLPackage.Literals.VALUE__INFERRED_TYPE,
        CRMLPackage.Literals.VALUE__INFERRED_SIZE,
        CRMLPackage.Literals.VALUE__INFERRED_UNIT,
        CRMLPackage.Literals.VALUE__COLLECTION,
        CRMLPackage.Literals.VARIABLE__DECLARED_TYPE,
        CRMLPackage.Literals.TYPE_REFERENCE__VALUE_TYPE,
        CRMLPackage.Literals.BINARY_OPERATOR__AGGREGATOR);

    public RecomputingNotifier() {
        super(FEATURES);
    }

    @Override
    public void refresh() {
        for (EObject object : objects()) {
            for (EStructuralFeature feature : getFeatures()) {
                update(object, feature);
            }
        }
    }

    @Override
    protected void changed(EObject object, Notification notification) {
        // Compared on refresh() only.
    }

    @Override
    public void notifyChanged(Notification notification) {
        for (Iterator<EObject> it = EcoreUtil.getAllContents(removed(notification), false); it.hasNext();) {
            EObject object = it.next();
            for (EStructuralFeature feature : getFeatures()) {
                notifyChange(object, feature);
            }
        }
        super.notifyChanged(notification);
    }

    /** The objects that {@code notification} takes out of a container or a resource. */
    private static Collection<EObject> removed(Notification notification) {
        boolean contents = notification.getNotifier() instanceof Resource
            ? notification.getFeatureID(Resource.class) == Resource.RESOURCE__CONTENTS
            : notification.getFeature() instanceof EReference && ((EReference) notification.getFeature()).isContainment();
        if (!contents) {
            return Collections.emptyList();
        }
        Collection<EObject> removed = new ArrayList<>();
        switch (notification.getEventType()) {
            case Notification.REMOVE:
            case Notification.SET:
            case Notification.UNSET:
                if (notification.getOldValue() instanceof EObject) {
                    removed.add((EObject) notification.getOldValue());
                }
                break;
            case Notification.REMOVE_MANY:
                for (Object old : (Collection<?>) notification.getOldValue()) {
                    if (old instanceof EObject) {
                        removed.add((EObject) old);
                    }
                }
                break;
            default:
                break;
        }
        return removed;
    }
}
