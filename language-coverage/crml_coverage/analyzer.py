"""Per-file syntactic analysis, ported from the SLE 2026 artifact
(core/analysis_lib.py, languages/*/visitors/SyntacticAnalisisVisitor.py).

For each file an error-tolerant parse is run. Every rule node is counted as
*used*; it is *correct* if no lexer/parser error falls in its token span
(the artifact's definition). Keywords are the literal tokens that are direct
children of a rule node, each counted once. On top of that this module
records the CRML-specific alternative and operator-in-context usage."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener
from antlr4.Lexer import Lexer
from antlr4.tree.Tree import TerminalNode, ErrorNode
from antlr4.ParserRuleContext import ParserRuleContext

from .grammar import EXCLUDED_KEYWORDS, OTHER_ALTERNATIVES


class ErrorTolerantErrorListener(ErrorListener):
    def __init__(self):
        super().__init__()
        self.errors = []

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        tok_index = getattr(offendingSymbol, "tokenIndex", None)
        stage = "lexer" if isinstance(recognizer, Lexer) else "parser"
        self.errors.append({"stage": stage, "line": line, "column": column,
                            "token_index": tok_index, "msg": msg})


@dataclass
class FileResult:
    errors: list
    kw_used: Counter = field(default_factory=Counter)
    kw_correct: Counter = field(default_factory=Counter)
    rule_used: Counter = field(default_factory=Counter)
    rule_correct: Counter = field(default_factory=Counter)
    exp_alt_used: Counter = field(default_factory=Counter)
    exp_alt_correct: Counter = field(default_factory=Counter)
    exp_pair_used: Counter = field(default_factory=Counter)
    other_alt_used: Counter = field(default_factory=Counter)
    error_rules: Counter = field(default_factory=Counter)   # innermost rule holding each error
    error_rule_types: Counter = field(default_factory=Counter)  # (rule, ANTLR error type)
    kw_regex: Counter = field(default_factory=Counter)      # paper 2.2.1: upper bound
    kw_lexer: Counter = field(default_factory=Counter)      # paper 2.2.1: token-aware, bail-out on lexer error
    tree_depth: int = 0
    tree_size: int = 0

    @property
    def syntax_ok(self):
        return not self.errors

    @property
    def rule_validity(self):
        """The artifact's per-example 'accuracy': correct / used rule nodes."""
        total = sum(self.rule_used.values())
        return sum(self.rule_correct.values()) / total if total else 0.0


