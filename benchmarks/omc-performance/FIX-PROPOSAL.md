# Suggested fix for the elephant verification script (`verify.mos`)

Applies to: CRML `elephant` at `e263965`, the harness that compares signals in omc
([NEW-HARNESS.md](NEW-HARNESS.md)). Patch: [`fix/verify-fix.patch`](fix/verify-fix.patch),
3 files, +37/−14 lines. Apply it from the repository root:

```bash
git apply benchmarks/omc-performance/fix/verify-fix.patch
```

All measurements below come from one machine (4 vCPU, Xeon 2.30 GHz) on 2026-12-16; the
baseline and the fix were run the same day.

## Summary

The patch makes two changes:

1. **`Comparison.java`: checks no longer read script variables.** In omc 1.28 every read of a
   script variable costs milliseconds ([SOURCE.md](SOURCE.md): a library auto-load attempt and
   a copy of the whole value). The checks `e263965` generates make 8 such reads each. The patch
   writes file names and the tolerance as literals, passes the signals straight into the
   comparison call and prints the verdict at once.
2. **`CRMLVerification.mo`: `discontinuities` gives its output a default value.** omc 1.28
   rejects a function output with unassigned elements, so `CRMLVerification.trajectory` failed
   on 1.28 (1.27.2 only warned).

Measured effect, with the same inputs and 3 rounds:

| `verify.mos`, 24 cases, 172 checks | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| unchanged `e263965` | 6.04 s | 10.60 s | 8.14 s |
| with the fix | 4.69 s | 3.05 s | 2.16 s |
| speed-up | 1.29× | 3.48× | 3.77× |

- **Before the fix**, `verify.mos` on 1.28.0 took 1.75× as long as on 1.27.2.
- **With the fix**, 1.28.0 takes 0.65× as long as 1.27.2 (3.05 s against 4.69 s), and 0.50× as
  long as unpatched 1.27.2 (6.04 s).
- **Output is unchanged.** Every `verify.mos` printed the same output with and without the
  fix, in every round and on every omc version: 24 of 24 cases each.
- **One test changes status,** in the right direction: `ComparisonTest.trajectoriesAreInterpolated`
  fails on 1.28.0 and 1.28.0-rust without the fix and passes with it. No other test changes,
  on any version.

![verify.mos time, unchanged vs fix](figures/fix_f1_verify_time.png)

