#!/usr/bin/env python3
"""Tables (data/deep/derived/*.csv) and figures (figures/deep_*.svg/png) for the
deep dive into the slow signal-reading script. Reads data/deep/deep.tsv and
data/deep/variants/variants.tsv.

  python3 scripts/deep/analyze-deep.py

Per-iteration cost = (median wall time of the variant - median wall time of its
baseline) / iterations. The baseline is the matching "*_only" variant when one
exists (same set-up, no loop), otherwise "startup".
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent.parent
DATA, FIG = HERE / "data" / "deep", HERE / "figures"
DER = DATA / "derived"
DER.mkdir(parents=True, exist_ok=True)
VERSIONS = ["1.27.2", "1.28.0", "1.28.0-rust"]
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
VCOLOR = dict(zip(VERSIONS, SERIES))
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "legend.frameon": False, "svg.fonttype": "none",
})
BASELINE = {"ctx_function": "ctx_function_defined_only", "env_1000_vars": "env_1000_vars_only",
            "env_msl": "env_msl_only"}


def save(fig, name):
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight")
    fig.savefig(FIG / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def hbars(ax, table, rows, labels, value, fmt=lambda v: f"{v:.2f}" if abs(v) < 10 else f"{v:.0f}"):
    """Grouped horizontal bars, one group per row, one bar per version."""
    y = np.arange(len(rows))[::-1]
    h = 0.8 / len(VERSIONS)
    xmax = table[table.variant.isin(rows)][value].max()
    for i, v in enumerate(VERSIONS):
        sub = table[table.version == v].set_index("variant").reindex(rows)
        pos = y + 0.4 - h * (i + 0.5)
        vals = sub[value]
        ax.barh(pos, vals.clip(lower=0), height=h - 0.04, color=VCOLOR[v], label=v)
        for p, val in zip(pos, vals):
            if pd.notna(val):
                ax.text(max(val, 0) + xmax * 0.01, p, fmt(val), va="center", fontsize=7.5, color=TEXT)
    ax.set_yticks(y, labels, fontsize=8.5)
    ax.grid(axis="y", visible=False)


def main():
    d = pd.read_csv(DATA / "deep.tsv", sep="\t")
    meta = pd.read_csv(DATA / "variants" / "variants.tsv", sep="\t", keep_default_na=False)
    d.to_csv(DER / "deep_all.csv", index=False)

    s = (d.groupby(["variant", "version"])
         .agg(n=("wall_s", "size"), median_s=("wall_s", "median"), min_s=("wall_s", "min"),
              max_s=("wall_s", "max"), mean_s=("wall_s", "mean"), std_s=("wall_s", "std"),
              user_median_s=("user_s", "median"), maxrss_mb=("maxrss_kb", lambda x: x.median() / 1024),
              all_ok=("ok", "min"), distinct_outputs=("out_sha256", "nunique"))
         .reset_index().merge(meta, on="variant"))
    s["cv_percent"] = 100 * s.std_s / s.mean_s
    med = s.set_index(["variant", "version"]).median_s
    s["baseline"] = s.variant.map(lambda v: BASELINE.get(v, "startup"))
    s["baseline_s"] = [med[(b, v)] for b, v in zip(s.baseline, s.version)]
    s["net_s"] = s.median_s - s.baseline_s
    it = pd.to_numeric(s.iterations)
    s["ms_per_iteration"] = np.where(it > 0, 1000 * s.net_s / it.where(it > 0), np.nan)
    rp = pd.to_numeric(s.reads_per_iteration)
    s["ms_per_read"] = np.where((it > 0) & (rp > 0), s.ms_per_iteration / rp.where(rp > 0), np.nan)
    s = s.round(4)
    s.to_csv(DER / "deep_summary.csv", index=False)

    # Outputs identical across versions and rounds?
    ident = d.groupby("variant").agg(runs=("out_sha256", "size"), distinct_outputs=("out_sha256", "nunique"),
                                     all_ok=("ok", "min")).reset_index()
    ident.to_csv(DER / "deep_output_identity.csv", index=False)

    # Model: cost of one read vs elements of the array read (size group), per version.
    fits = []
    size = s[s.variant.str.match(r"size_read_r_2x\d+$")].copy()
    size["elements"] = pd.to_numeric(size.value)
    for v in VERSIONS:
        q = size[size.version == v]
        b, a = np.polyfit(q.elements, q.ms_per_iteration, 1)
        pred = a + b * q.elements
        r2 = 1 - ((q.ms_per_iteration - pred) ** 2).sum() / ((q.ms_per_iteration - q.ms_per_iteration.mean()) ** 2).sum()
        fits.append({"version": v, "ms_per_read_fixed": round(a, 3), "us_per_element": round(1000 * b, 4),
                     "r_squared": round(r2, 4), "points": len(q)})
    fits = pd.DataFrame(fits)
    fits.to_csv(DER / "deep_read_cost_vs_size_fit.csv", index=False)

    # Prediction check: real loop body = 2 reads of r (2 x 502) + 2 reads of i (scalar).
    pred = []
    for v in VERSIONS:
        f = fits[fits.version == v].iloc[0]
        r_read = f.ms_per_read_fixed + f.us_per_element / 1000 * 1004
        i_read = s[(s.variant == "body_print_String_loopvar") & (s.version == v)].ms_per_iteration.iloc[0]
        predicted = 2 * r_read + 2 * i_read
        for o in ("origin_result_file", "origin_fill", "origin_linspace"):
            meas = s[(s.variant == o) & (s.version == v)].ms_per_iteration.iloc[0]
            pred.append({"version": v, "variant": o, "measured_ms_per_iteration": round(meas, 2),
                         "predicted_ms_per_iteration": round(predicted, 2),
                         "predicted_over_measured": round(predicted / meas, 2) if meas > 0 else np.nan})
    pd.DataFrame(pred).to_csv(DER / "deep_prediction_check.csv", index=False)

    print(s[["variant", "version", "n", "median_s", "cv_percent", "ms_per_iteration", "ms_per_read", "all_ok",
             "distinct_outputs", "maxrss_mb"]].to_string())
    print(fits.to_string())
    print(pd.DataFrame(pred).to_string())

    # --- Figure D1: what in the loop body costs time -----------------------------
    rows = ["body_assign_const", "body_print_String_const", "body_print_String_sd15_const",
            "body_print_concat_const", "body_assign_loopvar", "body_print_String_loopvar",
            "body_print_String_global", "body_print_String_loopvar_x2", "body_assign_sum_loopvar_x4",
            "body_print_String_loopvar_x4"]
    labels = [f"{meta.set_index('variant').value[r]}   [{meta.set_index('variant').reads_per_iteration[r]} read]"
              for r in rows]
    fig, ax = plt.subplots(figsize=(8.4, 5.2))
    hbars(ax, s, rows, labels, "ms_per_iteration")
    ax.set_xlabel("ms per loop iteration (300 iterations; median of 3, minus omc startup)")
    ax.set_title("Loop body: only reads of variables cost time in 1.28", loc="left", color=TEXT)
    ax.legend(loc="upper right")
    save(fig, "deep_d1_loop_body")

    # --- Figure D2: cost of a read vs size of the variable read -----------------------
    fig, ax = plt.subplots(figsize=(6.8, 4.4))
    for v in VERSIONS:
        q = size[size.version == v].sort_values("elements")
        ax.plot(q.elements, q.ms_per_iteration.clip(lower=0.001), color=VCOLOR[v], linewidth=2, marker="o",
                markersize=7, markeredgecolor="white", markeredgewidth=1.5, label=f"{v}: x := r[1, 1]")
        u = s[(s.variant == "size_unread_r_2x10000") & (s.version == v)]
        ax.scatter([20000], u.ms_per_iteration.clip(lower=0.001), marker="s", s=60, facecolor="white",
                   edgecolor=VCOLOR[v], linewidth=1.8, zorder=3)
    ax.scatter([], [], marker="s", s=60, facecolor="white", edgecolor=TEXT2, linewidth=1.8,
               label="x := k, r = 2 x 10000 exists, not read")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("elements in r (r = fill(0.5, 2, N))")
    ax.set_ylabel("ms per iteration (one read of r)")
    ax.set_title("Cost of reading r[1, 1] grows with the size of r", loc="left", color=TEXT)
    ax.text(0.97, 0.40, "1.27.2 values are at the 10 ms\ntimer resolution (300 iterations)", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=7.5, color=TEXT2)
    ax.legend(loc="upper left", fontsize=8)
    save(fig, "deep_d2_read_cost_vs_size")

    # --- Figure D3: context -------------------------------------------------------
    rows = ["ctx_for", "ctx_while", "ctx_unrolled", "ctx_unrolled_const", "ctx_function", "ctx_echo_true"]
    labels = ["for loop: x := k", "while loop: x := k\n(+ 2 reads of n)", "300 top-level statements x := k\n(no loop)",
              "300 top-level statements x := 7\n(no read)", "for loop inside a Modelica\nfunction, called once",
              "for loop, echo(true)"]
    fig, ax = plt.subplots(figsize=(8.0, 4.4))
    hbars(ax, s, rows, labels, "ms_per_iteration")
    ax.set_xlabel("ms per iteration / statement (median of 3, minus baseline)")
    ax.set_title("Context: a read costs the same in or out of a loop, not in a function", loc="left",
                 color=TEXT)
    ax.legend(loc="lower right")
    save(fig, "deep_d3_context")

    # --- Figure D4: factors that do not change the cost ------------------------------
    rows = ["env_baseline", "env_1000_vars", "env_msl", "type_Real_2x5000", "type_Integer_2x5000",
            "type_Boolean_2x5000", "type_String_2x5000", "origin_result_file", "origin_fill", "origin_linspace"]
    labels = ["x := k (plain session)", "x := k, 1000 extra variables", "x := k, MSL 4.0.0 loaded",
              "x := a[1, 1], Real 2 x 5000", "x := a[1, 1], Integer 2 x 5000", "x := a[1, 1], Boolean 2 x 5000",
              "x := a[1, 1], String 2 x 5000", "real body, r from result file", "real body, r from fill()",
              "real body, r from linspace()"]
    fig, ax = plt.subplots(figsize=(8.0, 5.4))
    hbars(ax, s, rows, labels, "ms_per_iteration")
    ax.set_xlabel("ms per iteration (median of 3, minus baseline)")
    ax.set_title("Session state, element type and data origin", loc="left", color=TEXT)
    ax.legend(loc="lower right")
    save(fig, "deep_d4_other_factors")

    # --- Figure D5: scaling with iterations at fixed variable size -----------------
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9), sharey=False)
    for ax, prefix, title in ((axes[0], "scale_scalar_n", "x := k (scalar)"),
                              (axes[1], "scale_r2x502_n", "x := r[1, 1], r = 2 x 502")):
        for v in VERSIONS:
            q = s[(s.version == v) & s.variant.str.startswith(prefix)].copy()
            q["n"] = pd.to_numeric(q.iterations)
            q = q.sort_values("n")
            ax.plot(q.n, q.net_s, color=VCOLOR[v], linewidth=2, marker="o", markersize=7,
                    markeredgecolor="white", markeredgewidth=1.5, label=v)
        ax.set_xlabel("iterations n")
        ax.set_ylabel("wall time minus startup (s)")
        ax.set_title(title, loc="left", color=TEXT)
        ax.legend(loc="upper left")
    save(fig, "deep_d5_scaling")

    # --- Figure D6: real scripts ---------------------------------------------------
    real = s[s.group == "real"].copy()
    names = sorted(real[~real.variant.str.endswith("_noloop")].variant.unique(),
                   key=lambda x: int(meta.set_index("variant").value[x]))
    rows, labels = [], []
    for n in names:
        sig = meta.set_index("variant").value[n]
        rows += [n, n + "_noloop"]
        labels += [f"{n[5:]}\n({sig} signals)", "  same, reads only (no loop)"]
    fig, ax = plt.subplots(figsize=(8.0, 4.6))
    hbars(ax, real, rows, labels, "median_s")
    ax.set_xlabel("wall time, s (median of 3)")
    ax.set_title("Real scripts from the suite: the loops take the time", loc="left", color=TEXT)
    ax.legend(loc="upper right")
    save(fig, "deep_d6_real_scripts")


if __name__ == "__main__":
    main()
