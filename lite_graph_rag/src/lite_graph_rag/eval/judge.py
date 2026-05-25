"""
RAGAS-based LLM-as-Judge for RAG evaluation（无 DB 版本）。

移除了所有 DB 持久化操作，评估结果通过返回值返回。
"""

from __future__ import annotations

import dataclasses
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


# ── RAGAS Embeddings adapter ─────────────────────────────────────────────────

def _build_ragas_embeddings_from_fn(embed_fn):
    """Wrap an async embed callable (list[str] → list[list[float]]) as a
    RAGAS BaseRagasEmbeddings instance for AnswerRelevancy scoring."""
    from ragas.embeddings import BaseRagasEmbeddings
    from ragas.embeddings.utils import run_async_in_current_loop
    from ragas.run_config import RunConfig

    class _Adapter(BaseRagasEmbeddings):
        def __init__(self, fn):
            super().__init__()
            self._fn = fn
            self.set_run_config(RunConfig())

        async def aembed_query(self, text: str) -> list[float]:
            results = await self._fn([text])
            return results[0]

        async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
            return await self._fn(texts)

        def embed_query(self, text: str) -> list[float]:
            return run_async_in_current_loop(self.aembed_query(text))

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return run_async_in_current_loop(self.aembed_documents(texts))

        async def aembed_text(self, text: str, **_) -> list[float]:
            return await self.aembed_query(text)

        async def aembed_texts(self, texts: list[str], **_) -> list[list[float]]:
            return await self.aembed_documents(texts)

        def embed_text(self, text: str, **_) -> list[float]:
            return self.embed_query(text)

        def embed_texts(self, texts: list[str], **_) -> list[list[float]]:
            return self.embed_documents(texts)

    return _Adapter(embed_fn)


# ── Core RAGAS evaluation ────────────────────────────────────────────────────

RAGAS_BATCH_SIZE: int = max(1, int(os.getenv("RAGAS_BATCH_SIZE", "50")))

_RAGAS_MAX_CONTEXT_CHARS: int = int(os.getenv("RAGAS_MAX_CONTEXT_CHARS", "3000"))
_RAGAS_MAX_CONTEXTS: int = int(os.getenv("RAGAS_MAX_CONTEXTS", "5"))
_RAGAS_MIN_MAX_TOKENS: int = int(os.getenv("RAGAS_MIN_MAX_TOKENS", "8192"))
_RAGAS_TIMEOUT: int = int(os.getenv("RAGAS_TIMEOUT", "180"))
_RAGAS_MAX_WORKERS: int = int(os.getenv("RAGAS_MAX_WORKERS", "8"))


def _truncate_contexts(contexts: list[str]) -> list[str]:
    """Cap context list to _RAGAS_MAX_CONTEXTS items, each at most
    _RAGAS_MAX_CONTEXT_CHARS characters."""
    truncated = []
    for ctx in contexts[:_RAGAS_MAX_CONTEXTS]:
        if len(ctx) > _RAGAS_MAX_CONTEXT_CHARS:
            ctx = ctx[:_RAGAS_MAX_CONTEXT_CHARS]
        truncated.append(ctx)
    return truncated


class JudgeConfig:
    """Resolved LLM + embedding configuration for RAGAS judge.

    llm_config: duck-typed LLMConfig（含 provider, model_name, base_url,
                default_parameters, api_key_env 等字段）
    embed_fn: async (list[str]) → list[list[float]], 可为 None
    max_tokens: RAGAS judge 的 max_tokens（自动提升到 _RAGAS_MIN_MAX_TOKENS）
    """

    def __init__(
        self,
        llm_config,
        embedding_provider: Optional[str] = None,
        embedding_model: Optional[str] = None,
        embed_fn=None,
        max_tokens: Optional[int] = None,
    ):
        self.llm_config = llm_config
        self.provider = llm_config.provider
        self.model_name = llm_config.model_name
        self.base_url = llm_config.base_url
        self.embedding_provider = embedding_provider
        self.embedding_model = embedding_model
        self.embed_fn = embed_fn
        configured = max_tokens or 0
        self.max_tokens: int = max(_RAGAS_MIN_MAX_TOKENS, configured)
        if configured and configured < _RAGAS_MIN_MAX_TOKENS:
            logger.warning(
                "[RAGAS] 评估 LLM 配置的 max_tokens=%d 低于 RAGAS 最低要求 %d，"
                "已自动提升。",
                configured, _RAGAS_MIN_MAX_TOKENS,
            )


def _describe_embed_source(judge_cfg: JudgeConfig) -> str:
    if judge_cfg.embed_fn is None:
        return "disabled"

    provider = getattr(judge_cfg.embed_fn, "_embed_provider", None) or judge_cfg.embedding_provider
    model = getattr(judge_cfg.embed_fn, "_embed_model", None) or judge_cfg.embedding_model
    dimension = getattr(judge_cfg.embed_fn, "_embed_dimension", None)
    is_local = getattr(judge_cfg.embed_fn, "_embed_is_local", None)
    source = getattr(judge_cfg.embed_fn, "_embed_source", None)

    parts = []
    if provider or model:
        parts.append(f"{provider or 'unknown'}/{model or 'unknown'}")
    else:
        parts.append("enabled")
    if dimension is not None:
        parts.append(f"dim={dimension}")
    if is_local is not None:
        parts.append(f"local={str(bool(is_local)).lower()}")
    if source:
        parts.append(f"source={source}")
    return " ".join(parts)


