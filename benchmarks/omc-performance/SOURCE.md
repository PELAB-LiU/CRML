# Source-level localization: why script variable reads are slow in omc 1.28

This follows [README.md](README.md) and [DEEP-DIVE.md](DEEP-DIVE.md). The deep
dive showed that in omc 1.28 every read of a script variable costs a fixed ~4.5 ms
plus a part that grows with the variable's size. Here the OpenModelica sources
are used to find the code responsible, and the result is checked against the
running binaries.

**Sources.**
- 1.28.0: OpenModelica `maintenance/v1.28` at `e970447`, the commit the apt
  1.28.0 build reports (`v1.28.0-dev.beta.1.19+ge970447`).
- 1.27.2: tag commit `4f2b2b1d`.
- 1.28.0-rust: built from `86199a88e7`. Its source was not inspected; its
  symbolized stack traces show the same functions.

All paths below are relative to `OMCompiler/Compiler/` in the 1.28.0 source.

No fix is proposed here. The omc flags below are used only as *switches* to
confirm which code path costs the time.

## Result

The slowdown is the **new scripting path** of 1.28: `NFInteractive`, which
evaluates `.mos` statements with the new frontend. It is on by default
(`-d=nfScripting`) and does not exist in 1.27.2. Each time a statement reads a
script variable, this path does two expensive things:

1. **It tries to auto-load a library named after the variable.**
   - The name of each script variable (`k`, `r`, and the loop iterator `i`, which
     is also stored as a script variable) is first looked up as a class in the
     top scope.
   - That lookup fails, which triggers the frontend's "load a missing library"
     step: `NFLookup.loadLibrary` → `CevalScript.loadModel` → the package
     manager's `resolve`.
   - That step lists `~/.openmodelica/libraries/` twice and reads the metadata of
     every installed library. It builds the package manager's version "universe"
     and finds nothing.
   - The attempt is repeated on every read and costs the **fixed ~4.5 ms**
     (1.28.0) or **~3 ms** (1.28.0-rust).
2. **It turns the variable's whole value back into source code and compiles it
   again.**
   - The value is converted to an `Absyn` expression: a 2 × N matrix becomes the
     literal `[a1, a2, …; b1, b2, …]`.
   - That literal is then instantiated, type-checked (`NFTyping.typeMatrix`) and
     evaluated (`cat(...)`) before the subscript `[1, i]` picks one element.
   - This is the part that **grows with the size of the variable**.

For the real signal-reading script (TemplateOr reference, 1 signal × 502
samples) on 1.28.0:

| | wall time |
|---|---|
| default | 12.17 s |
| without the library auto-load attempt (`--loadMissingLibraries=false`) | 2.41 s |
| with the 1.27-style scripting path (`-d=-nfScripting`) | 0.14 s (1.27.2: 0.14 s) |

So 9.76 s (80%) is the auto-load attempts and 2.27 s (19%) is the
value-to-expression round trip. For 1.28.0-rust: 10.46 → 3.79 → 0.21 s, that is
64% and 34%.

![Configurations](figures/source_s1_configs.png)

## The code path

### 1. Every statement goes to `NFInteractive`

`Script/Interactive.mo:301-303`:

```modelica
case _ guard Flags.isSet(Flags.NF_SCRIPTING) and Flags.isSet(Flags.SCODE_INST) and
             not Config.acceptMetaModelicaGrammar()
  then NFInteractive.evaluate(inStatement);
```

`Util/Flags.mo:588`: the flag is on by default.

```modelica
constant DebugFlag NF_SCRIPTING = DEBUG_FLAG(203, "nfScripting", EXTERNAL(), true,
  "Evaluates scripts with the new frontend.");
```

1.27.2 has neither the flag nor `Script/NFInteractive.mo`; there,
`omc-1.27.2 -d=-nfScripting` fails with "Unknown debug flag nfScripting". In the
1.28 history (`git log maintenance/v1.28`) the path arrives in two commits, both
ancestors of `e970447`:
- `9a8bc54e` "[NF] Evaluate scripts with the new frontend (#17659)", 2026-11-01;
- `a608ade7` "Make -d=nfScripting the default (#17473) (#17770)", 2026-11-04.

`9a8bc54e` is also the only commit in that history that touched
`instScriptCref` (below).

### 2. Each statement is instantiated in the top scope

`Script/NFInteractive.mo:251-252`, `evaluateExpAndType`:

```modelica
(_, top) := NFInstanceAPI.mkTop(SymbolTable.getAbsyn(), SOME(SymbolTable.getSCode()), "<interactive>");
exp := NFInst.instExp(absynExp, top, CONTEXT, info);
```

