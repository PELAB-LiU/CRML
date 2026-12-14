#!/usr/bin/env python3
"""Turns the raw benchmark data into summary tables (data/derived/*.csv) and
figures (figures/*.svg, *.png). Reads only files under data/.

  python3 scripts/analyze.py
"""
import re
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
DATA, FIG, DER = HERE / "data", HERE / "figures", HERE / "data" / "derived"
FIG.mkdir(exist_ok=True)
DER.mkdir(exist_ok=True)
VERSIONS = ["1.27.2", "1.28.0", "1.28.0-rust"]

# Reference palette of the dataviz method (categorical slots in fixed order).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
VCOLOR = dict(zip(VERSIONS, SERIES))
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "legend.frameon": False, "svg.fonttype": "none",
})

STAGES = ["check.mos", "simulate.mos", "reference.mos", "result-names.mos", "reference-names.mos",
          "result-signals.mos", "reference-signals.mos"]
STAGE_LABEL = {
    "check.mos": "check (checkModel)", "simulate.mos": "simulate (translate, compile, run)",
    "reference.mos": "reference interval", "result-names.mos": "result names",
    "reference-names.mos": "reference names", "result-signals.mos": "result signals",
    "reference-signals.mos": "reference signals",
}
SIGNALS = {"result-signals.mos", "reference-signals.mos"}


