#!/usr/bin/env bash
# Minimal reproduction / regression test for slow script-variable reads in omc 1.28.
#
# Usage:   ./run-repro.sh <omc> [omc flags...]
# Example: ./run-repro.sh omc
#          ./run-repro.sh /opt/openmodelica/bin/omc --loadMissingLibraries=false
#
# Environment:
#   ROUNDS  rounds per script (default 3); the median of the rounds is used
#   OUT     output directory (default results/<label of the command>)
#
# Needs only bash, coreutils (date, sha256sum, shuf, sort) and awk.
# Exit status: 0 if every test passes, 1 if any fails, 2 on usage errors.
set -uo pipefail

if [ $# -lt 1 ]; then sed -n '2,13p' "$0"; exit 2; fi
OMC=("$@")
REPRO_DIR=$(cd "$(dirname "$0")" && pwd)
export REPRO_DIR
ROUNDS=${ROUNDS:-3}
LABEL=$(printf '%s' "$(basename "$1") ${*:2}" | sed 's/[^A-Za-z0-9._=-]\+/_/g; s/_$//')
OUT=${OUT:-$REPRO_DIR/results/$LABEL}
mkdir -p "$OUT/outputs"
OUT=$(cd "$OUT" && pwd)

# Thresholds. A fixed omc should be far below them, an affected one far above
# (1.28.0 on the reference machine: T1 ~4 ms, T2 ~50 ms, T3 ~23 ms).
T1_MAX_MS=0.5   # extra time per scalar variable read
T2_MAX_MS=0.5   # extra time per read caused by the variable being 2 x 10000 instead of 2 x 1
T3_MAX_MS=2.0   # extra time per printed sample in the CRML signal-reading loop

TESTS=(t1_scalar_read t1_scalar_control t2_read_small t2_read_large
       t3_crml_pattern t3_crml_control t4_name_side_effect t5_class_autoload t6_identification)

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK" || exit 2

{
  echo "command: ${OMC[*]}"
  echo "version: $("${OMC[@]}" --version 2>&1 | head -1)"
  echo "host:    $(uname -srm), $(nproc) CPUs"
  echo "date:    $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "rounds:  $ROUNDS"
} > "$OUT/environment.txt"
cat "$OUT/environment.txt"

TSV=$OUT/runs.tsv
printf 'round\ttest\tseconds\texit\toutput_sha256\n' > "$TSV"
for round in $(seq 1 "$ROUNDS"); do
  for t in $(printf '%s\n' "${TESTS[@]}" | shuf); do
    o=$OUT/outputs/$t.round$round.txt
    s=$(date +%s%N)
    "${OMC[@]}" "$REPRO_DIR/tests/$t.mos" > "$o" 2>&1
    rc=$?
    e=$(date +%s%N)
    secs=$(awk -v a="$s" -v b="$e" 'BEGIN { printf "%.3f", (b - a) / 1e9 }')
    sha=$(sha256sum < "$o" | cut -c1-16)
    printf '%s\t%s\t%s\t%s\t%s\n' "$round" "$t" "$secs" "$rc" "$sha" >> "$TSV"
    printf 'round %s  %-20s %8ss  exit %s\n' "$round" "$t" "$secs" "$rc"
  done
done

median() {  # median seconds of a test over all rounds
  awk -F'\t' -v t="$1" '$2 == t { print $3 }' "$TSV" | sort -g |
    awk '{ v[NR] = $1 } END { if (NR % 2) print v[(NR + 1) / 2]; else print (v[NR / 2] + v[NR / 2 + 1]) / 2 }'
}
exits_ok() {  # every round of these tests exited 0 and ended with "@@END " and no message
  local t
  for t in "$@"; do
    awk -F'\t' -v t="$t" '$2 == t && $4 != 0 { bad = 1 } END { exit bad }' "$TSV" || return 1
    for f in "$OUT"/outputs/"$t".round*.txt; do
      [ "$(tail -n 1 "$f")" = "@@END " ] || return 1
    done
  done
}
all_rounds_contain() {  # every round of test $1 contains the fixed string $2
  local f
  for f in "$OUT"/outputs/"$1".round*.txt; do grep -qF -- "$2" "$f" || return 1; done
}
ms_per() {  # (median(a) - median(b)) / n, in ms
  awk -v a="$(median "$1")" -v b="$(median "$2")" -v n="$3" 'BEGIN { printf "%.3f", (a - b) / n * 1000 }'
}
below() { awk -v v="$1" -v m="$2" 'BEGIN { exit !(v < m) }'; }

FAILED=0
SUMMARY=$OUT/summary.txt
: > "$SUMMARY"
report() {  # report <id> <PASS|FAIL> <text>
  [ "$2" = PASS ] || FAILED=1
  printf '%-3s %-4s %s\n' "$1" "$2" "$3" | tee -a "$SUMMARY"
}
echo
echo "== summary ($(head -1 "$OUT/environment.txt" | cut -c10-))" | tee -a "$SUMMARY"

# T1: fixed cost of reading a scalar script variable (500 reads)
v=$(ms_per t1_scalar_read t1_scalar_control 500)
if exits_ok t1_scalar_read t1_scalar_control && all_rounds_contain t1_scalar_read "x = 1" &&
   below "$v" "$T1_MAX_MS"; then r=PASS; else r=FAIL; fi
report T1 "$r" "extra time per scalar variable read: $v ms (limit $T1_MAX_MS ms)"

# T2: part of a read's cost that grows with the variable's size (100 reads)
v=$(ms_per t2_read_large t2_read_small 100)
if exits_ok t2_read_small t2_read_large && all_rounds_contain t2_read_large "x = 1" &&
   below "$v" "$T2_MAX_MS"; then r=PASS; else r=FAIL; fi
report T2 "$r" "extra time per read of a 2 x 10000 array vs a 2 x 1 array: $v ms (limit $T2_MAX_MS ms)"

# T3: the CRML verification loop on a real result file (502 samples)
v=$(ms_per t3_crml_pattern t3_crml_control 502)
expected=$(sha256sum < "$REPRO_DIR/expected/t3_crml_pattern.out" | cut -c1-16)
same=yes
for f in "$OUT"/outputs/t3_crml_pattern.round*.txt; do
  [ "$(sha256sum < "$f" | cut -c1-16)" = "$expected" ] || same=no
done
if exits_ok t3_crml_pattern t3_crml_control && [ $same = yes ] && below "$v" "$T3_MAX_MS"; then r=PASS; else r=FAIL; fi
report T3 "$r" "extra time per printed sample: $v ms (limit $T3_MAX_MS ms); output equals expected: $same"

# T4: reading a variable named like a library must not load that library
if exits_ok t4_name_side_effect && all_rounds_contain t4_name_side_effect "x = 4" &&
   all_rounds_contain t4_name_side_effect "loaded classes before = 0, after = 0"; then r=PASS; else r=FAIL; fi
report T4 "$r" "variable named like a library: $(grep -h 'loaded classes' "$OUT"/outputs/t4_name_side_effect.round1.txt 2>/dev/null || echo 'no output')"

# T5 (guard): a real class reference still auto-loads its library (new in 1.28)
if all_rounds_contain t5_class_autoload "y = 1"; then r=PASS; else r=FAIL; fi
report T5 "$r" "class reference ReproLib.c auto-loads ReproLib (absent in 1.27.2, expected to fail there)"

# T6 (guard): names still resolve to script variables, also when a class of that name is loaded
if exits_ok t6_identification && all_rounds_contain t6_identification "a = 4, s = 6, b = 20"; then r=PASS; else r=FAIL; fi
report T6 "$r" "script variables resolve correctly (variable named like a loaded class, loop iterator, array element)"

echo "details: $OUT" | tee -a "$SUMMARY"
exit $FAILED
