# How well do the CRML tests cover the CRML language?

*Language-coverage assessment of the CRML test corpus, branch `elephant-language-coverage`, 2026-12-01.*

## Summary

- **Breadth is good, but this is a syntactic measure.** Taken together, the 463 test files exercise **84 % of the CRML keywords, 86 % of the grammar rules that can be produced at all, 83 % of the alternatives of `exp` and 94 % of the operators in context** (Fig. 1). Measured only on tests that pass the CRML front end, this drops to **77 % of keywords, 65 % of rules and 59 % of the other rule alternatives**. Declarations with `parameter`/`fixed`, `type` definitions, `Category`, `Requirement` and program-style operators are covered only by tests the tooling rejects (Fig. 2).
- **37 language features have no test at all.** These are `when … then`, `sum(…)`, `trim … on`, `evaluate`, `terminate`, the `element` keyword, `par`, `package`, `alias`, `forbid`, array subscripts `a[i]`, `type … extends`, `type … { … }`, class parameters `(x = e)`, the `type`/`class` qualifiers of `parameter` declarations, the `Set` type keyword, `with`/`master`/`pre`, and the aggregator `* e` (Figs. 3–6, Section 4.1).
- **One in five tests that should be valid is not accepted.** Of the 405 tests expected to be valid, **73 (18 %) have syntax errors** and **12 (3 %) fail to build or link**. In most cases the test follows the CRML specification and the grammar has not caught up, so these are not broken tests (Section 4.3). The language-level parse tests do assert these files, but the build sets `ignoreFailures = true`. The DOM and compiler tests *skip* them (`Assumptions.assumeFalse(syntax errors)`), so their semantics are never checked.
- **Negative testing is thin and unchecked.** There are 40 syntax-error tests and 18 semantic-error tests (13 % of the corpus). The syntax-error tests put their errors in only 11 grammar rules, mostly `var_def`, `definition` and `id`. **5 of the 18 semantic-error tests are accepted and translated** (wrong-type constructor arguments, a `Real` literal assigned to an `Integer`, an `Event` literal), and nothing in the test suite asserts the semantic-error label.
- **There is a lot of redundancy.** A greedy selection of **24 of the 463 tests covers every feature the whole corpus covers** (Fig. 8). Only 9 tests cover a feature no other test covers. Most tests are small, focused unit tests (median 21–24 features each), which is good practice; but adding more tests of the same kind will not raise coverage.

## 1. Method

### 1.1 Guiding work and how it was reproduced

The study applies the framework of *"How much does an LLM know about my programming language?"* (SLE 2026, DOI 10.1145/3806383.3815518). The ACM PDF could not be downloaded from this environment: `dl.acm.org` answers automated requests with HTTP 403. The official artifact on Zenodo (record 19862156, `measuring-llm-knowledge.zip`) **was** available. The metrics were ported from its source code (`core/analysis_lib.py`, `core/results_analysis.py`, `languages/ocl/visitors/SyntacticAnalisisVisitor.py`), not from the paper text. The definitions used here are therefore those of the artifact. Its notion of "dataset" becomes "test suite" here. No LLM is involved.

| Metric | Definition (artifact) |
|---|---|
| **KCR** keyword coverage rate | keywords used at least once / keywords of the grammar |
| **KPV** keyword parse validity | mean, over used keywords, of (occurrences in error-free rule nodes / all occurrences) |
| **RCR** rule coverage rate | parser rules used / parser rules |
| **RPV** rule parse validity | mean, over used rules, of (error-free nodes / all nodes) |
| **SVR** syntactic validity ratio | files without lexer/parser errors / files |
| **TDM / TSM** | mean parse-tree depth / size |
| **GCR / GPV** | per semantic keyword group: share of the group's keywords used / mean KPV of the used ones |

An error-tolerant ANTLR parse is used, so files with syntax errors still contribute what the parser recovered. As in the artifact, a rule node counts as *correct* if no lexer or parser error falls in its token span.

### 1.2 CRML-specific extensions

