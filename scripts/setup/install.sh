#!/bin/bash

# RAG Workbench 一键安装依赖脚本
# 支持 Linux 和 macOS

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

# 检查 uv 是否安装
echo "📦 检查 uv 是否安装..."
if ! command -v uv &> /dev/null; then
    echo "❌ uv 未安装，正在安装..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
    echo "✅ uv 安装完成"
else
    echo "✅ uv 已安装"
fi

# 检查 npm 是否安装
echo "📦 检查 npm 是否安装..."
if ! command -v npm &> /dev/null; then
    echo "❌ npm 未安装，请先安装 Node.js"
    exit 1
else
    echo "✅ npm 已安装"
fi

echo ""
echo "=========================================="
echo "安装 API 依赖..."
echo "=========================================="
echo "📁 切换到 API 目录: $PROJECT_ROOT/api"
cd "$PROJECT_ROOT/api"
if [ -f "pyproject.toml" ]; then
    echo "正在使用 uv 安装 API 依赖..."
    uv sync
    echo "✅ API 依赖安装完成"
else
    echo "❌ 未找到 pyproject.toml 文件"
    exit 1
fi

echo ""
echo "=========================================="
echo "安装 Web 依赖..."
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

echo ""
echo "=========================================="
echo "✅ 所有依赖安装完成！"
echo "=========================================="
echo ""
echo "下一步："
echo "  运行 ./scripts/start/start.sh 启动服务"
echo ""

