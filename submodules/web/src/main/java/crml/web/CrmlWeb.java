package crml.web;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import org.eclipse.emf.common.util.URI;
import org.eclipse.emf.ecore.EObject;
import org.teavm.jso.JSExport;

import org.openmodelica.crml.compiler.crmlcv2.OMCv2;
import org.openmodelica.crml.language.workspace.CrmlDiagnostic;
import org.openmodelica.crml.language.workspace.CrmlResource;
import org.openmodelica.crml.language.workspace.CrmlWorkspace;
import org.openmodelica.crml.language.workspace.SourcePosition;
import org.openmodelica.crml.model.metamodel.Model;
import org.openmodelica.crml.viatra.ViatraValidation;

/** Translates CRML text to Modelica in the browser with the omcv2 pipeline. */
public class CrmlWeb {
  public static void main(String[] args) { }

  /**
   * Returns the Modelica text, or a text starting with "ERROR " when the
   * translation fails.
   */
  @JSExport
  public static String translate(String crml, String within) {
    try {
      CrmlWorkspace workspace = new CrmlWorkspace();
      CrmlResource resource = workspace.load(crml);
      if (resource.getState() == CrmlResource.State.SYNTAX_ERRORS) {
        return "ERROR unable to parse";
      }
      // Resolving also validates: unresolved references and the CRML rules are among the errors.
      workspace.resolve();
      List<CrmlDiagnostic> errors = resource.getDiagnostics(CrmlDiagnostic.Severity.ERROR);
      if (!errors.isEmpty()) {
        // One text per call: the location would only be its inline URI.
        return "ERROR " + errors.get(0).format(CrmlDiagnostic.LocationStyle.NONE);
      }
      EObject dom = resource.getRoot();
      if (!(dom instanceof Model)) {
        return "ERROR unable to build the object model";
      }
      return "within " + within + ";\n" + new OMCv2().translate((Model) dom) + "\n";
    } catch (Exception e) {
      return "ERROR " + e;
    }
  }

  // Demo of incremental validation with VIATRA: one workspace and one
  // validation engine for the page, the text reloaded into the same resource
  // on every call, so the engine updates its violations from the changes
  // instead of validating the model again.
  private static final URI EDITOR = URI.createURI("inline:/editor.crml");
  private static CrmlWorkspace session;
  private static ViatraValidation validation;

  /**
   * Validates the text with the VIATRA constraints and returns one line per
   * violation ("line:column message", sorted), then a line with the number
   * of violations that appeared and disappeared since the first call. A
   * text starting with "ERROR " if the text cannot be validated.
   */
  @JSExport
  public static String validate(String crml) {
    try {
      if (session == null) {
        session = new CrmlWorkspace();
        validation = new ViatraValidation(session.getResourceSet());
      }
      CrmlResource resource = session.load(EDITOR, crml);
      if (resource.getState() == CrmlResource.State.SYNTAX_ERRORS) {
        return "ERROR unable to parse";
      }
      session.resolve();
      // The derived features (inferred types) changed: notify VIATRA.
      validation.refresh();
      List<String> lines = new ArrayList<>();
      for (ViatraValidation.Violation violation : validation.violations()) {
        // Located at the first object of the model among its keys.
        SourcePosition position = null;
        for (Object key : violation.getKeyObjects().values()) {
          if (key instanceof EObject && (position = SourcePosition.of((EObject) key)) != null) {
            break;
          }
        }
        String at = position == null ? "?" : position.getLine() + ":" + position.getColumn();
        lines.add(at + " " + violation.getMessage());
      }
      Collections.sort(lines);
      lines.add("(VIATRA events since the first call: " + validation.appeared() + " appeared, "
          + validation.disappeared() + " disappeared)");
      return String.join("\n", lines);
    } catch (Exception e) {
      return "ERROR " + e;
    }
  }
}