class Analyzer:
    def __init__(self, lexer_cls, parser_cls, universe):
        self.lexer_cls = lexer_cls
        self.parser_cls = parser_cls
        self.u = universe
        self.literal_of_type = {}
        for ttype, name in enumerate(parser_cls.literalNames):
            if name != "<INVALID>":
                self.literal_of_type[ttype] = name[1:-1]
        self.keywords = set(universe.keywords)

    def analyze(self, code: str) -> FileResult:
        listener = ErrorTolerantErrorListener()
        lexer = self.lexer_cls(InputStream(code))
        lexer.removeErrorListeners()
        lexer.addErrorListener(listener)
        stream = CommonTokenStream(lexer)
        parser = self.parser_cls(stream)
        parser.removeErrorListeners()
        parser.addErrorListener(listener)
        tree = parser.definition()

        res = FileResult(errors=listener.errors)
        self._counted_all, self._counted_ok = set(), set()
        self._walk(tree, parser, res)
        res.tree_depth, res.tree_size = self._depth_size(tree)
        self._attribute_errors(tree, parser, res)
        self._extractors(code, res)
        return res

    # -- paper 2.2.1: keyword frequency bounds ---------------------------------

    _STRING = re.compile(r'"(?:\\.|[^"\\])*"')

    def _extractors(self, code, res: FileResult):
        """Regex (upper bound: no token awareness, comments included) and
        lexer (tokens, bail-out: zero if the lexer reports an error). The
        parser bound is kw_used of files without any error (bail-out)."""
        stripped = self._STRING.sub(" ", code)
        kws = sorted(self.keywords, key=len, reverse=True)
        alpha = [k for k in kws if k[0].isalpha()]
        sym = [k for k in kws if not k[0].isalpha()]
        pattern = "|".join([r"(?<![A-Za-z0-9_])" + re.escape(k) + r"(?![A-Za-z0-9_])" for k in alpha]
                           + [re.escape(k) for k in sym])
        res.kw_regex.update(re.findall(pattern, stripped))
        if any(e["stage"] == "lexer" for e in res.errors):
            return
        lexer = self.lexer_cls(InputStream(code))
        lexer.removeErrorListeners()
        for tok in lexer.getAllTokens():
            kw = self.literal_of_type.get(tok.type)
            if kw is not None and kw in self.keywords:
                res.kw_lexer[kw] += 1

    # -- traversal ---------------------------------------------------------

    def _node_errors(self, node, errors):
        start = getattr(node.start, "tokenIndex", None) if node.start is not None else None
        stop = getattr(node.stop, "tokenIndex", None) if node.stop is not None else None
        if start is None or stop is None:
            return []
        return [e for e in errors if e["token_index"] is not None and start <= e["token_index"] <= stop]

    def _walk(self, node, parser, res: FileResult):
        stack = [node]
        while stack:
            n = stack.pop()
            if not isinstance(n, ParserRuleContext):
                continue
            rule = parser.ruleNames[n.getRuleIndex()]
            has_err = bool(self._node_errors(n, res.errors))
            res.rule_used[rule] += 1
            if not has_err:
                res.rule_correct[rule] += 1

            if rule == "exp":
                alt = classify_exp(n, parser)
                res.exp_alt_used[alt] += 1
                if not has_err:
                    res.exp_alt_correct[alt] += 1
                op = exp_operator(n)
                if op is not None:
                    res.exp_pair_used[f"{alt}({op})"] += 1
            elif rule in OTHER_ALTERNATIVES:
                for alt in classify_other(rule, n, parser):
                    res.other_alt_used[f"{rule}:{alt}"] += 1

            for child in n.children or []:
                if isinstance(child, TerminalNode):
                    tok = child.getSymbol()
                    kw = self.literal_of_type.get(tok.type)
                    if kw is None or kw in EXCLUDED_KEYWORDS or isinstance(child, ErrorNode):
                        continue
                    tid = tok.tokenIndex if tok.tokenIndex >= 0 else id(child)
                    if tid not in self._counted_all:
                        self._counted_all.add(tid)
                        res.kw_used[kw] += 1
                    if not has_err and tid not in self._counted_ok:
                        self._counted_ok.add(tid)
                        res.kw_correct[kw] += 1
                else:
                    stack.append(child)

    @staticmethod
    def _depth_size(tree):
        max_depth, size = 0, 0
        stack = [(tree, 1)]
        while stack:
            n, d = stack.pop()
            size += 1
            max_depth = max(max_depth, d)
            if isinstance(n, ParserRuleContext):
                for c in n.children or []:
                    stack.append((c, d + 1))
        return max_depth, size

    def _attribute_errors(self, tree, parser, res: FileResult):
        """Innermost rule whose span holds each parser error: shows which
        constructs the negative (syntax-error) tests exercise."""
        for err in res.errors:
            ti = err["token_index"]
            etype = antlr_error_type(err["msg"], err["stage"])
            if ti is None:
                res.error_rules["<lexer>"] += 1
                res.error_rule_types[("<lexer>", etype)] += 1
                continue
            best, n = None, tree
            while n is not None:
                best = n
                nxt = None
                for c in n.children or []:
                    if isinstance(c, ParserRuleContext) and c.start is not None and c.stop is not None \
                            and c.start.tokenIndex <= ti <= c.stop.tokenIndex:
                        nxt = c
                        break
                n = nxt
            rname = parser.ruleNames[best.getRuleIndex()]
            res.error_rules[rname] += 1
            res.error_rule_types[(rname, etype)] += 1


def antlr_error_type(msg: str, stage: str) -> str:
    """Generic ANTLR error type, as in the artifact's error analysis."""
    if stage == "lexer":
        return "token recognition error"
    for t in ("extraneous input", "mismatched input", "no viable alternative", "missing"):
        if msg.startswith(t):
            return t
    return "other"


# -- alternative classification ---------------------------------------------

def _first(node):
    return node.children[0] if node.children else None


def _ctx_name(x):
    return type(x).__name__.replace("Context", "").lower() if isinstance(x, ParserRuleContext) else None