def save(fig, name):
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight")
    fig.savefig(FIG / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def suite_versions():
    return [v for v in VERSIONS if (DATA / "suite" / v / "omc-invocations.tsv").exists()
            and "gradle wall" in (DATA / "suite" / v / "run.txt").read_text()]


def load_invocations(v):
    d = pd.read_csv(DATA / "suite" / v / "omc-invocations.tsv", sep="\t")
    d["case"] = d.cwd.str.replace(r".*/testSuiteGenerated/verification/", "", regex=True)
    d["stage"] = d.args
    d["occurrence"] = d.groupby(["case", "stage"]).cumcount()
    d["version"] = v
    return d


def gradle_wall(v):
    m = re.search(r"gradle wall s: ([0-9.]+)", (DATA / "suite" / v / "run.txt").read_text())
    return float(m.group(1))


def junit(v):
    rows = []
    for f in sorted((DATA / "suite" / v / "junit").glob("*.xml")):
        for tc in ET.parse(f).getroot().iter("testcase"):
            status = "passed"
            if tc.find("failure") is not None or tc.find("error") is not None:
                status = "failed"
            elif tc.find("skipped") is not None:
                status = "skipped"
            rows.append({"version": v, "suite": tc.get("classname").split(".")[-1], "test": tc.get("name"),
                         "time_s": float(tc.get("time")), "status": status})
    return pd.DataFrame(rows)


def iterations_per_case(v):
    """Samples printed by each signal-reading script = loop iterations it ran (from its log)."""
    rows = []
    with tarfile.open(DATA / "suite" / v / "workdirs.tar.gz") as tar:
        for m in tar.getmembers():
            name = Path(m.name)
            if name.name in ("result-signals.log", "reference-signals.log", "result-signals.mos",
                             "reference-signals.mos"):
                text = tar.extractfile(m).read().decode("utf-8", "replace")
                case = str(name.parent).replace("verification/", "", 1)
                stage = name.name.replace(".log", ".mos")
                key = "log" if name.suffix == ".log" else "mos"
                rows.append({"case": case, "stage": stage, key: text})
    df = pd.DataFrame(rows).groupby(["case", "stage"]).first().reset_index()
    df["signals"] = df.mos.fillna("").str.count(r"readSimulationResult\(")
    df["samples_printed"] = df.log.fillna("").apply(
        lambda t: sum(1 for l in t.splitlines() if re.match(r"^-?[0-9.eE+-]+ -?[0-9.eE+-]+$", l)))
    return df[["case", "stage", "signals", "samples_printed"]]


def main():
    vs = suite_versions()
    inv = pd.concat([load_invocations(v) for v in vs], ignore_index=True)
    inv.to_csv(DER / "suite_invocations_all.csv", index=False)
    tests = pd.concat([junit(v) for v in vs], ignore_index=True)
    tests.to_csv(DER / "suite_junit_cases.csv", index=False)

    # --- Suite summary -------------------------------------------------------
    rows = []
    for v in vs:
        d = inv[inv.version == v]
        t = tests[tests.version == v]
        row = {"version": v, "gradle_wall_s": round(gradle_wall(v), 1),
               "omc_invocations": len(d), "omc_wall_sum_s": round(d.wall_s.sum(), 1),
               "omc_killed_by_timeout": int((d.status == "killed").sum()),
               "outside_omc_s": round(gradle_wall(v) - d.wall_s.sum(), 1),
               "tests": len(t), "passed": int((t.status == "passed").sum()),
               "failed": int((t.status == "failed").sum()), "skipped": int((t.status == "skipped").sum())}
        for s in STAGES:
            row[f"wall_s_{s}"] = round(d[d.stage == s].wall_s.sum(), 1)
            row[f"user_s_{s}"] = round(d[d.stage == s].user_s.sum(), 1)
        rows.append(row)
    summary = pd.DataFrame(rows)
    summary.to_csv(DER / "suite_summary.csv", index=False)
    print(summary.T.to_string())

    # Stage table (long), with share of the total and ratio to 1.27.2.
    st = (inv.groupby(["version", "stage"]).agg(invocations=("wall_s", "size"), wall_s=("wall_s", "sum"),
                                                 user_s=("user_s", "sum"), median_wall_s=("wall_s", "median"))
          .reset_index())
    base = st[st.version == "1.27.2"].set_index("stage").wall_s
    st["ratio_to_1.27.2"] = (st.wall_s / st.stage.map(base)).round(1)
    st.round(2).to_csv(DER / "suite_stage_totals.csv", index=False)

    # --- Figure 1: where the suite's time goes, per version --------------------
    fig, ax = plt.subplots(figsize=(9, 2.9))
    order = ["simulate.mos", "check.mos", "reference.mos", "result-names.mos", "reference-names.mos",
             "result-signals.mos", "reference-signals.mos"]
    colors = {s: SERIES[i] for i, s in enumerate(order)}
    outside_color = "#b4b4b4"
    y = np.arange(len(vs))[::-1]
    for yi, v in zip(y, vs):
        left = 0
        d = inv[inv.version == v]
        for s in order:
            w = d[d.stage == s].wall_s.sum() / 60
            ax.barh(yi, w, left=left, color=colors[s], height=0.6, edgecolor="white", linewidth=1)
            left += w
        w = (gradle_wall(v) - d.wall_s.sum()) / 60
        ax.barh(yi, w, left=left, color=outside_color, height=0.6, edgecolor="white", linewidth=1)
        ax.text(left + w + 0.3, yi, f"{gradle_wall(v) / 60:.1f} min", va="center", color=TEXT)
    ax.set_yticks(y, vs)
    ax.set_xlabel("minutes (one run of ./gradlew :compiler:verificationTest)")
    ax.grid(axis="y", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[s]) for s in order] + [
        plt.Rectangle((0, 0), 1, 1, color=outside_color)]
    ax.legend(handles, [STAGE_LABEL[s] for s in order] + ["outside omc (Gradle, Java translation)"],
              loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=3, fontsize=8.5)
    ax.set_title("Verification suite wall time by stage", loc="left", color=TEXT)
    save(fig, "fig1_suite_time_by_stage")

    # --- Figure 2: paired per-invocation comparison --------------------------
    others = [v for v in vs if v != "1.27.2"]
    fig, axes = plt.subplots(1, len(others), figsize=(4.6 * len(others), 4.4), squeeze=False)
    b = inv[inv.version == "1.27.2"][["case", "stage", "occurrence", "wall_s"]]
    paired = []
    for ax, v in zip(axes[0], others):
        o = inv[inv.version == v][["case", "stage", "occurrence", "wall_s", "status"]]
        m = b.merge(o, on=["case", "stage", "occurrence"], suffixes=("_127", "_new"))
        m["version"] = v
        paired.append(m)
        sig = m.stage.isin(SIGNALS)
        ax.scatter(m[~sig].wall_s_127, m[~sig].wall_s_new, s=16, color=SERIES[0], alpha=0.75,
                   edgecolor="white", linewidth=0.6, label="other stages")
        ax.scatter(m[sig].wall_s_127, m[sig].wall_s_new, s=16, color=SERIES[1], alpha=0.85,
                   edgecolor="white", linewidth=0.6, label="result/reference signals")
        lim = [0.03, 400]
        ax.plot(lim, lim, color=TEXT2, linewidth=1, linestyle="--")
        ax.text(150, 95, "same time", color=TEXT2, fontsize=8, ha="right", rotation=45)
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
        ax.set_xlabel("1.27.2 wall time per omc process (s)")
        ax.set_ylabel(f"{v} wall time (s)")
        ax.set_title(f"{v} vs 1.27.2, same script", loc="left", color=TEXT)
        ax.legend(loc="upper left", fontsize=8.5)
    save(fig, "fig2_paired_invocations")
    pd.concat(paired).to_csv(DER / "suite_paired_invocations.csv", index=False)

    # --- Figure 3: signal-reading time vs loop iterations, per case -----------
    # Each version's own logs give its iteration count (simulations differ per version).
    work = pd.concat([iterations_per_case(v).assign(version=v) for v in vs], ignore_index=True)
    sig = inv[inv.stage.isin(SIGNALS)].merge(work, on=["version", "case", "stage"], how="left")
    sig.to_csv(DER / "signals_time_vs_iterations.csv", index=False)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    fits = []
    for v in vs:
        d = sig[(sig.version == v) & (sig.status == "ok") & (sig.samples_printed > 0)]
        ax.scatter(d.samples_printed, d.wall_s, s=18, color=VCOLOR[v], alpha=0.8, edgecolor="white",
                   linewidth=0.6, label=v)
        if len(d) > 2:
            slope, icept = np.polyfit(d.samples_printed, d.wall_s, 1)
            r = np.corrcoef(d.samples_printed, d.wall_s)[0, 1]
            fits.append({"version": v, "n_scripts": len(d), "ms_per_sample": round(slope * 1000, 3),
                         "intercept_s": round(icept, 3), "pearson_r": round(r, 4)})
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("samples printed by the script (= loop iterations)")
    ax.set_ylabel("wall time of the omc process (s)")
    ax.set_title("Signal-reading scripts: time vs work", loc="left", color=TEXT)
    ax.legend(loc="upper left")
    save(fig, "fig3_signals_time_vs_iterations")
    pd.DataFrame(fits).to_csv(DER / "signals_linear_fit.csv", index=False)
    print(pd.DataFrame(fits).to_string())

    retest()
    micro()


