#!/bin/bash

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "RAG Workbench backend test dependency install"
echo "=========================================="
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

cd "$PROJECT_ROOT"

echo "Checking required tools..."
if ! command -v uv >/dev/null 2>&1; then
    echo "uv is not installed. Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
fi
echo "uv is available."
echo

echo "=========================================="
echo "Step 1: Install backend test dependencies"
echo "=========================================="
cd "$PROJECT_ROOT/api"
if [ ! -f "pyproject.toml" ]; then
    echo "Missing pyproject.toml in $PROJECT_ROOT/api"
    exit 1
fi

# Non-official mirror kept for reference:
# export UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple/
export UV_DEFAULT_INDEX=https://pypi.org/simple
uv sync --extra dev --extra doc-loaders --extra ocr --extra vector-db --extra cloud-api

echo "Backend test dependencies installed."
echo
echo "Run tests with:"
echo "  cd api && uv run python -m pytest -q"
echo
