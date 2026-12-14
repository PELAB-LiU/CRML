# Deep dive: why is the signal-reading `.mos` script slow in omc 1.28?

This follows [README.md](README.md); the code responsible is located in [SOURCE.md](SOURCE.md). That report localized the verification
suite's slowdown to the per-sample loop of the signal-reading scripts
(`result-signals.mos` / `reference-signals.mos`). Here, variants of that script
isolate which operation costs the time and whether the input data matters.

Only `.mos` scripts were run against the omc binaries. The OpenModelica source
code was not consulted. The findings describe behaviour, not its internal reason.

## Findings

1. **The cost is in reading an interactive-session variable.**
   - Every time a statement reads a script variable, 1.28.0 spends about
     **4.5 ms** and 1.28.0-rust about **3 ms**. In 1.27.2 a read is below the
     10 ms timer resolution: at most about 0.2 ms, and ≈0 for most scripts.
   - Statements that only use constants cost nothing measurable in any version.
     This covers assignments, `print`, `String(..)`, `String(.., significantDigits = 15)`
     and string `+` (figure D1).
2. **The cost of a read grows with the size of the variable read, not with the
   part of it that is used.**
   - Reading `r[1, 1]` costs 4.4 ms when `r` has 2 elements and 73 ms when it
     has 20,000 (1.28.0). A linear fit gives **3.9 ms + 3.4 µs per element**
     (R² = 0.996).
   - 1.28.0-rust: about 7 µs per element; the per-read cost does not stay
     proportional to size.
   - `size(r, 2)` on the large `r` costs about as much (54 ms), so the cost
     isn't specific to indexing.
   - A large array that exists in the session but is not read costs nothing
     (figure D2).
3. **The cost is the same inside and outside loops, but absent inside a
   Modelica function.** A read costs the same in:
   - a `for` loop: 4.5 ms;
   - a `while` loop: 4.6 ms per read;
   - 300 top-level statements with no loop at all: 4.7 ms;
   - a loop with `echo(true)`: 5.2 ms.

   The same loop inside a Modelica function, called once from the script, costs
   0.03 ms per iteration in every version (figure D3).
4. **These two findings account for the real script.**
   - The real loop body reads `r` (2 × 502) twice and the loop variable `i`
     twice.
   - The cost of each read, taken from findings 1–2, predicts **24.0 ms per
     iteration** for 1.28.0. Measured: 24.1–25.4 ms, a predicted/measured ratio of
     0.95–1.00.
   - For 1.28.0-rust it predicts 19.1 ms; measured 20.2–21.2 ms, a ratio of
     0.90–0.94.
   - This is the same per-sample cost found across the whole suite: 23.2 ms per
     sample for 1.28.0 (README).
5. **Input data: the content does not matter; the size does.** On the real loop
   body over 2 × 502 values, the data's origin makes no difference: 25.0 ms
   (result file), 25.4 ms (`fill`), 24.1 ms (`linspace`). With more samples per
   signal:
   - the loop has more iterations;
   - **and** each iteration reads a larger `r`, so each iteration costs more.

   With a fixed-size variable, time is linear in the iteration count (figure D5).
   The faster-than-linear growth seen earlier (README, figure 6) came from `r`
   growing with n in that test.
