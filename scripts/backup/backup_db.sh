#!/bin/bash

# RAG Workbench 数据库备份脚本
# 支持 Linux 和 macOS

export LANG=C.UTF-8
export LC_ALL=C.UTF-8
set -e

echo "=========================================="
echo "RAG Workbench 数据库备份"
echo "=========================================="
echo ""

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

ENV_FILE="$PROJECT_ROOT/api/.env"
OUTPUT_FILE="$PROJECT_ROOT/api/sql/rag_workbench.sql"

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

# 检查 mysqldump 命令是否存在
if ! command -v mysqldump &> /dev/null; then
    echo "未找到 mysqldump 命令"
    echo "请安装 MySQL 客户端工具"
    echo ""
    echo "macOS 安装方式:"
    echo "  brew install mysql-client"
    echo ""
    echo "Ubuntu/Debian 安装方式:"
    echo "  sudo apt-get install mysql-client"
    exit 1
fi

# 确保 sql 目录存在
SQL_DIR="$(dirname "$OUTPUT_FILE")"
if [ ! -d "$SQL_DIR" ]; then
    mkdir -p "$SQL_DIR"
fi

echo "开始备份数据库..."
echo ""

# 执行备份
if mysqldump \
    -h"$DB_HOST" \
    -P"$DB_PORT" \
    -u"$DB_USER" \
    -p"$DB_PASSWORD" \
    --databases "$DB_NAME" \
    --add-drop-database \
    --add-drop-table \
    --single-transaction \
    --quick \
    --set-charset \
    --default-character-set=utf8mb4 \
    --routines \
    --events \
    > "$OUTPUT_FILE" 2>/dev/null; then

    if [ -f "$OUTPUT_FILE" ] && [ -s "$OUTPUT_FILE" ]; then
        FILE_SIZE=$(du -h "$OUTPUT_FILE" | cut -f1)
        echo "备份完成！"
        echo "  输出文件: $OUTPUT_FILE"
        echo "  文件大小: $FILE_SIZE"
        echo ""
        echo "恢复命令:"
        echo "  mysql -h$DB_HOST -P$DB_PORT -u$DB_USER -p < $OUTPUT_FILE"
        echo ""
    else
        echo "备份文件未生成或为空"
        exit 1
    fi
else
    echo "数据库备份失败"
    echo "请检查配置和连接"
    exit 1
fi
