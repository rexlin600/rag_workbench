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

from models.qa_config_defaults import QAConfigDefaults
from schemas.configuration.dto.qa_config_sections_dto import (
    AnswerLLMConfig,
    MemoryConfig,
    RetrievalConfig,
)
from schemas.configuration.dto._migrate import migrate_fast_llm_to_scenes
from services.base_service import BaseService
from services.platform.config_service import (
    LLMRuntimeConfig,
    PlatformConfigService,
    PromptTemplateRuntime,
    RerankRuntimeConfig,
    platform_config_service,
)

# 模块级 TTL 缓存：(ResolvedQAConfig, expire_timestamp)
_resolved_cache: Optional[Tuple["ResolvedQAConfig", float]] = None
_CACHE_TTL = int(os.getenv("QA_CONFIG_CACHE_TTL", "30"))  # 默认 30 秒


def invalidate_qa_config_cache() -> None:
    """配置变更后主动失效缓存"""
    global _resolved_cache
    _resolved_cache = None


def _adapt_prompt_template(template: PromptTemplateRuntime) -> PromptTemplateRuntime:
    """将完整的 PromptTemplateRuntime 适配为 ResolvedQAConfig 需要的简化版本。"""
    return PromptTemplateRuntime(
        id=template.id,
        template_name=template.template_name,
        system_prompt=template.system_prompt,
        user_prompt_template=template.user_prompt_template,
        # 以下字段不使用，但保留类型兼容
        template_code="",
        template_type=1,
        language=1,
        version="",
        variables={},
        example_input=None,
        example_output=None,
        is_default=False,
        is_system=False,
        description=None,
        is_enabled=True,
        deleted_flag=False,
    )


@dataclass
class ResolvedQAConfig:
    answer_llm_config: AnswerLLMConfig
    retrieval_config: RetrievalConfig
    memory_config: MemoryConfig
    prompt_template: Optional[PromptTemplateRuntime]
    answer_llm: LLMRuntimeConfig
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

        # 旧格式迁移：fast_llm_config -> summary_scene / rewrite_scene
        memory_dict = dict(config.memory_config or {})
        retrieval_dict = dict(config.retrieval_config or {})
        fast_llm_dict = dict(config.fast_llm_config or {}) if config.fast_llm_config else None
        memory_dict, retrieval_dict = migrate_fast_llm_to_scenes(
            memory_dict, retrieval_dict, fast_llm_dict
        )

        retrieval_config = RetrievalConfig.model_validate(retrieval_dict)
        memory_config = MemoryConfig.model_validate(memory_dict)

        async def _load_prompt_template(cfg: AnswerLLMConfig) -> Optional[PromptTemplateRuntime]:
            if cfg.prompt_template_mode != "system" or not cfg.prompt_template_id:
                return None
            try:
                template = await platform_config_service.get_prompt_template(cfg.prompt_template_id)
                # 仅使用 template_type == 1 (rag查询) 的模板
                if template.template_type != 1:
                    return None
                return _adapt_prompt_template(template)
            except ValueError:
                # 模板不存在或已删除
                return None

        async def _load_llm_config(cfg: AnswerLLMConfig, label: str) -> Optional[LLMRuntimeConfig]:
            if not cfg.llm_config_id:
                return None
            return await platform_config_service.get_llm_config(cfg.llm_config_id)

        async def _load_scene_llm(llm_config_id: Optional[int], label: str) -> Optional[LLMRuntimeConfig]:
            if not llm_config_id:
                return None
            return await platform_config_service.get_llm_config(llm_config_id)

        # prompt template
        prompt_template = await _load_prompt_template(answer_llm_config)

        # answer llm
        answer_llm = await _load_llm_config(answer_llm_config, "应答 ")

        # rerank
        rerank_model: Optional[RerankRuntimeConfig] = None
        if retrieval_config.enable_rerank and retrieval_config.rerank_model_id:
            rerank_model = await platform_config_service.get_rerank_config(
                retrieval_config.rerank_model_id
            )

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
            retrieval_config=retrieval_config,
            memory_config=memory_config,
            prompt_template=prompt_template,
            answer_llm=answer_llm,
            summary_llm=summary_llm,
            rewrite_llm=rewrite_llm,
            summary_scene=summary_scene,
            rewrite_scene=rewrite_scene,
            rerank_model=rerank_model,
        )
        _resolved_cache = (result, time.monotonic() + _CACHE_TTL)
        return result
