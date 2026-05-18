#!/bin/bash

# RAG Workbench 数据库备份脚本（PostgreSQL）
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -e

echo "=========================================="
echo "RAG Workbench 数据库备份（PostgreSQL）"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

ENV_FILE="$PROJECT_ROOT/api/.env"
OUTPUT_FILE="$PROJECT_ROOT/api/sql/rag_workbench_backup.sql"

if [ ! -f "$ENV_FILE" ]; then
    echo "未找到配置文件: $ENV_FILE"
    exit 1
fi

echo "读取数据库配置..."

# 读取 .env 文件中的数据库配置
eval "$(grep -v '^#' "$ENV_FILE" | grep -v '^$' | grep '^DB_' | sed 's/^/export /')"

if [ -z "$DB_HOST" ] || [ -z "$DB_PORT" ] || [ -z "$DB_USER" ] || [ -z "$DB_NAME" ] || [ -z "$DB_PASSWORD" ]; then
    echo ".env 中缺少必要的数据库配置项"
    exit 1
fi

echo "  主机: $DB_HOST"
echo "  端口: $DB_PORT"
echo "  用户: $DB_USER"
echo "  数据库: $DB_NAME"
echo ""

# 兼容 macOS Postgres.app 安装路径（默认 18 版本）
POSTGRES_APP_BIN="/Applications/Postgres.app/Contents/Versions/18/bin"
if [ -x "$POSTGRES_APP_BIN/pg_dump" ]; then
    export PATH="$POSTGRES_APP_BIN:$PATH"
fi

# 检查 pg_dump 命令是否存在
if ! command -v pg_dump &> /dev/null; then
    echo "未找到 pg_dump 命令"
    echo "请安装 PostgreSQL 客户端工具"
    echo ""
    echo "macOS 安装方式:"
    echo "  brew install postgresql"
    echo ""
    echo "Ubuntu/Debian 安装方式:"
    echo "  sudo apt-get install postgresql-client"
    exit 1
fi

# 确保 sql 目录存在
SQL_DIR="$(dirname "$OUTPUT_FILE")"
if [ ! -d "$SQL_DIR" ]; then
    mkdir -p "$SQL_DIR"
fi

echo "开始备份数据库..."
echo ""
echo "排除数据表（仅保留结构）:"
echo "  - chat_sessions, messages, message_retrieval_details"
echo "  - evaluation_tasks, evaluation_runs, evaluation_results"
echo "  - eval_sets, eval_questions"
echo ""

# 设置 PGPASSWORD 环境变量避免密码提示
export PGPASSWORD="$DB_PASSWORD"

# 执行备份（错误输出到单独文件）
if pg_dump \
    -h "$DB_HOST" \
    -p "$DB_PORT" \
    -U "$DB_USER" \
    -d "$DB_NAME" \
    --clean \
    --if-exists \
    --column-inserts \
    --no-owner \
    --no-acl \
    --format=plain \
    --encoding=UTF8 \
    --exclude-table-data='chat_sessions' \
    --exclude-table-data='messages' \
    --exclude-table-data='message_retrieval_details' \
    --exclude-table-data='evaluation_tasks' \
    --exclude-table-data='evaluation_runs' \
    --exclude-table-data='evaluation_results' \
    --exclude-table-data='eval_sets' \
    --exclude-table-data='eval_questions' \
    > "$OUTPUT_FILE" 2>"$OUTPUT_FILE.err"; then

    unset PGPASSWORD
    rm -f "$OUTPUT_FILE.err"

    if [ -f "$OUTPUT_FILE" ] && [ -s "$OUTPUT_FILE" ]; then
        FILE_SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
        echo "备份完成！"
        echo "  输出文件: $OUTPUT_FILE"
        echo "  文件大小: $FILE_SIZE"
        echo ""
        echo "恢复命令:"
        echo "  PGPASSWORD=你的密码 psql -h $DB_HOST -p $DB_PORT -U $DB_USER -d $DB_NAME < 备份文件.sql"
        echo ""
    else
        echo "备份文件未生成或为空"
        exit 1
    fi
else
    unset PGPASSWORD
    echo "数据库备份失败"
    echo "错误信息:"
    cat "$OUTPUT_FILE.err" 2>/dev/null || echo "无法读取错误日志"
    rm -f "$OUTPUT_FILE" "$OUTPUT_FILE.err" 2>/dev/null
    exit 1
fi
