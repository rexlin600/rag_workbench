"""知识库直配服务（Weknora 直配模式 · 方案 §2/§5/§9，配置单表化）。

创建与保存共用一条路径：事务内原子校验全部资源与能力门控，任一字段
失败即整体回滚并按字段返回错误。结构性配置（嵌入/向量库/维度/schema/
切块/索引策略）在配置首次保存后即冻结为不可变索引合同（与是否已上传
文档无关），此后变更抛 ``IndexMigrationRequired``，唯一出路是删除知识库
后重建；图谱/解析/媒体等运行时配置可随时调整，经上传时冻结的
effective_config_snapshot 于下次上传生效。

持久化为每 KB 一行 ``knowledge_base_configs``（原六表 + 预设已收敛）：
模型角色转显式列（enabled = 列非空）、解析路由/媒体/图谱 schema 各占
一个 JSONB 分区；对外 API 形状与校验规则不变。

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
    KnowledgeBaseConfig,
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

#: 按引擎收窄的距离度量（DashVector：COSINE=cosine、IP=dotproduct、L2=euclidean，
#: 三档齐备——dotproduct 为唯一支持稀疏检索的度量）
ENGINE_ALLOWED_METRICS: dict[str, set[str]] = {
    "milvus": {"COSINE", "IP", "L2"},
    "pgvector": {"COSINE", "IP", "L2"},
    "dashvector": {"COSINE", "IP", "L2"},
}

#: 引擎适配层已实现原生混合检索（hybrid_search + sparse_search 双实现）：
#: Milvus 走 SPARSE_FLOAT_VECTOR + BM25 Function，DashVector 走单向量
#: dotproduct + sparse_vector（阿里云官方推荐路径）。pgvector 无引擎实现，
#: 仅当实例行 hybrid_support 列显式声明 native 时放行（由实例配置兜底声明）。
ENGINE_HYBRID_NATIVE: set[str] = {"milvus", "dashvector"}

#: DashVector 混合检索集合在服务端强制 metric=dotproduct（对应本系统 IP）
ENGINE_HYBRID_FORCED_METRIC: dict[str, str] = {"dashvector": "IP"}

#: 父子分块（chunk_level/parent_id 字段）支持的引擎：三类引擎的 schema 均
#: 兼容 chunk_level/parent_id 关联字段（Milvus 固定列、pgvector 表列、
#: DashVector schema-free 自动扩展），集合建表时统一注入（见
#: collection_pipeline_service.PARENT_CHILD_SCHEMA_FIELDS）。
ENGINE_PARENT_CHILD: set[str] = {"milvus", "pgvector", "dashvector"}


def embedding_supported_dimensions(row: Any) -> list[int]:
    """嵌入模型声明的正整数维度档位（原序去重；非法/缺失返回空）。"""
    dims = getattr(row, "dimensions", None) or []
    if not isinstance(dims, list):
        return []
    return sorted({int(d) for d in dims if isinstance(d, (int, float)) and int(d) > 0})


def embedding_default_dimension(row: Any) -> int | None:
    """嵌入模型的默认维度（未显式选择时的统一回退口径）。

    新增模型表单的「默认参数」落在 ``model_config_extra.dimensions``（如
    text-embedding-v4 表单默认 1024），优先消费；旧数据/非法值回落最大档位。
    """
    supported = embedding_supported_dimensions(row)
    if not supported:
        return None
    extra = getattr(row, "model_config_extra", None) or {}
    chosen = extra.get("dimensions")
    try:
        chosen_int = int(chosen) if chosen is not None else None
    except (TypeError, ValueError):
        chosen_int = None
    if chosen_int is not None and chosen_int in supported:
        return chosen_int
    return max(supported)

#: 角色校验时的目标资源模型（存在/enabled/kind 校验用）
_ROLE_KIND_TARGET = {
    "embedding": EmbeddingConfig,
    "reranker": RerankConfig,
    "summary": LLMConfig,
    "metadata": LLMConfig,
    "question_generation": LLMConfig,
    "graph_extract": LLMConfig,
}

#: 角色 → knowledge_base_configs 显式列（enabled = 列非空；禁用/缺省 = NULL）
_ROLE_CONFIG_COLUMN = {
    "embedding": "embedding_config_id",
    "reranker": "rerank_config_id",
    "summary": "summary_llm_config_id",
    "metadata": "metadata_llm_config_id",
    "question_generation": "question_llm_config_id",
    "graph_extract": "graph_extract_llm_config_id",
}


class ConfigValidationError(ValueError):
    """配置校验失败：errors 为字段级错误清单（API 转 422）。"""

    def __init__(self, errors: list[dict[str, str]]):
        self.errors = errors
        super().__init__(f"知识库配置校验失败：{errors}")


class IndexMigrationRequired(Exception):
    """结构性变更命中已冻结的索引合同：不允许原地更新。

    配置首次保存后，嵌入/维度/向量库/度量/schema 即冻结为不可变
    索引合同（与是否已上传文档无关）；修订快照即合同本体，物理
    Collection 按其懒建。分块不属合同（修改仅对新上传文档生效）。
    变更的唯一出路是删除知识库后重建。
    """

    def __init__(self, changed_fields: list[str]):
        self.changed_fields = changed_fields
        self.locked = True
        super().__init__(f"结构性配置已锁定（不允许原地更新）：{changed_fields}")


def compute_compatibility_fingerprint(
    *,
    embedding: dict[str, Any],
    index: dict[str, Any],
) -> str:
    """嵌入/维度/度量/存储/schema 的兼容性指纹（修订快照元数据）。

    分块（strategy/params）不进指纹：它不决定物理 Collection schema，
    修改后仅对新上传文档生效（已入库文档沿用入库时冻结的切块快照）。
    """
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
    }
    raw = json.dumps(material, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _index_material_from_payload(payload: KBDirectConfigPayload, embedding: dict[str, Any]) -> dict[str, Any]:
    return compute_compatibility_fingerprint(
        embedding=embedding,
        index=payload.index.model_dump(),
    )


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
        embedding_active = False
        seen_roles: set[str] = set()
        for binding in payload.model_bindings:
            role = binding.role
            if role in seen_roles:
                err(f"model_bindings.{role}", f"角色 {role} 重复绑定（每角色至多一个）")
                continue
            seen_roles.add(role)
            model_cls = _ROLE_KIND_TARGET[role]
            row = await self.session.get(model_cls, binding.config_id)
            enabled = getattr(row, "is_enabled", None)
            enabled = enabled if enabled is not None else getattr(row, "enable", None)
            if row is None or getattr(row, "deleted_flag", False):
                err(f"model_bindings.{role}", f"绑定的模型配置不存在：{binding.config_id}")
            elif enabled is False:
                name = getattr(row, "model_display_name", None) or getattr(row, "model_name", "")
                err(f"model_bindings.{role}", f"绑定的模型已停用：{name}")
            elif role == "embedding":
                if binding.enabled:
                    embedding_active = True
                supported = embedding_supported_dimensions(row)
                if not supported:
                    err("model_bindings.embedding", "嵌入模型缺少正整数维度，无法用于索引")
                else:
                    # 维度显式可选：须在模型声明的维度档位内；缺省取模型默认维度
                    # （model_config_extra.dimensions，与新增模型表单默认参数一致）。
                    # 选中的维度进入兼容性指纹——变更走索引迁移。
                    dimension = int(binding.dimension) if binding.dimension is not None else embedding_default_dimension(row)
                    if binding.dimension is not None and dimension not in supported:
                        err(
                            "model_bindings.embedding.dimension",
                            f"嵌入模型不支持维度 {binding.dimension}（可选：{', '.join(str(d) for d in sorted(supported, reverse=True))}）",
                        )
                    else:
                        embedding_snapshot = {
                            "config_id": row.id,
                            "revision": getattr(row, "config_revision", 1) or 1,
                            "dimension": dimension,
                            "model_name": getattr(row, "model_name", ""),
                        }

        # 嵌入为单表显式 NOT NULL 列：绑定缺失或 enabled=false 均视为未绑定
        if not embedding_active:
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
            if index.hybrid_enabled and not (
                vector_db.engine_type in ENGINE_HYBRID_NATIVE
                or getattr(vector_db, "hybrid_support", "none") == "native"
            ):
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
            elif index.parent_child_enabled:
                # 反向一致性：字段已建出（chunk_level/parent_id）而策略不产父子层级时，
                # 入库文档该字段全空；检索层按集合声明会注入 chunk_level='child' 过滤，
                # 这些文档将永远不可检索（静默数据丢失），故保存时直接拦截。
                err(
                    "processing.chunk_strategy_code",
                    "索引已启用父子分块字段，分块策略必须为「父子切块」（parent_child）；"
                    "其他策略入库的文档 chunk_level 为空，会被父子检索过滤器排除而不可检索",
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
        """保存既有 KB 配置。

        首次保存（配置行尚不存在）允许任意取值，写入配置并建立索引合同
        r1；此后结构性配置永久锁定（与是否已上传文档无关），仅非结构性
        字段（基本信息/分块/重排/摘要/解析/媒体/图谱等）原地生效——分块
        变更经上传时冻结的快照只对新上传文档生效。
        """
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KeyError(f"知识库不存在：{kb_id}")
        self._kb = kb
        snapshot = await self._validate(payload)

        # 配置已保存 → 结构性配置永久锁定（基准 = 现存修订合同，按字段级
        # 差异判定）。嵌入/维度/向量库等一经冻结即决定物理 Collection
        # schema，换模型意味着全量向量失效——唯一出路是删除知识库后重建，
        # 不做原地改写。分块不在合同内，修改放行。
        existing_config = await KnowledgeBaseConfig.get_for_kb(self.session, kb.id)
        base_rev = (
            await self._baseline_revision(kb) if existing_config is not None else None
        )
        if base_rev is not None:
            changed = self._structural_diff(base_rev, payload, snapshot)
            if changed:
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

        # 索引合同仅在首次保存（无任何修订）时创建，此后冻结：不再新建、
        # 也不跟随配置刷新；非结构性变更经上传时冻结的快照生效
        if base_rev is None:
            await self._ensure_revision(payload, snapshot)
        await self.session.commit()
        return KBDirectConfigResult(
            knowledge_base_id=kb.id, config_revision=kb.config_revision,
        )

    async def _baseline_revision(self, kb: KnowledgeBase) -> KnowledgeIndexRevision | None:
        """锁定比较基准：现存最新修订合同（pending → active → 最新）。"""
        pending = await self._pending_revision(kb.id)
        if pending is not None:
            return pending
        if kb.active_index_revision_id:
            active = await self.session.get(KnowledgeIndexRevision, kb.active_index_revision_id)
            if active is not None:
                return active
        rows = (
            await self.session.execute(
                select(KnowledgeIndexRevision)
                .where(KnowledgeIndexRevision.knowledge_base_id == kb.id)
                .order_by(KnowledgeIndexRevision.revision.desc())
                .limit(1)
            )
        ).scalars().all()
        return rows[0] if rows else None

    # ===================== 配置行落库 =====================

    async def _write_config(self, payload: KBDirectConfigPayload) -> None:
        """payload 六组 → 单行 ``knowledge_base_configs``（创建与保存共用 upsert）。

        映射规则：
        - 模型角色数组 → 显式列（enabled=false/缺角色 = 列置 NULL；embedding
          必须有值），``required``/``parameter_overrides`` 收进
          ``model_binding_extras`` JSONB；
        - 解析绑定数组 → ``parser_routes`` JSONB（engine 存在/enabled、
          fallback≠self 已在 ``_validate`` 事务校验）；
        - 媒体标量 → ``media_config`` JSONB + ``vision_model_id``/``asr_model_id``；
        - 图谱 → ``graph_enabled``/``graph_store_id``/``graph_extract_llm_config_id``
          + ``graph_config``；首次启用写入 ``graph_namespace=kb_{id}`` 并保持稳定。
        """
        kb_id = self._kb.id
        rev = self._kb.config_revision
        cfg = await KnowledgeBaseConfig.get_for_kb(self.session, kb_id)
        if cfg is None:
            cfg = KnowledgeBaseConfig(knowledge_base_id=kb_id)
            self.session.add(cfg)

        # 模型绑定：全量替换（先清空角色列，再按 payload 回填）
        for col in _ROLE_CONFIG_COLUMN.values():
            setattr(cfg, col, None)
        extras: dict[str, Any] = {}
        for binding in payload.model_bindings:
            if not binding.enabled:
                continue
            setattr(cfg, _ROLE_CONFIG_COLUMN[binding.role], binding.config_id)
            extras[binding.role] = {
                "required": binding.required,
                "parameter_overrides": binding.parameter_overrides or {},
            }
            # 嵌入维度为索引合同的一部分：显式选择才写入（缺省 = 模型最大维度）
            if binding.role == "embedding" and binding.dimension is not None:
                extras[binding.role]["dimension"] = int(binding.dimension)
        cfg.model_binding_extras = extras

        # 解析绑定：全量替换
        cfg.parser_routes = [
            {
                "format_group": b.format_group,
                "parsing_engine_id": b.parsing_engine_id,
                "fallback_engine_id": b.fallback_engine_id,
                "parameter_overrides": b.parameter_overrides or {},
                "enabled": b.enabled,
            }
            for b in payload.parser_bindings
        ]

        # 加工
        cfg.chunk_strategy_code = payload.processing.chunk_strategy_code
        cfg.chunk_config = payload.processing.chunk_params or {}
        cfg.ocr_config = payload.processing.ocr_config or {}
        cfg.table_config = payload.processing.table_config or {}
        cfg.enrichment_config = payload.processing.enrichment_config or {}

        # 媒体：标量入 JSONB，模型 ID 为显式列
        media = payload.media
        cfg.media_config = {
            "image_enabled": media.image_enabled,
            "image_description_language": media.image_description_language,
            "image_parse_instruction": media.image_parse_instruction,
            "image_extract_text": media.image_extract_text,
            "image_extract_table": media.image_extract_table,
            "audio_enabled": media.audio_enabled,
        }
        cfg.vision_model_id = media.vision_model_id
        cfg.asr_model_id = media.asr_model_id

        # 索引
        idx = payload.index
        cfg.vector_database_id = idx.vector_database_id
        cfg.distance_metric = idx.distance_metric
        cfg.hybrid_enabled = idx.hybrid_enabled
        cfg.sparse_config = idx.sparse_config or {}
        cfg.parent_child_enabled = idx.parent_child_enabled
        cfg.collection_schema = idx.collection_schema or {}
        cfg.index_params = idx.index_params or {}
        cfg.retrieval_config = idx.retrieval_config or {}

        # 图谱：首次启用时写命名空间（全局唯一，此后保持稳定不回收）。
        # graph_extract_llm_config_id 列与 graph_extract 角色绑定共用：
        # 图谱启用时以图谱分组为权威；未启用时保留角色绑定写入的值。
        graph = payload.graph
        cfg.graph_enabled = graph.enabled
        cfg.graph_store_id = graph.graph_store_id
        if graph.enabled or "graph_extract" not in extras:
            cfg.graph_extract_llm_config_id = graph.graph_extract_llm_config_id
        cfg.graph_config = {
            "entity_schema": graph.entity_schema or {},
            "relation_schema": graph.relation_schema or {},
        }
        if graph.enabled and not cfg.graph_namespace:
            cfg.graph_namespace = f"kb_{kb_id}"

        cfg.config_revision = rev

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

    def _model_bindings_snapshot(self, payload: KBDirectConfigPayload) -> dict[str, Any]:
        return {
            b.role: {
                "config_id": b.config_id,
                "enabled": b.enabled,
                **({"dimension": int(b.dimension)} if b.role == "embedding" and b.dimension is not None else {}),
            }
            for b in payload.model_bindings
        }

    def _structural_diff(
        self, active_rev: KnowledgeIndexRevision, payload: KBDirectConfigPayload, snapshot: dict[str, Any]
    ) -> list[str]:
        """对比冻结的修订合同快照，给出结构性变更字段（供锁定提示）。"""
        changed: list[str] = []
        old_idx = active_rev.index_config_snapshot or {}
        new_idx = payload.index.model_dump()
        field_map = [
            ("vector_database_id", "index.vector_database_id"),
            ("distance_metric", "index.distance_metric"),
            ("hybrid_enabled", "index.hybrid_enabled"),
            ("parent_child_enabled", "index.parent_child_enabled"),
            # 进指纹但曾缺席本表：只改这两项会 409 却报不出变更字段
            ("collection_schema", "index.collection_schema"),
            ("index_params", "index.index_params"),
        ]
        for key, label in field_map:
            if old_idx.get(key) != new_idx.get(key):
                changed.append(label)
        old_embed = (active_rev.model_bindings_snapshot or {}).get("embedding", {})
        new_embed = {"config_id": snapshot["embedding"].get("config_id")}
        if old_embed.get("config_id") != new_embed["config_id"]:
            changed.append("model_bindings.embedding")
        # 维度同为结构字段（集合 dimension 由其决定）：嵌入不变仅维度变化也要迁移
        old_embed_dimension = (
            (active_rev.model_bindings_snapshot or {}).get("embedding", {}).get("dimension")
            or (old_idx.get("collection_schema") or {}).get("dimension")
            or snapshot["embedding"].get("dimension")
        )
        if old_embed_dimension != snapshot["embedding"].get("dimension"):
            changed.append("model_bindings.embedding.dimension")
        # 分块（strategy/params）不在比较范围：不属索引合同，修改放行
        return changed

    # ===================== 读取 =====================

    async def get_config(self, kb_id: int) -> dict[str, Any]:
        """单行 → KB 直配全量合同（设置侧栏回填；形状与原六表聚合一致）。"""
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None or kb.deleted_flag:
            raise KeyError(f"知识库不存在：{kb_id}")
        cfg = await KnowledgeBaseConfig.get_for_kb(self.session, kb_id)

        # 模型绑定：按 MODEL_ROLES 顺序从显式列重建（列非空 = enabled）。
        # graph_extract 列同时承载图谱分组的抽取 LLM——仅当角色出现在
        # model_binding_extras（即经由 model_bindings 数组绑定）时才还原为绑定。
        extras = cfg.model_binding_extras or {} if cfg else {}
        model_bindings = []
        for role in MODEL_ROLES:
            config_id = getattr(cfg, _ROLE_CONFIG_COLUMN[role], None) if cfg else None
            if config_id is None or role not in extras:
                continue
            extra = extras.get(role) or {}
            model_bindings.append(
                {
                    "role": role,
                    "config_id": config_id,
                    "dimension": extra.get("dimension"),
                    "enabled": True,
                    "required": bool(extra.get("required", False)),
                    "parameter_overrides": extra.get("parameter_overrides") or {},
                }
            )

        # 解析绑定：parser_routes JSONB 还原
        parser_bindings = [
            {
                "format_group": p.get("format_group"),
                "parsing_engine_id": p.get("parsing_engine_id"),
                "fallback_engine_id": p.get("fallback_engine_id"),
                "parameter_overrides": p.get("parameter_overrides") or {},
                "enabled": p.get("enabled", True),
            }
            for p in ((cfg.parser_routes if cfg else None) or [])
        ]

        # 媒体标量：media_config JSONB + 显式媒体模型列
        media_cfg = (cfg.media_config if cfg else None) or {}
        media_section = (
            {
                "image_enabled": media_cfg.get("image_enabled", False),
                "vision_model_id": cfg.vision_model_id,
                "image_description_language": media_cfg.get("image_description_language", "auto"),
                "image_parse_instruction": media_cfg.get("image_parse_instruction"),
                "image_extract_text": media_cfg.get("image_extract_text", True),
                "image_extract_table": media_cfg.get("image_extract_table", False),
                "audio_enabled": media_cfg.get("audio_enabled", False),
                "asr_model_id": cfg.asr_model_id,
            }
            if cfg
            else None
        )

        # 图谱 schema：graph_config JSONB 还原
        graph_cfg_json = (cfg.graph_config if cfg else None) or {}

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
            "model_bindings": model_bindings,
            "parser_bindings": parser_bindings,
            "processing": (
                {
                    "chunk_strategy_code": cfg.chunk_strategy_code,
                    "chunk_params": cfg.chunk_config or {},
                    "ocr_config": cfg.ocr_config or {},
                    "table_config": cfg.table_config or {},
                    "enrichment_config": cfg.enrichment_config or {},
                }
                if cfg
                else None
            ),
            "media": media_section,
            "index": (
                {
                    "vector_database_id": cfg.vector_database_id,
                    "distance_metric": cfg.distance_metric,
                    "hybrid_enabled": cfg.hybrid_enabled,
                    "sparse_config": cfg.sparse_config or {},
                    "parent_child_enabled": cfg.parent_child_enabled,
                    "collection_schema": cfg.collection_schema or {},
                    "index_params": cfg.index_params or {},
                    "retrieval_config": cfg.retrieval_config or {},
                }
                if cfg
                else None
            ),
            "graph": (
                {
                    "enabled": cfg.graph_enabled,
                    "graph_store_id": cfg.graph_store_id,
                    "graph_extract_llm_config_id": cfg.graph_extract_llm_config_id,
                    "namespace": cfg.graph_namespace,
                    "entity_schema": graph_cfg_json.get("entity_schema") or {},
                    "relation_schema": graph_cfg_json.get("relation_schema") or {},
                }
                if cfg
                else None
            ),
        }
