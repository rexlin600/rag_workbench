"""Rerank 能力服务：对纯文本列表进行独立重排序，不依赖向量检索结果。"""
from __future__ import annotations

import logging
import time
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.rerank_config import RerankConfig
from schemas.capability.rerank_resp import RerankInvokeResponse, RerankInvokeResult
from services.pipeline.engine.rerank.factory import RerankStrategyFactory
from utils.tokenizer_util import count_llm_tokens

logger = logging.getLogger(__name__)


class RerankCapabilityService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _load_config(self, provider: str, model_name: str) -> RerankConfig:
        stmt = select(RerankConfig).where(
            and_(
                RerankConfig.provider == provider,
                RerankConfig.model_name == model_name,
            )
        )
        cfg = (await self.session.execute(stmt)).scalar_one_or_none()
        if cfg is None:
            raise HTTPException(status_code=404, detail=f"RerankConfig {provider}/{model_name} 不存在")
        if not cfg.is_enabled:
            raise HTTPException(status_code=422, detail=f"RerankConfig {provider}/{model_name} 未启用")
        return cfg

    async def rerank(
        self,
        provider: str,
        model_name: str,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None,
    ) -> RerankInvokeResponse:
        cfg = await self._load_config(provider, model_name)

        model_config: dict = {}
        if isinstance(cfg.parameters, list):
            for param in cfg.parameters:
                name = param.get("name")
                value = param.get("value")
                if value is None or value == "":
                    value = param.get("default")
                if name:
                    model_config[name] = value
        elif isinstance(cfg.parameters, dict):
            model_config = cfg.parameters
        if cfg.base_url:
            model_config["base_url"] = cfg.base_url

        strategy = RerankStrategyFactory.create(provider, model_name, model_config)

        try:
            query_tokens = count_llm_tokens(query, provider, model_name)
        except Exception:
            query_tokens = int(len(query) / 1.5)

        rerank_tokens = 0
        for doc in documents:
            try:
                rerank_tokens += query_tokens + count_llm_tokens(doc, provider, model_name)
            except Exception:
                rerank_tokens += query_tokens + int(len(doc) / 1.5)

        start = time.time()
        try:
            raw_results = await strategy._rerank_impl(query, documents, top_n)
        except Exception as exc:
            logger.error("[RerankCapability] provider=%s model=%s 错误=%s", provider, model_name, exc)
            raise HTTPException(status_code=500, detail=str(exc))
        elapsed_ms = (time.time() - start) * 1000

        results = [
            RerankInvokeResult(
                index=r["index"],
                score=r["score"],
                document=documents[r["index"]],
            )
            for r in raw_results
        ]
        return RerankInvokeResponse(
            results=results,
            total=len(results),
            rerank_tokens=rerank_tokens,
            execution_time_ms=round(elapsed_ms, 1),
        )
