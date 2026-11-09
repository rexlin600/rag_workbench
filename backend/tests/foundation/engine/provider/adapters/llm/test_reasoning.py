"""思考强度厂商映射（engine.provider.reasoning）单测。"""

import pytest


class TestApplyReasoningEffort:
    def test_openai_keeps_enum_passthrough(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {"reasoning_effort": "medium"}, {}, {}
        assert apply_reasoning_effort("openai", "gpt-5", init_kw, model_kw, extra, "medium") is True
        assert init_kw["reasoning_effort"] == "medium"
        assert "thinking" not in model_kw and "enable_thinking" not in extra

    def test_qwen_maps_to_enable_thinking_and_budget(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {"reasoning_effort": "low", "max_tokens": 4096}, {}, {}
        assert apply_reasoning_effort("dashscope", "qwen3.8-flash", init_kw, model_kw, extra, "low") is True
        assert extra["enable_thinking"] is True
        assert extra["thinking_budget"] == 4096
        assert "reasoning_effort" not in init_kw
        # max_tokens 必须 > thinking_budget（4096 不满足 → 自动抬高）
        assert init_kw["max_tokens"] > 4096

    def test_qwen_explicit_budget_not_overridden(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {}, {}, {"thinking_budget": 2048}
        apply_reasoning_effort("qwen", "qwen-max", init_kw, model_kw, extra, "high")
        assert extra["thinking_budget"] == 2048

    def test_anthropic_maps_to_budget_tokens(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {"reasoning_effort": "minimal"}, {}, {}
        apply_reasoning_effort("anthropic", "claude-sonnet-4", init_kw, model_kw, extra, "minimal")
        assert model_kw["thinking"] == {"type": "enabled", "budget_tokens": 1024}
        assert "reasoning_effort" not in init_kw

    def test_gemini_maps_to_thinking_config(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {}, {}, {}
        apply_reasoning_effort("gemini", "gemini-2.5-flash", init_kw, model_kw, extra, "high")
        assert model_kw["thinking_config"] == {"thinking_budget": 16384}

    def test_deepseek_maps_to_thinking_budget_tokens(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {}, {}, {}
        apply_reasoning_effort("deepseek", "deepseek-v4.1-flash", init_kw, model_kw, extra, "medium")
        assert model_kw["thinking"] == {"type": "enabled", "budget_tokens": 8192}
        assert "reasoning_effort" not in init_kw

    def test_unknown_provider_falls_back_to_passthrough(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        init_kw, model_kw, extra = {}, {}, {}
        assert apply_reasoning_effort("vllm-self-hosted", "llama-4", init_kw, model_kw, extra, "low") is True
        assert init_kw["reasoning_effort"] == "low"
        assert "thinking" not in model_kw

    def test_none_effort_is_noop(self):
        from foundation.engine.provider.reasoning import apply_reasoning_effort

        assert apply_reasoning_effort("qwen", "qwen-max", {}, {}, {}, None) is False
        assert apply_reasoning_effort("openai", "gpt-5", {}, {}, {}, "") is False

    @pytest.mark.parametrize(
        "effort,budget",
        [("minimal", 1024), ("low", 4096), ("medium", 8192), ("high", 16384)],
    )
    def test_budget_tiers(self, effort, budget):
        from foundation.engine.provider.reasoning import EFFORT_BUDGETS

        assert EFFORT_BUDGETS[effort] == budget
