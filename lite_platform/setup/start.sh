#!/bin/bash
# lite_platform 启动脚本
# 用途：启动后端服务

set -e

echo "=========================================="
echo "  启动 lite_platform 后端服务"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/../api"
echo "📍 当前目录: $(pwd)"
echo ""

# 检查 .env 文件
if [ ! -f ".env" ]; then
    echo "❌ .env 文件不存在，请先运行："
    echo "   cd ../setup && ./setup.sh"
    exit 1
fi

# 检查 PostgreSQL 和 Redis
echo "🔍 检查依赖服务..."
if ! nc -z "$DB_HOST" "${DB_PORT:-5432}" 2>/dev/null; then
    echo "⚠️  无法连接到 PostgreSQL ($DB_HOST:$DB_PORT)"
    echo "   请确保 PostgreSQL 已启动"
    exit 1
fi

if ! nc -z "$REDIS_HOST" "${REDIS_PORT:-6379}" 2>/dev/null; then
    echo "⚠️  无法连接到 Redis ($REDIS_HOST:$REDIS_PORT)"
    echo "   请确保 Redis 已启动"
    exit 1
fi

echo "✅ 依赖服务检查通过"
echo ""

# 启动服务
echo "🚀 启动 FastAPI 服务..."
echo "   Host: ${HOST:-0.0.0.0}"
echo "   Port: ${PORT:-8081}"
echo ""

uv run uvicorn main:app \
    --host ${HOST:-0.0.0.0} \
    --port ${PORT:-8081} \
    --reload \
    --timeout-graceful-shutdown 3 \
    --log-level warning
