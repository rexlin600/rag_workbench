"""
Rerank 策略基类
定义所有 Rerank 策略的通用接口和功能
"""

import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from src.core.logging import setup_logger
from src.schemas.pipeline.dto.rerank_dto import RerankResponse, RerankResult
from src.utils.tokenizer_utils import count_llm_tokens


class BaseRerankStrategy(ABC):
    """
    Rerank 策略基类

    所有 Rerank 策略必须继承此类并实现 _rerank_impl 方法
    """

    # 默认分数范围（子类可以覆盖）
    SCORE_RANGE: Dict[str, float] = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        """
        初始化 Rerank 策略

        Args:
            provider: 供应商名称（如 ZhipuAI, Alibaba）
            model_name: 模型名称（如 rerank-2）
            model_config: 模型配置（包含 base_url, api_key, parameters 等）
        """
        self.provider = provider
        self.model_name = model_name
        self.model_config = model_config
        self.logger = setup_logger(self.__class__.__name__)

    def _extract_content_from_result(self, result) -> str:
        """
        从检索结果中提取内容

        支持多种字段来源，确保不遗漏任何内容：
        1. content (标准字段)
        2. custom_fields.text (兼容旧数据)
        3. metadata.text (备选字段)

        Args:
            result: 检索结果对象

        Returns:
            str: 提取的内容
        """
        # 尝试多种字段来源
        content = result.content if hasattr(result, 'content') else ""
        if content and content.strip():
            return content

        # 尝试 custom_fields.text
        if hasattr(result, 'custom_fields') and isinstance(result.custom_fields, dict):
            content = result.custom_fields.get('text', '')
            if content and content.strip():
                return content

        # 尝试 metadata.text
        if hasattr(result, 'metadata') and isinstance(result.metadata, dict):
            content = result.metadata.get('text', '')
            if content and content.strip():
                return content

        # 所有字段都为空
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

        Args:
            query: 查询文本
            documents: 文档内容列表
            top_n: 返回前 N 个结果（None 表示返回全部）

        Returns:
            List[Dict]: 每个字典包含:
                - index: 原始文档索引
                - score: rerank 分数（原始分数，未标准化）
                - provider_data: 提供商原始数据（可选）
        """
        pass

    async def rerank(
        self,
        query: str,
        search_results: List[Any],
        top_n: Optional[int] = None
    ) -> RerankResponse:
        """
        对检索结果进行 Rerank

        此方法封装了通用逻辑：
        1. 提取文档内容
        2. 调用子类 _rerank_impl
        3. 重新组装结果，保留原始信息
        4. 标准化分数
        5. 计算排名和分数变化

        Args:
            query: 查询文本
            search_results: 向量检索结果列表（VectorSearchResult 对象）
            top_n: 返回前 N 个结果（None 表示返回全部）

        Returns:
            RerankResponse: Rerank 结果
        """
        start_time = time.time()
        query_tokens = 0
        rerank_tokens = 0

        # 1. 提取文档内容和 ID（支持多种字段来源）
        documents = []
        for idx, result in enumerate(search_results):
            # 使用与文档问答服务相同的内容提取逻辑
            content = self._extract_content_from_result(result)

            # 检查是否为空
            if not content or not content.strip():
                self.logger.warning(
                    f"[Rerank] 文档 {idx} 内容为空！result.id={result.id}, "
                    f"content='{result.content}', custom_fields.text='{result.custom_fields.get('text') if result.custom_fields else None}'"
                )
                # 使用空字符串而不是跳过，保持索引一致性
                documents.append("")
            else:
                documents.append(content)

        # 1.1 估算 rerank tokens（query + documents）
        if query:
            try:
                query_tokens = count_llm_tokens(query, self.provider, self.model_name)
            except Exception:
                query_tokens = int(len(query) / 1.5)
        for doc in documents:
            if not doc:
                continue
            try:
                doc_tokens = count_llm_tokens(doc, self.provider, self.model_name)
            except Exception:
                doc_tokens = int(len(doc) / 1.5)
            rerank_tokens += (query_tokens + doc_tokens)

        # 2. 调用子类实现
        raw_results = await self._rerank_impl(query, documents, top_n)

        # 3. 重新组装结果
        rerank_results = []
        for rank, raw in enumerate(raw_results, start=1):
            original_idx = raw["index"]
            original_result = search_results[original_idx]

            # 获取原始分数
            original_score = original_result.score
            original_raw_score = getattr(original_result, 'raw_score', original_score)

            # 直接使用 API 返回的原始分数，不做标准化转换
            rerank_score = raw["score"]

            # 计算变化（使用原始分数）
            score_delta = rerank_score - original_score
            rank_delta = (original_idx + 1) - rank  # 原始排名 - Rerank 排名

            # 将原始分数也保存到 provider_raw_data 中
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
                rerank_score=rerank_score,  # 直接使用原始分数
                rerank_rank=rank,
                score_delta=score_delta,
                rank_delta=rank_delta,
                provider_raw_data=provider_raw_data
            ))

        execution_time = (time.time() - start_time) * 1000  # 转换为毫秒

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
        """
        将原始分数标准化到 [0, 1]

        如果分数已经在 [0, 1] 范围内且 SCORE_RANGE 也是 [0, 1]，
        则直接返回原始值，避免浮点运算精度损失。

        Args:
            raw_score: 原始分数

        Returns:
            标准化后的分数 (0-1)
        """
        min_score = self.SCORE_RANGE.get("min", 0.0)
        max_score = self.SCORE_RANGE.get("max", 1.0)

        # 如果原始分数已经在 [0, 1] 范围内，且 SCORE_RANGE 也是 [0, 1]
        # 则直接返回原始值，避免不必要的计算导致精度损失
        if min_score == 0.0 and max_score == 1.0 and 0.0 <= raw_score <= 1.0:
            return raw_score

        if max_score == min_score:
            return 0.5

        normalized = (raw_score - min_score) / (max_score - min_score)
        return max(0.0, min(1.0, normalized))

    def _get_config_value(self, key: str, default: Any = None) -> Any:
        """
        从配置中获取参数值

        Args:
            key: 参数名称
            default: 默认值

        Returns:
            参数值
        """
        # 先从 model_config 直接获取
        if key in self.model_config:
            return self.model_config[key]

        # 从 parameters 列表中查找
        parameters = self.model_config.get("parameters", [])
        if isinstance(parameters, list):
            for param in parameters:
                if param.get("name") == key:
                    value = param.get("value")
                    if value is None or value == "":
                        value = param.get("default")
                    return value

        return default
