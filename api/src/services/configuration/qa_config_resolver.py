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

from src.models.llm_config import LLMConfig
from src.models.prompt_template import PromptTemplate
from src.models.rerank_config import RerankConfig
from src.models.qa_config_defaults import QAConfigDefaults
from src.schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    MemoryConfig,
    RetrievalConfig,
    RewriteSceneConfig,
    SummarySceneConfig,
)
from src.schemas.configuration.dto._migrate import migrate_fast_llm_to_scenes
from src.services.common.base_service import BaseService

# 模块级 TTL 缓存：(ResolvedQAConfig, expire_timestamp)
_resolved_cache: Optional[Tuple["ResolvedQAConfig", float]] = None
_CACHE_TTL = int(os.getenv("QA_CONFIG_CACHE_TTL", "30"))  # 默认 30 秒


def invalidate_qa_config_cache() -> None:
    """配置变更后主动失效缓存"""
    global _resolved_cache
    _resolved_cache = None


@dataclass
class PromptTemplateRuntime:
    id: Optional[int]
    template_name: str
    system_prompt: Optional[str]
    user_prompt_template: str


@dataclass
class LLMRuntimeConfig:
    """运行时 LLM 配置快照。"""

    id: Optional[int]
    provider: str
    model_name: str
    model_display_name: str
    base_url: Optional[str]
    api_key_env: Optional[str]
    max_input_tokens: Optional[int]
    max_output_tokens: Optional[int]
    context_window: Optional[int]
    supports_reasoning: bool
    supports_streaming: bool
    supports_vision: bool
    supports_function: bool
    default_parameters: Dict[str, Any]
    provider_extra: Dict[str, Any]
    extra_headers: Optional[Dict[str, str]]


@dataclass
class RerankRuntimeConfig:
    id: Optional[int]
    provider: str
    model_name: str
    model_display_name: str
    parameters: Any


@dataclass
class ResolvedQAConfig:
    answer_llm_config: AnswerLLMConfig
    evaluation_llm_config: AnswerLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    prompt_template: Optional[PromptTemplateRuntime]
    evaluation_prompt_template: Optional[PromptTemplateRuntime]
    answer_llm: LLMRuntimeConfig
    evaluation_llm: Optional[LLMRuntimeConfig]
    summary_llm: Optional[LLMRuntimeConfig]
    rewrite_llm: Optional[LLMRuntimeConfig]
    summary_scene: Optional[SummarySceneConfig]
    rewrite_scene: Optional[RewriteSceneConfig]
    rerank_model: Optional[RerankRuntimeConfig]

    # 兼容旧代码的属性别名
    @property
    def fast_llm(self) -> Optional[LLMRuntimeConfig]:
        return self.rewrite_llm

    @property
    def fast_llm_config(self):
        """返回一个兼容旧代码的对象，提供 llm_parameters 属性。"""
        scene = self.rewrite_scene or self.summary_scene
        if scene:
            return _LegacyFastLLMConfig(scene.llm_parameters)
        return _LegacyFastLLMConfig({})


class _LegacyFastLLMConfig:
    """旧代码通过 resolved.fast_llm_config.llm_parameters 访问时的兼容包装。"""

    __slots__ = ("llm_parameters",)

    def __init__(self, llm_parameters: Dict[str, Any]):
        self.llm_parameters = llm_parameters

    @property
    def prompt_template_config(self):
        return []


