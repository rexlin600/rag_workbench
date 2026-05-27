"""
检索服务 — 编排 embed → search → rerank 全链路

NOTE: 此模块当前未被调用（dead code）。
      原先依赖 lite_platform 内部工厂类的旧 API；已全面迁移至 platform_client HTTP 方案。
      待业务需要时可基于 platform_client.search() 重新实现。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from lite_graphrag_app.schemas.configuration.dto.qa_config_sections_dto import RetrievalConfig
from lite_graphrag_app.schemas.internal.search_types import (
    SimilaritySearchRequest,
    VectorSearchResultItem,
)
from lite_graphrag_app.models.platform.embedding_model import EmbeddingModel
from lite_graphrag_app.models.platform.rerank_config import RerankConfig
from lite_graphrag_app.models.platform.vector_database import VectorDatabase

logger = logging.getLogger(__name__)

# 本地别名，与旧 VectorSearchResult 接口兼容（仅类型标注用）
VectorSearchResult = VectorSearchResultItem


def _rrf_merge(
    results_per_collection: List[List[VectorSearchResult]], rrf_k: int = 60
) -> List[VectorSearchResult]:
    """Reciprocal Rank Fusion 合并多个 collection 的检索结果。"""
    scores: Dict[str, float] = {}
    items: Dict[str, VectorSearchResult] = {}

    for results in results_per_collection:
        for rank, item in enumerate(results, start=1):
            key = str(item.id)
            scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank)
            if key not in items:
                items[key] = item

    return sorted(items.values(), key=lambda x: scores.get(str(x.id), 0.0), reverse=True)


class RetrievalService:
    """
    检索编排服务（待重新实现）

    原实现依赖 lite_platform 内部工厂，已不可用。
    请使用 lite_graphrag_app.services.platform_client.search() 替代。
    """

    def __init__(self, session: AsyncSession, config: RetrievalConfig):
        self._session = session
        self._config = config

    async def retrieve(
        self,
        question: str,
        collection_ids: List[str],
        collection_name_map: Optional[Dict[str, str]] = None,
    ) -> List[VectorSearchResult]:
        raise NotImplementedError(
            "RetrievalService 尚未迁移至 platform_client HTTP 方案，"
            "请直接使用 platform_client.search() 替代。"
        )
