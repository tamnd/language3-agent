#!/usr/bin/env bash
# All checks of this repository. The workflow ci.yml runs this script. Run it before you open a pull request.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 scripts/changes.py check ${CHANGES_BASE:+--base "$CHANGES_BASE"}
python3 scripts/style.py
uv sync -q --locked
uv run -q ruff check .
# The tests and the test of the wheel do not depend on each other, so they run at the same time.
scripts/wheel.sh &
wheel=$!
uv run -q pytest -q
wait "$wheel"
echo "ci: all checks passed"
