"""Probes that back the static claims about the grammar made in the report:
which alternative ANTLR actually picks for inputs that two alternatives match,
and that the dead rules are really unreachable from source text.

    python -m tests.probe_grammar   (from language-coverage/)"""
import sys

from antlr4 import CommonTokenStream, InputStream
from antlr4.ParserRuleContext import ParserRuleContext

from crml_coverage import analyzer, grammar

L, P = grammar.load_generated()


def exp_alts(code):
    p = P(CommonTokenStream(L(InputStream(code))))
    p.removeErrorListeners()
    tree = p.definition()
    out = []
    stack = [tree]
    while stack:
        n = stack.pop()
        if isinstance(n, ParserRuleContext):
            if p.ruleNames[n.getRuleIndex()] == "exp":
                out.append((analyzer.classify_exp(n, p), analyzer.exp_operator(n)))
            stack.extend(n.children or [])
    return out, p.getNumberOfSyntaxErrors()


def rules_used(code):
    p = P(CommonTokenStream(L(InputStream(code))))
    p.removeErrorListeners()
    tree = p.definition()
    used, stack = set(), [tree]
    while stack:
        n = stack.pop()
        if isinstance(n, ParserRuleContext):
            used.add(p.ruleNames[n.getRuleIndex()])
            stack.extend(n.children or [])
    return used, p.getNumberOfSyntaxErrors()


CHECKS = []


def check(name):
    def deco(fn):
        CHECKS.append((name, fn))
        return fn
    return deco


@check("a + b is parsed by 'additive' (bop2), never by its duplicate (bop3)")
def _():
    alts, errs = exp_alts("model M is { Real x is a + b - c; };")
    return errs == 0 and ("additive", "+") in alts and not any(a == "additive_dup" for a, _ in alts)


@check("'+ e' / '- e' are parsed by the unary alternative, never as the aggregator")
def _():
    alts, errs = exp_alts("model M is { Real x is + s; Real y is - s; };")
    return errs == 0 and ("unary_sign_par", "+") in alts and ("unary_sign_par", "-") in alts \
        and not any(a == "aggregator" for a, _ in alts)


@check("'and e' / 'or e' / '* e' do reach the aggregator alternative")
def _():
    alts, errs = exp_alts("model M is { Boolean x is and s; Boolean y is or s; Real z is * s; };")
    return errs == 0 and {("aggregator", "and"), ("aggregator", "or"), ("aggregator", "*")} <= set(alts)


@check("a // line comment inside a model never produces the 'comment' rule")
def _():
    used, errs = rules_used("model M is {\n // hello\n Real x is 1;\n};")
    return errs == 0 and "comment" not in used


@check("class bodies parse (the developer guide's 'class bodies do not parse' is outdated)")
def _():
    _, errs = rules_used("model M is { class C is { Real x is 1; }; };")
    return errs == 0


@check("the spec's parameterised type 'type T is (Real q is ...) {...}' does not parse")
def _():
    _, errs = rules_used("model M is { partial type Q is (Real q is r * u) { Real u; }; };")
    return errs > 0


if __name__ == "__main__":
    ok = True
    for name, fn in CHECKS:
        res = fn()
        ok &= res
        print(("PASS " if res else "FAIL ") + name)
    sys.exit(0 if ok else 1)
