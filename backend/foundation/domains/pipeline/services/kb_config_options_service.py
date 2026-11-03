"""知识库设置侧栏的可选资源目录（方案 §2「创建前置条件与默认」）。

只列出已启用且运行时已适配的基础资源；度量选项随选中实例收窄
（DashVector 仅 cosine/dotproduct）；缺失资源时前端按 missing_hints
引导跳转对应管理页。不返回任何连接明文/密钥。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.models.embedding_config import EmbeddingConfig
from foundation.domains.ai_config.models.file_storage import FileStorage
from foundation.domains.ai_config.models.graph_store import GraphStore
from foundation.domains.ai_config.models.llm_config import LLMConfig
from foundation.domains.ai_config.models.media_model import MediaModelConfig
from foundation.domains.ai_config.models.parsing_engine import ParsingEngine
from foundation.domains.ai_config.models.rerank_config import RerankConfig
from foundation.domains.ai_config.models.vector_database import VectorDatabase
from foundation.domains.pipeline.services.kb_direct_config_service import (
    ENGINE_ALLOWED_METRICS,
    ENGINE_HYBRID_FORCED_METRIC,
    ENGINE_HYBRID_NATIVE,
    ENGINE_PARENT_CHILD,
    RUNTIME_ADAPTED_VECTOR_ENGINES,
    embedding_default_dimension,
    embedding_supported_dimensions,
)


class KBConfigOptionsService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def build(self) -> dict[str, Any]:
        storages = (
            await self.session.execute(
                select(FileStorage).where(FileStorage.deleted_flag.is_(False), FileStorage.enabled.is_(True))
            )
        ).scalars().all()
        embeddings = (
            await self.session.execute(
                select(EmbeddingConfig).where(EmbeddingConfig.deleted_flag.is_(False))
            )
        ).scalars().all()
        llms = (
            await self.session.execute(
                select(LLMConfig).where(LLMConfig.deleted_flag.is_(False), LLMConfig.is_enabled.is_(True))
            )
        ).scalars().all()
        reranks = (
            await self.session.execute(
                select(RerankConfig).where(RerankConfig.deleted_flag.is_(False), RerankConfig.is_enabled.is_(True))
            )
        ).scalars().all()
        vector_dbs = (
            await self.session.execute(
                select(VectorDatabase).where(VectorDatabase.deleted_flag.is_(False), VectorDatabase.enabled.is_(True))
            )
        ).scalars().all()
        engines = (
            await self.session.execute(
                select(ParsingEngine).where(ParsingEngine.deleted_flag.is_(False), ParsingEngine.enabled.is_(True))
            )
        ).scalars().all()
        graph_stores = (
            await self.session.execute(
                select(GraphStore).where(GraphStore.deleted_flag.is_(False), GraphStore.enabled.is_(True))
            )
        ).scalars().all()
        media_models = (
            await self.session.execute(
                select(MediaModelConfig).where(
                    MediaModelConfig.deleted_flag.is_(False), MediaModelConfig.is_enabled.is_(True)
                )
            )
        ).scalars().all()

        def _dim(row: EmbeddingConfig) -> int | None:
            # 默认维度：新增模型表单的「默认参数」(model_config_extra.dimensions)
            # 优先，兼容旧数据回落最大档位——配置侧展示与回退统一用此口径
            return embedding_default_dimension(row)

        def _dim_choices(row: EmbeddingConfig) -> list[int]:
            """模型支持的维度档位（降序）；单档位模型返回空列表（无可选）。"""
            values = embedding_supported_dimensions(row)
            return sorted(values, reverse=True) if len(values) > 1 else []

        usable_vector_dbs = [v for v in vector_dbs if v.engine_type in RUNTIME_ADAPTED_VECTOR_ENGINES]

        return {
            "file_storages": [
                {
                    "id": s.id,
                    "storage_type": s.storage_type,
                    "storage_name": s.storage_name,
                    "display_name": s.display_name or s.storage_name,
                    "is_builtin": s.is_builtin,
                }
                for s in storages
            ],
            "default_storage_instance_id": next((s.id for s in storages if s.is_builtin), None),
            "embedding_models": [
                {
                    "id": e.id,
                    "model_name": e.model_name,
                    "model_display_name": e.model_display_name,
                    "provider": e.provider,
                    "dimension": _dim(e),
                    "dimensions": _dim_choices(e),
                    "enabled": e.is_enabled is not False,
                }
                for e in embeddings
            ],
            "llm_models": [
                {
                    "id": l.id,
                    "model_name": l.model_name,
                    "model_display_name": l.model_display_name,
                    "provider": l.provider,
                }
                for l in llms
            ],
            "rerank_models": [
                {
                    "id": r.id,
                    "model_name": r.model_name,
                    "model_display_name": r.model_display_name,
                    "provider": r.provider,
                }
                for r in reranks
            ],
            "vector_databases": [
                {
                    "id": v.id,
                    "engine_type": v.engine_type,
                    "vector_db_name": v.vector_db_name,
                    # 展示名优先（管理页填写名称），标识仅兜底
                    "vector_db_display_name": getattr(v, "vector_db_display_name", None) or v.vector_db_name,
                    "allowed_metrics": sorted(ENGINE_ALLOWED_METRICS.get(v.engine_type, [])),
                    # 混合检索：引擎适配层已实现即视为原生支持；实例行 hybrid_support
                    # 列可对未内置引擎（如 pgvector）显式声明 native
                    "hybrid_native": (
                        v.engine_type in ENGINE_HYBRID_NATIVE
                        or getattr(v, "hybrid_support", "none") == "native"
                    ),
                    # 引擎混合检索固定度量的场景（DashVector dotproduct ≈ IP）；空 = 不限制
                    "hybrid_metric": ENGINE_HYBRID_FORCED_METRIC.get(v.engine_type),
                    "parent_child": v.engine_type in ENGINE_PARENT_CHILD,
                }
                for v in usable_vector_dbs
            ],
            "parsing_engines": [
                {
                    "id": p.id,
                    "engine_type": p.engine_type,
                    "engine_name": p.engine_name,
                    "display_name": p.display_name or p.engine_name,
                    "supported_formats": p.supported_formats or [],
                    "is_builtin": p.is_builtin,
                }
                for p in engines
            ],
            "graph_stores": [
                {"id": g.id, "name": g.name, "engine_type": getattr(g, "engine_type", "neo4j")}
                for g in graph_stores
            ],
            "media_models": {
                "vision": [
                    {"id": m.id, "model_name": m.model_name, "model_display_name": m.model_display_name}
                    for m in media_models
                    if m.model_kind == "vision"
                ],
                "asr": [
                    {"id": m.id, "model_name": m.model_name, "model_display_name": m.model_display_name}
                    for m in media_models
                    if m.model_kind == "asr"
                ],
            },
            "format_groups": ["pdf", "word", "presentation", "spreadsheet", "markdown_text", "structured"],
            "chunk_strategies": ["simple", "layered", "no_chunk", "semantic", "parent_child", "record"],
        }
