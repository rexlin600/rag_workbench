"""
语义切块策略实现 - 基于语义相似度进行智能切块
"""

from typing import List, Any, Dict
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_experimental.text_splitter import SemanticChunker

from src.schemas.common.document import Document
from src.services.workflow.chunks.factory.base import BaseChunkStrategy


class LangChainEmbeddingsAdapter:
    """
    LangChain Embeddings 接口适配器

    将系统的嵌入策略适配为 LangChain 需要的 Embeddings 接口
    """

    def __init__(self, embedding_strategy):
        """
        初始化适配器

        Args:
            embedding_strategy: BaseEmbeddingStrategy 实例
        """
        self.embedding_strategy = embedding_strategy
        # 获取模型支持的第一个维度（默认维度）
        self.dimension = embedding_strategy.dimensions[0] if embedding_strategy.dimensions else 768

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        批量嵌入文档（LangChain Embeddings 接口要求）

        Args:
            texts: 文本列表

        Returns:
            List[List[float]]: 向量列表
        """
        return self.embedding_strategy.embed_batch(texts, self.dimension)

    def embed_query(self, text: str) -> List[float]:
        """
        嵌入查询文本（LangChain Embeddings 接口要求）

        Args:
            text: 查询文本

        Returns:
            List[float]: 向量
        """
        return self.embedding_strategy.embed(text, self.dimension)


class SemanticChunk(BaseChunkStrategy):
    """语义切块策略 - 基于语义相似度进行智能切块"""

    def _chunk_impl(self, documents: List[Document], **kwargs) -> List[Document]:
        """
        语义切块的具体实现

        使用 langchain_experimental.text_splitter.SemanticChunker 进行切块

        Args:
            documents: 文档列表
            **kwargs: 切块参数，支持以下参数：
                - embedding_model: 嵌入模型代码（必需）
                - breakpoint_threshold_type: 断点阈值类型（默认 "percentile"）
                - breakpoint_threshold_amount: 阈值数值（根据类型不同，默认 95）
                - max_iterations: 最大迭代次数（可选，默认 1000）

        Returns:
            List[Document]: 切块后的文档列表
        """
        # 1. 提取必需参数
        embedding_model_code = kwargs.get("embedding_model")
        if not embedding_model_code:
            raise ValueError("embedding_model 参数是必需的")

        # 2. 提取可选参数
        breakpoint_threshold_type = kwargs.get(
            "breakpoint_threshold_type", "percentile"
        )
        breakpoint_threshold_amount = kwargs.get("breakpoint_threshold_amount", 95)
        max_iterations = kwargs.get("max_iterations", 1000)

        # 3. 验证 breakpoint_threshold_type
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

        # 4. 验证 breakpoint_threshold_amount
        if not isinstance(breakpoint_threshold_amount, (int, float)):
            raise ValueError(
                f"breakpoint_threshold_amount 必须是数字，当前值: {breakpoint_threshold_amount}"
            )

        # 5. 根据阈值类型验证数值范围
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

        # 6. 获取嵌入模型策略
        from src.services.workflow.embedding.factory.factory import EmbeddingStrategyFactory

        # 从数据库获取嵌入模型配置
        # 注意：_chunk_impl 是同步方法，需要在新线程中运行异步代码
        import asyncio
        import concurrent.futures
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
        from src.core.config import DATABASE_URL, DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_RECYCLE, DB_ECHO
        from src.schemas.document.embedding_model import EmbeddingModelRead
        from sqlalchemy import select, and_
        from src.models.embedding_model import EmbeddingModel

        def _get_embedding_model_sync():
            """在新线程中同步运行异步查询"""
            async def _query():
                # 在新线程中创建独立的引擎和会话
                engine = create_async_engine(
                    DATABASE_URL,
                    pool_size=1,  # 新线程只需要一个连接
                    max_overflow=0,
                    pool_recycle=DB_POOL_RECYCLE,
                    echo=DB_ECHO,
                    connect_args={"charset": "utf8mb4", "connect_timeout": 10},
                )
                try:
                    async_maker = async_sessionmaker(engine, expire_on_commit=False)
                    async with async_maker() as session:
                        # 按 id 排序，获取第一个匹配的模型
                        stmt = select(EmbeddingModel).where(
                            and_(
                                EmbeddingModel.model_name == embedding_model_code,
                                EmbeddingModel.is_enabled == True,
                            )
                        ).order_by(EmbeddingModel.id).limit(1)
                        result = await session.execute(stmt)
                        model = result.scalar_one_or_none()
                        if model:
                            return EmbeddingModelRead.model_validate(model)
                        return None
                finally:
                    await engine.dispose()

            return asyncio.run(_query())

        # 在新线程中运行，避免事件循环冲突
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(_get_embedding_model_sync)
                embedding_model = future.result(timeout=10)
        except concurrent.futures.TimeoutError:
            raise ValueError("查询嵌入模型超时，请检查数据库连接")
        except Exception as e:
            raise ValueError(f"查询嵌入模型失败: {str(e)}")

        if not embedding_model:
            raise ValueError(
                f"未找到嵌入模型: {embedding_model_code}，请检查模型是否存在且已启用"
            )

        self.logger.info(
            f"使用嵌入模型进行语义切块: {embedding_model.model_display_name} "
            f"({embedding_model.provider}/{embedding_model.model_name})"
        )

        # 解析模型配置
        # 注意：EmbeddingModelRead 没有 parameters 字段，需要从其他地方获取
        model_config = {}

        # 添加维度信息
        if embedding_model.dimensions:
            model_config["dimensions"] = embedding_model.dimensions

        # 添加是否本地模型信息
        model_config["is_local"] = embedding_model.is_local

        # 添加最大输入长度
        if embedding_model.max_input_length:
            model_config["max_input_length"] = embedding_model.max_input_length

        # 添加 tokenizer_path
        if embedding_model.tokenizer_path:
            model_config["tokenizer_path"] = embedding_model.tokenizer_path

        # 创建嵌入策略实例
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=embedding_model.provider,
            model_name=embedding_model.model_name,
            model_config=model_config,
        )

        # 7. 创建 LangChain Embeddings 适配器
        embeddings_adapter = LangChainEmbeddingsAdapter(embedding_strategy)

        # 8. 创建 SemanticChunker 实例
        splitter_kwargs = {
            "embeddings": embeddings_adapter,
            "breakpoint_threshold_type": breakpoint_threshold_type,
        }

        # 根据 breakpoint_threshold_type 设置不同的阈值参数
        if breakpoint_threshold_type == "percentile":
            splitter_kwargs["breakpoint_threshold_amount"] = (
                breakpoint_threshold_amount / 100
            )  # percentile 需要归一化到 0-1
        else:
            splitter_kwargs["breakpoint_threshold_amount"] = (
                breakpoint_threshold_amount
            )

        # 添加可选的 max_iterations 参数
        if max_iterations and isinstance(max_iterations, int) and max_iterations > 0:
            splitter_kwargs["number_of_chunks"] = max_iterations

        self.logger.info(
            f"创建 SemanticChunker: breakpoint_threshold_type={breakpoint_threshold_type}, "
            f"breakpoint_threshold_amount={breakpoint_threshold_amount}, "
            f"max_iterations={max_iterations}"
        )

        text_splitter = SemanticChunker(**splitter_kwargs)

        # 9. 对每个文档进行切块
        chunked_documents = []
        for doc_index, doc in enumerate(documents):
            # 获取文档内容
            content = doc.content

            self.logger.debug(
                f"正在处理文档 {doc_index + 1}/{len(documents)}, "
                f"内容长度: {len(content)}"
            )

            try:
                # 使用 splitter 切分文本
                text_chunks = text_splitter.split_text(content)

                self.logger.debug(
                    f"文档 {doc_index + 1} 切块完成: 切块数量={len(text_chunks)}"
                )

                # 为每个切块创建新的 Document 对象
                for chunk_index, chunk_text in enumerate(text_chunks):
                    # 保留原始文档的元数据，并添加切块信息
                    chunk_metadata = doc.metadata.copy()
                    chunk_metadata["chunk_index"] = chunk_index
                    chunk_metadata["source_document_index"] = doc_index

                    chunked_documents.append(
                        Document(content=chunk_text, metadata=chunk_metadata)
                    )
            except Exception as e:
                self.logger.error(
                    f"文档 {doc_index + 1} 语义切块失败: {str(e)}", exc_info=True
                )
                raise

        self.logger.info(f"语义切块完成: 总切块数量={len(chunked_documents)}")
        return chunked_documents
