"""Figures for the coverage report (PNG, written to report/figures/).

Colours follow the reference data-viz palette: one sequential blue ramp for
magnitudes, categorical slots in fixed order for pipeline stages, gray for
'not applicable'. Every figure has its data in results/*.csv."""
from __future__ import annotations

import json
import os
import random

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from . import corpus, grammar, metrics  # noqa: E402

RES = os.path.join(grammar.ROOT, "language-coverage", "results")
FIG = os.path.join(grammar.ROOT, "language-coverage", "report", "figures")

TEXT, TEXT2, GRID, SURFACE = "#191919", "#666666", "#e5e5e5", "#ffffff"
BLUE_RAMP = ["#f4f8fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
SEQ = LinearSegmentedColormap.from_list("seq_blue", BLUE_RAMP)
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
NA = "#d9d9d9"

TEST_SUITES = corpus.TEST_SUITES
SUITE_LABEL = {
    "language-specs": "language specs", "spec-doc-examples": "spec-doc examples",
    "libraries": "libraries", "library-loading": "library loading", "incomplete": "incomplete",
    "lifting": "lifting", "use-cases": "use cases", "modelica-library-examples": "Modelica lib. examples",
    "ALL TESTS": "ALL TESTS",
}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT, "axes.titlesize": 11, "axes.titleweight": "bold",
    "axes.titlecolor": TEXT, "axes.titlelocation": "left", "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE, "savefig.dpi": 200, "axes.spines.top": False, "axes.spines.right": False,
})


def _save(fig, name):
    os.makedirs(FIG, exist_ok=True)
    fig.savefig(os.path.join(FIG, name), bbox_inches="tight")
    plt.close(fig)


