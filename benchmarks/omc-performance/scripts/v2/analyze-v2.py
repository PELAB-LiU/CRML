#!/usr/bin/env python3
"""Old harness (data/suite/<version>) vs new harness (data/suite-v2/<version>):
the verification suite before and after the CRML commit that moved the signal
comparison from Java into omc (CRMLVerification.mo, one verify.mos per case).

Writes data/derived/v2_*.csv and figures/v2_*.{png,svg}.

  python3 scripts/v2/analyze-v2.py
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

HERE = Path(__file__).resolve().parent.parent.parent
DATA, FIG, DER = HERE / "data", HERE / "figures", HERE / "data" / "derived"
VERSIONS = ["1.27.2", "1.28.0", "1.28.0-rust"]
HARNESS = {"old": "suite", "new": "suite-v2"}
HLABEL = {"old": "old harness (elephant cf03172)", "new": "new harness (elephant e263965)"}

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "legend.frameon": False, "svg.fonttype": "none",
})
# Stage groups, in plotting order; the colour follows the group in both harnesses.
GROUPS = ["check", "simulate", "reference interval", "signal names (old)", "signal scripts (old)",
          "verify.mos (new)", "other"]
GROUP_OF = {"check.mos": "check", "simulate.mos": "simulate", "reference.mos": "reference interval",
            "result-names.mos": "signal names (old)", "reference-names.mos": "signal names (old)",
            "result-signals.mos": "signal scripts (old)", "reference-signals.mos": "signal scripts (old)",
            "verify.mos": "verify.mos (new)"}
GCOLOR = dict(zip(GROUPS, SERIES[:6] + ["#999999"]))


def save(fig, name):
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight")
    fig.savefig(FIG / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def runs():
    for h, sub in HARNESS.items():
        for v in VERSIONS:
            d = DATA / sub / v
            if (d / "run.txt").exists() and "gradle wall" in (d / "run.txt").read_text():
                yield h, v, d


def invocations(h, v, d):
    x = pd.read_csv(d / "omc-invocations.tsv", sep="\t")
    x["case"] = x.cwd.str.replace(r".*/testSuiteGenerated/verification/", "", regex=True)
    x["stage"] = x.args
    x["group"] = x.stage.map(GROUP_OF).fillna("other")
    x["occurrence"] = x.groupby(["case", "stage"]).cumcount()
    x["harness"], x["version"] = h, v
    return x


def junit(h, v, d):
    rows = []
    for f in sorted((d / "junit").glob("*.xml")):
        for tc in ET.parse(f).getroot().iter("testcase"):
            status = "passed"
            if tc.find("failure") is not None or tc.find("error") is not None:
                status = "failed"
            elif tc.find("skipped") is not None:
                status = "skipped"
            rows.append({"harness": h, "version": v, "suite": tc.get("classname").split(".")[-1],
                         "test": tc.get("name"), "time_s": float(tc.get("time")), "status": status})
    return pd.DataFrame(rows)


def verify_checks(d):
    """Number of checks and of distinct signals read per verify.mos, from the archived work dirs."""
    rows = []
    with tarfile.open(d / "workdirs.tar.gz") as t:
        for m in t.getmembers():
            if m.name.endswith("/verify.mos"):
                s = t.extractfile(m).read().decode()
                case = m.name.replace("verification/", "", 1).rsplit("/verify.mos", 1)[0]
                rows.append({"case": case, "checks": s.count("@@CHECK"),
                             "signal_reads": s.count("readSimulationResult(")})
    return pd.DataFrame(rows)


def main():
    meta, inv, ju = [], [], []
    for h, v, d in runs():
        txt = (d / "run.txt").read_text()
        x = invocations(h, v, d)
        inv.append(x)
        j = junit(h, v, d)
        ju.append(j)
        row = {"harness": h, "version": v,
               "repo_commit": re.search(r"repo commit: (\S+)", txt).group(1)[:8],
               "gradle_wall_min": round(float(re.search(r"gradle wall s: ([0-9.]+)", txt).group(1)) / 60, 2),
               "omc_invocations": len(x), "omc_wall_min": round(x.wall_s.sum() / 60, 2),
               "killed": int((x.status != "ok").sum()), "max_single_s": round(x.wall_s.max(), 1),
               "tests": len(j), "passed": int((j.status == "passed").sum()),
               "failed": int((j.status == "failed").sum()), "skipped": int((j.status == "skipped").sum())}
        for g in GROUPS:
            row[f"min_{g}"] = round(x[x.group == g].wall_s.sum() / 60, 2)
        meta.append(row)
    meta = pd.DataFrame(meta)
    inv = pd.concat(inv, ignore_index=True)
    ju = pd.concat(ju, ignore_index=True)
    meta.to_csv(DER / "v2_suite_totals.csv", index=False)
    print(meta.T.to_string())

    st = (inv.groupby(["harness", "version", "stage"])
          .agg(invocations=("wall_s", "size"), wall_s=("wall_s", "sum"), median_s=("wall_s", "median"),
               max_s=("wall_s", "max"), user_s=("user_s", "sum"), max_rss_mb=("maxrss_kb", lambda s: s.max() / 1024))
          .reset_index())
    st.round(2).to_csv(DER / "v2_stage_totals.csv", index=False)
    print(st.round(2).to_string())

    # Test outcomes: same per test in both harnesses and versions?
    jw = ju.pivot_table(index=["suite", "test"], columns=["harness", "version"], values="status", aggfunc="first")
    jw.columns = [f"{h}_{v}" for h, v in jw.columns]
    jw.to_csv(DER / "v2_junit_status.csv")
    print(ju.groupby(["harness", "version", "status"]).size().unstack(fill_value=0))

    # Like-for-like: only the omc runs (case, stage, occurrence) that happened with 1.27.2 and with 1.28.x
    common = []
    for h in HARNESS:
        b = inv[(inv.harness == h) & (inv.version == "1.27.2")]
        for v in VERSIONS[1:]:
            o = inv[(inv.harness == h) & (inv.version == v)]
            if not len(b) or not len(o):
                continue
            m = b.merge(o, on=["case", "stage", "occurrence"], suffixes=("_127", "_new"))
            for g, q in [("all stages", m)] + [(g, m[m.group_127 == g]) for g in GROUPS]:
                if len(q):
                    common.append({"harness": h, "version": v, "stages": g, "runs": len(q),
                                   "cases": q.case.nunique(), "wall_s_1.27.2": round(q.wall_s_127.sum(), 1),
                                   "wall_s_new": round(q.wall_s_new.sum(), 1),
                                   "ratio": round(q.wall_s_new.sum() / q.wall_s_127.sum(), 2)})
    common = pd.DataFrame(common)
    common.to_csv(DER / "v2_common_runs.csv", index=False)
    print(common.to_string())

    # verify.mos per case: 1.28.x vs 1.27.2, with its number of checks
    new = inv[(inv.harness == "new") & (inv.stage == "verify.mos")]
    chk = verify_checks(DATA / HARNESS["new"] / "1.27.2")
    base = new[new.version == "1.27.2"][["case", "occurrence", "wall_s"]]
    paired = []
    for v in VERSIONS[1:]:
        o = new[new.version == v][["case", "occurrence", "wall_s", "status"]]
        m = base.merge(o, on=["case", "occurrence"], suffixes=("_1.27.2", f"_{v}"))
        m["version"] = v
        paired.append(m.rename(columns={f"wall_s_{v}": "wall_s_new"}))
    if paired:
        paired = pd.concat(paired).merge(chk, on="case", how="left")
        paired["ratio"] = paired.wall_s_new / paired["wall_s_1.27.2"]
        paired.round(3).to_csv(DER / "v2_verify_paired.csv", index=False)
        print(paired.groupby("version").agg(cases=("case", "size"), sum_127=("wall_s_1.27.2", "sum"),
                                            sum_new=("wall_s_new", "sum"), median_ratio=("ratio", "median"),
                                            max_new=("wall_s_new", "max")).round(2).to_string())

    # Figure: omc time per harness and version, stacked by stage group
    fig, ax = plt.subplots(figsize=(11, 0.55 * len(meta) + 1.6))
    labels = [f"{HLABEL[r.harness].split(' (')[0]}, {r.version}" for r in meta.itertuples()]
    y = np.arange(len(meta))[::-1]
    left = np.zeros(len(meta))
    for g in GROUPS:
        w = meta[f"min_{g}"].to_numpy()
        if w.sum() == 0:
            continue
        ax.barh(y, w, left=left, height=0.6, color=GCOLOR[g], label=g, edgecolor="white", linewidth=1)
        left += w
    for yy, tot, gw in zip(y, left, meta.gradle_wall_min):
        ax.text(tot + left.max() * 0.01, yy, f"{tot:.1f} min omc  (suite {gw:.1f} min)", va="center",
                fontsize=8.5, color=TEXT)
    ax.set_yticks(y, labels)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, left.max() * 1.3)
    ax.set_xlabel("summed omc wall time, minutes (one suite run each)")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.18 - 0.02 * (6 - len(meta))), fontsize=8.5)
    ax.set_title("Verification suite: omc time by stage, old vs new harness", loc="left", color=TEXT)
    save(fig, "v2_f1_suite_time_by_stage")

    # Figure: verify.mos per case, 1.28.x against 1.27.2
    if len(paired):
        fig, ax = plt.subplots(figsize=(6.2, 5.2))
        for i, v in enumerate(VERSIONS[1:]):
            q = paired[paired.version == v]
            if len(q):
                ax.scatter(q["wall_s_1.27.2"], q.wall_s_new, s=22, color=SERIES[i + 1], label=v,
                           edgecolor="white", linewidth=0.6, alpha=0.9)
        lo = min(paired["wall_s_1.27.2"].min(), paired.wall_s_new.min()) * 0.8
        hi = max(paired["wall_s_1.27.2"].max(), paired.wall_s_new.max()) * 1.25
        for k, ls in [(1, "-"), (10, ":")]:
            ax.plot([lo, hi], [lo * k, hi * k], color=TEXT2, linewidth=0.8, linestyle=ls)
        ax.text(hi / 1.6, hi / 1.6 / 1.35, "same time", fontsize=8, color=TEXT2, ha="left", va="top")
        ax.text(lo * 1.6, lo * 16 * 1.15, "10× slower", fontsize=8, color=TEXT2, ha="left", va="bottom")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(lo, hi)
        ax.set_ylim(lo, hi)
        ax.set_xlabel("verify.mos with omc 1.27.2, s")
        ax.set_ylabel("verify.mos with omc 1.28.x, s")
        ax.legend(loc="upper left", fontsize=8.5)
        ax.set_title("verify.mos per test case (new harness)", loc="left", color=TEXT)
        save(fig, "v2_f2_verify_paired")


CONFIGS = ["1.27.2 default", "1.28.0 default", "1.28.0 no-autoload", "1.28.0 old-scripting",
           "1.28.0-rust default", "1.28.0-rust no-autoload"]
CLABEL = {"1.27.2 default": "1.27.2", "1.28.0 default": "1.28.0",
          "1.28.0 no-autoload": "1.28.0 --loadMissingLibraries=false", "1.28.0 old-scripting": "1.28.0 -d=-nfScripting",
          "1.28.0-rust default": "1.28.0-rust", "1.28.0-rust no-autoload": "1.28.0-rust --loadMissingLibraries=false"}
CCOLOR = dict(zip(CONFIGS, SERIES))


def configs():
    """The verify.mos variants of data/v2 (make-v2-variants.py + real cases) under omc configurations."""
    d = pd.read_csv(DATA / "v2" / "configs-runs.tsv", sep="\t", keep_default_na=False)
    s = (d.groupby(["variant", "config"])
         .agg(n=("wall_s", "size"), median_s=("wall_s", "median"), min_s=("wall_s", "min"), max_s=("wall_s", "max"),
              all_ok=("ok", "min"), outputs=("out_sha256", "nunique"), max_rss_mb=("maxrss_kb", lambda x: x.max() / 1024))
         .reset_index())
    s.round(3).to_csv(DER / "v2_configs_summary.csv", index=False)
    ident = d[d.ok == 1].groupby("variant").agg(ok_runs=("ok", "size"), distinct_outputs=("out_sha256", "nunique"))
    ident.to_csv(DER / "v2_configs_output_identity.csv")
    med = s.pivot(index="variant", columns="config", values="median_s")
    ok = s.pivot(index="variant", columns="config", values="all_ok")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.0), gridspec_kw={"width_ratios": [1.25, 1]})
    real = ["real_TemplateOr_no_ext", "real_Id_no_ext", "real_DecideOver", "real_TemplateOr_no_ext_header"]
    rlabel = {"real_TemplateOr_no_ext": "TemplateOr_no_ext\n(20 checks)", "real_Id_no_ext": "Id_no_ext\n(8 checks)",
              "real_DecideOver": "DecideOver\n(1 check)", "real_TemplateOr_no_ext_header": "header only\n(load + names)"}
    y = np.arange(len(real))[::-1]
    h = 0.8 / len(CONFIGS)
    for i, c in enumerate(CONFIGS):
        pos = y + 0.4 - h * (i + 0.5)
        vals = med.loc[real, c].to_numpy()
        a1.barh(pos, vals, height=h - 0.02, color=CCOLOR[c], label=CLABEL[c])
        for p_, v in zip(pos, vals):
            a1.text(v + 0.01, p_, f"{v:.2f}", va="center", fontsize=7, color=TEXT)
    a1.set_yticks(y, [rlabel[r] for r in real], fontsize=8.5)
    a1.grid(axis="y", visible=False)
    a1.set_xlabel("wall time, s (median of 3)")
    a1.set_title("Real verify.mos scripts from the suite", loc="left", color=TEXT, fontsize=10)
    a1.legend(loc="lower right", fontsize=7.5)

    n = [100, 1000, 10000]
    for c in CONFIGS:
        vals = [med.loc[f"v2_steps_{k}", c] for k in n]
        a2.plot(n, vals, marker="o", markersize=5, linewidth=2, color=CCOLOR[c], label=CLABEL[c])
    hi_v, lo_v = med.loc["v2_steps_10000", "1.27.2 default"], med.loc["v2_steps_10000", "1.28.0 default"]
    a2.text(8500, hi_v * 1.35, "1.27.2, 1.28.0 -d=-nfScripting,\n1.28.0-rust (both settings)", ha="right",
            va="bottom", fontsize=8, color=TEXT)
    a2.text(9500, lo_v / 5, "1.28.0, 1.28.0\n--loadMissingLibraries=false", ha="right", va="top", fontsize=8,
            color=TEXT)
    a2.set_ylim(0.02, 15)
    a2.set_xscale("log")
    a2.set_yscale("log")
    a2.set_xticks(n, [str(k) for k in n])
    a2.set_xlabel("signal length N (points), both signals 2 x N")
    a2.set_ylabel("wall time, s (median of 3)")
    a2.set_title("One CRMLVerification.steps call on synthetic signals", loc="left", color=TEXT, fontsize=10)
    fig.suptitle("verify.mos: the remaining 1.28 cost is the per-read library auto-load; large arguments are not slow",
                 x=0.01, ha="left", color=TEXT)
    fig.tight_layout()
    save(fig, "v2_f3_verify_configs")
    print(med[CONFIGS].round(2).to_string())
    print(ok[CONFIGS].to_string())


if __name__ == "__main__":
    main()
    configs()
