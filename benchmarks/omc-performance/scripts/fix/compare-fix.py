#!/usr/bin/env python3
"""Suggested verify.mos fix vs unchanged elephant (e263965), run the same day on
the same machine: data/suite-fix/baseline-<version> and data/suite-fix/<version>.

Checks, per omc version:
  - the status of every test, baseline vs fix
  - the verify.mos output (@@CHECK lines and the rest) of every case, baseline vs fix
  - verify.mos wall time, summed and per case
Writes data/derived/fix_*.csv. The figure is made by bench-verify.py, from repeated runs.

  python3 scripts/fix/compare-fix.py
"""
import re
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent.parent.parent
DATA, DER = HERE / "data" / "suite-fix", HERE / "data" / "derived"
VERSIONS = ["1.27.2", "1.28.0", "1.28.0-rust"]


def invocations(d):
    x = pd.read_csv(d / "omc-invocations.tsv", sep="\t")
    x["case"] = x.cwd.str.replace(r".*/testSuiteGenerated/verification/", "", regex=True)
    return x


def junit(d):
    rows = {}
    for f in sorted((d / "junit").glob("*.xml")):
        for tc in ET.parse(f).getroot().iter("testcase"):
            s = "passed"
            if tc.find("failure") is not None or tc.find("error") is not None:
                s = "failed"
            elif tc.find("skipped") is not None:
                s = "skipped"
            rows[(tc.get("classname").split(".")[-1], tc.get("name"))] = s
    return rows


def verify_logs(d):
    out = {}
    with tarfile.open(d / "workdirs.tar.gz") as t:
        for m in t.getmembers():
            if m.name.endswith("/verify.log"):
                case = m.name.replace("verification/", "", 1).rsplit("/verify.log", 1)[0]
                # the two runs use different checkouts (crml-base / crml-fix); error
                # messages quote absolute paths, so normalize the checkout part
                out[case] = re.sub(r"/[^ :]*/(crml-base|crml-fix)/", "<repo>/", t.extractfile(m).read().decode())
    return out


def main():
    summary, cases, tests = [], [], []
    for v in VERSIONS:
        base, fix = DATA / f"baseline-{v}", DATA / v
        ib, ix = invocations(base), invocations(fix)
        jb, jx = junit(base), junit(fix)
        for k in sorted(set(jb) | set(jx)):
            if jb.get(k) != jx.get(k):
                tests.append({"version": v, "suite": k[0], "test": k[1], "baseline": jb.get(k), "fix": jx.get(k)})
        lb, lx = verify_logs(base), verify_logs(fix)
        same_out = sum(lb[c] == lx.get(c) for c in lb)
        same_checks = sum([l for l in lb[c].splitlines() if l.startswith("@@CHECK")]
                          == [l for l in lx.get(c, "").splitlines() if l.startswith("@@CHECK")] for c in lb)
        vb = ib[ib.args == "verify.mos"].groupby("case").wall_s.sum()
        vx = ix[ix.args == "verify.mos"].groupby("case").wall_s.sum()
        m = pd.concat({"baseline_s": vb, "fix_s": vx}, axis=1).dropna()
        m["version"] = v
        cases.append(m.reset_index())
        summary.append({
            "version": v, "verify_cases": len(m), "verify_baseline_s": round(m.baseline_s.sum(), 2),
            "verify_fix_s": round(m.fix_s.sum(), 2), "verify_speedup": round(m.baseline_s.sum() / m.fix_s.sum(), 2),
            "median_case_ratio_fix_to_baseline": round((m.fix_s / m.baseline_s).median(), 2),
            "omc_total_baseline_s": round(ib.wall_s.sum(), 1), "omc_total_fix_s": round(ix.wall_s.sum(), 1),
            "tests_changed": sum(t["version"] == v for t in tests),
            "verify_logs": len(lb), "identical_verify_output_paths_normalized": same_out, "identical_check_lines": same_checks,
            "failed_baseline": sum(s == "failed" for s in jb.values()),
            "failed_fix": sum(s == "failed" for s in jx.values()),
        })
    s = pd.DataFrame(summary)
    s.to_csv(DER / "fix_summary.csv", index=False)
    c = pd.concat(cases, ignore_index=True)
    c.round(3).to_csv(DER / "fix_verify_per_case.csv", index=False)
    pd.DataFrame(tests).to_csv(DER / "fix_test_changes.csv", index=False)
    print(s.T.to_string())
    print(pd.DataFrame(tests).to_string())


if __name__ == "__main__":
    main()
