"""
QA 默认配置解析层
将 JSONB 配置解析为运行时配置（LLM / Prompt / Retrieval / Memory）
"""
from __future__ import annotations

import asyncio
import logging
import time
import weakref as _weakref
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from foundation.domains.ai_config.schemas.runtime_config import (
    LLMRuntimeConfig,
    PromptTemplateRuntime,
    RerankRuntimeConfig,
)
from foundation.domains.ai_config.services.llm_config_service import LLMConfigService
from foundation.domains.ai_config.services.required_prompt_template_service import (
    require_prompt_template,
)
from foundation.domains.ai_config.services.rerank_config_service import (
    RerankConfigService,
)
from foundation.domains.qa.models.qa_config_defaults import QAConfigDefaults
from foundation.domains.qa.schemas.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    IntentLLMConfig,
    RetrievalConfig,
)
from foundation.infra.settings.retrieval import QA_CONFIG_CACHE_TTL as _CACHE_TTL
from foundation.services.base_service import BaseService

logger = logging.getLogger(__name__)

# 模块级 TTL 缓存：(ResolvedQAConfig, expire_timestamp)
_resolved_cache: tuple[ResolvedQAConfig, float] | None = None

# Cache Stampede 防护：按 event loop 懒创建 asyncio.Lock（与 cache.py Redis 客户端同模式）
# 问题：缓存 TTL 过期时，并发协程同时绕过缓存检查，全部发起 DB 查询（雷击效应）
# 解法：asyncio.Lock + double-check，确保同一 loop 内只有一个协程执行 DB 重载

_cache_locks: _weakref.WeakKeyDictionary = _weakref.WeakKeyDictionary()


def _get_cache_lock() -> asyncio.Lock:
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
class RewriteSceneConfig:
    enabled: bool
    llm_config_id: int | None
    llm_parameters: dict[str, Any]
    prompt_template_id: int | None = None


@dataclass
class WebSearchRuntimeConfig:
    provider: str
    api_key: str
    base_url: str | None
    parameters: dict[str, Any]


@dataclass
class WebSearchFallbackRuntimeConfig:
    enabled: bool
    web_search_config: WebSearchRuntimeConfig | None
    max_results: int


@dataclass
class ResolvedQAConfig:
    answer_llm_config: AnswerLLMConfig
    intent_llm_config: IntentLLMConfig
    retrieval_config: RetrievalConfig
    prompt_template: PromptTemplateRuntime | None
    answer_llm: LLMRuntimeConfig
    intent_llm: LLMRuntimeConfig | None
    rewrite_llm: LLMRuntimeConfig | None
    rewrite_scene: RewriteSceneConfig | None
    rerank_model: RerankRuntimeConfig | None
    intent_prompt_template: PromptTemplateRuntime | None = None
    rewrite_prompt_template: PromptTemplateRuntime | None = None
    direct_generation_prompt_template: PromptTemplateRuntime | None = None
    web_search_fallback: WebSearchFallbackRuntimeConfig | None = None

    @property
    def fast_llm(self) -> LLMRuntimeConfig | None:
        return self.intent_llm or self.rewrite_llm

    @property
    def fast_llm_config(self):
        scene = self.rewrite_scene
        if scene:
            return _LegacyFastLLMConfig(scene.llm_parameters)
        return _LegacyFastLLMConfig({})


class _LegacyFastLLMConfig:
    __slots__ = ("llm_parameters",)

    def __init__(self, llm_parameters: dict[str, Any]):
        self.llm_parameters = llm_parameters

    @property
    def prompt_template_config(self):
        return []