The universe of CRML features is derived from the **unmodified** `submodules/language/src/main/antlr/crml/language/grammar/crml.g4`:

- **86 keywords**: the grammar's 92 literals minus the pure delimiters `; , ( ) { }`.
- **54 parser rules**.

Four extensions were added because `exp` alone holds 37 alternatives, so rule coverage says little about expressions:

| Extension | What it adds |
|---|---|
| **RCR\*** | Rule coverage over the *achievable* rules. An ATN analysis shows that `comment` and `iterator` can never be derived: `LINE_COMMENT` is on the hidden channel and `ITERATOR` has no lexer rule. `external_type` is not reachable from `definition`. That leaves 51 achievable rules. |
| **ACR** | Coverage of the alternatives of `exp`. 36 are achievable; `additive_dup` (`bop3`) duplicates `bop2` and can never be chosen. |
| **OCR** | Operator-in-context coverage: 39 (alternative, operator) pairs such as `unary(-)` vs `additive(-)`, which keyword coverage conflates. `aggregator(+)` and `aggregator(-)` are shadowed by the unary alternative and `additive_dup(±)` by `additive`, so 35 are achievable. |
| **XCR** | Coverage of the 46 alternatives of the other multi-alternative rules (`element_def`, `var_def` forms, `type` with/without set, `class_def`/`type_def` variants, ...); 44 are achievable. |

The shadowing claims are checked by probe inputs in `tests/probe_grammar.py` (all pass). Together these give **252 achievable features** (262 in the raw grammar).

### 1.3 Semantic validity layer

As suggested, the study also checks *semantic* validity, not only syntax. `semantic-harness/SemanticCheck.java` runs the **unmodified** CRML tooling, through its public API only, on every file:

1. `CrmlWorkspace.load/resolve` parses, builds the DOM, links, resolves operator calls and lifting, and checks dependencies.
2. `CrmlWorkspace.validate` applies the CRML validation rules.
3. `OMCv2.translateModel` translates the model to Modelica.

A file is first loaded on its own, as the CLI does. If a dependency is missing, it is reloaded with its folder as library path, as the library-loading tests do. The stage where each file stops is compared with the expectation encoded in its file name (`.correct` / no marker = valid, `.syntax-error`, `.semantic-error`; see `ModelExpectation`).

Two notes on the harness:

- **EMF intrinsic constraints.** EMF's built-in `EObjectValidator` reports 357 "The ID 'b1' … collides" errors in 62 files. Different operators declare parameters with the same name, and EMF treats those names as IDs. Counting these would mark most library tests invalid for a reason unrelated to CRML, so they are recorded separately and excluded from the semantic verdict (Section 5).
- **Parser parity.** The Python ANTLR 4.9 runtime does not build on Python 3.13, so the Python parser uses ANTLR 4.13.2, while the tooling's Java parser uses ANTLR 4.9.2. The two agree on syntax acceptance for **479 of 479 files** (`results/parser_parity.json`).

### 1.4 Corpus

The corpus has 479 `.crml` files. 463 are in the 8 test suites below; the other 16 (tutorial, `resources/use_cases`, debug scratch files) are only used as a reference.

| Suite | Files | Consumed by |
|---|---|---|
| language specs (`language/src/test/resources/specs`) | 162 | `language…specification.*`, `…dom.specification.*` |
| spec-doc examples (`testModels/spec-doc-examples`) | 159 | the same classes plus `compiler…crmlcv2.specification.Type*`, selected by name prefix |
| libraries (ETL_test, FORML_test, …) | 48 | `LibraryETL`, `LibraryFORML`, ctests |
| library loading | 71 | `LibraryLoadingTest` (case folders) |
| incomplete | 11 | `IncompleteModelTest`, `PartialDomTest` |
| lifting | 3 | lifting tests |
| use cases | 7 | `UseCases` |
| Modelica library examples | 2 | no spec test; verification models only |

## 2. Suite-level results

![Fig. 1](figures/fig1_suite_metrics.png)

