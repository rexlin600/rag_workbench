"""Tavily WebSearch 策略（使用 httpx，不依赖 tavily-python SDK）"""
import logging
from typing import Any, List

import httpx

from rag_workbench.engine.websearch.base import AbstractWebSearchStrategy, WebSearchResult

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


class TavilySearchStrategy(AbstractWebSearchStrategy):
    """Tavily Search API 策略"""

    async def search(self, query: str, max_results: int = 5) -> List[WebSearchResult]:
        api_key = getattr(self.config, "api_key", "")
        if not api_key:
            logger.warning("[Tavily] api_key 未配置，跳过搜索")
            return []

        parameters = getattr(self.config, "parameters", {}) or {}
        payload = {
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": parameters.get("search_depth", "basic"),
            "include_answer": False,
            "include_raw_content": False,
        }
        if parameters.get("include_domains"):
            payload["include_domains"] = parameters["include_domains"]
        if parameters.get("exclude_domains"):
            payload["exclude_domains"] = parameters["exclude_domains"]

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(TAVILY_SEARCH_URL, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.error("[Tavily] 搜索失败: %s", e)
            return []

        results = []
        for item in data.get("results", []):
            results.append(WebSearchResult(
                url=item.get("url", ""),
                title=item.get("title", ""),
                content=item.get("content", ""),
                score=float(item.get("score", 1.0)),
                published_date=item.get("published_date"),
                source_name="Tavily",
            ))
        return results
