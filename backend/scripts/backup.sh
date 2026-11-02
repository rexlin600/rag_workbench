#!/usr/bin/env bash
# RAG Workbench 数据库全量备份
# 用法: ./scripts/backup.sh
# 读取 .env 的 DB_*，覆盖写入:
#   sql/schema.sql  全部用户 schema 的完整 DDL（public / rag_vectors 及未来新增 schema 自动纳入）
#   sql/init.sql    目录/配置类种子数据（显式白名单：提示词模板/解析引擎/本地存储/
#                   模型同步目录/图谱词表预设；模型配置、凭据、向量库等环境相关
#                   配置与知识库实例/文档/任务等运行时数据不入种子；
#                   问答预设不再内置种子，用户自建预设属于运行态数据）
#
# 可选环境变量 DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME 可覆盖 .env。
# 宿主机没有 pg_dump 时，自动复用 docker compose 中 PostgreSQL 容器的客户端。

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"
export PATH="/Applications/Postgres.app/Contents/Versions/18/bin:/Applications/Postgres.app/Contents/Versions/17/bin:/Applications/Postgres.app/Contents/Versions/16/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"                  # backend/
ROOT_DIR="$(cd "$BACKEND_DIR/.." && pwd)"                    # 仓库根
SRC_DIR="$BACKEND_DIR"
SQL_DIR="$BACKEND_DIR/sql"
SCHEMA_SQL="$SQL_DIR/schema.sql"
INIT_SQL="$SQL_DIR/init.sql"
SCHEMA_TMP="$SQL_DIR/.schema.sql.tmp"
INIT_TMP="$SQL_DIR/.init.sql.tmp"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