**Fig. 1** shows, per suite, the paper's metrics on all files (left) and the coverage metrics recomputed on only the expected-valid tests that pass the front end (right). The underlying data is in `results/suite_metrics.csv`, which also has the `expected-valid`, `syntactically-valid` and `translated` tiers.

What the data shows:

- **No single suite covers the language.** The best suite, the spec-doc examples, reaches KCR 0.79 and ACR 0.81. The language specs, which are organised by type, reach only 0.58 and 0.64. Breadth comes from the *union* of suites (ALL TESTS: 0.84 / 0.83).
- **The language specs have the lowest validity of the large suites** (SVR 0.62, KPV 0.82). This is the suite with the most expected-valid files the parser rejects (32 of 124).
- **The use cases are the richest suite and the least valid.** They have the deepest and largest trees (TSM ≈ 1095 nodes) but SVR 0.14, and none passes the front end, so the right panel is empty. The realistic end-to-end models are therefore not usable as tests today.
- **Library loading and incomplete are, by design, about something else** (resolution, partial DOMs), and their language coverage is narrow. This is expected and not a defect.

![Fig. 2](figures/fig2_coverage_tiers.png)

**Fig. 2** follows the whole corpus through the validity tiers. The 37 achievable features no file uses are a pure coverage gap. Every feature used by some file is also used in an error-free node of an expected-valid test, so no feature depends solely on broken code (215 = 215). Restricting to tests that pass the front end loses 28 more features, and restricting to tests translated without error loses another 9. For these 9 features, translation never succeeds: `at`, `duration`, `proj`, and `library` (libraries are not translated on their own).

![Fig. 3](figures/fig3_group_coverage.png)

**Fig. 3** shows Group Coverage Ratio for 17 semantic keyword groups built from the CRML v1.2 specification chapters (`crml_coverage/groups.py`):

- Logical, relational, four-valued Boolean, arithmetic, math function and user-operator keywords are fully covered overall.
- **Control constructs are at 0.43**: `when`, `evaluate`, `terminate` and `par` are never used.
- **Subscripts and the `builtin_op`-only keywords (`with`, `master`, `pre`) are at 0.**
- The **math functions are covered by the spec-doc examples alone**, one file per function. Each of `RealCosine`, `RealAcos`, `RealAsin`, `RealExp`, `RealLogarithm`, `RealBase10Logarithm` and `IntegerModulo` is the only test of its operator.

## 3. Constructs and alternatives

![Fig. 4](figures/fig4_exp_alternatives.png)

**Fig. 4** shows the alternatives of `exp`:

- **Never tested:** `sum(…)`, `trim … on …`, `when … then …`, `evaluate e`, `terminate` and the bare `element` keyword. These six alternatives have no test file at all, so neither the parser, the DOM builder nor the translator is exercised for them.
- **Thinly tested:** `power` (2 files), `duration` (2), `union` as an expression operator (3), `component_reference` (7) and `at` (8). They hang on a handful of spec-doc examples.

![Fig. 5](figures/fig5_rule_usage.png)

**Fig. 5** shows that the never-used rules are:

- the dead or unreachable ones: `comment`, `iterator` and `external_type`;
- `array_subscripts` and `subscript`: no test indexes a component;
- `class_params`: class extension with parameters;
- `structure_type`: `parameter type/class X;`;
- `sum`, `trim` and `when_exp`.

`category`, `category_pair`, `apply_category`, `op` and `builtin_op` are reached only by files that are later rejected (Section 4.3).

![Fig. 6](figures/fig6_operator_usage.png)

**Fig. 6** shows operators in context. All relational, multiplicative and logical operators are tested, but `par e` and the `* e` aggregation are not. `e ^ e` appears in 2 files, `cos`/`acos`/`sin`/`asin` in one file each, and `mod` in one.

## 4. Individual tests and the test oracle

### 4.1 How much each test covers

![Fig. 7](figures/fig7_per_test.png)

**Fig. 7** shows how much each individual test covers:

