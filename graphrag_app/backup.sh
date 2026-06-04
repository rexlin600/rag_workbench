#!/bin/bash
# GraphragApp 数据库备份脚本
# 用途：备份当前数据库状态并覆盖 sql/init.sql

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="$SCRIPT_DIR/src/graphrag_app"
INIT_SQL="$SCRIPT_DIR/sql/init.sql"

# GraphragApp 的所有业务表都位于 graphrag schema 下，备份仅限该 schema
DB_SCHEMA="graphrag"

# ── 颜色 ──────────────────────────────────────────────
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

# ── 准备配置 ──────────────────────────────────────────

# 默认值
DB_HOST="localhost"
DB_PORT="5432"
DB_USER="postgres"
DB_NAME="graphrag_app"

# 尝试从 .env 加载
if [ -f "$SRC_DIR/.env" ]; then
    # 读取以 DB_ 开头的变量
    while IFS='=' read -r key value; do
        if [[ $key == DB_* ]]; then
            export "$key=$value"
        fi
    done < <(grep '^DB_' "$SRC_DIR/.env" | sed 's/[[:space:]]*//g')
fi

# 检查 pg_dump 是否可用
if ! command -v pg_dump >/dev/null 2>&1; then
    error "未找到 pg_dump 工具，请安装 PostgreSQL 客户端工具"
    exit 1
fi

echo "=========================================="
echo "  GraphragApp — 数据库备份"
echo "=========================================="
echo ""
info "数据库: ${DB_NAME}"
info "Schema: ${DB_SCHEMA}"
info "地址:   ${DB_HOST}:${DB_PORT}"
info "用户:   ${DB_USER}"
info "目标:   ${INIT_SQL}"
echo ""

# ── 执行备份 ──────────────────────────────────────────

if [ ! -z "${DB_PASSWORD:-}" ]; then
    export PGPASSWORD="${DB_PASSWORD}"
fi

echo "正在执行备份..."
if pg_dump -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" \
    --clean --if-exists --no-owner --no-privileges \
    --schema="${DB_SCHEMA}" \
    --exclude-table-data="${DB_SCHEMA}.chat_sessions" \
    --exclude-table-data="${DB_SCHEMA}.messages" \
    --exclude-table-data="${DB_SCHEMA}.message_retrieval_details" \
    "${DB_NAME}" > "${INIT_SQL}.tmp"; then
    
    mv "${INIT_SQL}.tmp" "${INIT_SQL}"
    info "备份成功并已覆盖 ${INIT_SQL}"
    echo ""
else
    rm -f "${INIT_SQL}.tmp"
    error "备份失败"
    echo "请检查："
    echo "  1. 数据库是否正在运行"
    echo "  2. .env 中的连接信息是否正确"
    echo "  3. 是否需要输入密码"
    exit 1
fi
