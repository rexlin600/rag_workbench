"""pgvector 策略共享工具：连接管理与集合（表）元信息。

集合即 ``rag_vectors`` schema 下的表：
    id text PRIMARY KEY / content text / embedding vector(dim) / metadata jsonb
度量类型与描述写入表注释（COMMENT ON TABLE），形如 ``metric=COSINE;description=xxx``。
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import unquote, urlparse

logger = logging.getLogger(__name__)

SCHEMA_NAME = "rag_vectors"

# 距离度量 → pgvector 操作符 / 索引 opclass
METRIC_OPERATOR = {"COSINE": "<=>", "L2": "<->", "IP": "<#>"}
METRIC_OPCLASS = {"COSINE": "vector_cosine_ops", "L2": "vector_l2_ops", "IP": "vector_ip_ops"}


def normalize_metric(metric: str | None) -> str:
    m = (metric or "COSINE").strip().upper()
    alias = {"COSINE": "COSINE", "IP": "IP", "INNER_PRODUCT": "IP", "DOTPRODUCT": "IP", "L2": "L2", "EUCLIDEAN": "L2"}
    return alias.get(m, "COSINE")


def build_connect_kwargs(config: dict[str, Any]) -> dict[str, Any]:
    """由配置行参数构造 psycopg2 连接参数；留空则回退本服务 DATABASE_URL。

    独立实例（host 非空）的账号/密码经凭据链解析（credential_id 显式绑定，
    凭据库唯一合法源）；``parameters`` 中不再携带敏感明文。
    """
    host = str(config.get("host") or "").strip()
    if not host:
        from foundation.infra.config import DATABASE_URL

        parsed = urlparse(DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://"))
        return {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 5432,
            "dbname": (parsed.path or "/postgres").lstrip("/") or "postgres",
            "user": unquote(parsed.username or "postgres"),
            "password": unquote(parsed.password or ""),
        }
    from foundation.engine.provider.credentials import resolve_runtime_credential

    cred = resolve_runtime_credential(config) or {}
    return {
        "host": host,
        "port": int(config.get("port") or 5432),
        "dbname": str(config.get("database") or "postgres"),
        "user": str(cred.get("username") or config.get("username") or "postgres"),
        "password": str(cred.get("password") or config.get("password") or ""),
    }


def connect(config: dict[str, Any]):
    """建立 psycopg2 连接，并确保 rag_vectors schema 与 pgvector 扩展就绪。

    autocommit=True：策略侧均为独立语句（读查询 / 幂等 DDL），避免 SELECT
    之后事务悬挂（idle in transaction）阻塞其他连接的 DDL。
    """
    import psycopg2

    kwargs = build_connect_kwargs(config)
    kwargs["connect_timeout"] = 5
    conn = psycopg2.connect(**kwargs)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_NAME}")
    return conn


def quote_ident(name: str) -> str:
    """标识符安全引用（集合名即表名，来自用户输入）。"""
    return '"' + str(name).replace('"', '""') + '"'


def qualified_table(collection_name: str) -> str:
    return f"{SCHEMA_NAME}.{quote_ident(collection_name)}"


def parse_metric_from_comment(comment: str | None) -> str:
    if not comment:
        return "COSINE"
    match = re.search(r"metric=([A-Za-z2]+)", comment)
    return normalize_metric(match.group(1)) if match else "COSINE"


def parse_description_from_comment(comment: str | None) -> str:
    if not comment:
        return ""
    match = re.search(r"description=(.*)$", comment, re.DOTALL)
    return match.group(1).strip() if match else ""


def fetch_collection_meta(cur, collection_name: str) -> tuple[int | None, str, str, int]:
    """读取集合的 (dimension, metric, description, count)；表不存在时 dimension 为 None。"""
    table = qualified_table(collection_name)
    cur.execute(
        "SELECT obj_description(%s::regclass, 'pg_class')",
        (f"{SCHEMA_NAME}.{collection_name}",),
    )
    row = cur.fetchone()
    comment = row[0] if row else None
    cur.execute(
        """
        SELECT format_type(a.atttypid, a.atttypmod)
        FROM pg_attribute a
        WHERE a.attrelid = %s::regclass AND a.attname = 'embedding' AND NOT a.attisdropped
        """,
        (f"{SCHEMA_NAME}.{collection_name}",),
    )
    type_row = cur.fetchone()
    dimension = 0
    if type_row and type_row[0]:
        match = re.search(r"vector\((\d+)\)", type_row[0])
        dimension = int(match.group(1)) if match else 0
    cur.execute(f"SELECT count(*) FROM {table}")
    count = cur.fetchone()[0]
    return dimension, parse_metric_from_comment(comment), parse_description_from_comment(comment), count


def to_vector_literal(vector: list[float]) -> str:
    """pgvector 文本字面量：[1,2,3]，SQL 中以 %s::vector 绑定。"""
    return "[" + ",".join(repr(float(v)) for v in vector) + "]"


def metric_display(metric: str) -> str:
    return {"COSINE": "Cosine", "IP": "DotProduct", "L2": "Euclidean"}.get(metric, metric)
