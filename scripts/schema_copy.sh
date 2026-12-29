#!/usr/bin/env bash
# Copy the schemas from language3-courses. usage: scripts/schema_copy.sh COMMIT
# The wheel has this copy, so that lhb also works in a folder that has no schemas.
set -euo pipefail
cd "$(dirname "$0")/.."
commit="${1:?usage: scripts/schema_copy.sh COMMIT}"
for kind in points topic language sounds plan unit texts-course texts-points texts-topic course pair-unit answers; do
  curl -fsSL "https://raw.githubusercontent.com/tamnd/language3-courses/${commit}/schema/${kind}.json" -o "lhb/schema/${kind}.json"
done
echo "${commit}" >lhb/schema/COMMIT
