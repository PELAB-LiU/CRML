#!/bin/bash
# Runs the whole verification suite (./gradlew :compiler:verificationTest, as
# CI does) once with the given omc, through omc-shim.sh, and keeps:
#   data/suite/<label>/omc-invocations.tsv   one line per omc process
#   data/suite/<label>/junit/*.xml           JUnit results, with per-case times
#   data/suite/<label>/run.txt               versions, start/end, gradle wall time
#   data/suite/<label>/workdirs.tar.gz       the generated scripts, models and logs
#
# Usage: run-suite.sh <label> <path to real omc>
# Optional: CRML_REPO=<checkout to run> (default: the checkout holding this script),
#           SUITE_OUT=<output directory> (default: data/suite/<label>).
set -euo pipefail
LABEL=$1; REAL=$2
HERE=$(cd "$(dirname "$0")/.." && pwd)
REPO=${CRML_REPO:-$(cd "$HERE/../.." && pwd)}
OUT=${SUITE_OUT:-$HERE/data/suite/$LABEL}
BIN=$(mktemp -d)
cp "$HERE/scripts/omc-shim.sh" "$BIN/omc"; chmod +x "$BIN/omc"
rm -rf "$OUT"; mkdir -p "$OUT"
export OMC_BENCH_REAL=$REAL OMC_BENCH_LOG=$OUT/omc-invocations.tsv OMC_BENCH_LABEL=$LABEL
printf "label\tcwd\targs\tstart\tend\twall_s\tuser_s\tsys_s\tmaxrss_kb\texit\tstatus\n" > "$OMC_BENCH_LOG"

cd "$REPO"
./gradlew --stop >/dev/null 2>&1 || true
# Compile first, so the timed run is the test task alone.
./gradlew --console=plain --max-workers=1 :compiler:testClasses >/dev/null
GEN=submodules/compiler/build/testSuiteGenerated/verification
rm -rf "$GEN" submodules/compiler/build/test-results/verificationTest
{
  echo "label: $LABEL"
  echo "omc: $REAL"
  echo "omc --version: $("$REAL" --version | head -1)"
  echo "repo commit: $(git rev-parse HEAD)"
  echo "host: $(nproc) CPUs, $(lscpu | sed -n 's/^Model name: *//p'), $(free -g | awk '/Mem:/{print $2}') GB"
  echo "start: $(date -u +%FT%TZ)"
} > "$OUT/run.txt"
t0=$(date +%s.%N)
PATH=$BIN:$PATH ./gradlew --console=plain --max-workers=1 :compiler:verificationTest > "$OUT/gradle.log" 2>&1 || true
t1=$(date +%s.%N)
{
  echo "end: $(date -u +%FT%TZ)"
  echo "gradle wall s: $(echo "$t1 - $t0" | bc)"
} >> "$OUT/run.txt"
mkdir -p "$OUT/junit"
cp submodules/compiler/build/test-results/verificationTest/*.xml "$OUT/junit/"
tar -czf "$OUT/workdirs.tar.gz" -C "$(dirname "$GEN")" verification
grep -E "tests completed|BUILD" "$OUT/gradle.log" || true
rm -rf "$BIN"
