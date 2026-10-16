"""中间件健康探测（G6：PG / Redis / Milvus / Neo4j / MinIO）。

口径：
- 每项探测短超时（1~2s），任何失败不 5xx——统一标 degraded，指标里带原因；
- PG 查询探测（SELECT version() 同时取版本）；Redis ping + info(server)；
- Milvus / Neo4j 轻量连接探测（TCP 探活 / 图存储统计查询）；
- MinIO：仓库内无 MinIO 客户端，探测不可用 → status=down + 原因标注
  （draft status 枚举无 unknown，以指标 reason 说明「状态未知」语义，J1 待裁决）。
"""

from __future__ import annotations

import asyncio
import socket
import time

from sqlalchemy import text

from foundation.infra.logger import setup_logger
from server.routers.system.schemas import MiddlewareStatus

logger = setup_logger(__name__)

_PROBE_TIMEOUT_PG = 2.0
_PROBE_TIMEOUT_OTHER = 1.5


def _ok(component: str, metrics: dict) -> MiddlewareStatus:
    return MiddlewareStatus(component=component, status="up", metrics=metrics)


def _degraded(component: str, reason: str, metrics: dict | None = None) -> MiddlewareStatus:
    return MiddlewareStatus(
        component=component,
        status="degraded",
        metrics={**(metrics or {}), "reason": reason},
    )


def _version_tokens(raw: str) -> str:
    """'PostgreSQL 16.3 (…)' → '16.3'（取首个纯数字版本 token）。"""
    for token in str(raw or "").split():
        if token[:1].isdigit() and token.count(".") >= 1:
            return token
    return str(raw or "")[:32]


async def probe_postgresql() -> MiddlewareStatus:
    """PG 查询探测：SELECT version() 单查同时验证连通与版本。"""
    from foundation.infra.database import engine

    started = time.perf_counter()
    try:

        async def _query():
            async with engine.connect() as conn:
                return (await conn.execute(text("SELECT version()"))).scalar()

        raw = await asyncio.wait_for(_query(), timeout=_PROBE_TIMEOUT_PG)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return _ok("postgresql", {"latency_ms": latency_ms, "version": _version_tokens(raw)})
    except Exception as e:
        logger.warning("[系统监控] PostgreSQL 探测失败: %s", e)
        return _degraded("postgresql", str(e)[:200])


async def probe_redis() -> MiddlewareStatus:
    """Redis ping 探测 + info(server) 版本（best-effort）。"""
    from foundation.infra.cache import get_redis

    client = get_redis()
    started = time.perf_counter()
    try:
        await asyncio.wait_for(client.ping(), timeout=_PROBE_TIMEOUT_OTHER)
    except Exception as e:
        logger.warning("[系统监控] Redis 探测失败: %s", e)
        return _degraded("redis", str(e)[:200])
    metrics: dict = {"latency_ms": round((time.perf_counter() - started) * 1000, 2)}
    try:
        info = await asyncio.wait_for(client.info("server"), timeout=_PROBE_TIMEOUT_OTHER)
        if info.get("redis_version"):
            metrics["version"] = str(info["redis_version"])
    except Exception as e:  # pragma: no cover - ping 通但 info 失败
        logger.debug("[系统监控] Redis info 获取失败: %s", e)
    return _ok("redis", metrics)