class QAConfigResolver(BaseService):
    """解析 JSONB 配置为运行时配置"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def _get_active_record(self) -> Optional[QAConfigDefaults]:
        stmt = select(QAConfigDefaults)
        stmt = self.filter_not_deleted(stmt, QAConfigDefaults)
        stmt = stmt.where(QAConfigDefaults.is_active == True).order_by(
            QAConfigDefaults.updated_at.desc()
        ).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def resolve_active(self) -> ResolvedQAConfig:
        global _resolved_cache
        now = time.monotonic()
        if _resolved_cache is not None:
            cached, expire_at = _resolved_cache
            if now < expire_at:
                return cached

        config = await self._get_active_record()
        if not config:
            raise ValueError("未找到激活的 QA 默认配置")

        answer_llm_config = AnswerLLMConfig.model_validate(config.answer_llm_config or {})
        evaluation_llm_config = AnswerLLMConfig.model_validate(
            config.evaluation_llm_config or answer_llm_config.model_dump()
        )

        # 旧格式迁移：fast_llm_config → summary_scene / rewrite_scene
        memory_dict = dict(config.memory_config or {})
        retrieval_dict = dict(config.retrieval_config or {})
        fast_llm_dict = dict(config.fast_llm_config or {}) if config.fast_llm_config else None
        memory_dict, retrieval_dict = migrate_fast_llm_to_scenes(
            memory_dict, retrieval_dict, fast_llm_dict
        )

        retrieval_config = RetrievalConfig.model_validate(retrieval_dict)
        memory_config = MemoryConfig.model_validate(memory_dict)

        def _snapshot_prompt_template(template: PromptTemplate) -> PromptTemplateRuntime:
            return PromptTemplateRuntime(
                id=template.id,
                template_name=template.template_name,
                system_prompt=template.system_prompt,
                user_prompt_template=template.user_prompt_template,
            )

        def _snapshot_llm_config(llm: LLMConfig) -> LLMRuntimeConfig:
            return LLMRuntimeConfig(
                id=llm.id,
                provider=llm.provider,
                model_name=llm.model_name,
                model_display_name=llm.model_display_name,
                base_url=llm.base_url,
                api_key_env=llm.api_key_env,
                max_input_tokens=llm.max_input_tokens,
                max_output_tokens=llm.max_output_tokens,
                context_window=llm.context_window,
                supports_reasoning=llm.supports_reasoning,
                supports_streaming=llm.supports_streaming,
                supports_vision=llm.supports_vision,
                supports_function=llm.supports_function,
                default_parameters=dict(llm.default_parameters or {}),
                provider_extra=dict(llm.provider_extra or {}),
                extra_headers=dict(llm.extra_headers) if llm.extra_headers else None,
            )

        def _snapshot_rerank_config(rerank: RerankConfig) -> RerankRuntimeConfig:
            return RerankRuntimeConfig(
                id=rerank.id,
                provider=rerank.provider,
                model_name=rerank.model_name,
                model_display_name=rerank.model_display_name,
                parameters=rerank.parameters,
            )

        async def _load_prompt_template(cfg: AnswerLLMConfig) -> Optional[PromptTemplateRuntime]:
            if cfg.prompt_template_mode != "system" or not cfg.prompt_template_id:
                return None
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == cfg.prompt_template_id,
                PromptTemplate.template_type == 1,
                PromptTemplate.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, PromptTemplate)
            template = (await self.session.execute(stmt)).scalar_one_or_none()
            return _snapshot_prompt_template(template) if template else None

        async def _load_llm_config(cfg: AnswerLLMConfig, label: str) -> Optional[LLMRuntimeConfig]:
            if not cfg.llm_config_id:
                return None
            stmt = select(LLMConfig).where(
                LLMConfig.id == cfg.llm_config_id,
                LLMConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, LLMConfig)
            llm = (await self.session.execute(stmt)).scalar_one_or_none()
            if not llm:
                raise ValueError(f"未找到或未启用{label}LLM 配置")
            return _snapshot_llm_config(llm)

        async def _load_scene_llm(llm_config_id: Optional[int], label: str) -> Optional[LLMRuntimeConfig]:
            if not llm_config_id:
                return None
            stmt = select(LLMConfig).where(
                LLMConfig.id == llm_config_id,
                LLMConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, LLMConfig)
            llm = (await self.session.execute(stmt)).scalar_one_or_none()
            if not llm:
                raise ValueError(f"未找到或未启用{label}LLM 配置")
            return _snapshot_llm_config(llm)

        # prompt template
        prompt_template = await _load_prompt_template(answer_llm_config)
        evaluation_prompt_template = await _load_prompt_template(evaluation_llm_config)

        # answer / evaluation llm
        answer_llm = await _load_llm_config(answer_llm_config, "应答 ")
        evaluation_llm = await _load_llm_config(evaluation_llm_config, "评估 ")

        # rerank
        rerank_model: Optional[RerankRuntimeConfig] = None
        if retrieval_config.enable_rerank and retrieval_config.rerank_model_id:
            stmt = select(RerankConfig).where(
                RerankConfig.id == retrieval_config.rerank_model_id,
                RerankConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, RerankConfig)
            rerank = (await self.session.execute(stmt)).scalar_one_or_none()
            if not rerank:
                raise ValueError("未找到或未启用 Rerank 配置")
            rerank_model = _snapshot_rerank_config(rerank)

        # scene llms
        summary_scene = memory_config.summary_scene
        rewrite_scene = retrieval_config.rewrite_scene

        summary_llm: Optional[LLMRuntimeConfig] = None
        if summary_scene and summary_scene.enabled:
            summary_llm = await _load_scene_llm(summary_scene.llm_config_id, "摘要 ")

        rewrite_llm: Optional[LLMRuntimeConfig] = None
        if rewrite_scene and rewrite_scene.enabled:
            rewrite_llm = await _load_scene_llm(rewrite_scene.llm_config_id, "查询重写 ")

        result = ResolvedQAConfig(
            answer_llm_config=answer_llm_config,
            evaluation_llm_config=evaluation_llm_config,
            retrieval_config=retrieval_config,
            memory_config=memory_config,
            prompt_template=prompt_template,
            evaluation_prompt_template=evaluation_prompt_template,
            answer_llm=answer_llm,
            evaluation_llm=evaluation_llm,
            summary_llm=summary_llm,
            rewrite_llm=rewrite_llm,
            summary_scene=summary_scene,
            rewrite_scene=rewrite_scene,
            rerank_model=rerank_model,
        )
        _resolved_cache = (result, time.monotonic() + _CACHE_TTL)
        return result
