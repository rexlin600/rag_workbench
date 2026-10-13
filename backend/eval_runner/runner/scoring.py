"""评分入口：薄封装 domains.eval 的 RAGAS 沙箱与指标聚合（只读复用）。

评分实际发生在 ``foundation.domains.eval.services.ragas`` 的可硬终止沙箱
子进程（ragas 不响应 asyncio 取消，父进程按题级预算 killpg 兜底）；本模块
为 eval_runner 提供稳定的评分调用面——单题评分、聚合计算——不去复制
RAGAS/指标实现。执行编排（execute_run）内部评分同样走该沙箱。
"""

from __future__ import annotations

from typing import Any

from eval_runner.ragas import (
    RagasSandboxError,
    RagasSandboxTimeout,
    aevaluate_in_sandbox,
)

# 与 domains.eval.eval_run_service._METRIC_KEYS 同一套键（run 聚合列名）
METRIC_KEYS = (
    "faithfulness",
    "answer_relevancy",
    "context_precision",
    "context_recall",
)


def score_item(
    sample: dict[str, Any],
    *,
    llm_config: dict[str, Any],
    judge_llm_parameters: dict[str, Any],
    prompt_template: dict[str, Any],
    embedding: dict[str, Any] | None = None,
    include_context_metrics: bool = True,
    request_timeout: int = 60,
    max_retries: int = 0,
    total_timeout: float = 360.0,
) -> dict[str, float | None]:
    """单题 RAGAS 评分（同步阻塞，内部 spawn 沙箱子进程）。

    返回 {metric_key: score|None}；评分不完整时 ragas_score=None（部分结果
    可保留排障，但不参与 run 聚合——与 domains 执行体的口径一致）。
    调用方需自行处理 RagasSandboxTimeout / RagasSandboxError。
    """
    scores: dict[str, float | None] = aevaluate_in_sandbox(
        sample=sample,
        llm_config=llm_config,
        judge_llm_parameters=judge_llm_parameters,
        prompt_template=prompt_template,
        embedding=embedding,
        include_context_metrics=include_context_metrics,
        request_timeout=request_timeout,
        max_retries=max_retries,
        total_timeout=total_timeout,
    )
    return {key: scores.get(key) for key in METRIC_KEYS}


def aggregate(scores_list: list[dict[str, float | None]]) -> dict[str, float | None]:
    """逐题分数 → run 级均值；无可计入题时 ragas_score 归 0（LightRAG 口径）。

    综合分（ragas_score）逐题由有效分项合成后再取均值，与 domains 执行体
    的 ``compute_ragas_score`` 口径一致；单项均值只计入有分题。
    """
    from foundation.domains.eval.services.eval_run_service import (
        _avg,
        compute_ragas_score,
    )

    acc: dict[str, list[float]] = {key: [] for key in METRIC_KEYS}
    per_item_ragas: list[float] = []
    for scores in scores_list:
        for key in METRIC_KEYS:
            value = (scores or {}).get(key)
            if value is not None:
                acc[key].append(float(value))
        item_composite = compute_ragas_score(scores or {})
        if any((scores or {}).get(key) is not None for key in METRIC_KEYS):
            per_item_ragas.append(item_composite)
    avg: dict[str, float | None] = {key: _avg(values) for key, values in acc.items()}
    avg["ragas_score"] = _avg(per_item_ragas) if per_item_ragas else 0.0
    return avg


__all__ = [
    "METRIC_KEYS",
    "RagasSandboxError",
    "RagasSandboxTimeout",
    "aggregate",
    "score_item",
]
