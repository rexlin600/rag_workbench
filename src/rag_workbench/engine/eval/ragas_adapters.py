"""
RAGAS 适配层

将项目内部 LLM/Embedding 引擎桥接到 RAGAS 0.2.x 所需的
LangchainLLMWrapper / LangchainEmbeddingsWrapper 接口，不修改任何现有引擎代码。
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, List

from langchain_core.embeddings import Embeddings
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper

from rag_workbench.engine.embed.base import BaseEmbeddingStrategy
from rag_workbench.engine.llm.factory import _get_or_build_chat_model

# RAGAS 评分任务不需要 thinking 模式，且需要足够的 max_tokens 以完整输出评分结果。
#
# thinking 参数键名（三大厂商格式）：
#   Alibaba/Qwen:         enable_thinking, thinking_budget
#   DeepSeek/ZhipuAI/豆包: thinking（对象格式 {"type": "enabled"}）
_THINKING_PARAM_KEYS = frozenset({"enable_thinking", "thinking_budget", "thinking"})

# RAGAS 评分不限制 max_tokens，让模型使用其自身支持的最大输出长度。
# 原因：Faithfulness 等指标需要逐条枚举 statements + 逐一核验，输出长度不可预估；
# 硬编码固定值（4096/8192）在复杂答案下仍会触发 LLMDidNotFinishException。
# 如需限制，可通过环境变量 RAGAS_MAX_TOKENS 设置（不设则为 None，即不限制）。
_ragas_max_tokens_env = os.getenv("RAGAS_MAX_TOKENS")
_RAGAS_MAX_TOKENS: "int | None" = int(_ragas_max_tokens_env) if _ragas_max_tokens_env else None


class _RagasLLMConfig:
    """RAGAS 专用 LLMConfig 代理，同时处理两个问题：
    1. 从 provider_extra 中剥除 thinking 参数，防止 DashScope 400 错误
    2. 在 default_parameters 中注入足够大的 max_tokens，防止输出被截断

    使用代理模式而非修改原始对象，避免影响主链路 LLM 行为。
    _get_or_build_chat_model 的 _cache_key 包含这两个字段，因此会为 RAGAS
    建立独立的缓存 entry，与主链路 ChatModel 实例完全隔离。

    注意：不使用 chat_model.bind(max_tokens=N)，因为 .bind() 返回
    _ChatModelBinding（RunnableBinding），RAGAS 内部直接访问 .temperature
    等属性时会报 ValueError("_ChatModelBinding" object has no field "temperature")。
    通过代理修改 default_parameters 让工厂直接构建带高 max_tokens 的原始 ChatModel，
    规避该问题。
    """

    def __init__(self, original: Any, ragas_max_tokens: int = _RAGAS_MAX_TOKENS) -> None:
        self._original = original

        # 1. 剥除 thinking 参数
        raw_extra: dict = dict(original.provider_extra or {})
        self._clean_extra: dict = {
            k: v for k, v in raw_extra.items()
            if k not in _THINKING_PARAM_KEYS
        }

        # 2. 处理 max_tokens：
        #    - RAGAS_MAX_TOKENS 环境变量有值 → 使用指定值
        #    - 未设置（None）→ 从 default_parameters 中移除 max_tokens，
        #      让模型使用 API 侧默认的最大输出 tokens，避免 LLMDidNotFinishException
        raw_params: dict = dict(original.default_parameters or {})
        if ragas_max_tokens is not None:
            raw_params["max_tokens"] = ragas_max_tokens
        else:
            raw_params.pop("max_tokens", None)
        self._ragas_params: dict = raw_params

    def __getattr__(self, name: str) -> Any:
        if name == "provider_extra":
            return self._clean_extra
        if name == "default_parameters":
            return self._ragas_params
        return getattr(self._original, name)


class StrategyEmbeddingsAdapter(Embeddings):
    """将 BaseEmbeddingStrategy 包装为 langchain_core Embeddings 接口。
    同步方法用于向后兼容；异步方法通过 asyncio.to_thread 避免阻塞事件循环。
    """

    def __init__(self, strategy: BaseEmbeddingStrategy, dimension: int) -> None:
        self._strategy = strategy
        self._dim = dimension

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._strategy.embed_batch(texts, self._dim)

    def embed_query(self, text: str) -> List[float]:
        return self._strategy.embed(text, self._dim)

    async def aembed_documents(self, texts: List[str]) -> List[List[float]]:
        return await asyncio.to_thread(self._strategy.embed_batch, texts, self._dim)

    async def aembed_query(self, text: str) -> List[float]:
        return await asyncio.to_thread(self._strategy.embed, text, self._dim)


def build_ragas_llm(llm_config) -> LangchainLLMWrapper:
    """根据 LLMConfig（或兼容 duck-type 对象）构建 RAGAS LLM 包装器。

    通过 _RagasLLMConfig 代理同时解决两个问题：
      1. 剥除 thinking 参数 → 避免 DashScope 400
      2. 注入高 max_tokens → 避免 LLMDidNotFinishException
    返回原始 ChatModel 实例（非 RunnableBinding），RAGAS 可正常访问其属性。
    """
    ragas_config = _RagasLLMConfig(llm_config)
    chat_model = _get_or_build_chat_model(ragas_config)
    return LangchainLLMWrapper(chat_model)


def build_ragas_embeddings(
    strategy: BaseEmbeddingStrategy,
    dimension: int,
) -> LangchainEmbeddingsWrapper:
    """根据 BaseEmbeddingStrategy 构建 RAGAS embedding 包装器。"""
    adapter = StrategyEmbeddingsAdapter(strategy, dimension)
    return LangchainEmbeddingsWrapper(adapter)
