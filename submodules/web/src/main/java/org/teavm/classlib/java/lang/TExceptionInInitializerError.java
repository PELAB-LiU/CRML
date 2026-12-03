package org.teavm.classlib.java.lang;

/**
 * java.lang.ExceptionInInitializerError, which TeaVM does not provide, for
 * the code VIATRA generates from VQL: each query is created lazily in a static
 * initializer, and a failure there is reported through this error.
 */
public class TExceptionInInitializerError extends LinkageError {
  private final Throwable exception;

  public TExceptionInInitializerError() {
    exception = null;
  }

  public TExceptionInInitializerError(String message) {
    super(message);
    exception = null;
  }

  public TExceptionInInitializerError(Throwable thrown) {
    super(null, thrown);
    exception = thrown;
  }

  public Throwable getException() {
    return exception;
  }
}
