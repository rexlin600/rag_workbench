"""知识库直配服务（Weknora 直配模式 · 方案 §2/§5/§9）。

创建与保存共用一条路径：事务内原子校验全部资源与能力门控，任一字段
失败即整体回滚并按字段返回错误；结构性变更（嵌入/向量库/维度/schema/
切块/索引策略）在存在 active 索引修订时抛 ``IndexMigrationRequired``，
不允许原地更新。

本服务不做任何环境变量 fallback、不读 RuntimeProfile——资源只来自
``ai_*`` 实例表的显式 ID（方案 §1：执行期禁止基于环境变量的资源推断）。
"""

from __future__ import annotations

import hashlib
import json
import logging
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
from foundation.domains.pipeline.models.kb_config import (
    FORMAT_GROUPS,
    MODEL_ROLES,
    KnowledgeBaseGraphConfig,
    KnowledgeBaseIndexConfig,
    KnowledgeBaseMediaConfig,
    KnowledgeBaseModelBinding,
    KnowledgeBaseParserBinding,
    KnowledgeBaseProcessingConfig,
)
from foundation.domains.pipeline.models.kb_index import KnowledgeIndexRevision
from foundation.domains.pipeline.models.knowledge_base import KnowledgeBase
from foundation.domains.pipeline.schemas.req.kb_direct_config_req import (
    KBDirectConfigPayload,
    KBDirectConfigResult,
)
from foundation.engine.processing.chunker.factory import ChunkStrategyFactory

logger = logging.getLogger(__name__)

#: 运行时已适配的向量引擎（方案 §2：runtime_ready=false 不得进入可创建列表；
#: 与 vector_store_registry 目录一致——chroma 已剔除）
RUNTIME_ADAPTED_VECTOR_ENGINES = {"milvus", "pgvector", "dashvector"}

#: 按引擎收窄的距离度量（方案 §2：DashVector 仅暴露 cosine/dotproduct）
ENGINE_ALLOWED_METRICS: dict[str, set[str]] = {
    "milvus": {"COSINE", "IP", "L2"},
    "pgvector": {"COSINE", "IP", "L2"},
    "dashvector": {"COSINE", "IP"},
}

#: 父子分块（chunk_level/parent_id 字段）支持的引擎
ENGINE_PARENT_CHILD: set[str] = {"milvus", "pgvector"}

#: 角色所属目标列（与 ck_kb_model_role_target 约束一致）
_ROLE_KIND_TARGET = {
    "embedding": (EmbeddingConfig, "embedding_config_id"),
    "reranker": (RerankConfig, "rerank_config_id"),
    "summary": (LLMConfig, "llm_config_id"),
    "metadata": (LLMConfig, "llm_config_id"),
    "question_generation": (LLMConfig, "llm_config_id"),
    "graph_extract": (LLMConfig, "llm_config_id"),
}


class ConfigValidationError(ValueError):
    """配置校验失败：errors 为字段级错误清单（API 转 422）。"""

    def __init__(self, errors: list[dict[str, str]]):
        self.errors = errors
        super().__init__(f"知识库配置校验失败：{errors}")


class IndexMigrationRequired(Exception):
    """结构性变更命中已有 active 索引修订：需走索引迁移，不允许原地更新。"""

    def __init__(self, changed_fields: list[str]):
        self.changed_fields = changed_fields
        super().__init__(f"结构性变更需要索引迁移（不允许原地更新）：{changed_fields}")


