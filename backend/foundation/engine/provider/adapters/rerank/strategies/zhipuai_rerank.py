"""
智谱 AI Rerank 策略
实现智谱 AI 的重排序功能
"""

from typing import Any

import httpx

from foundation.engine.provider.adapters.rerank.base import BaseRerankStrategy


class ZhipuRerankStrategy(BaseRerankStrategy):
    """
    智谱 AI Rerank 策略

    文档: https://open.bigmodel.cn/dev/api#rerank
    """

    SCORE_RANGE = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # R2 决策 #12：凭据优先链（credential_id → api_key_cipher →
        # api_key_env → provider 默认 ZHIPUAI_API_KEY），不再直接 os.getenv
        from foundation.engine.provider.credentials import resolve_runtime_api_key

        api_key = resolve_runtime_api_key({"provider": "zhipu", **(model_config or {})})

        if not api_key:
            raise ValueError(
                "智谱 AI Rerank 需要 API Key。请绑定凭据（credential_id / api_key_cipher）"
                "或设置环境变量：\n"
                "  - ZHIPUAI_API_KEY"
            )

        self.api_key = api_key.strip() if api_key else None
        if not self.api_key:
            raise ValueError("智谱 AI Rerank API Key 为空")

        self.base_url = self._get_config_value(
            "base_url",
            "https://open.bigmodel.cn/api/paas/v4/rerank"
        )
        self.timeout = self._get_config_value("timeout", 30.0)

    async def _rerank_impl(
        self,
        query: str,
        documents: list[str],
        top_n: int | None = None
    ) -> list[dict[str, Any]]:
        """
        调用智谱 AI Rerank API

        Args:
            query: 查询文本
            documents: 文档列表
            top_n: 返回前 N 个结果

        Returns:
            重排序结果列表
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model_name,
            "query": query,
            "documents": documents,
            "top_n": top_n if top_n is not None else len(documents)
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=headers
                )
                response.raise_for_status()

                text = response.text

                import json
                from decimal import Decimal

                result = json.loads(text, parse_float=Decimal)

            rerank_results = []
            for item in result.get("results", []):
                relevance_score_decimal = item.get("relevance_score", item.get("score", Decimal("0.0")))
                relevance_score = float(relevance_score_decimal)

                rerank_results.append({
                    "index": item["index"],
                    "score": relevance_score,
                    "provider_data": {"index": item["index"], "relevance_score": relevance_score}
                })

            return rerank_results

        except httpx.HTTPStatusError as e:
            self.logger.error("智谱 AI Rerank API 错误 status=%s text=%s", e.response.status_code, e.response.text)
            raise
        except Exception as e:
            self.logger.error("智谱 AI Rerank 调用失败 错误=%s", e)
            raise
