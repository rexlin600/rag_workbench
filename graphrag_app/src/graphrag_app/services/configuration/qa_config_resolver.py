"""
QA 默认配置解析层
将 JSONB 配置解析为运行时配置（LLM / Prompt / Retrieval / Memory）
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from graphrag_app.models.qa_config_defaults import QAConfigDefaults
from graphrag_app.models.prompt_template import PromptTemplate
from graphrag_app.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    IntentLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from graphrag_app.schemas.configuration.dto._migrate import migrate_fast_llm_to_scenes
from graphrag_app.schemas.common.runtime_config import (
    LLMRuntimeConfig,
    RerankRuntimeConfig,
    PromptTemplateRuntime,
)
from graphrag_app.services.base_service import BaseService
from graphrag_app.services.configuration.llm_config_service import LLMConfigService
from graphrag_app.services.configuration.rerank_config_service import RerankConfigService

import logging
logger = logging.getLogger(__name__)

# 模块级 TTL 缓存：(ResolvedQAConfig, expire_timestamp)
_resolved_cache: Optional[Tuple["ResolvedQAConfig", float]] = None
_CACHE_TTL = int(os.getenv("QA_CONFIG_CACHE_TTL", "30"))

# Cache Stampede 防护：按 event loop 懒创建 asyncio.Lock（与 cache.py Redis 客户端同模式）
# 问题：缓存 TTL 过期时，并发协程同时绕过缓存检查，全部发起 DB 查询（雷击效应）
# 解法：asyncio.Lock + double-check，确保同一 loop 内只有一个协程执行 DB 重载
import weakref as _weakref
_cache_locks: _weakref.WeakKeyDictionary = _weakref.WeakKeyDictionary()


def _get_cache_lock() -> "asyncio.Lock":
    """获取当前 event loop 绑定的 Cache Lock（懒创建，评测线程独立 loop 获得独立锁）。"""
    import asyncio as _asyncio
    loop = _asyncio.get_running_loop()
    if loop not in _cache_locks:
        _cache_locks[loop] = _asyncio.Lock()
    return _cache_locks[loop]


def invalidate_qa_config_cache() -> None:
    global _resolved_cache
    _resolved_cache = None
    logger.debug("[配置解析器] 缓存已手动失效")


@dataclass
class SummarySceneConfig:
    enabled: bool
    llm_config_id: Optional[int]
    llm_parameters: Dict[str, Any]


@dataclass
class RewriteSceneConfig:
    enabled: bool
    llm_config_id: Optional[int]
    llm_parameters: Dict[str, Any]
    prompt_template_id: Optional[int] = None


@dataclass
class GradingSceneConfig:
    enabled: bool
    llm_config_id: Optional[int]
    llm_parameters: Dict[str, Any]
    prompt_template_id: Optional[int] = None


@dataclass
class CRAGRuntimeConfig:
    enabled: bool
    max_correction_rounds: int = 2


@dataclass
class CompressionRuntimeConfig:
    enabled: bool
    mode: str = "embedding"
    similarity_threshold: float = 0.3
    min_segments: int = 1
    llm_config_id: Optional[int] = None
    llm_parameters: Optional[dict] = None
    prompt_template_id: Optional[int] = None
    max_extracted_tokens: int = 300


@dataclass
class WebSearchRuntimeConfig:
    provider: str
    api_key: str
    base_url: Optional[str]
    parameters: Dict[str, Any]


@dataclass
class WebSearchFallbackRuntimeConfig:
    enabled: bool
    web_search_config: Optional["WebSearchRuntimeConfig"]
    max_results: int


@dataclass
class ConflictCheckRuntimeConfig:
    enabled: bool
    top_k_to_check: int
    llm_config_id: Optional[int]
    llm_parameters: Dict[str, Any]


@dataclass
class ContextReorderRuntimeConfig:
    """长上下文重排（Lost-in-the-Middle）运行时配置。"""
    enabled: bool
    min_chunks: int = 3


@dataclass
class SelfCheckRuntimeConfig:
    """Self-RAG 生成自检运行时配置。"""
    enabled: bool
    llm_config_id: Optional[int]
    llm_parameters: Dict[str, Any]
    prompt_template_id: Optional[int] = None
    max_retries: int = 1


@dataclass
class ResolvedQAConfig:
    answer_llm_config: AnswerLLMConfig
    intent_llm_config: IntentLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    prompt_template: Optional[PromptTemplateRuntime]
    answer_llm: LLMRuntimeConfig
    intent_llm: Optional[LLMRuntimeConfig]
    summary_llm: Optional[LLMRuntimeConfig]
    rewrite_llm: Optional[LLMRuntimeConfig]
    expansion_llm: Optional[LLMRuntimeConfig]
    grading_llm: Optional[LLMRuntimeConfig]
    compression_llm: Optional[LLMRuntimeConfig]
    summary_scene: Optional[SummarySceneConfig]
    rewrite_scene: Optional[RewriteSceneConfig]
    grading_scene: Optional[GradingSceneConfig]
    compression_scene: Optional[CompressionRuntimeConfig]
    crag_config: Optional[CRAGRuntimeConfig]
    rerank_model: Optional[RerankRuntimeConfig]
    web_search_fallback: Optional["WebSearchFallbackRuntimeConfig"] = None
    conflict_check_cfg: Optional["ConflictCheckRuntimeConfig"] = None
    conflict_llm: Optional[LLMRuntimeConfig] = None
    context_reorder: Optional["ContextReorderRuntimeConfig"] = None
    self_check_cfg: Optional["SelfCheckRuntimeConfig"] = None
    self_check_llm: Optional[LLMRuntimeConfig] = None

    @property
    def fast_llm(self) -> Optional[LLMRuntimeConfig]:
        return self.intent_llm or self.rewrite_llm

    @property
    def fast_llm_config(self):
        scene = self.rewrite_scene or self.summary_scene
        if scene:
            return _LegacyFastLLMConfig(scene.llm_parameters)
        return _LegacyFastLLMConfig({})


class _LegacyFastLLMConfig:
    __slots__ = ("llm_parameters",)

    def __init__(self, llm_parameters: Dict[str, Any]):
        self.llm_parameters = llm_parameters

    @property
    def prompt_template_config(self):
        return []


class QAConfigResolver(BaseService):
    """解析 JSONB 配置为运行时配置（从本地 DB 读取）"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _get_active_record(self) -> Optional[QAConfigDefaults]:
        stmt = select(QAConfigDefaults)
        stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
        stmt = stmt.where(QAConfigDefaults.is_active).order_by(
            QAConfigDefaults.updated_at.desc()
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def resolve_active(self) -> ResolvedQAConfig:
        global _resolved_cache
        now = time.monotonic()

        # 快速路径：无锁缓存命中（绝大多数调用走此路径，零竞争）
        if _resolved_cache is not None:
            cached, expire_at = _resolved_cache
            if now < expire_at:
                logger.debug("[配置解析器] 缓存命中 剩余TTL=%.1fs", expire_at - now)
                return cached

        # 慢路径：缓存缺失或过期，加锁后执行 double-check + DB 加载
        # 整个加载过程放在锁内：排队的协程等到第一个加载完成后直接走 double-check 命中
        async with _get_cache_lock():
            now = time.monotonic()
            if _resolved_cache is not None:
                cached, expire_at = _resolved_cache
                if now < expire_at:
                    logger.debug("[配置解析器] 锁内缓存命中（double-check）剩余TTL=%.1fs", expire_at - now)
                    return cached
            logger.debug("[配置解析器] %s，从数据库加载配置",
                         "缓存已过期" if _resolved_cache is not None else "无缓存")

            config = await self._get_active_record()
            if not config:
                logger.error("[配置解析器] 未找到激活的 QA 默认配置")
                raise ValueError("未找到激活的 QA 默认配置")

            answer_llm_config = AnswerLLMConfig.model_validate(config.answer_llm_config or {})

            fast_llm_dict = dict(config.fast_llm_config or {}) if config.fast_llm_config else {}
            intent_llm_config = IntentLLMConfig.model_validate(fast_llm_dict.get("intent") or {})

            memory_dict = dict(config.memory_config or {})
            retrieval_dict = dict(config.retrieval_config or {})
            memory_dict, retrieval_dict = migrate_fast_llm_to_scenes(
                memory_dict, retrieval_dict, fast_llm_dict or None
            )

            # 优先使用独立顶层字段（SQL 迁移后），fallback 到 retrieval_config 中的嵌入值
            rewrite_scene = getattr(config, "rewrite_scene", None)
            if rewrite_scene is not None and "Mock" not in type(rewrite_scene).__name__:
                retrieval_dict["rewrite_scene"] = rewrite_scene
            expansion_scene = getattr(config, "expansion_scene", None)
            if expansion_scene is not None and "Mock" not in type(expansion_scene).__name__:
                retrieval_dict["expansion_scene"] = expansion_scene

            retrieval_config = RetrievalConfig.model_validate(retrieval_dict)
            memory_config = MemoryConfig.model_validate(memory_dict)

            llm_svc = LLMConfigService(self.session)
            rerank_svc = RerankConfigService(self.session)

            async def _load_prompt_template(cfg: AnswerLLMConfig) -> Optional[PromptTemplateRuntime]:
                if cfg.prompt_template_mode != "system" or not cfg.prompt_template_id:
                    return None
                stmt = select(PromptTemplate).where(
                    PromptTemplate.id == cfg.prompt_template_id,
                    PromptTemplate.is_enabled,
                    PromptTemplate.deleted_flag.is_(False),
                )
                result = await self.session.execute(stmt)
                orm = result.scalar_one_or_none()
                if not orm or orm.template_type != 1:
                    return None
                return PromptTemplateRuntime(
                    id=orm.id,
                    template_code=orm.template_code,
                    template_name=orm.template_name,
                    template_type=orm.template_type,
                    language=orm.language,
                    version=orm.version,
                    system_prompt=orm.system_prompt,
                    user_prompt_template=orm.user_prompt_template,
                    variables=dict(orm.variables or {}),
                    example_input=None,
                    example_output=None,
                    description=orm.description,
                    is_enabled=orm.is_enabled,
                    deleted_flag=orm.deleted_flag,
                )

            async def _load_llm(llm_config_id: Optional[int]) -> Optional[LLMRuntimeConfig]:
                if not llm_config_id:
                    return None
                return await llm_svc.get_by_id(llm_config_id)

            # 如果没有配置单应答 LLM，但配置了多应答 Presets，则默认采用 is_default 的 preset 或者第一个 preset 兜底
            if not answer_llm_config.llm_config_id and answer_llm_config.presets:
                default_preset = next((p for p in answer_llm_config.presets if p.is_default), answer_llm_config.presets[0])
                answer_llm_config.llm_config_id = default_preset.llm_config_id
                if not answer_llm_config.llm_parameters and default_preset.llm_parameters:
                    answer_llm_config.llm_parameters = dict(default_preset.llm_parameters)
                if not answer_llm_config.prompt_template_id and default_preset.prompt_template_id:
                    answer_llm_config.prompt_template_id = default_preset.prompt_template_id

            prompt_template = await _load_prompt_template(answer_llm_config)
            answer_llm = await _load_llm(answer_llm_config.llm_config_id)
            intent_llm = await _load_llm(intent_llm_config.llm_config_id)

            # rerank
            rerank_model: Optional[RerankRuntimeConfig] = None
            if retrieval_config.enable_rerank and retrieval_config.rerank_model_id:
                rerank_model = await rerank_svc.get_by_id(retrieval_config.rerank_model_id)

            # scene llms
            summary_scene = getattr(memory_config, 'summary_scene', None)
            rewrite_scene = getattr(retrieval_config, 'rewrite_scene', None)

            summary_llm = None
            if summary_scene and getattr(summary_scene, 'enabled', False):
                summary_llm = await _load_llm(getattr(summary_scene, 'llm_config_id', None))

            rewrite_llm = None
            if rewrite_scene and getattr(rewrite_scene, 'enabled', False):
                rewrite_llm = await _load_llm(getattr(rewrite_scene, 'llm_config_id', None))

            expansion_scene = getattr(retrieval_config, 'expansion_scene', None)
            expansion_llm = None
            if expansion_scene and getattr(expansion_scene, 'llm_config_id', None):
                expansion_llm = await _load_llm(expansion_scene.llm_config_id)

            grading_scene_dto = getattr(retrieval_config, 'grading_scene', None)
            grading_llm = None
            grading_scene = None
            if grading_scene_dto and getattr(grading_scene_dto, 'enabled', False):
                grading_llm = await _load_llm(getattr(grading_scene_dto, 'llm_config_id', None))
                grading_scene = GradingSceneConfig(
                    enabled=grading_scene_dto.enabled,
                    llm_config_id=grading_scene_dto.llm_config_id,
                    llm_parameters=dict(grading_scene_dto.llm_parameters or {}),
                    prompt_template_id=getattr(grading_scene_dto, 'prompt_template_id', None),
                )

            # CRAG 纠错循环配置
            crag_config_dto = getattr(retrieval_config, 'crag_config', None)
            crag_runtime_config = None
            if crag_config_dto:
                crag_runtime_config = CRAGRuntimeConfig(
                    enabled=bool(getattr(crag_config_dto, 'enabled', False)),
                    max_correction_rounds=int(getattr(crag_config_dto, 'max_correction_rounds', 2)),
                )

            # 上下文压缩配置
            compression_scene_dto = getattr(retrieval_config, 'compression_scene', None)
            compression_llm = None
            compression_scene = None
            if compression_scene_dto and getattr(compression_scene_dto, 'enabled', False):
                compression_scene = CompressionRuntimeConfig(
                    enabled=compression_scene_dto.enabled,
                    mode=getattr(compression_scene_dto, 'mode', 'embedding'),
                    similarity_threshold=getattr(compression_scene_dto, 'similarity_threshold', 0.3),
                    min_segments=getattr(compression_scene_dto, 'min_segments', 1),
                    llm_config_id=getattr(compression_scene_dto, 'llm_config_id', None),
                    llm_parameters=dict(getattr(compression_scene_dto, 'llm_parameters', {}) or {}),
                    prompt_template_id=getattr(compression_scene_dto, 'prompt_template_id', None),
                    max_extracted_tokens=getattr(compression_scene_dto, 'max_extracted_tokens', 300),
                )
                if compression_scene.mode == 'llm' and compression_scene.llm_config_id:
                    compression_llm = await _load_llm(compression_scene.llm_config_id)

            # Mode A: Web Search 降级配置
            web_search_fallback_dto = getattr(retrieval_config, 'web_search_fallback', None)
            web_search_fallback_runtime = None
            if web_search_fallback_dto and getattr(web_search_fallback_dto, 'enabled', False):
                ws_config_id = getattr(web_search_fallback_dto, 'web_search_config_id', None)
                ws_runtime = None
                if ws_config_id:
                    from graphrag_app.models.web_search_config import WebSearchConfig
                    from sqlalchemy import select as _select
                    _ws_stmt = _select(WebSearchConfig).where(
                        WebSearchConfig.id == ws_config_id,
                        WebSearchConfig.deleted_flag.is_(False),
                        WebSearchConfig.is_enabled,
                    )
                    _ws_result = await self.session.execute(_ws_stmt)
                    _ws_orm = _ws_result.scalar_one_or_none()
                    if _ws_orm:
                        api_key_env = (_ws_orm.api_key_env or "").strip()
                        api_key = os.environ.get(api_key_env, "") if api_key_env else ""
                        ws_runtime = WebSearchRuntimeConfig(
                            provider=_ws_orm.provider,
                            api_key=api_key,
                            base_url=_ws_orm.base_url,
                            parameters=dict(_ws_orm.parameters or {}),
                        )
                web_search_fallback_runtime = WebSearchFallbackRuntimeConfig(
                    enabled=web_search_fallback_dto.enabled,
                    web_search_config=ws_runtime,
                    max_results=getattr(web_search_fallback_dto, 'max_results', 5),
                )

            # Mode C: 冲突检测配置
            conflict_check_dto = getattr(retrieval_config, 'conflict_check', None)
            conflict_check_runtime = None
            conflict_llm = None
            if conflict_check_dto and getattr(conflict_check_dto, 'enabled', False):
                conflict_check_runtime = ConflictCheckRuntimeConfig(
                    enabled=conflict_check_dto.enabled,
                    top_k_to_check=getattr(conflict_check_dto, 'top_k_to_check', 5),
                    llm_config_id=getattr(conflict_check_dto, 'llm_config_id', None),
                    llm_parameters=dict(getattr(conflict_check_dto, 'llm_parameters', {}) or {}),
                )
                conflict_llm_id = getattr(conflict_check_dto, 'llm_config_id', None)
                if conflict_llm_id:
                    conflict_llm = await _load_llm(conflict_llm_id)

            # 3.3 长上下文重排配置（默认开启，零配置成本）
            reorder_dto = getattr(retrieval_config, 'context_reorder', None)
            if reorder_dto is not None:
                context_reorder_runtime = ContextReorderRuntimeConfig(
                    enabled=bool(getattr(reorder_dto, 'enabled', True)),
                    min_chunks=int(getattr(reorder_dto, 'min_chunks', 3)),
                )
            else:
                # 配置中未显式声明时默认开启（仅在 chunk 数 > min_chunks 时实际生效）
                context_reorder_runtime = ContextReorderRuntimeConfig(enabled=True, min_chunks=3)

            # 3.1 Self-RAG 生成自检配置
            self_check_dto = getattr(retrieval_config, 'self_check', None)
            self_check_runtime = None
            self_check_llm = None
            if self_check_dto and getattr(self_check_dto, 'enabled', False):
                self_check_runtime = SelfCheckRuntimeConfig(
                    enabled=True,
                    llm_config_id=getattr(self_check_dto, 'llm_config_id', None),
                    llm_parameters=dict(getattr(self_check_dto, 'llm_parameters', {}) or {}),
                    prompt_template_id=getattr(self_check_dto, 'prompt_template_id', None),
                    max_retries=int(getattr(self_check_dto, 'max_retries', 1)),
                )
                sc_llm_id = getattr(self_check_dto, 'llm_config_id', None)
                if sc_llm_id:
                    self_check_llm = await _load_llm(sc_llm_id)

            result = ResolvedQAConfig(
                answer_llm_config=answer_llm_config,
                intent_llm_config=intent_llm_config,
                retrieval_config=retrieval_config,
                memory_config=memory_config,
                prompt_template=prompt_template,
                answer_llm=answer_llm,
                intent_llm=intent_llm,
                summary_llm=summary_llm,
                rewrite_llm=rewrite_llm,
                expansion_llm=expansion_llm,
                grading_llm=grading_llm,
                compression_llm=compression_llm,
                summary_scene=summary_scene,
                rewrite_scene=rewrite_scene,
                grading_scene=grading_scene,
                compression_scene=compression_scene,
                crag_config=crag_runtime_config,
                rerank_model=rerank_model,
                web_search_fallback=web_search_fallback_runtime,
                conflict_check_cfg=conflict_check_runtime,
                conflict_llm=conflict_llm,
                context_reorder=context_reorder_runtime,
                self_check_cfg=self_check_runtime,
                self_check_llm=self_check_llm,
            )
            _resolved_cache = (result, time.monotonic() + _CACHE_TTL)
            logger.info(
                "[配置解析器] 配置加载完成 config_id=%s "
                "answer_llm=%s/%s prompt_template=%s "
                "rerank=%s rewrite_scene=%s summary_scene=%s expansion_llm=%s "
                "grading_scene=%s crag=%s compression_scene=%s "
                "web_search_fallback=%s conflict_check=%s reorder=%s self_check=%s 缓存TTL=%ds",
                config.id,
                answer_llm.provider if answer_llm else None,
                answer_llm.model_name if answer_llm else None,
                prompt_template.id if prompt_template else None,
                rerank_model.model_name if rerank_model else None,
                bool(rewrite_scene and rewrite_scene.enabled if hasattr(rewrite_scene, "enabled") else rewrite_scene),
                bool(summary_scene and summary_scene.enabled if hasattr(summary_scene, "enabled") else summary_scene),
                expansion_llm.model_name if expansion_llm else None,
                bool(grading_scene and grading_scene.enabled if hasattr(grading_scene, "enabled") else grading_scene),
                bool(crag_runtime_config and crag_runtime_config.enabled),
                f"{compression_scene.mode}" if compression_scene and compression_scene.enabled else False,
                bool(web_search_fallback_runtime and web_search_fallback_runtime.enabled),
                bool(conflict_check_runtime and conflict_check_runtime.enabled),
                bool(context_reorder_runtime and context_reorder_runtime.enabled),
                bool(self_check_runtime and self_check_runtime.enabled),
                _CACHE_TTL,
            )
            return result
