#!/usr/bin/env python3
"""Script variants for the new CRML harness (verify.mos + CRMLVerification.mo).

Question: does passing a whole signal matrix to a Modelica function from a
script still hit the slow 1.28 read path, and how does the cost of one
comparison call grow with the signal length N?

Writes data/v2/variants/*.mos and data/v2/variants.txt. Each script ends with
"@@END" + getErrorString(), as run-configs.sh expects.

  python3 scripts/v2/make-v2-variants.py
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent.parent
OUT = HERE / "data" / "v2" / "variants"
LIB = HERE / "data" / "v2" / "CRMLVerification.mo"
OUT.mkdir(parents=True, exist_ok=True)
SIZES = [100, 1000, 10000]

HEAD = f'''echo(false);
ok := loadFile("{LIB}");
'''
END = 'print("\\n@@END\\n" + getErrorString() + "\\n");\n'


def signal(name, n):
    # a continuous signal: {time, value}, 2 x n
    return f"{name} := {{linspace(0, 1, {n}), linspace(0, 2, {n})}};\n"


def steps_signal(name, n):
    # a discrete signal: values 0/1 alternating every 10 points
    return f"{name} := {{linspace(0, 1, {n}), {{mod(div(i, 10), 2) for i in 1:{n}}}}};\n"


variants = {}
variants["v2_load_only"] = HEAD + END
for n in SIZES:
    variants[f"v2_create_{n}"] = HEAD + signal("a", n) + signal("e", n) + END
    variants[f"v2_traj_{n}"] = (HEAD + signal("a", n) + signal("e", n)
                                + 'v := CRMLVerification.trajectory(a, e, 1e-9);\nprint(v);\n' + END)
    variants[f"v2_steps_{n}"] = (HEAD + steps_signal("a", n) + steps_signal("e", n)
                                 + 'v := CRMLVerification.steps(a, e, 1e-9);\nprint(v);\n' + END)
# 10 calls on the same N=1000 signals: cost per call
variants["v2_traj_1000_x10"] = (HEAD + signal("a", 1000) + signal("e", 1000)
                                + 'for k in 1:10 loop v := CRMLVerification.trajectory(a, e, 1e-9); end for;\n'
                                + 'print(v);\n' + END)
# the same comparison, called from inside a function: no script variable is read per call
variants["v2_traj_1000_in_function"] = (HEAD + f'''loadString("
function TrajCaller
  input Integer n;
  output String v;
protected
  Real a[2, n] = {{linspace(0, 1, n), linspace(0, 2, n)}};
algorithm
  v := CRMLVerification.trajectory(a, a, 1e-9);
end TrajCaller;");
v := TrajCaller(1000);
print(v);
''' + END)

for name, text in variants.items():
    (OUT / f"{name}.mos").write_text(text)
# Keep the real verify.mos copies (real_*.mos, made from data/v2/cases/) in the list.
real = sorted(f.stem for f in OUT.glob("real_*.mos"))
(HERE / "data" / "v2" / "variants.txt").write_text("\n".join(list(variants) + real) + "\n")
print(len(variants), "variants in", OUT)
