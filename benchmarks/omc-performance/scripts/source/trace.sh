#!/bin/bash
# Syscall counts and stack samples for the scalar-read and large-array-read
# scripts, per version and configuration. Run when nothing else is running.
# Usage (from benchmarks/omc-performance): scripts/source/trace.sh
set -euo pipefail
OUT=data/source/trace; mkdir -p "$OUT"; W=$(mktemp -d)
for n in 100 200; do
  printf 'echo(false);\nk := 7;\nfor i in 1:%s loop x := k; end for;\nprint("@@END\\n");\n' $n > "$W/scalar_n$n.mos"
done
printf 'echo(false);\nk := 7;\nfor i in 1:4000 loop x := k; end for;\nprint("@@END\\n");\n' > "$W/scalar_n4000.mos"
printf 'echo(false);\nr := fill(0.5, 2, 10000);\nfor i in 1:400 loop x := r[1, 1]; end for;\nprint("@@END\\n");\n' > "$W/big_n400.mos"
cp "$W"/*.mos "$OUT/"
printf "version\tconfig\tflags\treads\tsyscalls\topenat\tgetdents64\n" > "$OUT/syscalls.tsv"
for v in 1.27.2 1.28.0 1.28.0-rust; do
  for cfg in "default|" "no-autoload|--loadMissingLibraries=false" "old-scripting|-d=-nfScripting"; do
    label=${cfg%%|*}; flags=${cfg#*|}
    [ "$v" = 1.27.2 ] && [ "$label" = old-scripting ] && continue
    for n in 100 200; do
      strace -f -c -o "$W/st.txt" "omc-$v" $flags "$W/scalar_n$n.mos" > /dev/null 2>&1
      tot=$(awk '$NF=="total"{print $(NF-2)}' "$W/st.txt"); [ -z "$tot" ] && tot=$(awk '/total/{print $4}' "$W/st.txt")
      op=$(awk '$NF=="openat"{print $4}' "$W/st.txt"); gd=$(awk '$NF=="getdents64"{print $4}' "$W/st.txt")
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$v" "$label" "${flags:--}" "$n" "$tot" "${op:-0}" "${gd:-0}" >> "$OUT/syscalls.tsv"
    done
  done
  strace -f -e trace=openat,getdents64 -o "$OUT/files-opened_$v.txt" "omc-$v" "$W/scalar_n100.mos" > /dev/null 2>&1
  sed -i 's/^[0-9]* *//' "$OUT/files-opened_$v.txt"
done
for v in 1.28.0 1.28.0-rust; do
  bin=$(readlink -f "/usr/local/bin/omc-$v")
  scripts/source/stack-sample.sh "$bin" "$W/scalar_n4000.mos" 40 "$OUT/stacks_${v}_scalar.txt"
  scripts/source/stack-sample.sh "$bin" "$W/big_n400.mos" 40 "$OUT/stacks_${v}_big.txt"
done
rm -rf "$W"
