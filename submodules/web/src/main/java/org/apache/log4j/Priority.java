package org.apache.log4j;

/** Stand-in for log4j 1.2 in the browser build, for VIATRA; see {@link Logger}. */
public class Priority {
  private final int level;

  Priority(int level) {
    this.level = level;
  }

  public boolean isGreaterOrEqual(Priority other) {
    return level >= other.level;
  }
}
