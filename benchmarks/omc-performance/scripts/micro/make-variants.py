#!/usr/bin/env python3
"""Writes the micro-benchmark scripts (.mos) into a directory.

Each variant is one omc process; differences between variants isolate parts of
the verification's signal-reading script (result-signals.mos /
reference-signals.mos, built by Verifier/Signals in the compiler's tests):

  startup         omc starts, prints one line, exits (process baseline)
  read8           the 8 readSimulationResult calls of the real script, no loops
  harness8        the real script: 8 x (readSimulationResult + per-sample print loop)
  loop_full       per-sample loop body of the real script on a synthetic 2 x n array
                  (no file): print(String(a, significantDigits=15) + " " + String(b, ...) + "\\n")
  loop_string     the same, without print (only builds the string)
  loop_print      print of a constant line per sample (no String())
  loop_index      only reads r[1, i] per sample
  loop_empty      only assigns the loop index

Usage: make-variants.py <out dir> <result .mat file> <harness .mos> <n values...>
The harness script's result file path is rewritten to the given .mat file.
"""
import re
import sys
from pathlib import Path

out, mat, harness = Path(sys.argv[1]), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
ns = [int(x) for x in sys.argv[4:]]
out.mkdir(parents=True, exist_ok=True)

src = harness.read_text()
src = re.sub(r'readSimulationResult\("[^"]*"', 'readSimulationResult("%s"' % mat, src)
(out / "harness8.mos").write_text(src)

reads = [l for l in src.splitlines() if l.startswith("r := readSimulationResult(")]
(out / "read8.mos").write_text("echo(false);\n" + "\n".join(reads) + '\nprint("@@END\\n" + getErrorString() + "\\n");\n')
(out / "startup.mos").write_text('echo(false);\nprint("@@END\\n");\n')

bodies = {
    "loop_full": 'print(String(r[1, i], significantDigits = 15) + " " + String(r[2, i], significantDigits = 15) + "\\n");',
    "loop_string": 's := String(r[1, i], significantDigits = 15) + " " + String(r[2, i], significantDigits = 15) + "\\n";',
    "loop_print": 'print("0.123456789012345 0.987654321098765\\n");',
    "loop_index": "x := r[1, i];",
    "loop_empty": "j := i;",
}
for n in ns:
    for name, body in bodies.items():
        (out / f"{name}_n{n}.mos").write_text(
            "echo(false);\n"
            f"r := fill(0.123456789012345, 2, {n});\n"
            f"for i in 1:size(r, 2) loop {body} end for;\n"
            'print("@@END\\n" + getErrorString() + "\\n");\n')
print("\n".join(sorted(p.name for p in out.glob("*.mos"))))