- A typical test touches **21–24 of the 252 features** (≈ 9 %), with a median keyword coverage of 0.07. Most spec tests are focused unit tests, which is what a specification test suite should look like.
- The libraries, lifting and use-case files are integration-sized (median 48–66 features).
- **Only 9 tests (2 %) cover a feature that no other test covers** (right panel). They are the seven `Real*`/`IntegerModulo` spec-doc examples and two use cases (`PCRoCred.crml`, `CoolingSystem_flattened_simple.crml`). The coverage of these features rests on a single file each, and in the use-case case on a file that does not parse.

The per-test numbers (KCR, RCR, ACR, features, unique features, tree size, semantic stage, first error message) are in `results/per_file.csv`.

### 4.2 Redundancy

![Fig. 8](figures/fig8_cumulative_coverage.png)

**Fig. 8** shows that ordering the tests greedily, most new features first, reaches the corpus's full coverage (215 features) with **24 tests**. In random order, the corpus needs on average several hundred tests to get there. Within suites, 84–90 % of the language-spec, spec-doc, libraries and library-loading tests add no feature over a greedy core of 7–25 tests (`results/suite_redundancy.csv`).

**Caveat:** syntactic redundancy is not semantic redundancy. Two tests with the same constructs can still check different values, types or translation paths. The figure says that *more tests of the same shape will not raise coverage*; it does not say that the redundant tests are useless.

The top of the greedy order is itself revealing (`results/greedy_cover.csv`). The best single file, `use-cases/ICS_educational/Reqs_sri_CRML.crml` (125 features), has a syntax error.

### 4.3 Does the tooling agree with the test labels?

![Fig. 9](figures/fig9_expectation_vs_outcome.png)

**Fig. 9** compares where the unmodified tooling stops with what each file name promises:

| Expected | Files | Agrees | Disagrees |
|---|---|---|---|
| valid | 405 | 320 (232 translated, 57 translated with errors, 31 libraries accepted) | **73 syntax errors, 12 front-end errors** |
| syntax-error | 40 | 39 | 1: `class/class20.syntax-error.crml` parses; `Pump {} pumps;` is a valid set-type declaration in the current grammar |
| semantic-error | 18 | 12 (rejected at build/link) | **5 accepted** (`clock19`, `clock20`, `event17`, `integer6`, `integer9`), 1 syntax error (`type11`) |

The 73 expected-valid tests with syntax errors cluster into a few constructs that the specification (and the tests) use but the grammar does not accept. The first error messages are in `per_file.csv`.

| Construct written by the tests | Files | Example |
|---|---|---|
| parameterised type `type T is (Real q is …) { … }` | 15 | `specs/type/type1–6,8,9`, `class1`, `TypeAlias`, `PartialType`, `Units` |
| bare `tick` as an expression (`tick >= P start`) | 9 | `specs/operator/operator1,4,5,7–10`, `OperatorExample4/5` |
| class instantiation with `=` / `new Pump ()` | 7 | `specs/class/class3–8,16` |
| `Requirement` used as a name | 6 | `TypeRequirement`, `SetOperatorsExample6/8/9`, `ProbabilityExample1` |
| `external` in positions the grammar does not allow | 6 | `CategoryAssociation`, `PCRoCred`, `TwoTanks` |
| `while`, `from`, `estimator`, `Probability` (not in the grammar) | 9 | `PeriodsWhile`, `EventElapsedPhysicalTime`, `Probability*`, `Contract` |
| library header syntax (`'ETL'` as a dependency name, `model` after `library`) | 4 | `FORM-L.crml`, `PressureUnits.crml`, `LibraryImport.crml`, `ETL.crml` |
| other, one or two files each (`tick` as a statement, `[` set literal, `flatten`, unbalanced `)`, …) | 17 | `ClockRank`, `SetConstructors`, `Reqs_sri_CRML`, `CheckAtEnd` |

The 12 expected-valid front-end failures are:

- `DOM_BUILD: Not supported yet: a Category` (5 files);
- unresolved references in FORML/ETL (`AfterBefore`, `EnsureAtEnd`);
- the `Units` dependency of `class21` that no file declares;
- an unresolved `'implies'` call in `incomplete/unfinished_call`, which is labelled valid but intentionally broken;
- the use case `requirements_tank` (`Unable to process value: tankm.level`).

