#!/bin/bash

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "RAG Workbench dependency uninstall"
echo "=========================================="
echo
echo "This removes:"
echo "  - Python virtual environment (api/.venv)"
echo "  - Web dependencies (web/node_modules)"
echo
echo "Lockfiles are preserved for reproducible installs."
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

read -r -p "Continue? Enter Y to proceed: " confirm
if [[ "$confirm" != "Y" && "$confirm" != "y" ]]; then
    echo "Uninstall cancelled."
    exit 0
fi

echo
echo "Removing installed dependencies..."
echo

cd "$PROJECT_ROOT/api"
if [ -d ".venv" ]; then
    echo "Removing api/.venv..."
    rm -rf .venv
    echo "Removed api/.venv"
else
    echo "api/.venv not found. Skipping."
fi

cd "$PROJECT_ROOT/web"
if [ -d "node_modules" ]; then
    echo "Removing web/node_modules..."
    rm -rf node_modules
    echo "Removed web/node_modules"
else
    echo "web/node_modules not found. Skipping."
fi

echo
echo "=========================================="
echo "Uninstall completed"
echo "=========================================="
echo
echo "Reinstall with ./scripts/setup/install.sh"
echo
