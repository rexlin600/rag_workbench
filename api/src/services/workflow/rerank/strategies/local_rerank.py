"""
本地 Rerank 策略
使用本地模型（如 FlagEmbedding）进行重排序
"""

from typing import Any, Dict, List, Optional

from ..factory.base import BaseRerankStrategy


class LocalRerankStrategy(BaseRerankStrategy):
    """
    本地 Rerank 策略

    使用本地加载的模型（如 FlagEmbedding、BGE-Reranker 等）进行重排序
    """

    # 本地模型的分数范围通常与模型实现相关
    SCORE_RANGE = {"min": 0.0, "max": 1.0}

    def __init__(self, provider: str, model_name: str, model_config: Dict[str, Any]):
        super().__init__(provider, model_name, model_config)

        # 获取模型路径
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

        self.logger.info(f"加载本地 Rerank 模型: {self.model_path}")

        try:
            # 这里使用 FlagEmbedding 作为示例
            # 根据实际使用的库调整
            from FlagEmbedding import FlagReranker

            self._model = FlagReranker(
                model_name_or_path=self.model_path,
                device=self.device
            )

            self.logger.info(f"本地 Rerank 模型加载成功")

        except ImportError:
            self.logger.error(
                "未安装 FlagEmbedding 库，请先安装: pip install -U FlagEmbedding"
            )
            raise
        except Exception as e:
            self.logger.error(f"加载本地 Rerank 模型失败: {str(e)}")
            raise

    async def _rerank_impl(
        self,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        使用本地模型进行 Rerank

        Args:
            query: 查询文本
            documents: 文档列表
            top_n: 返回前 N 个结果

        Returns:
            重排序结果列表
        """
        # 延迟加载模型
        self._load_model()

        self.logger.debug(
            f"使用本地 Rerank 模型: model={self.model_name}, "
            f"docs={len(documents)}, top_n={top_n or len(documents)}"
        )

        try:
            # FlagEmbedding 的 rerank 方法
            scores = self._model.compute_score(
                [query] * len(documents),
                documents,
                normalize=True
            )

            # 按 score 降序排序
            indexed_scores = [(idx, score) for idx, score in enumerate(scores)]
            indexed_scores.sort(key=lambda x: x[1], reverse=True)

            # 截取 top_n
            if top_n is not None:
                indexed_scores = indexed_scores[:top_n]

            # 构建返回结果
            rerank_results = []
            for rank, (original_idx, score) in enumerate(indexed_scores):
                rerank_results.append({
                    "index": original_idx,
                    "score": float(score),
                    "provider_data": {"rank": rank, "original_score": score}
                })

            return rerank_results

        except Exception as e:
            self.logger.error(f"本地 Rerank 执行失败: {str(e)}")
            raise