async def run_ragas_eval(
    samples: list[dict],
    judge_cfg: JudgeConfig,
) -> list[dict]:
    """
    Batch-evaluate RAG samples using RAGAS 0.4.x standard metrics.

    Each item in `samples` must have:
        question        str  – user question
        answer          str  – RAG-generated answer
        contexts        list[str]  – retrieved context texts
        reference_answer str | None – ground truth (for ContextRecall)

    Returns a list (same length as samples) of dicts:
        faithfulness      float | None
        answer_relevance  float | None
        context_precision float | None
        context_recall    float | None
    """
    if not samples:
        logger.info("[RAGAS] 跳过执行 原因=无评估样本")
        return []

    try:
        logger.info(
            "[RAGAS] 开始初始化 样本数=%d LLM=%s/%s base_url=%s embeddings=%s max_tokens=%d",
            len(samples),
            judge_cfg.provider,
            judge_cfg.model_name,
            judge_cfg.base_url,
            _describe_embed_source(judge_cfg),
            judge_cfg.max_tokens,
        )
        _merged_params = {**(judge_cfg.llm_config.default_parameters or {}), "max_tokens": judge_cfg.max_tokens}
        _judge_llm_config = dataclasses.replace(judge_cfg.llm_config, default_parameters=_merged_params)
        from lite_graph_rag.llm import LLMRunnable
        from ragas.llms import LangchainLLMWrapper as _LangchainLLMWrapper

        runnable = LLMRunnable(_judge_llm_config)
        ragas_llm = _LangchainLLMWrapper(runnable._chat)

        ragas_embeddings = None
        if judge_cfg.embed_fn is not None:
            ragas_embeddings = _build_ragas_embeddings_from_fn(judge_cfg.embed_fn)
    except Exception as exc:
        logger.error("[RAGAS] 初始化 LLM/Embeddings 失败: %s", exc, exc_info=True)
        return [_empty_metrics() for _ in samples]

    from ragas.metrics import answer_relevancy as _answer_relevancy
    from ragas.metrics import context_precision as _context_precision
    from ragas.metrics import context_recall as _context_recall
    from ragas.metrics import faithfulness as _faithfulness

    metrics = [_faithfulness, _context_precision, _context_recall]
    if ragas_embeddings is not None:
        metrics.append(_answer_relevancy)
    logger.info(
        "[RAGAS] 初始化完成 指标=%s",
        ",".join(
            metric.name if hasattr(metric, "name") else metric.__class__.__name__
            for metric in metrics
        ),
    )
    output: list[dict] = []

    for batch_start in range(0, len(samples), RAGAS_BATCH_SIZE):
        batch = samples[batch_start: batch_start + RAGAS_BATCH_SIZE]
        logger.info(
            "[RAGAS] 处理分批 %d-%d / %d",
            batch_start + 1, batch_start + len(batch), len(samples),
        )
        try:
            from ragas import EvaluationDataset as _EvaluationDataset, SingleTurnSample as _SingleTurnSample
            from ragas import aevaluate as _aevaluate
            from ragas.run_config import RunConfig as _RunConfig

            ragas_samples = [
                _SingleTurnSample(
                    user_input=s["question"],
                    response=s["answer"] or "",
                    retrieved_contexts=_truncate_contexts(s.get("contexts") or []),
                    reference=s.get("reference_answer") or "",
                )
                for s in batch
            ]

            dataset = _EvaluationDataset(samples=ragas_samples)

            run_cfg = _RunConfig(timeout=_RAGAS_TIMEOUT, max_retries=2, max_workers=_RAGAS_MAX_WORKERS)
            result = await _aevaluate(
                dataset=dataset,
                metrics=metrics,
                llm=ragas_llm,
                embeddings=ragas_embeddings,
                raise_exceptions=False,
                run_config=run_cfg,
            )
            df = result.to_pandas()
            for _, row in df.iterrows():
                output.append({
                    "faithfulness": _safe_float(row.get("faithfulness")),
                    "answer_relevance": _safe_float(row.get("answer_relevancy")),
                    "context_precision": _safe_float(row.get("context_precision")),
                    "context_recall": _safe_float(row.get("context_recall")),
                })
        except Exception as exc:
            logger.error("[RAGAS] 分批 %d 评估失败，以空指标填充: %s", batch_start, exc, exc_info=True)
            output.extend(_empty_metrics() for _ in batch)

        while len(output) < batch_start + len(batch):
            output.append(_empty_metrics())

    logger.info("[RAGAS] 全部评估完成 输出条数=%d", len(output))
    return output


def _empty_metrics() -> dict:
    return {
        "faithfulness": None,
        "answer_relevance": None,
        "context_precision": None,
        "context_recall": None,
    }


def _safe_float(val) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return None if (f != f) else round(f, 4)  # NaN check
    except (TypeError, ValueError):
        return None


def run_ragas_eval_in_thread(samples: list[dict], judge_cfg: JudgeConfig) -> list[dict]:
    """Sync wrapper for run_ragas_eval, intended to be called via asyncio.to_thread()."""
    import asyncio as _asyncio

    loop = _asyncio.new_event_loop()
    _asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(run_ragas_eval(samples, judge_cfg))
    finally:
        loop.close()
        _asyncio.set_event_loop(None)
