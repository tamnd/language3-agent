#!/usr/bin/env bash
# Build the wheel and use it as a person does: install it, go to an empty folder, and make a language, a topic, a unit and the texts for learners.
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

uv build -q --wheel --out-dir "$work/wheel"
uv venv -q "$work/venv"
VIRTUAL_ENV="$work/venv" uv pip install -q "$work"/wheel/lhb-*.whl
mkdir "$work/courses"
cd "$work/courses"
lhb="$work/venv/bin/lhb"

start=$SECONDS
"$lhb" new language en --name English --english English --iso eng >/dev/null
"$lhb" new language am --name አማርኛ --english Amharic --iso amh --script Ethi >/dev/null
"$lhb" new topic greet >/dev/null
"$lhb" new unit am a1-u01 >/dev/null
"$lhb" new texts en >/dev/null
"$lhb" check
"$lhb" status am
"$lhb" join am-from-en >/dev/null
"$lhb" pack am-from-en --preview --out packs >/dev/null
"$lhb" voice am a1-u01 >/dev/null
test -f "$(dirname "$("$work/venv/bin/python" -c 'import lhb; print(lhb.__file__)')")/page/reader.html"
seconds=$((SECONDS - start))
test "$seconds" -lt 60 || { echo "wheel: a new language took ${seconds} seconds, and the limit is 60"; exit 1; }
echo "wheel: a new language, a topic, a unit and a joined course in ${seconds} seconds"
