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
class ResolvedQAConfig:
    answer_llm_config: AnswerLLMConfig
    evaluation_llm_config: AnswerLLMConfig
    fast_llm_config: FastLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    prompt_template: Optional[PromptTemplate]
    evaluation_prompt_template: Optional[PromptTemplate]
    answer_llm: LLMConfig
    evaluation_llm: LLMConfig
    fast_llm: Optional[LLMConfig]
    rerank_model: Optional[RerankConfig]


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

        async def _load_prompt_template(cfg: AnswerLLMConfig) -> Optional[PromptTemplate]:
            if cfg.prompt_template_mode != "system" or not cfg.prompt_template_id:
                return None
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == cfg.prompt_template_id,
                PromptTemplate.template_type == 1,
                PromptTemplate.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, PromptTemplate)
            return (await self.session.execute(stmt)).scalar_one_or_none()

        async def _load_llm_config(cfg: AnswerLLMConfig, label: str) -> LLMConfig:
            stmt = select(LLMConfig).where(
                LLMConfig.id == cfg.llm_config_id,
                LLMConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, LLMConfig)
            llm = (await self.session.execute(stmt)).scalar_one_or_none()
            if not llm:
                raise ValueError(f"未找到或未启用{label}LLM 配置")
            return llm

        # prompt template
        prompt_template = await _load_prompt_template(answer_llm_config)
        evaluation_prompt_template = await _load_prompt_template(evaluation_llm_config)

        # answer llm
        answer_llm = await _load_llm_config(answer_llm_config, "应答 ")
        evaluation_llm = await _load_llm_config(evaluation_llm_config, "评估 ")

        # rerank
        rerank_model = None
        if retrieval_config.enable_rerank and retrieval_config.rerank_model_id:
            stmt = select(RerankConfig).where(
                RerankConfig.id == retrieval_config.rerank_model_id,
                RerankConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, RerankConfig)
            rerank_model = (await self.session.execute(stmt)).scalar_one_or_none()
            if not rerank_model:
                raise ValueError("未找到或未启用 Rerank 配置")

        # fast llm (summary/rewrite)
        fast_llm = None
        if fast_llm_config.llm_config_id:
            stmt = select(LLMConfig).where(
                LLMConfig.id == fast_llm_config.llm_config_id,
                LLMConfig.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, LLMConfig)
            fast_llm = (await self.session.execute(stmt)).scalar_one_or_none()
            if not fast_llm:
                raise ValueError("未找到或未启用快速 LLM 配置")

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
