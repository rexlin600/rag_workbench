#!/bin/bash

# 启动后端服务脚本

echo "🚀 启动 RAG Workbench 后端服务..."

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# 获取项目根目录（backend 的父目录）
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# 虚拟环境路径
VENV_PATH="$PROJECT_ROOT/venv/langchain"

# 切换到 backend 目录
cd "$SCRIPT_DIR/.."

# 检查虚拟环境
if [ ! -d "$VENV_PATH" ]; then
    echo "📦 创建虚拟环境..."
    python3 -m venv "$VENV_PATH"
fi

# 激活虚拟环境
echo "🔧 激活虚拟环境..."
source "$VENV_PATH/bin/activate"

# 安装依赖
if [ ! -f "$VENV_PATH/.installed" ]; then
    echo "📥 安装依赖..."
    pip install -r requirements.txt
    touch "$VENV_PATH/.installed"
fi

# 启动服务
echo "🌟 启动 FastAPI 服务..."
echo "服务地址: http://localhost:4000"
echo "API 文档: http://localhost:4000/docs"
echo ""
python main.py
