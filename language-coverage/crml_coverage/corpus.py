"""Discovers the CRML test corpus and labels every file with its suite,
group and expected outcome (from the file-name markers of ModelExpectation)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .grammar import ROOT

LANG_SPECS = "submodules/language/src/test/resources/specs"
TEST_MODELS = "submodules/test-resources/src/main/resources/testModels"

# Suites in reporting order: (suite id, path prefix, consuming test classes)
SUITES = [
    ("language-specs", LANG_SPECS,
     "language: dom.specification.Type* (parse, build, link); expectation from file name"),
    ("spec-doc-examples", f"{TEST_MODELS}/spec-doc-examples",
     "compiler: crmlcv2.specification.Type* (selected by name prefix)"),
    ("libraries", f"{TEST_MODELS}/libraries",
     "compiler: LibraryETL / LibraryFORML; language: ctests"),
    ("library-loading", f"{TEST_MODELS}/library-loading",
     "language: LibraryLoadingTest (case folders with expected.constraints)"),
    ("incomplete", f"{TEST_MODELS}/incomplete",
     "language: IncompleteModelTest, PartialDomTest"),
    ("lifting", f"{TEST_MODELS}/lifting", "language/compiler: lifting tests"),
    ("use-cases", f"{TEST_MODELS}/use-cases", "compiler: UseCases"),
    ("modelica-library-examples", f"{TEST_MODELS}/crml-modelica-library-examples",
     "verification models only (no spec test selects them)"),
    ("tutorial-and-examples", "resources", "not a test suite: tutorial and use-case examples (reference)"),
    ("language-misc", "submodules/language/src/test/resources", "debug / simple-parse-test scratch files"),
]

TEST_SUITES = [s for s, _, _ in SUITES if s not in ("tutorial-and-examples", "language-misc")]

SPEC_DOC_PREFIX = re.compile(
    r"^(Boolean|Clock|Event|Integer|Periods|Period|Real|Set|String|Template|Operator|Category|Class|Type|Requirement)")


@dataclass
class TestFile:
    path: str          # repo-relative
    suite: str
    group: str
    expected: str      # valid | syntax-error | semantic-error
    text: str

    @property
    def name(self):
        return os.path.basename(self.path)


def expectation(name: str) -> str:
    if ".syntax-error." in name:
        return "syntax-error"
    if ".semantic-error." in name:
        return "semantic-error"
    return "valid"


def _group(suite: str, rel_in_suite: str) -> str:
    parts = rel_in_suite.split("/")
    if suite == "language-specs":
        return parts[0]
    if suite == "spec-doc-examples":
        if len(parts) > 1:
            return parts[0]
        m = SPEC_DOC_PREFIX.match(parts[0])
        return m.group(1) if m else "other"
    if suite in ("libraries", "library-loading", "use-cases", "incomplete", "modelica-library-examples"):
        return parts[0] if len(parts) > 1 else "(root)"
    if suite == "tutorial-and-examples":
        return parts[0]
    return parts[0] if len(parts) > 1 else "(root)"


def discover() -> list[TestFile]:
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in ("build", ".git", ".gradle", "language-coverage", "node_modules")]
        for fn in filenames:
            if not fn.endswith(".crml") or ".disabled" in fn:
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), ROOT).replace(os.sep, "/")
            for suite, prefix, _ in SUITES:
                if rel.startswith(prefix + "/"):
                    group = _group(suite, rel[len(prefix) + 1:])
                    with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                    files.append(TestFile(rel, suite, group, expectation(fn), text))
                    break
    files.sort(key=lambda f: ([s for s, _, _ in SUITES].index(f.suite), f.path))
    return files
