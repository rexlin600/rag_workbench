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

    # L2 距离归一化的最大距离值（可配置）
    MAX_L2_DISTANCE = 10.0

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

    def _standardize_score(
        self,
        raw_score: float,
        metric_type: str,
        vector_db_name: str
    ) -> float:
        """
        将原始分数标准化为 [0, 1] 范围的相似度

        不同向量数据库和度量类型的分数含义不同：
        - Milvus COSINE: 范围 [-1, 1]，值越大越相似
        - DashVector COSINE: 范围 [0, 2]，值越小越相似
        - L2: 范围 [0, +∞)，值越小越相似
        - IP: 范围 (-∞, +∞)，值越大越相似

        Args:
            raw_score: 原始分数
            metric_type: 度量类型 (L2, IP, COSINE, COSINE lowercase 等)
            vector_db_name: 向量数据库名称 (Milvus, DashVector)

        Returns:
            float: 标准化后的相似度 (0-1，越大越相似)
        """
        # 标准化度量类型（处理大小写）
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"

        # Milvus 的 COSINE 距离需要特殊处理
        if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
            # Milvus COSINE 范围 [-1, 1]，值越大越相似
            # 转换为 [0, 1] 的相似度：(score + 1) / 2
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        # DashVector 的 COSINE 距离
        if vector_db_name == "DashVector" and metric_type_upper == "COSINE":
            # DashVector COSINE 范围 [0, 2]，值越小越相似
            # 转换为 [0, 1] 的相似度：1 - (score / 2)
            return max(0.0, min(1.0, 1 - (raw_score / 2)))

        # L2 距离（越小越相似）
        if metric_type_upper == "L2":
            # 使用预定义的最大距离值进行归一化
            return max(0.0, 1 - (raw_score / self.MAX_L2_DISTANCE))

        # IP 内积（越大越相似）
        if metric_type_upper == "IP":
            # 对于已归一化的向量，IP 值范围通常在 [-1, 1]
            # 使用简单的映射：(score + 1) / 2
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        # 默认情况：假设已经是相似度，限制在 [0, 1] 范围内
        return max(0.0, min(1.0, raw_score))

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
        offset: Optional[int] = None,
        # 应用层阈值过滤参数
        threshold: Optional[float] = None,
        threshold_type: Optional[str] = "similarity"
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
            threshold: 相似度阈值 (0-1)，只返回相似度 >= threshold 的结果
            threshold_type: 阈值类型，similarity(相似度) 或 distance(距离)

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

        # 获取原始搜索结果
        raw_response = strategy.similarity_search(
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

        # 获取实际的度量类型（无论是否设置阈值都需要）
        actual_metric_type = metric_type or "COSINE"

        # 如果没有设置阈值，返回所有结果，但需要标准化分数用于前端显示
        if threshold is None:
            logger.info("未设置阈值，返回所有结果（分数已标准化）")
            # 标准化所有结果的分数
            for result in raw_response.results:
                # 保存原始分数
                result.raw_score = result.score
                # 标准化分数
                result.score = self._standardize_score(
                    raw_score=result.score,
                    metric_type=actual_metric_type,
                    vector_db_name=vector_db_name
                )
            return raw_response

        # 应用层阈值过滤
        logger.info(f"应用阈值过滤: threshold={threshold}, threshold_type={threshold_type}")
        logger.info(f"向量数据库: {vector_db_name}, 度量类型: {metric_type}")
        logger.info(f"原始结果数量: {len(raw_response.results)}")
        logger.info(f"实际使用的度量类型: {actual_metric_type}")

        # 过滤结果并标准化分数
        filtered_results = []
        for idx, result in enumerate(raw_response.results):
            # 先保存原始分数
            raw_score = result.score
            result.raw_score = raw_score

            # 标准化分数为 [0, 1] 的相似度
            standardized_score = self._standardize_score(
                raw_score=raw_score,
                metric_type=actual_metric_type,
                vector_db_name=vector_db_name
            )

            # 根据 threshold_type 决定过滤逻辑
            if threshold_type == "similarity":
                # 相似度模式：只保留相似度 >= threshold 的结果
                is_passed = standardized_score >= threshold
                logger.info(f"结果 {idx+1}: raw_score={raw_score:.4f}, standardized_score={standardized_score:.4f}, threshold={threshold}, passed={is_passed}")
                if is_passed:
                    # 用标准化分数替换原始分数，供前端显示
                    result.score = standardized_score
                    filtered_results.append(result)
            else:  # distance 模式
                # 距离模式：只保留标准化距离 <= threshold 的结果
                is_passed = standardized_score <= threshold
                logger.info(f"结果 {idx+1}: raw_score={raw_score:.4f}, standardized_score={standardized_score:.4f}, threshold={threshold}, passed={is_passed}")
                if is_passed:
                    # 用标准化分数替换原始分数，供前端显示
                    result.score = standardized_score
                    filtered_results.append(result)

        logger.info(f"过滤后结果数量: {len(filtered_results)}")

        # 返回过滤后的结果
        return VectorSearchResponse(
            results=filtered_results,
            total=len(filtered_results),
            query_vector=raw_response.query_vector
        )
