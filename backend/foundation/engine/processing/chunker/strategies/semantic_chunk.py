"""
语义切块策略实现 - 基于语义相似度进行智能切块（重构版）

重构要点：
- 移除 DB 查询，改为接收 embed_fn（可调用对象）或 embedding_model 字符串注入
- 移除 concurrent.futures.ThreadPoolExecutor 复杂异步转换
- embed_fn 签名：(texts: list[str]) -> list[list[float]]
"""

from collections.abc import Callable
from typing import Any

from foundation.domains.pipeline.schemas.dto.load_structure_dto import Document
from foundation.engine.processing.chunker.base import BaseChunkStrategy


class LangChainEmbeddingsAdapter:
    """
    LangChain Embeddings 接口适配器

    将系统的嵌入策略或 embed_fn 适配为 LangChain 需要的 Embeddings 接口
    """

    def __init__(self, embed_fn: Callable[[list[str]], list[list[float]]], dimension: int = 768):
        """
        初始化适配器

        Args:
            embed_fn: 嵌入函数，签名为 (texts: list[str]) -> list[list[float]]
            dimension: 向量维度，默认 768
        """
        self._embed_fn = embed_fn
        self.dimension = dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """
        批量嵌入文档（LangChain Embeddings 接口要求）

        Args:
            texts: 文本列表

        Returns:
            List[List[float]]: 向量列表
        """
        return self._embed_fn(texts)

    def embed_query(self, text: str) -> list[float]:
        """
        嵌入查询文本（LangChain Embeddings 接口要求）

        Args:
            text: 查询文本

        Returns:
            List[float]: 向量
        """
        results = self._embed_fn([text])
        return results[0] if results else []


def _build_embed_fn_from_model_name(embedding_model_code: str) -> Callable[[list[str]], list[list[float]]]:
    """
    通过模型名称从 doc_studio 的工厂构建同步 embed_fn

    注意：此方法在无法注入 embed_fn 时作为后备，直接使用 EmbeddingStrategyFactory

    Args:
        embedding_model_code: 嵌入模型代码（如 "bge-large-zh"）

    Returns:
        Callable: 同步 embed 函数
    """
    from foundation.engine.provider.adapters.embed.factory import EmbeddingStrategyFactory

    strategy = EmbeddingStrategyFactory.get_strategy_by_model_name(embedding_model_code)
    dimension = strategy.dimensions[0] if strategy.dimensions else 768

    def _sync_embed(texts: list[str]) -> list[list[float]]:
        return strategy.embed_batch(texts, dimension)

    return _sync_embed


class SemanticChunk(BaseChunkStrategy):
    """语义切块策略 - 基于语义相似度进行智能切块"""

    def _chunk_impl(self, documents: list[Document], **kwargs) -> list[Document]:
        """
        语义切块的具体实现

        使用 langchain_experimental.text_splitter.SemanticChunker 进行切块

        Args:
            documents: 文档列表
            **kwargs: 切块参数，支持以下参数：
                - embed_fn: 可调用对象，签名 (texts: list[str]) -> list[list[float]]（优先）
                - embedding_model: 嵌入模型代码（当 embed_fn 未提供时使用）
                - embedding_dimension: 向量维度（配合 embed_fn 使用，默认 768）
                - breakpoint_threshold_type: 断点阈值类型（默认 "percentile"）
                - breakpoint_threshold_amount: 阈值数值（根据类型不同，默认 95）
                - max_iterations: 最大迭代次数（可选，默认 1000）

        Returns:
            List[Document]: 切块后的文档列表
        """
        # 1. 获取 embed_fn（优先）或 embedding_model
        embed_fn: Callable | None = kwargs.get("embed_fn")
        embedding_model_code: str | None = kwargs.get("embedding_model")
        embedding_dimension: int = int(kwargs.get("embedding_dimension", 768))

        if embed_fn is None and not embedding_model_code:
            raise ValueError("必须提供 embed_fn 或 embedding_model 参数之一")

        # 2. 构建 embed_fn（如果未直接提供）
        if embed_fn is None:
            embed_fn = _build_embed_fn_from_model_name(embedding_model_code)

        # 3. 提取可选参数
        breakpoint_threshold_type = kwargs.get("breakpoint_threshold_type", "percentile")
        breakpoint_threshold_amount = kwargs.get("breakpoint_threshold_amount", 95)
        max_iterations = kwargs.get("max_iterations", 1000)

        # 4. 验证 breakpoint_threshold_type
        valid_threshold_types = [
            "percentile",
            "standard_deviation",
            "interquartile",
            "gradient",
        ]
        if breakpoint_threshold_type not in valid_threshold_types:
            raise ValueError(
                f"breakpoint_threshold_type 必须是以下之一: {valid_threshold_types}, "
                f"当前值: {breakpoint_threshold_type}"
            )

        # 5. 验证 breakpoint_threshold_amount
        if not isinstance(breakpoint_threshold_amount, (int, float)):
            raise ValueError(
                f"breakpoint_threshold_amount 必须是数字，当前值: {breakpoint_threshold_amount}"
            )

        if breakpoint_threshold_type == "percentile":
            if not (0 <= breakpoint_threshold_amount <= 100):
                raise ValueError(
                    f"percentile 模式下，breakpoint_threshold_amount 必须在 0-100 之间，"
                    f"当前值: {breakpoint_threshold_amount}"
                )
        elif breakpoint_threshold_type in ["standard_deviation", "interquartile", "gradient"]:
            if breakpoint_threshold_amount <= 0:
                raise ValueError(
                    f"{breakpoint_threshold_type} 模式下，breakpoint_threshold_amount 必须大于 0，"
                    f"当前值: {breakpoint_threshold_amount}"
                )

        # 6. 创建 LangChain Embeddings 适配器
        from langchain_experimental.text_splitter import SemanticChunker

        embeddings_adapter = LangChainEmbeddingsAdapter(embed_fn, dimension=embedding_dimension)

        # 7. 创建 SemanticChunker 实例
        splitter_kwargs: dict[str, Any] = {
            "embeddings": embeddings_adapter,
            "breakpoint_threshold_type": breakpoint_threshold_type,
        }

        if breakpoint_threshold_type == "percentile":
            splitter_kwargs["breakpoint_threshold_amount"] = breakpoint_threshold_amount / 100
        else:
            splitter_kwargs["breakpoint_threshold_amount"] = breakpoint_threshold_amount

        if max_iterations and isinstance(max_iterations, int) and max_iterations > 0:
            splitter_kwargs["number_of_chunks"] = max_iterations

        text_splitter = SemanticChunker(**splitter_kwargs)

        # 8. 对每个文档进行切块
        chunked_documents = []
        for doc_index, doc in enumerate(documents):
            content = doc.content

            try:
                text_chunks = text_splitter.split_text(content)
                self.logger.debug(
                    "[文档处理] 文档 %d 切块完成, 切块数量=%d",
                    doc_index + 1, len(text_chunks),
                )

                for chunk_index, chunk_text in enumerate(text_chunks):
                    chunk_metadata = doc.metadata.copy()
                    chunk_metadata["chunk_index"] = chunk_index
                    chunk_metadata["source_document_index"] = doc_index
                    chunked_documents.append(
                        Document(content=chunk_text, metadata=chunk_metadata)
                    )
            except Exception as e:
                self.logger.error(
                    "[文档处理] 文档 %d 语义切块失败, 错误=%s",
                    doc_index + 1, str(e),
                    exc_info=True,
                )
                raise

        return chunked_documents
