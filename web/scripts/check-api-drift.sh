#!/usr/bin/env bash
# Regenerate API clients and compare them with the committed checksum manifest.
# Use --update-baseline after an intentional OpenAPI change, then review the manifest diff.
set -euo pipefail
cd "$(dirname "$0")/.."

UPDATE=false
if [[ "${1:-}" == "--update-baseline" ]]; then
  UPDATE=true
  shift
fi
INPUT="${1:-../docs/frontend-redesign/api/openapi-draft.json}"
BASELINE="scripts/api-generated.sha256"
SNAPSHOT_DIR=""
CURRENT=""
cleanup() {
  if [[ -n "$CURRENT" ]]; then rm -f "$CURRENT"; fi
  if [[ -n "$SNAPSHOT_DIR" ]]; then rm -rf "$SNAPSHOT_DIR"; fi
}
trap cleanup EXIT

if [[ "$INPUT" == http://* || "$INPUT" == https://* ]]; then
  SNAPSHOT_DIR="$(mktemp -d)"
  if ! curl -fsS "$INPUT" -o "$SNAPSHOT_DIR/openapi.json"; then
    echo "OpenAPI input is unavailable: $INPUT" >&2
    exit 2
  fi
  export OPENAPI_INPUT="$SNAPSHOT_DIR/openapi.json"
else
  if [[ ! -f "$INPUT" ]]; then
    echo "OpenAPI input is missing: $INPUT" >&2
    exit 2
  fi
  export OPENAPI_INPUT="$(realpath "$INPUT")"
fi

python3 scripts/check-openapi-coverage.py "$OPENAPI_INPUT"
python3 scripts/render-j1-inventory.py

rm -rf src/api/generated
npx orval
if [[ ! -d src/api/generated ]] || [[ -z "$(find src/api/generated -type f -print -quit)" ]]; then
  echo "Orval produced no generated files" >&2
  exit 1
fi
npx tsc -p tsconfig.orval.json --noEmit
python3 scripts/check-generated-client.py

CURRENT="$(mktemp)"
python3 - "$OPENAPI_INPUT" > "$CURRENT" <<'PY'
import hashlib
import sys
from pathlib import Path

content = Path(sys.argv[1]).read_bytes()
print(f"{hashlib.sha256(content).hexdigest()}  openapi-input")
PY
find src/api/generated -type f -print0 | sort -z | xargs -0 shasum -a 256 >> "$CURRENT"

if "$UPDATE"; then
  cp "$CURRENT" "$BASELINE"
  echo "Updated $BASELINE; review and commit this intentional contract change."
elif [[ ! -f "$BASELINE" ]]; then
  echo "Missing API baseline: $BASELINE" >&2
  exit 1
elif ! diff -u "$BASELINE" "$CURRENT"; then
  echo "API generated output differs from the committed baseline." >&2
  exit 1
else
  echo "API contract matches the committed baseline; TypeScript check passed."
fi
