"""
语义切块策略实现 - 基于语义相似度进行智能切块（standalone 版本）

移除了 DB 查询依赖，嵌入模型通过 embed_fn 或 EmbeddingStrategyFactory 直接传入。
"""
from typing import Any, Callable, Dict, List, Optional

from langchain_experimental.text_splitter import SemanticChunker

from lite_data_hub.models import Document
from lite_data_hub.chunks.base import BaseChunkStrategy


class LangChainEmbeddingsAdapter:
    """
    LangChain Embeddings 接口适配器

    将系统的嵌入策略适配为 LangChain 需要的 Embeddings 接口
    """

    def __init__(self, embedding_strategy, dimension: int = 768):
        self.embedding_strategy = embedding_strategy
        self.dimension = dimension

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.embedding_strategy.embed_batch(texts, self.dimension)

    def embed_query(self, text: str) -> List[float]:
        return self.embedding_strategy.embed(text, self.dimension)


class SemanticChunk(BaseChunkStrategy):
    """语义切块策略 - 基于语义相似度进行智能切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        语义切块的具体实现

        Args:
            documents: 文档列表
            **kwargs: 切块参数，支持以下参数：
                - embedding_provider: 嵌入模型提供方（与 embedding_model + embedding_model_config 一起使用）
                - embedding_model: 嵌入模型名称（与 embedding_provider + embedding_model_config 一起使用）
                - embedding_model_config: 嵌入模型配置字典
                - embed_fn: 已构造好的 BaseEmbeddingStrategy 实例（优先使用）
                - dimension: 向量维度（可选，默认从 model_config 中读取）
                - breakpoint_threshold_type: 断点阈值类型（默认 "percentile"）
                - breakpoint_threshold_amount: 阈值数值（默认 95）
                - max_iterations: 最大迭代次数（可选，默认 1000）

        Returns:
            List[Document]: 切块后的文档列表
        """
        # 1. 提取嵌入参数
        embed_fn = kwargs.get("embed_fn")  # BaseEmbeddingStrategy instance (optional)

        if embed_fn is None:
            # 通过 factory 构建
            embedding_provider = kwargs.get("embedding_provider")
            embedding_model_name = kwargs.get("embedding_model")
            embedding_model_config = kwargs.get("embedding_model_config") or {}

            if not embedding_provider or not embedding_model_name:
                raise ValueError(
                    "语义切块需要提供 embed_fn (BaseEmbeddingStrategy 实例) "
                    "或 embedding_provider + embedding_model 参数"
                )

            from lite_data_hub.embedding.factory import EmbeddingStrategyFactory
            embed_fn = EmbeddingStrategyFactory.create(
                provider=embedding_provider,
                model_name=embedding_model_name,
                model_config=embedding_model_config,
            )

        # 2. 确定维度
        dimension = kwargs.get("dimension")
        if dimension is None:
            dims = getattr(embed_fn, "dimensions", None) or []
            dimension = dims[0] if dims else 768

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
        embeddings_adapter = LangChainEmbeddingsAdapter(embed_fn, dimension=dimension)

        # 7. 创建 SemanticChunker 实例
        splitter_kwargs: Dict[str, Any] = {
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
                    "文档 %d 切块完成: 切块数量=%d", doc_index + 1, len(text_chunks)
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
                    "文档 %d 语义切块失败: %s", doc_index + 1, str(e), exc_info=True
                )
                raise

        return chunked_documents
