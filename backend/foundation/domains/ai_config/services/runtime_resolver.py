"""运行时方案解析服务（Runtime Resolver）——资源绑定改造的统一解析入口。

两条解析链路：
1. RuntimeProfileResolver：version_id → 发布版本 + 角色绑定 + 已解析资源。
2. VectorStoreRuntimeResolver / GraphStoreRuntimeResolver：resource_id →
   启用状态校验 + 连接 config（策略工厂只接收解析结果，不读环境变量）。

密钥口径与 ``vector_runtime.build_vector_config`` 一致：config 中不出现
敏感明文，仅透传 credential_id，由策略层经凭据库解密。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlmodel import Session, select

from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.runtime_profile import (
    SCOPE_ROLES,
    RuntimeProfile,
    RuntimeProfileBinding,
    RuntimeProfileVersion,
)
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
class ResolvedBinding:
    role: str
    resource_type: str
    resource_id: int
    resource: Any = None
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResolvedRuntimeProfile:
    profile_id: int
    profile_name: str
    scope: str
    version_id: int
    version: int
    settings: dict[str, Any]
    bindings: dict[str, ResolvedBinding] = field(default_factory=dict)

    def resource(self, role: str) -> Any | None:
        binding = self.bindings.get(role)
        return binding.resource if binding else None

    def require(self, role: str) -> Any:
        binding = self.bindings.get(role)
        if binding is None or binding.resource is None:
            raise RuntimeResolutionError(
                f"运行时版本 {self.version_id}（{self.scope}）缺少角色 {role!r} 的资源绑定"
            )
        return binding.resource


class RuntimeProfileResolver:
    """version_id → 已解析运行时方案（含角色资源行）。"""

    def __init__(self, session: Session):
        self._session = session

    async def resolve(self, version_id: int) -> ResolvedRuntimeProfile:
        row = await _session_row_first(
            self._session,
            select(RuntimeProfileVersion, RuntimeProfile)
            .join(RuntimeProfile, RuntimeProfile.id == RuntimeProfileVersion.profile_id)
            .where(
                RuntimeProfileVersion.id == version_id,
                RuntimeProfile.deleted_flag == False,  # noqa: E712
            ),
        )
        if row is None:
            raise RuntimeResolutionError(f"运行时版本不存在: {version_id}")
        version, profile = row
        if version.state != "published":
            raise RuntimeResolutionError(
                f"运行时版本 {version_id} 状态为 {version.state!r}，仅允许引用已发布版本"
            )

        binding_rows = await _session_all(
            self._session,
            select(RuntimeProfileBinding).where(
                RuntimeProfileBinding.version_id == version_id
            ),
        )

        resolved = ResolvedRuntimeProfile(
            profile_id=profile.id,
            profile_name=profile.name,
            scope=profile.scope,
            version_id=version.id,
            version=version.version,
            settings=dict(version.settings or {}),
        )
        allowed_roles = SCOPE_ROLES.get(profile.scope, ())
        for binding in binding_rows:
            if binding.role not in allowed_roles:
                raise RuntimeResolutionError(
                    f"角色 {binding.role!r} 不属于 scope {profile.scope!r} 的合法角色"
                )
            resolved.bindings[binding.role] = ResolvedBinding(
                role=binding.role,
                resource_type=binding.resource_type,
                resource_id=binding.resource_id,
                parameters=dict(binding.parameters or {}),
                resource=await self._load_resource(binding.resource_type, binding.resource_id),
            )
        return resolved

    async def _load_resource(self, resource_type: str, resource_id: int) -> Any:
        from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
        from foundation.domains.ai_config.models.llm_config import LLMConfig
        from foundation.domains.ai_config.models.rerank_config import RerankConfig
        from foundation.domains.ai_config.models.web_search_config import WebSearchConfig

        model_map = {
            "llm_config": LLMConfig,
            "embedding_config": EmbeddingConfig,
            "rerank_config": RerankConfig,
            "vector_store": VectorDatabase,
            "graph_store": GraphStore,
            "web_search_config": WebSearchConfig,
        }
        model = model_map.get(resource_type)
        if model is None:
            raise RuntimeResolutionError(f"未知资源类型: {resource_type!r}")
        resource = await _session_first(
            self._session,
            select(model).where(
                model.id == resource_id, model.deleted_flag == False  # noqa: E712
            ),
        )
        if resource is None:
            raise RuntimeResolutionError(
                f"资源 {resource_type}#{resource_id} 不存在或已删除"
            )
        return resource


class VectorStoreRuntimeResolver:
    """vector_store_id → 启用校验 + 策略 config（含 capability 断言）。"""

    @staticmethod
    async def resolve(session: Session, vector_store_id: int) -> VectorDatabase:
        store = await _session_first(
            session,
            select(VectorDatabase).where(
                VectorDatabase.id == vector_store_id,
                VectorDatabase.deleted_flag == False,  # noqa: E712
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
        from foundation.domains.ai_config.services.vector_runtime import build_vector_config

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
                GraphStore.deleted_flag == False,  # noqa: E712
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

        password 由密文列在服务端解密后注入——明文只存在于运行期内存中的
        config，不落库、不进响应层；策略层不再读取任何环境变量。
        """
        from foundation.infra.secrets import decrypt_secret

        connection_config = getattr(store, "connection_config", None) or {}
        config: dict[str, Any] = {
            "uri": store.uri or connection_config.get("uri"),
            "user": store.user or connection_config.get("user"),
            "database": store.database or connection_config.get("database"),
        }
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
