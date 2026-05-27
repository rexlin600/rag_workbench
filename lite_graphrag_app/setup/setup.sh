#!/bin/bash
# lite_graphrag_app 环境准备脚本
# 用途：安装 Python 后端依赖

set -e

echo "=========================================="
echo "  RAG Workbench - lite_graphrag_app 环境准备"
echo "=========================================="
echo ""

# 检查 uv 是否安装
if ! command -v uv &> /dev/null; then
    echo "❌ uv 未安装，请先安装 uv："
    echo "   curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi

# 进入 API 目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/../api"
echo "📍 当前目录: $(pwd)"
echo ""

# 检查 .env 文件
if [ ! -f ".env" ]; then
    echo "📝 .env 文件不存在，从 .env.example 复制..."
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "⚠️  请编辑 .env 文件，配置必要的环境变量："
        echo "   - DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME（与 lite_platform 共用）"
        echo "   - REDIS_HOST, REDIS_PORT（与 lite_platform 共用）"
        echo "   - JWT_SECRET_KEY（必须与 lite_platform 保持一致）"
        echo "   - CAPABILITY_CLIENT_ID, CAPABILITY_CLIENT_SECRET"
        echo "   - PLATFORM_BASE_URL（指向 lite_platform 服务地址）"
        echo ""
        read -p "按 Enter 继续（请确保已配置 .env 文件）..."
    else
        echo "❌ .env.example 文件不存在，无法创建 .env"
        exit 1
    fi
fi

# 安装 Python 依赖
echo "📦 安装 Python 依赖..."
uv sync --extra dev
echo "✅ Python 依赖安装完成"
echo ""

echo "=========================================="
echo "  ✅ lite_graphrag_app 环境准备完成！"
echo "=========================================="
echo ""
echo "📋 后续步骤："
echo "   1. 确保 lite_platform 已启动: cd ../lite_platform/setup && ./start.sh"
echo "   2. 初始化数据库: psql -U postgres -d rag_workbench -f ../sql/init.sql"
echo "   3. 启动后端服务: ./start.sh"
echo "   4. 安装前端依赖: cd ../web && npm install"
echo "   5. 启动前端服务: cd ../web && npm run dev"
echo ""