def retest():
    """Test-retest: the aborted first 1.28.0-rust run vs the complete one, same scripts."""
    f = DATA / "suite-retest" / "1.28.0-rust-aborted" / "omc-invocations.tsv"
    if not f.exists():
        return
    a = load_invocations("1.28.0-rust")
    b = pd.read_csv(f, sep="\t")
    b["case"] = b.cwd.str.replace(r".*/testSuiteGenerated/verification/", "", regex=True)
    b["stage"] = b.args
    b["occurrence"] = b.groupby(["case", "stage"]).cumcount()
    m = b.merge(a, on=["case", "stage", "occurrence"], suffixes=("_run1", "_run2"))
    m["signals"] = m.stage.isin(SIGNALS)
    m["rel_diff_percent"] = (100 * (m.wall_s_run2 - m.wall_s_run1) / m.wall_s_run1).round(1)
    m[["case", "stage", "occurrence", "signals", "wall_s_run1", "wall_s_run2", "rel_diff_percent"]].to_csv(
        DER / "retest_1.28.0-rust_pairs.csv", index=False)
    t = m.groupby("signals").agg(pairs=("stage", "size"), sum_run1_s=("wall_s_run1", "sum"),
                                 sum_run2_s=("wall_s_run2", "sum"),
                                 median_abs_rel_diff_percent=("rel_diff_percent", lambda x: x.abs().median()),
                                 max_abs_rel_diff_percent=("rel_diff_percent", lambda x: x.abs().max())).reset_index()
    t["sum_diff_percent"] = (100 * (t.sum_run2_s - t.sum_run1_s) / t.sum_run1_s).round(1)
    t.round(2).to_csv(DER / "retest_1.28.0-rust_summary.csv", index=False)
    print(t.round(2).to_string())


