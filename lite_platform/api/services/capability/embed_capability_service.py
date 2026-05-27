"""Embedding 能力服务：根据 provider/model_name 对文本列表计算向量。"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.embedding_model import EmbeddingModel
from services.pipeline.engine.embed.factory import EmbeddingStrategyFactory

logger = logging.getLogger(__name__)


class EmbedCapabilityService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _load_model(self, provider: str, model_name: str) -> EmbeddingModel:
        stmt = select(EmbeddingModel).where(
            and_(
                EmbeddingModel.provider == provider,
                EmbeddingModel.model_name == model_name,
            )
        )
        model = (await self.session.execute(stmt)).scalar_one_or_none()
        if model is None:
            raise HTTPException(status_code=404, detail=f"EmbeddingModel {provider}/{model_name} 不存在")
        if not model.is_enabled:
            raise HTTPException(status_code=422, detail=f"EmbeddingModel {provider}/{model_name} 未启用")
        return model

    async def embed(
        self,
        provider: str,
        model_name: str,
        texts: List[str],
        dimension: Optional[int] = None,
    ) -> List[List[float]]:
        model = await self._load_model(provider, model_name)

        if dimension is None:
            if not model.dimensions:
                raise HTTPException(status_code=422, detail=f"EmbeddingModel {provider}/{model_name} 未配置维度")
            dimension = model.dimensions[0]
        elif dimension not in model.dimensions:
            raise HTTPException(
                status_code=422,
                detail=f"维度 {dimension} 不在模型支持的维度列表 {model.dimensions} 中",
            )

        model_config = {
            "dimensions": model.dimensions,
            "is_local": model.is_local,
            "max_input_length": model.max_input_length,
            "tokenizer_path": model.tokenizer_path,
        }
        strategy = await asyncio.to_thread(
            EmbeddingStrategyFactory.create, provider, model_name, model_config
        )
        _dim = dimension
        timeout = float(os.getenv("EMBEDDING_TIMEOUT", "60"))
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(strategy.embed_batch, texts, _dim),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            raise HTTPException(status_code=504, detail=f"Embedding 超时（>{timeout}s）")
        except Exception as exc:
            logger.error("[EmbedCapability] provider=%s model=%s 错误=%s", provider, model_name, exc)
            raise HTTPException(status_code=500, detail=str(exc))
        return result
