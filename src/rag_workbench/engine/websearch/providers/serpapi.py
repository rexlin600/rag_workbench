"""SerpAPI WebSearch 策略（使用 httpx）"""
import logging
from typing import List

import httpx

from rag_workbench.engine.websearch.base import AbstractWebSearchStrategy, WebSearchResult

logger = logging.getLogger(__name__)

SERPAPI_URL = "https://serpapi.com/search"


class SerpAPISearchStrategy(AbstractWebSearchStrategy):
    """SerpAPI Search 策略"""

    async def search(self, query: str, max_results: int = 5) -> List[WebSearchResult]:
        api_key = getattr(self.config, "api_key", "")
        if not api_key:
            logger.warning("[SerpAPI] api_key 未配置，跳过搜索")
            return []

        parameters = getattr(self.config, "parameters", {}) or {}
        params = {
            "api_key": api_key,
            "q": query,
            "num": max_results,
            "engine": parameters.get("engine", "google"),
            "hl": parameters.get("hl", "zh-cn"),
            "gl": parameters.get("gl", "cn"),
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(SERPAPI_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.error("[SerpAPI] 搜索失败: %s", e)
            return []

        results = []
        for item in data.get("organic_results", [])[:max_results]:
            results.append(WebSearchResult(
                url=item.get("link", ""),
                title=item.get("title", ""),
                content=item.get("snippet", ""),
                score=1.0,
                published_date=item.get("date"),
                source_name="SerpAPI",
            ))
        return results
