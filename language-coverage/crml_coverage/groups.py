"""Semantic keyword groups for CRML, the counterpart of the artifact's manual
`semantic_groups.json` per language. Used for Group Coverage Ratio (GCR) and
Group Parse Validity (GPV). Built from the CRML specification v1.2 chapters
(types, operators, periods/clocks, sets, templates/operators/categories).
A keyword may belong to several groups (e.g. 'union')."""

SEMANTIC_GROUPS = {
    "definitionKinds": ["model", "package", "library"],
    "dependencies": ["union", "flatten"],
    "declarations": ["is", "constant", "fixed", "parameter", "external", "="],
    "classesAndTypes": ["class", "type", "partial", "extends", "alias", "forbid", "new"],
    "builtinTypes": ["Integer", "Real", "Boolean", "String", "Clock", "Set", "Period", "Periods",
                     "Event", "Requirement"],
    "fourValuedBooleans": ["true", "false", "undecided", "undefined"],
    "userOperators": ["Operator", "Template", "Category", "apply", "on"],
    "arithmetic": ["+", "-", "*", "/", "mod", "^"],
    "relational": ["<", "<=", ">=", ">", "==", "<>"],
    "logical": ["and", "or", "not"],
    "mathFunctions": ["cos", "acos", "sin", "asin", "exp", "log", "log10"],
    "clocksAndEvents": ["tick", "card", "at", "filter", "time"],
    "periods": ["[", "]", "start", "end", "proj", "trim", "duration", "integrate", "on"],
    "sets": ["sum", "element", "union", "card", "."],
    "control": ["if", "then", "else", "when", "evaluate", "terminate", "par"],
    "builtinOpOnly": ["with", "master", "pre"],
    "subscripts": [":"],
}
