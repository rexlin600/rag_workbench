"""智谱 WebSearch 策略（智谱 AI 联网搜索独立 API）

API 文档：https://docs.bigmodel.cn/cn/guide/tools/web-search
端点：POST https://open.bigmodel.cn/api/paas/v4/web_search
认证：Authorization: Bearer <api_key>
"""
import logging
from typing import List

import httpx

from rag_workbench.engine.websearch.base import AbstractWebSearchStrategy, WebSearchResult

logger = logging.getLogger(__name__)

ZHIPU_SEARCH_URL = "https://open.bigmodel.cn/api/paas/v4/web_search"


class ZhipuSearchStrategy(AbstractWebSearchStrategy):
    """智谱 AI 联网搜索策略（使用独立 web_search 接口，非 tool-call）"""

    async def search(self, query: str, max_results: int = 5) -> List[WebSearchResult]:
        api_key = getattr(self.config, "api_key", "")
        if not api_key:
            logger.warning("[Zhipu] api_key 未配置，跳过搜索")
            return []

        base_url = getattr(self.config, "base_url", None) or ZHIPU_SEARCH_URL
        parameters = getattr(self.config, "parameters", {}) or {}

        payload = {
            "search_query": query,
            "search_engine": parameters.get("search_engine", "search_std"),
            "count": max_results,
            "search_intent": False,
            "content_size": parameters.get("content_size", "medium"),
            "search_recency_filter": parameters.get("search_recency_filter", "noLimit"),
        }
        if parameters.get("search_domain_filter"):
            payload["search_domain_filter"] = parameters["search_domain_filter"]

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(base_url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.error("[Zhipu] 搜索失败: %s", e)
            return []

        results = []
        for item in data.get("search_result", [])[:max_results]:
            results.append(WebSearchResult(
                url=item.get("link", ""),
                title=item.get("title", ""),
                content=item.get("content", ""),
                score=1.0,
                published_date=item.get("publish_date"),
                source_name=item.get("media") or "Zhipu",
            ))
        return results
