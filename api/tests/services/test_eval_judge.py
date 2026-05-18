"""
Unit tests for eval_judge.py

Tests cover:
- JudgeConfig resolution (api key, base url)
- ROUGE-L context recall fallback
- run_ragas_eval result mapping (mocked aevaluate)
- _safe_float edge cases
- _resolve_base_url URL stripping
"""

import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.workflow.eval_judge import (
    JudgeConfig,
    _normalize_provider,
    _resolve_base_url,
    _safe_float,
    compute_rouge_recall,
    run_ragas_eval,
)


# ── JudgeConfig ───────────────────────────────────────────────────────────────

class TestJudgeConfig:
    def test_resolves_api_key_from_env(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
        cfg = JudgeConfig(provider="openai", model_name="gpt-4o-mini")
        assert cfg.api_key == "sk-test-key"

    def test_fallback_to_second_env_var(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.setenv("SK_API_KEY", "sk-fallback")
        cfg = JudgeConfig(provider="openai", model_name="gpt-4o-mini")
        assert cfg.api_key == "sk-fallback"

    def test_raises_when_api_key_missing(self, monkeypatch):
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
            JudgeConfig(provider="deepseek", model_name="deepseek-chat")

    def test_uses_default_base_url_when_none(self, monkeypatch):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "sk-abc")
        cfg = JudgeConfig(provider="alibaba", model_name="qwen-max")
        assert "dashscope.aliyuncs.com" in cfg.base_url
        assert "chat/completions" not in cfg.base_url

    def test_uses_configured_base_url(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        cfg = JudgeConfig(
            provider="openai",
            model_name="gpt-4",
            base_url="https://custom.example.com/v1",
        )
        assert cfg.base_url == "https://custom.example.com/v1"


# ── _normalize_provider ──────────────────────────────────────────────────────

class TestNormalizeProvider:
    def test_lowercase_pass_through(self):
        assert _normalize_provider("openai") == "openai"

    def test_uppercase_lowercased(self):
        assert _normalize_provider("OpenAI") == "openai"

    def test_mixedcase_deepseek(self):
        assert _normalize_provider("DeepSeek") == "deepseek"

    def test_dashscope_alias_resolves_to_alibaba(self):
        assert _normalize_provider("dashscope") == "alibaba"

    def test_dashscope_uppercase_resolves_to_alibaba(self):
        assert _normalize_provider("DashScope") == "alibaba"

    def test_doubao_alias_resolves_to_bytedance(self):
        assert _normalize_provider("doubao") == "bytedance"

    def test_zhipu_alias_resolves_to_zhipuai(self):
        assert _normalize_provider("zhipu") == "zhipuai"

    def test_unknown_provider_lowercased(self):
        assert _normalize_provider("CustomProvider") == "customprovider"


class TestJudgeConfigAliases:
    def test_dashscope_provider_resolves_api_key(self, monkeypatch):
        """dashscope alias should find DASHSCOPE_API_KEY (same as alibaba)."""
        monkeypatch.setenv("DASHSCOPE_API_KEY", "sk-dashscope")
        cfg = JudgeConfig(provider="dashscope", model_name="qwen-max")
        assert cfg.api_key == "sk-dashscope"
        assert "dashscope.aliyuncs.com" in cfg.base_url

    def test_uppercase_provider_resolves_api_key(self, monkeypatch):
        """Provider names like 'OpenAI' from DB records should resolve correctly."""
        monkeypatch.setenv("OPENAI_API_KEY", "sk-upper")
        cfg = JudgeConfig(provider="OpenAI", model_name="gpt-4o-mini")
        assert cfg.api_key == "sk-upper"

    def test_doubao_alias_resolves_bytedance_key(self, monkeypatch):
        monkeypatch.setenv("BYTEDANCE_API_KEY", "sk-doubao")
        cfg = JudgeConfig(provider="doubao", model_name="doubao-pro")
        assert cfg.api_key == "sk-doubao"


# ── _resolve_base_url ─────────────────────────────────────────────────────────

class TestResolveBaseUrl:
    def test_strips_chat_completions_suffix(self):
        url = _resolve_base_url("openai", "https://api.openai.com/v1/chat/completions")
        assert url == "https://api.openai.com/v1"

    def test_strips_chat_completions_without_leading_slash(self):
        url = _resolve_base_url("openai", "https://api.example.com/v1/chat/completions")
        assert url == "https://api.example.com/v1"

    def test_uses_default_when_no_configured_url(self):
        url = _resolve_base_url("deepseek", None)
        assert "deepseek" in url
        assert "chat/completions" not in url

    def test_passes_through_base_url_without_suffix(self):
        url = _resolve_base_url("openai", "https://custom.example.com/v2")
        assert url == "https://custom.example.com/v2"

    def test_unknown_provider_returns_openai_default(self):
        url = _resolve_base_url("unknown_provider", None)
        assert url == "https://api.openai.com/v1"


# ── _safe_float ───────────────────────────────────────────────────────────────

class TestSafeFloat:
    def test_normal_float(self):
        assert _safe_float(0.75) == 0.75

    def test_rounds_to_4_decimals(self):
        assert _safe_float(0.123456789) == 0.1235

    def test_none_returns_none(self):
        assert _safe_float(None) is None

    def test_nan_returns_none(self):
        import math
        assert _safe_float(float("nan")) is None

    def test_string_returns_none(self):
        assert _safe_float("not-a-number") is None

    def test_zero(self):
        assert _safe_float(0.0) == 0.0

    def test_one(self):
        assert _safe_float(1.0) == 1.0


# ── compute_rouge_recall ──────────────────────────────────────────────────────

class TestComputeRougeRecall:
    def test_perfect_recall(self):
        ref = "Paris is the capital of France"
        ctx = ["Paris is the capital of France and a beautiful city"]
        score = compute_rouge_recall(ref, ctx)
        assert score is not None
        assert score >= 0.8

    def test_low_recall_with_unrelated_text(self):
        ref = "photosynthesis chlorophyll sunlight glucose"
        ctx = ["basketball tournament championship finals"]
        score = compute_rouge_recall(ref, ctx)
        assert score is not None
        assert score < 0.3

    def test_empty_reference_returns_none(self):
        assert compute_rouge_recall("", ["some context"]) is None

    def test_empty_contexts_returns_none(self):
        assert compute_rouge_recall("reference answer", []) is None

    def test_none_reference_returns_none(self):
        assert compute_rouge_recall(None, ["some context"]) is None

    def test_score_in_0_1_range(self):
        ref = "The quick brown fox jumps over the lazy dog"
        ctx = ["The quick brown fox", "lazy dog is sleeping"]
        score = compute_rouge_recall(ref, ctx)
        assert score is not None
        assert 0.0 <= score <= 1.0

    def test_multiple_contexts_combined(self):
        ref = "part one part two"
        ctx = ["part one is here", "part two is there"]
        score_multi = compute_rouge_recall(ref, ctx)
        score_single = compute_rouge_recall(ref, ["unrelated text"])
        assert score_multi > score_single


# ── compute_rouge_recall fallback (no rouge-score) ─────────────────────────────

class TestComputeRougeRecallFallback:
    """Codex P2 修复回归：rouge-score 未安装时 fallback 行为。"""

    def test_fallback_cjk_segmentation(self):
        """中文按字切分：相同字符集合应给出非零 recall（旧实现整段视为一个 token，会得 0）。"""
        with patch("src.services.workflow.eval_judge._ROUGE_AVAILABLE", False):
            ref = "北京是中国首都"
            ctx = ["中国首都是北京"]
            score = compute_rouge_recall(ref, ctx)
        assert score is not None
        assert score == 1.0

    def test_fallback_frequency_capped(self):
        """ref 中重复 token 命中次数受 ctx 频次封顶，不应被 ctx 单次出现满足。"""
        with patch("src.services.workflow.eval_judge._ROUGE_AVAILABLE", False):
            ref = "a a a"
            ctx = ["a"]
            score = compute_rouge_recall(ref, ctx)
        # 旧实现：命中数 = 3，recall = 1.0；新实现：命中数 = min(3, 1) = 1，recall ≈ 0.3333
        assert score is not None
        assert score < 0.5

    def test_fallback_ignores_punctuation(self):
        """标点不会被当作可命中 token，避免噪声。"""
        with patch("src.services.workflow.eval_judge._ROUGE_AVAILABLE", False):
            ref = "hello, world!"
            ctx = ["world hello"]
            score = compute_rouge_recall(ref, ctx)
        assert score == 1.0

    def test_fallback_returns_none_for_empty_inputs(self):
        with patch("src.services.workflow.eval_judge._ROUGE_AVAILABLE", False):
            assert compute_rouge_recall("", ["ctx"]) is None
            assert compute_rouge_recall("ref", []) is None


# ── run_ragas_eval (mocked) ───────────────────────────────────────────────────

class TestRunRagasEval:
    @pytest.fixture
    def sample_data(self):
        return [
            {
                "question": "What is the capital of France?",
                "answer": "Paris is the capital of France.",
                "contexts": ["Paris is the capital city of France."],
                "reference_answer": "Paris",
            },
            {
                "question": "Who wrote Hamlet?",
                "answer": "Shakespeare wrote Hamlet.",
                "contexts": ["Hamlet was written by William Shakespeare."],
                "reference_answer": "William Shakespeare",
            },
        ]

    @pytest.fixture
    def judge_cfg(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        return JudgeConfig(provider="openai", model_name="gpt-4o-mini")

    def _ragas_patches(self, mock_result=None):
        """Context manager that enables RAGAS and mocks the core aevaluate call."""
        mock_eval = AsyncMock(return_value=mock_result)
        return (
            patch("src.services.workflow.eval_judge._RAGAS_AVAILABLE", True),
            patch("src.services.workflow.eval_judge._aevaluate", mock_eval),
            patch("src.services.workflow.eval_judge._llm_factory", return_value=MagicMock()),
            patch("src.services.workflow.eval_judge._AsyncOpenAI"),
            patch("src.services.workflow.eval_judge._SingleTurnSample", MagicMock()),
            patch("src.services.workflow.eval_judge._EvaluationDataset", MagicMock()),
            mock_eval,
        )

    @pytest.mark.asyncio
    async def test_returns_metrics_list_same_length(self, sample_data, judge_cfg):
        import pandas as pd

        mock_result = MagicMock()
        mock_result.to_pandas.return_value = pd.DataFrame([
            {"faithfulness": 0.9, "answer_relevancy": 0.85, "context_precision": 0.75, "context_recall": 0.8},
            {"faithfulness": 0.7, "answer_relevancy": 0.6, "context_precision": 0.5, "context_recall": 0.65},
        ])
        p_avail, p_eval, p_llm, p_openai, p_sample, p_ds, _ = self._ragas_patches(mock_result)
        with p_avail, p_eval, p_llm, p_openai, p_sample, p_ds:
            results = await run_ragas_eval(sample_data, judge_cfg)

        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_maps_ragas_column_names_correctly(self, sample_data, judge_cfg):
        import pandas as pd

        mock_result = MagicMock()
        mock_result.to_pandas.return_value = pd.DataFrame([
            {"faithfulness": 0.9, "answer_relevancy": 0.85, "context_precision": 0.75, "context_recall": 0.8},
            {"faithfulness": 0.7, "answer_relevancy": 0.6, "context_precision": 0.5, "context_recall": 0.65},
        ])
        p_avail, p_eval, p_llm, p_openai, p_sample, p_ds, _ = self._ragas_patches(mock_result)
        with p_avail, p_eval, p_llm, p_openai, p_sample, p_ds:
            results = await run_ragas_eval(sample_data, judge_cfg)

        assert results[0]["answer_relevance"] == pytest.approx(0.85, abs=1e-3)
        assert results[0]["faithfulness"] == pytest.approx(0.9, abs=1e-3)
        assert results[0]["context_precision"] == pytest.approx(0.75, abs=1e-3)
        assert results[0]["context_recall"] == pytest.approx(0.8, abs=1e-3)

    @pytest.mark.asyncio
    async def test_returns_empty_metrics_on_aevaluate_exception(self, sample_data, judge_cfg):
        error_eval = AsyncMock(side_effect=RuntimeError("LLM error"))
        with patch("src.services.workflow.eval_judge._RAGAS_AVAILABLE", True), \
             patch("src.services.workflow.eval_judge._aevaluate", error_eval), \
             patch("src.services.workflow.eval_judge._llm_factory", return_value=MagicMock()), \
             patch("src.services.workflow.eval_judge._AsyncOpenAI"), \
             patch("src.services.workflow.eval_judge._SingleTurnSample", MagicMock()), \
             patch("src.services.workflow.eval_judge._EvaluationDataset", MagicMock()):
            results = await run_ragas_eval(sample_data, judge_cfg)

        assert len(results) == 2
        for r in results:
            assert r["faithfulness"] is None
            assert r["answer_relevance"] is None

    @pytest.mark.asyncio
    async def test_returns_empty_metrics_when_ragas_unavailable(self, sample_data, judge_cfg):
        # _RAGAS_AVAILABLE is already False in test environment (huggingface_hub stubbed)
        results = await run_ragas_eval(sample_data, judge_cfg)
        assert all(r["faithfulness"] is None for r in results)

    @pytest.mark.asyncio
    async def test_pads_results_when_ragas_returns_fewer_rows(self, sample_data, judge_cfg):
        import pandas as pd

        mock_result = MagicMock()
        mock_result.to_pandas.return_value = pd.DataFrame([
            {"faithfulness": 0.9, "answer_relevancy": 0.85, "context_precision": 0.75, "context_recall": 0.8},
        ])
        p_avail, p_eval, p_llm, p_openai, p_sample, p_ds, _ = self._ragas_patches(mock_result)
        with p_avail, p_eval, p_llm, p_openai, p_sample, p_ds:
            results = await run_ragas_eval(sample_data, judge_cfg)

        assert len(results) == 2
        assert results[1]["faithfulness"] is None
