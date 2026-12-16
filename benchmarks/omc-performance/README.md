# omc 1.27.2 vs 1.28.0 vs 1.28.0-rust: where does the verification suite's time go?

Benchmark of `./gradlew :compiler:verificationTest` (CRML branch `elephant`,
commit `cf03172`) with three OpenModelica compilers. All numbers come from the
raw data in `data/`. The scripts in `scripts/` regenerate every table and figure.

Follow-ups: [DEEP-DIVE.md](DEEP-DIVE.md) isolates the slow operation inside the script; [SOURCE.md](SOURCE.md) locates it in the OpenModelica source; [BUG-REPORT.md](BUG-REPORT.md) is the bug report, with a minimal reproduction and regression test in [repro/](repro/README.md). [NEW-HARNESS.md](NEW-HARNESS.md) measures the newer harness (`elephant` `e263965`, comparison in `verify.mos`): it no longer shows the regression. [FIX-PROPOSAL.md](FIX-PROPOSAL.md) suggests a patch for that harness's `verify.mos` that avoids the slow script-variable reads, with measurements.

Scope: this localizes **where** the time goes. It does not explain **why** inside
OpenModelica, and it proposes no fix.

## Conclusion

1. **Almost all of the extra time is in two of the seven kinds of omc scripts the
   harness runs: the signal-reading scripts `result-signals.mos` and
   `reference-signals.mos`.** They take 98.0% of all omc time with 1.28.0 and
   98.8% with 1.28.0-rust, against 24.0% with 1.27.2.
2. **Inside those scripts, the time is in the `.mos` `for` loop that prints each
   sample.** Neither omc start-up nor `readSimulationResult` accounts for it.
   - On a real script from the suite, all 8 `readSimulationResult` calls without
     the loop take 0.06 s (1.28.0) and 0.02 s (1.28.0-rust).
   - The same script with its loop takes 105 s and 82 s. It takes 0.9 s with
     1.27.2.
3. **The cost is per loop iteration, and it shows even when the loop body is
   trivial.** At 500 iterations, an iteration costs:

   | loop body | 1.27.2 | 1.28.0 | 1.28.0-rust |
   |---|---|---|---|
   | `j := i` | ~0 ms | 5.4 ms | 3.3 ms |
   | `x := r[1, i]` | 0.08 ms | 12.0 ms | 11.1 ms |
   | the real body `print(String(..) + " " + String(..))` | 0.2 ms | 24.0 ms | 20.2 ms |
   | `print("constant")` | 0.12 ms | ~0 ms | ~0 ms |

   - `print("constant")` is not slower in 1.28.0.
   - Above 500 iterations, time grows faster than linearly in both 1.28
     builds: from n = 500 to 1000, `loop_full` goes from 12.0 s to 34.0 s, about
     2.8× for 2× the iterations.
4. **Nothing else got slower in a way that matters.**
   - simulate, checkModel and the reference-interval script are as fast or
     faster in 1.28.x: the 277 paired non-signal scripts sum to 96.3 s in 1.27.2,
     83.4 s in 1.28.0 and 45.4 s in 1.28.0-rust.
   - Gradle and the Java side take 12–15 s in every version.
   - The names scripts (`*-names.mos`) are also slower in 1.28 for some cases
     (up to about 14×, from 0.08 s to 1.2 s). They are a `for` loop over
     variable names too, but they total only 8–13 s.
5. **The reported 7 → 55 min is consistent in direction, not in size.** This
   machine measured 3.4 → 70.4 min (1.28.0) and 3.4 → 61.4 min (1.28.0-rust).
   - Both 1.28 builds skip 28 of the 66 signal scripts, because 23 test cases
     now fail at `checkModel` (see *Fact checks*). The 1.28 totals here
     therefore *understate* what the full workload would cost.
   - The different machine and the unknown omc build on the reporting machine
     can explain the gap in factor. This was not tested.

![Suite time by stage](figures/fig1_suite_time_by_stage.png)

## Key data

### Whole suite: one run per version

From `data/derived/suite_summary.csv` and `suite_stage_totals.csv`.

| | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| Gradle wall time | 205.9 s (3.4 min) | 4226.3 s (70.4 min) | 3681.8 s (61.4 min) |
| omc processes | 416 | 315 | 315 |
| sum of omc wall time | 191.2 s | 4214.6 s | 3669.4 s |
| └ `result-signals.mos` | 22.7 s (33 runs) | 2036.1 s (19 runs) | 1822.7 s (19 runs) |
| └ `reference-signals.mos` | 23.3 s (33 runs) | 2095.2 s (19 runs) | 1801.2 s (19 runs) |
| └ `simulate.mos` | 84.7 s (66) | 30.5 s (42) | 22.8 s (42) |
| └ `check.mos` | 50.7 s (163) | 38.7 s (163) | 14.1 s (163) |
| └ names + reference interval | 9.9 s | 14.2 s | 8.5 s |
| outside omc (Gradle, Java) | 14.7 s | 11.7 s | 12.4 s |
| omc processes killed by the 300 s timeout | 0 | 0 | 0 |
| JUnit tests passed / failed / skipped | 98 / 97 / 3 | 78 / 120 / 0 | 78 / 120 / 0 |

### Same script, both versions (paired)

From `suite_paired_invocations.csv`; figure 2. These are the 38 signal scripts
that ran in every version, matched by case, stage and occurrence:

| | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| sum of the 38 paired signal scripts | 37.1 s | 4131.3 s (111×) | 3624.0 s (98×) |
| sum of the 277 paired other scripts | 96.3 s | 83.4 s | 45.4 s |

![Paired invocations](figures/fig2_paired_invocations.png)

### Time scales with the number of samples printed

From `signals_linear_fit.csv`; figure 3. The fit is per script, and the number of
samples is counted from that version's own output.

| | scripts | ms per sample | Pearson r |
|---|---|---|---|
| 1.27.2 | 66 | 0.21 | 0.993 |
| 1.28.0 | 38 | 23.2 | 0.996 |
| 1.28.0-rust | 38 | 21.4 | 0.989 |

![Time vs samples](figures/fig3_signals_time_vs_iterations.png)

### Micro-benchmarks: the real script taken apart

From `micro_summary.csv`. 3 rounds; each round runs all 69 (script, version)
pairs in a new random order. The real script is
`data/inputs/CteFalse_no_ext-result-signals.mos` (8 signals × 502 samples), run
against the result file `data/inputs/CteFalse_no_ext_res.mat` from the suite.

| script | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| `startup.mos` (start omc, print, exit) | 0.06 s | 0.06 s | 0.02 s |
| `read8.mos` (the 8 `readSimulationResult` calls only) | 0.08 s | 0.06 s | 0.02 s |
| `harness8.mos` (the real script, unchanged) | 0.90 s | 105.3 s | 81.9 s |

Values are medians of 3 runs. Min–max ranges are in the CSV and figure 4.

![Script parts](figures/fig4_micro_script_parts.png)
![Loop bodies](figures/fig5_micro_loop_bodies.png)
![Scaling](figures/fig6_micro_scaling.png)

## Fact checks and reliability