load_db_env() {
    local file="$SRC_DIR/.env"
    [[ -f "$file" ]] || return 0
    local line key value
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ "$line" =~ ^[[:space:]]*# ]] && continue
        [[ "$line" =~ ^[[:space:]]*DB_(HOST|PORT|USER|PASSWORD|NAME)= ]] || continue
        key="${line%%=*}"
        value="${line#*=}"
        key="${key#"${key%%[![:space:]]*}"}"
        key="${key%"${key##*[![:space:]]}"}"
        value="${value#"${value%%[![:space:]]*}"}"
        value="${value%"${value##*[![:space:]]}"}"
        if [[ "$value" == \"*\" && "$value" == *\" ]]; then
            value="${value:1:${#value}-2}"
        elif [[ "$value" == \'*\' && "$value" == *\' ]]; then
            value="${value:1:${#value}-2}"
        fi
        if [[ -z "${!key+x}" ]]; then
            printf -v "$key" '%s' "$value"
            export "$key"
        fi
    done < "$file"
}

cleanup() {
    rm -f "$SCHEMA_TMP" "$INIT_TMP"
}
trap cleanup EXIT

declare -a PG_DUMP_CMD=()

resolve_pg_dump() {
    if command -v pg_dump >/dev/null 2>&1; then
        PG_DUMP_CMD=(pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER")
        info "导出客户端: $(command -v pg_dump)"
        return
    fi

    if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
        error "未找到可用的 pg_dump，Docker 也未运行"
        exit 1
    fi

    local container_id
    container_id=$(docker compose -p rag-workbench --env-file "$SRC_DIR/.env" \
        -f "$ROOT_DIR/docker-compose.yml" ps -q postgres 2>/dev/null || true)
    if [[ -z "$container_id" ]]; then
        error "未找到运行中的 PostgreSQL 容器；请先运行 ./scripts/infra.sh up"
        exit 1
    fi
    PG_DUMP_CMD=(docker exec -e "PGPASSWORD=${DB_PASSWORD:-}" "$container_id" \
        pg_dump -h 127.0.0.1 -p 5432 -U "$DB_USER")
    info "导出客户端: PostgreSQL 容器 (${container_id:0:12})"
}

# 全量导出：不加 -t / -n 过滤，pg_dump 默认覆盖除系统 schema 外的所有用户 schema 与表。
dump_full() {
    local mode="$1"
    local outfile="$2"
    local -a dump_args=(--no-owner --no-privileges)
    if [[ "$mode" == "schema" ]]; then
        # 保留 COMMENT ON（rag_vectors 集合表的 metric/description 存于表注释）
        dump_args+=(--schema-only)
    else
        dump_args+=(--data-only --column-inserts)
    fi
    "${PG_DUMP_CMD[@]}" "${dump_args[@]}" "$DB_NAME" > "$outfile"
}

format_dumps() {
    python3 - "$SCHEMA_TMP" "$SCHEMA_SQL" "$INIT_TMP" "$INIT_SQL" <<'PY'
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

schema_raw_path, schema_dest, init_raw_path, init_dest = sys.argv[1:5]

# 丢弃 pg_dump 的会话设置与 psql 元命令（恢复时由 psql 默认值接管）
SKIP_LINE = re.compile(
    r"""^(
        SET\s|
        SELECT\s+pg_catalog\.set_config|
        \\restrict|
        \\unrestrict|
        --
    )""",
    re.X,
)

CREATE_SCHEMA_RE = re.compile(r"^CREATE SCHEMA (\S+);$")
CREATE_TABLE_RE = re.compile(r"^CREATE TABLE (\S+) \($")
INSERT_RE = re.compile(r"^INSERT INTO (\S+)\s*\((.*?)\)\s*VALUES\b", re.S)


def strip_preamble(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not SKIP_LINE.match(line))


def collapse_blanks(text: str) -> str:
    out: list[str] = []
    blank = False
    for line in text.splitlines():
        if not line.strip():
            if blank:
                continue
            blank = True
            out.append("")
        else:
            blank = False
            out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out)


def process_schema(raw: str) -> str:
    table_refs: list[str] = []
    lines: list[str] = []
    for line in raw.splitlines():
        if SKIP_LINE.match(line):
            continue
        m = CREATE_SCHEMA_RE.match(line)
        if m:
            # 幂等化：init-db 重放时 schema 已存在
            lines.append(f"CREATE SCHEMA IF NOT EXISTS {m.group(1)};")
            continue
        m = CREATE_TABLE_RE.match(line)
        if m:
            table_refs.append(m.group(1))
        lines.append(line)

    body = collapse_blanks("\n".join(lines)).strip()

    out: list[str] = [
        "-- RAG Workbench 全量 schema 备份",
        "-- 由 scripts/backup.sh 根据当前数据库生成",
        "-- 覆盖全部用户 schema（public / rag_vectors 及未来新增）的完整 DDL，无需维护表清单。",
        "-- 用法：psql -d rag_workbench -f sql/schema.sql && psql -d rag_workbench -f sql/init.sql",
        "-- 重建前仅 DROP 本应用数据表（保留 schema 与扩展），CASCADE 兜底序列/索引等依赖。",
        "",
    ]
    if table_refs:
        out.append("DROP TABLE IF EXISTS")
        for i, ref in enumerate(table_refs):
            comma = "," if i < len(table_refs) - 1 else ""
            out.append(f"    {ref}{comma}")
        out.append("CASCADE;")
        out.append("")
    out.append(body)
    return "\n".join(out).rstrip() + "\n"


def split_statements(sql: str) -> list[str]:
    buf: list[str] = []
    stmts: list[str] = []
    for line in sql.splitlines():
        if not line.strip() and not buf:
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            stmts.append("\n".join(buf).strip())
            buf = []
    if buf:
        stmts.append("\n".join(buf).strip())
    return [s for s in stmts if s]


def split_columns(body: str) -> list[str]:
    cols: list[str] = []
    buf: list[str] = []
    depth = 0
    in_single = False
    i = 0
    while i < len(body):
        ch = body[i]
        if in_single:
            buf.append(ch)
            if ch == "'" and i + 1 < len(body) and body[i + 1] == "'":
                buf.append(body[i + 1])
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            col = "".join(buf).strip()
            if col:
                cols.append(col)
            buf = []
        else:
            buf.append(ch)
        i += 1
    col = "".join(buf).strip()
    if col:
        cols.append(col)
    return cols


SENSITIVE_PARAMETER_NAMES = {
    "access_key",
    "api_key",
    "apikey",
    "password",
    "secret",
    "secret_key",
    "token",
}


def scrub_json_secrets(value: object) -> object:
    if isinstance(value, list):
        return [scrub_json_secrets(item) for item in value]
    if not isinstance(value, dict):
        return value

    scrubbed = {key: scrub_json_secrets(item) for key, item in value.items()}
    parameter_name = str(scrubbed.get("name", "")).lower()
    if parameter_name in SENSITIVE_PARAMETER_NAMES and "value" in scrubbed:
        scrubbed["value"] = ""
    for key in list(scrubbed):
        if key.lower() in SENSITIVE_PARAMETER_NAMES:
            scrubbed[key] = ""
    return scrubbed


def quote_sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def scrub_ai_vector_db(stmt: str) -> str:
    """脱敏 ai_vector_databases.parameters 中的连接凭据，避免把运行态秘密固化到备份文件。"""
    match = INSERT_RE.match(stmt)
    if not match or match.group(1) != "public.ai_vector_databases":
        return stmt
    values_match = re.search(r"\bVALUES\s*\((.*)\);?$", stmt, re.S)
    if not values_match:
        return stmt
    columns = [c.strip() for c in split_columns(match.group(2))]
    values = split_columns(values_match.group(1))
    positions = {column: index for index, column in enumerate(columns)}
    if "parameters" not in positions or len(columns) != len(values):
        return stmt

    index = positions["parameters"]
    raw_json = values[index].strip()
    if raw_json.upper() == "NULL":
        return stmt
    if len(raw_json) < 2 or not (raw_json[0] == raw_json[-1] == "'"):
        return stmt
    try:
        parsed = json.loads(raw_json[1:-1].replace("''", "'"))
    except ValueError:
        return stmt
    scrubbed = scrub_json_secrets(parsed)
    values[index] = quote_sql_text(
        json.dumps(scrubbed, ensure_ascii=False, separators=(",", ":"))
    )
    prefix = stmt[: values_match.start(1)]
    return prefix + ", ".join(values) + ");"


# 种子白名单：只有目录/配置类表进 init.sql。此前用黑名单排除运行时表，
# 新增运行时表漏登记时曾被整表固化进种子（kb_job_queue、知识库实例、聊天记录等），
# 故改为白名单口径——未列名的表默认不入种子。
# （阶段 6 收窄：模型配置/凭据/向量库等环境相关配置与 qa_configs 不再做种子，
# 任务场景已迁 ai_llm_tasks 且默认零数据；新环境经模型目录 CatalogPicker 重建。
# 问答预设已下线内置场景，qa_presets 不再入种子——预设由用户自建，属运行态数据。）
SEED_TABLE_NAMES = {
    "ai_prompt_templates",
    "ai_parsing_engines",
    "ai_file_storages",
    "sync_model_catalog",
    "sync_provider_profile",
    "graph_schema_type",
}


def is_seed_data(qualified: str) -> bool:
    """只把目录/配置类表纳入 init.sql；运行时/易失数据与非 public 集合表一律不入。"""
    schema, sep, table = qualified.partition(".")
    if not sep or schema != "public":
        return False  # rag_vectors 等集合表属于集合实例数据
    return table in SEED_TABLE_NAMES


# 逐行过滤：这些表同时承载「目录/预设」与「运行态用户数据」，只有前者属于种子。
# graph_schema_type：collection_name='' 为预设词表包，collection_name=<集合名>
# 为按集合维护的用户词表——整表导出会把验收/测试残留（曾出现
# collection_name='词表验收测试库' 的已删除行）固化进 init.sql。
ROW_FILTERED_SEED_TABLES = {"public.graph_schema_type"}


def is_seed_row(qualified: str, stmt: str) -> bool:
    """表级过滤之外的逐行过滤；返回 False 表示该行属于运行态数据、不应入种子。

    解析失败时保守放行（True）：宁可多导一行由测试兜底，也不静默丢目录数据。
    """
    if qualified not in ROW_FILTERED_SEED_TABLES:
        return True
    match = INSERT_RE.match(stmt)
    if not match:
        return True
    values_match = re.search(r"\bVALUES\s*\((.*)\);?$", stmt, re.S)
    if not values_match:
        return True
    columns = [c.strip() for c in split_columns(match.group(2))]
    values = split_columns(values_match.group(1))
    if "collection_name" not in columns or len(columns) != len(values):
        return True
    return values[columns.index("collection_name")].strip() == "''"


def process_init(raw: str) -> str:
    kept: list[str] = []
    included_tables: list[str] = []
    for stmt in split_statements(strip_preamble(raw)):
        m = INSERT_RE.match(stmt)
        if not m:
            # 丢弃 pg_dump 自带的 setval，末尾按纳入表统一重写，避免污染被排除表的序列
            continue
        qualified = m.group(1)
        if not is_seed_data(qualified):
            continue
        if not is_seed_row(qualified, stmt):
            continue
        if qualified not in included_tables:
            included_tables.append(qualified)
        kept.append(scrub_ai_vector_db(stmt))

    out: list[str] = [
        "-- RAG Workbench 目录/配置种子数据",
        "-- 由 scripts/backup.sh 根据当前数据库生成",
        "-- 先跑 schema.sql，再跑本文件。",
        "-- 仅纳入目录/配置类表（显式白名单）：ai_prompt_templates、ai_parsing_engines、",
        "--   ai_file_storages、sync_model_catalog、sync_provider_profile、",
        "--   graph_schema_type（仅预设词表行）。",
        "-- 模型配置/凭据/向量库/编排配置/任务模型等环境相关数据与知识库实例/文档/",
        "--   任务/评测/聊天等运行时数据均不入种子（新环境经目录 CatalogPicker 重建）。",
        "-- 问答预设不含内置种子：qa_presets 属运行态数据、不入种子，预设由用户自建。",
        "-- 不含知识库实例/文档/流水线任务与产物/评测/聊天/图谱等运行时数据，",
        "--   也不含 rag_vectors 集合表等集合实例数据。",
        "-- graph_schema_type 仅导出预设词表包（collection_name=''），",
        "--   按集合维护的用户词表属于运行态数据，不入种子。",
        "-- 凭据已脱敏：password / api_key / secret / token 等参数值置空。",
        "-- DataGrip 可整文件执行。",
        "",
    ]
    for stmt in kept:
        out.append(stmt)
        out.append("")

    if included_tables:
        # 无 id 序列的表（如 sync_provider_profile 以 provider 为自然键）自动跳过：
        # pg_get_serial_sequence 对「列不存在」抛 undefined_column、对「无序列」返回
        # NULL，两种情况都归一为跳过，避免重放时 "column id does not exist"
        out.append("-- 对齐 IDENTITY / 序列")
        for table in included_tables:
            out.append(
                "DO $$\n"
                "DECLARE _seq text;\n"
                "BEGIN\n"
                "  BEGIN\n"
                "    _seq := pg_get_serial_sequence('{t}', 'id');\n"
                "  EXCEPTION WHEN undefined_column THEN\n"
                "    _seq := NULL;\n"
                "  END;\n"
                "  IF _seq IS NOT NULL THEN\n"
                "    PERFORM setval(_seq, COALESCE((SELECT MAX(id) FROM {t}), 1), true);\n"
                "  END IF;\n"
                "END $$;".format(t=table)
            )
        out.append("")

    return "\n".join(out).rstrip() + "\n"


Path(schema_dest).write_text(process_schema(Path(schema_raw_path).read_text()), encoding="utf-8")
Path(init_dest).write_text(process_init(Path(init_raw_path).read_text()), encoding="utf-8")
PY
}

load_db_env
: "${DB_HOST:=localhost}"
: "${DB_PORT:=5432}"
: "${DB_USER:=postgres}"
: "${DB_NAME:=rag_workbench}"
export DB_HOST DB_PORT DB_USER DB_NAME

if ! command -v python3 >/dev/null 2>&1; then
    error "未找到 python3"
    exit 1
fi

if [[ -n "${DB_PASSWORD:-}" ]]; then
    export PGPASSWORD="${DB_PASSWORD}"
fi

mkdir -p "$SQL_DIR"

echo "=========================================="
echo "  RAG Workbench — schema 全量 / init 目录备份"
echo "=========================================="
echo ""
info "数据库: ${DB_NAME}"
info "地址:   ${DB_HOST}:${DB_PORT}"
info "用户:   ${DB_USER}"
info "目标:   ${SCHEMA_SQL}"
info "        ${INIT_SQL}"
echo ""

resolve_pg_dump

info "1/2 导出全部用户 schema DDL"
dump_full schema "$SCHEMA_TMP"

info "2/2 导出数据（仅保留目录/配置种子）"
dump_full data "$INIT_TMP"

format_dumps

schema_bytes="$(wc -c < "$SCHEMA_SQL" | tr -d ' ')"
init_bytes="$(wc -c < "$INIT_SQL" | tr -d ' ')"
echo ""
info "已写入 ${SCHEMA_SQL}  (${schema_bytes} bytes)"
info "已写入 ${INIT_SQL}    (${init_bytes} bytes)"
echo "=========================================="
