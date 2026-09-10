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

from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults
from rag_workbench.rag.models.prompt_template import PromptTemplate
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    IntentLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from rag_workbench.schemas.configuration.dto._migrate import migrate_fast_llm_to_scenes
from rag_workbench.schemas.common.runtime_config import (
    LLMRuntimeConfig,
    RerankRuntimeConfig,
    PromptTemplateRuntime,
)
from rag_workbench.services.base_service import BaseService
from rag_workbench.rag.services.configuration.llm_config_service import LLMConfigService
from rag_workbench.rag.services.configuration.rerank_config_service import RerankConfigService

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
    summary_scene: Optional[SummarySceneConfig]
    rewrite_scene: Optional[RewriteSceneConfig]
    rerank_model: Optional[RerankRuntimeConfig]
    web_search_fallback: Optional["WebSearchFallbackRuntimeConfig"] = None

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

            # Mode A: Web Search 降级配置
            web_search_fallback_dto = getattr(retrieval_config, 'web_search_fallback', None)
            web_search_fallback_runtime = None
            if web_search_fallback_dto and getattr(web_search_fallback_dto, 'enabled', False):
                ws_config_id = getattr(web_search_fallback_dto, 'web_search_config_id', None)
                ws_runtime = None
                if ws_config_id:
                    from rag_workbench.rag.models.web_search_config import WebSearchConfig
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
                summary_scene=summary_scene,
                rewrite_scene=rewrite_scene,
                rerank_model=rerank_model,
                web_search_fallback=web_search_fallback_runtime,
            )
            _resolved_cache = (result, time.monotonic() + _CACHE_TTL)
            logger.info(
                "[配置解析器] 配置加载完成 config_id=%s "
                "answer_llm=%s/%s prompt_template=%s "
                "rerank=%s rewrite_scene=%s summary_scene=%s "
                "web_search_fallback=%s 缓存TTL=%ds",
                config.id,
                answer_llm.provider if answer_llm else None,
                answer_llm.model_name if answer_llm else None,
                prompt_template.id if prompt_template else None,
                rerank_model.model_name if rerank_model else None,
                bool(rewrite_scene and rewrite_scene.enabled if hasattr(rewrite_scene, "enabled") else rewrite_scene),
                bool(summary_scene and summary_scene.enabled if hasattr(summary_scene, "enabled") else summary_scene),
                bool(web_search_fallback_runtime and web_search_fallback_runtime.enabled),
                _CACHE_TTL,
            )
            return result