def _annot_heatmap(ax, data, fmt, vmax=None, zero_text=None, cmap=SEQ):
    vmax = vmax if vmax is not None else (np.nanmax(data) if np.size(data) else 1)
    masked = np.ma.masked_invalid(data)
    ax.imshow(masked, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
    ax.set_facecolor(NA)
    for (i, j), v in np.ndenumerate(data):
        if np.isnan(v):
            txt, col = "n/a", TEXT2
        elif v == 0 and zero_text is not None:
            txt, col = zero_text, "#ec4647"
        else:
            txt = fmt(v)
            col = "#ffffff" if v / vmax > 0.55 else TEXT
        ax.text(j, i, txt, ha="center", va="center", fontsize=7.5, color=col,
                fontweight="bold" if txt == zero_text else "normal")
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


# ---------------------------------------------------------------------------

def fig_suite_metrics():
    d = pd.read_csv(os.path.join(RES, "suite_metrics.csv"))
    suites = TEST_SUITES + ["ALL TESTS"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"wspace": 0.05, "width_ratios": [8, 5]})
    for ax, tier, title, cols in [
            (axes[0], "all", "All files (paper definition)", ["KCR", "RCR*", "ACR", "OCR", "XCR", "SVR", "KPV", "RPV"]),
            (axes[1], "semantically-valid", "Only tests expected valid that pass the front end",
             ["KCR", "RCR*", "ACR", "OCR", "XCR"])]:
        sub = d[d.tier == tier].set_index("suite").reindex(suites)
        data = sub[cols].to_numpy(dtype=float)
        _annot_heatmap(ax, data, lambda v: f"{v:.2f}", vmax=1.0)
        ax.set_xticks(range(len(cols)), cols)
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(suites)),
                      [f"{SUITE_LABEL[s]} ({int(n) if n == n else 0})" for s, n in zip(suites, sub["files"])]
                      if ax is axes[0] else [])
        ax.tick_params(axis="y", length=0)
        ax.set_title(title, pad=22)
        ax.axhline(len(suites) - 1.5, color=TEXT, lw=1)
    fig.suptitle("Fig. 1  Coverage and validity metrics per test suite (number of files in brackets)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT, y=1.06)
    _save(fig, "fig1_suite_metrics.png")


def fig_tiers():
    g = json.load(open(os.path.join(RES, "coverage_gaps.json")))["sizes"]
    u = json.load(open(os.path.join(RES, "universe.json")))
    total = len(u["keywords"]) + len(u["rules"]) + len(u["exp_alternatives"]) + len(u["exp_operator_pairs"]) \
        + len(u["other_alternatives"])
    rows = [("Language universe (grammar)", total),
            ("Achievable (minus dead, unreachable, shadowed)", g["universe"]),
            ("Covered by any test file", g["any"]),
            ("... in error-free nodes of tests expected valid", g["valid"]),
            ("... by tests passing the CRML front end (semantic)", g["semantic"]),
            ("... by tests translated to Modelica without error", g["translated"])]
    fig, ax = plt.subplots(figsize=(9, 3.0))
    y = np.arange(len(rows))[::-1]
    vals = [r[1] for r in rows]
    ax.barh(y, vals, color=[NA, "#9dc8f7", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"], height=0.62)
    for yi, (lab, v) in zip(y, rows):
        pct = f"  {v}  ({v / g['universe']:.0%} of achievable)" if lab != rows[0][0] else f"  {v}"
        ax.text(v, yi, pct, va="center", fontsize=8.5, color=TEXT)
    ax.set_yticks(y, [r[0] for r in rows])
    ax.set_xlim(0, total * 1.35)
    ax.set_xlabel("language features (keywords + rules + exp alternatives + operator-in-context + other alternatives)")
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    ax.set_title("Fig. 2  How much of CRML the whole test corpus covers, by validity tier")
    _save(fig, "fig2_coverage_tiers.png")


def fig_groups():
    d = pd.read_csv(os.path.join(RES, "group_metrics.csv"))
    suites = TEST_SUITES + ["ALL TESTS"]
    piv = d.pivot(index="group", columns="suite", values="GCR")[suites]
    order = piv["ALL TESTS"].sort_values().index
    piv = piv.loc[order]
    fig, ax = plt.subplots(figsize=(10.5, 5.6))
    _annot_heatmap(ax, piv.to_numpy(float), lambda v: f"{v:.2f}", vmax=1.0, zero_text="0")
    ax.set_xticks(range(len(suites)), [SUITE_LABEL[s] for s in suites], rotation=30, ha="left")
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(order)), order)
    ax.axvline(len(suites) - 1.5, color=TEXT, lw=1)
    ax.set_title("Fig. 3  Group Coverage Ratio (GCR) of semantic keyword groups (0 = no keyword of the group used)",
                 pad=70)
    _save(fig, "fig3_group_coverage.png")


def _usage_heatmap(csv_name, label_col, title, fname, achievable=None, notes=None, figh=None):
    d = pd.read_csv(os.path.join(RES, csv_name))
    suites = TEST_SUITES + ["ALL TESTS"]
    data = np.array([[row[f"{s}|files"] for s in suites] for _, row in d.iterrows()], dtype=float)
    labels = list(d[label_col])
    if notes:
        labels = [f"{x}  [{notes[x]}]" if x in notes else x for x in labels]
    fig, ax = plt.subplots(figsize=(10.5, figh or max(4, 0.19 * len(labels) + 1.5)))
    shown = np.log1p(data)
    _annot_heatmap(ax, shown, lambda v: f"{int(round(np.expm1(v)))}", vmax=np.log1p(data.max()), zero_text="0")
    ax.set_xticks(range(len(suites)), [SUITE_LABEL[s] for s in suites], rotation=30, ha="left")
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(labels)), labels, fontsize=7.5)
    ax.axvline(len(suites) - 1.5, color=TEXT, lw=1)
    ax.set_title(title, pad=70)
    _save(fig, fname)


