"""
向量相似度检索服务层
提供向量相似度检索功能，支持可选的 Rerank 重排序
"""
from __future__ import annotations

from typing import Optional, List, Union, TYPE_CHECKING
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.vector_database import VectorDatabase
from src.models.embedding_model import EmbeddingModel
from src.services.workflow.store.strategies.base import (
    VectorDataQueryResult,
    VectorSearchResponse,
    VectorSearchResult,
)
from src.services.workflow.store.factory.factory import VectorStoreStrategyFactory
from src.services.workflow.embedding.factory import EmbeddingStrategyFactory
from src.utils.tokenizer_utils import count_tokens, truncate_by_tokens
from src.core.logging import setup_logger

# 仅在类型检查时导入 Rerank 相关模块，避免运行时导入
if TYPE_CHECKING:
    from src.models.rerank_config import RerankConfig
    from src.schemas.document.rerank import RerankResponse

logger = setup_logger(__name__)


class SimilaritySearchService:
    """向量相似度检索服务层"""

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
        """获取嵌入模型配置"""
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

        @deprecated 此方法已废弃，现在直接使用原始分数，不再进行标准化转换
        """
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"

        if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        if vector_db_name == "DashVector" and metric_type_upper == "COSINE":
            return max(0.0, min(1.0, 1 - (raw_score / 2)))

        if metric_type_upper == "L2":
            return max(0.0, 1 - (raw_score / self.MAX_L2_DISTANCE))

        if metric_type_upper == "IP":
            return max(0.0, min(1.0, (raw_score + 1) / 2))

        return max(0.0, min(1.0, raw_score))

    def _check_threshold_pass(
        self,
        raw_score: float,
        threshold: float,
        threshold_type: str,
        metric_type: str,
        vector_db_name: str
    ) -> bool:
        """
        检查原始分数是否通过阈值过滤

        不同数据库和度量类型的分数含义不同，需要分别处理：
        - Milvus COSINE: [-1, 1]，越大越相似
        - DashVector COSINE: [0, 2]，越小越相似
        - L2: [0, +∞)，越小越相似
        - IP: [-∞, +∞]，越大越相似

        Args:
            raw_score: 原始分数
            threshold: 阈值
            threshold_type: 阈值类型
            metric_type: 度量类型
            vector_db_name: 向量数据库名称

        Returns:
            bool: 是否通过阈值
        """
        metric_type_upper = metric_type.upper() if metric_type else "COSINE"

        if threshold_type == "similarity":
            # 相似度模式：只保留"相似度高"的结果
            if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
                # Milvus COSINE: [-1, 1]，值越大越相似
                # 阈值 [0, 1]，需要将阈值映射到原始分数范围
                # threshold 0.7 → 原始分数 0.4
                # 公式: threshold * 2 - 1
                min_threshold = threshold * 2 - 1
                return raw_score >= min_threshold
            elif vector_db_name == "DashVector" and metric_type_upper == "COSINE":
                # DashVector COSINE: [0, 2]，值越小越相似
                # 阈值 [0, 1]，需要将阈值映射到原始分数范围
                # threshold 0.7 → 原始分数 0.6
                # 公式: (1 - threshold) * 2
                max_threshold = (1 - threshold) * 2
                return raw_score <= max_threshold
            elif metric_type_upper == "L2":
                # L2: [0, +∞)，越小越相似
                # 阈值 [0, 1]，使用固定的最大距离值进行判断
                return raw_score <= (threshold * self.MAX_L2_DISTANCE)
            elif metric_type_upper == "IP":
                # IP: [-∞, +∞]，越大越相似
                # 阈值 [0, 1]，假设 IP 值已经映射到 [0, 1] 范围
                return raw_score >= threshold
            else:
                # 默认情况：分数已经在 [0, 1] 范围
                return raw_score >= threshold
        else:  # distance 模式
            # 距离模式：只保留"距离小"的结果
            if vector_db_name == "Milvus" and metric_type_upper == "COSINE":
                # Milvus COSINE: [-1, 1]，值越小越接近（距离）
                # 阈值 [0, 1]，需要将阈值映射到原始分数范围
                # threshold 0.3 → 原始分数 0.4
                # 公式: threshold * 2 - 1
                max_threshold = threshold * 2 - 1
                return raw_score <= max_threshold
            elif vector_db_name == "DashVector" and metric_type_upper == "COSINE":
                # DashVector COSINE: [0, 2]，值越大越接近（距离）
                # 阈值 [0, 1]，需要将阈值映射到原始分数范围
                # threshold 0.3 → 原始分数 0.4
                # 公式: (1 - threshold) * 2
                min_threshold = (1 - threshold) * 2
                return raw_score >= min_threshold
            elif metric_type_upper == "L2":
                # L2: [0, +∞)，值越大越接近（距离）
                # 阈值 [0, 1]，使用固定的最大距离值进行判断
                return raw_score <= (threshold * self.MAX_L2_DISTANCE)
            elif metric_type_upper == "IP":
                # IP: [-∞, +∞]，值越小越接近（距离）
                # 阈值 [0, 1]，假设 IP 值已经映射到 [0, 1] 范围
                return raw_score <= threshold
            else:
                # 默认情况：分数已经在 [0, 1] 范围
                return raw_score <= threshold

        return False

    async def _text_to_vector(
        self,
        text: str,
        provider: str,
        model_name: str,
        dimension: Optional[int] = None
    ) -> List[float]:
        """将文本转换为向量"""
        embedding_model = await self._get_embedding_model(provider, model_name)

        if dimension is None:
            if not embedding_model.dimensions:
                raise ValueError(f"嵌入模型 {provider}/{model_name} 未配置支持的维度列表")
            dimension = embedding_model.dimensions[0]
            logger.info(f"未指定维度，使用模型默认维度: {dimension}")
        elif dimension not in embedding_model.dimensions:
            raise ValueError(
                f"维度 {dimension} 不在模型支持的维度列表 {embedding_model.dimensions} 中"
            )

        model_config = {
            "dimensions": embedding_model.dimensions,
            "is_local": embedding_model.is_local,
            "max_input_length": embedding_model.max_input_length,
            "tokenizer_path": embedding_model.tokenizer_path,
        }
        embedding_strategy = EmbeddingStrategyFactory.create(
            provider=provider,
            model_name=model_name,
            model_config=model_config,
        )

        text_to_embed = text
        if embedding_model.max_input_length and embedding_model.tokenizer_path:
            token_count = count_tokens(text, embedding_model.tokenizer_path)
            if token_count > embedding_model.max_input_length:
                logger.warning(
                    f"文本 {token_count} tokens 超过最大输入长度 {embedding_model.max_input_length}，将截断"
                )
                text_to_embed = truncate_by_tokens(text, embedding_model.max_input_length, embedding_model.tokenizer_path)

        logger.info(f"开始生成向量嵌入: provider={provider}, model={model_name}, dimension={dimension}")
        vector = embedding_strategy.embed(text_to_embed, dimension)
        logger.info(f"向量嵌入完成: 维度={len(vector)}")

        return vector

    async def _get_rerank_config(self, provider: str, model_name: str):
        """
        获取 Rerank 模型配置

        注意：此方法仅在启用 Rerank 时调用，因此 Rerank 相关的导入放在方法内部
        """
        # 延迟导入 Rerank 相关模块，只在启用 Rerank 时才加载
        from src.models.rerank_config import RerankConfig

        logger.info(f"查询 Rerank 配置: provider='{provider}', model_name='{model_name}'")

        stmt = select(RerankConfig).where(
            and_(
                RerankConfig.provider == provider,
                RerankConfig.model_name == model_name
            )
        )
        result = await self.session.execute(stmt)
        rerank_config = result.scalar_one_or_none()

        if not rerank_config:
            all_stmt = select(RerankConfig).where(RerankConfig.provider == provider)
            all_result = await self.session.execute(all_stmt)
            all_configs = all_result.scalars().all()
            available_models = [c.model_name for c in all_configs]
            raise ValueError(
                f"未找到 Rerank 模型配置: provider='{provider}', model_name='{model_name}'. "
                f"该 provider 下可用的模型: {available_models if available_models else '(无)'}"
            )

        if not rerank_config.is_enabled:
            raise ValueError(f"Rerank 模型 {provider}/{model_name} 未启用")

        logger.info(f"找到 Rerank 配置: {rerank_config.provider_display_name} - {rerank_config.model_display_name}")
        return rerank_config

    async def search(
        self,
        provider: str,
        vector_db_name: str,
        collection_name: str,
        query_text: str = "",
        # 嵌入模型配置
        embedding_provider: str = "",
        embedding_model: str = "",
        dimension: Optional[int] = None,
        # 向量检索参数
        top_k: int = 10,
        filter_expression: Optional[str] = None,
        metric_type: Optional[str] = None,
        search_params: Optional[dict] = None,
        output_fields: Optional[list] = None,
        partition_names: Optional[list] = None,
        consistency_level: Optional[str] = None,
        timeout: Optional[float] = None,
        offset: Optional[int] = None,
        # 应用层阈值过滤参数
        threshold: Optional[float] = None,
        threshold_type: Optional[str] = "similarity",
        # Rerank 配置（可选，如果提供则启用 Rerank）
        rerank_provider: Optional[str] = None,
        rerank_model: Optional[str] = None,
        recall_top_k: Optional[int] = None,
        rerank_top_n: Optional[int] = None,
        rerank_threshold: Optional[float] = None,
        # 内部使用：直接提供查询向量（用于 vector 或 entity_id 查询模式）
        provided_query_vector: Optional[List[float]] = None,
    ) -> Union[VectorSearchResponse, RerankResponse]:
        """
        向量相似度检索（支持可选的 Rerank）

        Args:
            provider: 向量数据库提供商
            vector_db_name: 向量数据库名称
            collection_name: 集合名称
            query_text: 查询文本
            embedding_provider: 嵌入模型供应商
            embedding_model: 嵌入模型名称
            dimension: 向量维度
            top_k: 返回最相似的结果数量（不使用 Rerank 时有效）
            filter_expression: 过滤表达式
            metric_type: 度量类型
            search_params: 额外的搜索参数
            output_fields: 输出字段列表
            partition_names: 分区名称列表
            consistency_level: 一致性级别
            timeout: 超时时间
            offset: 分页偏移量
            threshold: 相似度阈值 (0-1)，应用于向量检索分数
            threshold_type: 阈值类型：similarity(相似度) 或 distance(距离)
            rerank_provider: Rerank 模型供应商（可选，提供时启用 Rerank）
            rerank_model: Rerank 模型名称（可选，提供时启用 Rerank）
            recall_top_k: 召回数量（使用 Rerank 时有效）
            rerank_top_n: Rerank 后返回的数量（使用 Rerank 时有效）
            rerank_threshold: Rerank 相似度阈值 (0-1)，应用于 Rerank 分数

        Returns:
            VectorSearchResponse 或 RerankResponse
        """
        # 判断是否启用 Rerank
        enable_rerank = rerank_provider is not None and rerank_model is not None

        # 确定向量检索的召回数量
        if enable_rerank:
            recall_count = recall_top_k or 50
            if top_k != 10:
                logger.warning(f"启用 Rerank 时，top_k 参数将被忽略，使用 recall_top_k={recall_count}")
        else:
            recall_count = top_k

        logger.info(
            f"开始向量检索: vector_db={vector_db_name}, collection={collection_name}, "
            f"recall_count={recall_count}, enable_rerank={enable_rerank}"
        )

        # Step 1: 执行向量相似度检索（召回）
        strategy = await self._get_strategy(provider, vector_db_name)

        # 确定查询向量
        # 如果直接提供了 provided_query_vector，使用它；否则将文本转换为向量
        query_vector: List[float]
        if provided_query_vector is not None:
            query_vector = provided_query_vector
        elif query_text and embedding_provider and embedding_model:
            query_vector = await self._text_to_vector(
                text=query_text,
                provider=embedding_provider,
                model_name=embedding_model,
                dimension=dimension
            )
        else:
            raise ValueError("必须提供 provided_query_vector 或 (query_text + embedding_provider + embedding_model)")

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
            top_k=recall_count,
            expr=filter_expression,
            output_fields=output_fields,
            partition_names=partition_names,
            consistency_level=consistency_level,
            timeout=timeout,
            offset=offset,
            **params
        )

        # 获取实际的度量类型
        actual_metric_type = metric_type or "COSINE"

        # 在响应中添加度量类型和数据库名称信息
        raw_response.metric_type = actual_metric_type
        raw_response.vector_db_name = vector_db_name

        # 应用阈值过滤（使用原始分数）
        # 注意：不同度量类型的分数含义和范围不同
        filtered_results = []
        for idx, result in enumerate(raw_response.results):
            raw_score = result.score

            # 保存原始分数
            result.raw_score = raw_score

            # 阈值过滤逻辑（使用原始分数）
            if threshold is not None:
                is_passed = self._check_threshold_pass(
                    raw_score=raw_score,
                    threshold=threshold,
                    threshold_type=threshold_type,
                    metric_type=actual_metric_type,
                    vector_db_name=vector_db_name
                )
                if not is_passed:
                    continue

            # 保留原始分数，不进行标准化
            result.score = raw_score
            filtered_results.append(result)

        # 更新结果列表
        raw_response.results = filtered_results
        raw_response.total = len(filtered_results)

        logger.info(f"向量检索完成: 召回 {len(filtered_results)} 个文档")

        # 如果没有启用 Rerank，直接返回向量检索结果
        if not enable_rerank:
            return raw_response

        # ========== 以下代码仅在启用 Rerank 时执行 ==========
        # 延迟导入 Rerank 相关模块，只在启用 Rerank 时才加载
        from src.services.workflow.rerank.factory import RerankStrategyFactory
        from src.schemas.document.rerank import RerankResponse

        # 优化：如果过滤后没有结果，直接返回空 Rerank 响应
        if len(filtered_results) == 0:
            logger.info("向量检索过滤后无结果，跳过 Rerank，直接返回空结果")
            return RerankResponse(
                results=[],
                total=0,
                query=query_text,
                model_used=rerank_model,
                execution_time=0.0,
                provider=rerank_provider,
                recall_count=0,
                rerank_count=0,
                metric_type=actual_metric_type,
                vector_db_name=vector_db_name
            )

        # Step 2: 启用 Rerank，获取 Rerank 模型配置
        logger.info(f"获取 Rerank 模型配置: provider={rerank_provider}, model={rerank_model}")
        rerank_config = await self._get_rerank_config(rerank_provider, rerank_model)
        logger.info(f"Rerank 模型配置获取成功: {rerank_config.model_name}")

        # 转换 parameters 列表为字典
        model_config = {}
        if isinstance(rerank_config.parameters, list):
            for param in rerank_config.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    model_config[name] = value
        else:
            model_config = rerank_config.parameters

        if rerank_config.base_url:
            model_config["base_url"] = rerank_config.base_url

        logger.info(f"Rerank 模型配置构建完成，参数: {list(model_config.keys())}")

        # Step 3: 获取 Rerank 策略实例
        logger.info(f"创建 Rerank 策略: provider={rerank_provider}, model={rerank_model}")
        rerank_strategy = RerankStrategyFactory.create(
            rerank_provider,
            rerank_model,
            model_config
        )
        logger.info(f"Rerank 策略创建成功: {type(rerank_strategy).__name__}")

        # Step 4: 执行 Rerank
        logger.info(f"开始执行 Rerank: query长度={len(query_text)}, 文档数={len(filtered_results)}, top_n={rerank_top_n}")
        logger.info(f"Rerank 阈值配置: rerank_threshold={rerank_threshold}")
        rerank_response = await rerank_strategy.rerank(
            query=query_text,
            search_results=filtered_results,
            top_n=rerank_top_n
        )

        logger.info(
            f"Rerank 完成: 输入 {len(filtered_results)} 个文档, "
            f"返回 {rerank_response.total} 个文档, "
            f"耗时 {rerank_response.execution_time:.2f}ms"
        )

        # 打印 Rerank 结果的分数分布（用于调试）
        if rerank_response.results:
            scores = [r.rerank_score for r in rerank_response.results]
            logger.info(f"Rerank 分数分布: min={min(scores):.10f}, max={max(scores):.10f}, avg={sum(scores)/len(scores):.10f}")

        # 应用 Rerank 阈值过滤（如果指定）
        if rerank_threshold is not None:
            logger.info(f"应用 Rerank 阈值过滤: threshold={rerank_threshold}")
            filtered_rerank_results = []
            for result in rerank_response.results:
                # Rerank 分数是相似度分数，范围 [0, 1]，越大越好
                if result.rerank_score >= rerank_threshold:
                    filtered_rerank_results.append(result)
                else:
                    logger.info(
                        f"Rerank 结果被阈值过滤: id={result.id}, "
                        f"rerank_score={result.rerank_score:.10f}, threshold={rerank_threshold}"
                    )

            # 更新结果列表和重新计算排名
            for rank, result in enumerate(filtered_rerank_results, start=1):
                result.rerank_rank = rank

            rerank_response.results = filtered_rerank_results
            rerank_response.total = len(filtered_rerank_results)
            rerank_response.rerank_count = len(filtered_rerank_results)

            logger.info(f"Rerank 阈值过滤完成: 保留 {len(filtered_rerank_results)} 个结果")

        # 在 Rerank 响应中添加度量类型和数据库名称信息
        rerank_response.metric_type = actual_metric_type
        rerank_response.vector_db_name = vector_db_name

        return rerank_response
