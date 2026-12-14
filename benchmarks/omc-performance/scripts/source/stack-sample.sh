#!/bin/bash
# Poor man's profiler: runs omc on a script and takes <samples> stack traces with gdb,
# 0.2 s apart, starting 1.5 s after launch (after start-up), all threads. Usage:
#   stack-sample.sh <omc binary> <script> <samples> <out.txt> [omc flags...]
OMC=$1; SCRIPT=$2; N=$3; OUT=$4; shift 4
"$OMC" "$@" "$SCRIPT" > /dev/null 2>&1 &
PID=$!; sleep 1.5
: > "$OUT"
for s in $(seq "$N"); do
  kill -0 $PID 2>/dev/null || break
  echo "=== sample $s" >> "$OUT"
  gdb -p $PID -batch -nx -ex "set pagination off" -ex "thread apply all bt 60" 2>/dev/null | grep '^#' >> "$OUT"
  sleep 0.2
done
kill $PID 2>/dev/null; wait $PID 2>/dev/null || true
