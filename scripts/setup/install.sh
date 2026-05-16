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
uv sync --extra dev
echo "API dependencies installed."
echo

echo "=========================================="
echo "Step 2: Install PyTorch"
echo "=========================================="
if [[ "$OSTYPE" == "darwin"* ]]; then
    ARCH="$(uname -m)"
    if [[ "$ARCH" == "arm64" ]]; then
        echo "Detected macOS Apple Silicon. Installing PyTorch 2.6.0."
        uv pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
    else
        echo "Detected macOS Intel. Installing PyTorch 2.2.2."
        uv pip install torch==2.2.2 torchvision==0.17.2 torchaudio==2.2.2
    fi
elif [[ "$OSTYPE" == "linux"* ]]; then
    echo "Detected Linux. Installing PyTorch CUDA 12.4 build."
    uv pip install pip --python "$PROJECT_ROOT/api/.venv/bin/python" 2>/dev/null
    "$PROJECT_ROOT/api/.venv/bin/python" -m pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --force-reinstall -i https://download.pytorch.org/whl/cu124
else
    echo "Unknown platform. Installing the generic PyTorch build."
    uv pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
fi
python -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', getattr(torch.cuda, 'is_available', lambda: False)())"
echo "PyTorch installed."
echo

echo "=========================================="
echo "Step 3: Install Web dependencies"
echo "=========================================="
cd "$PROJECT_ROOT/web"
if [ ! -f "package.json" ]; then
    echo "Missing package.json in $PROJECT_ROOT/web"
    exit 1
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
echo
