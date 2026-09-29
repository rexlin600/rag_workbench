#!/usr/bin/env bash
# RAG Workbench 数据库备份
# 用法: ./scripts/backup.sh
# 读取 src/rag_workbench/.env 的 DB_*，覆盖写入:
#   sql/schema.sql  无状态 RAG 核心表 DDL（不导出历史用户、会话或长期记忆表）
#   sql/init.sql    目录型种子（不含会话、评测运行史或 collection 实例）
#
# 可选环境变量 DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME 可覆盖 .env。
# 宿主机没有 pg_dump 时，自动复用 docker compose 中 PostgreSQL 容器的客户端。

set -euo pipefail

export LANG="${LANG:-C.UTF-8}"
export LC_ALL="${LC_ALL:-C.UTF-8}"
export PATH="/Applications/Postgres.app/Contents/Versions/18/bin:/Applications/Postgres.app/Contents/Versions/17/bin:/Applications/Postgres.app/Contents/Versions/16/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC_DIR="$ROOT_DIR/src/rag_workbench"
SQL_DIR="$ROOT_DIR/sql"
SCHEMA_SQL="$SQL_DIR/schema.sql"
INIT_SQL="$SQL_DIR/init.sql"
SCHEMA_TMP="$SQL_DIR/.schema.sql.tmp"
INIT_TMP="$SQL_DIR/.init.sql.tmp"
DB_SCHEMA="public"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn()  { echo -e "${YELLOW}[!]${NC} $*"; }
error() { echo -e "${RED}[✗]${NC} $*"; }

# 与 sql/schema.sql 建表顺序一致
SCHEMA_TABLES=(
    cfg_llm_config
    cfg_embedding_config
    cfg_vector_database
    cfg_rerank_config
    cfg_prompt_template
    cfg_web_search_config
    studio_document_loaders
    studio_chunking_strategies
    studio_collection_metadata
    studio_pipeline_artifacts
    studio_pipeline_jobs
    rag_qa_config_defaults
    eval_sets
    eval_set_items
    eval_runs
    eval_run_items
    rag_llm_cache
    graph_schema_type
    graph_build_state
)

# 与 sql/init.sql 种子表一致；不含会话、评测运行史、collection 实例
SEED_TABLES=(
    cfg_llm_config
    cfg_vector_database
    cfg_embedding_config
    studio_document_loaders
    studio_chunking_strategies
    cfg_prompt_template
    rag_qa_config_defaults
    cfg_rerank_config
    cfg_web_search_config
    graph_schema_type
)

# DROP 顺序：子表在前；穿插无前缀旧表名，便于从旧结构重建
DROP_TABLES=(
    eval_run_items
    eval_run_metadata
    eval_runs
    eval_set_items
    eval_sets
    eval_config
    rag_message_retrieval_details
    message_retrieval_details
    rag_messages
    messages
    rag_chat_sessions
    chat_sessions
    rag_user_memory_profiles
    user_memory_profiles
    rag_qa_config_defaults
    qa_config_defaults
    cfg_prompt_template
    prompt_template
    cfg_rerank_config
    rerank_config
    cfg_web_search_config
    web_search_config
    studio_pipeline_artifacts
    studio_pipeline_jobs
    studio_batch_embed_tasks
    batch_embed_tasks
    studio_collection_metadata
    collection_metadata
    studio_chunking_strategies
    chunking_strategies
    studio_document_loaders
    document_loaders
    cfg_embedding_config
    embedding_config
    cfg_llm_config
    llm_config
    cfg_vector_database
    vector_database
    rag_llm_cache
    graph_build_state
    graph_schema_type
    sys_user
    cfg_users
    users
)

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

dump_tables() {
    local mode="$1"
    local outfile="$2"
    shift 2
    local -a dump_args tables_args=()
    dump_args=(
        --no-owner
        --no-privileges
    )
    if "${PG_DUMP_CMD[@]}" --help 2>/dev/null | grep -q -- '--no-comments'; then
        dump_args+=(--no-comments)
    fi
    if [[ "$mode" == "schema" ]]; then
        dump_args+=(--schema-only)
    else
        dump_args+=(--data-only --column-inserts)
    fi
    local table
    for table in "$@"; do
        tables_args+=(-t "${DB_SCHEMA}.${table}")
    done
    "${PG_DUMP_CMD[@]}" "${dump_args[@]}" "${tables_args[@]}" "$DB_NAME" > "$outfile"
}

