"""
向量数据管理服务层
提供向量数据的查询、详情、删除功能
"""
from typing import Optional, List
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from src.models.vector_database import VectorDatabase
from src.models.embedding_model import EmbeddingModel
from src.services.workflow.store.strategies.base import (
    VectorDataQueryResult,
    VectorDataListResponse,
    VectorSearchResponse,
    VectorSearchResult
)
from src.services.workflow.store.factory.factory import VectorStoreStrategyFactory
from src.services.workflow.embedding.factory import EmbeddingStrategyFactory
from src.utils.tokenizer_utils import count_tokens, truncate_by_tokens
from src.core.logging import setup_logger

logger = setup_logger(__name__)


class VectorDataManageService:
    """向量数据管理服务层"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_strategy(self, provider: str, vector_db_name: str):
        """获取对应的策略实例"""
        stmt = select(VectorDatabase).where(
            and_(
                VectorDatabase.provider == provider,
                VectorDatabase.vector_db_name == vector_db_name
            )
        )
        result = await self.session.execute(stmt)
        vector_db = result.scalar_one_or_none()

        if not vector_db:
            raise ValueError(f"未找到向量数据库配置: {provider}/{vector_db_name}")

        if not vector_db.enable:
            raise ValueError(f"向量数据库 {provider}/{vector_db_name} 未启用")

        # 转换 parameters 列表为字典
        config = {}
        if isinstance(vector_db.parameters, list):
            for param in vector_db.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    config[name] = value
        else:
            config = vector_db.parameters

        return VectorStoreStrategyFactory.get_strategy(vector_db_name, config)

    async def _get_embedding_model(self, provider: str, model_name: str) -> EmbeddingModel:
        """
        获取嵌入模型配置

        Args:
            provider: 供应商标识
            model_name: 模型名称

        Returns:
            EmbeddingModel: 嵌入模型对象
        """
        stmt = select(EmbeddingModel).where(
            and_(
                EmbeddingModel.provider == provider,
                EmbeddingModel.model_name == model_name
            )
        )
        result = await self.session.execute(stmt)
        embedding_model = result.scalar_one_or_none()

        if not embedding_model:
            raise ValueError(f"未找到嵌入模型: {provider}/{model_name}")

        if not embedding_model.is_enabled:
            raise ValueError(f"嵌入模型 {provider}/{model_name} 未启用")

        return embedding_model

    async def _text_to_vector(
        self,
        text: str,
        provider: str,
        model_name: str,
        dimension: Optional[int] = None
    ) -> List[float]:
        """
        将文本转换为向量

        Args:
            text: 输入文本
            provider: 嵌入模型提供商
            model_name: 嵌入模型名称
            dimension: 向量维度（可选，默认使用模型第一个维度）

        Returns:
            List[float]: 向量数组
        """
        # 获取嵌入模型配置
        embedding_model = await self._get_embedding_model(provider, model_name)

        # 确定使用的维度
        if dimension is None:
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
            dimension = embedding_model.dimensions[0]
            logger.info(f"未指定维度，使用模型默认维度: {dimension}")
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        # 创建嵌入策略实例
        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": embedding_model.max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,  # 添加 tokenizer_path
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        # 截断文本（如果超过最大 token 长度）
        # 只有当 tokenizer_path 不为空时才进行预截断
        # 对于没有设置 tokenizer_path 的模型（如某些 HuggingFace 模型），让策略使用自己的 tokenizer 处理
        text_to_embed = text
        if embedding_model.max_input_length and embedding_model.tokenizer_path:
            token_count = count_tokens(text, embedding_model.tokenizer_path)
            if token_count > embedding_model.max_input_length:
                logger.warning(
                    f"文本 {token_count} tokens 超过最大输入长度 {embedding_model.max_input_length}，将截断"
                )
                text_to_embed = truncate_by_tokens(text, embedding_model.max_input_length, embedding_model.tokenizer_path)

        # 生成向量嵌入
        logger.info(f"开始生成向量嵌入: provider={provider}, model={model_name}, dimension={dimension}")
        vector = embedding_strategy.embed(text_to_embed, dimension)
        logger.info(f"向量嵌入完成: 维度={len(vector)}")

        return vector

    async def query_vectors(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        page: int = 1,
        page_size: int = 20,
        expr: Optional[str] = None
    ) -> VectorDataListResponse:
        """分页查询向量数据"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.query_vectors(
            collection_name=collection_name,
            page=page,
            page_size=page_size,
            expr=expr
        )

    async def get_vector_by_id(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        vector_id: str  # 改为字符串类型
    ) -> Optional[VectorDataQueryResult]:
        """获取向量数据详情"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.get_vector_by_id(
            collection_name=collection_name,
            vector_id=vector_id
        )

    async def delete_vectors(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        ids: list  # 字符串列表
    ) -> int:
        """删除向量数据"""
        strategy = await self._get_strategy(provider, vector_db_name)
        return strategy.delete_vectors(
            collection_name=collection_name,
            ids=ids
        )

    async def similarity_search(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        query_vector: Optional[list] = None,
        query_text: Optional[str] = None,
        embedding_provider: Optional[str] = None,
        embedding_model: Optional[str] = None,
        dimension: Optional[int] = None,
        top_k: int = 10,
        filter_expression: Optional[str] = None,
        metric_type: Optional[str] = None,
        search_params: Optional[dict] = None,
        # Milvus 高级参数
        output_fields: Optional[list] = None,
        partition_names: Optional[list] = None,
        consistency_level: Optional[str] = None,
        timeout: Optional[float] = None,
        offset: Optional[int] = None
    ) -> VectorSearchResponse:
        """
        向量相似度检索

        Args:
            provider: 向量数据库提供商
            vector_db_name: 向量数据库名称
            collection_name: 集合名称
            query_vector: 查询向量（与 query_text 二选一）
            query_text: 查询文本（会自动转换为向量，与 query_vector 二选一）
            embedding_provider: 嵌入模型提供商（使用 query_text 时必需）
            embedding_model: 嵌入模型名称（使用 query_text 时必需）
            dimension: 向量维度（使用 query_text 时可选，默认使用模型默认维度）
            top_k: 返回最相似的结果数量
            filter_expression: 过滤表达式
            metric_type: 度量类型
            search_params: 额外的搜索参数
            output_fields: 输出字段列表
            partition_names: 分区名称列表
            consistency_level: 一致性级别
            timeout: 超时时间
            offset: 分页偏移量

        Returns:
            VectorSearchResponse: 检索结果
        """
        strategy = await self._get_strategy(provider, vector_db_name)

        # 如果提供了 query_text，先转换为向量
        if query_text:
            if not embedding_provider or not embedding_model:
                raise ValueError(
                    "使用 query_text 时必须提供 embedding_provider 和 embedding_model 参数"
                )
            logger.info(f"使用文本查询模式: text='{query_text[:50]}...', "
                       f"embedding={embedding_provider}/{embedding_model}")
            query_vector = await self._text_to_vector(
                text=query_text,
                provider=embedding_provider,
                model_name=embedding_model,
                dimension=dimension
            )

        # 验证 query_vector
        if not query_vector:
            raise ValueError("必须提供 query_vector 或 query_text 参数")

        # 构建搜索参数
        params = {}
        if metric_type:
            params["metric_type"] = metric_type
        if search_params:
            params.update(search_params)

        return strategy.similarity_search(
            collection_name=collection_name,
            query_vector=query_vector,
            top_k=top_k,
            expr=filter_expression,
            output_fields=output_fields,
            partition_names=partition_names,
            consistency_level=consistency_level,
            timeout=timeout,
            offset=offset,
            **params
        )
