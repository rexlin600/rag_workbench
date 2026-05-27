#!/bin/bash
# lite_graphrag_app 安装脚本
# 用途：安装依赖、初始化数据库

set -e

echo "=========================================="
echo "  RAG Workbench - lite_graphrag_app 安装"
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

# 安装依赖
echo "📦 安装 Python 依赖..."
uv sync --extra dev
echo "✅ 依赖安装完成"
echo ""

# 初始化数据库
echo "🗄️  初始化数据库..."
echo "⚠️  确保已启动 PostgreSQL 和 Redis 服务"
echo ""

read -p "是否初始化数据库？(y/N) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    uv run python -c "
from core.database import engine
from sqlmodel import SQLModel
from models import *
print('创建数据库表...')
SQLModel.metadata.create_all(engine)
print('✅ 数据库初始化完成')
"
else
    echo "⏭️  跳过数据库初始化"
fi

echo ""
echo "=========================================="
echo "  ✅ lite_graphrag_app 安装完成！"
echo "=========================================="
echo ""
echo "🚀 启动服务："
echo "   ../setup/start.sh"
echo ""
echo "🌐 访问地址："
echo "   API: http://localhost:8080"
echo "   API Docs: http://localhost:8080/docs"
echo ""