format_dumps() {
    SCHEMA_TABLES_CSV="$(IFS=','; echo "${SCHEMA_TABLES[*]}")" \
    SEED_TABLES_CSV="$(IFS=','; echo "${SEED_TABLES[*]}")" \
    DROP_TABLES_CSV="$(IFS=','; echo "${DROP_TABLES[*]}")" \
    python3 - "$SCHEMA_TMP" "$SCHEMA_SQL" "$INIT_TMP" "$INIT_SQL" <<'PY'
from __future__ import annotations

import os
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

schema_raw_path, schema_dest, init_raw_path, init_dest = sys.argv[1:5]
schema_tables = [t for t in os.environ["SCHEMA_TABLES_CSV"].split(",") if t]
seed_tables = [t for t in os.environ["SEED_TABLES_CSV"].split(",") if t]
drop_tables = [t for t in os.environ["DROP_TABLES_CSV"].split(",") if t]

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


def strip_dump(text: str) -> str:
    kept: list[str] = []
    for line in text.splitlines():
        if SKIP_LINE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept).strip() + "\n"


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


def column_name(col: str) -> str:
    return col.strip().split(None, 1)[0]


def apply_identity(col: str) -> str:
    col = re.sub(r"\s+NOT NULL\b", "", col, count=1)
    if re.search(r"\bGENERATED BY DEFAULT AS IDENTITY\b", col):
        return col
    return re.sub(
        r"^(\S+\s+.+)$",
        lambda m: m.group(1) + " GENERATED BY DEFAULT AS IDENTITY",
        col,
        count=1,
    )


def apply_pk(col: str) -> str:
    if re.search(r"\bPRIMARY KEY\b", col):
        return col
    return col + " PRIMARY KEY"


CREATE_TABLE_RE = re.compile(
    r"^CREATE TABLE public\.(\w+)\s*\((.*)\)\s*;$",
    re.S,
)
IDENTITY_RE = re.compile(
    r"^ALTER TABLE public\.(\w+)\s+ALTER COLUMN (\w+)\s+ADD GENERATED BY DEFAULT AS IDENTITY\b",
    re.S,
)
CONSTRAINT_RE = re.compile(
    r"^ALTER TABLE ONLY public\.(\w+)\s+ADD CONSTRAINT (\w+)\s+(PRIMARY KEY|UNIQUE|CHECK)\s*(.*);$",
    re.S,
)
INDEX_RE = re.compile(
    r"^CREATE (UNIQUE )?INDEX (\w+) ON public\.(\w+)\b",
)
INSERT_RE = re.compile(r"^INSERT INTO public\.(\w+)\s*\((.*?)\)\s*VALUES\b", re.S)
SETVAL_RE = re.compile(r"^SELECT pg_catalog\.setval\(")

SECTION_TITLES = (
    ("cfg_", "cfg_ 共享配置"),
    ("studio_", "studio_ 文档加工"),
    ("rag_", "rag_ 问答"),
    ("eval_", "eval_ 评测"),
)


def section_title(table: str) -> str | None:
    for prefix, title in SECTION_TITLES:
        if table.startswith(prefix):
            return title
    return None


