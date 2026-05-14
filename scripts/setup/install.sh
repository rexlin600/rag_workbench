#!/bin/bash

# RAG Workbench 依赖安装脚本
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -e

echo "=========================================="
echo "RAG Workbench 依赖安装"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "切换到项目根目录: $PROJECT_ROOT"
cd "$PROJECT_ROOT"

echo "检查工具安装..."
if ! command -v uv &> /dev/null; then
    echo "正在安装 uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
fi
echo "uv 已就绪"

if ! command -v npm &> /dev/null; then
    echo "未找到 npm，请先安装 Node.js"
    exit 1
fi
echo "npm 已就绪"
echo ""

echo "安装 API 基础依赖..."
cd "$PROJECT_ROOT/api"
if [ -f "pyproject.toml" ]; then
    uv sync --extra dev
else
    echo "未找到 pyproject.toml"
    exit 1
fi
echo "基础依赖安装完成"
echo ""

echo "安装 PyTorch..."
if [[ "$OSTYPE" == "darwin"* ]]; then
    # 检测架构
    ARCH=$(uname -m)
    if [[ "$ARCH" == "arm64" ]]; then
        echo "检测到 macOS (Apple Silicon)，安装 PyTorch 2.6.0"
        uv pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
    else
        echo "检测到 macOS (Intel)，安装 PyTorch 2.2.2（Intel Mac 不支持 2.6.0）"
        uv pip install torch==2.2.2 torchvision==0.17.2 torchaudio==2.2.2
    fi
elif [[ "$OSTYPE" == "linux"* ]]; then
    echo "检测到 Linux，安装 CUDA 12.4 版本"
    uv pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --index-url https://download.pytorch.org/whl/cu124
else
    echo "未知系统，安装通用版本"
    uv pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
fi
echo "PyTorch 安装完成"
echo ""

echo "安装 Web 依赖..."
cd "$PROJECT_ROOT/web"
if [ -f "package.json" ]; then
    npm install
else
    echo "未找到 package.json"
    exit 1
fi
echo "Web 依赖安装完成"
echo ""

echo "=========================================="
echo "所有依赖安装完成！"
echo "=========================================="
echo ""
echo "验证安装:"
echo "  python -c \"import torch; print(torch.__version__); print(torch.cuda.is_available() if hasattr(torch, 'cuda') else 'N/A')\""
echo ""
echo "启动服务:"
echo "  运行 ./scripts/start/start.sh"
echo ""
