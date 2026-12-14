#!/usr/bin/env python3
"""Fact checks on the suite runs, written to data/derived/factcheck_*.csv.

  python3 scripts/factcheck.py

1. Same inputs: every generated Modelica model (*.mo) and every omc script
   (*.mos) that exists in the 1.27.2 run and in a newer run is compared byte
   for byte. Paths are the same in all runs, so no normalisation is needed.
2. Same work in the signal-reading scripts: for each result/reference-signals
   script run by both versions, the number of samples printed (= loop
   iterations) and how many printed lines are textually identical.
3. Which stages each version reached, per test case, so that the different
   invocation counts are explained by the data and not assumed.
"""
import hashlib
import re
import tarfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent.parent
DATA, DER = HERE / "data", HERE / "data" / "derived"
DER.mkdir(exist_ok=True)
BASE = "1.27.2"
SAMPLE = re.compile(r"^-?[0-9.eE+-]+ -?[0-9.eE+-]+$")


def read_tar(v):
    out = {}
    with tarfile.open(DATA / "suite" / v / "workdirs.tar.gz") as tar:
        for m in tar.getmembers():
            if m.isfile():
                out[m.name] = tar.extractfile(m).read()
    return out


def main():
    versions = [p.name for p in sorted((DATA / "suite").iterdir())
                if (p / "workdirs.tar.gz").exists() and "gradle wall" in (p / "run.txt").read_text()]
    files = {v: read_tar(v) for v in versions}
    base = files[BASE]

    rows, sig_rows = [], []
    for v in versions:
        if v == BASE:
            continue
        new = files[v]
        for kind in (".mo", ".mos"):
            common = [n for n in base if n.endswith(kind) and n in new]
            same = sum(hashlib.sha256(base[n]).digest() == hashlib.sha256(new[n]).digest() for n in common)
            rows.append({"version": v, "file_kind": kind, "in_1.27.2": sum(n.endswith(kind) for n in base),
                         f"in_{v}": sum(n.endswith(kind) for n in new), "in_both": len(common),
                         "byte_identical": same, "different": len(common) - same,
                         "different_files": ";".join(n for n in common if base[n] != new[n])})
        for n in base:
            if not re.search(r"(result|reference)-signals\.log$", n) or n not in new:
                continue
            a = [l for l in base[n].decode("utf-8", "replace").splitlines() if SAMPLE.match(l)]
            b = [l for l in new[n].decode("utf-8", "replace").splitlines() if SAMPLE.match(l)]
            sig_rows.append({"version": v, "log": n, "samples_1.27.2": len(a), f"samples_new": len(b),
                             "same_count": len(a) == len(b),
                             "identical_lines": sum(x == y for x, y in zip(a, b)),
                             "mos_identical": base.get(n[:-4] + ".mos") == new.get(n[:-4] + ".mos")})
    pd.DataFrame(rows).to_csv(DER / "factcheck_same_inputs.csv", index=False)
    sig = pd.DataFrame(sig_rows)
    sig.to_csv(DER / "factcheck_signal_outputs.csv", index=False)
    print(pd.DataFrame(rows).drop(columns="different_files").to_string())
    if len(sig):
        print(sig.groupby("version").agg(scripts=("log", "size"), same_count=("same_count", "sum"),
                                         mos_identical=("mos_identical", "sum"),
                                         samples_base=("samples_1.27.2", "sum"), samples_new=("samples_new", "sum"),
                                         identical_lines=("identical_lines", "sum")).to_string())

    # Stages reached per case and version (from the invocation logs).
    reach = []
    for v in versions:
        d = pd.read_csv(DATA / "suite" / v / "omc-invocations.tsv", sep="\t")
        d["case"] = d.cwd.str.replace(r".*/testSuiteGenerated/verification/", "", regex=True)
        for case, g in d.groupby("case"):
            reach.append({"version": v, "case": case, "stages": " ".join(sorted(set(g.args))),
                          "invocations": len(g)})
    r = pd.DataFrame(reach).pivot(index="case", columns="version", values="stages").fillna("(none)")
    r.to_csv(DER / "factcheck_stages_reached.csv")
    for v in versions:
        if v != BASE:
            diff = r[r[BASE] != r[v]]
            print(f"cases whose reached stages differ, {BASE} vs {v}: {len(diff)} of {len(r)}")


if __name__ == "__main__":
    main()
