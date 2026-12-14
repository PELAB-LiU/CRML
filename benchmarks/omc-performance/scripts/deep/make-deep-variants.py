#!/usr/bin/env python3
"""Writes the deep-dive scripts (.mos) for localizing the slow signal-reading
script, plus variants.tsv describing each one.

Every variant is one omc process. Each group changes one factor and keeps the
rest fixed:

  body    what the loop body does: constants only vs reading 1, 2 or 4 variables
  ctx     where the reads happen: for loop, while loop, top-level statements
          (no loop), inside a Modelica function, with echo(true)
  size    size of the variable that is read (2 x N Real array, N = 1 .. 10000),
          plus a big array that exists but is not read
  type    element type of the array that is read (Real, Integer, Boolean, String)
  origin  where the 2 x 502 data comes from: a real result file, fill(), linspace()
  env     session state: 1000 extra variables defined, Modelica Standard Library loaded
  scale   number of iterations n, with a fixed-size variable
  real    representative real scripts from the suite, unchanged and without loops

Usage: make-deep-variants.py <out dir> <inputs/real dir> <iterations>
<iterations> (default 300) is the loop count of the body/ctx/size/type/env groups.
"""
import re
import sys
from pathlib import Path

out, real = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
N = int(sys.argv[3]) if len(sys.argv) > 3 else 300
out.mkdir(parents=True, exist_ok=True)
for p in out.glob("*.mos"):
    p.unlink()
END = 'print("\\n@@END\\n" + getErrorString() + "\\n");\n'
rows = []


def add(name, group, factor, value, iterations, reads_per_iter, body, desc):
    (out / f"{name}.mos").write_text("echo(false);\n" + body.rstrip("\n") + "\n" + END
                                     if not body.startswith("echo(true)") else body.rstrip("\n") + "\n" + END)
    rows.append([name, group, factor, str(value), str(iterations), str(reads_per_iter), desc])


add("startup", "base", "none", "", 0, 0, "", "omc start, print, exit")

# --- body: what the loop body does (k := 7 is defined in all of them) --------
bodies = [
    ("body_assign_const", "j := 1;", 0),
    ("body_print_String_const", "print(String(1));", 0),
    ("body_print_String_sd15_const", "print(String(0.123456789012345, significantDigits = 15));", 0),
    ("body_print_concat_const", 'print("0.1" + " " + "0.2" + "\\n");', 0),
    ("body_assign_loopvar", "j := i;", 1),
    ("body_print_String_loopvar", "print(String(i));", 1),
    ("body_print_String_global", "print(String(k));", 1),
    ("body_print_String_loopvar_x2", "print(String(i) + String(i));", 2),
    ("body_assign_sum_loopvar_x4", "j := i + i + i + i;", 4),
    ("body_print_String_loopvar_x4", "print(String(i) + String(i) + String(i) + String(i));", 4),
]
for name, b, reads in bodies:
    add(name, "body", "loop body", b, N, reads, f"k := 7;\nfor i in 1:{N} loop {b} end for;", b)

# --- ctx: same reads, different context --------------------------------------
add("ctx_for", "ctx", "context", "for loop", N, 1, f"k := 7;\nfor i in 1:{N} loop x := k; end for;",
    "x := k in a for loop")
add("ctx_while", "ctx", "context", "while loop", N, 3,
    f"k := 7;\nn := 0;\nwhile n < {N} loop n := n + 1; x := k; end while;",
    "x := k in a while loop (also reads n twice per iteration)")
add("ctx_unrolled", "ctx", "context", "top-level statements", N, 1,
    "k := 7;\n" + "".join("x := k;\n" for _ in range(N)), f"{N} top-level statements x := k (no loop)")
add("ctx_unrolled_const", "ctx", "context", "top-level statements, constant", N, 0,
    "k := 7;\n" + "".join("x := 7;\n" for _ in range(N)), f"{N} top-level statements x := 7 (no read)")
add("ctx_function", "ctx", "context", "inside a function", N, 1,
    'loadString("function f input Integer k; input Integer n; output Integer x; '
    'algorithm for i in 1:n loop x := k; end for; end f;");\n'
    f"k := 7;\nx := f(k, {N});\nprint(String(x) + \"\\n\");", "the same loop inside a Modelica function, called once")
add("ctx_function_defined_only", "ctx", "context", "function defined, not called", 0, 0,
    'loadString("function f input Integer k; input Integer n; output Integer x; '
    'algorithm for i in 1:n loop x := k; end for; end f;");\nk := 7;',
    "baseline for ctx_function: define the function, do not call it")
add("ctx_echo_true", "ctx", "context", "for loop, echo(true)", N, 1,
    f"echo(true);\nk := 7;\nfor i in 1:{N} loop x := k; end for;\necho(false);", "ctx_for with echo(true)")

# --- size: size of the array that is read ------------------------------------
for n_cols in (1, 10, 100, 1000, 5000, 10000):
    add(f"size_read_r_2x{n_cols}", "size", "elements in r", 2 * n_cols, N, 1,
        f"r := fill(0.5, 2, {n_cols});\nfor i in 1:{N} loop x := r[1, 1]; end for;",
        f"x := r[1, 1] with r = fill(0.5, 2, {n_cols})")
