#!/bin/bash
# lite_platform 数据库初始化脚本
# 用途：执行 SQL 初始化脚本，创建数据库表和种子数据

set -e

echo "=========================================="
echo "  RAG Workbench - lite_platform 数据库初始化"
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

echo "🔍 检查数据库连接..."
if ! nc -z "$DB_HOST" "${DB_PORT:-5432}" 2>/dev/null; then
    echo "⚠️  无法连接到 PostgreSQL ($DB_HOST:$DB_PORT)"
    echo "   请确保 PostgreSQL 已启动"
    exit 1
fi

echo "✅ 数据库连接正常"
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
        SELECT 'users' AS table_name, COUNT(*) AS row_count FROM platform.users
        UNION ALL
        SELECT 'llm_config', COUNT(*) FROM platform.llm_config
        UNION ALL
        SELECT 'embedding_models', COUNT(*) FROM platform.embedding_models
        UNION ALL
        SELECT 'rerank_config', COUNT(*) FROM platform.rerank_config
        UNION ALL
        SELECT 'document_loaders', COUNT(*) FROM platform.document_loaders
        UNION ALL
        SELECT 'chunking_strategies', COUNT(*) FROM platform.chunking_strategies
        UNION ALL
        SELECT 'vector_database', COUNT(*) FROM platform.vector_database;"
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