#!/bin/bash
# Timing wrapper for omc. Put a directory holding this file, named "omc", first
# on PATH; the CRML verification harness finds omc on PATH and runs one omc
# process per stage (reference.mos, check.mos, simulate.mos) in the case's
# working directory.
#
# Appends one tab-separated line per invocation to $OMC_BENCH_LOG:
#   label  cwd  args  start_epoch  end_epoch  wall_s  user_s  sys_s  maxrss_kb  exit  status
# user_s/sys_s include the processes omc waited for (C compiler, simulation
# executable). status is "ok", or "killed" when the caller killed this wrapper
# (the harness does that at its 300 s timeout): omc is then killed as well, as
# it would have been without the wrapper.
#
# Needs: OMC_BENCH_REAL (the real omc), OMC_BENCH_LOG, OMC_BENCH_LABEL.
REAL=${OMC_BENCH_REAL:?OMC_BENCH_REAL not set}
LOG=${OMC_BENCH_LOG:?OMC_BENCH_LOG not set}
LABEL=${OMC_BENCH_LABEL:-unknown}

start=$(date +%s.%N)
tf=$(mktemp)
/usr/bin/time -f "%e	%U	%S	%M	%x" -o "$tf" "$REAL" "$@" &
child=$!
shim=$$
(
  while kill -0 "$shim" 2>/dev/null; do sleep 0.5; done
  if kill -0 "$child" 2>/dev/null; then
    pkill -9 -P "$child"; kill -9 "$child" 2>/dev/null
    printf "%s\t%s\t%s\t%s\t%s\t\t\t\t\t\tkilled\n" "$LABEL" "$PWD" "$*" "$start" "$(date +%s.%N)" >> "$LOG"
  fi
  rm -f "$tf"
) &
mon=$!
wait "$child"; rc=$?
kill "$mon" 2>/dev/null
end=$(date +%s.%N)
printf "%s\t%s\t%s\t%s\t%s\t%s\tok\n" "$LABEL" "$PWD" "$*" "$start" "$end" "$(tail -1 "$tf")" >> "$LOG"
rm -f "$tf"
exit $rc
