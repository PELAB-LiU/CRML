# Bug report: reading a script variable in a `.mos` script is very slow in omc 1.28

**Component:** OMCompiler, new-frontend script evaluation (`NFInteractive`, `NFInst.instScriptCref`)
**Type:** performance regression (plus one behavioural side effect)
**Affected:** 1.28.0 (`maintenance/v1.28` at `e970447`), 1.28.0-rust (`86199a88e7`); by source inspection also `master` at `2216b5b9` (2026-12-14)
**Not affected:** 1.27.2
**Reproduction package:** [repro/](repro/README.md)

## Summary

In omc 1.28, every time a `.mos` statement reads a script variable, omc

1. **tries to auto-load a library with the variable's name** (directory listings,
   library metadata, package-manager resolution), which costs a fixed ~2.5–4 ms per
   read; and
2. **converts the variable's whole value back into a Modelica expression and
   instantiates, types and evaluates it again**, even when only one element is
   used (`r[1, i]`), which costs ~2–3.5 µs per element of the variable per read.

The results are correct, but a loop that reads elements of an array becomes
O(n²) and two orders of magnitude slower than in 1.27.2. As a side effect, a
script variable whose name matches an installed library makes omc load that
library.

## Minimal reproduction

No model, library or simulation is needed:

```modelica
// fixed cost per read: 500 reads of a scalar
k := 1;
for j in 1:500 loop x := k; end for;
```

```modelica
// size-dependent cost per read: 100 reads of one element of a 2 x 10000 array
large := fill(1.0, 2, 10000);
for j in 1:100 loop x := large[1, 1]; end for;
```

```modelica
// side effect: a variable named like a library on the MODELICAPATH loads it
ReproLib := 3;
x := ReproLib + 1;   // x = 4, but also "Automatically loaded package ReproLib ... due to usage."
```

The package in [repro/](repro/README.md) wraps these (and the real use case
below) into paired scripts with controls, a runner and pass/fail limits:

```bash
cd repro && ./run-repro.sh omc
```

Median of 3 runs on a 4-vCPU Linux x86_64 machine
(`repro/results/*/summary.txt`):

| configuration | T1 ms/read | T2 extra ms/read | T3 ms/sample | T1 | T2 | T3 | T4 | T5 (guard) | T6 (guard) |
|---|---|---|---|---|---|---|---|---|---|
| `omc-1.27.2` | -0.054 | -0.070 | 0.163 | PASS | PASS | PASS | PASS | FAIL | PASS |
| `omc-1.28.0` | 4.202 | 45.630 | 21.578 | FAIL | FAIL | FAIL | FAIL | PASS | PASS |
| `omc-1.28.0-rust` | 2.512 | 78.410 | 17.932 | FAIL | FAIL | FAIL | FAIL | PASS | PASS |
| `omc-1.28.0 --loadMissingLibraries=false` | 0.004 | 45.430 | 4.289 | PASS | FAIL | FAIL | PASS | FAIL | PASS |
| `omc-1.28.0 -d=-nfScripting` | -0.044 | -0.010 | 0.171 | PASS | PASS | PASS | PASS | FAIL | PASS |
| `omc-1.28.0-rust --loadMissingLibraries=false` | -0.002 | 107.590 | 7.878 | PASS | FAIL | FAIL | PASS | FAIL | PASS |
| `omc-1.28.0-rust -d=-nfScripting` | -0.054 | 0.080 | 0.388 | PASS | PASS | PASS | PASS | FAIL | PASS |

Limits: T1 < 0.5 ms, T2 < 0.5 ms, T3 < 2 ms. Times are medians of 3 rounds; values near zero or below it are timing noise.

![Reproduction results](figures/repro_r1_tests.png)

T1 isolates cause (1): `--loadMissingLibraries=false` removes it completely
(4.2 ms → ≈0) without changing T2. T2 isolates cause (2) (45.6 ms per read of
a 2 × 10000 array, about 2.3 µs per element). T5 and T6 are guards for a fix,
not symptoms: T5 fails wherever class auto-loading is absent, including
1.27.2.

## Impact on a real project

