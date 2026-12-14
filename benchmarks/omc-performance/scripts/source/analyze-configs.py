#!/usr/bin/env python3
"""Tables and figure for the configuration experiment (data/source/configs-runs.tsv):
the same scripts run with omc flags that switch off one suspected code path at a time.

  python3 scripts/source/analyze-configs.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent.parent
DATA, FIG = HERE / "data" / "source", HERE / "figures"
DER = DATA / "derived"
DER.mkdir(parents=True, exist_ok=True)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "legend.frameon": False, "svg.fonttype": "none",
})
CONFIGS = ["default", "no-autoload", "old-scripting", "old-scripting+no-autoload", "empty-library-dir"]
CLABEL = {"default": "default", "no-autoload": "--loadMissingLibraries=false",
          "old-scripting": "-d=-nfScripting", "old-scripting+no-autoload": "both flags",
          "empty-library-dir": "default, empty ~/.openmodelica"}
CCOLOR = dict(zip(CONFIGS, SERIES))
VARIANTS = ["env_baseline", "size_read_r_2x1000", "size_read_r_2x10000", "origin_fill", "real_TemplateOr-reference"]
VLABEL = {"env_baseline": "x := k\n(300 reads of a scalar)", "size_read_r_2x1000": "x := r[1, 1], r 2 x 1000\n(300 reads)",
          "size_read_r_2x10000": "x := r[1, 1], r 2 x 10000\n(300 reads)",
          "origin_fill": "real loop body, 2 x 502\n(502 iterations, 4 reads each)",
          "real_TemplateOr-reference": "real script from the suite\n(TemplateOr reference, 1 signal)"}


def main():
    d = pd.read_csv(DATA / "configs-runs.tsv", sep="\t", keep_default_na=False)
    d["setting"] = d.config.str.split(" ", n=1).str[1]
    s = (d.groupby(["version", "setting", "variant"])
         .agg(n=("wall_s", "size"), median_s=("wall_s", "median"), min_s=("wall_s", "min"), max_s=("wall_s", "max"),
              user_median_s=("user_s", "median"), all_ok=("ok", "min"), outputs=("out_sha256", "nunique"))
         .reset_index())
    s.round(3).to_csv(DER / "configs_summary.csv", index=False)
    # Is the output of each script the same under every configuration and version?
    ident = d.groupby("variant").agg(runs=("out_sha256", "size"), distinct_outputs=("out_sha256", "nunique"),
                                     all_ok=("ok", "min")).reset_index()
    ident.to_csv(DER / "configs_output_identity.csv", index=False)
    wide = s.pivot_table(index=["variant"], columns=["version", "setting"], values="median_s")
    print(wide.round(2).T.to_string())
    print(ident.to_string())

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2), sharey=True)
    for ax, v in zip(axes, ["1.28.0", "1.28.0-rust"]):
        y = np.arange(len(VARIANTS))[::-1]
        h = 0.8 / len(CONFIGS)
        sub = s[s.version == v]
        xmax = sub[sub.variant.isin(VARIANTS)].median_s.max()
        for i, c in enumerate(CONFIGS):
            q = sub[sub.setting == c].set_index("variant").reindex(VARIANTS)
            pos = y + 0.4 - h * (i + 0.5)
            ax.barh(pos, q.median_s, height=h - 0.03, color=CCOLOR[c], label=CLABEL[c])
            for p, val in zip(pos, q.median_s):
                ax.text(val + xmax * 0.01, p, f"{val:.2f}" if val < 10 else f"{val:.0f}", va="center", fontsize=7,
                        color=TEXT)
        base = s[(s.version == "1.27.2") & (s.setting == "default")].set_index("variant").reindex(VARIANTS)
        for yy, val in zip(y, base.median_s):
            ax.plot([val, val], [yy - 0.45, yy + 0.45], color=TEXT, linewidth=1.2, linestyle=":")
        ax.set_yticks(y, [VLABEL[x] for x in VARIANTS], fontsize=8.5)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("wall time, s (median of 3)")
        ax.set_title(f"omc {v}", loc="left", color=TEXT)
    axes[1].legend(loc="lower right", fontsize=8)
    axes[0].text(0.99, 0.01, "dotted line: 1.27.2 default", transform=axes[0].transAxes, ha="right",
                 va="bottom", fontsize=8, color=TEXT2)
    fig.suptitle("Switching off the library auto-load or the new scripting path removes the slowdown",
                 x=0.01, ha="left", color=TEXT)
    fig.tight_layout()
    fig.savefig(FIG / "source_s1_configs.svg", bbox_inches="tight")
    fig.savefig(FIG / "source_s1_configs.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
