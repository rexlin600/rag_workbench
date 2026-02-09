"""
QA 默认配置解析层
将 JSONB 配置解析为运行时配置（LLM / Prompt / Retrieval / Memory）
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.llm_config import LLMConfig
from src.models.prompt_template import PromptTemplate
from src.models.rerank_config import RerankConfig
from src.models.qa_config_defaults import QAConfigDefaults
from src.schemas.config.qa_config_sections import (
    AnswerLLMConfig,
    FastLLMConfig,
    MemoryConfig,
    PromptConfig,
    RetrievalConfig,
)
from src.services.base_service import BaseService


@dataclass
class ResolvedQAConfig:
    prompt: PromptConfig
    answer_llm_config: AnswerLLMConfig
    fast_llm_config: FastLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    prompt_template: Optional[PromptTemplate]
    answer_llm: LLMConfig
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
        config = await self._get_active_record()
        if not config:
            raise ValueError("未找到激活的 QA 默认配置")

        prompt = PromptConfig.model_validate(config.prompt_config or {})
        answer_llm_config = AnswerLLMConfig.model_validate(config.answer_llm_config or {})
        fast_llm_config = FastLLMConfig.model_validate(config.fast_llm_config or {})
        retrieval_config = RetrievalConfig.model_validate(config.retrieval_config or {})
        memory_dict = dict(config.memory_config or {})
        memory_dict.pop("summary_enabled", None)
        memory_config = MemoryConfig.model_validate(memory_dict)

        # prompt template
        prompt_template = None
        if prompt.prompt_template_mode == "system" and prompt.prompt_template_id:
            stmt = select(PromptTemplate).where(
                PromptTemplate.id == prompt.prompt_template_id,
                PromptTemplate.template_type == 1,
                PromptTemplate.is_enabled == True,
            )
            stmt = self.filter_not_deleted(stmt, PromptTemplate)
            prompt_template = (await self.session.execute(stmt)).scalar_one_or_none()

        # answer llm
        stmt = select(LLMConfig).where(
            LLMConfig.id == answer_llm_config.llm_config_id,
            LLMConfig.is_enabled == True,
        )
        stmt = self.filter_not_deleted(stmt, LLMConfig)
        answer_llm = (await self.session.execute(stmt)).scalar_one_or_none()
        if not answer_llm:
            raise ValueError("未找到或未启用应答 LLM 配置")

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

        return ResolvedQAConfig(
            prompt=prompt,
            answer_llm_config=answer_llm_config,
            fast_llm_config=fast_llm_config,
            retrieval_config=retrieval_config,
            memory_config=memory_config,
            prompt_template=prompt_template,
            answer_llm=answer_llm,
            fast_llm=fast_llm,
            rerank_model=rerank_model,
        )
