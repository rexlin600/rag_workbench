"""
阿里云 DashScope Rerank 策略
实现阿里云的重排序功能
"""

import os
from typing import Any

import httpx

from foundation.engine.provider.adapters.rerank.base import BaseRerankStrategy


class AlibabaRerankStrategy(BaseRerankStrategy):
    """
    阿里云 DashScope Rerank 策略

    文档: https://help.aliyun.com/zh/dashscope/developer-reference/rerank-api
    """

    # 阿里云 Rerank API 返回的分数范围
    SCORE_RANGE = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # R2 决策 #12：凭据优先链（credential_id → api_key_cipher → api_key_env
        # → provider 默认 DASHSCOPE_API_KEY）；保留旧 ALIBABA_* 环境变量兜底
        from foundation.engine.provider.credentials import resolve_runtime_api_key

        api_key = resolve_runtime_api_key({"provider": "alibaba", **(model_config or {})})
        if not api_key:
            api_key = (
                os.getenv("ALIBABA_RERANK_API_KEY")
                or os.getenv("ALIBABA_API_KEY")
            )

        if not api_key:
            raise ValueError(
                "阿里云 Rerank 需要 API Key。请绑定凭据（credential_id / api_key_cipher）"
                "或设置环境变量：\n"
                "  - DASHSCOPE_API_KEY（推荐，DashScope 专用）\n"
                "  - ALIBABA_RERANK_API_KEY（用于 Rerank）\n"
                "  - ALIBABA_API_KEY（阿里云通用）"
            )

        self.api_key = api_key.strip() if api_key else None
        if not self.api_key:
            raise ValueError("阿里云 Rerank API Key 为空")

        self.base_url = self._get_config_value(
            "base_url",
            "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank"
        )
        self.timeout = self._get_config_value("timeout", 30.0)

    async def _rerank_impl(
        self,
        query: str,
        documents: list[str],
        top_n: int | None = None
    ) -> list[dict[str, Any]]:
        """
        调用阿里云 DashScope Rerank API

        Args:
            query: 查询文本
            documents: 文档列表
            top_n: 返回前 N 个结果

        Returns:
            重排序结果列表
        """
        if not documents:
            return []

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # 确保 top_n 不超过文档数量且不为 0
        actual_top_n = top_n if top_n is not None and top_n > 0 else len(documents)
        actual_top_n = min(actual_top_n, len(documents))

        payload = {
            "model": self.model_name,
            "input": {
                "query": query,
                "documents": documents
            },
            "parameters": {
                "top_n": actual_top_n,
                "return_documents": True
            }
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=headers
                )

                if response.status_code != 200:
                    self.logger.error("阿里云 Rerank API 错误 status=%s text=%s", response.status_code, response.text)
                    response.raise_for_status()

                text = response.text

                import json
                from decimal import Decimal

                result = json.loads(text, parse_float=Decimal)

            rerank_results = []
            for item in result.get("output", {}).get("results", []):
                relevance_score_decimal = item.get("relevance_score", item.get("score", Decimal("0.0")))
                relevance_score = float(relevance_score_decimal)

                provider_data = {
                    "relevance_score": relevance_score,
                    "index": item["index"]
                }

                if "document" in item and isinstance(item["document"], dict):
                    provider_data["text"] = item["document"].get("text", "")
                elif "text" in item:
                    provider_data["text"] = item["text"]

                rerank_results.append({
                    "index": item["index"],
                    "score": relevance_score,
                    "provider_data": provider_data
                })

            return rerank_results

        except httpx.HTTPStatusError as e:
            self.logger.error("阿里云 Rerank API 错误 status=%s text=%s", e.response.status_code, e.response.text)
            raise
        except Exception as e:
            self.logger.error("阿里云 Rerank 调用失败 错误=%s", e)
            raise
