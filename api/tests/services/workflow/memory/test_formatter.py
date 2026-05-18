"""
Tests for memory formatter and summary modules.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.workflow.memory.formatter import _format_turns, format_memory_context

# ---------------------------------------------------------------------------
# _format_turns
# ---------------------------------------------------------------------------

class TestFormatTurns:
    def test_single_turn(self):
        result = _format_turns([("what is RAG?", "RAG is...")])
        assert "Q1: what is RAG?" in result
        assert "A1: RAG is..." in result

    def test_multiple_turns(self):
        result = _format_turns([
            ("q1", "a1"),
            ("q2", "a2"),
        ])
        assert "Q1: q1" in result
        assert "A1: a1" in result
        assert "Q2: q2" in result
        assert "A2: a2" in result

    def test_empty_question_skipped(self):
        result = _format_turns([("", "a1")])
        assert "Q1:" in result
        assert "A1: a1" in result

    def test_empty_answer_omitted(self):
        result = _format_turns([("q1", "")])
        assert "Q1: q1" in result
        assert "A1:" not in result

    def test_both_empty_skipped(self):
        result = _format_turns([("", "")])
        assert result == ""

    def test_none_values_handled(self):
        result = _format_turns([(None, None)])
        assert result == ""

    def test_whitespace_stripped(self):
        result = _format_turns([("  q1  ", "  a1  ")])
        assert "Q1: q1" in result
        assert "A1: a1" in result


# ---------------------------------------------------------------------------
# format_memory_context
# ---------------------------------------------------------------------------

class TestFormatMemoryContext:
    def test_with_summary_and_turns(self):
        result = format_memory_context("Summary text", [("q1", "a1")])
        assert "【会话摘要】" in result
        assert "Summary text" in result
        assert "【相关历史】" in result
        assert "Q1: q1" in result

    def test_summary_only(self):
        result = format_memory_context("Summary text", [])
        assert "Summary text" in result
        assert "【相关历史】" not in result

    def test_turns_only(self):
        result = format_memory_context(None, [("q1", "a1")])
        assert "【相关历史】" in result
        assert "Q1: q1" in result

    def test_empty_summary_with_turns(self):
        result = format_memory_context("   ", [("q1", "a1")])
        assert "Q1: q1" in result

    def test_both_empty(self):
        result = format_memory_context("", [])
        assert result == ""

    def test_both_none(self):
        result = format_memory_context(None, [])
        assert result == ""

    def test_mem_label_present(self):
        result = format_memory_context("Summary", [("q", "a")])
        assert "[mem]" in result

    def test_mem_label_present_summary_only(self):
        """Codex P2 修复回归：仅有摘要时也必须保留 [mem] 标签，否则违反引用契约。"""
        result = format_memory_context("Summary only", [])
        assert "【记忆内容】" in result
        assert "[mem]" in result
        assert "Summary only" in result

    def test_mem_label_absent_when_no_memory(self):
        """空记忆时不应出现 [mem] 包裹块。"""
        result = format_memory_context(None, [])
        assert "[mem]" not in result


# ---------------------------------------------------------------------------
# summary module helpers
# ---------------------------------------------------------------------------

class TestBuildSummaryPrompt:
    def test_with_history(self):
        from src.services.workflow.memory.summary import build_summary_prompt
        result = build_summary_prompt("old summary", "Q: hello\nA: hi")
        assert "old summary" in result
        assert "hello" in result

    def test_no_history(self):
        from src.services.workflow.memory.summary import build_summary_prompt
        result = build_summary_prompt(None, "Q: hello")
        assert "新增对话" in result


class TestBuildModelConfig:
    def test_list_parameters(self):
        from src.services.workflow.memory.summary import _build_model_config
        config = MagicMock()
        config.parameters = [
            {"name": "temperature", "value": 0.7},
            {"name": "base_url", "value": "", "default": "http://localhost"},
        ]
        config.base_url = None
        result = _build_model_config(config)
        assert result["temperature"] == 0.7
        assert result["base_url"] == "http://localhost"

    def test_dict_parameters(self):
        from src.services.workflow.memory.summary import _build_model_config
        config = MagicMock()
        config.parameters = {"temperature": 0.5}
        config.base_url = None
        result = _build_model_config(config)
        assert result["temperature"] == 0.5

    def test_none_parameters(self):
        from src.services.workflow.memory.summary import _build_model_config
        config = MagicMock()
        config.parameters = None
        config.base_url = None
        result = _build_model_config(config)
        assert result == {}

    def test_base_url_override(self):
        from src.services.workflow.memory.summary import _build_model_config
        config = MagicMock()
        config.parameters = {}
        config.base_url = "http://custom"
        result = _build_model_config(config)
        assert result["base_url"] == "http://custom"


class TestGenerateSummary:
    @pytest.mark.asyncio
    async def test_empty_text_returns_none(self):
        from src.services.workflow.memory.summary import generate_summary
        result = await generate_summary(
            llm_config=MagicMock(),
            llm_parameters={},
            summary=None,
            new_turns_text="",
            max_tokens=100,
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_zero_max_tokens_returns_none(self):
        from src.services.workflow.memory.summary import generate_summary
        result = await generate_summary(
            llm_config=MagicMock(),
            llm_parameters={},
            summary=None,
            new_turns_text="some text",
            max_tokens=0,
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_exceeds_max_output_tokens_raises(self):
        from src.services.workflow.memory.summary import generate_summary
        config = MagicMock()
        config.parameters = {}
        config.base_url = None
        config.max_output_tokens = 50

        with pytest.raises(ValueError, match="summary_max_tokens"):
            await generate_summary(
                llm_config=config,
                llm_parameters={},
                summary=None,
                new_turns_text="some text",
                max_tokens=100,
            )

    @pytest.mark.asyncio
    async def test_successful_summary(self):
        from src.services.workflow.memory.summary import generate_summary

        config = MagicMock()
        config.parameters = {}
        config.base_url = None
        config.max_output_tokens = None

        mock_response = MagicMock()
        mock_response.content = "Generated summary text"

        mock_strategy = MagicMock()
        mock_strategy.build_messages.return_value = []
        mock_strategy.chat = AsyncMock(return_value=mock_response)

        with patch("src.services.workflow.memory.summary.LLMStrategyFactory") as factory_cls:
            factory_cls.create.return_value = mock_strategy
            result = await generate_summary(
                llm_config=config,
                llm_parameters={},
                summary="old",
                new_turns_text="Q: hello\nA: hi",
                max_tokens=500,
            )

        assert result == "Generated summary text"

    @pytest.mark.asyncio
    async def test_empty_llm_response_returns_none(self):
        from src.services.workflow.memory.summary import generate_summary

        config = MagicMock()
        config.parameters = {}
        config.base_url = None
        config.max_output_tokens = None

        mock_response = MagicMock()
        mock_response.content = "   "

        mock_strategy = MagicMock()
        mock_strategy.build_messages.return_value = []
        mock_strategy.chat = AsyncMock(return_value=mock_response)

        with patch("src.services.workflow.memory.summary.LLMStrategyFactory") as factory_cls:
            factory_cls.create.return_value = mock_strategy
            result = await generate_summary(
                llm_config=config,
                llm_parameters={},
                summary=None,
                new_turns_text="Q: hello",
                max_tokens=500,
            )

        assert result is None

    @pytest.mark.asyncio
    async def test_with_custom_prompt_template(self):
        from src.services.workflow.memory.summary import generate_summary

        config = MagicMock()
        config.parameters = {}
        config.base_url = None
        config.max_output_tokens = None

        mock_response = MagicMock()
        mock_response.content = "summary"

        mock_strategy = MagicMock()
        mock_strategy.build_messages.return_value = []
        mock_strategy.chat = AsyncMock(return_value=mock_response)

        with patch("src.services.workflow.memory.summary.LLMStrategyFactory") as factory_cls:
            factory_cls.create.return_value = mock_strategy
            result = await generate_summary(
                llm_config=config,
                llm_parameters={},
                summary=None,
                new_turns_text="Q: hello",
                max_tokens=500,
                system_prompt="custom sys",
                user_prompt_template="Context: {context}, Q: {question}",
            )

        assert result == "summary"

    @pytest.mark.asyncio
    async def test_invalid_template_fallback(self):
        from src.services.workflow.memory.summary import generate_summary

        config = MagicMock()
        config.parameters = {}
        config.base_url = None
        config.max_output_tokens = None

        mock_response = MagicMock()
        mock_response.content = "summary"

        mock_strategy = MagicMock()
        mock_strategy.build_messages.return_value = []
        mock_strategy.chat = AsyncMock(return_value=mock_response)

        with patch("src.services.workflow.memory.summary.LLMStrategyFactory") as factory_cls:
            factory_cls.create.return_value = mock_strategy
            result = await generate_summary(
                llm_config=config,
                llm_parameters={},
                summary=None,
                new_turns_text="Q: hello",
                max_tokens=500,
                user_prompt_template="bad template {unknown_key}",
            )

        assert result == "summary"

    @pytest.mark.asyncio
    async def test_llm_max_tokens_cap(self):
        from src.services.workflow.memory.summary import generate_summary

        config = MagicMock()
        config.parameters = {}
        config.base_url = None
        config.max_output_tokens = None

        mock_response = MagicMock()
        mock_response.content = "summary"

        mock_strategy = MagicMock()
        mock_strategy.build_messages.return_value = []
        mock_strategy.chat = AsyncMock(return_value=mock_response)

        with patch("src.services.workflow.memory.summary.LLMStrategyFactory") as factory_cls:
            factory_cls.create.return_value = mock_strategy
            await generate_summary(
                llm_config=config,
                llm_parameters={"max_tokens": 100},
                summary=None,
                new_turns_text="Q: hello",
                max_tokens=500,
            )

        call_kwargs = mock_strategy.chat.call_args
        assert call_kwargs[1]["max_tokens"] == 100
