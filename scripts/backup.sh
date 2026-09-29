#!/usr/bin/env bash
# RAG Workbench 数据库备份
# 用法: ./scripts/backup.sh
# 读取 src/rag_workbench/.env 的 DB_*，覆盖写入:
#   sql/schema.sql  无状态 RAG 核心表 DDL（不导出历史用户、会话或长期记忆表）
#   sql/init.sql    目录型种子（不含会话、评测运行史或 collection 实例）
#
# 可选环境变量 DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME 可覆盖 .env。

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
    graph_schema_type
    sys_user
    cfg_users
    users
)

DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${DB_USER:-postgres}"
DB_NAME="${DB_NAME:-rag_workbench}"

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
        printf -v "$key" '%s' "$value"
        export "$key"
    done < "$file"
}

cleanup() {
    rm -f "$SCHEMA_TMP" "$INIT_TMP"
}
trap cleanup EXIT

require_cmd() {
    if ! command -v "$1" >/dev/null 2>&1; then
        error "未找到 $1，请安装 PostgreSQL 客户端"
        exit 1
    fi
}

dump_tables() {
    local mode="$1"
    local outfile="$2"
    shift 2
    local -a dump_args tables_args=()
    dump_args=(
        -h "$DB_HOST"
        -p "$DB_PORT"
        -U "$DB_USER"
        --no-owner
        --no-privileges
    )
    if pg_dump --help 2>/dev/null | grep -q -- '--no-comments'; then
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
    pg_dump "${dump_args[@]}" "${tables_args[@]}" "$DB_NAME" > "$outfile"
}

format_dumps() {
    SCHEMA_TABLES_CSV="$(IFS=','; echo "${SCHEMA_TABLES[*]}")" \
    SEED_TABLES_CSV="$(IFS=','; echo "${SEED_TABLES[*]}")" \
    DROP_TABLES_CSV="$(IFS=','; echo "${DROP_TABLES[*]}")" \
    python3 - "$SCHEMA_TMP" "$SCHEMA_SQL" "$INIT_TMP" "$INIT_SQL" <<'PY'
from __future__ import annotations

import os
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
    mem0_rename_sql = """\
-- ---------------------------------------------------------------------------
-- mem0 向量表由运行时创建，不纳入业务 DROP。
-- 旧前缀 graphrag_mem0_* → rag_mem0_*（幂等；覆盖各 embedding 维度及 _entities）。
-- ---------------------------------------------------------------------------
DO $$
DECLARE
    rec RECORD;
    new_name text;
    new_cnt bigint;
BEGIN
    FOR rec IN
        SELECT c.relname AS old_name
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind = 'r'
          AND c.relname LIKE 'graphrag_mem0_%'
        ORDER BY CASE WHEN c.relname LIKE '%_entities' THEN 0 ELSE 1 END, c.relname
    LOOP
        new_name := replace(rec.old_name, 'graphrag_mem0_', 'rag_mem0_');
        IF to_regclass(format('public.%I', new_name)) IS NOT NULL THEN
            EXECUTE format('SELECT count(*) FROM public.%I', new_name) INTO new_cnt;
            IF new_cnt <> 0 THEN
                RAISE EXCEPTION
                    '无法将 public.% 重命名为 %：目标表已存在且非空',
                    rec.old_name, new_name;
            END IF;
            EXECUTE format('DROP TABLE public.%I', new_name);
        END IF;
    END LOOP;

    FOR rec IN
        SELECT c.relname AS old_name
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind = 'r'
          AND c.relname LIKE 'graphrag_mem0_%'
        ORDER BY c.relname
    LOOP
        new_name := replace(rec.old_name, 'graphrag_mem0_', 'rag_mem0_');
        EXECUTE format('ALTER TABLE public.%I RENAME TO %I', rec.old_name, new_name);
    END LOOP;

    FOR rec IN
        SELECT c.relname AS old_name, c.relkind
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('i', 'S')
          AND c.relname LIKE '%graphrag_mem0_%'
        ORDER BY c.relkind, c.relname
    LOOP
        new_name := replace(rec.old_name, 'graphrag_mem0_', 'rag_mem0_');
        IF to_regclass(format('public.%I', new_name)) IS NOT NULL THEN
            CONTINUE;
        END IF;
        IF rec.relkind = 'i' THEN
            EXECUTE format('ALTER INDEX public.%I RENAME TO %I', rec.old_name, new_name);
        ELSE
            EXECUTE format('ALTER SEQUENCE public.%I RENAME TO %I', rec.old_name, new_name);
        END IF;
    END LOOP;
END $$;"""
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


def format_init(raw: str) -> str:
    stmts = split_statements(strip_dump(raw))
    by_table: dict[str, list[str]] = defaultdict(list)
    for stmt in stmts:
        if SETVAL_RE.match(stmt):
            continue
        m = INSERT_RE.match(stmt)
        if not m:
            continue
        by_table[m.group(1)].append(add_overriding(stmt))

    out: list[str] = [
        "-- RAG Workbench 目录型种子",
        "-- 由 scripts/backup.sh 根据当前数据库生成",
        "-- 先跑 schema.sql，再跑本文件。",
        "-- 写入 LLM / Embedding / 向量库、loader、切块、prompt、问答默认、rerank、web search、图谱词表。",
        "-- 不含会话、评测运行史、collection 实例。",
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
require_cmd pg_dump
require_cmd python3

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
