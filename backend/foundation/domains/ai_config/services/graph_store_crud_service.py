"""图数据库连接 CRUD 服务（ai_graph_stores，M3：NEO4J_* 环境变量退役）。

密码列 AES-256-GCM 密文存储；响应层只回掩码，不回明文。
engine_type 经 graph_store_registry 目录校验；连通测试按引擎类型分发
（neo4j/memgraph 走 Bolt 真连接，其余类型 TCP 探测并注明适配状态）。
"""

import logging
from typing import Any

from foundation.domains.ai_config.graph_store_registry.catalog import (
    get_graph_store_catalog_service,
)
from foundation.domains.ai_config.graph_store_registry.probes import (
    test_graph_store_connection,
)
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.repository.graph_store import GraphStoreRepository
from foundation.infra.secrets import decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    return value[:2] + "****" if len(value) > 2 else "****"


class GraphStoreCRUDService:
    def __init__(self, session):
        self.repo = GraphStoreRepository(session)

    async def list_all(self) -> list[GraphStore]:
        return await self.repo.list_all()

    async def get_by_id(self, store_id: int) -> GraphStore | None:
        return await self.repo.get_by_id(store_id)

    async def create(self, data: dict[str, Any]) -> GraphStore:
        data["engine_type"] = self._validated_engine_type(data.get("engine_type"))
        password = data.pop("password", None) or None
        store = GraphStore(**data, password_cipher=encrypt_secret(password) if password else None)
        return await self.repo.add(store)

    async def update(self, store_id: int, data: dict[str, Any]) -> GraphStore | None:
        store = await self.repo.get_by_id(store_id)
        if not store:
            return None
        if data.get("engine_type"):
            data["engine_type"] = self._validated_engine_type(data["engine_type"])
        password = data.pop("password", None)
        if password:  # 留空 = 不改密码
            store.password_cipher = encrypt_secret(password)
        for key, value in data.items():
            setattr(store, key, value)
        return await self.repo.update_fields(store, {})

    async def soft_delete(self, store_id: int) -> bool:
        store = await self.repo.get_by_id(store_id)
        if not store:
            return False
        return await self.repo.soft_delete(store)

    async def reveal_password(self, store_id: int) -> str:
        """内部使用：解密密码（连通测试等）。"""
        store = await self.repo.get_by_id(store_id)
        if not store or not store.password_cipher:
            return ""
        return decrypt_secret(store.password_cipher)

    async def test_connection(self, store_id: int) -> dict[str, Any]:
        """图数据库连通测试（按 engine_type 分发探针）。"""
        import time

        store = await self.repo.get_by_id(store_id)
        if not store:
            return {"ok": False, "message": "连接不存在"}
        password = await self.reveal_password(store_id)
        started = time.perf_counter()
        ok, message, latency_ms = await test_graph_store_connection(
            store.engine_type,
            {
                "uri": store.uri,
                "user": store.user,
                "password": password,
                "host": store.uri,
                "port": None,
            },
        )
        return {
            "ok": ok,
            "message": message,
            "latency_ms": latency_ms if latency_ms is not None
            else int((time.perf_counter() - started) * 1000),
        }

    @staticmethod
    def _validated_engine_type(engine_type: Any) -> str:
        """引擎类型目录白名单校验（缺省 neo4j，兼容存量调用）。"""
        catalog = get_graph_store_catalog_service()
        normalized = (str(engine_type or "neo4j")).strip().lower()
        if not catalog.is_registered_engine(normalized):
            raise ValueError(f"不支持的图数据库类型: {normalized}，请从类型目录选择")
        return normalized
