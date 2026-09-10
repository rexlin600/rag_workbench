"""Bing WebSearch 策略（Azure Cognitive Services Bing Search v7）"""
import logging
from typing import List

import httpx

from rag_workbench.engine.websearch.base import AbstractWebSearchStrategy, WebSearchResult

logger = logging.getLogger(__name__)

BING_SEARCH_URL = "https://api.bing.microsoft.com/v7.0/search"


class BingSearchStrategy(AbstractWebSearchStrategy):
    """Microsoft Bing Search 策略"""

    async def search(self, query: str, max_results: int = 5) -> List[WebSearchResult]:
        api_key = getattr(self.config, "api_key", "")
        if not api_key:
            logger.warning("[Bing] api_key 未配置，跳过搜索")
            return []

        base_url = getattr(self.config, "base_url", None) or BING_SEARCH_URL
        parameters = getattr(self.config, "parameters", {}) or {}
        params = {
            "q": query,
            "count": max_results,
            "mkt": parameters.get("mkt", "zh-CN"),
        }
        headers = {"Ocp-Apim-Subscription-Key": api_key}

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(base_url, params=params, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.error("[Bing] 搜索失败: %s", e)
            return []

        results = []
        for item in data.get("webPages", {}).get("value", [])[:max_results]:
            results.append(WebSearchResult(
                url=item.get("url", ""),
                title=item.get("name", ""),
                content=item.get("snippet", ""),
                score=1.0,
                published_date=item.get("dateLastCrawled"),
                source_name="Bing",
            ))
        return results