| check | result | data |
|---|---|---|
| Same inputs in all versions? | Yes. All 20,388 generated `.mo` files and all 314 `.mos` scripts that ran in both versions are byte-identical. The Java translation does not depend on omc. | `factcheck_same_inputs.csv` |
| Do the slow scripts do more work in 1.28? | No. The 38 paired signal scripts print 173,024 samples in 1.27.2 and 172,992 in each 1.28 build. 33 of 38 print exactly the same count; 96% of the printed lines are textually identical. | `factcheck_signal_outputs.csv` |
| Is the output of the micro-benchmark scripts the same across versions and runs? | Yes. Each of the 23 scripts produced one identical output (SHA-256) across all 9 runs (3 versions × 3 rounds), with no error text. | `micro_output_identity.csv`, `data/micro/outputs/` |
| Why do 1.28.x run fewer omc processes (315 vs 416)? | 23 of 162 test cases stop after `check.mos` in 1.28.x and reach every stage in 1.27.2. Their check log reports `CRMLtoModelica.mo:175 ... == on Real operands is not allowed in non-function contexts` as an **Error**; 1.27.2 reports the same line as a **Warning**. This removes 28 signal scripts (38,175 samples) from the 1.28 runs. | `factcheck_stages_reached.csv`, the `check.log` files in `workdirs.tar.gz` |
| Any timeouts that would cap the measured time? | None in any version: 0 omc processes killed at 300 s. The longest single process was 263 s. | `suite_invocations_all.csv` (`status`) |
| CPU-bound or waiting? | CPU-bound. Signal scripts' user CPU / wall = 1.10 (1.28.0) and 0.96 (1.28.0-rust). Micro `harness8`: 114.7 s user for 105.3 s wall. | `suite_invocations_all.csv`, `micro_all.csv` |
| Repeatable, suite level? | Two independent 1.28.0-rust runs, compared over the 263 invocations both reached: the signal-script sums differ by 1.7% (2530 vs 2574 s). The median per-script difference is 10% (max 35%). | `retest_1.28.0-rust_*.csv`, `data/suite-retest/` |
| Repeatable, micro level? | The coefficient of variation of the 3 runs is ≤ 18% for every 1.28 script that runs over 1 s. `harness8`: 3.4% (1.28.0), 14.8% (1.28.0-rust). The effect is 90–120×, far beyond the noise. | `micro_summary.csv` |
| Order or drift bias? | Micro runs are interleaved in random order per round. The suite runs were sequential: 1.27.2 first, then 1.28.0, then 1.28.0-rust. | `micro_all.csv` (`round`) |
| Did the tooling skew the timings? | Not measured separately. The wrapper adds one bash and one `/usr/bin/time` per omc process. Its overhead is included in the micro `startup.mos` time, 0.02–0.06 s per process, which is negligible next to an effect of 100+ s per script. The omc time the wrapper records also accounts for almost all of the Gradle wall time (191.2 of 205.9 s, 4214.6 of 4226.3 s, 3669.4 of 3681.8 s), so no large cost is hidden outside it. | `suite_summary.csv`, `micro_summary.csv` |
| How close are the slow scripts to the harness's 300 s timeout? | Close. The longest single omc process took 263.3 s (1.28.0) and 245.0 s (1.28.0-rust), against 6.3 s for 1.27.2. On a slower machine these scripts could hit the timeout and be killed. | `suite_invocations_all.csv` |

### Other observation, not needed for the conclusion

1.28.0-rust's peak memory grows with the loop length in these scripts:
- The micro `loop_full` script peaks at 362 MB for n = 500 and 1.26 GB for
  n = 1000.
- `harness8` peaks at 2.5 GB.
- In the suite, the signal scripts' median peak is 2.5 GB and the maximum is
  6.1 GB.

1.27.2 and 1.28.0 stay at about 60 MB.

## Limitations

- **One machine:** 4 vCPU Intel Xeon @ 2.3 GHz, 15 GB RAM, a cloud container.
  This is not the machine the 7 → 55 min report came from, and absolute times
  will differ.
- **One full suite run per version.** The retest covers only 1.28.0-rust, and
  only the 263 invocations its aborted first run reached. The micro-benchmarks
  have 3 rounds.
- **Timer resolution:** `/usr/bin/time` has 10 ms resolution. The 1.27.2
  per-iteration costs (≤ 0.25 ms) and the `print("constant")` rows are near that
  resolution and only show "small".
- **No in-process profiling.** omc scripting has no `timerTick`/`timerTock` here,
  so every number is for a whole omc process. The split inside a script comes
  from running cut-down variants of it.
- **The "1.28.0" builds are pre-releases.** No final 1.28.0 existed at the time.
  - 1.28.0 = `v1.28.0-dev.beta.1.19+ge970447` (apt `stable`).
  - 1.28.0-rust = `v1.28.0-dev.2214+g86199a88e7.rust` (build.openmodelica.org/omc/rust).
  - 1.27.2 = `OpenModelica 1.27.2` (apt `release`).
- **Different repo commits.** The 1.28.0-rust suite ran with the repo at a later
  commit of this branch. `git diff cf03172 09de862 -- . ':!benchmarks'` is empty,
  so the code under test is the same.

## Method

1. **Timing every omc process (`scripts/omc-shim.sh`).** A wrapper named `omc`
   is put first on `PATH`; `OMCUtil.locateOMC()` finds omc on `PATH`. It runs the
   real omc under `/usr/bin/time` and appends one TSV row per process: script,
   working dir, start/end, wall, user, sys, max RSS, exit code, and whether the
   harness killed it. The harness's own 300 s timeout is kept.
