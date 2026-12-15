# Does the new verification harness avoid the omc 1.28 slowdown?

`elephant` commit `e263965` ("Move away from data comparison in java and use
omc instead") replaces the two per-sample signal scripts of each test case
(`result-signals.mos`, `reference-signals.mos`) with one `verify.mos`. That
script reads each signal once and compares it in a Modelica function of the new
`CRMLVerification.mo`. This file measures whether that change avoids the 1.28
slowdown described in [README.md](README.md), [SOURCE.md](SOURCE.md) and
[BUG-REPORT.md](BUG-REPORT.md).

## Conclusion

**Yes. With the new harness, the regression no longer shows in the suite.**

- **Whole suite:** 1.27.2 3.3 min, 1.28.0 1.9 min, 1.28.0-rust 1.3 min. With
  the old harness: 3.4, 70.4 and 61.4 min.
- **Like for like** (only the omc runs that happened with both versions, so
  that the cases 1.28 stops early do not count): 1.28.0 takes 0.80× the time of
  1.27.2, and 1.28.0-rust 0.52×. With the old harness the same comparison gave
  31.6× and 27.5×.
- **Signal comparison alone:** 68.9 min of signal scripts on 1.28.0 became
  0.2 min of `verify.mos`.
- **Same results.** Every test that exists in both harnesses has the same
  outcome in both, for every version. In the 24 cases that reach `verify.mos`
  in all three versions, every check gets the same verdict (MATCH or DIFFERS)
  in all three.

**The bug is still there, but it now costs seconds.** `verify.mos` itself is
1.80× slower on 1.28.0 than on 1.27.2 (12.1 s against 6.7 s over the suite) and
1.49× on 1.28.0-rust. This remainder is the same per-read library auto-load
attempt:
- Each check reads 8 script variables, so it pays 8 auto-load attempts.
- With `--loadMissingLibraries=false`, the slowest real `verify.mos` takes
  0.28 s on 1.28.0: 2.4× *faster* than 1.27.2 (0.67 s) instead of 1.7× slower
  (1.13 s).

**Passing whole signals to a function is not slow in 1.28.** That was an open
question in the earlier reports. One `CRMLVerification.steps` call on two
2 × 10000 signals takes 1.23 s on 1.28.0 against 3.12 s on 1.27.2.

**Two new observations, not about speed:**
- **`CRMLVerification.trajectory` fails on 1.28** (both builds, both
  settings). `discontinuities` leaves elements of its output `instants` unset,
  which 1.27.2 reports as a warning and 1.28 as an error that stops the script.
  The current suite never calls `trajectory` (all 238 comparisons use `steps`),
  so its results are unaffected. The new unit test
  `ComparisonTest.trajectoriesAreInterpolated` fails on 1.28 for this reason.
- **On 1.27.2, `trajectory` time grows steeply with signal length:** 0.28 s at
  N = 1000 and 17.1 s at N = 10000 (also with `-d=-nfScripting` on 1.28.0).
  Real-valued checks on long signals could be slow there. Not further analysed.

## Whole suite, old and new harness

One run per version and harness, `./gradlew :compiler:verificationTest`, same
timing wrapper as before (`scripts/omc-shim.sh`).

![Suite time by stage](figures/v2_f1_suite_time_by_stage.png)

| | old 1.27.2 | old 1.28.0 | old 1.28.0-rust | new 1.27.2 | new 1.28.0 | new 1.28.0-rust |
|---|---|---|---|---|---|---|
| CRML commit | `cf03172` | `cf03172` | `cf03172`¹ | `e263965` | `e263965` | `e263965` |
| suite wall time | 3.43 min | 70.44 min | 61.36 min | 3.29 min | 1.85 min | 1.28 min |
| summed omc time | 3.19 min | 70.24 min | 61.16 min | 3.03 min | 1.64 min | 1.06 min |
| … of it signal scripts / `verify.mos` | 0.77 min | 68.85 min | 60.40 min | 0.16 min | 0.20 min | 0.17 min |
| longest single omc process | 6.3 s | 263.3 s | 245.0 s | 8.1 s | 2.2 s | 3.2 s |
| omc processes | 416 | 315 | 315 | 320 | 261 | 261 |
| tests passed / failed / skipped | 98 / 97 / 3 | 78 / 120 / 0 | 78 / 120 / 0 | 103 / 97 / 3 | 82 / 121 / 0 | 82 / 121 / 0 |

¹ Recorded as `09de862`, a benchmark-branch commit that changes nothing under
`submodules/` or `.github/` relative to `cf03172`.

**1.28 does less work than 1.27.2**, in both harnesses: 23 cases stop at
`checkModel` on 1.28 (the "`==` on Real operands" error noted in
[README.md](README.md)), so 1.28 runs fewer simulations and comparisons. The
suite totals of 1.28 and 1.27.2 are therefore not directly comparable; the
like-for-like comparison below is.

**Test outcomes.** The new harness has 5 more tests (`ComparisonTest`). Every
other test has the same status in both harnesses, per version
(`data/derived/v2_junit_status.csv`). Of the 5 new tests, all pass on 1.27.2;
on both 1.28 builds `trajectoriesAreInterpolated` fails (see above). That is the
difference between 120 and 121 failures.

## Like for like: the same omc runs with both versions

Only the (case, stage) runs that happened with 1.27.2 and with the 1.28 build,
summed (`data/derived/v2_common_runs.csv`):

| harness | stages | runs | 1.27.2 | 1.28.0 | ratio | 1.28.0-rust | ratio |
|---|---|---|---|---|---|---|---|
| old | all | 315 | 133.4 s | 4214.6 s | **31.6×** | 3669.4 s | **27.5×** |
| old | signal scripts | 38 | 37.1 s | 4131.3 s | 111× | 3624.0 s | 98× |
| old | signal names | 48 | 3.1 s | 12.6 s | 4.1× | 7.9 s | 2.5× |
| old | check + simulate + reference | 229 | 93.3 s | 70.8 s | 0.76× | 37.5 s | 0.40× |
| new | all | 253 | 122.7 s | 97.9 s | **0.80×** | 63.3 s | **0.52×** |
| new | `verify.mos` | 24 | 6.7 s | 12.1 s | 1.80× | 10.0 s | 1.49× |
| new | check + simulate + reference | 229 | 116.0 s | 85.8 s | 0.74× | 53.2 s | 0.46× |

Per case, `verify.mos` on 1.28.0 takes a median 1.6× its 1.27.2 time (at most
2.2×); on 1.28.0-rust a median 1.05×:

![verify.mos per case](figures/v2_f2_verify_paired.png)

## What the remaining `verify.mos` time is

Three real `verify.mos` scripts from the suite (copied with their result files
to `data/v2/cases/`), the script's header alone, and synthetic calls of the
comparison functions, each under six omc configurations, 3 rounds in random
order (`data/v2/configs-runs.tsv`; medians in
`data/derived/v2_configs_summary.csv`):

![verify.mos configurations](figures/v2_f3_verify_configs.png)

| script | 1.27.2 | 1.28.0 | 1.28.0 `--loadMissingLibraries=false` | 1.28.0 `-d=-nfScripting` | 1.28.0-rust | 1.28.0-rust `--loadMissingLibraries=false` |
|---|---|---|---|---|---|---|
| `TemplateOr_no_ext` (20 checks) | 0.67 s | 1.13 s | 0.28 s | 0.53 s | 0.87 s | 0.32 s |
| `Id_no_ext` (8 checks) | 0.27 s | 0.55 s | 0.16 s | 0.27 s | 0.39 s | 0.13 s |
| `DecideOver` (1 check) | 0.11 s | 0.13 s | 0.10 s | 0.09 s | 0.11 s | 0.04 s |
| header only (load library, read names) | 0.07 s | 0.10 s | 0.06 s | 0.09 s | 0.05 s | 0.02 s |
| `steps`, two 2 × 100 signals | 0.08 s | 0.09 s | 0.06 s | 0.09 s | 0.04 s | 0.03 s |
| `steps`, two 2 × 1000 signals | 0.14 s | 0.13 s | 0.12 s | 0.15 s | 0.11 s | 0.10 s |
| `steps`, two 2 × 10000 signals | 3.12 s | 1.23 s | 1.25 s | 2.93 s | 3.18 s | 3.16 s |
| `trajectory`, two 2 × 1000 signals | 0.28 s | fails | fails | 0.29 s | fails | fails |
| `trajectory`, two 2 × 10000 signals | 17.13 s | fails | fails | 16.90 s | fails | fails |

- **The auto-load attempt explains the remainder.** Each check of a
  `verify.mos` reads 8 script variables (`referenceNames`, `resultNames`,
  `resultFile`, `referenceFile`, `actual`, `expected`, `tolerance`, `verdict`;
  counted in the script). For `TemplateOr_no_ext` that is 160 reads. Measured
  today, one read of a scalar costs 4.4–5.8 ms on 1.28.0 and 2.8–3.3 ms on
  1.28.0-rust (repro T1 in `data/v2/repro-today/`, and
  `data/v2/loaded-library-probe/`, which also shows that a loaded library does
  not make a read more expensive). That predicts 0.71–0.92 s and 0.45–0.53 s;
  the measured difference between default and `--loadMissingLibraries=false`
  is 0.85 s and 0.55 s. Any remainder fits the size-dependent part of each read
  (the name lists and signal matrices are copied whole).
- **Large arguments are cheap compared with the comparison.** For N = 10000 a
  call reads two 2 × 10000 matrices; today's repro T2 puts that at
  2 × 85 ms ≈ 0.17 s on 1.28.0, against 1.23 s for the whole script. The 1.28.0
  build evaluates the comparison itself faster than 1.27.2 (1.23 s against
  3.12 s); the Rust build takes as long as 1.27.2 (3.18 s).
- **Output identity.** Every script printed the same output in every
  configuration where it ran (`data/derived/v2_configs_output_identity.csv`).

## Reliability and limits

- **One suite run per version and harness.** The like-for-like ratios compare
  runs of the same day; the old- and new-harness runs are on different days and
  machines.
- **Machine drift between days.** Re-running the old harness with 1.27.2 today
  took 3.86 min (214.7 s of omc time) against 3.43 min (191.3 s) on the earlier
  machine: about 12% slower today (`data/suite-v2/old-harness-1.27.2-today`).
  The improvement measured here (31.6× → 0.80×) is far larger.
- **The size-dependent part of a read depends strongly on the machine.** The
  repro's T2 measured 85 ms per read on 1.28.0 today against 46 ms on the
  earlier machine (164 against 78 ms on 1.28.0-rust), with consistent rounds on
  each day, while the fixed part (T1) changed by about 17% (4.9 against
  4.2 ms). Absolute per-element figures from different days should not be
  compared; the conclusions here use same-day measurements.
- **Single-stage noise.** Between two runs on the same day, the `check` stage of
  1.27.2 differed by up to 20% (53.3 s in the old harness against 64.2 s in the
  new one, the same `check.mos` scripts). Small stage differences, below about
  20%, should not be read as effects.
- **`verify.mos` verdict text** differs in 4 cases between versions, in the
  event times printed after DIFFERS (for example `t=2.50000000050024` against
  `t=2.5`). These come from the simulation results of the different omc
  versions, not from the comparison; the MATCH/DIFFERS verdict per check is the
  same in all 24 cases.
- **5 of the 24 cases** print no verdicts in any version: their reference result
  cannot be read ("Aclass matrix does not have 11 cols"). The same in all
  versions.
- **The real cases in the configuration experiment** use result files from the
  1.28.0-rust suite run; all configurations read the same files.

## Reproduce

From `benchmarks/omc-performance`, with a checkout of `elephant` at `e263965`:

```bash
CRML_REPO=/path/to/elephant-checkout SUITE_OUT=data/suite-v2/1.28.0 scripts/run-suite.sh 1.28.0 /usr/local/bin/omc-1.28.0
```

```bash
python3 scripts/v2/make-v2-variants.py
```

```bash
scripts/source/run-configs.sh data/v2/variants data/v2/variants.txt data/v2/configs.tsv 3 data/v2/configs-runs.tsv
```

```bash
python3 scripts/v2/analyze-v2.py
```

The real-case variants (`data/v2/variants/real_*.mos`) are copies of
`data/v2/cases/*/verify.mos` with their paths pointing into `data/v2/cases/`;
`make-v2-variants.py` keeps them in `variants.txt`.

## Files

| path | content |
|---|---|
| `data/suite-v2/<version>/` | **raw**: the new-harness suite runs (same layout as `data/suite/`) |
| `data/suite-v2/old-harness-1.27.2-today/` | **raw**: old harness, 1.27.2, re-run today as a machine-drift anchor |
| `data/derived/v2_suite_totals.csv`, `v2_stage_totals.csv` | totals per harness, version and stage |
| `data/derived/v2_common_runs.csv` | the like-for-like comparison |
| `data/derived/v2_verify_paired.csv` | `verify.mos` per case and version, with its number of checks |
| `data/derived/v2_junit_status.csv` | the status of every test per harness and version |
| `data/v2/CRMLVerification.mo` | the comparison library at `e263965` |
| `data/v2/variants/`, `variants.txt`, `configs.tsv` | the scripts and configurations of the experiment |
| `data/v2/cases/` | three real `verify.mos` scripts with their result files |
| `data/v2/configs-runs.tsv` | **raw**: one row per run of the experiment |
| `data/v2/repro-today/` | **raw**: the reproduction package run today on 1.28.0 and 1.28.0-rust |
| `data/v2/loaded-library-probe/` | **raw**: per-read cost with and without `CRMLVerification` loaded |
| `data/derived/v2_configs_summary.csv`, `v2_configs_output_identity.csv` | medians; output identity |
| `scripts/v2/` | variant generator and analysis |
| `figures/v2_f1_*`, `v2_f2_*`, `v2_f3_*` | the three figures |
