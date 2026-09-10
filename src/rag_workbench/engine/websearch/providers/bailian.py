"""阿里云百炼 WebSearch 策略（阿里云 IQS 信息查询服务）

API 文档：https://help.aliyun.com/zh/model-studio/web-search
        https://help.aliyun.com/document_detail/2871439.html
端点：GET https://cloud-iqs.aliyuncs.com/search/genericSearch
认证：X-API-Key: <api_key>（IQS 通小 API Key，在阿里云百炼控制台获取）
"""
import logging
from typing import List

import httpx

from rag_workbench.engine.websearch.base import AbstractWebSearchStrategy, WebSearchResult

logger = logging.getLogger(__name__)

BAILIAN_SEARCH_URL = "https://cloud-iqs.aliyuncs.com/search/genericSearch"

# timeRange 合法值（接口大小写敏感）
_VALID_TIME_RANGES = {"NoLimit", "Month", "Week", "Day"}


class BailianSearchStrategy(AbstractWebSearchStrategy):
    """阿里云百炼联网搜索策略（IQS 通用搜索 HTTP API）"""

    async def search(self, query: str, max_results: int = 5) -> List[WebSearchResult]:
        api_key = getattr(self.config, "api_key", "")
        if not api_key:
            logger.warning("[Bailian] api_key 未配置，跳过搜索")
            return []

        base_url = getattr(self.config, "base_url", None) or BAILIAN_SEARCH_URL
        parameters = getattr(self.config, "parameters", {}) or {}

        time_range = parameters.get("timeRange", "NoLimit")
        if time_range not in _VALID_TIME_RANGES:
            logger.warning("[Bailian] 无效 timeRange=%s，回退到 NoLimit", time_range)
            time_range = "NoLimit"

        params: dict = {"query": query, "timeRange": time_range}

        headers = {
            "X-API-Key": api_key,
            "Accept": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(base_url, params=params, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.error("[Bailian] 搜索失败: %s", e)
            return []

        results = []
        # IQS 响应顶层可能在 data.requestId / data.pageItems，或直接在 data
        page_items = data.get("pageItems") or []
        for item in page_items[:max_results]:
            content = item.get("mainText") or item.get("snippet") or ""
            results.append(WebSearchResult(
                url=item.get("link", ""),
                title=item.get("title", ""),
                content=content,
                score=1.0,
                published_date=item.get("publishTime"),
                source_name="Bailian",
            ))
        return results
