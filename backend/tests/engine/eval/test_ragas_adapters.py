import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.outputs import Generation, LLMResult
from foundation.domains.eval.services.ragas import compat
from foundation.domains.eval.services.ragas.ragas_adapters import (
    StrategyEmbeddingsAdapter,
    _attach_async_provider_limiter,
    _RagasLLMConfig,
)


def test_ragas_telemetry_defaults_to_opt_out_before_import(monkeypatch):
    """独立 RAGAS 沙箱未加载 .env 时也不得发起匿名网络请求。"""
    monkeypatch.delenv("RAGAS_DO_NOT_TRACK", raising=False)
    compat.ensure_ragas_importable()

    assert os.environ["RAGAS_DO_NOT_TRACK"] == "true"
    # 直接覆盖 RAGAS 的 HTTP 边界，防止今后只保留环境变量却改变实际行为。
    from ragas import _analytics

    _analytics.do_not_track.cache_clear()
    event = _analytics.LLMUsageEvent(
        provider="diagnostic", model="diagnostic", llm_type="single"
    )
    with patch("ragas._analytics.requests.post") as post:
        _analytics.track(event)
    assert post.call_count == 0


@pytest.mark.asyncio
async def test_async_query_embedding_uses_bounded_executor_with_provider():
    strategy = MagicMock()
    strategy.provider = "alibaba"
    strategy.embed = MagicMock()
    adapter = StrategyEmbeddingsAdapter(strategy, 1024)

    with patch(
        "foundation.domains.eval.services.ragas.ragas_adapters.run_query_embedding",
        new_callable=AsyncMock,
        return_value=[0.1] * 1024,
    ) as run:
        result = await adapter.aembed_query("question")

    assert len(result) == 1024
    run.assert_awaited_once_with(
        strategy.embed, "question", 1024, provider="alibaba"
    )


@pytest.mark.asyncio
async def test_async_document_embedding_uses_bounded_executor_with_provider():
    strategy = MagicMock()
    strategy.provider = "zhipuai"
    strategy.embed_batch = MagicMock()
    adapter = StrategyEmbeddingsAdapter(strategy, 1024)

    with patch(
        "foundation.domains.eval.services.ragas.ragas_adapters.run_query_embedding",
        new_callable=AsyncMock,
        return_value=[[0.1] * 1024],
    ) as run:
        result = await adapter.aembed_documents(["context"])

    assert len(result) == 1
    run.assert_awaited_once_with(
        strategy.embed_batch, ["context"], 1024, provider="zhipuai"
    )


@pytest.mark.asyncio
async def test_ragas_limiter_wraps_each_real_async_request(monkeypatch):
    monkeypatch.setenv("LLM_CONCURRENCY_RAGASTEST", "1")

    class FakeChatModel:
        def __init__(self):
            self.active = 0
            self.peak = 0

        async def _agenerate_with_cache(self, value):
            self.active += 1
            self.peak = max(self.peak, self.active)
            await asyncio.sleep(0.02)
            self.active -= 1
            return value

    model = _attach_async_provider_limiter(FakeChatModel(), "ragastest")
    results = await asyncio.gather(
        model._agenerate_with_cache("a"),
        model._agenerate_with_cache("b"),
    )

    assert results == ["a", "b"]
    assert model.peak == 1
    assert model._ragwb_provider_limited is True


def test_ragas_config_disables_alibaba_incremental_output():
    source = MagicMock()
    source.provider = "Alibaba"
    source.provider_extra = {}
    source.default_parameters = {}

    config = _RagasLLMConfig(source)

    assert config.disable_incremental_output is True


def test_ragas_config_exposes_client_timeout_and_retry_overrides():
    source = MagicMock()
    source.provider = "Alibaba"
    source.provider_extra = {}
    source.default_parameters = {}

    config = _RagasLLMConfig(source, request_timeout=30, max_retries=0)

    assert config.request_timeout_override == 30
    assert config.max_retries_override == 0


def test_ragas_marks_openai_length_finish_as_incomplete_structured_output():
    """mock 供应商命中 token 上限时，RAGAS 会把该指标判为未完成。"""
    compat.ensure_ragas_importable()
    from ragas.llms import LangchainLLMWrapper

    wrapper = LangchainLLMWrapper(MagicMock())
    truncated = LLMResult(
        generations=[[
            Generation(
                text='{"statements": ["未闭合的长输出',
                generation_info={"finish_reason": "length"},
            )
        ]]
    )
    complete = LLMResult(
        generations=[[
            Generation(
                text='{"statements": ["完整输出"]}',
                generation_info={"finish_reason": "stop"},
            )
        ]]
    )

    assert wrapper.is_finished(truncated) is False
    assert wrapper.is_finished(complete) is True