6. **Ruled out**, each by direct measurement:

   | candidate cause | evidence (1.28.0; 1.28.0-rust behaves alike) |
   |---|---|
   | `readSimulationResult` / the result file | Reads only, without the loops: 0.05–0.07 s for 1–6 signals (figure D6). |
   | `print` | `print` of a constant: 0.00 ms per iteration. |
   | `String()`, `significantDigits = 15`, string concatenation | On constants: 0.00 ms per iteration. |
   | the `for` construct itself | `j := 1` in a loop: 0.00 ms; reads cost the same without a loop. |
   | `echo` | `echo(true)` 5.2 vs `echo(false)` 4.5 ms per read. |
   | number of variables in the session | 1000 extra variables: 4.5 vs 4.4 ms per read. |
   | libraries loaded | Modelica Standard Library 4.0.0 loaded: 3.9 vs 4.4 ms per read. |
   | big arrays merely existing | 2 × 10000 array present, not read: 4.7 ms per read of a scalar. |
   | values or origin of the data | Result file, `fill`, `linspace`: 25.0 / 25.4 / 24.1 ms per iteration. |
   | element type | All types are slow at 2 × 5000: Real 38, Integer 25, Boolean 27, String 28 ms per read. Real costs somewhat more in 1.28.0. |
   | slowdown that builds up during a run | Scalar read at n = 150…1200: 5.1–5.4 ms per iteration, flat. |

## Data

From `data/deep/derived/deep_summary.csv`. All values are medians of 3 runs, in
ms per iteration or read, net of the matching baseline.

| what is measured | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| loop body with constants only (4 variants) | 0.07–0.17 | 0.00 | 0.00 |
| 1 read of a scalar (`j := i`, `print(String(i))`, `print(String(k))`) | 0.00–0.17 | 4.7–5.3 | 2.8–3.3 |
| 2 reads | 0.20 | 10.9 | 6.5 |
| 4 reads (`j := i+i+i+i`; `print(String(i)+…)`) | 0.10–0.23 | 18.5–18.9 | 11.4 |
| read `r[1,1]`, r = 2 × 1 / 2 × 100 / 2 × 1000 | ≤ 0.13 | 4.4 / 5.6 / 9.9 | 3.4 / 3.9 / 10.7 |
| read `r[1,1]`, r = 2 × 5000 / 2 × 10000 | ≤ 0.23 | 34.6 / 73.1 | 50.7 / 149.8 |
| `size(r, 2)`, r = 2 × 10000 | 0.20 | 54.0 | 58.6 |
| read a scalar, 2 × 10000 array present but not read | 0.03 | 4.7 | 2.9 |
| same loop inside a Modelica function | 0.03 | 0.03 | 0.03 |
| real body, 2 × 502 data | 0.18–0.26 | 24.1–25.4 | 20.2–21.2 |

Fit of the cost of one read against the elements of the variable read (6 sizes),
from `deep_read_cost_vs_size_fit.csv`:

| | fixed part | per element | R² |
|---|---|---|---|
| 1.28.0 | 3.9 ms | 3.4 µs | 0.996 |
| 1.28.0-rust | (−0.9 ms) | 7.1 µs | 0.970 |

For 1.28.0-rust a straight line fits less well: from 2 × 5000 to 2 × 10000 the
cost triples rather than doubles. 1.27.2 has no measurable trend, because all its
values are at the timer resolution.

Real scripts, wall time in seconds (figure D6):

| script (signals × samples) | 1.27.2 | 1.28.0 | 1.28.0-rust | reads only, no loop (1.27.2 / 1.28.0 / rust) |
|---|---|---|---|---|
| TemplateOr reference (1 × 502) | 0.15 | 12.7 | 10.7 | 0.06 / 0.05 / 0.02 |
| FromUntil_no_ext result (2 × ~518) | 0.26 | 31.4 | 22.3 | 0.05 / 0.06 / 0.02 |
| DecideOver_no_ext result (6 × ~509) | 0.61 | 75.0 | 65.6 | 0.07 / 0.06 / 0.02 |

![D1](figures/deep_d1_loop_body.png)
![D2](figures/deep_d2_read_cost_vs_size.png)
![D3](figures/deep_d3_context.png)
![D4](figures/deep_d4_other_factors.png)
![D5](figures/deep_d5_scaling.png)
![D6](figures/deep_d6_real_scripts.png)

## Reliability and fact checks

- **Same output everywhere.** Each of the 53 scripts produced byte-identical
  output (SHA-256) in all 9 runs: 3 versions × 3 rounds. All 477 runs printed the
  end marker with no error. The variants only change *how fast* omc gets there,
  never *what* it computes. See `deep_output_identity.csv`.
