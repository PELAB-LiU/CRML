package crml.web.teavm;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Spliterator;

/** See {@link ViatraPlugin}. */
public final class ArraySpliterators {
  private ArraySpliterators() { }

  /**
   * Spliterators.spliterator(Object[], int, int, int), which TeaVM does not
   * provide: a spliterator over a copy of the elements from {@code from}
   * (inclusive) to {@code to} (exclusive). The characteristics are not kept.
   */
  public static <T> Spliterator<T> spliterator(Object[] array, int from, int to, int characteristics) {
    @SuppressWarnings("unchecked")
    ArrayList<T> copy = new ArrayList<>((java.util.List<T>) Arrays.asList(array).subList(from, to));
    return copy.spliterator();
  }
}
