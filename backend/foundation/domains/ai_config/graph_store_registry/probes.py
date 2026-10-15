"""图数据库连接探针：为「测试连接」提供各引擎类型的可达性检查。

neo4j / memgraph：Bolt 协议（neo4j 驱动 verify_connectivity 真连接）；
falkordb / nebula：专用适配器未接入，退化为 host:port TCP 探测，
并在消息中注明适配状态。
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
from urllib.parse import urlparse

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


def _tcp_probe(host: str, port: int) -> tuple[bool, str]:
    import socket

    try:
        with socket.create_connection((host, int(port)), timeout=5):
            return True, f"端口可达（{host}:{port}）"
    except OSError as e:
        return False, f"端口不可达（{host}:{port}）：{e}"


def _split_host_port(uri: str, default_port: int) -> tuple[str, int]:
    parsed = urlparse(uri if "//" in uri else f"//{uri}")
    return (parsed.hostname or uri), int(parsed.port or default_port)


async def test_graph_store_connection(
    engine_type: str, params: dict[str, Any]
) -> tuple[bool, str, int | None]:
    """按引擎类型分发探针。返回 (是否成功, 人类可读消息, 延迟毫秒)。"""
    params = params or {}
    engine_type = (engine_type or "neo4j").strip().lower()
    uri = (params.get("uri") or "").strip()
    user = params.get("user") or None
    password = params.get("password") or ""

    if engine_type in ("neo4j", "memgraph"):
        if not uri:
            return False, "缺少 Bolt 连接地址（uri）", None
        ok, msg, latency = await _bolt_probe(uri, user, password)
        label = "Memgraph" if engine_type == "memgraph" else "Neo4j"
        if ok:
            return True, f"{label} {msg}", latency
        return False, f"{label} 连接失败：{msg}", None

    # 专用适配器未接入的引擎：TCP 探测 + 状态注明
    if engine_type == "falkordb":
        host = (params.get("host") or uri or "localhost").strip()
        port = int(params.get("port") or 6379)
    elif engine_type == "nebula":
        host = (params.get("host") or uri or "localhost").strip()
        port = int(params.get("port") or 9669)
    else:
        return False, f"不支持的图数据库类型: {engine_type}", None
    if "//" in host:
        host, port = _split_host_port(host, port)
    ok, msg = await asyncio.to_thread(_tcp_probe, host, port)
    if ok:
        return True, f"端口可达（{host}:{port}）；专用适配器待接入，构图/查询暂不可用", None
    return False, msg, None
