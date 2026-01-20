"""
阿里云 DashScope Rerank 策略
实现阿里云的重排序功能
"""

import os
from typing import Any, Dict, List, Optional

import httpx

from ..factory.base import BaseRerankStrategy


class AlibabaRerankStrategy(BaseRerankStrategy):
    """
    阿里云 DashScope Rerank 策略

    文档: https://help.aliyun.com/zh/dashscope/developer-reference/rerank-api
    """

    # 阿里云 Rerank API 返回的分数范围
    SCORE_RANGE = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # 从环境变量获取 API Key
        # 支持多种环境变量名称，按优先级顺序查找
        api_key = (
            os.getenv("DASHSCOPE_API_KEY")  # DashScope 专用（推荐）
            or os.getenv("ALIBABA_RERANK_API_KEY")  # Rerank 专用
            or os.getenv("ALIBABA_API_KEY")  # 阿里云通用
        )

        if not api_key:
            raise ValueError(
                "阿里云 Rerank 需要 API Key。请设置以下任一环境变量：\n"
                "  - DASHSCOPE_API_KEY（推荐，DashScope 专用）\n"
                "  - ALIBABA_RERANK_API_KEY（用于 Rerank）\n"
                "  - ALIBABA_API_KEY（阿里云通用）"
            )

        self.api_key = api_key.strip() if api_key else None
        if not self.api_key:
            raise ValueError("阿里云 Rerank API Key 为空")

        # 获取其他配置
        self.base_url = self._get_config_value(
            "base_url",
            "https://dashscope.aliyuncs.com/api/v1/services/rerank/text/text-rerank"
        )
        self.timeout = self._get_config_value("timeout", 30.0)

        self.logger.info(f"阿里云 Rerank 策略初始化成功: model={model_name}")

    async def _rerank_impl(
        self,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        调用阿里云 DashScope Rerank API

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

        # 阿里云 DashScope 格式
        # 注意：阿里云的 documents 参数应该是字符串数组，而不是对象数组
        payload = {
            "model": self.model_name,
            "input": {
                "query": query,
                "documents": documents  # 直接使用字符串数组
            },
            "parameters": {
                "top_n": top_n if top_n is not None else len(documents),
                "return_documents": True  # 返回文档内容
            }
        }

        self.logger.debug(
            f"调用阿里云 Rerank API: model={self.model_name}, "
            f"docs={len(documents)}, top_n={payload['parameters']['top_n']}"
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
                self.logger.info(f"阿里云 Rerank API 原始响应文本: {text}")

                # 使用 decimal 解析以保持精度
                import json
                from decimal import Decimal

                result = json.loads(text, parse_float=Decimal)

            # 解析返回结果
            # 阿里云返回格式: {"output": {"results": [{"index": 0, "relevance_score": 0.95, "document": {"text": "..."}}, ...]}}
            rerank_results = []
            for item in result.get("output", {}).get("results", []):
                # 使用 Decimal 保持精度，然后转为 float
                relevance_score_decimal = item.get("relevance_score", item.get("score", Decimal("0.0")))
                # 保持完整精度转为 float
                relevance_score = float(relevance_score_decimal)

                # 构建 provider_data，保存原始返回信息
                provider_data = {
                    "relevance_score": relevance_score,
                    "index": item["index"]
                }

                # 如果返回了 document 字段，提取其中的 text
                if "document" in item and isinstance(item["document"], dict):
                    provider_data["text"] = item["document"].get("text", "")
                elif "text" in item:
                    provider_data["text"] = item["text"]

                rerank_results.append({
                    "index": item["index"],
                    "score": relevance_score,
                    "provider_data": provider_data
                })
                self.logger.debug(f"文档索引 {item['index']}: relevance_score={relevance_score}")

            # 记录分数范围（保持完整精度）
            scores = [r["score"] for r in rerank_results]
            if scores:
                self.logger.info(
                    f"阿里云 Rerank 分数范围: min={min(scores)}, max={max(scores)}, "
                    f"avg={sum(scores)/len(scores)}"
                )

            return rerank_results

        except httpx.HTTPStatusError as e:
            self.logger.error(f"阿里云 Rerank API 错误: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            self.logger.error(f"阿里云 Rerank 调用失败: {str(e)}")
            raise
