#!/usr/bin/env bash
# Reproduces the CRML language-coverage study end to end.
#   ANTLR_JAR=/path/antlr-4.13.2-complete.jar ./language-coverage/run_all.sh
# Requires: Java 11+, Python 3.10+, pip packages in requirements.txt.
# Nothing in the CRML tooling is modified: the grammar is read as is, and the
# Java harness only calls the public API of the built modules.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT"

ANTLR_JAR="${ANTLR_JAR:-$HERE/build/antlr-4.13.2-complete.jar}"
if [ ! -f "$ANTLR_JAR" ]; then
  mkdir -p "$(dirname "$ANTLR_JAR")"
  curl -fsSL -o "$ANTLR_JAR" https://repo1.maven.org/maven2/org/antlr/antlr4/4.13.2/antlr4-4.13.2-complete.jar
fi

# 1. Build the CRML modules (unchanged) and print the compiler runtime classpath.
CP=$(./gradlew -q --no-daemon --init-script "$HERE/semantic-harness/print-classpath.init.gradle" \
      :compiler:printCrmlRuntimeClasspath | grep '^CRML_CP=' | sed 's/^CRML_CP=//')
mkdir -p "$HERE/build/harness" "$HERE/results"
echo "$CP" > "$HERE/build/classpath.txt"
javac -nowarn -cp "$CP" -d "$HERE/build/harness" "$HERE/semantic-harness/src/SemanticCheck.java"

# 2. Generate the Python parser from crml.g4 and list the corpus.
cd "$HERE"
python3 -c "from crml_coverage import grammar; grammar.generate_parser('$ANTLR_JAR')"
python3 -c "from crml_coverage import corpus; print('\n'.join(f.path for f in corpus.discover()))" > build/filelist.txt

# 3. Semantic layer (paths in the file list are relative to the repository root).
(cd "$ROOT" && java -cp "$HERE/build/harness:$CP" SemanticCheck \
    language-coverage/build/filelist.txt language-coverage/results/semantic.jsonl > "$HERE/build/harness.log" 2>&1)

# 4. Syntactic metrics, grammar probes, figures.
python3 -m crml_coverage.main
python3 -m tests.probe_grammar
python3 -m crml_coverage.figures
