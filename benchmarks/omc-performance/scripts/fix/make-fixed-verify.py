#!/usr/bin/env python3
"""Prototype of the suggested verify.mos layout: rewrites a verify.mos written by
Comparison.java (elephant e263965) so that the per-check statements read no script
variable. File names and tolerance become literals, and each verdict is printed
directly instead of being stored in `verdict`.

  python3 make-fixed-verify.py <verify.mos> <out.mos>
"""
import re
import sys

src = open(sys.argv[1]).read()
res = re.search(r'^resultFile := (".*");$', src, re.M).group(1)
ref = re.search(r'^referenceFile := (".*");$', src, re.M).group(1)
tol = re.search(r'^tolerance := (.*);$', src, re.M).group(1)
head, body = src.split("\n\n// ", 1)
out = [head]
for block in ("// " + body).split("\n\n"):
    if not block.startswith("// "):
        out.append(block)
        continue
    m = re.search(r'contains\(referenceNames, (".*?")\).*?contains\(resultNames, (".*?")\).*?'
                  r'verdict := (CRMLVerification\.\w+\(.*\));\nend if;\nprint\("@@CHECK (\d+) "', block, re.S)
    exp_name, act_name, call, n = m.groups()
    act = re.search(r'actual := (readSimulationResult\(resultFile, \{time, .*?\}\));', block).group(1)
    exp = re.search(r'expected := (readSimulationResult\(referenceFile, \{time, .*?\}\));', block).group(1)
    act = act.replace("resultFile", res)
    exp = exp.replace("referenceFile", ref)
    call = re.sub(r'\bactual\b', act, call, count=1)
    call = re.sub(r'\bexpected\b', exp, call, count=1)
    call = re.sub(r'\btolerance\)$', tol + ")", call)
    rest = block.split('+ verdict + "\\n");', 1)[1]  # whatever follows the check (the @@END line, last block)
    out.append(
        block.split("\n", 1)[0] + "\n"
        f'if not CRMLVerification.contains(readSimulationResultVars({ref}), {exp_name}) then\n'
        f'  print("@@CHECK {n} NOT_IN_REFERENCE\\n");\n'
        f'elseif not CRMLVerification.contains(readSimulationResultVars({res}), {act_name}) then\n'
        f'  print("@@CHECK {n} MISSING\\n");\n'
        f'else\n'
        f'  print("@@CHECK {n} " + {call} + "\\n");\n'
        f'end if;' + rest)
open(sys.argv[2], "w").write("\n\n".join(out) + ("" if src.endswith("\n") else ""))
