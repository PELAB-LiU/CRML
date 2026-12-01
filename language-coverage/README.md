# CRML language coverage of the test corpus

Measures how much of the CRML language the test files exercise, per test and
per suite, and whether the unmodified CRML tooling agrees with each test's
expected outcome. The method ports the metrics of the SLE 2026 artifact
*"How much does an LLM know about my programming language?"*
(Delgado, Burgueño, Clarisó, SLE 2026, DOI 10.1145/3806383.3815518;
artifact Zenodo 10.5281/zenodo.19862156) to CRML and adds alternative-level and
semantic-validity measures.

**Report:** [report/REPORT.md](report/REPORT.md)

Nothing outside this directory is modified. The grammar is read as is, and the
Java harness only calls the public API of the built CRML modules.

## Layout

| Path | Content |
|---|---|
| `crml_coverage/grammar.py` | coverage universe from `crml.g4`: keywords, rules, `exp` alternatives, operators in context; ATN analysis of dead/unreachable rules |
| `crml_coverage/corpus.py` | discovers the `.crml` files, assigns suites and expected outcomes (file-name markers) |
| `crml_coverage/analyzer.py` | error-tolerant parse of one file; usage and validity per keyword, rule and alternative |
| `crml_coverage/metrics.py` | KCR, KPV, RCR, RPV, SVR, TDM, TSM, GCR, GPV (paper) and RCR\*, ACR, OCR, XCR (extensions); greedy set cover |
| `crml_coverage/groups.py` | semantic keyword groups |
| `crml_coverage/main.py` | runs everything, writes `results/` |
| `crml_coverage/figures.py` | writes `report/figures/` |
| `semantic-harness/` | `SemanticCheck.java` (front end, validation, translation per file) and a Gradle init script that prints the classpath |
| `tests/probe_grammar.py` | probes backing the grammar claims (shadowed alternatives, dead rules) |
| `results/` | all data behind the report (CSV/JSON) |

## Running

```bash
pip install -r language-coverage/requirements.txt
```

```bash
./language-coverage/run_all.sh
```

Needs Java 11+, Python 3.10+, and network access to Maven Central the first time
(ANTLR 4.13.2 tool jar and the Gradle dependencies).

## Main result files

- `results/per_file.csv`: one row per file: coverage, unique features, semantic stage, verdict against the label, first error
- `results/suite_metrics.csv`: per suite and validity tier (`all`, `expected-valid`, `syntactically-valid`, `semantically-valid`, `translated`)
- `results/coverage_gaps.json`: features no test covers, and features covered only by rejected tests
- `results/*_usage.csv`: feature × suite matrices (uses and number of files)
- `results/keyword_extractors.csv`: KCR by extractor (regex / lexer / error-tolerant / bail-out parser, paper §2.2.1)
- `results/rule_priority_matrix.csv`: ANTLR errors by rule and error type, unexpected vs intended (paper §2.3.3)
- `results/semantic.jsonl`: raw output of the Java harness
