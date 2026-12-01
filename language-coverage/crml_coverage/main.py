"""Runs the language-coverage study and writes the CSV/JSON results.

    python -m crml_coverage.main [--antlr-jar PATH] [--skip-semantic]

The semantic layer is read from results/semantic.jsonl, written by the Java
harness (see run_all.sh)."""
from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter, defaultdict

from . import analyzer, corpus, grammar, metrics
from .groups import SEMANTIC_GROUPS

OUT = os.path.join(grammar.ROOT, "language-coverage", "results")

SEMANTIC_PASS = {"VALID", "TRANSLATED", "TRANSLATION"}   # passed the front end and validation


def load_semantic():
    path = os.path.join(OUT, "semantic.jsonl")
    sem = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    sem[rec["file"]] = rec
    return sem


def write_csv(name, rows, fields=None):
    if not rows:
        return
    fields = fields or list(rows[0].keys())
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def verdict(expected, sem):
    """Does the tool's behaviour agree with the file-name expectation?"""
    stage = sem.get("stage_reached") if sem else None
    if stage is None:
        return "n/a"
    if expected == "syntax-error":
        return "agrees" if stage == "SYNTAX" else "disagrees"
    if expected == "semantic-error":
        if stage == "SYNTAX":
            return "disagrees (syntax error)"
        return "agrees" if stage in ("FRONTEND", "VALIDATION") else "disagrees (accepted)"
    # valid
    if stage in ("VALID", "TRANSLATED", "TRANSLATION"):
        return "agrees"
    return f"disagrees ({stage.lower()})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--antlr-jar", default=os.environ.get("ANTLR_JAR"))
    args = ap.parse_args()
    if args.antlr_jar:
        grammar.generate_parser(args.antlr_jar)
    L, P = grammar.load_generated()
    u = grammar.build_universe(P)
    an = analyzer.Analyzer(L, P, u)
    files = corpus.discover()
    sem = load_semantic()
    os.makedirs(OUT, exist_ok=True)

    results = {f.path: an.analyze(f.text) for f in files}

    # ---- universe ---------------------------------------------------------
    with open(os.path.join(OUT, "universe.json"), "w") as fh:
        json.dump({
            "keywords": u.keywords, "excluded_keywords": sorted(grammar.EXCLUDED_KEYWORDS),
            "rules": u.rules, "achievable_rules": u.achievable_rules,
            "dead_rules": u.dead_rules, "unreachable_rules": u.unreachable_rules,
            "exp_alternatives": [{"id": a, "form": d} for a, d, _ in grammar.EXP_ALTERNATIVES],
            "exp_operator_pairs": u.exp_operator_pairs, "shadowed_pairs": u.shadowed_pairs,
            "other_alternatives": u.other_alternatives, "dead_alternatives": u.dead_alternatives,
            "semantic_groups": SEMANTIC_GROUPS,
        }, fh, indent=2)

    # ---- per file -----------------------------------------------------------
    universe_feats = metrics.universe_features(u)
    feats = {p: metrics.feature_set(r, u) & universe_feats for p, r in results.items()}
    test_paths = [f.path for f in files if f.suite in corpus.TEST_SUITES]
    corpus_counts = Counter(x for p in test_paths for x in feats[p])
    suite_of = {f.path: f.suite for f in files}
    suite_counts = defaultdict(Counter)
    for p in test_paths:
        suite_counts[suite_of[p]].update(feats[p])

    per_file = []
    for f in files:
        r, s = results[f.path], sem.get(f.path, {})
        fs = feats[f.path]
        per_file.append({
            "path": f.path, "suite": f.suite, "group": f.group, "expected": f.expected,
            "syntax_ok_py": r.syntax_ok, "n_syntax_errors": len(r.errors),
            "keywords": sum(1 for k in u.keywords if r.kw_used[k] > 0),
            "KCR": round(sum(1 for k in u.keywords if r.kw_used[k] > 0) / len(u.keywords), 4),
            "RCR": round(sum(1 for x in u.rules if r.rule_used[x] > 0) / len(u.rules), 4),
            "ACR": round(sum(1 for a in u.achievable_exp_alternatives if r.exp_alt_used[a] > 0)
                         / len(u.achievable_exp_alternatives), 4),
            "features": len(fs),
            "rule_validity": round(r.rule_validity, 4),
            "tree_depth": r.tree_depth, "tree_size": r.tree_size,
            "unique_in_suite": (sum(1 for x in fs if suite_counts[f.suite][x] == 1)
                                if f.suite in corpus.TEST_SUITES else ""),
            "unique_in_corpus": (sum(1 for x in fs if corpus_counts[x] == 1)
                                 if f.suite in corpus.TEST_SUITES else ""),
            "semantic_stage": s.get("stage_reached", ""),
            "syntax_ok_java": s.get("syntax_ok", ""),
            "load_mode": s.get("load_mode", ""),
            "frontend_error_kinds": json.dumps(s.get("frontend_error_kinds", {})),
            "validation_errors": len(s.get("validation_errors", [])),
            "emf_intrinsic_errors": s.get("emf_intrinsic_errors", ""),
            "translation_error_categories": json.dumps(s.get("translation_error_categories", {})),
            "verdict": verdict(f.expected, s),
            "first_syntax_error": (r.errors[0]["msg"][:160] if r.errors else ""),
            "first_semantic_message": ((s.get("frontend_messages") or s.get("validation_errors")
                                        or s.get("translation_messages") or [""])[0][:200]
                                       if s.get("stage_reached") not in ("TRANSLATED", "VALID") else ""),
        })
    write_csv("per_file.csv", per_file)

    # ---- per suite, on several validity tiers -------------------------------
    def tier_files(suite_files, tier):
        if tier == "all":
            return suite_files
        if tier == "expected-valid":
            return [f for f in suite_files if f.expected == "valid"]
        if tier == "syntactically-valid":
            return [f for f in suite_files if f.expected == "valid" and results[f.path].syntax_ok]
        if tier == "semantically-valid":
            return [f for f in suite_files if f.expected == "valid"
                    and sem.get(f.path, {}).get("stage_reached") in SEMANTIC_PASS]
        if tier == "translated":
            return [f for f in suite_files if f.expected == "valid"
                    and sem.get(f.path, {}).get("stage_reached") in ("TRANSLATED",)]
        raise ValueError(tier)

    tiers = ["all", "expected-valid", "syntactically-valid", "semantically-valid", "translated"]
    suite_rows, group_rows = [], []
    datasets = [(s, [f for f in files if f.suite == s]) for s, _, _ in corpus.SUITES]
    datasets.append(("ALL TESTS", [f for f in files if f.suite in corpus.TEST_SUITES]))
    for name, sfiles in datasets:
        for tier in tiers:
            tf = tier_files(sfiles, tier)
            m = metrics.summarize([results[f.path] for f in tf], u)
            suite_rows.append({"suite": name, "tier": tier,
                               **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}})
        for g, row in metrics.group_table([results[f.path] for f in sfiles], u).items():
            group_rows.append({"suite": name, "group": g, "GCR": round(row["GCR"], 4),
                               "GPV": round(row["GPV"], 4), "missing": " ".join(row["missing"])})
    write_csv("suite_metrics.csv", suite_rows,
              ["suite", "tier", "files", "KCR", "KCR+", "KPV", "RCR", "RCR*", "RPV", "SVR", "ACR", "OCR", "XCR", "TDM", "TSM"])
    write_csv("group_metrics.csv", group_rows)

    # ---- feature x suite usage matrices -------------------------------------
    def matrix(attr, keys, fname, label):
        rows = []
        for k in keys:
            row = {label: k}
            for name, sfiles in datasets:
                vals = [getattr(results[f.path], attr)[k] for f in sfiles]
                row[f"{name}|uses"] = sum(vals)
                row[f"{name}|files"] = sum(1 for v in vals if v > 0)
            rows.append(row)
        write_csv(fname, rows)

    matrix("kw_used", u.keywords, "keyword_usage.csv", "keyword")
    matrix("rule_used", u.rules, "rule_usage.csv", "rule")
    matrix("exp_alt_used", u.exp_alternatives, "exp_alternative_usage.csv", "alternative")
    matrix("exp_pair_used", u.exp_operator_pairs, "operator_usage.csv", "operator")
    matrix("other_alt_used", u.other_alternatives, "other_alternative_usage.csv", "alternative")

    # ---- what no test covers ------------------------------------------------
    tests = [f for f in files if f.suite in corpus.TEST_SUITES]
    examples = [f for f in files if f.suite not in corpus.TEST_SUITES]

    def covered(fs, valid_only=False, semantic=False, translated=False):
        c = set()
        for f in fs:
            stage = sem.get(f.path, {}).get("stage_reached")
            if semantic and not (f.expected == "valid" and stage in SEMANTIC_PASS):
                continue
            if translated and not (f.expected == "valid" and stage == "TRANSLATED"):
                continue
            c |= metrics.feature_set(results[f.path], u, valid_only=valid_only)
        return c & universe_feats

    any_cov = covered(tests)
    valid_cov = covered([f for f in tests if f.expected == "valid"], valid_only=True)
    sem_cov = covered(tests, valid_only=True, semantic=True)
    tr_cov = covered(tests, valid_only=True, translated=True)
    ex_cov = covered(examples)
    gaps = {
        "never_covered_by_any_test": sorted(universe_feats - any_cov),
        "covered_only_by_invalid_or_erroneous_code": sorted(any_cov - valid_cov),
        "syntactically_covered_but_no_semantically_valid_test": sorted(valid_cov - sem_cov),
        "semantically_valid_but_never_translated_without_error": sorted(sem_cov - tr_cov),
        "covered_only_by_non_test_examples": sorted((ex_cov - any_cov)),
        "sizes": {"universe": len(universe_feats), "any": len(any_cov), "valid": len(valid_cov),
                  "semantic": len(sem_cov), "translated": len(tr_cov),
                  "examples": len(ex_cov)},
    }
    with open(os.path.join(OUT, "coverage_gaps.json"), "w") as fh:
        json.dump(gaps, fh, indent=2)

    # ---- redundancy: greedy cover over the whole test corpus -----------------
    order = metrics.greedy_cover({f.path: feats[f.path] for f in tests})
    write_csv("greedy_cover.csv", [{"rank": i + 1, "path": p, "suite": suite_of[p], "new_features": g,
                                    "cumulative": c} for i, (p, g, c) in enumerate(order)])
    suite_cover = []
    for name, sfiles in datasets:
        if name not in corpus.TEST_SUITES and name != "ALL TESTS":
            continue
        o = metrics.greedy_cover({f.path: feats[f.path] for f in sfiles})
        suite_cover.append({"suite": name, "files": len(sfiles), "files_needed": len(o),
                            "features": o[-1][2] if o else 0,
                            "redundant_share": round(1 - len(o) / len(sfiles), 4) if sfiles else 0})
    write_csv("suite_redundancy.csv", suite_cover)

    # ---- negative tests: which constructs carry the syntax errors -----------
    neg = Counter()
    for f in tests:
        if f.expected == "syntax-error":
            neg.update({k: 1 for k in results[f.path].error_rules})
    write_csv("negative_test_rules.csv", [{"rule": r, "syntax_error_tests": n} for r, n in neg.most_common()])

    # ---- paper 2.3.3: error types and Rule Priority Matrix -------------------
    # Unexpected errors (in tests expected to parse) and intended ones
    # (syntax-error tests), each as (rule, ANTLR error type) counts.
    prio = []
    for label, sel in [("unexpected (expected-valid / semantic-error tests)",
                        lambda f: f.expected != "syntax-error"),
                       ("intended (syntax-error tests)", lambda f: f.expected == "syntax-error")]:
        c, files_per_rule = Counter(), defaultdict(set)
        for f in tests:
            if sel(f):
                for (rule, etype), n in results[f.path].error_rule_types.items():
                    c[(rule, etype)] += n
                    files_per_rule[rule].add(f.path)
        for (rule, etype), n in c.most_common():
            prio.append({"errors": label, "rule": rule, "error_type": etype, "count": n,
                         "files_with_error_in_rule": len(files_per_rule[rule])})
    write_csv("rule_priority_matrix.csv", prio)

    # ---- paper 2.2.1: keywords discovered per extractor ----------------------
    extractor_rows = []
    for name, sfiles in datasets:
        if not sfiles:
            continue
        rx, lx, ps = Counter(), Counter(), Counter()
        for f in sfiles:
            r = results[f.path]
            rx.update(r.kw_regex)
            lx.update(r.kw_lexer)
            if r.syntax_ok:
                ps.update(r.kw_used)
        tol = Counter()
        for f in sfiles:
            tol.update(results[f.path].kw_used)
        n = len(u.keywords)
        extractor_rows.append({
            "suite": name, "files": len(sfiles),
            "KCR_regex": round(sum(1 for k in u.keywords if rx[k]) / n, 4),
            "KCR_lexer": round(sum(1 for k in u.keywords if lx[k]) / n, 4),
            "KCR_error_tolerant_parser": round(sum(1 for k in u.keywords if tol[k]) / n, 4),
            "KCR_bailout_parser": round(sum(1 for k in u.keywords if ps[k]) / n, 4),
            "only_in_regex": " ".join(k for k in u.keywords if rx[k] and not lx[k]),
        })
    write_csv("keyword_extractors.csv", extractor_rows)

    # ---- parity of the Python (4.13.2) and Java (4.9.2) parsers -------------
    parity = Counter()
    mismatches = []
    for f in files:
        s = sem.get(f.path)
        if not s or "syntax_ok" not in s:
            continue
        same = s["syntax_ok"] == results[f.path].syntax_ok
        parity["same" if same else "different"] += 1
        if not same:
            mismatches.append(f.path)
    with open(os.path.join(OUT, "parser_parity.json"), "w") as fh:
        json.dump({"counts": parity, "mismatches": mismatches}, fh, indent=2)

    print("files:", len(files), "| tests:", len(tests), "| parity:", dict(parity))
    print("gaps:", gaps["sizes"])


if __name__ == "__main__":
    main()