class QAConfigResolver(BaseService):
    """解析 JSONB 配置为运行时配置（从本地 DB 读取）"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _get_active_record(self) -> QAConfigDefaults | None:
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

            retrieval_dict = dict(config.retrieval_config or {})

            # 优先使用独立顶层字段（SQL 迁移后），fallback 到 retrieval_config 中的嵌入值
            rewrite_scene = getattr(config, "rewrite_scene", None)
            if rewrite_scene is not None and "Mock" not in type(rewrite_scene).__name__:
                retrieval_dict["rewrite_scene"] = rewrite_scene
            retrieval_config = RetrievalConfig.model_validate(retrieval_dict)

            llm_svc = LLMConfigService(self.session)
            rerank_svc = RerankConfigService(self.session)

            async def _load_llm(llm_config_id: int | None) -> LLMRuntimeConfig | None:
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
            rerank_model: RerankRuntimeConfig | None = None
            if retrieval_config.enable_rerank and retrieval_config.rerank_model_id:
                rerank_model = await rerank_svc.get_by_id(retrieval_config.rerank_model_id)

            # 查询重写是唯一的调用内辅助场景；会话摘要和长期记忆由调用方管理。
            rewrite_scene = getattr(retrieval_config, 'rewrite_scene', None)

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

            direct_generation_prompt_template = None
            adaptive_routing = getattr(retrieval_config, "adaptive_routing", None)
            if adaptive_routing and adaptive_routing.enabled:
                direct_generation_prompt_template = await require_prompt_template(
                    self.session,
                    template_id=adaptive_routing.direct_generation_prompt_template_id,
                    expected_type=16,
                    scene_name="直接生成",
                )

            # Mode A: Web Search 降级配置
            web_search_fallback_dto = getattr(retrieval_config, 'web_search_fallback', None)
            web_search_fallback_runtime = None
            if web_search_fallback_dto and getattr(web_search_fallback_dto, 'enabled', False):
                ws_config_id = getattr(web_search_fallback_dto, 'web_search_config_id', None)
                ws_runtime = None
                if ws_config_id:
                    from sqlalchemy import select as _select

                    from foundation.domains.ai_config.models.web_search_config import (
                        WebSearchConfig,
                    )
                    _ws_stmt = _select(WebSearchConfig).where(
                        WebSearchConfig.id == ws_config_id,
                        WebSearchConfig.deleted_flag.is_(False),
                        WebSearchConfig.is_enabled,
                    )
                    _ws_result = await self.session.execute(_ws_stmt)
                    _ws_orm = _ws_result.scalar_one_or_none()
                    if _ws_orm:
                        # 凭据库唯一合法密钥源：按厂商匹配 ai_credentials 解密；
                        # 环境变量与配置行密文都不是密钥来源
                        # （与 engine.provider.credentials 口径一致）。
                        from foundation.engine.provider.credentials import (
                            resolve_runtime_api_key,
                        )

                        api_key = resolve_runtime_api_key(
                            {"provider": _ws_orm.provider}
                        )
                        if not api_key:
                            logger.warning(
                                "[配置解析器] WebSearch 降级配置 id=%s（provider=%s）"
                                "在凭据库中无对应厂商凭据，密钥解析失败",
                                _ws_orm.id,
                                _ws_orm.provider,
                            )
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
                prompt_template=prompt_template,
                intent_prompt_template=intent_prompt_template,
                rewrite_prompt_template=rewrite_prompt_template,
                direct_generation_prompt_template=direct_generation_prompt_template,
                answer_llm=answer_llm,
                intent_llm=intent_llm,
                rewrite_llm=rewrite_llm,
                rewrite_scene=rewrite_scene,
                rerank_model=rerank_model,
                web_search_fallback=web_search_fallback_runtime,
            )
            _resolved_cache = (result, time.monotonic() + _CACHE_TTL)
            logger.info(
                "[配置解析器] 配置加载完成 config_id=%s "
                "answer_llm=%s/%s prompt_template=%s "
                "rerank=%s rewrite_scene=%s "
                "web_search_fallback=%s 缓存TTL=%ds",
                config.id,
                answer_llm.provider if answer_llm else None,
                answer_llm.model_name if answer_llm else None,
                prompt_template.id if prompt_template else None,
                rerank_model.model_name if rerank_model else None,
                bool(rewrite_scene and rewrite_scene.enabled if hasattr(rewrite_scene, "enabled") else rewrite_scene),
                bool(web_search_fallback_runtime and web_search_fallback_runtime.enabled),
                _CACHE_TTL,
            )
            return result

    async def resolve_for_agent(
        self,
        intent_config: dict[str, Any] | None,
        planner_config: dict[str, Any] | None,
        answer_config: dict[str, Any] | None = None,
    ) -> ResolvedQAConfig:
        """在全局兼容配置上叠加所选问答预设的意图、规划与应答节。

        返回新的 dataclass，不修改 ``resolve_active`` 的模块级 TTL 缓存对象。
        应答节只覆盖提示词模板（type=1）——预设只管话术；应答模型固定取
        全局编排行，请求级 model_key 由引擎在 prepare 阶段再覆盖 LLM 运行时。
        全局编排行缺失/损坏时问答不可用（ValueError → 上游 503）。
        旧调用未传预设配置时仍使用全局值。
        """
        answer_prompt_id = (answer_config or {}).get("prompt_template_id")

        resolved = await self.resolve_active()

        if not intent_config and not planner_config and not answer_prompt_id:
            return resolved

        llm_svc = LLMConfigService(self.session)
        intent_dto = (
            IntentLLMConfig.model_validate(intent_config)
            if intent_config
            else resolved.intent_llm_config
        )
        retrieval_dto = resolved.retrieval_config
        if planner_config:
            retrieval_dto = RetrievalConfig.model_validate(
                {**resolved.retrieval_config.model_dump(), "rewrite_scene": planner_config}
            )
        planner_dto = retrieval_dto.rewrite_scene

        intent_llm = await llm_svc.get_by_id(intent_dto.llm_config_id)
        intent_prompt = await require_prompt_template(
            self.session,
            template_id=intent_dto.prompt_template_id,
            expected_type=12,
            scene_name="问答预设·意图识别",
        )

        rewrite_llm = resolved.rewrite_llm
        rewrite_prompt = resolved.rewrite_prompt_template
        if planner_dto is not None:
            rewrite_llm = await llm_svc.get_by_id(planner_dto.llm_config_id)
            rewrite_prompt = await require_prompt_template(
                self.session,
                template_id=planner_dto.prompt_template_id,
                expected_type=2,
                scene_name="问答预设·检索规划",
            )

        # 应答节覆盖（预设只管话术：仅提示词模板 > 全局；应答模型保持全局，
        # 请求级 model_key 由引擎在 prepare 阶段再覆盖 LLM 运行时）
        answer_prompt = resolved.prompt_template
        if answer_prompt_id:
            answer_prompt = await require_prompt_template(
                self.session,
                template_id=int(answer_prompt_id),
                expected_type=1,
                scene_name="问答预设·应答",
            )

        return replace(
            resolved,
            intent_llm_config=intent_dto,
            retrieval_config=retrieval_dto,
            intent_llm=intent_llm,
            rewrite_llm=rewrite_llm,
            rewrite_scene=planner_dto,
            intent_prompt_template=intent_prompt,
            rewrite_prompt_template=rewrite_prompt,
            prompt_template=answer_prompt,
        )
