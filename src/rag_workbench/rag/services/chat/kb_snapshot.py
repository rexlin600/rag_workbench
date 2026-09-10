"""默认知识库绑定校验与会话 kb_snapshot。

绑定存在问答编排 `knowledge_base`；会话冻结解析后的具体值，禁止静默换库。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import logging

from rag_workbench.rag.models.chat_session import ChatSession
from rag_workbench.rag.models.rerank_config import RerankConfig
from rag_workbench.services.configuration.embedding_config_crud_service import EmbeddingConfigCRUDService
from rag_workbench.services.configuration.vector_database_crud_service import VectorDatabaseCRUDService
from rag_workbench.studio.services.resource.collection_resource_service import CollectionMetadataService

logger = logging.getLogger(__name__)

_BINDING_KEYS = (
    "provider",
    "vector_db_name",
    "collection_name",
    "embedding_config_id",
    "dimension",
)


class KnowledgeBaseUnavailable(ValueError):
    """绑定或会话快照指向的知识库当前不可用。"""


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def normalize_binding(raw: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """空对象视为未绑定；部分填写视为不完整。"""
    if not raw or not isinstance(raw, dict):
        return None

    present = {key: raw.get(key) for key in _BINDING_KEYS}
    if all(_is_blank(value) for value in present.values()):
        return None

    missing = [key for key, value in present.items() if _is_blank(value)]
    if missing:
        raise ValueError("默认知识库绑定不完整，请补全向量库、集合、嵌入模型与维度")

    try:
        embedding_config_id = int(present["embedding_config_id"])
        dimension = int(present["dimension"])
    except (TypeError, ValueError) as exc:
        raise ValueError("默认知识库的嵌入模型或维度无效") from exc

    if dimension <= 0:
        raise ValueError("默认知识库维度必须为正整数")

    return {
        "provider": str(present["provider"]).strip(),
        "vector_db_name": str(present["vector_db_name"]).strip(),
        "collection_name": str(present["collection_name"]).strip(),
        "embedding_config_id": embedding_config_id,
        "dimension": dimension,
    }


def is_complete_snapshot(snapshot: Any) -> bool:
    if not isinstance(snapshot, dict):
        return False
    required = (
        "provider",
        "vector_db_name",
        "collection_name",
        "embedding_provider",
        "embedding_model",
        "dimension",
    )
    return all(not _is_blank(snapshot.get(key)) for key in required)


def apply_snapshot_to_request(request: Any, snapshot: Dict[str, Any]) -> None:
    """用冻结快照覆盖请求中的库 / N / K / rerank 字段。"""
    request.provider = snapshot["provider"]
    request.vector_db_name = snapshot["vector_db_name"]
    request.collection_name = snapshot["collection_name"]
    request.embedding_provider = snapshot["embedding_provider"]
    request.embedding_model = snapshot["embedding_model"]
    request.dimension = snapshot.get("dimension")
    request.metric_type = snapshot.get("metric_type") or request.metric_type or "COSINE"
    request.top_k = int(snapshot.get("top_k") or request.top_k or 5)
    retrieve_n = snapshot.get("retrieve_n")
    if retrieve_n is not None:
        request.recall_top_k = int(retrieve_n)
    threshold = snapshot.get("similarity_threshold")
    request.threshold = float(threshold) if threshold is not None else None
    if snapshot.get("enable_rerank"):
        request.rerank_provider = snapshot.get("rerank_provider")
        request.rerank_model = snapshot.get("rerank_model")
        request.rerank_top_n = snapshot.get("rerank_top_n")
        request.rerank_threshold = snapshot.get("rerank_threshold")
    else:
        request.rerank_provider = None
        request.rerank_model = None
        request.rerank_top_n = None
        request.rerank_threshold = None


def apply_snapshot_to_resolved(resolved: Any, snapshot: Dict[str, Any]) -> None:
    """覆盖解析后的 retrieval_config，使 N/K/rerank 使用会话冻结值。"""
    retrieval = getattr(resolved, "retrieval_config", None)
    if retrieval is None:
        return
    if snapshot.get("retrieve_n") is not None:
        retrieval.retrieve_n = int(snapshot["retrieve_n"])
    if snapshot.get("top_k") is not None:
        retrieval.top_k = int(snapshot["top_k"])
    if snapshot.get("similarity_threshold") is not None:
        retrieval.similarity_threshold = float(snapshot["similarity_threshold"])
    enable_rerank = bool(snapshot.get("enable_rerank"))
    retrieval.enable_rerank = enable_rerank
    if snapshot.get("rerank_top_n") is not None:
        retrieval.rerank_top_n = int(snapshot["rerank_top_n"])
    if snapshot.get("rerank_threshold") is not None:
        retrieval.rerank_threshold = float(snapshot["rerank_threshold"])
    if not enable_rerank:
        resolved.rerank_model = None


class KbSnapshotService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def validate_binding(self, binding: Dict[str, Any]) -> Dict[str, Any]:
        """校验默认绑定：库启用、集合存在、嵌入启用、维度一致。"""
        vector_db = await VectorDatabaseCRUDService(self.session).get_by_provider_and_name(
            binding["provider"], binding["vector_db_name"]
        )
        if not vector_db:
            raise KnowledgeBaseUnavailable(
                f"向量库不存在：{binding['provider']}/{binding['vector_db_name']}"
            )
        if not vector_db.enable:
            raise KnowledgeBaseUnavailable(
                f"向量库未启用：{binding['provider']}/{binding['vector_db_name']}"
            )

        live = await self._get_live_collection(
            binding["provider"], binding["vector_db_name"], binding["collection_name"]
        )
        if live is None:
            raise KnowledgeBaseUnavailable(
                f"集合 {binding['collection_name']} 不存在"
            )

        metadata = await CollectionMetadataService(self.session).get_collection_metadata(
            binding["provider"], binding["vector_db_name"], binding["collection_name"]
        )
        collection_dimension = None
        if metadata:
            collection_dimension = metadata.get("embedding_models", {}).get("primary", {}).get("dimension")
            if collection_dimension is None:
                collection_dimension = metadata.get("dimension")
        if collection_dimension is None:
            collection_dimension = getattr(live, "dimension", None)
        if collection_dimension is not None and int(collection_dimension) != int(binding["dimension"]):
            raise ValueError(
                f"维度不一致：集合为 {collection_dimension}，绑定为 {binding['dimension']}"
            )

        embedding = await EmbeddingConfigCRUDService(self.session).get_by_id(
            int(binding["embedding_config_id"])
        )
        if not embedding or embedding.deleted_flag:
            raise KnowledgeBaseUnavailable("嵌入模型不存在或已删除")
        if not embedding.is_enabled:
            raise KnowledgeBaseUnavailable("嵌入模型未启用")
        dimensions = list(embedding.dimensions or [])
        if dimensions and int(binding["dimension"]) not in [int(item) for item in dimensions]:
            raise ValueError(
                f"维度不一致：嵌入模型支持 {dimensions}，绑定为 {binding['dimension']}"
            )

        return binding

    async def normalize_and_validate(
        self, raw: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        binding = normalize_binding(raw)
        if binding is None:
            return None
        await self.validate_binding(binding)
        return binding

    async def build_snapshot_from_active_config(self) -> Optional[Dict[str, Any]]:
        from rag_workbench.rag.services.configuration.qa_config_defaults_service import (
            QAConfigDefaultsService,
        )

        config = await QAConfigDefaultsService(self.session).get_active_config()
        if not config:
            return None
        try:
            binding = normalize_binding(config.get("knowledge_base"))
        except ValueError:
            return None
        if not binding:
            return None
        try:
            await self.validate_binding(binding)
        except (KnowledgeBaseUnavailable, ValueError) as exc:
            logger.info("[知识库快照] 默认绑定当前不可用，新会话不写入快照 原因=%s", exc)
            return None
        return await self._build_snapshot(binding, config)

    async def ensure_session_snapshot(
        self, chat_session: ChatSession, persist: bool = True
    ) -> Optional[Dict[str, Any]]:
        meta = dict(chat_session.metadata_json or {})
        snapshot = meta.get("kb_snapshot")
        if is_complete_snapshot(snapshot):
            return snapshot

        upgraded = None
        if isinstance(meta.get("kb_config"), dict):
            upgraded = await self._upgrade_kb_config(meta["kb_config"])
        if upgraded is None:
            upgraded = await self.build_snapshot_from_active_config()
        if upgraded is None:
            return snapshot if isinstance(snapshot, dict) else None

        if persist:
            await self._persist_snapshot(chat_session, upgraded)
        return upgraded

    async def apply_for_qa(self, session_id: int, request: Any) -> Dict[str, Any]:
        chat_session = await self._load_session(session_id)
        if not chat_session:
            raise ValueError("会话不存在或无权访问")

        snapshot = await self.ensure_session_snapshot(chat_session)
        if not is_complete_snapshot(snapshot):
            raise ValueError("请先在问答编排中绑定默认知识库")

        await self.validate_snapshot_live(snapshot)
        apply_snapshot_to_request(request, snapshot)
        return snapshot

    async def validate_snapshot_live(self, snapshot: Dict[str, Any]) -> None:
        """快照失效时明确报错，禁止改绑到其它集合。"""
        binding = {
            "provider": snapshot["provider"],
            "vector_db_name": snapshot["vector_db_name"],
            "collection_name": snapshot["collection_name"],
            "embedding_config_id": snapshot.get("embedding_config_id"),
            "dimension": snapshot["dimension"],
        }
        if _is_blank(binding["embedding_config_id"]):
            embedding = await EmbeddingConfigCRUDService(self.session).get_by_provider_and_model(
                snapshot["embedding_provider"], snapshot["embedding_model"]
            )
            if not embedding:
                raise KnowledgeBaseUnavailable(
                    f"该会话绑定的知识库不可用：嵌入模型 {snapshot['embedding_model']} 不存在"
                )
            binding["embedding_config_id"] = embedding.id
        try:
            await self.validate_binding(binding)
        except KnowledgeBaseUnavailable as exc:
            raise KnowledgeBaseUnavailable(f"该会话绑定的知识库不可用：{exc}") from exc
        except ValueError as exc:
            raise KnowledgeBaseUnavailable(f"该会话绑定的知识库不可用：{exc}") from exc

        if snapshot.get("enable_rerank") and snapshot.get("rerank_provider") and snapshot.get("rerank_model"):
            stmt = select(RerankConfig).where(
                RerankConfig.provider == snapshot["rerank_provider"],
                RerankConfig.model_name == snapshot["rerank_model"],
                RerankConfig.deleted_flag.is_(False),
            )
            result = await self.session.execute(stmt)
            rerank = result.scalar_one_or_none()
            if not rerank or not rerank.is_enabled:
                raise KnowledgeBaseUnavailable(
                    f"该会话绑定的知识库不可用：Rerank 模型 {snapshot['rerank_model']} 不存在或未启用"
                )

    async def _build_snapshot(
        self, binding: Dict[str, Any], config: Dict[str, Any]
    ) -> Dict[str, Any]:
        embedding = await EmbeddingConfigCRUDService(self.session).get_by_id(
            int(binding["embedding_config_id"])
        )
        if not embedding:
            raise KnowledgeBaseUnavailable("嵌入模型不存在或已删除")

        metadata = await CollectionMetadataService(self.session).get_collection_metadata(
            binding["provider"], binding["vector_db_name"], binding["collection_name"]
        )
        live = await self._get_live_collection(
            binding["provider"], binding["vector_db_name"], binding["collection_name"]
        )
        primary = (metadata or {}).get("embedding_models", {}).get("primary", {})
        metric_type = (
            (metadata or {}).get("metric_type")
            or primary.get("metric_type")
            or getattr(live, "metric_type", None)
            or "COSINE"
        )

        retrieval = config.get("retrieval_config") or {}
        rerank_info = await self._resolve_rerank(retrieval, config.get("rerank_model"))

        return {
            "qa_config_id": config.get("id"),
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "provider": binding["provider"],
            "vector_db_name": binding["vector_db_name"],
            "collection_name": binding["collection_name"],
            "embedding_config_id": int(binding["embedding_config_id"]),
            "embedding_provider": embedding.provider,
            "embedding_model": embedding.model_name,
            "dimension": int(binding["dimension"]),
            "metric_type": metric_type,
            "retrieve_n": retrieval.get("retrieve_n"),
            "top_k": retrieval.get("top_k"),
            "similarity_threshold": retrieval.get("similarity_threshold"),
            "enable_rerank": bool(retrieval.get("enable_rerank")),
            "rerank_provider": rerank_info.get("provider"),
            "rerank_model": rerank_info.get("model_name"),
            "rerank_top_n": retrieval.get("rerank_top_n"),
            "rerank_threshold": retrieval.get("rerank_threshold"),
        }

    async def _upgrade_kb_config(self, kb_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """旧 kb_config 升级为 kb_snapshot：对不上也不改选其它集合。"""
        from rag_workbench.rag.services.configuration.qa_config_defaults_service import (
            QAConfigDefaultsService,
        )

        provider = kb_config.get("provider")
        vector_db_name = kb_config.get("vector_db_name")
        collection_name = kb_config.get("collection_name")
        if _is_blank(provider) or _is_blank(vector_db_name) or _is_blank(collection_name):
            return None

        embedding_config_id = kb_config.get("embedding_config_id")
        embedding_provider = kb_config.get("embedding_provider")
        embedding_model = kb_config.get("embedding_model")
        embedding = None
        if embedding_config_id:
            embedding = await EmbeddingConfigCRUDService(self.session).get_by_id(int(embedding_config_id))
        if embedding is None and embedding_provider and embedding_model:
            embedding = await EmbeddingConfigCRUDService(self.session).get_by_provider_and_model(
                embedding_provider, embedding_model
            )

        config = await QAConfigDefaultsService(self.session).get_active_config() or {}
        retrieval = config.get("retrieval_config") or {}
        rerank_info = await self._resolve_rerank(retrieval, config.get("rerank_model"))
        if kb_config.get("rerank_provider") and kb_config.get("rerank_model"):
            rerank_info = {
                "provider": kb_config.get("rerank_provider"),
                "model_name": kb_config.get("rerank_model"),
            }

        return {
            "qa_config_id": config.get("id"),
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "provider": provider,
            "vector_db_name": vector_db_name,
            "collection_name": collection_name,
            "embedding_config_id": embedding.id if embedding else embedding_config_id,
            "embedding_provider": (embedding.provider if embedding else embedding_provider),
            "embedding_model": (embedding.model_name if embedding else embedding_model),
            "dimension": kb_config.get("dimension"),
            "metric_type": kb_config.get("metric_type") or "COSINE",
            "retrieve_n": kb_config.get("recall_top_k") or retrieval.get("retrieve_n"),
            "top_k": kb_config.get("top_k") or retrieval.get("top_k"),
            "similarity_threshold": kb_config.get("threshold")
            if kb_config.get("threshold") is not None
            else retrieval.get("similarity_threshold"),
            "enable_rerank": bool(kb_config.get("rerank_provider") and kb_config.get("rerank_model")),
            "rerank_provider": rerank_info.get("provider"),
            "rerank_model": rerank_info.get("model_name"),
            "rerank_top_n": kb_config.get("rerank_top_n") or retrieval.get("rerank_top_n"),
            "rerank_threshold": kb_config.get("rerank_threshold")
            if kb_config.get("rerank_threshold") is not None
            else retrieval.get("rerank_threshold"),
        }

    async def _resolve_rerank(
        self, retrieval: Dict[str, Any], rerank_model: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        if rerank_model and rerank_model.get("provider"):
            return {
                "provider": rerank_model.get("provider"),
                "model_name": rerank_model.get("model_name"),
            }
        rerank_model_id = retrieval.get("rerank_model_id")
        if not retrieval.get("enable_rerank") or not rerank_model_id:
            return {}
        stmt = select(RerankConfig).where(
            RerankConfig.id == int(rerank_model_id),
            RerankConfig.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        orm = result.scalar_one_or_none()
        if not orm:
            return {}
        return {"provider": orm.provider, "model_name": orm.model_name}

    async def _get_live_collection(
        self, provider: str, vector_db_name: str, collection_name: str
    ) -> Any:
        """以下拉列表同一数据源为准：向量库实况集合，而不是仅查 metadata 表。"""
        from rag_workbench.studio.services.pipeline.collection_pipeline_service import (
            CollectionService,
        )

        try:
            return await CollectionService(self.session).get_collection(
                provider, vector_db_name, collection_name
            )
        except ValueError:
            raise
        except Exception as exc:
            logger.warning(
                "[知识库绑定] 查询集合失败 provider=%s vdb=%s name=%s 错误=%s",
                provider, vector_db_name, collection_name, exc,
            )
            raise KnowledgeBaseUnavailable(
                f"无法确认集合 {collection_name} 是否存在"
            ) from exc

    async def _load_session(self, session_id: int) -> Optional[ChatSession]:
        stmt = select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.deleted_flag.is_(False),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _persist_snapshot(self, chat_session: ChatSession, snapshot: Dict[str, Any]) -> None:
        meta = dict(chat_session.metadata_json or {})
        meta["kb_snapshot"] = snapshot
        chat_session.metadata_json = meta
        await self.session.flush()
        logger.info(
            "[知识库快照] 已写入 session_id=%s collection=%s",
            chat_session.id,
            snapshot.get("collection_name"),
        )
