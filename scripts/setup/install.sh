#!/bin/bash

# ============================================
# RAG Workbench 依赖安装脚本
# ============================================
# 支持 Linux 和 macOS
# 自动检测平台并安装对应版本的 PyTorch
#
# 版本说明：
# - PyTorch 2.6.0 是当前最新稳定版（2025年1月）
# - Windows/Linux: CUDA 12.4 版本（GPU 加速）
# - macOS: CPU/MPS 版本（Apple Silicon 支持 MPS 加速）
#
# 安装的依赖：
# - 基础依赖：FastAPI、数据库、文档处理等
# - 嵌入依赖：PyTorch 2.6.0、transformers 等
# ============================================

# 设置 UTF-8 编码
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

set -e  # 遇到错误立即退出

echo "=========================================="
echo "RAG Workbench 依赖安装脚本"
echo "=========================================="
echo ""

# 获取脚本所在目录的父目录（项目根目录）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 脚本在 scripts/setup/ 下，需要往上两级到达项目根目录
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "📁 切换到项目根目录: $PROJECT_ROOT"
cd "$PROJECT_ROOT"

# ============================================
# 检查工具安装
# ============================================

echo ""
echo "=========================================="
echo "📦 检查工具安装"
echo "=========================================="

# 检查 uv
echo "📦 检查 uv 是否安装..."
if ! command -v uv &> /dev/null; then
    echo "❌ uv 未安装，正在安装..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
    echo "✅ uv 安装完成"
else
    echo "✅ uv 已安装"
fi

# 检查 npm
echo "📦 检查 npm 是否安装..."
if ! command -v npm &> /dev/null; then
    echo "❌ npm 未安装，请先安装 Node.js"
    exit 1
else
    echo "✅ npm 已安装"
fi

# ============================================
# 安装 API 基础依赖
# ============================================

echo ""
echo "=========================================="
echo "📦 安装 API 基础依赖"
echo "=========================================="
echo "📁 切换到 API 目录: $PROJECT_ROOT/api"
cd "$PROJECT_ROOT/api"
if [ -f "pyproject.toml" ]; then
    echo "正在使用 uv 安装基础依赖..."
    uv sync
    echo "✅ 基础依赖安装完成"
else
    echo "❌ 未找到 pyproject.toml 文件"
    exit 1
fi

# ============================================
# 安装嵌入模型依赖（PyTorch 2.6.0）
# ============================================

echo ""
echo "=========================================="
echo "🔥 安装嵌入模型依赖 (PyTorch 2.6.0)"
echo "=========================================="

# 检测操作系统
if [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS
    echo "📱 检测到 macOS 系统"
    echo "📦 安装 PyTorch 2.6.0 for macOS (CPU/MPS 版本)"
    echo ""
    echo "说明："
    echo "  - Apple Silicon (M1/M2/M3): 支持 MPS 加速"
    echo "  - Intel Mac: 使用 CPU（功能完整，性能较慢）"
    echo ""
    echo "📦 正在安装 PyTorch（可能需要几分钟）..."
    uv pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
    echo "✅ PyTorch 2.6.0 for macOS 安装完成"

elif [[ "$OSTYPE" == "linux"* ]]; then
    # Linux
    echo "🐧 检测到 Linux 系统"
    echo "📦 安装 PyTorch 2.6.0 + CUDA 12.4 for Linux"
    echo ""
    echo "说明："
    echo "  - 需要 NVIDIA 驱动和 CUDA 支持"
    echo "  - 优化用于服务器环境"
    echo ""
    echo "📦 正在安装 PyTorch（可能需要几分钟）..."
    uv pip install torch==2.6.0+cu124 torchvision==0.21.0+cu124 torchaudio==2.6.0+cu124 --index-url https://download.pytorch.org/whl/cu124
    echo "✅ PyTorch 2.6.0 + CUDA 12.4 for Linux 安装完成"

else
    echo "⚠️  未知操作系统: $OSTYPE"
    echo "📦 尝试安装通用版本..."
    uv pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0
fi

# ============================================
# 安装 Web 依赖
# ============================================

echo ""
echo "=========================================="
echo "🌐 安装 Web 依赖"
echo "=========================================="
echo "📁 切换到 Web 目录: $PROJECT_ROOT/web"
cd "$PROJECT_ROOT/web"
if [ -f "package.json" ]; then
    echo "正在使用 npm 安装 Web 依赖..."
    npm install
    echo "✅ Web 依赖安装完成"
else
    echo "❌ 未找到 package.json 文件"
    exit 1
fi

# ============================================
# 安装完成
# ============================================

echo ""
echo "=========================================="
echo "✅ 所有依赖安装完成！"
echo "=========================================="
echo ""
echo "PyTorch 安装信息:"
if [[ "$OSTYPE" == "darwin"* ]]; then
    echo "  - 版本: 2.6.0 for macOS"
    echo "  - 后端: CPU (Intel Mac) 或 MPS (Apple Silicon)"
elif [[ "$OSTYPE" == "linux"* ]]; then
    echo "  - 版本: 2.6.0 + CUDA 12.4"
    echo "  - 后端: GPU (NVIDIA CUDA)"
fi
echo "  - 特性: transformers 支持，语义切分等功能可用"
echo ""
echo "验证安装（可选）:"
echo "  python -c \"import torch; print('PyTorch:', torch.__version__); print('CUDA 可用:', torch.cuda.is_available() if hasattr(torch, 'cuda') else 'N/A')\""
echo ""
echo "下一步："
echo "  运行 ./scripts/start/start.sh 启动服务"
echo ""

