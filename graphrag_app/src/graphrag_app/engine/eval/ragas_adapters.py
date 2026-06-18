"""
RAGAS 适配层

将项目内部 LLM/Embedding 引擎桥接到 RAGAS 0.2.x 所需的
LangchainLLMWrapper / LangchainEmbeddingsWrapper 接口，不修改任何现有引擎代码。
"""

from __future__ import annotations

import asyncio
import logging
from typing import List

from langchain_core.embeddings import Embeddings
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper

from graphrag_app.engine.embed.base import BaseEmbeddingStrategy
from graphrag_app.engine.llm.factory import _get_or_build_chat_model

logger = logging.getLogger(__name__)


class StrategyEmbeddingsAdapter(Embeddings):
    """
    将 BaseEmbeddingStrategy 包装为 langchain_core Embeddings 接口。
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
    """
    根据 LLMConfig（或兼容 duck-type 对象）构建 RAGAS LLM 包装器。
    复用 factory 的实例缓存，不创建重复连接。
    """
    chat_model = _get_or_build_chat_model(llm_config)
    return LangchainLLMWrapper(chat_model)


def build_ragas_embeddings(
    strategy: BaseEmbeddingStrategy,
    dimension: int,
) -> LangchainEmbeddingsWrapper:
    """根据 BaseEmbeddingStrategy 构建 RAGAS embedding 包装器。"""
    adapter = StrategyEmbeddingsAdapter(strategy, dimension)
    return LangchainEmbeddingsWrapper(adapter)