The CRML compiler's verification suite generates, for each test, `.mos` scripts
that print every sample of a simulation result:

```modelica
r := readSimulationResult("...mat", {time, sig});
for i in 1:size(r, 2) loop
  print(String(r[1, i], significantDigits = 15) + " " + String(r[2, i], significantDigits = 15) + "\n");
end for;
```

Each sample reads `r` twice and the loop variable `i` twice.

| | 1.27.2 | 1.28.0 | 1.28.0-rust |
|---|---|---|---|
| whole verification suite, same machine | 3.4 min | 70.4 min | 61.4 min |
| share of omc time spent in these signal scripts | 24.0% | 98.0% | 98.8% |
| one real script (1 signal × 502 samples) | 0.14 s | 12.17 s | 10.46 s |
| longest single omc process in the suite | 6.3 s (a simulation) | 263 s (a signal script) | 245 s (a signal script) |

The harness kills omc after 300 s, so on a slower machine the longest scripts
could time out, making tests fail instead of only running slowly. On a second
(developer) machine the suite takes ~7 min with 1.27.2 and ~55 min with 1.28.0.

**Update (CRML `elephant` `e263965`).** CRML has since moved the signal
comparison into Modelica functions called once per check from one
`verify.mos` per case. With that harness the suite on 1.28.0 is no slower than
on 1.27.2 (0.80× like for like), but `verify.mos` itself is still 1.8× slower
than on 1.27.2, entirely because of cause (1): each check reads 8 script
variables. See [NEW-HARNESS.md](NEW-HARNESS.md). The bug is unchanged; the
CRML harness now avoids most of its cost.

## Where it happens

Line numbers for `e970447` (1.28.0); on `master` `2216b5b9` the same code is at
`NFInst.mo:3702-3736` and `NFInteractive.mo:136-176`.

`Script/Interactive.mo:301-303` passes every statement to
`NFInteractive.evaluate` (debug flag `nfScripting`, default on, new in 1.28).
Each statement is instantiated in the top scope, and each name in scripting
context goes to `NFFrontEnd/NFInst.mo:3688-3722`:

```modelica
function instScriptCref
  ...
  try
    (_, found_scope, _) := Lookup.lookupCref(absynCref, scope, context);   // (1) line 3703
    in_top := InstNode.isTopScope(found_scope);
  else
    in_top := true;
  end try;
  if in_top then
    try
      value := SOME(BackendInterface.lookupScriptVariable(absynCref));    // (2) line 3711
    else
    end try;
  end if;
  crefExp := match value
    case SOME(exp) then instExp(exp, scope, context, info);              // (2) line 3719
    else instCref(absynCref, scope, context, info);
  end match;
end instScriptCref;
```

**(1) Library auto-load attempt.** `Lookup.lookupCref` is called with the
default `loadLibraries = true` (`NFLookup.mo:398`). A script variable is not a
class, so the lookup fails in the top scope and `lookupSimpleCref` calls
`loadLibrary` (`NFLookup.mo:979-983`, `1254`, guarded only by
`--loadMissingLibraries`, default true) → `BackendInterface.appendLibrary`
(`BackendInterfaceImplementation.mo:162-172`) → `CevalScript.loadModel` →
`PackageManagement.resolve` (`CevalScript.mo:574`). With no such library the
attempt fails quietly, and it is repeated on the next read. If a library with
that name exists, it is loaded (the side effect above).

**(2) Whole-value round trip.** `lookupScriptVariable` is
`NFInteractive.lookupVariable` (`NFInteractive.mo:132-159`):

```modelica
exp := Expression.unelabExp(ValuesUtil.valueExp(value));   // whole value -> DAE.Exp -> Absyn.Exp
(exp, _) := AbsynUtil.traverseExp(exp, escapeString, 0);    // walks every element again
subs := AbsynUtil.crefLastSubs(cref);
if not listEmpty(subs) then
  exp := Absyn.SUBSCRIPTED_EXP(exp, subs);                  // r[1, i] -> [ <all of r> ][1, i]
end if;
```

`instExp` then instantiates the literal matrix, types it (`NFTyping.typeMatrix`
builds a `cat()` call per row) and evaluates it (`NFCeval.evalBuiltinCat`)
before the subscript picks one element.

