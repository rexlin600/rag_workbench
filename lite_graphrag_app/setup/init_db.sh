#!/bin/bash
# lite_graphrag_app 数据库初始化脚本
# 用途：执行 SQL 初始化脚本，创建数据库表和种子数据

set -e

echo "=========================================="
echo "  RAG Workbench - lite_graphrag_app 数据库初始化"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/../api"
echo "📍 当前目录: $(pwd)"
echo ""

# 检查 .env 文件
if [ ! -f ".env" ]; then
    echo "❌ .env 文件不存在，请先运行："
    echo "   ./setup.sh"
    exit 1
fi

# 加载环境变量
export $(grep -v '^#' .env | xargs)

echo "🔍 检查依赖服务..."

# 检查 PostgreSQL
if ! nc -z "$DB_HOST" "${DB_PORT:-5432}" 2>/dev/null; then
    echo "⚠️  无法连接到 PostgreSQL ($DB_HOST:$DB_PORT)"
    echo "   请确保 PostgreSQL 已启动"
    exit 1
fi

# 检查 Redis
if ! nc -z "$REDIS_HOST" "${REDIS_PORT:-6379}" 2>/dev/null; then
    echo "⚠️  无法连接到 Redis ($REDIS_HOST:$REDIS_PORT)"
    echo "   请确保 Redis 已启动"
    exit 1
fi

# 检查 lite_platform 服务
if ! nc -z "${PLATFORM_BASE_URL//*}" 8081 2>/dev/null; then
    echo "⚠️  无法连接到 lite_platform ($PLATFORM_BASE_URL)"
    echo "   请确保 lite_platform 已启动"
    echo "   提示: lite_platform 的数据库必须先初始化"
    exit 1
fi

echo "✅ 依赖服务检查通过"
echo ""

# 初始化数据库
echo "🗄️  初始化数据库..."
echo "   执行 SQL 文件: ../sql/init.sql"
echo ""

if [ -f "../sql/init.sql" ]; then
    PGPASSWORD="${DB_PASSWORD}" psql -h "$DB_HOST" -p "${DB_PORT:-5432}" -U "$DB_USER" -d "$DB_NAME" -f ../sql/init.sql

    if [ $? -eq 0 ]; then
        echo ""
        echo "✅ 数据库初始化完成"
        echo ""
        echo "📊 初始化统计："
        PGPASSWORD="${DB_PASSWORD}" psql -h "$DB_HOST" -p "${DB_PORT:-5432}" -U "$DB_USER" -d "$DB_NAME" -c "
        SELECT 'prompt_template' AS table_name, COUNT(*) AS row_count FROM graphrag.prompt_template
        UNION ALL
        SELECT 'qa_config_defaults', COUNT(*) FROM graphrag.qa_config_defaults;"
    else
        echo "❌ 数据库初始化失败"
        exit 1
    fi
else
    echo "❌ SQL 文件不存在: ../sql/init.sql"
    exit 1
fi

echo ""
echo "=========================================="
echo "  ✅ 数据库初始化完成！"
echo "=========================================="