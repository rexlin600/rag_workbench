#!/bin/bash
# DocStudio 数据库备份脚本
# 用途：备份当前数据库状态并覆盖 sql/init.sql

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="$SCRIPT_DIR/src/doc_studio"
INIT_SQL="$SCRIPT_DIR/sql/init.sql"

# DocStudio 的所有业务表都位于 platform schema 下，备份仅限该 schema
DB_SCHEMA="platform"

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
DB_NAME="doc_studio"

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
echo "  DocStudio — 数据库备份"
echo "=========================================="
echo ""
info "数据库: ${DB_NAME}"
info "Schema: ${DB_SCHEMA}"
info "地址:   ${DB_HOST}:${DB_PORT}"
info "用户:   ${DB_USER}"
info "目标:   ${INIT_SQL}"
echo ""

# ── 执行备份 ──────────────────────────────────────────

# 使用 pg_dump 备份
# --clean: 包含删除旧对象的语句
# --if-exists: 删除时增加 IF EXISTS
# --no-owner: 不包含所有者变更语句
# --no-privileges: 不包含权限分配语句
# --plain: 输出纯文本 SQL
# --schema: 如果有特定 schema 需求可以增加 --schema=graphrag (如果 doc_studio 也使用了 schema)

# 注意：如果数据库需要密码，建议设置 PGPASSWORD 环境变量或使用 .pgpass 文件
# 这里为了安全不直接在脚本中处理 DB_PASSWORD 赋值给 PGPASSWORD 的自动逻辑（除非用户设置了）

if [ ! -z "${DB_PASSWORD:-}" ]; then
    export PGPASSWORD="${DB_PASSWORD}"
fi

echo "正在执行备份..."
if pg_dump -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" \
    --clean --if-exists --no-owner --no-privileges \
    --schema="${DB_SCHEMA}" \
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
    echo "  3. 是否需要输入密码（可尝试设置 PGPASSWORD 环境变量）"
    exit 1
fi
