"""
Rerank 策略基类
定义所有 Rerank 策略的通用接口和功能
"""

import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from .types import RerankResponse, RerankResult


def _count_tokens_approx(text: str, provider: str, model_name: str) -> int:
    """简单 token 估算（字符数 / 1.5），避免引入复杂依赖。"""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return max(1, int(len(text) / 1.5))


class BaseRerankStrategy(ABC):
    """
    Rerank 策略基类

    所有 Rerank 策略必须继承此类并实现 _rerank_impl 方法
    """

    # 默认分数范围（子类可以覆盖）
    SCORE_RANGE: Dict[str, float] = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        self.provider = provider
        self.model_name = model_name
        self.model_config = model_config
        self.logger = logging.getLogger(self.__class__.__name__)

    def _extract_content_from_result(self, result) -> str:
        """从检索结果中提取内容，支持多种字段来源。"""
        content = result.content if hasattr(result, 'content') else ""
        if content and content.strip():
            return content

        if hasattr(result, 'custom_fields') and isinstance(result.custom_fields, dict):
            content = result.custom_fields.get('text', '')
            if content and content.strip():
                return content

        if hasattr(result, 'metadata') and isinstance(result.metadata, dict):
            content = result.metadata.get('text', '')
            if content and content.strip():
                return content

        return ""

    @abstractmethod
    async def _rerank_impl(
        self,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Rerank 实现方法（子类必须实现）

        Returns:
            List[Dict]: 每个字典包含 index, score, provider_data
        """
        pass

    async def rerank(
        self,
        query: str,
        search_results: List[Any],
        top_n: Optional[int] = None
    ) -> RerankResponse:
        """对检索结果进行 Rerank"""
        start_time = time.time()
        query_tokens = 0
        rerank_tokens = 0

        documents = []
        for idx, result in enumerate(search_results):
            content = self._extract_content_from_result(result)
            if not content or not content.strip():
                self.logger.warning(
                    f"[Rerank] 文档 {idx} 内容为空！result.id={result.id}"
                )
                documents.append("")
            else:
                documents.append(content)

        if query:
            try:
                query_tokens = _count_tokens_approx(query, self.provider, self.model_name)
            except Exception:
                query_tokens = int(len(query) / 1.5)
        for doc in documents:
            if not doc:
                continue
            try:
                doc_tokens = _count_tokens_approx(doc, self.provider, self.model_name)
            except Exception:
                doc_tokens = int(len(doc) / 1.5)
            rerank_tokens += (query_tokens + doc_tokens)

        raw_results = await self._rerank_impl(query, documents, top_n)

        rerank_results = []
        for rank, raw in enumerate(raw_results, start=1):
            original_idx = raw["index"]
            original_result = search_results[original_idx]

            original_score = original_result.score
            original_raw_score = getattr(original_result, 'raw_score', original_score)
            rerank_score = raw["score"]
            score_delta = rerank_score - original_score
            rank_delta = (original_idx + 1) - rank

            provider_raw_data = raw.get("provider_data", {})
            provider_raw_data["rerank_score"] = rerank_score

            rerank_results.append(RerankResult(
                id=original_result.id,
                original_rank=original_idx + 1,
                original_score=original_score,
                original_raw_score=original_raw_score,
                content=self._extract_content_from_result(original_result),
                metadata=getattr(original_result, 'metadata', {}),
                custom_fields=getattr(original_result, 'custom_fields', {}),
                rerank_score=rerank_score,
                rerank_rank=rank,
                score_delta=score_delta,
                rank_delta=rank_delta,
                provider_raw_data=provider_raw_data
            ))

        execution_time = (time.time() - start_time) * 1000

        return RerankResponse(
            results=rerank_results,
            total=len(rerank_results),
            query=query,
            model_used=self.model_name,
            execution_time=execution_time,
            provider=self.provider,
            recall_count=len(search_results),
            rerank_count=len(rerank_results),
            rerank_tokens=rerank_tokens
        )

    def _normalize_score(self, raw_score: float) -> float:
        """将原始分数标准化到 [0, 1]"""
        min_score = self.SCORE_RANGE.get("min", 0.0)
        max_score = self.SCORE_RANGE.get("max", 1.0)

        if min_score == 0.0 and max_score == 1.0 and 0.0 <= raw_score <= 1.0:
            return raw_score

        if max_score == min_score:
            return 0.5

        normalized = (raw_score - min_score) / (max_score - min_score)
        return max(0.0, min(1.0, normalized))

    def _get_config_value(self, key: str, default: Any = None) -> Any:
        """从配置中获取参数值"""
        if key in self.model_config:
            return self.model_config[key]

        parameters = self.model_config.get("parameters", [])
        if isinstance(parameters, list):
            for param in parameters:
                if param.get("name") == key:
                    value = param.get("value")
                    if value is None or value == "":
                        value = param.get("default")
                    return value

        return default
