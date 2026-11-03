"""图数据库连接 CRUD 服务（ai_graph_stores，M3：NEO4J_* 环境变量退役）。

R5（凭据绑定收口）：账号密码一律经 ``credential_id`` 托管凭据库（basic 类型），
保存时校验绑定（需鉴权厂商必须绑定）；自身 user/password_cipher 列仅作存量
迁移期回退。连通测试按引擎类型分发（neo4j 走 Bolt 真连接），凭据优先从
凭据库解密，未绑定的存量行回退旧密文列。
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
from foundation.domains.ai_config.services.credential_binding import (
    validate_credential_binding,
)
from foundation.infra.secrets import decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    return value[:2] + "****" if len(value) > 2 else "****"


class GraphStoreCRUDService:
    def __init__(self, session):
        self.session = session
        self.repo = GraphStoreRepository(session)

    async def list_all(self) -> list[GraphStore]:
        return await self.repo.list_all()

    async def get_by_id(self, store_id: int) -> GraphStore | None:
        return await self.repo.get_by_id(store_id)

    async def create(self, data: dict[str, Any]) -> GraphStore:
        data["engine_type"] = self._validated_engine_type(data.get("engine_type"))
        password = data.pop("password", None) or None  # 兼容遗留入参；正常路径不再携带
        await validate_credential_binding(
            self.session, "graph", data.get("credential_id"), data.get("engine_type")
        )
        store = GraphStore(**data, password_cipher=encrypt_secret(password) if password else None)
        return await self.repo.add(store)

    async def update(self, store_id: int, data: dict[str, Any]) -> GraphStore | None:
        store = await self.repo.get_by_id(store_id)
        if not store:
            return None
        if data.get("engine_type"):
            data["engine_type"] = self._validated_engine_type(data["engine_type"])
        password = data.pop("password", None)
        if password:  # 遗留入参兜底：留空 = 不改旧密文列
            store.password_cipher = encrypt_secret(password)
        await validate_credential_binding(
            self.session,
            "graph",
            data.get("credential_id", store.credential_id),
            data.get("engine_type", store.engine_type),
        )
        for key, value in data.items():
            setattr(store, key, value)
        return await self.repo.update_fields(store, {})

    async def soft_delete(self, store_id: int) -> bool:
        store = await self.repo.get_by_id(store_id)
        if not store:
            return False
        return await self.repo.soft_delete(store)

    async def resolve_auth(self, store: GraphStore) -> tuple[str | None, str]:
        """连接凭据解析：优先凭据库（credential_id → basic 用户名/密码），
        未绑定的存量行回退旧 user/password_cipher 列。"""
        if getattr(store, "credential_id", None):
            from foundation.engine.provider.credentials import resolve_runtime_credential

            view = resolve_runtime_credential({"credential_id": store.credential_id})
            if view is not None:
                username = view.get("username") or store.user
                password = view.get("password") or ""
                return username, password or ""
            logger.warning(
                "[图库] 连接 %s 绑定凭据不可用（credential_id=%s），回退旧密文列",
                store.name, store.credential_id,
            )
        password = ""
        if store.password_cipher:
            try:
                password = decrypt_secret(store.password_cipher)
            except Exception:
                password = ""
        return store.user, password

    async def reveal_password(self, store_id: int) -> str:
        """内部使用：解密密码（连通测试等）。"""
        store = await self.repo.get_by_id(store_id)
        if not store:
            return ""
        _, password = await self.resolve_auth(store)
        return password

    async def test_connection(self, store_id: int) -> dict[str, Any]:
        """图数据库连通测试（按 engine_type 分发探针）。"""
        import time

        store = await self.repo.get_by_id(store_id)
        if not store:
            return {"ok": False, "message": "连接不存在"}
        username, password = await self.resolve_auth(store)
        started = time.perf_counter()
        ok, message, latency_ms = await test_graph_store_connection(
            store.engine_type,
            {
                "uri": store.uri,
                "user": username,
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
