"""
向量数据管理服务层
提供向量数据的查询、详情、删除功能
"""
from typing import Optional
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.vector_database import VectorDatabase
from src.services.workflow.store.strategies.base import (
    VectorDataQueryResult,
    VectorDataListResponse,
    VectorSearchResponse,
    VectorSearchResult
)
from src.services.workflow.store.factory.factory import VectorStoreStrategyFactory
from src.core.logger import setup_logger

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
        query_vector: list,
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
        """向量相似度检索"""
        strategy = await self._get_strategy(provider, vector_db_name)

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
