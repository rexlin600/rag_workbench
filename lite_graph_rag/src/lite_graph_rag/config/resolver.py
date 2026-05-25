"""
QA 默认配置解析层（无 DB 版本）

原版通过 AsyncSession 查 QAConfigDefaults 表，本版本接受调用方传入的 dict 数据。
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from lite_graph_rag.config.sections import (
    AnswerLLMConfig,
    MemoryConfig,
    RetrievalConfig,
    RewriteSceneConfig,
    SummarySceneConfig,
)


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
    answer_llm: Optional[LLMRuntimeConfig]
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


class QAConfigResolver:
    """解析配置数据为运行时配置（无 DB 版本）

    调用方从 DB 查询出 QAConfigDefaults 等数据，以 dict 形式传入。
    可提供可选的 llm_configs dict（id → LLMRuntimeConfig）和
    rerank_configs dict（id → RerankRuntimeConfig）以便解析 LLM / Rerank 引用。
    """

    def __init__(
        self,
        defaults_data: Dict[str, Any],
        llm_configs: Optional[Dict[int, LLMRuntimeConfig]] = None,
        rerank_configs: Optional[Dict[int, RerankRuntimeConfig]] = None,
        prompt_templates: Optional[Dict[int, PromptTemplateRuntime]] = None,
    ):
        """
        Args:
            defaults_data: QAConfigDefaults 的字段值（从 DB 查询后以 dict 形式传入）
                包含 answer_llm_config, retrieval_config, memory_config 等 JSONB 字段
            llm_configs: id → LLMRuntimeConfig 映射（可选）
            rerank_configs: id → RerankRuntimeConfig 映射（可选）
            prompt_templates: id → PromptTemplateRuntime 映射（可选）
        """
        self._defaults = defaults_data
        self._llm_configs = llm_configs or {}
        self._rerank_configs = rerank_configs or {}
        self._prompt_templates = prompt_templates or {}

    @staticmethod
    def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        """深合并：nested dict 字段递归合并，而非整体替换。"""
        result = deepcopy(base)
        for k, v in override.items():
            if k in result and isinstance(result[k], dict) and isinstance(v, dict):
                result[k] = QAConfigResolver._deep_merge(result[k], v)
            else:
                result[k] = deepcopy(v)
        return result

    def resolve(self, overrides: Optional[Dict[str, Any]] = None) -> ResolvedQAConfig:
        """合并 defaults + overrides，返回完整的 ResolvedQAConfig。

        overrides 的 key 对应 defaults_data 中的字段名。
        嵌套 dict（如 memory_config、retrieval_config）使用深合并，
        避免 partial override 丢失未覆盖的字段。
        """
        data = deepcopy(self._defaults)
        if overrides:
            data = self._deep_merge(data, overrides)

        answer_llm_config = AnswerLLMConfig.model_validate(data.get("answer_llm_config") or {})
        evaluation_llm_config = AnswerLLMConfig.model_validate(
            data.get("evaluation_llm_config") or answer_llm_config.model_dump()
        )

        retrieval_config = RetrievalConfig.model_validate(data.get("retrieval_config") or {})
        memory_config = MemoryConfig.model_validate(data.get("memory_config") or {})

        # Resolve LLM references
        answer_llm = self._llm_configs.get(answer_llm_config.llm_config_id) if answer_llm_config.llm_config_id else None
        evaluation_llm = self._llm_configs.get(evaluation_llm_config.llm_config_id) if evaluation_llm_config.llm_config_id else None

        # Prompt templates
        prompt_template = self._prompt_templates.get(answer_llm_config.prompt_template_id) if answer_llm_config.prompt_template_id else None
        evaluation_prompt_template = self._prompt_templates.get(evaluation_llm_config.prompt_template_id) if evaluation_llm_config.prompt_template_id else None

        # Scene LLMs
        summary_scene = memory_config.summary_scene
        rewrite_scene = retrieval_config.rewrite_scene

        summary_llm = None
        if summary_scene and summary_scene.enabled:
            summary_llm = self._llm_configs.get(summary_scene.llm_config_id)

        rewrite_llm = None
        if rewrite_scene and rewrite_scene.enabled:
            rewrite_llm = self._llm_configs.get(rewrite_scene.llm_config_id)

        # Rerank
        rerank_model = None
        if retrieval_config.enable_rerank and retrieval_config.rerank_model_id:
            rerank_model = self._rerank_configs.get(retrieval_config.rerank_model_id)

        return ResolvedQAConfig(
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