def micro():
    f = DATA / "micro" / "micro.tsv"
    if not f.exists():
        return
    d = pd.read_csv(f, sep="\t")
    d.to_csv(DER / "micro_all.csv", index=False)
    s = (d.groupby(["variant", "version"]).wall_s
         .agg(n="size", median="median", min="min", max="max", mean="mean", std="std").reset_index())
    s["cv_percent"] = (100 * s["std"] / s["mean"]).round(1)
    s["all_ok"] = d.groupby(["variant", "version"]).ok.min().values
    s.round(4).to_csv(DER / "micro_summary.csv", index=False)
    print(s.round(3).to_string())
    # Same output in every run and every version? (one distinct hash per variant = yes)
    ident = (d.groupby("variant").agg(runs=("out_sha256", "size"), distinct_outputs=("out_sha256", "nunique"),
                                      all_ok=("ok", "min")).reset_index())
    ident.to_csv(DER / "micro_output_identity.csv", index=False)
    print(ident.to_string())

    # Per-iteration cost of each loop body at each n, net of the startup baseline.
    start = s[s.variant == "startup"].set_index("version")["median"]
    loops = s[s.variant.str.match(r"loop_.*_n\d+")].copy()
    loops["body"] = loops.variant.str.replace(r"_n\d+$", "", regex=True)
    loops["n"] = loops.variant.str.extract(r"_n(\d+)$")[0].astype(int)
    loops["net_s"] = loops["median"] - loops.version.map(start)
    loops["us_per_iteration"] = (1e6 * loops.net_s / loops.n).round(1)
    loops.round(4).to_csv(DER / "micro_loop_per_iteration.csv", index=False)

    # Figure 4: decomposition of the real script (harness8) and its parts.
    parts = ["startup", "read8", "harness8"]
    names = {"startup": "omc start + exit", "read8": "8 x readSimulationResult\n(no loop)",
             "harness8": "real script:\n8 x (read + print loop)"}
    vs = [v for v in VERSIONS if v in set(d.version)]
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = np.arange(len(parts))
    wdt = 0.8 / len(vs)
    for i, v in enumerate(vs):
        sub = s[s.version == v].set_index("variant").reindex(parts)
        pos = x - 0.4 + wdt * (i + 0.5)
        ax.bar(pos, sub["median"], width=wdt - 0.04, color=VCOLOR[v], label=v)
        ax.errorbar(pos, sub["median"], yerr=[sub["median"] - sub["min"], sub["max"] - sub["median"]],
                    fmt="none", ecolor=TEXT2, elinewidth=1, capsize=2)
        for p, val in zip(pos, sub["median"]):
            ax.text(p, val * 1.15, f"{val:.2f}" if val < 10 else f"{val:.0f}", ha="center", fontsize=8, color=TEXT)
    ax.set_yscale("log")
    ax.set_xticks(x, [names[p] for p in parts])
    ax.set_ylabel("wall time, s (median; bars: min-max)")
    ax.set_title("CteFalse_no_ext result-signals.mos, taken apart", loc="left", color=TEXT)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    save(fig, "fig4_micro_script_parts")

    # Figure 5: per-iteration cost by loop body, at n = 500 (the real script loops over 502 samples).
    nfig = 500
    bodies = ["loop_print", "loop_empty", "loop_index", "loop_string", "loop_full"]
    bnames = {"loop_empty": "j := i", "loop_index": "x := r[1, i]", "loop_print": "print(\"constant\")",
              "loop_string": "s := String(r[1, i]) + \" \"\n+ String(r[2, i])",
              "loop_full": "print(String(r[1, i]) + \" \"\n+ String(r[2, i]))  [real body]"}
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    y = np.arange(len(bodies))[::-1]
    hgt = 0.8 / len(vs)
    for i, v in enumerate(vs):
        sub = loops[(loops.version == v) & (loops.n == nfig)].set_index("body").reindex(bodies)
        pos = y + 0.4 - hgt * (i + 0.5)
        ms = sub.us_per_iteration / 1000
        ax.barh(pos, ms.clip(lower=0), height=hgt - 0.04, color=VCOLOR[v], label=v)
        for p_, val in zip(pos, ms):
            ax.text(max(val, 0) + 0.4, p_, f"{val:.2f}" if abs(val) < 1 else f"{val:.1f}", va="center",
                    fontsize=8, color=TEXT)
    ax.set_yticks(y, [bnames[b] for b in bodies], fontsize=8.5)
    ax.set_xlabel(f"ms per loop iteration (n = {nfig}; median of 3, minus omc startup)")
    ax.set_title("Cost of one iteration of a .mos for-loop, by loop body", loc="left", color=TEXT)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper right")
    save(fig, "fig5_micro_loop_bodies")

    # Figure 6: scaling with n (constant per-iteration cost = linear).
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for v in vs:
        sub = loops[(loops.version == v) & (loops.body == "loop_full")].sort_values("n")
        ax.plot(sub.n, sub.net_s, color=VCOLOR[v], linewidth=2, marker="o", markersize=7,
                markeredgecolor="white", markeredgewidth=1.5, label=v)
        if v != "1.27.2":
            n0, t0 = sub.n.iloc[0], sub.net_s.iloc[0]
            ax.plot([n0, 1000], [t0, t0 * 1000 / n0], color=VCOLOR[v], linewidth=1, linestyle=":")
    ax.text(1000, 0.6, "dotted: linear extrapolation\nfrom n = 125 (1.28.x)", fontsize=8, color=TEXT2,
            ha="right", va="top")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("loop iterations n (synthetic 2 x n array)")
    ax.set_ylabel("wall time minus startup (s)")
    ax.set_title("Real loop body: time vs n", loc="left", color=TEXT)
    ax.legend(loc="upper left")
    save(fig, "fig6_micro_scaling")


if __name__ == "__main__":
    main()
