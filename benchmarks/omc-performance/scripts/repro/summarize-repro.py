#!/usr/bin/env python3
"""Table and figure for the reproduction package runs (repro/results/<config>/).

Recomputes T1-T3 from the raw runs.tsv with the same formulas as run-repro.sh,
checks them against the runner's summary.txt, and writes
  repro/results/summary.csv        one row per configuration
  repro/results/summary.md         the markdown table used in the reports
  figures/repro_r1_tests.{png,svg}

  python3 scripts/repro/summarize-repro.py
"""
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent.parent
RES, FIG = HERE / "repro" / "results", HERE / "figures"
SERIES = ["#257de0", "#f47230"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "legend.frameon": False, "svg.fonttype": "none",
})
# metric: (measured script, control script, divisor, limit in ms, title)
METRICS = {
    "T1": ("t1_scalar_read", "t1_scalar_control", 500, 0.5, "T1  fixed cost per variable read\n(ms per read of a scalar)"),
    "T2": ("t2_read_large", "t2_read_small", 100, 0.5,
           "T2  size-dependent cost per read\n(extra ms per read, 2 x 10000 vs 2 x 1 array)"),
    "T3": ("t3_crml_pattern", "t3_crml_control", 502, 2.0, "T3  CRML signal loop\n(ms per printed sample, 502 samples)"),
}
FLOOR = 0.01  # ms; values at or below are shown at the floor of the log axis


def label(cmd):
    parts = cmd.split()
    return parts[0].replace("omc-", "") + ("" if len(parts) == 1 else "\n" + " ".join(parts[1:]))


def main():
    configs = [l.strip() for l in (RES / "configs.txt").read_text().splitlines() if l.strip()]
    rows = []
    for cmd in configs:
        d = RES / re.sub(r"[^A-Za-z0-9._=-]+", "_", cmd).rstrip("_")
        runs = pd.read_csv(d / "runs.tsv", sep="\t", dtype={"output_sha256": str})
        med = runs.groupby("test").seconds.median()
        summ = (d / "summary.txt").read_text()
        verdict = dict(re.findall(r"^(T\d)\s+(PASS|FAIL)", summ, re.M))
        row = {"configuration": cmd, "version": (d / "environment.txt").read_text().splitlines()[1][9:],
               "rounds": int(runs["round"].max()), "nonzero_exits": int((runs.exit != 0).sum()),
               "total_s": round(runs.seconds.sum(), 1)}
        for m, (a, b, n, lim, _) in METRICS.items():
            v = (med[a] - med[b]) / n * 1000
            reported = float(re.search(rf"^{m}\s+\w+ .*?: (-?[\d.]+) ms", summ, re.M).group(1))
            assert abs(v - reported) < 0.0015, (cmd, m, v, reported)  # same as the runner
            row[f"{m}_ms"] = round(v, 3)
            row[f"{m}_spread_ms"] = round((runs[runs.test == a].seconds.max() - runs[runs.test == a].seconds.min()) / n * 1000, 3)
        for m in ["T1", "T2", "T3", "T4", "T5", "T6"]:
            row[m] = verdict[m]
        row["t3_distinct_outputs"] = runs[runs.test == "t3_crml_pattern"].output_sha256.nunique()
        rows.append(row)
    s = pd.DataFrame(rows)
    s.to_csv(RES / "summary.csv", index=False)
    print(s.to_string())

    md = ["| configuration | T1 ms/read | T2 extra ms/read | T3 ms/sample | T1 | T2 | T3 | T4 | T5 (guard) | T6 (guard) |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| `{r['configuration']}` | {r['T1_ms']:.3f} | {r['T2_ms']:.3f} | {r['T3_ms']:.3f} | "
                  + " | ".join(r[m] for m in ["T1", "T2", "T3", "T4", "T5", "T6"]) + " |")
    md.append("")
    md.append("Limits: T1 < 0.5 ms, T2 < 0.5 ms, T3 < 2 ms. Times are medians of 3 rounds; "
              "values near zero or below it are timing noise.")
    (RES / "summary.md").write_text("\n".join(md) + "\n")

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.6), sharey=True)
    y = np.arange(len(rows))[::-1]
    for ax, (m, (_, _, _, lim, title)) in zip(axes, METRICS.items()):
        vals = np.array([r[f"{m}_ms"] for r in rows])
        shown = np.maximum(vals, FLOOR)
        ax.barh(y, shown, height=0.6, color=SERIES[0])
        ax.axvline(lim, color=TEXT, linestyle="--", linewidth=1)
        ax.text(lim * 1.08, y[-1] - 0.55, f"limit {lim:g} ms", fontsize=8, color=TEXT2, va="center")
        ax.set_xscale("log")
        ax.set_xlim(FLOOR * 0.8, 400)
        ax.set_ylim(y[-1] - 0.9, y[0] + 0.5)
        for yy, v, r in zip(y, vals, rows):
            txt = f"{v:.2f}" if v >= 0.1 else ("≈0" if v < FLOOR else f"{v:.3f}")
            ax.text(max(v, FLOOR) * 1.15, yy, f"{txt}  {r[m]}", va="center", fontsize=8, color=TEXT,
                    bbox=dict(facecolor="white", edgecolor="none", pad=1))
        ax.set_title(title, loc="left", fontsize=9.5, color=TEXT)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("ms (log scale, median of 3 rounds)")
    axes[0].set_yticks(y, [label(r["configuration"]) for r in rows], fontsize=8.5)
    fig.suptitle("Reproduction package: each 1.28 default build fails T1-T3; 1.27.2 and -d=-nfScripting pass",
                 x=0.01, ha="left", color=TEXT)
    fig.text(0.01, 0.01, "Values below 0.01 ms, including negative ones (timing noise), are drawn at 0.01 ms and labelled ≈0. T4-T6 are pass/fail checks without a time; see the table.",
             fontsize=8, color=TEXT2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    for ext in ("png", "svg"):
        fig.savefig(FIG / f"repro_r1_tests.{ext}", dpi=150 if ext == "png" else None)


if __name__ == "__main__":
    main()
