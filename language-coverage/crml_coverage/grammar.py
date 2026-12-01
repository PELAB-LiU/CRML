"""The coverage universe of CRML, derived from the unmodified grammar.

Following the SLE 2026 artifact ("How much does an LLM know about my
programming language?", Zenodo 10.5281/zenodo.19862156), the universe has

* keywords  - the quoted literals of the grammar (``'is'``, ``'when'``, ``'+'`` ...),
* rules     - the parser rules.

As a CRML-specific extension (the ``exp`` rule alone holds ~40 alternatives,
so rule coverage says little about expressions) it also has

* alternatives        - the alternatives of ``exp`` and of the other rules with
                        several alternatives,
* operator-in-context - (alternative, operator) pairs, e.g. ``unary(-)`` versus
                        ``additive(-)``, which keyword coverage conflates.

The ATN of the generated parser is used to find rules that no input can ever
produce (dead or unreachable), so a coverage ceiling can be reported instead
of pretending that 100 % is achievable.
"""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
from dataclasses import dataclass, field

from antlr4.atn.ATNState import RuleStopState
from antlr4.atn.Transition import (AtomTransition, NotSetTransition, RangeTransition,
                                   RuleTransition, SetTransition, WildcardTransition)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
GRAMMAR = os.path.join(ROOT, "submodules", "language", "src", "main", "antlr", "crml",
                       "language", "grammar", "crml.g4")
GEN_DIR = os.path.join(ROOT, "language-coverage", "build", "gen")

# Pure punctuation, excluded from the keyword universe as in the artifact's
# OCL setup (which excludes ',', ';', '{', '}' ...). They carry no meaning of
# their own; the constructs they delimit are measured by rule coverage.
EXCLUDED_KEYWORDS = {";", ",", "(", ")", "{", "}"}

# Tokens the parser can never receive: hidden-channel tokens and the implicit
# ITERATOR token that has no lexer rule.
HIDDEN_OR_UNPRODUCIBLE = {"WS", "LINE_COMMENT", "ML_COMMENT", "ITERATOR"}


def generate_parser(antlr_jar: str) -> None:
    """Generates the Python parser from the unmodified crml.g4 (idempotent)."""
    os.makedirs(GEN_DIR, exist_ok=True)
    target = os.path.join(GEN_DIR, "crmlParser.py")
    if os.path.exists(target) and os.path.getmtime(target) >= os.path.getmtime(GRAMMAR):
        return
    subprocess.run(["java", "-jar", antlr_jar, "-Dlanguage=Python3", "-visitor", "-no-listener",
                    "-Xexact-output-dir", "-o", GEN_DIR, GRAMMAR], check=True)


def load_generated():
    if GEN_DIR not in sys.path:
        sys.path.insert(0, GEN_DIR)
    lexer = importlib.import_module("crmlLexer").crmlLexer
    parser = importlib.import_module("crmlParser").crmlParser
    return lexer, parser


# --------------------------------------------------------------------------
# Alternatives
# --------------------------------------------------------------------------

# exp alternatives, in grammar order: (id, description, operator label or None)
EXP_ALTERNATIVES = [
    ("sub_exp", "( e )", None),
    ("constant", "literal / time", None),
    ("sum", "sum(e, e, ...)", None),
    ("trim", "trim e on e", None),
    ("proj", "e proj (opt) e", None),
    ("period_op", "[e, e] period literal", None),
    ("element_of", "e.element", None),
    ("postfix_start_end", "e start | e end", "uop0"),
    ("constructor_with_value", "new T e", None),
    ("constructor", "new T (args)?", None),
    ("unary_sign_par", "- e | + e | par e", "uop1"),
    ("unary_trig", "cos/acos/sin/asin e", "uop2"),
    ("unary_exp_log_card", "exp/log/log10/card e", "uop3"),
    ("unary_not_tick", "not e | tick e", "uop4"),
    ("aggregator", "and/or/+/-/* e (set aggregation)", "aggrop"),
    ("power", "e ^ e", "bop0"),
    ("multiplicative", "e * / mod e", "bop1"),
    ("additive", "e + - e", "bop2"),
    ("additive_dup", "e + - e (duplicate of additive)", "bop3"),
    ("relational", "e < <= >= > == <> e", "bop4"),
    ("logical", "e and/or e", "bop5"),
    ("at", "e at e", "bop6"),
    ("union", "e union e", "bop8"),
    ("filter", "e filter e", "bop7"),
    ("user_prefix", "'kw' e", None),
    ("user_infix", "e 'kw' e", None),
    ("user_postfix", "e 'kw'", None),
    ("id", "identifier", None),
    ("element_kw", "element", None),
    ("terminate", "terminate", None),
    ("when_exp", "when e then e", None),
    ("integrate", "integrate e on e", None),
    ("component_reference", "a.b[i]", None),
    ("if_exp", "if e then e else e", None),
    ("set_def", "{e, ...}", None),
    ("evaluate", "evaluate e", None),
    ("duration", "duration e on e", None),
]