2. **Full suite per version (`scripts/run-suite.sh <label> <omc>`).**
   - Before the run: `./gradlew --stop`, precompile the test classes, and wipe
     earlier outputs.
   - The run: `./gradlew --max-workers=1 :compiler:verificationTest`, with
     `maxParallelForks=1` as configured.
   - Kept: the Gradle log, the JUnit XMLs, and the generated working
     directories. `scripts/slim-workdirs.sh` keeps only the `.mo`, `.mos`, `.log`,
     `.mat` and `.crml` files.
3. **Micro-benchmarks** (`scripts/micro/make-variants.py`,
   `scripts/micro/run-micro.sh`).
   - Variants of one real signal script: unchanged, without the loops, start-up
     only, and synthetic loops (`r := fill(0.123456789012345, 2, n)`, with n =
     125/250/500/1000) whose body is cut down step by step.
   - Each round runs every (variant, version) pair in a new random order.
   - Every run's output is hashed, and a run counts only if it printed its end
     marker with no error after it.
4. **Analysis.**
   - `scripts/analyze.py` writes `data/derived/*.csv` and `figures/*`.
   - `scripts/factcheck.py` writes `data/derived/factcheck_*.csv`.

The signal scripts are generated by
`submodules/compiler/src/test/java/.../verification/engine/verification/Signals.java`,
lines 50–54: one `readSimulationResult` per signal, then
`for i in 1:size(r, 2) loop print(String(r[1, i], significantDigits = 15) + " " + String(r[2, i], significantDigits = 15) + "\n"); end for;`.

To reproduce, from the repo root with `omc-1.27.2`, `omc-1.28.0` and
`omc-1.28.0-rust` on `PATH`:

```bash
benchmarks/omc-performance/scripts/run-suite.sh 1.27.2 /usr/local/bin/omc-1.27.2
```
```bash
benchmarks/omc-performance/scripts/slim-workdirs.sh 1.27.2
```
```bash
benchmarks/omc-performance/scripts/micro/run-micro.sh "$PWD/benchmarks/omc-performance/data/micro/variants" 3 "$PWD/benchmarks/omc-performance/data/micro/micro.tsv" 1.27.2 1.28.0 1.28.0-rust
```
```bash
python3 benchmarks/omc-performance/scripts/factcheck.py && python3 benchmarks/omc-performance/scripts/analyze.py
```

Repeat the first two commands with the labels `1.28.0` and `1.28.0-rust`.
`make-variants.py` rewrites the result-file path to an absolute path, so
regenerate the variants after moving the repo:

```bash
python3 benchmarks/omc-performance/scripts/micro/make-variants.py benchmarks/omc-performance/data/micro/variants benchmarks/omc-performance/data/inputs/CteFalse_no_ext_res.mat benchmarks/omc-performance/data/inputs/CteFalse_no_ext-result-signals.mos 125 250 500 1000
```

## Files

| path | content |
|---|---|
| `data/suite/<version>/omc-invocations.tsv` | **raw**: one row per omc process of the suite run |
| `data/suite/<version>/run.txt`, `gradle.log`, `junit/` | **raw**: run metadata, Gradle output, JUnit results |
| `data/suite/<version>/workdirs.tar.gz` | **raw**: generated models, omc scripts and logs, result files |
| `data/suite-retest/1.28.0-rust-aborted/` | **raw**: the first, aborted 1.28.0-rust run (263 invocations), used for the retest |
| `data/micro/micro.tsv` | **raw**: one row per micro-benchmark run |
| `data/micro/variants/`, `data/micro/outputs/` | micro scripts; the output of each script's last run |
| `data/inputs/` | the real signal script and result file the micro-benchmarks use |
| `data/derived/*.csv` | tables computed from the raw data |
| `figures/*.svg`, `figures/*.png` | figures 1–6 |
| `scripts/` | everything used to produce the above |
| `BUG-REPORT.md` | bug report for OpenModelica, with the minimal reproduction and code locations |
| `repro/` | self-contained reproduction and regression test (`run-repro.sh`), with results for 7 configurations |
| `figures/repro_r1_tests.*`, `scripts/repro/summarize-repro.py` | figure and summary of the reproduction runs |
| `NEW-HARNESS.md`, `data/suite-v2/`, `data/v2/`, `scripts/v2/`, `figures/v2_*` | the newer harness: suite runs, experiment, analysis and figures |
| `FIX-PROPOSAL.md`, `fix/`, `data/suite-fix/`, `scripts/fix/`, `figures/fix_*` | suggested `verify.mos` fix: patch, suite runs, repeated runs, analysis and figure |