_EXP_PRIMARY = {
    "sub_exp": "sub_exp", "constant": "constant", "sum": "sum", "trim": "trim",
    "period_op": "period_op", "constructor": "constructor", "id": "id",
    "when_exp": "when_exp", "integrate": "integrate",
    "crml_component_reference": "component_reference", "if_exp": "if_exp",
    "set_def": "set_def", "duration": "duration",
}

_OP_LABELS = [("uop0", "postfix_start_end"), ("uop1", "unary_sign_par"), ("uop2", "unary_trig"),
              ("uop3", "unary_exp_log_card"), ("uop4", "unary_not_tick"), ("aggrop", "aggregator"),
              ("bop0", "power"), ("bop1", "multiplicative"), ("bop2", "additive"),
              ("bop3", "additive_dup"), ("bop4", "relational"), ("bop5", "logical"),
              ("bop6", "at"), ("bop8", "union"), ("bop7", "filter")]


def classify_exp(ctx, parser) -> str:
    if getattr(ctx, "keyword", None) is not None:
        lhs, rhs = getattr(ctx, "lhs", None), getattr(ctx, "rhs", None)
        if lhs is not None and rhs is not None:
            return "user_infix"
        if lhs is not None:
            return "user_postfix"
        return "user_prefix"
    if getattr(ctx, "p1", None) is not None:
        return "proj"
    if getattr(ctx, "collection", None) is not None:
        return "element_of"
    if getattr(ctx, "head", None) is not None:
        return "constructor_with_value"
    for label, alt in _OP_LABELS:
        if getattr(ctx, label, None) is not None:
            return alt
    c0 = _first(ctx)
    name = _ctx_name(c0)
    if name in _EXP_PRIMARY:
        return _EXP_PRIMARY[name]
    if isinstance(c0, TerminalNode):
        t = c0.getText()
        return {"element": "element_kw", "terminate": "terminate", "evaluate": "evaluate"}.get(t, "unknown")
    return "unknown"


def exp_operator(ctx):
    for label, _ in _OP_LABELS:
        tok = getattr(ctx, label, None)
        if tok is not None:
            return tok.text
    return None


def _has_terminal(node, text):
    return any(isinstance(c, TerminalNode) and c.getText() == text for c in node.children or [])


def _has_child(node, ctxname):
    return any(_ctx_name(c) == ctxname for c in node.children or [])


def classify_other(rule, n, parser):
    c0 = _first(n)
    if rule in ("dependency", "element_def", "template_parameter", "operator_def", "operator_parameter"):
        name = type(n).__name__.replace("Context", "")
        return [name] if name in OTHER_ALTERNATIVES[rule] else []
    if rule == "class_var_def":
        if isinstance(c0, TerminalNode):
            return [c0.getText()] if c0.getText() in ("alias", "forbid") else []
        nm = _ctx_name(c0)
        return [nm] if nm in ("var_def", "comment", "uninstantiated_def") else []
    if rule == "constant":
        nm = _ctx_name(c0)
        return [nm] if nm in ("boolean_value", "string", "number", "time") else []
    if rule == "subscript":
        return [":"] if isinstance(c0, TerminalNode) else ["exp"]
    if rule == "var_def":
        if _has_child(n, "arg_list"):
            return ["with_arg_list"]
        if _has_terminal(n, "external"):
            return ["is_external"]
        if _has_child(n, "exp"):
            return ["is_exp"]
        return ["declaration_only"]
    if rule == "type":
        builtin = _has_child(n, "builtin_type")
        isset = getattr(n, "isset", None) is not None
        return [("builtin" if builtin else "user") + ("_set" if isset else "")]
    if rule == "op":
        nm = _ctx_name(c0)
        return [nm] if nm in ("builtin_op", "user_keyword") else []
    if rule == "uninstantiated_def":
        return ["structure_typed"] if _has_child(n, "structure_type") else ["typed"]
    if rule == "class_def":
        tags = []
        if getattr(n, "partial", None) is not None:
            tags.append("partial")
        if _has_child(n, "extension"):
            tags.append("with_extension")
        return tags or ["plain"]
    if rule == "type_def":
        tags = []
        if getattr(n, "partial", None) is not None:
            tags.append("partial")
        if _has_terminal(n, "extends"):
            tags.append("extends")
        if _has_terminal(n, "{"):
            tags.append("with_body")
        return tags or ["plain"]
    return []
