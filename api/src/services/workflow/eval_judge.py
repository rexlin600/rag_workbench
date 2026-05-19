"""
RAGAS-based LLM-as-Judge for RAG evaluation.

Wraps ragas 0.4.x metrics (Faithfulness, AnswerRelevancy, ContextPrecision,
ContextRecall) and exposes a single async entry point used by evaluation_api.py.

When ragas is not installed, falls back to rouge-score ROUGE-L for context_recall
and returns None for the three LLM-dependent metrics.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# ── Lazy rouge-score import (module-level to avoid per-question warnings) ───
try:
    from rouge_score import rouge_scorer as _rouge_scorer_mod
    _ROUGE_AVAILABLE = True
except ImportError:
    _rouge_scorer_mod = None
    _ROUGE_AVAILABLE = False

# ── Lazy ragas imports (module-level for testability) ───────────────────────
try:
    from openai import AsyncOpenAI as _AsyncOpenAI
    from ragas import EvaluationDataset as _EvaluationDataset
    from ragas import SingleTurnSample as _SingleTurnSample
    from ragas import aevaluate as _aevaluate
    from ragas.llms import llm_factory as _llm_factory
    from ragas.metrics import answer_relevancy as _answer_relevancy
    from ragas.metrics import context_precision as _context_precision
    from ragas.metrics import context_recall as _context_recall
    from ragas.metrics import faithfulness as _faithfulness
    _RAGAS_AVAILABLE = True
except ImportError:
    _RAGAS_AVAILABLE = False
    _AsyncOpenAI = None
    _EvaluationDataset = None
    _SingleTurnSample = None
    _aevaluate = None
    _llm_factory = None
    _answer_relevancy = None
    _context_precision = None
    _context_recall = None
    _faithfulness = None

# ── Provider meta-table ─────────────────────────────────────────────────────
# Maps canonical provider key → (api_key_env_vars, default_base_url)
_PROVIDER_META: dict[str, tuple[list[str], str]] = {
    "openai": (["OPENAI_API_KEY", "SK_API_KEY"], "https://api.openai.com/v1"),
    "deepseek": (["DEEPSEEK_API_KEY"], "https://api.deepseek.com/v1"),
    "alibaba": (["DASHSCOPE_API_KEY"], "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    "zhipuai": (["ZHIPUAI_API_KEY"], "https://open.bigmodel.cn/api/paas/v4"),
    "bytedance": (["BYTEDANCE_API_KEY"], "http://ark.cn-beijing.volces.com/api/v3"),
}

# Alias → canonical key (mirrors LLMStrategyFactory._provider_aliases, lowercase keys)
_PROVIDER_ALIASES: dict[str, str] = {
    "openai.com": "openai",
    "dashscope": "alibaba",   # Alibaba DashScope API
    "z.ai": "zhipuai",
    "zhipu": "zhipuai",
    "bigmodel": "zhipuai",
    "doubao": "bytedance",    # ByteDance Doubao
}


def _normalize_provider(provider: str) -> str:
    """Lowercase and resolve provider aliases to canonical keys."""
    p = provider.lower()
    return _PROVIDER_ALIASES.get(p, p)


def _resolve_api_key(provider: str) -> str:
    """Return the API key for the given provider from env vars."""
    canonical = _normalize_provider(provider)
    env_vars, _ = _PROVIDER_META.get(canonical, ([], ""))
    for var in env_vars:
        val = os.getenv(var, "").strip()
        if val:
            return val
    raise ValueError(
        f"找不到 provider={provider!r} 的 API Key。"
        f"请设置以下环境变量之一: {env_vars}"
    )


def _resolve_base_url(provider: str, configured_url: Optional[str]) -> str:
    """Return base URL (without /chat/completions suffix) for the OpenAI SDK."""
    if configured_url:
        # Strip /chat/completions suffix if present (LLMConfig stores full URL)
        url = configured_url.rstrip("/")
        for suffix in ("/chat/completions", "chat/completions"):
            if url.endswith(suffix):
                url = url[: -len(suffix)].rstrip("/")
                break
        return url
    canonical = _normalize_provider(provider)
    _, default = _PROVIDER_META.get(canonical, ([], "https://api.openai.com/v1"))
    return default


# ── RAGAS Embeddings adapter ─────────────────────────────────────────────────

def _build_ragas_embeddings_from_fn(embed_fn):
    """Wrap an async embed callable (list[str] → list[list[float]]) as a
    RAGAS BaseRagasEmbeddings instance for AnswerRelevancy scoring."""
    try:
        from ragas.embeddings import BaseRagasEmbeddings
    except ImportError:
        return None

    class _Adapter(BaseRagasEmbeddings):
        def __init__(self, fn):
            self._fn = fn

        async def aembed_text(self, text: str, **_) -> list[float]:
            results = await self._fn([text])
            return results[0]

        async def aembed_texts(self, texts: list[str], **_) -> list[list[float]]:
            return await self._fn(texts)

        def embed_text(self, text: str, **_) -> list[float]:
            import asyncio
            return asyncio.get_event_loop().run_until_complete(self.aembed_text(text))

        def embed_texts(self, texts: list[str], **_) -> list[list[float]]:
            import asyncio
            return asyncio.get_event_loop().run_until_complete(self.aembed_texts(texts))

    return _Adapter(embed_fn)


# ── Core RAGAS evaluation ────────────────────────────────────────────────────

class JudgeConfig:
    """Resolved LLM + embedding configuration for RAGAS judge."""

    def __init__(
        self,
        provider: str,
        model_name: str,
        base_url: Optional[str] = None,
        embed_fn=None,
    ):
        self.provider = provider
        self.model_name = model_name
        self.api_key = _resolve_api_key(provider)
        self.base_url = _resolve_base_url(provider, base_url)
        self.embed_fn = embed_fn  # async (list[str]) → list[list[float]], may be None


RAGAS_BATCH_SIZE: int = max(1, int(os.getenv("RAGAS_BATCH_SIZE", "50")))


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

    Processes samples in batches of RAGAS_BATCH_SIZE (default 50) to avoid
    OOM and timeout when evaluating large sets.
    """
    if not _RAGAS_AVAILABLE:
        logger.warning("[RAGAS] ragas/openai 未安装，跳过 LLM-as-Judge")
        return [_empty_metrics() for _ in samples]

    if not samples:
        return []

    try:
        client = _AsyncOpenAI(api_key=judge_cfg.api_key, base_url=judge_cfg.base_url)
        ragas_llm = _llm_factory(judge_cfg.model_name, provider="openai", client=client)

        ragas_embeddings = None
        if judge_cfg.embed_fn is not None:
            ragas_embeddings = _build_ragas_embeddings_from_fn(judge_cfg.embed_fn)
    except Exception as exc:
        logger.error("[RAGAS] 初始化 LLM/Embeddings 失败: %s", exc, exc_info=True)
        return [_empty_metrics() for _ in samples]

    metrics = [_faithfulness, _answer_relevancy, _context_precision, _context_recall]
    output: list[dict] = []

    for batch_start in range(0, len(samples), RAGAS_BATCH_SIZE):
        batch = samples[batch_start: batch_start + RAGAS_BATCH_SIZE]
        logger.info(
            "[RAGAS] 处理分批 %d-%d / %d",
            batch_start + 1, batch_start + len(batch), len(samples),
        )
        try:
            ragas_samples = [
                _SingleTurnSample(
                    user_input=s["question"],
                    response=s["answer"] or "",
                    retrieved_contexts=s.get("contexts") or [],
                    reference=s.get("reference_answer") or "",
                )
                for s in batch
            ]
            dataset = _EvaluationDataset(samples=ragas_samples)

            result = await _aevaluate(
                dataset=dataset,
                metrics=metrics,
                llm=ragas_llm,
                embeddings=ragas_embeddings,
                raise_exceptions=False,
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

        # Pad in case RAGAS returns fewer rows than the batch
        while len(output) < batch_start + len(batch):
            output.append(_empty_metrics())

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


# ── ROUGE-L fallback (no LLM required) ──────────────────────────────────────

def compute_rouge_recall(reference_answer: str, contexts: list[str]) -> Optional[float]:
    """
    ROUGE-L Recall: fraction of reference_answer content covered by retrieved contexts.

    Used as a lightweight fallback for context_recall when RAGAS judge is disabled.
    Returns None when reference_answer or contexts are empty, or rouge-score not installed.
    """
    if not reference_answer or not contexts:
        return None
    if not _ROUGE_AVAILABLE:
        # 无 rouge-score 时退化为词召回率（近似 ROUGE recall）
        # 分词策略：英文/数字按 \w+ 抓词；CJK 字符按单字切分，避免整段中文被识别为一个 token
        # 频次封顶：用 Counter 取 min(ref_freq, ctx_freq)，避免上下文中单次出现的 token
        # 满足 reference 中所有同名 token，导致召回率虚高（如 ref="a a a", ctx="a" 旧实现给 1.0）
        import re
        from collections import Counter

        def _tokenize(text: str) -> list[str]:
            text = text.lower()
            tokens: list[str] = []
            # \w+ 匹配 ASCII / 拉丁词；逐字处理 CJK / 全角空白
            cjk_pattern = re.compile(r"[㐀-䶿一-鿿぀-ヿ가-힯]")
            word_pattern = re.compile(r"[A-Za-z0-9_]+")
            i = 0
            while i < len(text):
                ch = text[i]
                if cjk_pattern.match(ch):
                    tokens.append(ch)
                    i += 1
                    continue
                m = word_pattern.match(text, i)
                if m:
                    tokens.append(m.group())
                    i = m.end()
                    continue
                i += 1
            return tokens

        ref_tokens = _tokenize(reference_answer)
        if not ref_tokens:
            return None
        ctx_counter = Counter(_tokenize(" ".join(contexts)))
        ref_counter = Counter(ref_tokens)
        hit = sum(min(cnt, ctx_counter.get(tok, 0)) for tok, cnt in ref_counter.items())
        return round(hit / len(ref_tokens), 4)
    try:
        scorer = _rouge_scorer_mod.RougeScorer(["rougeL"], use_stemmer=False)
        combined = " ".join(contexts)
        score = scorer.score(reference_answer, combined)
        return round(score["rougeL"].recall, 4)
    except Exception as exc:
        logger.warning("[ROUGE] compute_rouge_recall 失败: %s", exc)
        return None