The **5 accepted semantic-error tests** are all type errors:

- `new Clock i` with an `Integer i`;
- `Integer x is -25.8`;
- `Integer x is -28E+3`, whose own comment doubts the label;
- `Event e is true`.

The front end does no type checking. `CRMLValidator` has four rules: operator keyword presence, name conflicts, constructor arguments and partial-class instantiation. The translator reports `INCOMPATIBLE_TYPES` in only one file.

### 4.4 Negative tests

![Fig. 10](figures/fig10_negative_tests.png)

**Fig. 10** shows where the 40 syntax-error tests put their error (innermost rule spanning the error token). It is overwhelmingly `var_def`, `definition` and `id`, i.e. malformed declarations. Only 11 rules have a negative test. None targets operator precedence, period brackets `[a, b[`, `when`/`if` structure, user keywords, templates/operators beyond 2–3 files, or dependency headers.

![Fig. 11](figures/fig11_keyword_tail.png)

**Fig. 11** shows the long tail: 14 keywords are never used and 12 more appear in only 1–2 files. For those 12, the tests do not separate different situations; a single example stands in for each construct.

## 5. Findings about the tooling (reported, not changed)

As instructed, the CRML tooling was not modified. These issues surfaced during the evaluation:

1. **Grammar dead code.**
   - `comment : LINE_COMMENT` can never match, because `LINE_COMMENT` goes to the hidden channel. The `CommentElement` and `class_var_def → comment` alternatives are therefore dead.
   - `iterator` uses an `ITERATOR` token with no lexer rule (ANTLR warning 125).
   - `external_type` is unused.
   - `bop3` duplicates `bop2`.
   - `aggrop` `+`/`-` are shadowed by the unary `uop1`.
2. **Spec vs grammar drift.** The constructs in the Section 4.3 table appear in the specification-derived tests but are rejected by the grammar. The developer guide's note that "`class` bodies … do not parse" is outdated (they parse now). What does not parse is the parameterised `type … is ( … ) { … }` form and `=`-style instantiation.
3. **EMF ID collisions.** `CrmlWorkspace.validate` returns ERROR-level "The ID 'b1' … collides" diagnostics from EMF's `EObjectValidator` for 62 files. Operator parameters with the same name in different operators are reported as ID clashes. Anyone using `validate` as an oracle will see these first.
4. **Tests that are skipped.**
   - `DomSpecificationTest` and `OMCv2SpecificationTest` *skip* models with syntax errors and (DOM) every non-`CORRECT` model ("Semantic validation is not implemented yet").
   - With `ignoreFailures = true`, the failing parse assertions do not fail the build either.
   - The 9 files in `spec-doc-examples/to_be_added_to_spec/` are selected by no test, because `TestResourcesRoot.listFiles` is not recursive.
   - The 2 `crml-modelica-library-examples` files are used by no spec test.

## 6. Blind spots of this evaluation

- **Syntax-shaped coverage only.** Keyword, rule and alternative coverage do not see value ranges (e.g. 4-valued Boolean truth tables), type combinations (`Real` vs `Integer` operands, `Clock` vs `Event`), nesting depth, operator precedence interactions, or which Modelica constructs the translator emits. A test suite can have 100 % OCR and still never check `undecided and false`.
- **The grammar is the yardstick, but the grammar lags the specification.** Constructs the grammar does not know (`while`, `Probability`, parameterised types, …) are not in the universe and cannot count as "missing". The 73 rejected valid tests are the only signal of them. A coverage universe derived from the specification (v1.2 PDF) would be the better reference, but it needs manual curation.
- **Semantic validity is "accepted by the current tooling", not "correct".** The front end has no type checker and only four validation rules, so accepting a file does not prove it is well-typed. Rejection, conversely, may be a tool limitation, such as `Category` not being supported yet. Translation success says nothing about run-time behaviour: the simulation-based verification (`make test-verification`, needs OpenModelica) was not run.
- **The error-tolerant parse inflates coverage of broken files.** Recovered fragments count as "used", as in the paper. The validity tiers in Figs. 1 and 2 are there to bound this. The `error-free` tier applies the per-node check to keywords and rules; the alternative and operator features of those files are counted from the recovered tree.
- **Labels are taken at face value.** `.correct`/no marker is treated as "should be valid". Some files are probably mislabelled (`class20`, `integer9`), and some valid-labelled files are intentionally incomplete (`incomplete/unfinished_call`).
- **Groups and achievability are manual.** The semantic groups, the alternative catalogue and the shadowing list are hand-built from the grammar and the specification. They are encoded in `grammar.py`/`groups.py` and probed, but a different grouping would shift GCR.
- **Paper text not read.** Only the artifact's code was available, so wording or thresholds present only in the paper are not reflected.

