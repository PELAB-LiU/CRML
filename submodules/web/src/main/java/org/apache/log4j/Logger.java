package org.apache.log4j;

/**
 * Stand-in for the log4j 1.2 API in the browser build, with the members VIATRA
 * calls. On the JVM, :viatra takes the API from SLF4J's log4j-over-slf4j
 * bridge, which TeaVM cannot compile: it creates its loggers through SLF4J's
 * LoggerFactory, which scans the class path for bindings and uses a
 * LinkedBlockingQueue. Messages of level WARN and above go to System.err;
 * appenders are ignored.
 */
public class Logger {
  private static final Logger ROOT = new Logger("root");

  private final String name;

  private Logger(String name) {
    this.name = name;
  }

  public static Logger getLogger(String name) { return new Logger(name); }
  public static Logger getLogger(Class<?> c) { return new Logger(c.getName()); }
  public static Logger getRootLogger() { return ROOT; }

  public String getName() { return name; }
  public Level getLevel() { return Level.WARN; }
  public void setAdditivity(boolean additive) { }
  public void addAppender(Appender appender) { }
  public boolean isDebugEnabled() { return false; }

  public void trace(Object message) { }
  public void debug(Object message) { }
  public void warn(Object message) { log("WARN", message, null); }
  public void warn(Object message, Throwable t) { log("WARN", message, t); }
  public void error(Object message) { log("ERROR", message, null); }
  public void error(Object message, Throwable t) { log("ERROR", message, t); }
  public void fatal(Object message, Throwable t) { log("FATAL", message, t); }

  private void log(String level, Object message, Throwable t) {
    System.err.println(level + " " + name + ": " + message + (t == null ? "" : " (" + t + ")"));
  }
}
