"""
本地 Rerank 策略
使用本地模型（如 FlagEmbedding）进行重排序
"""

from typing import Any

from foundation.engine.provider.adapters.rerank.base import BaseRerankStrategy


class LocalRerankStrategy(BaseRerankStrategy):
    """
    本地 Rerank 策略

    使用本地加载的模型（如 FlagEmbedding、BGE-Reranker 等）进行重排序
    """

    # 本地模型的分数范围通常与模型实现相关
    SCORE_RANGE = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        self.model_path = self._get_config_value("model_path")
        self.device = self._get_config_value("device", "cpu")
        self.batch_size = self._get_config_value("batch_size", 32)

        if not self.model_path:
            raise ValueError("本地 Rerank 需要 model_path 配置")

        # 延迟加载模型（在第一次使用时加载）
        self._model = None

    def _load_model(self):
        """延迟加载本地模型"""
        if self._model is not None:
            return

        try:
            from FlagEmbedding import FlagReranker

            self._model = FlagReranker(
                model_name_or_path=self.model_path,
                device=self.device
            )

        except ImportError:
            self.logger.error(
                "[重排适配] 未安装 FlagEmbedding 库，请先安装: pip install -U FlagEmbedding"
            )
            raise
        except Exception as e:
            self.logger.error("[重排适配] 加载本地 Rerank 模型失败 错误=%s", e)
            raise

    async def _rerank_impl(
        self,
        query: str,
        documents: list[str],
        top_n: int | None = None
    ) -> list[dict[str, Any]]:
        """
        使用本地模型进行 Rerank

        Args:
            query: 查询文本
            documents: 文档列表
            top_n: 返回前 N 个结果

        Returns:
            重排序结果列表
        """
        self._load_model()

        try:
            # 本地模型打分是同步 CPU 推理，下线程避免阻塞事件循环
            import asyncio

            scores = await asyncio.to_thread(
                self._model.compute_score,
                [query] * len(documents),
                documents,
                normalize=True,
            )

            indexed_scores = [(idx, score) for idx, score in enumerate(scores)]
            indexed_scores.sort(key=lambda x: x[1], reverse=True)

            if top_n is not None:
                indexed_scores = indexed_scores[:top_n]

            rerank_results = []
            for rank, (original_idx, score) in enumerate(indexed_scores):
                rerank_results.append({
                    "index": original_idx,
                    "score": float(score),
                    "provider_data": {"rank": rank, "original_score": score}
                })

            return rerank_results

        except Exception as e:
            self.logger.error("[重排适配] 本地 Rerank 执行失败 错误=%s", e)
            raise
