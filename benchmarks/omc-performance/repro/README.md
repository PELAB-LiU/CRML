# Minimal reproduction: slow script-variable reads in omc 1.28

A self-contained package that confirms the issue described in
[../BUG-REPORT.md](../BUG-REPORT.md) and can be used as a pass/fail test for a
fixed omc. It needs no CRML build, no Modelica Standard Library, no C compiler
and no simulation: only an `omc` binary, bash, coreutils and awk.

```bash
./run-repro.sh omc
```

```bash
./run-repro.sh /path/to/omc --some-omc-flag
```

The first argument is the omc command; any further arguments are passed to omc.
`ROUNDS` (default 3) sets how often each script runs; the median is used.
`OUT` sets the output directory (default `results/<label of the command>`).
On an affected omc one run takes about 1.5 minutes, on an unaffected one a few
seconds. The exit status is 0 only if every test passes.

## The tests

Every timed test is a pair of scripts that differ in one thing only, so omc's
start-up time and machine speed cancel out. The limits are about 10× below
what an affected 1.28 build shows and well above what 1.27.2 shows.

| test | scripts | what it checks | pass if |
|---|---|---|---|
| T1 | `t1_scalar_read` vs `t1_scalar_control` | fixed cost of reading a script variable: 500 reads of the scalar `k` vs the same loop without a read | extra time per read < 0.5 ms |
| T2 | `t2_read_large` vs `t2_read_small` | cost that grows with the variable's size: 100 reads of `large[1, 1]` (2 × 10000) vs `small[1, 1]` (2 × 1); both scripts create both arrays | extra time per read < 0.5 ms |
| T3 | `t3_crml_pattern` vs `t3_crml_control` | the loop the CRML verification harness generates (`Signals.java`), on a real result file with 502 samples, vs only reading the file | extra time per sample < 2 ms, and output byte-identical to `expected/t3_crml_pattern.out` |
| T4 | `t4_name_side_effect` | a script variable named `ReproLib`, like the dummy library in `data/lib`: reading it must give its value (4) and must not load the library | `x = 4`, no class loaded, no message |
| T5 | `t5_class_autoload` | guard for a fix: a real class reference `ReproLib.c` still loads the library automatically, as 1.28 does by default | `y = 1` |
| T6 | `t6_identification` | guard for a fix: names still resolve to script variables: a variable named like a class that *is* loaded, a loop iterator, an array element | `a = 4, s = 6, b = 20`, no message |

T1 isolates the library auto-load attempt that 1.28 makes on every read; T2
isolates the conversion of the whole value back into an expression that is
instantiated, typed and evaluated again. T3 is the combined effect on the real
use case. T4 is a behavioural side effect of the same code path. T5 and T6 are
not part of the bug: T5 is the 1.28 feature that the auto-load serves, and
guards against a "fix" that simply disables auto-loading; T6 guards against a
fix that stops finding script variables. 1.27.2 does not have the T5 feature,
so T5 fails there by design.

`expected/t3_crml_pattern.out` was produced by omc 1.27.2; all tested versions
and configurations print exactly the same bytes.

## Results on the reference machine

RESULTS_TABLE

Per-run times, output hashes and the full output of every run are in
`results/<configuration>/` (`runs.tsv`, `summary.txt`, `environment.txt`,
`outputs/`). The configurations run are listed in `results/configs.txt`.

## What a fixed omc should show

All six tests pass. In particular:
- **T1 and T2 pass** only if neither the auto-load attempt nor the whole-value
  conversion happens on each read. `--loadMissingLibraries=false` alone makes T1
  and T4 pass but not T2 and T3, and it makes T5 fail.
- **T3 output is unchanged**, so the fix does not change what scripts print.
- **T5 still passes**, so class references still load missing libraries.
- **T6 still passes**, so script variables are still found, including one named
  like a loaded class.

## Files

| path | content |
|---|---|
| `run-repro.sh` | runner: runs every script `ROUNDS` times in random order, evaluates T1–T6 |
| `tests/*.mos` | the nine scripts; each starts with a comment saying what it does |
| `data/TemplateOr_verif_ref.mat` | a real result file from the CRML verification suite (TemplateOr reference, 502 samples) |
| `data/lib/ReproLib/package.mo` | dummy library; only its name matters |
| `expected/t3_crml_pattern.out` | expected output of T3 |
| `results/` | the runs listed above |