- **Repetition and order.** 3 rounds; each round runs all 159 (script, version)
  pairs in a new random order. For 1.28 scripts that take over 1 s, the median
  coefficient of variation is 9.1% and the maximum 24.8% (`type_Integer_2x5000`).
  The differences from 1.27.2 are at least 20× wherever a variable is read, so
  this variation cannot account for them.
- **Internal consistency.** Three independent measurements agree within 10%:
  - the per-read cost of findings 1–2, used to predict the real loop body;
  - the measured real body (finding 4);
  - the per-sample cost of the full suite run.

  The scaling series give the same per-read cost at every n (figure D5).
- **Baselines.**
  - Per-iteration costs subtract the median `startup` run (0.02–0.06 s). For
    scripts with extra set-up they subtract a matching set-up-only run instead:
    function defined, 1000 variables defined, or MSL loaded.
  - The set-up itself is cheap in 1.28: creating `r = fill(0.5, 2, 10000)` takes
    0.06 s.
- **Representative inputs.** Three real scripts and their result files were
  taken unchanged from the 1.27.2 suite run (`data/inputs/real/`). They cover 1,
  2 and 6 signals, Boolean and Real signals, and result and reference files.
  Every signal in the suite has 502–530 samples (README data), the same range
  as these three.

## Limitations

- **Process-level timing.** Everything is timed per omc process with
  `/usr/bin/time` (10 ms resolution). The 1.27.2 per-iteration values are at
  that resolution and only show "≈0".
- **Only three runs per script.** The randomized order guards against drift; it
  does not replace more repetitions.
- **One machine** (4 vCPU Xeon, cloud container), as in the README.
- **Behaviour, not mechanism.** The fact that cost grows with the size of the
  variable read is consistent with omc handling the whole value on each access.
  This was not verified against the source code, by request.
- **The function result is about the loop inside a function, not about the
  call.** It shows that the loop in a function is fast. It does not show
  whether the call itself costs time in proportion to its argument size. Here
  the arguments were scalars.

## Additional observations (not needed for the findings)

- **1.28.0-rust's memory grows with the reads.** Peak memory grows with the
  number and size of the reads: 1.9 GB for 300 reads of a 2 × 10000 array, and
  1.9 GB for the 6-signal real script. 1.28.0 stays under 100 MB and 1.27.2
  under 60 MB.
- **Defining many top-level variables is faster in 1.28.** Running 1000
  top-level assignments of constants took 1.8 s in 1.27.2 and 0.09–0.10 s in
  1.28.0 and 1.28.0-rust.

## Reproduce

```bash
python3 benchmarks/omc-performance/scripts/deep/make-deep-variants.py "$PWD/benchmarks/omc-performance/data/deep/variants" benchmarks/omc-performance/data/inputs/real 300
```
```bash
benchmarks/omc-performance/scripts/micro/run-micro.sh "$PWD/benchmarks/omc-performance/data/deep/variants" 3 "$PWD/benchmarks/omc-performance/data/deep/deep.tsv" 1.27.2 1.28.0 1.28.0-rust
```
```bash
python3 benchmarks/omc-performance/scripts/deep/analyze-deep.py
```

## Files

| path | content |
|---|---|
| `data/deep/variants/*.mos`, `variants.tsv` | the 53 scripts, with what each changes (group, factor, iterations, reads per iteration) |
| `data/deep/deep.tsv` | **raw**: one row per run (round, version, script, wall, user, sys, max RSS, exit, ok, output hash) |
| `data/deep/outputs/<version>/` | output of each script's last run |
| `data/deep/derived/*.csv` | summary per script and version, size fit, prediction check, output identity |
| `data/inputs/real/` | the three real scripts and their result files |
| `figures/deep_d*.svg/png` | figures D1–D6 |
