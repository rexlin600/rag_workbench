import asyncio

import pytest
from types import SimpleNamespace

from foundation.domains.eval.services.ragas.compat import ensure_ragas_importable

ensure_ragas_importable()

from ragas.metrics._context_precision import QAC, Verification
from foundation.domains.eval.services.ragas.metrics import (
    ConfiguredContextPrecision,
    ConfiguredContextPrecisionPrompt,
    PartialUsefulContextPrecision,
    build_offline_metrics,
)
from foundation.domains.eval.services.ragas.ragas_adapters import _RagasLLMConfig
from foundation.domains.ai_config.schemas.runtime_config import PromptTemplateRuntime


class _FakeRagasLLM:
    """占位对象：build_offline_metrics 只把它塞进 metric 实例，不调用。"""


def _sample_eval_template(system="你是一个评测助手"):
    return PromptTemplateRuntime(
        id=71,
        template_code="ragas_context_precision_v1",
        template_name="ragas_context_precision_v1",
        template_type=20,
        language=1,
        version="1.0.0",
        system_prompt=system,
        user_prompt_template="Q: {{question}}\nC: {{context}}\nA: {{answer}}",
        variables={"question": "string", "context": "string", "answer": "string"},
        example_input=None,
        example_output=None,
        description="RAGAS eval template",
        is_enabled=True,
        deleted_flag=False,
    )


# ── ContextPrecision 配置驱动提示词 ───────────────────────────────────────────


def test_metric_name_kept_for_score_mapping():
    """metric.name 必须保持 context_precision，否则 aevaluate 分数列对不上。"""
    metric = ConfiguredContextPrecision(llm=_FakeRagasLLM(), template=_sample_eval_template())
    assert metric.name == "context_precision"
    assert PartialUsefulContextPrecision is ConfiguredContextPrecision


def test_configured_prompt_renders_runtime_template():
    """Prompt 必须由外部 PromptTemplateRuntime 动态渲染，严格杜绝代码写死。"""
    template = _sample_eval_template(system="Judge rules...")
    prompt = ConfiguredContextPrecisionPrompt(template)
    assert prompt.name == "context_precision"

    # None data returns empty
    assert prompt.to_string(None) == ""

    # Valid QAC renders system prompt + user template
    qac = QAC(question="问题1", context="上下文1", answer="回答1")
    rendered = prompt.to_string(qac)
    assert "Judge rules..." in rendered
    assert "Q: 问题1" in rendered
    assert "C: 上下文1" in rendered
    assert "A: 回答1" in rendered
    assert rendered.endswith("Output: ")


def test_configured_prompt_without_system_prompt():
    template = _sample_eval_template(system="")
    prompt = ConfiguredContextPrecisionPrompt(template)
    qac = QAC(question="Q", context="C", answer="A")
    rendered = prompt.to_string(qac)
    assert rendered == "Q: Q\nC: C\nA: A\n\nOutput: "


def test_build_offline_metrics_requires_prompt_template_when_context_included():
    """如果包含上下文指标但未提供提示词模板，必须显式抛出 ValueError，严禁 fallback 到代码写死。"""
    with pytest.raises(ValueError, match="评测任务必须提供配置的提示词模板"):
        build_offline_metrics(_FakeRagasLLM(), None, eval_prompt_template=None)


def test_build_offline_metrics_uses_configured_precision():
    tpl = _sample_eval_template()
    metrics = build_offline_metrics(_FakeRagasLLM(), None, eval_prompt_template=tpl)
    assert set(metrics) == {"faithfulness", "context_precision", "context_recall"}
    assert isinstance(metrics["context_precision"], ConfiguredContextPrecision)
    assert metrics["context_precision"].context_precision_prompt.template is tpl


@pytest.mark.asyncio
async def test_context_precision_is_bounded_to_two_judge_calls(monkeypatch):
    class _Prompt:
        active = 0
        peak = 0

        async def generate_multiple(self, **_kwargs):
            self.active += 1
            self.peak = max(self.peak, self.active)
            await asyncio.sleep(0.01)
            self.active -= 1
            return [Verification(reason="ok", verdict=1)]

    monkeypatch.setenv("EVAL_RAGAS_CONTEXT_PRECISION_CONCURRENCY", "99")
    metric = ConfiguredContextPrecision(llm=_FakeRagasLLM(), template=_sample_eval_template())
    prompt = _Prompt()
    metric.context_precision_prompt = prompt

    score = await metric._ascore({
        "user_input": "Q",
        "retrieved_contexts": ["C1", "C2", "C3", "C4"],
        "reference": "A",
    }, callbacks=None)

    assert score == pytest.approx(1.0)
    assert prompt.peak == 2


# ── 评分链参数唯一入口（编排配置） ───────────────────────────────────────────


def _fake_llm_config(default_parameters=None, provider_extra=None, provider="alibaba"):
    return SimpleNamespace(
        default_parameters=default_parameters or {},
        provider_extra=provider_extra or {},
        provider=provider,
    )


def test_model_default_parameters_pass_through_unchanged():
    """无覆盖时模型参数原样生效，评分链不做隐藏改写（无温度收敛/环境变量覆盖）。"""
    cfg = _RagasLLMConfig(_fake_llm_config({"temperature": 0.7, "top_p": 0.8}))
    assert cfg.default_parameters["temperature"] == 0.7
    assert cfg.default_parameters["top_p"] == 0.8


def test_flat_override_respects_explicit_temperature():
    cfg = _RagasLLMConfig(
        _fake_llm_config({"temperature": 0.7}),
        param_overrides={"temperature": 0.2},
    )
    assert cfg.default_parameters["temperature"] == 0.2


def test_two_level_override_shape_normalized():
    cfg = _RagasLLMConfig(
        _fake_llm_config({"temperature": 0.7}),
        param_overrides={
            "default_parameters": {"temperature": 0.1, "top_p": 0.9},
            "provider_extra": {"enable_thinking": True, "top_k": 5},
        },
    )
    assert cfg.default_parameters["temperature"] == 0.1
    assert cfg.default_parameters["top_p"] == 0.9
    # 覆盖里的 thinking 键被剥掉后，alibaba 分支会显式关闭（True→False）而非透传
    assert cfg.provider_extra["enable_thinking"] is False
    assert cfg.provider_extra["top_k"] == 5


def test_max_tokens_is_not_silently_truncated_when_unset():
    cfg = _RagasLLMConfig(_fake_llm_config({"max_tokens": 2000}))
    assert "max_tokens" not in cfg.default_parameters


def test_explicit_ragas_max_tokens_is_respected_without_4096_clamp():
    cfg = _RagasLLMConfig(
        _fake_llm_config({"max_tokens": 2000}),
        ragas_max_tokens=8192,
    )
    assert cfg.default_parameters["max_tokens"] == 8192