# Operators the grammar lists per labelled exp alternative.
EXP_OPERATORS = {
    "postfix_start_end": ["start", "end"],
    "unary_sign_par": ["-", "+", "par"],
    "unary_trig": ["cos", "acos", "sin", "asin"],
    "unary_exp_log_card": ["exp", "log", "log10", "card"],
    "unary_not_tick": ["not", "tick"],
    "aggregator": ["and", "or", "+", "-", "*"],
    "power": ["^"],
    "multiplicative": ["*", "/", "mod"],
    "additive": ["+", "-"],
    "additive_dup": ["+", "-"],
    "relational": ["<", "<=", ">=", ">", "==", "<>"],
    "logical": ["and", "or"],
    "at": ["at"],
    "union": ["union"],
    "filter": ["filter"],
}

# Alternatives that the grammar defines but ANTLR can never choose, because an
# earlier alternative matches exactly the same input (ANTLR resolves
# ambiguities in favour of the first alternative). Verified empirically by
# probe inputs in tests/probe_shadowing.py.
SHADOWED = {
    ("additive_dup", "+"): "identical to the additive alternative (bop2), which comes first",
    ("additive_dup", "-"): "identical to the additive alternative (bop2), which comes first",
    ("aggregator", "+"): "'+ e' is taken by the unary alternative (uop1), which comes first",
    ("aggregator", "-"): "'- e' is taken by the unary alternative (uop1), which comes first",
}

# Other rules with several alternatives: rule -> list of alternative ids.
OTHER_ALTERNATIVES = {
    "dependency": ["SingleDependency", "DependencySet"],
    "element_def": ["CommentElement", "TemplateElement", "ClassElement", "UninstantiatedElement",
                    "TypeElement", "OperatorElement", "VaraibleElement", "CategoryElement"],
    "template_parameter": ["TemplateParameter", "TemplateKeyword"],
    "operator_def": ["NaturalOperatorDef", "ProgramOperatorDef"],
    "operator_parameter": ["OperatorParameter", "OperatorKeyword"],
    "class_var_def": ["var_def", "alias", "comment", "forbid", "uninstantiated_def"],
    "constant": ["boolean_value", "string", "number", "time"],
    "subscript": [":", "exp"],
    "var_def": ["declaration_only", "with_arg_list", "is_exp", "is_external"],
    "type": ["builtin", "builtin_set", "user", "user_set"],
    "op": ["builtin_op", "user_keyword"],
    "uninstantiated_def": ["typed", "structure_typed"],
    "class_def": ["plain", "partial", "with_extension"],
    "type_def": ["plain", "partial", "extends", "with_body"],
}


@dataclass
class Universe:
    keywords: list                 # literal texts (excluded punctuation removed)
    all_literals: list
    rules: list
    exp_alternatives: list
    exp_operator_pairs: list       # "alt(op)"
    other_alternatives: list       # "rule:alt"
    dead_rules: dict = field(default_factory=dict)       # rule -> reason
    unreachable_rules: dict = field(default_factory=dict)
    shadowed_pairs: dict = field(default_factory=dict)
    dead_alternatives: dict = field(default_factory=dict)
    keyword_only_in: dict = field(default_factory=dict)  # kw -> reason if only reachable in limited spots

    @property
    def achievable_rules(self):
        return [r for r in self.rules if r not in self.dead_rules and r not in self.unreachable_rules]

    @property
    def achievable_pairs(self):
        return [p for p in self.exp_operator_pairs if p not in {f"{a}({o})" for (a, o) in SHADOWED}]

    @property
    def achievable_other_alternatives(self):
        return [a for a in self.other_alternatives if a not in self.dead_alternatives]

    @property
    def achievable_exp_alternatives(self):
        # additive_dup can never be chosen at all
        return [a for a in self.exp_alternatives if a != "additive_dup"]


