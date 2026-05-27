"""
检索服务 — 编排 embed → search → rerank 全链路

从 lite_model_layer 获取 EmbeddingFactory / RerankFactory，
从 lite_knowledge_layer 获取 SearchService，统一对外暴露 retrieve() 接口。
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from lite_platform.services.embedding.factory import EmbeddingStrategyFactory as EmbeddingFactory
from lite_platform.services.rerank.factory import RerankStrategyFactory as RerankFactory
from lite_platform.models.embedding_model import EmbeddingModel
from lite_platform.models.rerank_config import RerankConfig
from lite_platform.services.datahub.search.search_service import SimilaritySearchService
from lite_platform.models.vector_database import VectorDatabase
from lite_platform.services.datahub.engine.vector_store.base import VectorSearchResult
from lite_graphrag_app.schemas.configuration.dto.qa_config_sections_dto import RetrievalConfig

logger = logging.getLogger(__name__)


def _rrf_merge(results_per_collection: List[List[VectorSearchResult]], rrf_k: int = 60) -> List[VectorSearchResult]:
    """Reciprocal Rank Fusion 合并多个 collection 的检索结果。"""
    scores: Dict[str, float] = {}
    items: Dict[str, VectorSearchResult] = {}

    for results in results_per_collection:
        for rank, item in enumerate(results, start=1):
            key = item.id or item.doc_id or str(rank)
            scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank)
            if key not in items:
                items[key] = item

    merged = sorted(items.values(), key=lambda x: scores.get(x.id or x.doc_id or "", 0.0), reverse=True)
    return merged


class RetrievalService:
    """
    检索编排服务

    职责：
    1. 从 DB 加载 EmbeddingModel / VectorDatabase / RerankConfig
    2. 构造 embed_fn，创建 SimilaritySearchService
    3. 按 collection_ids 依次检索，多 collection 时 RRF 合并
    4. 可选 Rerank
    5. 截取 top_k 返回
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
        """
        执行检索。

        Args:
            question: 当前问题（已重写）
            collection_ids: 目标 collection ID 列表
            collection_name_map: collection_id → collection_name 映射（可选）

        Returns:
            最终检索结果列表，已截取到 top_k
        """
        config = self._config

        emb_model = await self._session.get(EmbeddingModel, config.embedding_model_id)
        if emb_model is None:
            raise ValueError(f"EmbeddingModel {config.embedding_model_id} 不存在")

        embed_fn = EmbeddingFactory.create(emb_model).embed_documents

        vector_db = await self._session.get(VectorDatabase, config.vector_db_id)
        if vector_db is None:
            raise ValueError(f"VectorDatabase {config.vector_db_id} 不存在")

        search_svc = SimilaritySearchService(
            vector_db_config=vector_db.to_config(),
            embed_fn=embed_fn,
        )

        mode = "hybrid" if getattr(config, "enable_bm25", False) else "semantic"
        results_per_collection: List[List[VectorSearchResult]] = []

        for cid in collection_ids:
            coll_name = (collection_name_map or {}).get(cid, cid)
            hits = await search_svc.search(
                query=question,
                collection_name=coll_name,
                top_k=config.retrieve_n,
                mode=mode,
                similarity_threshold=config.similarity_threshold,
            )
            results_per_collection.append(hits)

        if len(results_per_collection) > 1:
            merged = _rrf_merge(results_per_collection)
        elif results_per_collection:
            merged = results_per_collection[0]
        else:
            return []

        if getattr(config, "enable_rerank", False) and getattr(config, "rerank_config_id", None):
            rerank_cfg = await self._session.get(RerankConfig, config.rerank_config_id)
            if rerank_cfg:
                reranker = RerankFactory.create(rerank_cfg)
                rerank_top_n = getattr(config, "rerank_top_n", config.top_k)
                merged = await reranker.rerank(question, merged, rerank_top_n)

        return merged[: config.top_k]
