package crml.web.teavm;

import org.teavm.model.BasicBlock;
import org.teavm.model.ClassHolder;
import org.teavm.model.ClassHolderTransformer;
import org.teavm.model.ClassHolderTransformerContext;
import org.teavm.model.Instruction;
import org.teavm.model.MethodHolder;
import org.teavm.model.MethodReference;
import org.teavm.model.Program;
import org.teavm.model.ValueType;
import org.teavm.model.instructions.InvokeInstruction;
import org.teavm.vm.spi.TeaVMHost;
import org.teavm.vm.spi.TeaVMPlugin;

/**
 * Adapts VIATRA to the browser while TeaVM compiles it.
 *
 * <p>Eclipse Collections, which VIATRA stores its matches in, makes the
 * spliterators of its lists with Spliterators.spliterator(Object[], int, int,
 * int), which TeaVM does not provide; everywhere, that call becomes
 * {@link ArraySpliterators#spliterator}.
 */
public class ViatraPlugin implements TeaVMPlugin, ClassHolderTransformer {
  private static final ValueType[] ARRAY_SPLITERATOR_SIGNATURE = {
      ValueType.arrayOf(ValueType.object("java.lang.Object")), ValueType.INTEGER, ValueType.INTEGER,
      ValueType.INTEGER, ValueType.object("java.util.Spliterator") };
  private static final MethodReference ARRAY_SPLITERATOR =
      new MethodReference("java.util.Spliterators", "spliterator", ARRAY_SPLITERATOR_SIGNATURE);
  private static final MethodReference ARRAY_SPLITERATOR_REPLACEMENT =
      new MethodReference(ArraySpliterators.class.getName(), "spliterator", ARRAY_SPLITERATOR_SIGNATURE);

  @Override
  public void install(TeaVMHost host) {
    host.add(this);
  }

  @Override
  public void transformClass(ClassHolder cls, ClassHolderTransformerContext context) {
    for (MethodHolder method : cls.getMethods()) {
      Program program = method.getProgram();
      if (program == null) {
        continue;
      }
      for (int i = 0; i < program.basicBlockCount(); i++) {
        BasicBlock block = program.basicBlockAt(i);
        for (Instruction instruction : block) {
          if (instruction instanceof InvokeInstruction
              && ARRAY_SPLITERATOR.equals(((InvokeInstruction) instruction).getMethod())) {
            ((InvokeInstruction) instruction).setMethod(ARRAY_SPLITERATOR_REPLACEMENT);
          }
        }
      }
    }
  }
}
