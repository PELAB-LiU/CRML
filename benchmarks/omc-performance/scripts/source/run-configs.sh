#!/bin/bash
# Runs chosen .mos variants under several omc configurations (version, extra
# omc flags, environment), <rounds> times, every round in a fresh random order.
# Output (TSV, appended):
#   round config version flags env variant wall_s user_s sys_s maxrss_kb exit ok out_sha256
# "ok" = printed its @@END marker with no error text after it; out_sha256 lets
# the output be compared across configurations.
#
# Usage: run-configs.sh <variant dir> <variants.txt> <configs.tsv> <rounds> <out.tsv>
#   variants.txt: one variant name (file stem) per line
#   configs.tsv:  label <TAB> version <TAB> env (VAR=value or -) <TAB> omc flags (or -)
set -euo pipefail
DIR=$(realpath "$1"); VARS=$(realpath "$2"); CONFS=$(realpath "$3"); ROUNDS=$4; OUT=$(realpath -m "$5")
[ -f "$OUT" ] || printf "round\tconfig\tversion\tflags\tenv\tvariant\twall_s\tuser_s\tsys_s\tmaxrss_kb\texit\tok\tout_sha256\n" > "$OUT"
WORK=$(mktemp -d); cd "$WORK"
for round in $(seq 1 "$ROUNDS"); do
  while IFS= read -r job; do
    IFS=$'\t' read -r label version envv flags variant <<< "$job"
    e=(); [ "$envv" = "-" ] || e=("$envv")
    f=(); [ "$flags" = "-" ] || read -r -a f <<< "$flags"
    /usr/bin/time -f "%e	%U	%S	%M	%x" -o t.txt env "${e[@]}" "omc-$version" "${f[@]}" "$DIR/$variant.mos" > out.txt 2>&1 || true
    ok=0; if grep -q "^@@END" out.txt && [ -z "$(sed -n '/^@@END/,$p' out.txt | sed 1d | tr -d '[:space:]')" ]; then ok=1; fi
    sha=$(sha256sum out.txt | cut -c1-16)
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$round" "$label" "$version" "$flags" "$envv" "$variant" "$(tail -1 t.txt)" "$ok" "$sha" >> "$OUT"
  done < <(while IFS=$'\t' read -r label version envv flags; do
             [ "$label" = "label" ] && continue
             while read -r v; do [ -n "$v" ] && printf "%s\t%s\t%s\t%s\t%s\n" "$label" "$version" "$envv" "$flags" "$v"; done < "$VARS"
           done < "$CONFS" | shuf)
done
rm -rf "$WORK"
