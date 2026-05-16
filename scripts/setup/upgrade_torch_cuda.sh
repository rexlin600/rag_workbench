#!/bin/bash

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -euo pipefail

echo "=========================================="
echo "Upgrade PyTorch to CUDA 12.4"
echo "=========================================="
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PYTHON_EXE="$PROJECT_ROOT/api/.venv/bin/python"

if [ ! -f "$PYTHON_EXE" ]; then
    echo "Missing virtual environment: $PYTHON_EXE"
    echo "Run ./scripts/setup/install.sh first."
    exit 1
fi

echo "Installing CUDA 12.4 build from the official PyTorch index..."
uv pip install pip --python "$PYTHON_EXE" >/dev/null 2>&1
"$PYTHON_EXE" -m pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --force-reinstall --index-url https://download.pytorch.org/whl/cu124

echo "Pinning numpy to a compatible 1.x release..."
uv pip install "numpy>=1.24.0,<2.0" --force-reinstall --python "$PYTHON_EXE" >/dev/null 2>&1

echo "Verifying PyTorch..."
"$PYTHON_EXE" -c "import torch; print('PyTorch:', torch.__version__); print('CUDA Available:', getattr(torch.cuda, 'is_available', lambda: False)())"

echo "CUDA upgrade completed."
echo