Loop iterators become script variables for the duration of each iteration
(`Script/NFInteractive.mo:462`, `evaluateIteration`), so `i` takes the same
path as `k` or `r`:

```modelica
SymbolTable.appendVar(name, value, Types.typeOfValue(value));
```

### 3. Each name in scripting context goes through `instScriptCref`

`NFFrontEnd/NFInst.mo:3521-3522`:

```modelica
case Absyn.Exp.CREF() guard InstContext.inScripting(context)
  then instScriptCref(absynExp.componentRef, scope, context, info);
```

`NFFrontEnd/NFInst.mo:3688-3722`, abridged:

```modelica
function instScriptCref
  "In a script, a name can be a script variable, which stands for its value. ..."
  ...
  try
    (_, found_scope, _) := Lookup.lookupCref(absynCref, scope, context);   // (a) line 3703
    in_top := InstNode.isTopScope(found_scope);
  else
    in_top := true;
  end try;

  if in_top then
    try
      value := SOME(BackendInterface.lookupScriptVariable(absynCref));    // (b) line 3711
    else
    end try;
  end if;

  crefExp := match value
    case SOME(exp) then instExp(exp, scope, context, info);              // (c) line 3719
    else instCref(absynCref, scope, context, info);
  end match;
end instScriptCref;
```

### (a) The class lookup tries to load a library with the variable's name

`Lookup.lookupCref` is called without `loadLibraries = false`, so the default
`true` applies (`NFFrontEnd/NFLookup.mo:398`). A script variable is not a class,
so the lookup fails in the top scope and calls `loadLibrary`
(`NFFrontEnd/NFLookup.mo:979-983`, in `lookupSimpleCref`):

```modelica
if loadLibraries and InstNode.isTopScope(foundScope) and not loaded and not require_builtin then
  // If the name couldn't be found in any scope, try to load a library
  // with that name and then try to look it up in the top scope again.
  loaded := true;
  loadLibrary(name, foundScope);
```

`loadLibrary` (`NFFrontEnd/NFLookup.mo:1254`) is guarded only by
`--loadMissingLibraries`, which defaults to true (`Util/Flags.mo:1425`). The call
continues as follows:
- `BackendInterface.appendLibrary`, implemented in
  `Script/BackendInterfaceImplementation.mo:162-172`, calls
  `CevalScript.loadModel({(modelName, "", {"default"}, false)}, ...)`.
- `loadModel` calls `PackageManagement.resolve` (`Script/CevalScript.mo:574`),
  which hands a JSON problem to the package manager.

There is no such library, so the attempt fails quietly: the error checkpoint is
rolled back. The same attempt is made on the next read.

### (b) + (c) The value is turned into source code and compiled again

`BackendInterface.lookupScriptVariable` is `NFInteractive.lookupVariable`, as
registered in `Script/BackendInterfaceImplementation.mo:60-66`
(`Script/NFInteractive.mo:132-159`):

```modelica
(value, ty) := variableValue(AbsynUtil.pathToStringList(AbsynUtil.crefToPathIgnoreSubs(cref)), SymbolTable.getVars());
try
  exp := emptyArrayExp(value, ty);
else
  exp := Expression.unelabExp(ValuesUtil.valueExp(value));      // whole value -> DAE.Exp -> Absyn.Exp
  (exp, _) := AbsynUtil.traverseExp(exp, escapeString, 0);       // walks every element again
end try;
subs := AbsynUtil.crefLastSubs(cref);
if not listEmpty(subs) then
  exp := Absyn.SUBSCRIPTED_EXP(exp, subs);                       // r[1, i] -> [ <all of r> ][1, i]
end if;
```

The whole value of `r` is converted, even when only `r[1, i]` is used.
`ValuesUtil.valueExp` turns a 2-D array into a `DAE.MATRIX`, and
`Expression.unelabExp` turns that into an `Absyn.MATRIX`. Back in
`instScriptCref` (c), `instExp` instantiates that literal. The typing step then
builds a `cat()` call per row and evaluates it (`NFTyping.typeMatrix`,
`NFBuiltinCall.makeCatExp`, `NFCeval.evalBuiltinCat`) before the subscript is
applied. All of this is proportional to the size of `r`.

## Evidence from the running binaries

### Switching each part off (timed, 3 rounds, random order)

