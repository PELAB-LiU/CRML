#!/bin/bash
# Repacks data/suite/<label>/workdirs.tar.gz with only what the analysis and a
# re-run need: scripts (.mos), logs, generated models (.mo), CRML sources and
# result files (.mat). Drops the compiled C sources, objects and executables.
#
# Usage: slim-workdirs.sh <label>...
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
for LABEL in "$@"; do
  A=$HERE/data/suite/$LABEL/workdirs.tar.gz
  T=$(mktemp -d)
  tar -xzf "$A" -C "$T"
  (cd "$T" && find verification -type f \( -name "*.mos" -o -name "*.log" -o -name "*.mo" -o -name "*.mat" -o -name "*.crml" \) -print0 \
    | sort -z | tar --null -czf "$A.new" -T -)
  mv "$A.new" "$A"
  rm -rf "$T"
  echo "$LABEL: $(du -h "$A" | cut -f1)"
done