def _tcp_probe(host: str, port: int, timeout: float = _PROBE_TIMEOUT_OTHER) -> tuple[bool, str]:
    """轻量 TCP 探活（Milvus 等无专用客户端时的连接探测）。"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, ""
    except Exception as e:
        return False, str(e)[:200]


def _is_milvus_instance(row) -> bool:
    """判断配置行是否确实代表 Milvus，而不是历史默认值造成的误标。

    旧版 ``ai_vector_databases.engine_type`` 曾默认填 ``milvus``，因此不能
    单独以该列决定是否展示 Milvus 健康状态。以当前公开的 provider/name
    在类型目录中重新解析，并要求两者一致，避免 PostgreSQL（pgvector）被
    错误探测为 Milvus。
    """
    from foundation.domains.ai_config.vector_store_registry import (
        get_vector_store_catalog_service,
    )

    catalog = get_vector_store_catalog_service()
    entry = catalog.get_type(str(getattr(row, "provider", "") or "")) or catalog.get_type(
        str(getattr(row, "vector_db_name", "") or "")
    )
    if entry is None:
        return False
    expected_engine = str(entry.get("engine") or entry["type"])
    return expected_engine == "milvus" and getattr(row, "engine_type", None) == expected_engine


async def _milvus_addr() -> tuple[str, int] | None:
    """资源绑定改造：探测地址来自数据库连接实例（ai_vector_databases），
    不再读取 MILVUS_* 环境变量；无实例返回 None。

    必须主循环直查（asyncpg 会话）：早期版本 to_thread + 线程内 asyncio.run
    用全局 AsyncSessionLocal——临时循环上创建的连接回到全局池后毒化整池，
    后续任意请求 checkout 即 "attached to a different loop" 500。
    """
    from sqlmodel import select

    from foundation.domains.ai_config.models.vector_database import VectorDatabase
    from foundation.infra.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(VectorDatabase).where(
                    VectorDatabase.deleted_flag == False,
                    VectorDatabase.enabled == True,
                )
            )
        ).scalars().all()
        row = next((item for item in rows if _is_milvus_instance(item)), None)
        if row is None:
            return None
        cfg = row.connection_config or {}
        try:
            port = int(cfg.get("port") or 19530)
        except (TypeError, ValueError):
            port = 19530
        return str(cfg.get("host") or "localhost"), port


async def probe_milvus() -> MiddlewareStatus:
    """Milvus 连接探测：TCP 探活数据库连接实例地址。"""
    addr = await _milvus_addr()
    if addr is None:
        return _degraded("milvus", "未配置 Milvus 向量存储连接实例", {})
    host, port = addr
    loop = asyncio.get_running_loop()
    try:
        started = time.perf_counter()
        ok, reason = await asyncio.wait_for(
            loop.run_in_executor(None, _tcp_probe, host, port), timeout=_PROBE_TIMEOUT_OTHER + 0.5
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        if ok:
            return _ok("milvus", {"latency_ms": latency_ms, "endpoint": f"{host}:{port}"})
        return _degraded("milvus", reason, {"endpoint": f"{host}:{port}"})
    except Exception as e:  # 探测超时等
        logger.warning("[系统监控] Milvus 探测失败: %s", e)
        return _degraded("milvus", str(e)[:200], {"endpoint": f"{host}:{port}"})


async def _neo4j_stats_probe() -> dict:
    """Neo4j 轻量探测：按数据库图存储连接实例解析（不再读 NEO4J_*）。"""
    from sqlmodel import select as _select

    from foundation.domains.ai_config.models.graph_store import GraphStore
    from foundation.domains.ai_config.services.runtime_resolver import (
        GraphStoreRuntimeResolver,
    )
    from foundation.infra.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(
                _select(GraphStore).where(
                    GraphStore.deleted_flag == False,
                    GraphStore.enabled == True,
                )
            )
        ).scalars().first()
        if row is None:
            raise RuntimeError("未配置图存储连接实例")
        engine_type = GraphStoreRuntimeResolver.engine_type(row)
        config = GraphStoreRuntimeResolver.build_config(row)
    from foundation.engine.provider.graph.factory import GraphStorageFactory

    storage = GraphStorageFactory.get_storage(engine_type, config)
    stats = await asyncio.to_thread(storage.graph_stats, "__healthcheck__") or {}
    try:
        storage.close()
    except Exception as e:  # pragma: no cover - 关闭失败不影响探测结论
        logger.debug("[系统监控] Neo4j 探测连接关闭失败: %s", e)
    return stats


async def probe_neo4j() -> MiddlewareStatus:
    """Neo4j 连接探测：按图存储连接实例做轻量统计查询。"""
    started = time.perf_counter()
    try:
        await asyncio.wait_for(
            _neo4j_stats_probe(), timeout=_PROBE_TIMEOUT_PG
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return _ok("neo4j", {"latency_ms": latency_ms, "probe": "graph_stats"})
    except Exception as e:
        logger.warning("[系统监控] Neo4j 探测失败: %s", e)
        return _degraded("neo4j", str(e)[:200])


def minio_status() -> MiddlewareStatus:
    """MinIO：仓库内无客户端，探测不可用——status=down + reason 标注状态未知。"""
    return MiddlewareStatus(
        component="minio",
        status="down",
        metrics={"reason": "无 MinIO 客户端，探测不可用（状态未知）"},
    )


# 探测结果短缓存：中间件探测含网络 IO（PG 查询/Redis ping/TCP 探活），
# 监控页 10s 轮询 + 并发访问时按 TTL 复用，避免探测风暴放大延迟
_PROBE_CACHE_TTL = 8.0
_probe_cache: dict[str, tuple[float, list]] = {}
_probe_lock = asyncio.Lock()


async def probe_middleware_cached() -> list[MiddlewareStatus]:
    """带 TTL 缓存的中间件探测（stale-while-revalidate：热点期读旧值，仅一个请求刷新）。"""
    import time as _time

    hit = _probe_cache.get("mw")
    if hit and _time.monotonic() - hit[0] < _PROBE_CACHE_TTL:
        return hit[1]
    # 缓存过期：仅一个请求持锁刷新；其余请求读旧值/首次空结果立即返回（不排队）
    if _probe_lock.locked() and hit:
        return hit[1]
    if _probe_lock.locked():
        async with _probe_lock:
            return (_probe_cache.get("mw") or (0.0, await probe_middleware()))[1]
    async with _probe_lock:
        hit = _probe_cache.get("mw")
        if hit and _time.monotonic() - hit[0] < _PROBE_CACHE_TTL * 2:
            return hit[1]
        result = await probe_middleware()
        _probe_cache["mw"] = (_time.monotonic(), result)
        return result


async def probe_middleware() -> list[MiddlewareStatus]:
    """并行探测全部中间件（单项失败不影响其余项）。"""
    pg, redis, milvus, neo4j = await asyncio.gather(
        probe_postgresql(),
        probe_redis(),
        probe_milvus(),
        probe_neo4j(),
    )
    return [pg, redis, milvus, neo4j, minio_status()]
