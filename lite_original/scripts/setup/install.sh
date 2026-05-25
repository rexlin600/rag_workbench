#!/bin/bash

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "RAG Workbench dependency install"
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

if ! command -v npm >/dev/null 2>&1; then
    echo "npm is not installed. Install Node.js first."
    exit 1
fi
echo "npm is available."
echo

echo "=========================================="
echo "Step 1: Install API dependencies"
echo "=========================================="
cd "$PROJECT_ROOT/api"
if [ ! -f "pyproject.toml" ]; then
    echo "Missing pyproject.toml in $PROJECT_ROOT/api"
    exit 1
fi
# Non-official mirror kept for reference:
# export UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple/
export UV_DEFAULT_INDEX=https://pypi.org/simple
uv sync --extra dev --extra doc-loaders --extra embedding-local --extra ocr --extra vector-db --extra cloud-api
echo "API dependencies installed."
echo

echo "=========================================="
echo "Step 2: Verify PyTorch"
echo "=========================================="
python -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', getattr(torch.cuda, 'is_available', lambda: False)())"
uv pip install "numpy>=1.24.0,<2.0" --force-reinstall --python "$PROJECT_ROOT/api/.venv/bin/python" >/dev/null 2>&1
echo "CPU PyTorch is installed by default."
echo "Use ./scripts/setup/upgrade_torch_cuda.sh to switch this environment to CUDA 12.4."
echo

echo "=========================================="
echo "Step 3: Install Web dependencies"
echo "=========================================="
cd "$PROJECT_ROOT/web"
if [ ! -f "package.json" ]; then
    echo "Missing package.json in $PROJECT_ROOT/web"
    exit 1
fi

# Verify Node.js version meets engines requirement
NODE_MAJOR=$(node -e "console.log(process.versions.node.split('.')[0])")
if [ "$NODE_MAJOR" -lt 20 ]; then
    echo "[WARN] Node.js $(node -v) is below the minimum required version (>= 20)."
    echo "       Unexpected lockfile changes or install failures may occur."
fi

if [ -f "package-lock.json" ]; then
    echo "Lockfile detected. Running npm ci for a clean, reproducible install..."
    # Non-official mirror kept for reference:
    # if ! npm ci --registry=https://registry.npmmirror.com; then
    if ! npm ci --registry=https://registry.npmjs.org; then
        echo "npm ci failed. Falling back to npm install..."
        # Non-official mirror kept for reference:
        # npm install --registry=https://registry.npmmirror.com
        npm install --registry=https://registry.npmjs.org

        # Warn if lockfile was modified by npm install (version mismatch)
        if ! git diff --quiet package-lock.json 2>/dev/null; then
            echo "[WARN] package-lock.json was modified by npm install."
            echo "       This usually means your npm version differs from the one that generated the lockfile."
            echo "       If this is unintended, run: git checkout -- package-lock.json"
        fi
    fi
else
    echo "No package-lock.json found. Running npm install..."
    # Non-official mirror kept for reference:
    # npm install --registry=https://registry.npmmirror.com
    npm install --registry=https://registry.npmjs.org
fi

echo "Verifying top-level npm dependencies..."
npm ls --depth=0

echo "Building the Web app to verify all imports resolve..."
npm run build
echo "Web dependencies installed and verified."
echo

echo "=========================================="
echo "Installation completed"
echo "=========================================="
echo
echo "Start services with:"
echo "  ./scripts/start/start.sh"
echo "Optional CUDA upgrade:"
echo "  ./scripts/setup/upgrade_torch_cuda.sh"
echo
