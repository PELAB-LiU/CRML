#!/usr/bin/env python3
"""Repeated timing of verify.mos, unchanged harness vs suggested fix, in isolation.

Inputs: the 24 cases that reach verify.mos with omc 1.28, from the 1.28.0 suite runs in
data/suite-fix: verify.mos and CRMLVerification.mo of the unchanged harness (baseline-1.28.0)
and of the fix (1.28.0). Comparison.java writes absolute paths into verify.mos; they are
rewritten so that both variants and all omc versions read one set of result files (.mat), the
one of the fix run. Each (version, variant, case) runs ROUNDS times, all runs in random
order. Writes data/suite-fix/repeat/runs.tsv (one row per omc process) and summary.csv.

  python3 scripts/fix/bench-verify.py [rounds]     run and summarize
  python3 scripts/fix/bench-verify.py --summary    summarize runs.tsv again
"""
import hashlib
import random
import re
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent.parent
DATA = HERE / "data" / "suite-fix"
OUT = DATA / "repeat"
WORK = Path("/tmp/claude-0/s/425408277887/scratchpad/fix-bench")
VERSIONS = ["omc-1.27.2", "omc-1.28.0", "omc-1.28.0-rust"]
VARIANTS = {"baseline": "baseline-1.28.0", "fix": "1.28.0"}
FIG = HERE / "figures"
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 3


def extract(variant, run):
    dest = WORK / variant
    if dest.exists():
        return sorted(p.parent for p in dest.rglob("verify.mos"))
    with tarfile.open(DATA / run / "workdirs.tar.gz") as t:
        cases = {m.name.rsplit("/", 1)[0] for m in t.getmembers() if m.name.endswith("/verify.mos")}
        keep = [m for m in t.getmembers() if m.isfile() and m.name.rsplit("/", 1)[0] in cases
                and re.search(r"/(verify\.mos|CRMLVerification\.mo|[^/]+_(ref|res)\.mat)$", m.name)]
        t.extractall(dest, members=keep, filter="data")
    for mos in dest.rglob("verify.mos"):
        case = mos.parent.relative_to(dest)
        text = re.sub(r'"/[^"]*/testSuiteGenerated/(verification/[^"]*?)/([^/"]+\.mat)"',
                      lambda m: f'"{WORK / "fix" / m.group(1) / m.group(2)}"', mos.read_text())
        text = re.sub(r'"/[^"]*/testSuiteGenerated/(verification/[^"]*?)/CRMLVerification\.mo"',
                      lambda m: f'"{dest / m.group(1) / "CRMLVerification.mo"}"', text)
        assert "crml-" not in text, mos
        mos.write_text(text)
    return sorted(p.parent for p in dest.rglob("verify.mos"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for variant, run in sorted(VARIANTS.items(), key=lambda kv: kv[0] != "fix"):
        for d in extract(variant, run):
            for v in VERSIONS:
                jobs += [(v, variant, d, r) for r in range(ROUNDS)]
    random.seed(20261216)
    random.shuffle(jobs)
    rows = []
    for n, (v, variant, d, r) in enumerate(jobs, 1):
        t0 = time.perf_counter()
        p = subprocess.run([v, "verify.mos"], cwd=d, capture_output=True, text=True, timeout=600)
        wall = time.perf_counter() - t0
        out = p.stdout + p.stderr
        rows.append({"omc": v, "variant": variant, "case": str(d.relative_to(WORK / variant)),
                     "round": r, "wall_s": round(wall, 4), "exit": p.returncode,
                     "checks": out.count("@@CHECK"), "output_sha": hashlib.sha256(out.encode()).hexdigest()[:16]})
        if n % 50 == 0:
            print(f"{n}/{len(jobs)}", flush=True)
    pd.DataFrame(rows).to_csv(OUT / "runs.tsv", sep="\t", index=False)
    summarize()


def summarize():
    x = pd.read_csv(OUT / "runs.tsv", sep="\t")

    # one value per (omc, variant, case): the median over rounds; then summed over cases
    med = x.groupby(["omc", "variant", "case"]).wall_s.median().unstack("variant")
    rnd = x.groupby(["omc", "variant", "round"]).wall_s.sum().unstack("variant")
    shas = x.groupby(["omc", "case"]).output_sha.nunique()
    s = pd.DataFrame({
        "cases": med.groupby("omc").size(),
        "checks_per_round": x[x["round"] == 0].groupby("omc").checks.sum() // 2,
        "baseline_s_median_sum": med.baseline.groupby("omc").sum().round(2),
        "fix_s_median_sum": med.fix.groupby("omc").sum().round(2),
        "baseline_s_round_min": rnd.baseline.groupby("omc").min().round(2),
        "baseline_s_round_max": rnd.baseline.groupby("omc").max().round(2),
        "fix_s_round_min": rnd.fix.groupby("omc").min().round(2),
        "fix_s_round_max": rnd.fix.groupby("omc").max().round(2),
        "cases_one_output_across_variants_and_rounds": (shas == 1).groupby("omc").sum(),
        "nonzero_exits": x.assign(nz=x.exit != 0).groupby("omc").nz.sum(),
    })
    s["speedup"] = (s.baseline_s_median_sum / s.fix_s_median_sum).round(2)
    s["fix_case_faster_count"] = (med.fix < med.baseline).groupby("omc").sum()
    s.to_csv(OUT / "summary.csv")
    print(s.T.to_string())
    plot(s, rnd)


def plot(s, rnd):
    series, text, text2, grid = ["#257de0", "#f47230"], "#191919", "#666666", "#e5e5e5"
    plt.rcParams.update({
        "font.size": 10, "axes.edgecolor": text2, "axes.labelcolor": text, "xtick.color": text2,
        "ytick.color": text2, "axes.grid": True, "grid.color": grid, "grid.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
        "legend.frameon": False, "svg.fonttype": "none",
    })
    fig, ax = plt.subplots(figsize=(8, 3.6))
    y = np.arange(len(VERSIONS))[::-1]
    for i, (variant, lab) in enumerate([("baseline", "elephant e263965"), ("fix", "with the suggested fix")]):
        pos = y + 0.2 - 0.4 * i
        val = s.loc[VERSIONS, f"{variant}_s_median_sum"].to_numpy()
        lo = val - s.loc[VERSIONS, f"{variant}_s_round_min"].to_numpy()
        hi = s.loc[VERSIONS, f"{variant}_s_round_max"].to_numpy() - val
        ax.barh(pos, val, height=0.36, color=series[i], label=lab,
                xerr=[np.maximum(lo, 0), np.maximum(hi, 0)], error_kw={"ecolor": text2, "capsize": 3, "lw": 1})
        for p_, v_, h_ in zip(pos, val, hi):
            ax.text(v_ + max(h_, 0) + 0.2, p_, f"{v_:.1f} s", va="center", fontsize=8.5, color=text)
    ax.set_yticks(y, [v.replace("omc-", "") for v in VERSIONS])
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, s.baseline_s_round_max.max() * 1.2)
    ax.set_xlabel(f"verify.mos of 24 cases, summed (s); bar = sum of per-case medians, whiskers = fastest/slowest of {ROUNDS} rounds")
    ax.legend(loc="lower right", fontsize=8.5)
    ax.set_title("verify.mos time: unchanged harness vs suggested fix (same inputs)", loc="left", color=text)
    fig.savefig(FIG / "fix_f1_verify_time.svg", bbox_inches="tight")
    fig.savefig(FIG / "fix_f1_verify_time.png", dpi=150, bbox_inches="tight")


if __name__ == "__main__":
    summarize() if "--summary" in sys.argv else main()