From `data/source/derived/configs_summary.csv`; figure S1. Medians of 3 runs, in
seconds. Two settings need explaining:
- **"no auto-load"** is `--loadMissingLibraries=false`.
- **"old path"** is `-d=-nfScripting`: the 1.27-style evaluation, which 1.28
  still contains.

| script | 1.27.2 | 1.28.0 default | 1.28.0 no auto-load | 1.28.0 old path | 1.28.0-rust default | rust no auto-load | rust old path |
|---|---|---|---|---|---|---|---|
| 300 × `x := k` (scalar) | 0.05 | 1.40 | 0.05 | 0.05 | 0.91 | 0.02 | 0.02 |
| 300 × `x := r[1,1]`, r 2 × 1000 | 0.07 | 3.05 | 1.43 | 0.06 | 3.23 | 2.23 | 0.04 |
| 300 × `x := r[1,1]`, r 2 × 10000 | 0.09 | 18.72 | 20.23 | 0.09 | 27.77 | 27.12 | 0.04 |
| real loop body, 2 × 502 (502 iterations) | 0.14 | 12.14 | 2.43 | 0.13 | 10.09 | 3.65 | 0.22 |
| real script (TemplateOr reference) | 0.14 | 12.17 | 2.41 | 0.14 | 10.46 | 3.79 | 0.21 |
| constants only (`print(String(0.12…, significantDigits=15))`) | 0.08 | 0.06 | 0.06 | 0.08 | 0.02 | 0.02 | 0.06 |
| start-up | 0.05 | 0.05 | 0.05 | 0.05 | 0.01 | 0.01 | 0.02 |

What the table shows:
- **The old path removes all of it.** With `-d=-nfScripting`, both 1.28 builds
  run every script as fast as 1.27.2, so the whole slowdown is inside the new
  scripting path.
- **No auto-load removes the fixed part only.** `--loadMissingLibraries=false`
  removes the per-read cost of a scalar (1.40 → 0.05 s) but not the
  size-dependent part (2 × 10000: 18.7 vs 20.2 s, within run-to-run variation).
  That matches (a) and (b)+(c) being separate costs.
- **The installed libraries don't matter.** An empty `~/.openmodelica` (no
  installed libraries) gives the same times as the default, so the fixed cost
  does not come from the three libraries installed here.

  On its first run omc creates `index.json` (482 KB) and a cache in that folder.
  The measurements were taken after that, and that first run was slower (3.3 s
  for the scalar script, unrepeated).
- **The flags don't change the results.** All 7 scripts produced byte-identical
  output in all 252 runs (12 configurations × 3 rounds; see
  `configs_output_identity.csv`). Every run finished without error.

### System calls per read (strace)

From `data/source/trace/syscalls.tsv`. Each pair of rows is the same script with
100 and 200 reads of `k`, so the difference is the cost of 100 reads.

| | total syscalls, 100 → 200 reads | `openat` | `getdents64` |
|---|---|---|---|
| 1.27.2 | 1006 → 999 | 113 → 113 | 0 → 0 |
| 1.28.0 default | 5437 → 9875 (+44 per read) | 886 → 1686 (+8 per read) | 400 → 800 (+4 per read) |
| 1.28.0 `--loadMissingLibraries=false` | 997 → 965 | 85 → 85 | 0 → 0 |
| 1.28.0 `-d=-nfScripting` | 988 → 1000 | 83 → 83 | 0 → 0 |
| 1.28.0-rust default | 10929 → 21012 (+101 per read) | 1468 → 2868 (+14 per read) | 400 → 800 (+4 per read) |

`data/source/trace/files-opened_1.28.0.txt` lists the files. Each read opens:
- `~/.openmodelica/libraries/` twice, listed with `getdents64`;
- `openmodelica.metadata.json` of each of the three installed libraries;
- `/sys/devices/system/cpu/online` three times.

1.27.2 opens nothing per read.

### Where the time goes (gdb stack samples)

From `data/source/derived/stack_summary.csv`; figure S2. 40 stack samples, 0.2 s
apart, of a running omc, with all threads. Each sample is classified by the
first matching frame.

| run | library auto-load attempt | value → expression | typing | evaluation | other |
|---|---|---|---|---|---|
| 1.28.0, 4000 × `x := k` | **100%** | – | – | – | – |
| 1.28.0, 400 × `x := r[1,1]`, r 2 × 10000 | 5% | 10% | **55%** | 22% | 8% |
| 1.28.0-rust, 4000 × `x := k` | **92%** | 6% | – | – | 3% |
| 1.28.0-rust, 400 × `x := r[1,1]`, r 2 × 10000 | 2% | 2% | **48%** | 42% | 5% |