def format_schema(raw: str) -> str:
    stmts = split_statements(strip_dump(raw))
    creates: dict[str, str] = {}
    identities: dict[str, set[str]] = defaultdict(set)
    constraints: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    indexes: dict[str, list[str]] = defaultdict(list)
    leftovers: list[str] = []

    for stmt in stmts:
        m = CREATE_TABLE_RE.match(stmt)
        if m:
            creates[m.group(1)] = m.group(2).strip()
            continue
        m = IDENTITY_RE.match(stmt)
        if m:
            identities[m.group(1)].add(m.group(2))
            continue
        m = CONSTRAINT_RE.match(stmt)
        if m:
            constraints[m.group(1)].append((m.group(2), m.group(3), m.group(4).strip()))
            continue
        m = INDEX_RE.match(stmt)
        if m:
            indexes[m.group(3)].append(stmt if stmt.endswith(";") else stmt + ";")
            continue
        if SETVAL_RE.match(stmt):
            continue
        leftovers.append(stmt)

    drop_sql = ",\n    ".join(f"public.{name}" for name in drop_tables)
    out: list[str] = [
        "-- RAG Workbench public DDL",
        "-- 由 scripts/backup.sh 根据当前数据库生成",
        "-- 用法：psql -d rag_workbench -f sql/schema.sql && psql -d rag_workbench -f sql/init.sql",
        "-- 不 DROP SCHEMA public；只删除并重建本应用业务表。",
        "-- 表前缀：cfg_ 共享配置 / studio_ 文档加工 / rag_ 问答 / eval_ 评测。",
        "-- DROP 同时列出已移除的历史表名，确保 fresh schema 不遗留有状态数据。",
        "",
        "CREATE EXTENSION IF NOT EXISTS vector;",
        "",
        "-- 长期记忆运行时数据由外部业务系统管理，不在本 schema 中处理。",
        "",
        "-- ---------------------------------------------------------------------------",
        "-- 仅删除本应用业务表；历史长期记忆表由独立迁移脚本删除。",
        "-- ---------------------------------------------------------------------------",
        "DROP TABLE IF EXISTS",
        f"    {drop_sql}",
        "CASCADE;",
        "",
    ]

    current_section = None
    missing = [t for t in schema_tables if t not in creates]
    if missing:
        raise SystemExit("schema dump 缺少表: " + ", ".join(missing))

    for table in schema_tables:
        title = section_title(table)
        if title and title != current_section:
            current_section = title
            out.append("-- ===========================================================================")
            out.append(f"-- {title}")
            out.append("-- ===========================================================================")
            out.append("")

        cols = split_columns(creates[table])
        table_constraints: list[str] = []
        pk_cols: list[str] | None = None
        for name, kind, rest in constraints[table]:
            if kind == "PRIMARY KEY":
                pk_cols = [c.strip() for c in rest.strip("()").split(",")]
            else:
                table_constraints.append(f"CONSTRAINT {name} {kind} {rest}".rstrip(";"))

        new_cols: list[str] = []
        for col in cols:
            cname = column_name(col)
            if cname in identities[table]:
                col = apply_identity(col)
                if pk_cols == [cname]:
                    col = apply_pk(col)
                    pk_cols = None
            new_cols.append(col)

        if pk_cols:
            table_constraints.insert(0, f"PRIMARY KEY ({', '.join(pk_cols)})")

        pieces = new_cols + table_constraints
        out.append(f"CREATE TABLE public.{table} (")
        for i, piece in enumerate(pieces):
            comma = "," if i < len(pieces) - 1 else ""
            out.append(f"    {piece}{comma}")
        out.append(");")
        out.append("")
        for idx in indexes[table]:
            out.append(idx)
            out.append("")

    if leftovers:
        out.append("-- 未内联的其它 DDL")
        out.extend(leftovers)
        out.append("")

    return "\n".join(out).rstrip() + "\n"


def add_overriding(stmt: str) -> str:
    if "OVERRIDING SYSTEM VALUE" in stmt:
        return stmt
    return INSERT_RE.sub(
        r"INSERT INTO public.\1 (\2)\nOVERRIDING SYSTEM VALUE\nVALUES",
        stmt,
        count=1,
    )


def sql_literal_text(value: str) -> str | None:
    value = value.strip()
    if value.upper() == "NULL":
        return None
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value.lower()


def keep_seed_row(table: str, stmt: str) -> bool:
    """只保留可复用目录数据，排除软删行和知识库实例覆盖。"""
    match = INSERT_RE.match(stmt)
    values_match = re.search(r"\bVALUES\s*\((.*)\);?$", stmt, re.S)
    if not match or not values_match:
        return False
    columns = [column.strip() for column in split_columns(match.group(2))]
    values = split_columns(values_match.group(1))
    if len(columns) != len(values):
        raise SystemExit(f"无法解析 {table} 的 INSERT：列数与值数不一致")
    row = {column: sql_literal_text(value) for column, value in zip(columns, values)}

    if row.get("deleted_flag") == "true":
        return False
    if table == "graph_schema_type":
        return row.get("collection_name") == "" and row.get("origin") == "preset"
    if table == "rag_qa_config_defaults":
        return row.get("is_active") == "true"
    return True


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


