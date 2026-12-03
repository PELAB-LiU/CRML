package org.apache.log4j;

/** Stand-in for log4j 1.2 in the browser build, for VIATRA; see {@link Logger}. */
public class Level extends Priority {
  public static final Level WARN = new Level(30000);

  private Level(int level) {
    super(level);
  }
}