The code came in with `9a8bc54e` ("[NF] Evaluate scripts with the new
frontend", #17659) and became the default with `a608ade7` (#17473, #17770).

## Evidence

Details, data and figures: [SOURCE.md](SOURCE.md) (code path, switches,
system calls, stack samples), [DEEP-DIVE.md](DEEP-DIVE.md) (script variants),
[README.md](README.md) (whole suite).

- **Switching each part off.** For the real 502-sample script on 1.28.0:
  default 12.17 s; `--loadMissingLibraries=false` 2.41 s; `-d=-nfScripting`
  (old script loop) 0.14 s, the same as 1.27.2. On 1.28.0-rust: 10.46 → 3.79 →
  0.21 s. Output is byte-identical in all configurations.
- **System calls.** Each read adds 44 system calls on 1.28.0 (8 `openat`, 4
  `getdents64`: the libraries directory is listed twice and three
  `metadata.json` files are read) and 101 on 1.28.0-rust. 1.27.2, and 1.28 with
  either switch, add none.
- **Stack samples (gdb).** Reading a scalar: 100% of samples inside
  `NFLookup.loadLibrary` on 1.28.0 (92% on 1.28.0-rust). Reading from a
  2 × 10000 array: 55% typing, 22% evaluating, 10% converting the rebuilt
  literal on 1.28.0.
- **Cost model.** 1.28.0: 3.9 ms + 3.4 µs per element of the variable, per
  read (deep-dive fit over variable sizes, R² 0.996); the reproduction's T2
  pair, which measures only the size-dependent part, gives 2.3 µs per element. Constants and reads inside a function body cost nothing
  extra; `print`, `String()`, string concatenation and the loop constructs are
  not the cause. The model predicts 24.0 ms per sample for the CRML loop;
  measured 24.1–25.4 ms.
- **Not the environment.** An empty `~/.openmodelica` gives the same per-read
  cost; the element type (Real, Integer, Boolean, String) and the origin of the
  data (`readSimulationResult`, `fill`, `linspace`) do not matter.

## Workarounds and their limits

- `-d=-nfScripting` restores 1.27.2 speed on 1.28 (repro T1–T4 pass), but
  drops the new 1.28 script behaviour (T5 fails). The old loop was removed
  on `master` in `726908da` ("[API] Remove the old script loop", #18618), so this
  workaround will not exist after 1.28.
- `--loadMissingLibraries=false` removes cause (1) only: T1 and T4 pass, T2 and
  T3 still fail, and class references no longer auto-load (T5 fails).

## Observations that may help a fix

Not tested as patches; stated as facts from the source.
- `NFLookup.lookupCref` already takes `loadLibraries`, and other scripting-related
  call sites pass `false` (`NFLookup.mo:255` and `291`). Identifying a script
  variable does not need the load: when the load is disabled, the lookup still
  ends in the top scope for a name that is no class, so `in_top` is the same
  either way. Checked on 1.28.0 and 1.28.0-rust with and without
  `--loadMissingLibraries=false`: a plain variable, a loop iterator, an array
  element and a variable named like a class that is already loaded all give the
  same values (repro T6), and a variable named like an installed but unloaded
  library gives its value without the load (T4).
- The old script loop bound variables directly to their values
  (`SymbolTable.addVarToEnv` with `DAE.VALBOUND`), so reading an element did not
  depend on the variable's size.
- A fix should keep the output of `repro/` T3 byte-identical and keep the
  guards T5 (auto-loading on real class references) and T6 (finding script
  variables) passing.

## Environment

- Linux x86_64 (cloud VM, 4 vCPU), Ubuntu packages from build.openmodelica.org:
  `omc` 1.27.2 (release), 1.28.0 (`v1.28.0-dev.beta.1.19+ge970447`, stable),
  1.28.0-rust (`v1.28.0-dev.2214+g86199a88e7.rust`).
- Modelica Standard Library 4.0.0 / 4.1.0 and Complex installed in
  `~/.openmodelica/libraries` (not needed by the reproduction).
