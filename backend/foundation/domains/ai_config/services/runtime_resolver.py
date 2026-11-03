"""资源实例运行时解析（Runtime Resolver）。

resource_id → 启用状态校验 + 连接 config（策略工厂只接收解析结果，不读
环境变量）。密钥口径与 ``vector_runtime.build_vector_config`` 一致：config
中不出现敏感明文，仅透传 credential_id，由策略层经凭据库解密。

RuntimeProfileResolver 已随 RuntimeProfile 三表下线删除——知识库直配后
资源由 knowledge_base_* 配置表直接绑定。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlmodel import Session, select

from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.vector_database import VectorDatabase


class RuntimeResolutionError(Exception):
    """运行时方案解析失败（版本缺失、未发布、资源禁用等）。"""



def _is_async_session(session) -> bool:
    return session.__class__.__name__.endswith("AsyncSession")


async def _session_first(session, stmt):
    """兼容同步 Session（.exec）与 SQLAlchemy AsyncSession（await .execute）。

    单实体 select 用法；join Row 见 _session_row_first。"""
    if not _is_async_session(session):
        return session.exec(stmt).first()
    return (await session.execute(stmt)).scalars().first()


async def _session_row_first(session, stmt):
    """多列 select（join）首行 Row。"""
    if not _is_async_session(session):
        return session.exec(stmt).first()
    return (await session.execute(stmt)).first()


async def _session_all(session, stmt):
    if not _is_async_session(session):
        return session.exec(stmt).all()
    return (await session.execute(stmt)).scalars().all()


@dataclass
class VectorStoreRuntimeResolver:
    """vector_store_id → 启用校验 + 策略 config（含 capability 断言）。"""

    @staticmethod
    async def resolve(session: Session, vector_store_id: int) -> VectorDatabase:
        store = await _session_first(
            session,
            select(VectorDatabase).where(
                VectorDatabase.id == vector_store_id,
                VectorDatabase.deleted_flag == False,
            ),
        )
        if store is None:
            raise RuntimeResolutionError(f"向量存储实例不存在: {vector_store_id}")
        if not (getattr(store, "enabled", True) and getattr(store, "enable", True)):
            raise RuntimeResolutionError(
                f"向量存储实例 {store.vector_db_display_name}（#{vector_store_id}）已禁用"
            )
        return store

    @staticmethod
    def build_config(store: VectorDatabase) -> dict[str, Any]:
        """实例行 → 策略 config：connection_config 键值优先，旧 parameters 形态补缺。"""
        from foundation.domains.ai_config.services.vector_runtime import (
            build_vector_config,
        )

        config = build_vector_config(store)
        connection_config = getattr(store, "connection_config", None)
        if isinstance(connection_config, dict) and connection_config:
            config.update(connection_config)
        return config

    @staticmethod
    def assert_capabilities(store: VectorDatabase, required: list[str]) -> None:
        capabilities = getattr(store, "capabilities", None) or {}
        hybrid = getattr(store, "hybrid_support", "none")
        available = set(capabilities.keys() if isinstance(capabilities, dict) else [])
        if hybrid == "native":
            available.add("hybrid")
        missing = [cap for cap in required if cap not in available]
        if missing:
            raise RuntimeResolutionError(
                f"向量存储实例 {store.vector_db_display_name}（#{store.id}）缺少能力: {', '.join(missing)}"
            )


class GraphStoreRuntimeResolver:
    """graph_store_id → 启用校验 + 图存储适配器构造 config。"""

    @staticmethod
    async def resolve(session: Session, graph_store_id: int) -> GraphStore:
        store = await _session_first(
            session,
            select(GraphStore).where(
                GraphStore.id == graph_store_id,
                GraphStore.deleted_flag == False,
            ),
        )
        if store is None:
            raise RuntimeResolutionError(f"图存储实例不存在: {graph_store_id}")
        if not getattr(store, "enabled", True):
            raise RuntimeResolutionError(
                f"图存储实例 {store.name}（#{graph_store_id}）已禁用"
            )
        return store

    @staticmethod
    def build_config(store: GraphStore) -> dict[str, Any]:
        """实例行 → Neo4j 策略 config（uri/user/database/password）。

        R5 凭据绑定收口：账号密码优先按 ``credential_id`` 从凭据库解密
        （basic 类型 → username/password）；未绑定/解密失败的存量行回退旧
        password_cipher 列。明文只存在于运行期内存中的 config，不落库、
        不进响应层；策略层不再读取任何环境变量。
        """
        from foundation.infra.secrets import decrypt_secret

        connection_config = getattr(store, "connection_config", None) or {}
        config: dict[str, Any] = {
            "uri": store.uri or connection_config.get("uri"),
            "user": store.user or connection_config.get("user"),
            "database": store.database or connection_config.get("database"),
        }
        if getattr(store, "credential_id", None):
            from foundation.engine.provider.credentials import resolve_runtime_credential

            view = resolve_runtime_credential({"credential_id": store.credential_id})
            if view is not None:
                if view.get("username"):
                    config["user"] = view["username"]
                if view.get("password"):
                    config["password"] = view["password"]
                return {k: v for k, v in config.items() if v is not None}
        password = ""
        if store.password_cipher:
            try:
                password = decrypt_secret(store.password_cipher)
            except Exception:
                password = ""
        if not password:
            password = connection_config.get("password") or ""
        if password:
            config["password"] = password
        return {k: v for k, v in config.items() if v is not None}

    @staticmethod
    def engine_type(store: GraphStore) -> str:
        return getattr(store, "engine_type", "neo4j") or "neo4j"
