#!/usr/bin/env python3
"""Classifies the gdb stack samples in data/source/trace/stacks_*.txt.

Each sample (all threads) is put in the first category whose frame it contains,
in this order:
  1. library auto-load attempt   NFLookup.loadLibrary (-> CevalScript.loadModel -> package manager)
  2. value -> expression          NFInteractive.lookupVariable (ValuesUtil.valueExp, Expression.unelabExp)
  3. typing the expression        NFTyping.*
  4. evaluating it                NFCeval.*
  5. other                        anything else (start-up, printing, idle)
Frame names differ between the builds (C: omc_NFLookup_loadLibrary, Rust:
openmodelica_nf_frontend::NFLookup::loadLibrary), so both forms are matched.

  python3 scripts/source/stack-summary.py
"""
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent.parent
TRACE, DER, FIG = HERE / "data/source/trace", HERE / "data/source/derived", HERE / "figures"
DER.mkdir(parents=True, exist_ok=True)
CATS = [
    ("library auto-load attempt (NFLookup.loadLibrary)", re.compile(r"NFLookup(_|::)loadLibrary")),
    ("value -> expression (NFInteractive.lookupVariable)", re.compile(r"NFInteractive(_|::)lookupVariable")),
    ("typing the expression (NFTyping)", re.compile(r"NFTyping(_|::)")),
    ("evaluating it (NFCeval)", re.compile(r"NFCeval(_|::)")),
]
OTHER = "other"
COLORS = ["#f47230", "#6a4ce2", "#257de0", "#00b894", "#b4b4b4"]
TEXT, TEXT2 = "#191919", "#666666"


def samples(path):
    cur = None
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("=== sample"):
            if cur is not None:
                yield cur
            cur = []
        elif cur is not None:
            cur.append(line)
    if cur is not None:
        yield cur


def main():
    rows = []
    for f in sorted(TRACE.glob("stacks_*.txt")):
        _, version, script = f.stem.split("_", 2)
        for s in samples(f):
            text = "\n".join(s)
            cat = next((name for name, rx in CATS if rx.search(text)), OTHER)
            rows.append({"version": version, "script": script, "category": cat})
    d = pd.DataFrame(rows)
    t = (d.groupby(["version", "script", "category"]).size().rename("samples").reset_index())
    t["percent"] = (100 * t.samples / t.groupby(["version", "script"]).samples.transform("sum")).round(1)
    t.to_csv(DER / "stack_summary.csv", index=False)
    print(t.to_string())

    order = [c for c, _ in CATS] + [OTHER]
    combos = [("1.28.0", "scalar"), ("1.28.0", "big"), ("1.28.0-rust", "scalar"), ("1.28.0-rust", "big")]
    labels = {"scalar": "x := k  (scalar)", "big": "x := r[1, 1]  (r = 2 x 10000)"}
    fig, ax = plt.subplots(figsize=(9, 3.4))
    y = np.arange(len(combos))[::-1]
    for yi, (v, sc) in zip(y, combos):
        left = 0
        sub = t[(t.version == v) & (t.script == sc)].set_index("category").reindex(order).fillna(0)
        for c, col in zip(order, COLORS):
            w = sub.percent[c]
            ax.barh(yi, w, left=left, color=col, height=0.6, edgecolor="white", linewidth=1)
            if w >= 8:
                ax.text(left + w / 2, yi, f"{w:.0f}%", ha="center", va="center", fontsize=8, color="white")
            left += w
    ax.set_yticks(y, [f"{v}\n{labels[sc]}" for v, sc in combos], fontsize=8.5)
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of stack samples (%); 40 samples per run, 36 for 1.28.0-rust scalar (it finished first)")
    ax.grid(axis="y", visible=False)
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in COLORS], order, loc="upper center",
              bbox_to_anchor=(0.45, -0.25), ncol=2, fontsize=8, frameon=False)
    ax.set_title("Where omc 1.28 is when sampled during a loop of variable reads", loc="left", color=TEXT)
    for ext, kw in (("svg", {}), ("png", {"dpi": 150})):
        fig.savefig(FIG / f"source_s2_stack_samples.{ext}", bbox_inches="tight", **kw)
    plt.close(fig)


if __name__ == "__main__":
    main()