def fig_rules_and_alternatives():
    u = json.load(open(os.path.join(RES, "universe.json")))
    notes = {r: "dead" for r in u["dead_rules"]}
    notes.update({r: "unreachable" for r in u["unreachable_rules"]})
    _usage_heatmap("rule_usage.csv", "rule",
                   "Fig. 5  Parser rules: number of test files using each rule (red 0 = never tested)",
                   "fig5_rule_usage.png", notes=notes)
    forms = {a["id"]: a["form"] for a in u["exp_alternatives"]}
    d = pd.read_csv(os.path.join(RES, "exp_alternative_usage.csv"))
    d["alternative"] = [f"{a}: {forms[a]}" for a in d["alternative"]]
    d.to_csv(os.path.join(RES, "_tmp_alt.csv"), index=False)
    _usage_heatmap("_tmp_alt.csv", "alternative",
                   "Fig. 4  Alternatives of the 'exp' rule: number of test files using each one",
                   "fig4_exp_alternatives.png",
                   notes={f"additive_dup: {forms['additive_dup']}": "shadowed, unreachable"})
    os.remove(os.path.join(RES, "_tmp_alt.csv"))
    d = pd.read_csv(os.path.join(RES, "operator_usage.csv"))
    shadow = {p: "shadowed" for p in u["shadowed_pairs"]}
    _usage_heatmap("operator_usage.csv", "operator",
                   "Fig. 6  Operators in context: number of test files using each (alternative, operator)",
                   "fig6_operator_usage.png", notes=shadow)


def fig_per_test():
    p = pd.read_csv(os.path.join(RES, "per_file.csv"))
    p = p[p.suite.isin(TEST_SUITES)]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True, gridspec_kw={"wspace": 0.08})
    rng = np.random.default_rng(0)
    for ax, col, title in [(axes[0], "features", "Features covered by one test"),
                           (axes[1], "KCR", "Keyword coverage (KCR) of one test"),
                           (axes[2], "unique_in_corpus", "Features no other test covers")]:
        for i, s in enumerate(TEST_SUITES):
            vals = p[p.suite == s][col].astype(float).to_numpy()
            y = i + rng.uniform(-0.25, 0.25, len(vals))
            ax.scatter(vals, y, s=10, color=CAT[0], alpha=0.55, edgecolors="none")
            if len(vals):
                ax.plot([np.median(vals)] * 2, [i - 0.35, i + 0.35], color=TEXT, lw=2)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    axes[0].set_yticks(range(len(TEST_SUITES)),
                       [f"{SUITE_LABEL[s]} ({(p.suite == s).sum()})" for s in TEST_SUITES])
    axes[0].invert_yaxis()
    fig.suptitle("Fig. 7  How much each individual test covers (one dot per test file, black bar = median)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT, y=1.02)
    _save(fig, "fig7_per_test.png")


def fig_greedy():
    g = pd.read_csv(os.path.join(RES, "greedy_cover.csv"))
    sizes = json.load(open(os.path.join(RES, "coverage_gaps.json")))["sizes"]
    p = pd.read_csv(os.path.join(RES, "per_file.csv"))
    tests = p[p.suite.isin(TEST_SUITES)]
    # random-order baseline needs the feature sets: recompute from the analyzer
    L, P = grammar.load_generated()
    u = grammar.build_universe(P)
    from .analyzer import Analyzer
    an = Analyzer(L, P, u)
    uf = metrics.universe_features(u)
    texts = {f.path: f.text for f in corpus.discover()}
    fsets = [metrics.feature_set(an.analyze(texts[x]), u) & uf for x in tests.path]
    curves = []
    for seed in range(30):
        order = list(range(len(fsets)))
        random.Random(seed).shuffle(order)
        cov, c = set(), []
        for i in order:
            cov |= fsets[i]
            c.append(len(cov))
        curves.append(c)
    curves = np.array(curves)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    x = np.arange(1, len(fsets) + 1)
    ax.fill_between(x, curves.min(0), curves.max(0), color=CAT[1], alpha=0.18, lw=0)
    ax.plot(x, curves.mean(0), color=CAT[1], lw=2, label="tests in random order (mean of 30, band = min-max)")
    gx = np.concatenate([g["rank"].to_numpy(), [len(fsets)]])
    gy = np.concatenate([g["cumulative"].to_numpy(), [g["cumulative"].iloc[-1]]])
    ax.plot(gx, gy, color=CAT[0], lw=2, label="greedy: most new features first")
    ax.axhline(sizes["universe"], color=TEXT2, lw=1, ls="--")
    ax.text(len(fsets), sizes["universe"] + 3, f"achievable universe: {sizes['universe']}", ha="right",
            color=TEXT2, fontsize=8)
    n = len(g)
    ax.annotate(f"{n} tests reach the full\ncorpus coverage ({int(g['cumulative'].iloc[-1])})",
                xy=(n, g["cumulative"].iloc[-1]), xytext=(2.2, 232), color=TEXT, fontsize=8.5,
                arrowprops=dict(arrowstyle="-", color=TEXT2, lw=0.8))
    ax.set_xscale("log")
    ax.set_xlabel("number of test files (log scale)")
    ax.set_ylabel("features covered")
    ax.set_ylim(0, sizes["universe"] + 20)
    ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="lower right", fontsize=8.5)
    ax.set_title("Fig. 8  Cumulative coverage: the corpus is highly redundant in syntactic coverage")
    _save(fig, "fig8_cumulative_coverage.png")


