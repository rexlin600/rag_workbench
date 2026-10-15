"""模型目录读取（catalog）：``sync_model_catalog`` 表优先，内置 JSON 目录降级。

数据源优先级：
1. ``sync_model_catalog`` 表（厂商目录同步的快照；SQLAlchemy ``text`` 轻量
   只读 SQL，**不 import foundation.domains**——engine 不得反向依赖业务域）
2. ``provider/data/models.generated.json``（内置目录；表为空 / DB 不可用时降级，
   经 ``provider.catalog_service.ModelCatalogService`` 读取）

进程缓存：快照 TTL 10 分钟，过期后下次访问重读；DB 异常时降级结果同样进缓存，
避免故障期间每次请求都打 DB。
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import text

logger = logging.getLogger(__name__)

DEFAULT_TTL_SECONDS = 600.0  # 10 分钟

# sync_model_catalog 只读列（与 ORM 列一致；此处刻意不 import ORM 模型）
_CATALOG_COLUMNS = (
    "model_key",
    "provider",
    "display_name",
    "mode",
    "context_window",
    "max_output_tokens",
    "output_vector_size",
    "output_vector_sizes",
    "input_modalities",
    "supports_vision",
    "supports_audio_input",
    "supports_reasoning",
    "source",
    "status",
)

_SELECT_SQL = f"""
SELECT {", ".join(_CATALOG_COLUMNS)}
FROM sync_model_catalog
WHERE deleted_flag = false AND status = 'active'
"""


def _row_to_dict(row: Any) -> dict[str, Any]:
    """行转 dict：兼容 SQLAlchemy mappings（.get）与 SimpleNamespace（getattr）。"""
    getter = getattr(row, "get", None)
    if callable(getter):
        return {col: row.get(col) for col in _CATALOG_COLUMNS}
    return {col: getattr(row, col, None) for col in _CATALOG_COLUMNS}


def _file_entry_to_dict(provider_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    """内置 JSON 目录条目 → 与表行同形的目录字典（缺的列记 None）。"""
    cost = entry.get("cost") or {}
    return {
        "model_key": f"{provider_id}/{entry.get('id')}",
        "provider": provider_id,
        "display_name": entry.get("name"),
        "mode": entry.get("type") or "chat",
        "context_window": entry.get("context_window"),
        "max_output_tokens": entry.get("max_output_tokens"),
        "output_vector_size": entry.get("dimension"),
        "output_vector_sizes": entry.get("dimensions"),
        "input_modalities": entry.get("input"),
        "supports_vision": "image" in (entry.get("input") or []),
        "supports_audio_input": "audio" in (entry.get("input") or []),
        "supports_reasoning": bool(entry.get("reasoning")),
        "source": "builtin_json",
        "status": "active",
        "cost": cost,
    }


class EngineCatalogReader:
    """模型目录快照读取器（进程内单例，见 :func:`get_engine_catalog_reader`）。

    ``session_factory``：返回 async context manager（yield SQLAlchemy
    AsyncSession）的工厂；缺省延迟取 ``foundation.infra.database`` 的会话工厂
    （延迟到首次 DB 访问，测试可注入假工厂）。
    """

    def __init__(
        self,
        session_factory: Callable[[], AsyncIterator[Any]] | None = None,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
    ) -> None:
        self._session_factory = session_factory
        self._ttl_seconds = float(ttl_seconds)
        self._lock = threading.Lock()
        self._cached_at: float = -1.0
        self._snapshot: dict[str, dict[str, Any]] = {}
        self._source: str = ""

    # ------------------------------------------------------------------ API
    @property
    def source(self) -> str:
        """当前快照来源：``db`` / ``builtin_json`` / ``""``（未加载）。"""
        return self._source

    def invalidate(self) -> None:
        """清空进程缓存（目录同步完成后调用）。"""
        with self._lock:
            self._cached_at = -1.0
            self._snapshot = {}
            self._source = ""

    async def get_model(self, model_key: str) -> dict[str, Any] | None:
        """按 ``provider/model`` 键查目录条目；未命中返回 None。"""
        snapshot = await self.snapshot()
        return snapshot.get((model_key or "").strip().lower())

    async def list_models(self, provider: str | None = None) -> list[dict[str, Any]]:
        """列出目录条目（可按 provider 过滤），model_key 升序。"""
        snapshot = await self.snapshot()
        rows = [
            entry
            for key, entry in snapshot.items()
            if provider is None or entry.get("provider") == (provider or "").strip().lower()
        ]
        return sorted(rows, key=lambda e: e.get("model_key") or "")

    async def snapshot(self) -> dict[str, dict[str, Any]]:
        """返回 model_key → 目录条目 的快照（带 TTL 进程缓存）。"""
        with self._lock:
            fresh = (time.monotonic() - self._cached_at) < self._ttl_seconds
            if fresh and self._snapshot:
                return self._snapshot

        rows, source = await self._load_rows()
        snapshot = {(r.get("model_key") or "").strip().lower(): r for r in rows}
        snapshot.pop("", None)
        with self._lock:
            # 双检：并发加载时后完成者覆盖（内容等价，取其一即可）
            self._snapshot = snapshot
            self._source = source
            self._cached_at = time.monotonic()
        return snapshot

    # --------------------------------------------------------------- 加载
    async def _load_rows(self) -> tuple[list[dict[str, Any]], str]:
        factory = self._session_factory or default_session_factory
        try:
            rows: list[dict[str, Any]] = []
            async with factory() as session:
                result = await session.execute(text(_SELECT_SQL))
                for row in result.mappings().all():
                    rows.append(_row_to_dict(row))
            if rows:
                return rows, "db"
            logger.info("[engine目录] sync_model_catalog 为空，降级内置 JSON 目录")
        except Exception as exc:  # DB 不可用/表未建：降级，不阻断模型调用
            logger.warning("[engine目录] 读取 sync_model_catalog 失败，降级内置 JSON 目录：%s", exc)
        return self._load_builtin_rows(), "builtin_json"

    @staticmethod
    def _load_builtin_rows() -> list[dict[str, Any]]:
        from foundation.engine.provider.catalog_service import get_model_catalog_service

        service = get_model_catalog_service()
        rows: list[dict[str, Any]] = []
        for provider_doc in service.list_providers():
            pid = provider_doc["value"]
            for entry in service.list_models(pid):
                if entry.get("pattern_only"):
                    continue
                rows.append(_file_entry_to_dict(pid, entry))
        return rows


@asynccontextmanager
async def default_session_factory() -> AsyncIterator[Any]:
    """缺省会话工厂：延迟解析 infra 的 AsyncSessionLocal（避免 import 期依赖）。

    gateway.local 的配置行读取复用同一工厂，保证 engine 内 DB 访问入口唯一。
    """
    from foundation.infra.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        yield session


_READER: EngineCatalogReader | None = None
_READER_LOCK = threading.Lock()


def get_engine_catalog_reader() -> EngineCatalogReader:
    """返回进程级单例（默认会话工厂 + 10 分钟 TTL）。"""
    global _READER
    if _READER is None:
        with _READER_LOCK:
            if _READER is None:
                _READER = EngineCatalogReader()
    return _READER
