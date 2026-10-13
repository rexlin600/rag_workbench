"""图数据库连接 CRUD 服务（cfg_graph_store，M3：NEO4J_* 环境变量退役）。

密码列 AES-256-GCM 密文存储；响应层只回掩码，不回明文。
"""

import logging
from typing import Any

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
        password = data.pop("password", None) or None
        store = GraphStore(**data, password_cipher=encrypt_secret(password) if password else None)
        return await self.repo.add(store)

    async def update(self, store_id: int, data: dict[str, Any]) -> GraphStore | None:
        store = await self.repo.get_by_id(store_id)
        if not store:
            return None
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
        """Neo4j bolt 连通测试（driver 驱动，1s 级超时）。"""
        import time

        store = await self.repo.get_by_id(store_id)
        if not store:
            return {"ok": False, "message": "连接不存在"}
        started = time.perf_counter()
        try:
            try:
                from neo4j import GraphDatabase
            except ImportError:
                return {"ok": False, "message": "neo4j 驱动未安装"}
            password = await self.reveal_password(store_id)
            driver = GraphDatabase.driver(
                store.uri,
                auth=(store.user or "neo4j", password) if password else None,
                connection_timeout=5,
            )
            try:
                import asyncio

                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, driver.verify_connectivity)
            finally:
                driver.close()
            latency_ms = int((time.perf_counter() - started) * 1000)
            return {"ok": True, "message": "连接成功", "latency_ms": latency_ms}
        except Exception as exc:
            return {"ok": False, "message": str(exc)[:200]}