STAGES = [("SYNTAX", "rejected: syntax error", CAT[7]),
          ("FRONTEND", "rejected: build / link / operator call", CAT[1]),
          ("VALIDATION", "rejected: CRML validation rule", CAT[4]),
          ("VALID", "accepted (library, not translated)", CAT[2]),
          ("TRANSLATION", "accepted, translation has errors", CAT[3]),
          ("TRANSLATED", "accepted and translated", CAT[0])]


def fig_expectations():
    p = pd.read_csv(os.path.join(RES, "per_file.csv"))
    p = p[p.suite.isin(TEST_SUITES)]
    rows = []
    for s in TEST_SUITES:
        for e in ["valid", "semantic-error", "syntax-error"]:
            sub = p[(p.suite == s) & (p.expected == e)]
            if len(sub):
                rows.append((f"{SUITE_LABEL[s]} | expected {e} ({len(sub)})", sub.semantic_stage.value_counts()))
    fig, ax = plt.subplots(figsize=(11, 0.36 * len(rows) + 1.6))
    y = np.arange(len(rows))[::-1]
    for yi, (lab, vc) in zip(y, rows):
        tot, left = vc.sum(), 0.0
        for st, _, col in STAGES:
            v = vc.get(st, 0) / tot
            if v:
                ax.barh(yi, v, left=left, color=col, height=0.7, edgecolor=SURFACE, linewidth=1.5)
                if v >= 0.03:
                    ax.text(left + v / 2, yi, f"{vc.get(st, 0)}", ha="center", va="center", fontsize=7.5,
                            color="#ffffff" if col in (CAT[0], CAT[7], CAT[1]) else TEXT)
                left += v
    ax.set_yticks(y, [r[0] for r in rows], fontsize=8)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("share of the test files in the row")
    present = set(p.semantic_stage)
    handles = [matplotlib.patches.Patch(color=c, label=l) for st, l, c in STAGES if st in present]
    ax.legend(handles=handles, ncol=3, frameon=False, loc="upper left", bbox_to_anchor=(0, -0.12), fontsize=8)
    ax.set_title("Fig. 9  Where the unmodified CRML tooling stops on each test, against the file-name expectation")
    _save(fig, "fig9_expectation_vs_outcome.png")