def _literal(name: str) -> str:
    return name[1:-1] if name.startswith("'") and name.endswith("'") else name


def build_universe(parser_cls) -> Universe:
    lits = [_literal(n) for n in parser_cls.literalNames if n != "<INVALID>"]
    keywords = sorted({k for k in lits if k not in EXCLUDED_KEYWORDS})
    rules = list(parser_cls.ruleNames)
    pairs = [f"{alt}({op})" for alt, ops in EXP_OPERATORS.items() for op in ops]
    others = [f"{r}:{a}" for r, alts in OTHER_ALTERNATIVES.items() for a in alts]
    u = Universe(keywords=keywords, all_literals=lits, rules=rules,
                 exp_alternatives=[a for a, _, _ in EXP_ALTERNATIVES],
                 exp_operator_pairs=pairs, other_alternatives=others)
    _atn_analysis(parser_cls, u)
    u.shadowed_pairs = {f"{a}({o})": why for (a, o), why in SHADOWED.items()}
    u.dead_alternatives = {
        "element_def:CommentElement": "comment needs LINE_COMMENT, which the lexer puts on the hidden channel",
        "class_var_def:comment": "comment needs LINE_COMMENT, which the lexer puts on the hidden channel",
    }
    return u


def _atn_analysis(parser_cls, u: Universe) -> None:
    """Finds dead rules (no derivation from the tokens the parser can receive)
    and rules unreachable from the start rule ``definition``."""
    parser = parser_cls(None)
    atn = parser.atn
    names = parser_cls.symbolicNames
    bad_types = {i for i, n in enumerate(names) if n in HIDDEN_OR_UNPRODUCIBLE}

    def edge_ok(t):
        if isinstance(t, AtomTransition):
            return t.label_ not in bad_types
        if isinstance(t, (RangeTransition, SetTransition, NotSetTransition, WildcardTransition)):
            return True
        return True

    # Fixpoint: a rule is viable if its start state reaches its stop state
    # through good tokens and calls to viable rules.
    viable = set()
    changed = True
    while changed:
        changed = False
        for ri, start in enumerate(atn.ruleToStartState):
            if ri in viable:
                continue
            seen, stack, ok = set(), [start], False
            while stack and not ok:
                s = stack.pop()
                if s.stateNumber in seen:
                    continue
                seen.add(s.stateNumber)
                if isinstance(s, RuleStopState):
                    ok = True
                    break
                for t in s.transitions:
                    if isinstance(t, RuleTransition):
                        if t.target.ruleIndex in viable:
                            stack.append(t.followState)
                    elif t.isEpsilon or edge_ok(t):
                        stack.append(t.target)
            if ok:
                viable.add(ri)
                changed = True

    for ri, r in enumerate(u.rules):
        if ri not in viable:
            u.dead_rules[r] = "every derivation needs a token the parser never receives (hidden channel or no lexer rule)"

    # Reachability from 'definition' through viable paths.
    start_rule = u.rules.index("definition")
    reach, todo = {start_rule}, [start_rule]
    while todo:
        ri = todo.pop()
        seen, stack = set(), [atn.ruleToStartState[ri]]
        while stack:
            s = stack.pop()
            if s.stateNumber in seen:
                continue
            seen.add(s.stateNumber)
            for t in s.transitions:
                if isinstance(t, RuleTransition):
                    tr = t.target.ruleIndex
                    if tr in viable:
                        if tr not in reach:
                            reach.add(tr)
                            todo.append(tr)
                        stack.append(t.followState)
                elif t.isEpsilon or edge_ok(t):
                    stack.append(t.target)
    for ri, r in enumerate(u.rules):
        if ri not in reach and r not in u.dead_rules:
            u.unreachable_rules[r] = "not referenced (transitively) from the start rule 'definition'"