## 7. Suggestions

**To close coverage gaps** (each suggestion is a small file, ideally one per construct):

1. **Add positive tests for the 6 untested `exp` alternatives** (`sum`, `trim`, `when … then`, `evaluate`, `terminate`, `element`) and for `par`, `* e` aggregation, `alias`, `forbid`, array subscripts `a[i]` / `a[:]`, `type … extends`, `type … { … }`, class parameters, `parameter type T;`, `package`, and the `Set` keyword. A list is in `results/coverage_gaps.json`, key `never_covered_by_any_test`.
2. **Give every operator a second test** in the language-spec suite. The math functions, `mod`, `^`, `duration`, `union` and `at` currently rest on one spec-doc file each. If that file changes, coverage silently drops.
3. **Make the use cases parse** (6 of 7 fail on syntax), or add smaller derived models. They are the only realistic, deep models (TSM ≈ 1100), and they hold features no other test has.

**To make the existing tests count:**

4. **Decide, per cluster in Section 4.3, whether the grammar or the test is wrong.** Then either extend the grammar or relabel the test (e.g. mark spec constructs not yet supported as `.disabled`, which `ModelExpectation` already supports). This turns 73 silently skipped tests into either passing tests or explicit TODOs.
5. **Assert the expectation markers in the DOM/compiler suites.** `.syntax-error` must fail to parse, and `.semantic-error` must produce a diagnostic. A skipped assumption should not hide a valid-labelled file that no longer parses. Consider `ignoreFailures = false` at least for the parse tests.
6. **Add semantic-error tests by validation rule and by diagnostic kind.** Each `CRMLValidator` rule and each `CrmlDiagnostic.Kind` (e.g. `AMBIGUOUS_REFERENCE`, `DEPENDENCY_CYCLE`, `LIBRARY_DEPENDS_ON_MODEL`, `SELF_REFERENCE`, `INACCESSIBLE_REFERENCE`, `DUPLICATE_DECLARATION`, `LIFTING`) should have at least one negative test outside the library-loading folder. Add type-error tests once a type checker exists; the 5 accepted ones are a ready-made backlog.
7. **Broaden the syntax-error tests** beyond malformed declarations: unbalanced period brackets, a missing `then`/`else`, misplaced user keywords, bad `Operator`/`Template` headers, and invalid dependency headers.
8. **Move or wire up the orphans** (`to_be_added_to_spec/`, `crml-modelica-library-examples/`).

**To keep the suite healthy:**

9. **Run this study in CI** (`language-coverage/run_all.sh`) and fail when a covered feature becomes uncovered, or when a `.correct` file stops parsing. Track KCR/RCR\*/ACR/OCR and the semantically-valid tier over time.
10. **Prefer breadth over volume** when adding tests. The greedy core (24 files) shows where coverage actually comes from. New tests should target the red cells in Figs. 3–6 or new semantic situations (type combinations, 4-valued truth tables), not new shapes of already-covered constructs.

## Reproducing

```bash
pip install -r language-coverage/requirements.txt
```

```bash
./language-coverage/run_all.sh
```

All numbers in this report come from the files in `language-coverage/results/`. Figures are regenerated into `language-coverage/report/figures/`.