def fig_negative():
    n = pd.read_csv(os.path.join(RES, "negative_test_rules.csv"))
    fig, ax = plt.subplots(figsize=(8, 0.28 * len(n) + 1.2))
    y = np.arange(len(n))[::-1]
    ax.barh(y, n["syntax_error_tests"], color=CAT[0], height=0.6)
    for yi, v in zip(y, n["syntax_error_tests"]):
        ax.text(v + 0.2, yi, str(v), va="center", fontsize=8, color=TEXT)
    ax.set_yticks(y, n["rule"])
    ax.set_xlabel("syntax-error tests whose error lies in this rule (innermost rule spanning the error)")
    ax.grid(axis="x", color=GRID, lw=0.6); ax.set_axisbelow(True)
    ax.set_title("Fig. 10  Constructs exercised by negative (syntax-error) tests")
    _save(fig, "fig10_negative_tests.png")


def fig_keyword_tail():
    d = pd.read_csv(os.path.join(RES, "keyword_usage.csv"))
    d = d.sort_values("ALL TESTS|files")
    vals = d["ALL TESTS|files"].to_numpy()
    fig, ax = plt.subplots(figsize=(13, 3.6))
    cols = ["#ec4647" if v == 0 else ("#f2a600" if v <= 2 else CAT[0]) for v in vals]
    ax.bar(range(len(vals)), np.maximum(vals, 0.0), color=cols, width=0.75)
    for i, v in enumerate(vals):
        if v == 0:
            ax.text(i, 1.1, "0", ha="center", fontsize=6.5, color="#ec4647")
    ax.set_yscale("symlog", linthresh=1)
    ax.set_xticks(range(len(vals)), d["keyword"], rotation=90, fontsize=7)
    ax.set_ylabel("test files using it")
    ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
    handles = [matplotlib.patches.Patch(color="#ec4647", label="never used"),
               matplotlib.patches.Patch(color="#f2a600", label="used by 1-2 files"),
               matplotlib.patches.Patch(color=CAT[0], label="used by 3+ files")]
    ax.legend(handles=handles, frameon=False, ncol=3, loc="upper left", fontsize=8)
    ax.set_title("Fig. 11  Keyword frequency across all test files (long tail on the left)")
    _save(fig, "fig11_keyword_tail.png")


def fig_rule_priority():
    d = pd.read_csv(os.path.join(RES, "rule_priority_matrix.csv"))
    types = ["mismatched input", "extraneous input", "missing", "no viable alternative", "token recognition error"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"wspace": 0.55})
    for ax, key, title in [(axes[0], "unexpected", "Unexpected: tests expected to parse"),
                           (axes[1], "intended", "Intended: syntax-error tests")]:
        sub = d[d.errors.str.startswith(key)]
        piv = sub.pivot_table(index="rule", columns="error_type", values="count", aggfunc="sum", fill_value=0)
        piv = piv.reindex(columns=types, fill_value=0)
        piv = piv.loc[piv.sum(axis=1).sort_values(ascending=False).index][:12]
        files = sub.groupby("rule")["files_with_error_in_rule"].max()
        data = piv.to_numpy(float)
        shown = np.log1p(data)
        _annot_heatmap(ax, shown, lambda v: f"{int(round(np.expm1(v)))}", vmax=np.log1p(max(data.max(), 1)))
        ax.set_xticks(range(len(types)), ["mismatched", "extraneous", "missing", "no viable\nalternative", "token\nrecognition"], fontsize=7.5)
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(piv)), [f"{r}  ({files.get(r, 0)} files)" for r in piv.index], fontsize=8)
        ax.set_title(title, pad=34, fontsize=10)
    fig.suptitle("Fig. 12  Rule Priority Matrix: ANTLR errors by innermost rule and error type",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT, y=1.12)
    _save(fig, "fig12_rule_priority_matrix.png")


def main():
    fig_rule_priority()
    fig_suite_metrics()
    fig_tiers()
    fig_groups()
    fig_rules_and_alternatives()
    fig_per_test()
    fig_greedy()
    fig_expectations()
    fig_negative()
    fig_keyword_tail()
    print("figures in", FIG)


if __name__ == "__main__":
    main()
