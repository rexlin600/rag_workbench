"""图数据库连接探针：为「测试连接」提供各引擎类型的可达性检查。

neo4j：Bolt 协议（neo4j 驱动 verify_connectivity 真连接）。Memgraph /
FalkorDB / NebulaGraph 已从支持范围剔除（catalog.REMOVED_TYPES），
存量行经列表过滤不再触达本探针。
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


def _bolt_verify(uri: str, user: str | None, password: str) -> None:
    """同步 Bolt 连通验证（在线程池中执行，connection_timeout 5s）。"""
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        uri,
        auth=(user or "neo4j", password) if password else None,
        connection_timeout=5,
    )
    try:
        driver.verify_connectivity()
    finally:
        driver.close()


async def _bolt_probe(
    uri: str, user: str | None, password: str
) -> tuple[bool, str, int | None]:
    started = time.perf_counter()
    try:
        try:
            import neo4j  # noqa: F401
        except ImportError:
            return False, "neo4j 驱动未安装", None
        await asyncio.to_thread(_bolt_verify, uri, user, password)
        latency_ms = int((time.perf_counter() - started) * 1000)
        return True, "连接成功", latency_ms
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[:200], None


async def test_graph_store_connection(
    engine_type: str, params: dict[str, Any]
) -> tuple[bool, str, int | None]:
    """按引擎类型分发探针。返回 (是否成功, 人类可读消息, 延迟毫秒)。"""
    params = params or {}
    engine_type = (engine_type or "neo4j").strip().lower()
    uri = (params.get("uri") or "").strip()
    user = params.get("user") or None
    password = params.get("password") or ""

    if engine_type == "neo4j":
        if not uri:
            return False, "缺少 Bolt 连接地址（uri）", None
        ok, msg, latency = await _bolt_probe(uri, user, password)
        if ok:
            return True, f"Neo4j {msg}", latency
        return False, f"Neo4j 连接失败：{msg}", None
    return False, f"不支持的图数据库类型: {engine_type}", None