The whole suite gains less, because `verify.mos` is now a small part of it: on 1.28.0,
110.7 s → 103.4 s (single runs, see [below](#whole-suite-single-run-per-variant)). The patch
removes the regression from `verify.mos`. It does not touch the 20 tests that fail only on 1.28
([What it does not fix](#what-it-does-not-fix)).

## Change 1: no script-variable reads in a check

One check as `e263965` generates it (file paths shortened):

```modelica
// b_false
if not CRMLVerification.contains(referenceNames, "b_false") then
  verdict := "NOT_IN_REFERENCE";
elseif not CRMLVerification.contains(resultNames, "b_false") then
  verdict := "MISSING";
else
  actual := readSimulationResult(resultFile, {time, b_false});
  expected := readSimulationResult(referenceFile, {time, b_false});
  verdict := CRMLVerification.steps(actual, expected, tolerance);
end if;
print("@@CHECK 2 " + verdict + "\n");
```

`referenceNames`, `resultNames`, `resultFile`, `referenceFile`, `actual`, `expected`,
`tolerance` and `verdict` are each read once: 8 reads per check that reaches the comparison.
With the patch:

```modelica
// b_false
if not CRMLVerification.contains(readSimulationResultVars("TemplateOr_no_ext_ref.mat"), "b_false") then
  print("@@CHECK 2 NOT_IN_REFERENCE\n");
elseif not CRMLVerification.contains(readSimulationResultVars("TemplateOr_no_ext_res.mat"), "b_false") then
  print("@@CHECK 2 MISSING\n");
else
  print("@@CHECK 2 " + CRMLVerification.steps(readSimulationResult("TemplateOr_no_ext_res.mat", {time, b_false}), readSimulationResult("TemplateOr_no_ext_ref.mat", {time, b_false}), 0.0014) + "\n");
end if;
```

- **No script variable is read inside a check.** Inside a function body (`steps`, `contains`)
  reads are cheap on 1.28 ([NEW-HARNESS.md](NEW-HARNESS.md)). Literal arguments and the
  `{time, b_false}` argument of `readSimulationResult` don't count as script-variable reads.
- **The `@@CHECK` lines and their verdict words are the same**, so `Comparison.java` parses the
  output unchanged.
- **The header still loads the library and reads both files' variable names once.** It stops
  the script when a file can't be read, as before. Only the `tolerance := …` line goes, since
  nothing uses it any more.
- **Each check now reads the variable names from the files** (`readSimulationResultVars`)
  instead of using the stored list. That cost is included in the measurements above.
- **The class Javadoc and `VERIFICATION_README.md`** are updated to show the new form and to
  say why checks avoid variables, so the pattern isn't reintroduced.

## Change 2: default value for the `discontinuities` output

```diff
-    output Real instants[size(points, 2)];
+    output Real instants[size(points, 2)] = fill(0.0, size(points, 2)) "Only the first count are instants; omc 1.28 rejects an output with unset elements";
```

- **Only the first `count` elements were ever assigned.** The callers already read only those,
  so the default value changes no result.
- **On 1.28 the function stopped the script.** omc 1.28.0 and 1.28.0-rust raise an error for
  the unassigned elements; 1.27.2 only warns.
- **The current suite never calls `trajectory`.** All 238 comparisons use `steps`, so suite
  verdicts don't change. The unit test `trajectoriesAreInterpolated` does call it, and is the
  test that now passes on 1.28.

## Evidence

### Repeated, isolated `verify.mos` runs

- **Cases:** the 24 cases that reach `verify.mos` on 1.28. Both variants' `verify.mos` and
  `CRMLVerification.mo` come from the 1.28.0 suite runs.
- **Same inputs:** `Comparison.java` writes absolute paths, so they were rewritten so that both
  variants and all three omc versions read the same result files.
- **Runs:** 3 rounds of every (omc version, variant, case), 432 omc processes, in random order.
- **Script:** [`scripts/fix/bench-verify.py`](scripts/fix/bench-verify.py). Raw data is in
  [`data/suite-fix/repeat/runs.tsv`](data/suite-fix/repeat/runs.tsv), the summary in
  [`summary.csv`](data/suite-fix/repeat/summary.csv).

| | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| unchanged: sum of per-case medians | 6.04 s | 10.60 s | 8.14 s |
| unchanged: fastest / slowest round | 5.99 / 6.17 s | 10.45 / 10.77 s | 8.01 / 8.30 s |
| fix: sum of per-case medians | 4.69 s | 3.05 s | 2.16 s |
| fix: fastest / slowest round | 4.66 / 4.85 s | 3.03 / 3.06 s | 2.16 / 2.17 s |
| per case, fix ÷ unchanged, the 19 cases with checks (median, range) | 0.79 (0.67–0.96) | 0.29 (0.16–0.73) | 0.26 (0.18–0.67) |
| cases with one output in all rounds and both variants | 24 / 24 | 24 / 24 | 24 / 24 |

- **The rounds barely vary:** every round of the fix is faster than every round of the
  unchanged harness, on every version.
- **All 19 cases that run checks are faster with the fix, on every version.**
- **The other 5 cases are a pre-existing failure:** omc can't read their result file
  ("Aclass matrix does not have 11 cols"), the same with and without the fix. They stop in the
  header, which both variants share, and take 0.04–0.09 s; their differences (ratio
  0.94–1.17) are noise at that size.

### Whole suite, single run per variant

`./gradlew :compiler:verificationTest` with the timing shim, run the same day. The fix runs
used `e263965` with the patch applied but not committed, so `run.txt` records `e263965` for
both variants. Analysis: [`scripts/fix/compare-fix.py`](scripts/fix/compare-fix.py); output:
[`data/derived/fix_summary.csv`](data/derived/fix_summary.csv),
[`fix_verify_per_case.csv`](data/derived/fix_verify_per_case.csv) and
[`fix_test_changes.csv`](data/derived/fix_test_changes.csv).

| | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| Gradle wall time, unchanged → fix | 179.9 → 176.5 s | 110.7 → 103.4 s | 64.2 → 60.5 s |
| `verify.mos` summed, unchanged → fix | 8.86 → 6.99 s (39 cases) | 11.22 → 3.41 s (24) | 8.33 → 2.25 s (24) |
| failed tests, unchanged → fix | 97 → 97 | 121 → 120 | 121 → 120 |
| tests that change status | none | `trajectoriesAreInterpolated` failed → passed | the same |
| `verify.log` identical, unchanged vs fix | 39 / 39 | 24 / 24 | 24 / 24 |

- **The `verify.log` comparison** ignores the checkout directory, which appears in omc's
  error messages (`crml-base/` against `crml-fix/`). No other difference exists.
- **1.27.2 has more cases in `verify.mos`:** 15 cases reach it on 1.27.2 but not on 1.28
  (`BecomesTrue`, `Inside`, `CheckOver` and their variants).
- **The work-directory archives** in `data/suite-fix/*/workdirs.tar.gz` are trimmed to the
  files the analysis reads: `verify.mos`, `verify.log`, `CRMLVerification.mo` and the result
  files.

## What it does not fix

- **The omc bug itself.** Any `.mos` script that reads script variables in a loop is still slow
  on 1.28 ([BUG-REPORT.md](BUG-REPORT.md)). The patch only stops the harness from doing that.
- **The 20 tests that fail on 1.28 and pass on 1.27.2.** They fail the same way with and
  without the patch:
  - 18 stop at `checkModel` with "`==` on Real operands is not allowed" at
    `CRMLtoModelica.mo:175`, CRML's Modelica library used by the generated models, not
    `verify.mos`;
  - 2 (`SetUnionOfAnElementWithASet`, `SetUnionOfTwoSets`) fail with "omc stopped without
    reporting an error".
- **The 97 tests that fail on all versions.** They fail on 1.27.2 too, and the patch changes
  none of their results.

## Alternatives considered

- **Running omc with `--loadMissingLibraries=false`.** One flag in `Omc.run`. It removes only
  the fixed cost of a read, not the cost of copying large values, and it depends on an omc
  option rather than on the script. Measured in [NEW-HARNESS.md](NEW-HARNESS.md): the slowest
  real `verify.mos` drops from 1.13 s to 0.28 s on 1.28.0. With the patch it isn't needed.
- **Running omc with `-d=-nfScripting`.** It gives 1.27 speed on 1.28, but OpenModelica
  removed that option on master after the 1.28 branch split ([SOURCE.md](SOURCE.md)), so it
  won't work with the next release.
- **Moving a whole check into one Modelica function in `CRMLVerification`.** Not tried. I
  haven't tested whether `readSimulationResult` can be called inside a Modelica function.

## Limits

- **One machine.** The round sums of the repeated runs vary by at most 4.1%, but other hardware may show
  different absolute times; [NEW-HARNESS.md](NEW-HARNESS.md) found the size-dependent part of
  a read especially machine-sensitive.
- **The whole suite ran once per variant.** The repeated measurements cover `verify.mos` only.
- **The patch targets `e263965`.** It applies cleanly there; `elephant` was still at `e263965`
  on 2026-12-16.

## Files

| path | content |
|---|---|
| `fix/verify-fix.patch` | the patch, against `elephant` `e263965` |
| `scripts/fix/make-fixed-verify.py` | prototype: rewrites an existing `verify.mos` into the fixed form, used to try the idea before changing `Comparison.java` |
| `scripts/fix/bench-verify.py` | repeated, isolated `verify.mos` benchmark, summary and figure |
| `scripts/fix/compare-fix.py` | whole-suite comparison: tests, `verify.log`, `verify.mos` times |
| `data/suite-fix/baseline-<version>/`, `data/suite-fix/<version>/` | suite runs, unchanged and with the fix: `run.txt`, `omc-invocations.tsv`, JUnit XML, Gradle log, trimmed work directories |
| `data/suite-fix/repeat/` | repeated runs: `runs.tsv` (one row per omc process), `summary.csv` |
| `data/derived/fix_*.csv` | derived tables of `compare-fix.py` |
| `figures/fix_f1_verify_time.{png,svg}` | the figure above |
