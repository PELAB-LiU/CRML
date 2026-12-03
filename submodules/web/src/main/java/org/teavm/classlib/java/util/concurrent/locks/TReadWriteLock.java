package org.teavm.classlib.java.util.concurrent.locks;

/**
 * java.util.concurrent.locks.ReadWriteLock, which TeaVM does not provide,
 * for the Rete network of VIATRA. The browser runs one thread, so there is
 * nothing to lock.
 */
public interface TReadWriteLock {
  TLock readLock();
  TLock writeLock();
}