add("size_unread_r_2x10000", "size", "elements in r (not read)", 20000, N, 1,
    f"k := 7;\nr := fill(0.5, 2, 10000);\nfor i in 1:{N} loop x := k; end for;",
    "x := k while r = fill(0.5, 2, 10000) exists but is not read")
add("size_sizeof_r_2x10000", "size", "elements in r (size())", 20000, N, 1,
    f"r := fill(0.5, 2, 10000);\nfor i in 1:{N} loop x := size(r, 2); end for;",
    "x := size(r, 2) with r = fill(0.5, 2, 10000)")
add("size_setup_only_2x10000", "size", "elements in r (no loop)", 20000, 0, 0,
    "r := fill(0.5, 2, 10000);", "baseline: create r = fill(0.5, 2, 10000), no loop")

# --- type: element type of the array that is read ----------------------------
for t, v in (("Real", "0.5"), ("Integer", "1"), ("Boolean", "true"), ("String", '"a"')):
    add(f"type_{t}_2x5000", "type", "element type", t, N, 1,
        f"a := fill({v}, 2, 5000);\nfor i in 1:{N} loop x := a[1, 1]; end for;",
        f"x := a[1, 1] with a = fill({v}, 2, 5000)")

# --- origin: where the 2 x 502 data comes from (real loop body, 502 iterations)
full = 'print(String(r[1, i], significantDigits = 15) + " " + String(r[2, i], significantDigits = 15) + "\\n");'
mat = real / "TemplateOr_verif_ref.mat"
origins = {
    "origin_result_file": f'r := readSimulationResult("{mat}", {{time, b1_or_b2}});',
    "origin_fill": "r := fill(0.123456789012345, 2, 502);",
    "origin_linspace": "r := {linspace(0, 1, 502), linspace(1, 2, 502)};",
}
for name, setup in origins.items():
    add(name, "origin", "data origin", name.replace("origin_", ""), 502, 4,
        f"{setup}\nfor i in 1:size(r, 2) loop {full} end for;", setup)

# --- env: session state ------------------------------------------------------
add("env_baseline", "env", "session", "plain", N, 1, f"k := 7;\nfor i in 1:{N} loop x := k; end for;",
    "x := k in a loop (same as ctx_for)")
add("env_1000_vars", "env", "session", "1000 extra variables", N, 1,
    "".join(f"v{j} := {j};\n" for j in range(1000)) + f"k := 7;\nfor i in 1:{N} loop x := k; end for;",
    "1000 scalar variables defined first")
add("env_1000_vars_only", "env", "session", "1000 extra variables, no loop", 0, 0,
    "".join(f"v{j} := {j};\n" for j in range(1000)) + "k := 7;", "baseline for env_1000_vars")
add("env_msl", "env", "session", "MSL 4.0.0 loaded", N, 1,
    f'loadModel(Modelica, {{"4.0.0"}});\nk := 7;\nfor i in 1:{N} loop x := k; end for;',
    "Modelica Standard Library loaded first")
add("env_msl_only", "env", "session", "MSL 4.0.0 loaded, no loop", 0, 0,
    'loadModel(Modelica, {"4.0.0"});\nk := 7;', "baseline for env_msl")

# --- scale: iterations with a fixed-size variable ------------------------------
for n in (150, 300, 600, 1200):
    add(f"scale_scalar_n{n}", "scale", "iterations (scalar k)", n, n, 1,
        f"k := 7;\nfor i in 1:{n} loop x := k; end for;", "x := k")
    add(f"scale_r2x502_n{n}", "scale", "iterations (r 2x502)", n, n, 1,
        f"r := fill(0.5, 2, 502);\nfor i in 1:{n} loop x := r[1, 1]; end for;", "x := r[1, 1], r = 2 x 502")

# --- real: representative scripts from the suite --------------------------------
for f in sorted(real.glob("*.mos")):
    src = re.sub(r'readSimulationResult\("[^"]*/([^"/]+\.mat)"', lambda m: f'readSimulationResult("{real / m.group(1)}"',
                 f.read_text())
    signals = src.count("readSimulationResult(")
    stem = f.stem.replace("-signals", "")
    (out / f"real_{stem}.mos").write_text(src)
    rows.append([f"real_{stem}", "real", "signals", str(signals), str(502 * signals), "4", f"{f.name} unchanged"])
    reads = "\n".join(l for l in src.splitlines() if l.startswith("r := readSimulationResult("))
    (out / f"real_{stem}_noloop.mos").write_text("echo(false);\n" + reads + "\n" + END)
    rows.append([f"real_{stem}_noloop", "real", "signals (no loop)", str(signals), "0", "0",
                 f"{f.name}, only the readSimulationResult calls"])

with open(out / "variants.tsv", "w") as fh:
    fh.write("variant\tgroup\tfactor\tvalue\titerations\treads_per_iteration\tdescription\n")
    for r in rows:
        fh.write("\t".join(r) + "\n")
print(len(rows), "variants")