A typical stack for the scalar case, 1.28.0 (`data/source/trace/stacks_1.28.0_scalar.txt`),
innermost frame first:

```
openmodelica_package_manager::solve::resolve
openmodelica_package_manager::call
omc_PackageManagerExt_call
omc_PackageManagement_resolve
omc_CevalScript_loadModel
omc_BackendInterface_appendLibrary
omc_NFLookup_loadLibrary__work
omc_NFLookup_loadLibrary
omc_NFLookup_lookupSimpleCref
omc_NFLookup_lookupCref
omc_NFInst_instScriptCref
...
omc_NFInteractive_evaluateStatement
omc_NFInteractive_evaluate
omc_Interactive_evaluateToStdOut
omc_Main_main
```

The 1.28.0-rust build shows the same chain under its own names:
- `openmodelica_nf_frontend::NFInst::instExp`
- → `NFLookup::lookupCref`
- → `NFLookup::loadLibrary`
- → `openmodelica_backend_main::CevalScript::loadModel`
- → `openmodelica_package_manager::solve::resolve`
- → `solve::universe`
- → `Universe::add`
- → `openmodelica_version::Version::parse`

That is, it rebuilds the package universe on every read
(`stacks_1.28.0-rust_scalar.txt`).

![Stack samples](figures/source_s2_stack_samples.png)

## How this matches the earlier measurements

- **Constants are free, reads are not** (DEEP-DIVE finding 1). Only names go
  through `instScriptCref`. Constants never reach (a) or (b)+(c).
- **Same cost with or without a loop; free inside a Modelica function**
  (finding 3).
  - Top-level statements are evaluated by the same `NFInteractive` code, so a
    read costs the same with or without a loop.
  - Inside a function, names are function components, found by the lookup in the
    function's scope. They are not top-scope script variables, so neither (a)
    nor (b) happens.
- **Cost grows with the size of the variable read, not the size of other
  variables** (finding 2). (b)+(c) convert only the variable named, but all of it.
- **No dependence on the number of session variables or loaded libraries.**
  - `variableValue` is a list search, cheap for 1000 variables.
  - The auto-load attempt for a name that is not a library fails the same way
    whether or not MSL is loaded.
- **The suite's per-sample cost.** Each sample of the real script reads `r` twice
  and `i` twice, so it pays four auto-load attempts plus two conversions of the
  2 × 502 `r`. That gives ≈ 24 ms on 1.28.0.

## Limitations

- **The Rust build's source was not inspected.** The 1.28.0-rust binary was
  built from `86199a88e7`. That its code path is the same rests on its
  symbolized stack traces and on its reaction to the two flags.
- **Line numbers are for `e970447`.** They may differ in other 1.28 builds.
- **Stack sampling is coarse.** It takes 40 samples per run with gdb, which pauses
  the process each time. It shows where time is spent, not exact proportions.
- **The internals of the package manager's `resolve` were not analysed.** It is
  in Rust, inside `libOpenModelicaCompiler.so`. All that matters here is that it
  is reached once per variable read.
- **Why is the fixed cost the same with an empty library folder?** Probably
  because the package index (`index.json`, ~480 KB) is present in both cases, but
  this was not verified.

## Reproduce

From `benchmarks/omc-performance`, with the deep-dive variants in
`data/deep/variants`:

```bash
scripts/source/run-configs.sh data/deep/variants data/source/variants.txt data/source/configs.tsv 3 data/source/configs-runs.tsv
```
```bash
scripts/source/trace.sh
```
```bash
python3 scripts/source/analyze-configs.py && python3 scripts/source/stack-summary.py
```

`data/source/configs.tsv` holds the configurations. The "empty library dir"
configuration sets `HOME` to an empty directory; adjust its path there.

## Files

| path | content |
|---|---|
| `data/source/configs.tsv`, `variants.txt` | the configurations (version, flags, environment) and the scripts run |
| `data/source/configs-runs.tsv` | **raw**: one row per run |
| `data/source/derived/configs_summary.csv`, `configs_output_identity.csv` | medians per version, configuration and script; output identity |
| `data/source/trace/syscalls.tsv`, `files-opened_*.txt` | **raw**: strace counts and the files opened during 100 reads |
| `data/source/trace/stacks_*.txt` | **raw**: gdb stack samples |
| `data/source/derived/stack_summary.csv` | classified stack samples |
| `scripts/source/` | runner, tracing, sampling and analysis scripts |
| `figures/source_s1_configs.*`, `figures/source_s2_stack_samples.*` | figures S1 and S2 |
