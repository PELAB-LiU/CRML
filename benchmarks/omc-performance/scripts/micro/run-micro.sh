#!/bin/bash
# Runs every .mos in <variant dir> with every omc version, <rounds> times.
# Each round runs all (variant, version) pairs in a fresh random order, so slow
# drift of the machine spreads over all versions instead of biasing one.
# Output (TSV, appended): round  version  variant  wall_s  user_s  sys_s  maxrss_kb  exit  ok
# "ok" is 1 if the script printed its @@END marker with no error text after it.
#
# Usage: run-micro.sh <variant dir> <rounds> <out.tsv> <version>...
set -euo pipefail
DIR=$1; ROUNDS=$2; OUT=$3; shift 3
VERSIONS=("$@")
[ -f "$OUT" ] || printf "round\tversion\tvariant\twall_s\tuser_s\tsys_s\tmaxrss_kb\texit\tok\n" > "$OUT"
WORK=$(mktemp -d)
cd "$WORK"
for round in $(seq 1 "$ROUNDS"); do
  for pair in $(for f in "$DIR"/*.mos; do for v in "${VERSIONS[@]}"; do echo "$v|$(basename "$f")"; done; done | shuf); do
    v=${pair%%|*}; f=${pair#*|}
    /usr/bin/time -f "%e	%U	%S	%M	%x" -o t.txt "omc-$v" "$DIR/$f" > out.txt 2>&1 || true
    ok=0; if grep -q "^@@END" out.txt && [ -z "$(sed -n '/^@@END/,$p' out.txt | sed 1d | tr -d '[:space:]')" ]; then ok=1; fi
    printf "%s\t%s\t%s\t%s\t%s\n" "$round" "$v" "${f%.mos}" "$(tail -1 t.txt)" "$ok" >> "$OUT"
  done
done
rm -rf "$WORK"