def sanitize_seed_row(table: str, stmt: str) -> str:
    """移除本地实例绑定和凭据，避免把运行态秘密固化到初始化文件。"""
    match = INSERT_RE.match(stmt)
    values_match = re.search(r"\bVALUES\s*\((.*)\);?$", stmt, re.S)
    if not match or not values_match:
        return stmt
    columns = [column.strip() for column in split_columns(match.group(2))]
    values = split_columns(values_match.group(1))
    positions = {column: index for index, column in enumerate(columns)}

    if table == "cfg_vector_database" and "parameters" in positions:
        index = positions["parameters"]
        raw_json = sql_literal_text(values[index])
        if raw_json:
            scrubbed = scrub_json_secrets(json.loads(raw_json))
            values[index] = quote_sql_text(
                json.dumps(scrubbed, ensure_ascii=False, separators=(",", ":"))
            )

    if table == "rag_qa_config_defaults" and "knowledge_base" in positions:
        values[positions["knowledge_base"]] = "NULL"

    prefix = stmt[: values_match.start(1)]
    return prefix + ", ".join(values) + ");"


def format_init(raw: str) -> str:
    stmts = split_statements(strip_dump(raw))
    by_table: dict[str, list[str]] = defaultdict(list)
    for stmt in stmts:
        if SETVAL_RE.match(stmt):
            continue
        m = INSERT_RE.match(stmt)
        if not m:
            continue
        table = m.group(1)
        if keep_seed_row(table, stmt):
            by_table[table].append(add_overriding(sanitize_seed_row(table, stmt)))

    out: list[str] = [
        "-- RAG Workbench 目录型种子",
        "-- 由 scripts/backup.sh 根据当前数据库生成",
        "-- 先跑 schema.sql，再跑本文件。",
        "-- 写入 LLM / Embedding / 向量库、loader、切块、prompt、问答默认、rerank、web search、图谱词表。",
        "-- 不含会话、评测运行史、collection 实例或运行时凭据。",
        "-- DataGrip 可整文件执行。",
        "",
    ]
    for table in seed_tables:
        rows = by_table.get(table, [])
        if not rows:
            continue
        for row in rows:
            out.append(row)
            out.append("")

    out.append("-- 对齐 IDENTITY")
    for table in seed_tables:
        out.append(
            "SELECT setval(pg_get_serial_sequence('public.{table}', 'id'), "
            "COALESCE((SELECT MAX(id) FROM public.{table}), 1), true);".format(table=table)
        )
    out.append("")
    return "\n".join(out)


Path(schema_dest).write_text(format_schema(Path(schema_raw_path).read_text()), encoding="utf-8")
Path(init_dest).write_text(format_init(Path(init_raw_path).read_text()), encoding="utf-8")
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
echo "  RAG Workbench — schema / init 备份"
echo "=========================================="
echo ""
info "数据库: ${DB_NAME}"
info "Schema: ${DB_SCHEMA}"
info "地址:   ${DB_HOST}:${DB_PORT}"
info "用户:   ${DB_USER}"
info "目标:   ${SCHEMA_SQL}"
info "        ${INIT_SQL}"
echo ""

resolve_pg_dump

info "1/2 导出业务表 DDL"
dump_tables schema "$SCHEMA_TMP" "${SCHEMA_TABLES[@]}"

info "2/2 导出目录种子数据"
dump_tables data "$INIT_TMP" "${SEED_TABLES[@]}"

format_dumps

schema_bytes="$(wc -c < "$SCHEMA_SQL" | tr -d ' ')"
init_bytes="$(wc -c < "$INIT_SQL" | tr -d ' ')"
echo ""
info "已写入 ${SCHEMA_SQL}  (${schema_bytes} bytes)"
info "已写入 ${INIT_SQL}    (${init_bytes} bytes)"
echo "=========================================="
