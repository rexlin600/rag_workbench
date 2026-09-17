"""
QA 默认配置解析层
将 JSONB 配置解析为运行时配置（LLM / Prompt / Retrieval / Memory）
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
import weakref as _weakref
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_workbench.rag.models.qa_config_defaults import QAConfigDefaults
from rag_workbench.rag.services.configuration.llm_config_service import LLMConfigService
from rag_workbench.rag.services.configuration.required_prompt_template_service import (
    require_prompt_template,
)
from rag_workbench.rag.services.configuration.rerank_config_service import RerankConfigService
from rag_workbench.schemas.common.runtime_config import (
    LLMRuntimeConfig,
    PromptTemplateRuntime,
    RerankRuntimeConfig,
)
from rag_workbench.schemas.configuration.dto._migrate import migrate_fast_llm_to_scenes
from rag_workbench.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    IntentLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from rag_workbench.services.base_service import BaseService

logger = logging.getLogger(__name__)

# 模块级 TTL 缓存：(ResolvedQAConfig, expire_timestamp)
_resolved_cache: Optional[Tuple["ResolvedQAConfig", float]] = None
_CACHE_TTL = int(os.getenv("QA_CONFIG_CACHE_TTL", "30"))

# Cache Stampede 防护：按 event loop 懒创建 asyncio.Lock（与 cache.py Redis 客户端同模式）
# 问题：缓存 TTL 过期时，并发协程同时绕过缓存检查，全部发起 DB 查询（雷击效应）
# 解法：asyncio.Lock + double-check，确保同一 loop 内只有一个协程执行 DB 重载

_cache_locks: _weakref.WeakKeyDictionary = _weakref.WeakKeyDictionary()


def _get_cache_lock() -> "asyncio.Lock":
    """获取当前 event loop 绑定的 Cache Lock（懒创建，评测线程独立 loop 获得独立锁）。"""
    loop = asyncio.get_running_loop()
    if loop not in _cache_locks:
        _cache_locks[loop] = asyncio.Lock()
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
    intent_prompt_template: Optional[PromptTemplateRuntime] = None
    rewrite_prompt_template: Optional[PromptTemplateRuntime] = None
    summary_prompt_template: Optional[PromptTemplateRuntime] = None
    direct_generation_prompt_template: Optional[PromptTemplateRuntime] = None
    profile_llm: Optional[LLMRuntimeConfig] = None
    profile_prompt_template: Optional[PromptTemplateRuntime] = None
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

            async def _load_llm(llm_config_id: Optional[int]) -> Optional[LLMRuntimeConfig]:
                if not llm_config_id:
                    return None
                return await llm_svc.get_by_id(llm_config_id)

            prompt_template = await require_prompt_template(
                self.session,
                template_id=answer_llm_config.prompt_template_id,
                expected_type=1,
                scene_name="应答 LLM",
            )
            answer_llm = await _load_llm(answer_llm_config.llm_config_id)
            intent_llm = await _load_llm(intent_llm_config.llm_config_id)
            if answer_llm is None:
                raise ValueError("应答 LLM 配置不存在或未启用")
            if intent_llm is None:
                raise ValueError("意图识别 LLM 配置不存在或未启用")
            intent_prompt_template = await require_prompt_template(
                self.session,
                template_id=intent_llm_config.prompt_template_id,
                expected_type=12,
                scene_name="意图识别",
            )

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
            if rewrite_llm is None:
                raise ValueError("规划检索 LLM 配置不存在、未启用或场景未开启")
            rewrite_prompt_template = await require_prompt_template(
                self.session,
                template_id=getattr(rewrite_scene, "prompt_template_id", None),
                expected_type=2,
                scene_name="规划检索",
            )

            summary_prompt_template = None
            if summary_scene and getattr(summary_scene, "enabled", False):
                if summary_llm is None:
                    raise ValueError("摘要场景 LLM 配置不存在或未启用")
                summary_prompt_template = await require_prompt_template(
                    self.session,
                    template_id=getattr(summary_scene, "prompt_template_id", None),
                    expected_type=5,
                    scene_name="摘要场景",
                )

            direct_generation_prompt_template = None
            adaptive_routing = getattr(retrieval_config, "adaptive_routing", None)
            if adaptive_routing and adaptive_routing.enabled:
                direct_generation_prompt_template = await require_prompt_template(
                    self.session,
                    template_id=adaptive_routing.direct_generation_prompt_template_id,
                    expected_type=16,
                    scene_name="直接生成",
                )

            profile_llm = None
            profile_prompt_template = None
            long_term = getattr(memory_config, "long_term", None)
            if long_term and long_term.enabled:
                await require_prompt_template(
                    self.session,
                    template_id=long_term.extraction_prompt_template_id,
                    expected_type=18,
                    scene_name="长期记忆抽取",
                )
            if long_term and long_term.enabled and long_term.profile_enabled:
                profile_scene = getattr(long_term, "profile_scene", None)
                if not profile_scene or not profile_scene.enabled:
                    raise ValueError("用户画像提炼已启用，但场景配置缺失或未启用")
                profile_llm = await _load_llm(profile_scene.llm_config_id)
                if profile_llm is None:
                    raise ValueError("用户画像提炼 LLM 配置不存在或未启用")
                profile_prompt_template = await require_prompt_template(
                    self.session,
                    template_id=profile_scene.prompt_template_id,
                    expected_type=17,
                    scene_name="用户画像提炼",
                )

            # Mode A: Web Search 降级配置
            web_search_fallback_dto = getattr(retrieval_config, 'web_search_fallback', None)
            web_search_fallback_runtime = None
            if web_search_fallback_dto and getattr(web_search_fallback_dto, 'enabled', False):
                ws_config_id = getattr(web_search_fallback_dto, 'web_search_config_id', None)
                ws_runtime = None
                if ws_config_id:
                    from sqlalchemy import select as _select

                    from rag_workbench.models.web_search_config import WebSearchConfig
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
                intent_prompt_template=intent_prompt_template,
                rewrite_prompt_template=rewrite_prompt_template,
                summary_prompt_template=summary_prompt_template,
                direct_generation_prompt_template=direct_generation_prompt_template,
                profile_llm=profile_llm,
                profile_prompt_template=profile_prompt_template,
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
