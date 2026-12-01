"""Aggregate metrics over a set of analysed files.

Paper metrics (artifact core/results_analysis.py, get_keyword_coverage_and_correctness_table_v2):
  KCR  Keyword Coverage Rate   |keywords used| / |keywords|
  KPV  Keyword Parse Validity  mean over used keywords of correct/used occurrences
  RCR  Rule Coverage Rate      |rules used| / |rules|
  RPV  Rule Parse Validity     mean over used rules of correct/used nodes
  SVR  Syntactic Validity Ratio  files without lexer/parser error / files
  TDM, TSM  mean parse-tree depth and size
  GCR, GPV  per semantic keyword group: fraction of the group used, and mean
            validity of its used keywords

CRML extensions:
  RCR*  rule coverage over the rules that can be produced at all
  ACR   exp-alternative coverage (over achievable alternatives)
  OCR   operator-in-context coverage, e.g. unary(-) vs additive(-)
  XCR   coverage of the alternatives of the other multi-alternative rules
  KCR+  keyword coverage counting only occurrences in error-free rule nodes
"""
from __future__ import annotations

from collections import Counter

from .groups import SEMANTIC_GROUPS


def _sum(results, attr):
    c = Counter()
    for r in results:
        c.update(getattr(r, attr))
    return c


def summarize(results, u) -> dict:
    n = len(results)
    if n == 0:
        return {"files": 0}
    kw_used, kw_ok = _sum(results, "kw_used"), _sum(results, "kw_correct")
    rule_used, rule_ok = _sum(results, "rule_used"), _sum(results, "rule_correct")
    alts, pairs, others = _sum(results, "exp_alt_used"), _sum(results, "exp_pair_used"), _sum(results, "other_alt_used")

    used_kw = [k for k in u.keywords if kw_used[k] > 0]
    used_rules = [r for r in u.rules if rule_used[r] > 0]
    kpv = sum(kw_ok[k] / kw_used[k] for k in used_kw) / len(used_kw) if used_kw else 0.0
    rpv = sum(rule_ok[r] / rule_used[r] for r in used_rules) / len(used_rules) if used_rules else 0.0
    ach_rules = u.achievable_rules
    ach_alts = u.achievable_exp_alternatives
    ach_pairs = u.achievable_pairs
    ach_other = u.achievable_other_alternatives
    return {
        "files": n,
        "KCR": len(used_kw) / len(u.keywords),
        "KCR+": sum(1 for k in u.keywords if kw_ok[k] > 0) / len(u.keywords),
        "KPV": kpv,
        "RCR": len(used_rules) / len(u.rules),
        "RCR*": sum(1 for r in ach_rules if rule_used[r] > 0) / len(ach_rules),
        "RPV": rpv,
        "SVR": sum(1 for r in results if r.syntax_ok) / n,
        "ACR": sum(1 for a in ach_alts if alts[a] > 0) / len(ach_alts),
        "OCR": sum(1 for p in ach_pairs if pairs[p] > 0) / len(ach_pairs),
        "XCR": sum(1 for a in ach_other if others[a] > 0) / len(ach_other),
        "TDM": sum(r.tree_depth for r in results) / n,
        "TSM": sum(r.tree_size for r in results) / n,
    }


def group_table(results, u) -> dict:
    kw_used, kw_ok = _sum(results, "kw_used"), _sum(results, "kw_correct")
    out = {}
    for g, kws in SEMANTIC_GROUPS.items():
        kws = [k for k in kws if k in u.keywords]
        used = [k for k in kws if kw_used[k] > 0]
        out[g] = {
            "GCR": len(used) / len(kws) if kws else 0.0,
            "GPV": sum(kw_ok[k] / kw_used[k] for k in used) / len(used) if used else 0.0,
            "missing": [k for k in kws if kw_used[k] == 0],
        }
    return out


def feature_set(r, u, valid_only=False):
    """The covered features of one file, for set-based analyses."""
    kw = r.kw_correct if valid_only else r.kw_used
    rules = r.rule_correct if valid_only else r.rule_used
    feats = {f"kw:{k}" for k, v in kw.items() if v > 0}
    feats |= {f"rule:{k}" for k, v in rules.items() if v > 0}
    feats |= {f"alt:{k}" for k, v in r.exp_alt_used.items() if v > 0 and k != "unknown"}
    feats |= {f"op:{k}" for k, v in r.exp_pair_used.items() if v > 0}
    feats |= {f"x:{k}" for k, v in r.other_alt_used.items() if v > 0}
    return feats


def universe_features(u):
    return ({f"kw:{k}" for k in u.keywords} | {f"rule:{r}" for r in u.achievable_rules}
            | {f"alt:{a}" for a in u.achievable_exp_alternatives} | {f"op:{p}" for p in u.achievable_pairs}
            | {f"x:{a}" for a in u.achievable_other_alternatives})


def greedy_cover(feature_sets: dict):
    """Greedy set cover: the order in which files add new features.
    Returns [(file, n_new, cumulative)], stopping when nothing new is added."""
    remaining = dict(feature_sets)
    covered, order = set(), []
    while remaining:
        best = max(remaining, key=lambda f: (len(remaining[f] - covered), f))
        gain = len(remaining[best] - covered)
        if gain == 0:
            break
        covered |= remaining.pop(best)
        order.append((best, gain, len(covered)))
    return order
