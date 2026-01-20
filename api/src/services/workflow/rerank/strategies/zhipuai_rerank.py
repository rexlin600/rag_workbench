"""
智谱 AI Rerank 策略
实现智谱 AI 的重排序功能
"""

import os
from typing import Any, Dict, List, Optional

import httpx

from ..factory.base import BaseRerankStrategy


class ZhipuRerankStrategy(BaseRerankStrategy):
    """
    智谱 AI Rerank 策略

    文档: https://open.bigmodel.cn/dev/api#rerank
    """

    # 智谱 Rerank API 返回的分数范围（根据实际情况调整）
    SCORE_RANGE = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # 从环境变量获取 API Key
        # 支持多种环境变量名称，按优先级顺序查找
        api_key = (
            os.getenv("ZHIPUAI_API_KEY")  # Rerank 专用（优先级最高）
            or os.getenv("ZAI_API_KEY")  # 通用 ZhipuAI API key
            or os.getenv("BIGMODEL_API_KEY")  # BigModel API key
        )

        if not api_key:
            raise ValueError(
                "智谱 AI Rerank 需要 API Key。请设置以下任一环境变量：\n"
                "  - ZHIPUAI_API_KEY（推荐）\n"
                "  - ZAI_API_KEY（通用 ZhipuAI API key）\n"
                "  - BIGMODEL_API_KEY"
            )

        self.api_key = api_key.strip() if api_key else None
        if not self.api_key:
            raise ValueError("智谱 AI Rerank API Key 为空")

        # 获取其他配置
        self.base_url = self._get_config_value(
            "base_url",
            "https://open.bigmodel.cn/api/paas/v4/rerank"
        )
        self.timeout = self._get_config_value("timeout", 30.0)

        self.logger.info(f"智谱 AI Rerank 策略初始化成功: model={model_name}")

    async def _rerank_impl(
        self,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None
    ) -> List[Dict[str, Any]]:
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

        self.logger.debug(
            f"调用智谱 AI Rerank API: model={self.model_name}, "
            f"docs={len(documents)}, top_n={payload['top_n']}"
        )

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url,
                    json=payload,
                    headers=headers
                )
                response.raise_for_status()

                # 获取原始 JSON 文本
                text = response.text
                # 记录原始响应文本（以验证 API 返回的原始精度）
                self.logger.info(f"智谱 AI Rerank API 原始响应文本: {text}")

                # 使用 decimal 解析以保持精度
                import json
                from decimal import Decimal

                result = json.loads(text, parse_float=Decimal)

            # 记录原始 API 响应（用于调试）
            self.logger.info(f"智谱 AI Rerank API 原始响应: {result}")

            # 解析返回结果
            # 智谱返回格式: {"results": [{"index": 0, "relevance_score": 0.95}, ...]}
            rerank_results = []
            for item in result.get("results", []):
                # 使用 Decimal 保持精度，然后转为 float
                relevance_score_decimal = item.get("relevance_score", item.get("score", Decimal("0.0")))
                # 保持完整精度转为 float
                relevance_score = float(relevance_score_decimal)

                rerank_results.append({
                    "index": item["index"],
                    "score": relevance_score,
                    "provider_data": {"index": item["index"], "relevance_score": relevance_score}
                })
                self.logger.debug(f"文档索引 {item['index']}: relevance_score={relevance_score}")

            # 记录分数范围（保持完整精度）
            scores = [r["score"] for r in rerank_results]
            if scores:
                self.logger.info(
                    f"智谱 AI Rerank 分数范围: min={min(scores)}, max={max(scores)}, "
                    f"avg={sum(scores)/len(scores)}"
                )

            return rerank_results

        except httpx.HTTPStatusError as e:
            self.logger.error(f"智谱 AI Rerank API 错误: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            self.logger.error(f"智谱 AI Rerank 调用失败: {str(e)}")
            raise
