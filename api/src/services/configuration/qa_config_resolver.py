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
from src.schemas.configuration.dto.qa_config_sections_dto import AnswerLLMConfig, FastLLMConfig, MemoryConfig, RetrievalConfig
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
    """运行时 LLM 配置快照。

    与 ``LLMConfig`` ORM 模型字段保持一致，便于通过 duck-typing 传给 ``LLMRunnable``。
    DB session 关闭后此快照仍然可用。
    """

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
    fast_llm_config: FastLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    prompt_template: Optional[PromptTemplateRuntime]
    evaluation_prompt_template: Optional[PromptTemplateRuntime]
    answer_llm: LLMRuntimeConfig
    evaluation_llm: LLMRuntimeConfig
    fast_llm: Optional[LLMRuntimeConfig]
    rerank_model: Optional[RerankRuntimeConfig]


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
        fast_llm_dict = dict(config.fast_llm_config or {})
        fast_llm_dict.pop("summary_max_tokens", None)
        fast_llm_dict.pop("summary_update", None)
        fast_llm_config = FastLLMConfig.model_validate(fast_llm_dict)
        retrieval_config = RetrievalConfig.model_validate(config.retrieval_config or {})
        memory_dict = dict(config.memory_config or {})
        memory_dict.pop("summary_enabled", None)
        memory_dict.pop("summary_max_tokens", None)
        memory_dict.pop("summary_update", None)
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

        async def _load_llm_config(cfg: AnswerLLMConfig, label: str) -> LLMRuntimeConfig:
            stmt = select(LLMConfig).where(
                LLMConfig.id == cfg.llm_config_id,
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

        # answer llm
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

        # fast llm (summary/rewrite)
        fast_llm: Optional[LLMRuntimeConfig] = None
        if fast_llm_config.llm_config_id:
            stmt = select(LLMConfig).where(
                LLMConfig.id == fast_llm_config.llm_config_id,
                LLMConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, LLMConfig)
            fast_llm_row = (await self.session.execute(stmt)).scalar_one_or_none()
            if not fast_llm_row:
                raise ValueError("未找到或未启用快速 LLM 配置")
            fast_llm = _snapshot_llm_config(fast_llm_row)

        result = ResolvedQAConfig(
            answer_llm_config=answer_llm_config,
            evaluation_llm_config=evaluation_llm_config,
            fast_llm_config=fast_llm_config,
            retrieval_config=retrieval_config,
            memory_config=memory_config,
            prompt_template=prompt_template,
            evaluation_prompt_template=evaluation_prompt_template,
            answer_llm=answer_llm,
            evaluation_llm=evaluation_llm,
            fast_llm=fast_llm,
            rerank_model=rerank_model,
        )
        _resolved_cache = (result, time.monotonic() + _CACHE_TTL)
        return result