def compute_compatibility_fingerprint(
    *,
    embedding: dict[str, Any],
    index: dict[str, Any],
    processing: dict[str, Any],
) -> str:
    """嵌入/维度/度量/存储/schema/切块的兼容性指纹（修订快照与迁移判定共用）。"""
    material = {
        "embedding": {
            "config_id": embedding.get("config_id"),
            "revision": embedding.get("revision"),
            "dimension": embedding.get("dimension"),
        },
        "vector_database_id": index.get("vector_database_id"),
        "distance_metric": index.get("distance_metric"),
        "hybrid_enabled": bool(index.get("hybrid_enabled")),
        "parent_child_enabled": bool(index.get("parent_child_enabled")),
        "collection_schema": index.get("collection_schema") or {},
        "index_params": index.get("index_params") or {},
        "chunk_strategy_code": processing.get("chunk_strategy_code"),
        "chunk_params": processing.get("chunk_params") or {},
    }
    raw = json.dumps(material, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _index_material_from_payload(payload: KBDirectConfigPayload, embedding: dict[str, Any]) -> dict[str, Any]:
    return compute_compatibility_fingerprint(
        embedding=embedding,
        index=payload.index.model_dump(),
        processing={
            "chunk_strategy_code": payload.processing.chunk_strategy_code,
            "chunk_params": payload.processing.chunk_params,
        },
    )


def _index_material_from_revision(rev: KnowledgeIndexRevision) -> str:
    return rev.compatibility_fingerprint


class KBDirectConfigService:
    """知识库直配：校验 + 落库 + 索引修订生命周期。"""

    def __init__(self, session: AsyncSession, kb: KnowledgeBase | None = None):
        self.session = session
        self._kb = kb

    # ===================== 校验 =====================

    async def _validate(self, payload: KBDirectConfigPayload) -> dict[str, Any]:
        """全量原子校验；返回校验通过的资源快照（供落库与指纹计算）。"""
        errors: list[dict[str, str]] = []

        def err(field: str, message: str) -> None:
            errors.append({"field": field, "message": message})

        # 类型/策略门控（方案 §2：后端必须拒绝未启用的 Wiki）
        if payload.type != "rag" or payload.index_strategy != "rag_vector":
            err("type", "当前仅支持 rag + rag_vector；Wiki 知识库尚未启用")

        # 名称唯一（同租户活跃行）
        dup = await self.session.execute(
            select(KnowledgeBase.id).where(
                KnowledgeBase.name == payload.name.strip(),
                KnowledgeBase.deleted_flag.is_(False),
                KnowledgeBase.id != (self._kb.id if self._kb else -1),
            )
        )
        if dup.fetchone() is not None:
            err("name", f"知识库名称已存在：{payload.name.strip()}")

        # 文件存储
        storage = await self.session.get(FileStorage, payload.storage_instance_id)
        if storage is None or storage.deleted_flag:
            err("storage_instance_id", f"文件存储实例不存在：{payload.storage_instance_id}")
        elif not storage.enabled:
            err("storage_instance_id", f"文件存储实例已禁用：{storage.storage_name}")

        # 模型绑定（角色唯一 + 目标存在/enabled + role/kind 匹配）
        embedding_snapshot: dict[str, Any] | None = None
        seen_roles: set[str] = set()
        for binding in payload.model_bindings:
            role = binding.role
            if role in seen_roles:
                err(f"model_bindings.{role}", f"角色 {role} 重复绑定（每角色至多一个）")
                continue
            seen_roles.add(role)
            model_cls, _col = _ROLE_KIND_TARGET[role]
            row = await self.session.get(model_cls, binding.config_id)
            enabled = getattr(row, "is_enabled", None)
            enabled = enabled if enabled is not None else getattr(row, "enable", None)
            if row is None or getattr(row, "deleted_flag", False):
                err(f"model_bindings.{role}", f"绑定的模型配置不存在：{binding.config_id}")
            elif enabled is False:
                name = getattr(row, "model_display_name", None) or getattr(row, "model_name", "")
                err(f"model_bindings.{role}", f"绑定的模型已停用：{name}")
            elif role == "embedding":
                dim = getattr(row, "dimensions", None) or []
                dimension = max(dim) if isinstance(dim, list) and dim else None
                if not dimension or int(dimension) <= 0:
                    err("model_bindings.embedding", "嵌入模型缺少正整数维度，无法用于索引")
                else:
                    embedding_snapshot = {
                        "config_id": row.id,
                        "revision": getattr(row, "config_revision", 1) or 1,
                        "dimension": int(dimension),
                        "model_name": getattr(row, "model_name", ""),
                    }

        if "embedding" not in seen_roles:
            err("model_bindings.embedding", "RAG 知识库必须绑定已启用的嵌入模型")

        # 索引配置
        index = payload.index
        vector_db = await self.session.get(VectorDatabase, index.vector_database_id)
        if vector_db is None or getattr(vector_db, "deleted_flag", False):
            err("index.vector_database_id", f"向量数据库实例不存在：{index.vector_database_id}")
        elif not vector_db.enabled:
            err("index.vector_database_id", f"向量数据库实例已禁用：{vector_db.vector_db_name}")
        elif vector_db.engine_type not in RUNTIME_ADAPTED_VECTOR_ENGINES:
            err(
                "index.vector_database_id",
                f"向量引擎 {vector_db.engine_type} 运行时尚未适配，不能创建知识库",
            )
        else:
            allowed = ENGINE_ALLOWED_METRICS.get(vector_db.engine_type, set())
            if index.distance_metric not in allowed:
                err(
                    "index.distance_metric",
                    f"{vector_db.engine_type} 不支持度量 {index.distance_metric}"
                    f"（可选：{', '.join(sorted(allowed))}）",
                )
            if index.hybrid_enabled and getattr(vector_db, "hybrid_support", "none") != "native":
                err("index.hybrid_enabled", f"向量库 {vector_db.vector_db_name} 不支持原生混合检索")
            if index.parent_child_enabled and vector_db.engine_type not in ENGINE_PARENT_CHILD:
                err(
                    "index.parent_child_enabled",
                    f"{vector_db.engine_type} 不支持父子分块字段（chunk_level/parent_id）",
                )

        # 加工配置（切块策略与参数）
        strategy_code = payload.processing.chunk_strategy_code
        if not ChunkStrategyFactory.is_registered(strategy_code):
            err("processing.chunk_strategy_code", f"未注册的切块策略：{strategy_code}")
        else:
            chunk_params = payload.processing.chunk_params or {}
            if strategy_code == "semantic" and embedding_snapshot is None:
                err("processing.chunk_strategy_code", "语义切块要求已启用的嵌入绑定")
            if strategy_code == "parent_child":
                if not index.parent_child_enabled:
                    err(
                        "processing.chunk_strategy_code",
                        "父子切块要求索引配置启用 parent_child_enabled（以建出 chunk_level/parent_id 字段）",
                    )
                parent_size = chunk_params.get("parent_chunk_size")
                child_size = chunk_params.get("child_chunk_size")
                if parent_size and child_size and int(child_size) >= int(parent_size):
                    err("processing.chunk_params.child_chunk_size", "子块大小必须小于父块大小")
                for size_key, overlap_key in (
                    ("parent_chunk_size", "parent_chunk_overlap"),
                    ("child_chunk_size", "child_chunk_overlap"),
                ):
                    size_v = chunk_params.get(size_key)
                    overlap_v = chunk_params.get(overlap_key)
                    if size_v and overlap_v and int(overlap_v) >= int(size_v):
                        err(
                            f"processing.chunk_params.{overlap_key}",
                            f"{overlap_key} 必须小于对应 {size_key}",
                        )

        # 解析引擎绑定（存在/enabled/回退不自学）
        seen_groups: set[str] = set()
        for binding in payload.parser_bindings:
            group = binding.format_group
            if group in seen_groups:
                err(f"parser_bindings.{group}", f"格式组 {group} 重复绑定")
                continue
            seen_groups.add(group)
            if group not in FORMAT_GROUPS:
                err(f"parser_bindings.{group}", f"非法格式组：{group}")
                continue
            if binding.parsing_engine_id is not None:
                engine = await self.session.get(ParsingEngine, binding.parsing_engine_id)
                if engine is None or engine.deleted_flag:
                    err(f"parser_bindings.{group}", f"解析引擎不存在：{binding.parsing_engine_id}")
                elif not engine.enabled:
                    err(f"parser_bindings.{group}", f"解析引擎已停用：{engine.display_name or engine.engine_name}")
                if binding.fallback_engine_id is not None:
                    if binding.fallback_engine_id == binding.parsing_engine_id:
                        err(f"parser_bindings.{group}", "回退引擎不能与主解析器相同")
                    fallback = await self.session.get(ParsingEngine, binding.fallback_engine_id)
                    if fallback is None or fallback.deleted_flag or not fallback.enabled:
                        err(f"parser_bindings.{group}", f"回退解析引擎不可用：{binding.fallback_engine_id}")

        # 媒体配置（kind 匹配由 DB 约束 + 此处事务校验双保险）
        media = payload.media
        if media.image_enabled:
            if media.vision_model_id is None:
                err("media.vision_model_id", "开启图像处理必须绑定视觉模型")
            else:
                vision = await self.session.get(MediaModelConfig, media.vision_model_id)
                if vision is None or vision.deleted_flag or not vision.is_enabled:
                    err("media.vision_model_id", f"视觉模型不可用：{media.vision_model_id}")
                elif vision.model_kind != "vision":
                    err("media.vision_model_id", f"绑定的媒体模型类别为 {vision.model_kind}，需要 vision")
        if media.audio_enabled:
            if media.asr_model_id is None:
                err("media.asr_model_id", "开启音频处理必须绑定 ASR 模型")
            else:
                asr = await self.session.get(MediaModelConfig, media.asr_model_id)
                if asr is None or asr.deleted_flag or not asr.is_enabled:
                    err("media.asr_model_id", f"ASR 模型不可用：{media.asr_model_id}")
                elif asr.model_kind != "asr":
                    err("media.asr_model_id", f"绑定的媒体模型类别为 {asr.model_kind}，需要 asr")

        # 图谱配置
        graph = payload.graph
        if graph.enabled:
            if graph.graph_store_id is None:
                err("graph.graph_store_id", "开启图谱必须选择图数据库实例")
            else:
                store = await self.session.get(GraphStore, graph.graph_store_id)
                if store is None or getattr(store, "deleted_flag", False):
                    err("graph.graph_store_id", f"图数据库实例不存在：{graph.graph_store_id}")
                elif not getattr(store, "enabled", True):
                    err("graph.graph_store_id", f"图数据库实例已禁用：{store.name}")
            if graph.graph_extract_llm_config_id is None:
                err("graph.graph_extract_llm_config_id", "开启图谱必须绑定图谱抽取 LLM")
            else:
                llm = await self.session.get(LLMConfig, graph.graph_extract_llm_config_id)
                if llm is None or getattr(llm, "deleted_flag", False):
                    err("graph.graph_extract_llm_config_id", "图谱抽取 LLM 不存在")
                elif getattr(llm, "is_enabled", True) is False:
                    err("graph.graph_extract_llm_config_id", "图谱抽取 LLM 已停用")

        if errors:
            raise ConfigValidationError(errors)

        return {
            "embedding": embedding_snapshot or {},
            "vector_db": vector_db,
        }

    # ===================== 保存 =====================

    async def create(self, payload: KBDirectConfigPayload) -> KBDirectConfigResult:
        """创建 KB + 完整直配（创建即索引修订 r1 provisioning；Collection 懒建）。"""
        self._kb = None
        snapshot = await self._validate(payload)
        kb = KnowledgeBase(
            name=payload.name.strip(),
            description=payload.description,
            tags=payload.tags,
            kb_type=payload.type,
            index_strategy=payload.index_strategy,
            status="draft",
            settings=payload.settings or {},
            storage_instance_id=payload.storage_instance_id,
            config_revision=1,
        )
        self.session.add(kb)
        await self.session.flush()
        self._kb = kb
        await self._write_config(payload)
        await self._ensure_revision(payload, snapshot)
        await self.session.commit()
        return KBDirectConfigResult(
            knowledge_base_id=kb.id, config_revision=kb.config_revision,
        )

    async def save(self, kb_id: int, payload: KBDirectConfigPayload) -> KBDirectConfigResult:
        """保存既有 KB 配置：非结构性变更原地生效；结构性变更须走索引迁移。"""
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KeyError(f"知识库不存在：{kb_id}")
        self._kb = kb
        snapshot = await self._validate(payload)
        new_fingerprint = _index_material_from_payload(payload, snapshot["embedding"])

        # active 修订存在 → 结构性变更拒绝原地更新（方案 §5 索引配置）
        active_rev_id = kb.active_index_revision_id
        if active_rev_id:
            active_rev = await self.session.get(KnowledgeIndexRevision, active_rev_id)
            if active_rev and _index_material_from_revision(active_rev) != new_fingerprint:
                changed = self._structural_diff(active_rev, payload, snapshot)
                raise IndexMigrationRequired(changed)

        kb.name = payload.name.strip()
        kb.description = payload.description
        kb.tags = payload.tags
        kb.kb_type = payload.type
        kb.index_strategy = payload.index_strategy
        kb.settings = payload.settings or {}
        kb.storage_instance_id = payload.storage_instance_id
        kb.config_revision += 1
        await self._write_config(payload)

        # 未激活的 provisioning 修订跟随最新配置刷新快照（激活后才不可变）
        pending = await self._pending_revision(kb.id)
        if pending is not None:
            await self._refresh_revision(pending, payload, snapshot, new_fingerprint)
        else:
            await self._ensure_revision(payload, snapshot)
        await self.session.commit()
        return KBDirectConfigResult(
            knowledge_base_id=kb.id, config_revision=kb.config_revision,
        )

    # ===================== 配置行落库 =====================

    async def _write_config(self, payload: KBDirectConfigPayload) -> None:
        kb_id = self._kb.id
        rev = self._kb.config_revision

        # 模型绑定：全量替换（每角色一行）
        for row in (
            await self.session.execute(
                select(KnowledgeBaseModelBinding).where(KnowledgeBaseModelBinding.knowledge_base_id == kb_id)
            )
        ).scalars():
            await self.session.delete(row)
        await self.session.flush()
        for binding in payload.model_bindings:
            _, col = _ROLE_KIND_TARGET[binding.role]
            kwargs: dict[str, Any] = {
                "knowledge_base_id": kb_id,
                "role": binding.role,
                "required": binding.required,
                "enabled": binding.enabled,
                "parameter_overrides": binding.parameter_overrides or {},
            }
            kwargs[col] = binding.config_id
            self.session.add(KnowledgeBaseModelBinding(**kwargs))

        # 解析绑定：全量替换（每格式组一行）
        for row in (
            await self.session.execute(
                select(KnowledgeBaseParserBinding).where(KnowledgeBaseParserBinding.knowledge_base_id == kb_id)
            )
        ).scalars():
            await self.session.delete(row)
        await self.session.flush()
        for binding in payload.parser_bindings:
            self.session.add(
                KnowledgeBaseParserBinding(
                    knowledge_base_id=kb_id,
                    format_group=binding.format_group,
                    parsing_engine_id=binding.parsing_engine_id,
                    fallback_engine_id=binding.fallback_engine_id,
                    parameter_overrides=binding.parameter_overrides or {},
                    enabled=binding.enabled,
                    config_revision=rev,
                )
            )

        # 一行式配置：upsert
        processing = (
            await self.session.execute(
                select(KnowledgeBaseProcessingConfig).where(KnowledgeBaseProcessingConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        proc_fields = dict(
            preset_id=payload.processing.preset_id,
            preset_version=None,
            chunk_strategy_code=payload.processing.chunk_strategy_code,
            chunk_params=payload.processing.chunk_params or {},
            ocr_config=payload.processing.ocr_config or {},
            table_config=payload.processing.table_config or {},
            enrichment_config=payload.processing.enrichment_config or {},
            config_revision=rev,
        )
        if processing is None:
            self.session.add(KnowledgeBaseProcessingConfig(knowledge_base_id=kb_id, **proc_fields))
        else:
            for k, v in proc_fields.items():
                setattr(processing, k, v)

        media = (
            await self.session.execute(
                select(KnowledgeBaseMediaConfig).where(KnowledgeBaseMediaConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        media_fields = dict(
            image_enabled=payload.media.image_enabled,
            vision_model_id=payload.media.vision_model_id,
            image_description_language=payload.media.image_description_language,
            image_parse_instruction=payload.media.image_parse_instruction,
            image_extract_text=payload.media.image_extract_text,
            image_extract_table=payload.media.image_extract_table,
            audio_enabled=payload.media.audio_enabled,
            asr_model_id=payload.media.asr_model_id,
            config_revision=rev,
        )
        if media is None:
            self.session.add(KnowledgeBaseMediaConfig(knowledge_base_id=kb_id, **media_fields))
        else:
            for k, v in media_fields.items():
                setattr(media, k, v)

        index_cfg = (
            await self.session.execute(
                select(KnowledgeBaseIndexConfig).where(KnowledgeBaseIndexConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        idx = payload.index
        index_fields = dict(
            vector_database_id=idx.vector_database_id,
            distance_metric=idx.distance_metric,
            hybrid_enabled=idx.hybrid_enabled,
            sparse_config=idx.sparse_config or {},
            parent_child_enabled=idx.parent_child_enabled,
            collection_schema=idx.collection_schema or {},
            index_params=idx.index_params or {},
            retrieval_config=idx.retrieval_config or {},
            config_revision=rev,
        )
        if index_cfg is None:
            self.session.add(KnowledgeBaseIndexConfig(knowledge_base_id=kb_id, **index_fields))
        else:
            for k, v in index_fields.items():
                setattr(index_cfg, k, v)

        graph_cfg = (
            await self.session.execute(
                select(KnowledgeBaseGraphConfig).where(KnowledgeBaseGraphConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        graph = payload.graph
        namespace = graph_cfg.namespace if graph_cfg else f"kb_{kb_id}"
        graph_fields = dict(
            enabled=graph.enabled,
            graph_store_id=graph.graph_store_id,
            graph_extract_llm_config_id=graph.graph_extract_llm_config_id,
            entity_schema=graph.entity_schema or {},
            relation_schema=graph.relation_schema or {},
            namespace=namespace,
            config_revision=rev,
        )
        if graph_cfg is None:
            self.session.add(KnowledgeBaseGraphConfig(knowledge_base_id=kb_id, **graph_fields))
        else:
            for k, v in graph_fields.items():
                setattr(graph_cfg, k, v)

    # ===================== 索引修订 =====================

    async def _pending_revision(self, kb_id: int) -> KnowledgeIndexRevision | None:
        rows = (
            await self.session.execute(
                select(KnowledgeIndexRevision)
                .where(
                    KnowledgeIndexRevision.knowledge_base_id == kb_id,
                    KnowledgeIndexRevision.state == "provisioning",
                )
                .order_by(KnowledgeIndexRevision.revision.desc())
            )
        ).scalars().all()
        return rows[0] if rows else None

    async def _ensure_revision(
        self, payload: KBDirectConfigPayload, snapshot: dict[str, Any]
    ) -> KnowledgeIndexRevision:
        fingerprint = _index_material_from_payload(payload, snapshot["embedding"])
        last = (
            await self.session.execute(
                select(KnowledgeIndexRevision.revision)
                .where(KnowledgeIndexRevision.knowledge_base_id == self._kb.id)
                .order_by(KnowledgeIndexRevision.revision.desc())
                .limit(1)
            )
        ).scalar()
        rev = KnowledgeIndexRevision(
            knowledge_base_id=self._kb.id,
            revision=(last or 0) + 1,
            state="provisioning",
            config_revision=self._kb.config_revision,
            model_bindings_snapshot=self._model_bindings_snapshot(payload),
            processing_config_snapshot=payload.processing.model_dump(),
            index_config_snapshot=payload.index.model_dump(),
            media_config_snapshot=payload.media.model_dump(),
            compatibility_fingerprint=fingerprint,
        )
        self.session.add(rev)
        await self.session.flush()
        return rev

    async def _refresh_revision(
        self,
        revision: KnowledgeIndexRevision,
        payload: KBDirectConfigPayload,
        snapshot: dict[str, Any],
        fingerprint: str,
    ) -> None:
        revision.config_revision = self._kb.config_revision
        revision.model_bindings_snapshot = self._model_bindings_snapshot(payload)
        revision.processing_config_snapshot = payload.processing.model_dump()
        revision.index_config_snapshot = payload.index.model_dump()
        revision.media_config_snapshot = payload.media.model_dump()
        revision.compatibility_fingerprint = fingerprint

    def _model_bindings_snapshot(self, payload: KBDirectConfigPayload) -> dict[str, Any]:
        return {b.role: {"config_id": b.config_id, "enabled": b.enabled} for b in payload.model_bindings}

    def _structural_diff(
        self, active_rev: KnowledgeIndexRevision, payload: KBDirectConfigPayload, snapshot: dict[str, Any]
    ) -> list[str]:
        """对比 active 修订快照，给出结构性变更字段（供迁移提示）。"""
        changed: list[str] = []
        old_idx = active_rev.index_config_snapshot or {}
        new_idx = payload.index.model_dump()
        field_map = [
            ("vector_database_id", "index.vector_database_id"),
            ("distance_metric", "index.distance_metric"),
            ("hybrid_enabled", "index.hybrid_enabled"),
            ("parent_child_enabled", "index.parent_child_enabled"),
        ]
        for key, label in field_map:
            if old_idx.get(key) != new_idx.get(key):
                changed.append(label)
        old_embed = (active_rev.model_bindings_snapshot or {}).get("embedding", {})
        new_embed = {"config_id": snapshot["embedding"].get("config_id")}
        if old_embed.get("config_id") != new_embed["config_id"]:
            changed.append("model_bindings.embedding")
        old_proc = active_rev.processing_config_snapshot or {}
        if old_proc.get("chunk_strategy_code") != payload.processing.chunk_strategy_code:
            changed.append("processing.chunk_strategy_code")
        elif (old_proc.get("chunk_params") or {}) != (payload.processing.chunk_params or {}):
            changed.append("processing.chunk_params")
        return changed

    # ===================== 读取 =====================

    async def get_config(self, kb_id: int) -> dict[str, Any]:
        """聚合返回 KB 直配全量合同（设置侧栏回填）。"""
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KeyError(f"知识库不存在：{kb_id}")
        bindings = (
            await self.session.execute(
                select(KnowledgeBaseModelBinding).where(KnowledgeBaseModelBinding.knowledge_base_id == kb_id)
            )
        ).scalars().all()
        parsers = (
            await self.session.execute(
                select(KnowledgeBaseParserBinding).where(KnowledgeBaseParserBinding.knowledge_base_id == kb_id)
            )
        ).scalars().all()
        processing = (
            await self.session.execute(
                select(KnowledgeBaseProcessingConfig).where(KnowledgeBaseProcessingConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        media = (
            await self.session.execute(
                select(KnowledgeBaseMediaConfig).where(KnowledgeBaseMediaConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        index_cfg = (
            await self.session.execute(
                select(KnowledgeBaseIndexConfig).where(KnowledgeBaseIndexConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()
        graph_cfg = (
            await self.session.execute(
                select(KnowledgeBaseGraphConfig).where(KnowledgeBaseGraphConfig.knowledge_base_id == kb_id)
            )
        ).scalar_one_or_none()

        def _target_id(b: KnowledgeBaseModelBinding) -> int | None:
            _, col = _ROLE_KIND_TARGET[b.role]
            return getattr(b, col)

        return {
            "id": kb.id,
            "name": kb.name,
            "description": kb.description,
            "tags": kb.tags or [],
            "type": kb.kb_type,
            "index_strategy": kb.index_strategy,
            "status": kb.status,
            "storage_instance_id": kb.storage_instance_id,
            "active_index_revision_id": kb.active_index_revision_id,
            "config_revision": kb.config_revision,
            "settings": kb.settings or {},
            "model_bindings": [
                {
                    "role": b.role,
                    "config_id": _target_id(b),
                    "enabled": b.enabled,
                    "required": b.required,
                    "parameter_overrides": b.parameter_overrides or {},
                }
                for b in bindings
            ],
            "parser_bindings": [
                {
                    "format_group": p.format_group,
                    "parsing_engine_id": p.parsing_engine_id,
                    "fallback_engine_id": p.fallback_engine_id,
                    "parameter_overrides": p.parameter_overrides or {},
                    "enabled": p.enabled,
                }
                for p in parsers
            ],
            "processing": (
                {
                    "preset_id": processing.preset_id,
                    "chunk_strategy_code": processing.chunk_strategy_code,
                    "chunk_params": processing.chunk_params or {},
                    "ocr_config": processing.ocr_config or {},
                    "table_config": processing.table_config or {},
                    "enrichment_config": processing.enrichment_config or {},
                }
                if processing
                else None
            ),
            "media": (
                {
                    "image_enabled": media.image_enabled,
                    "vision_model_id": media.vision_model_id,
                    "image_description_language": media.image_description_language,
                    "image_parse_instruction": media.image_parse_instruction,
                    "image_extract_text": media.image_extract_text,
                    "image_extract_table": media.image_extract_table,
                    "audio_enabled": media.audio_enabled,
                    "asr_model_id": media.asr_model_id,
                }
                if media
                else None
            ),
            "index": (
                {
                    "vector_database_id": index_cfg.vector_database_id,
                    "distance_metric": index_cfg.distance_metric,
                    "hybrid_enabled": index_cfg.hybrid_enabled,
                    "sparse_config": index_cfg.sparse_config or {},
                    "parent_child_enabled": index_cfg.parent_child_enabled,
                    "collection_schema": index_cfg.collection_schema or {},
                    "index_params": index_cfg.index_params or {},
                    "retrieval_config": index_cfg.retrieval_config or {},
                }
                if index_cfg
                else None
            ),
            "graph": (
                {
                    "enabled": graph_cfg.enabled,
                    "graph_store_id": graph_cfg.graph_store_id,
                    "graph_extract_llm_config_id": graph_cfg.graph_extract_llm_config_id,
                    "namespace": graph_cfg.namespace,
                    "entity_schema": graph_cfg.entity_schema or {},
                    "relation_schema": graph_cfg.relation_schema or {},
                }
                if graph_cfg
                else None
            ),
        }
