from rag_workbench.utils.memory_format_util import (
    format_memory_context,
    format_planner_history,
    _format_turns,
)


class TestFormatTurns:
    def test_single_turn_with_question_and_answer(self):
        turns = [("问题一", "答案一")]
        result = _format_turns(turns)
        assert "Q1: 问题一" in result
        assert "A1: 答案一" in result

    def test_multiple_turns_numbered_correctly(self):
        turns = [("Q", "A"), ("Q2", "A2")]
        result = _format_turns(turns)
        assert "Q1:" in result
        assert "Q2:" in result

    def test_turn_with_empty_answer_omits_answer_line(self):
        turns = [("问题", "")]
        result = _format_turns(turns)
        assert "Q1: 问题" in result
        assert "A1:" not in result

    def test_turn_with_none_question_and_none_answer_skipped(self):
        turns = [(None, None)]
        result = _format_turns(turns)
        assert result == ""

    def test_empty_turns_returns_empty_string(self):
        assert _format_turns([]) == ""

    def test_whitespace_only_turn_is_skipped(self):
        turns = [("  ", "  ")]
        result = _format_turns(turns)
        assert result == ""

    def test_turn_with_leading_whitespace_stripped(self):
        turns = [("  问题  ", "  答案  ")]
        result = _format_turns(turns)
        assert "Q1: 问题" in result
        assert "A1: 答案" in result


class TestFormatMemoryContext:
    def test_both_empty_returns_empty_string(self):
        result = format_memory_context(None, [])
        assert result == ""

    def test_summary_only_renders_header_and_summary(self):
        result = format_memory_context("这是摘要", [])
        assert "【记忆内容】" in result
        assert "【会话摘要】" in result
        assert "这是摘要" in result
        assert "【相关历史】" not in result

    def test_turns_only_renders_header_and_history(self):
        turns = [("问题", "答案")]
        result = format_memory_context(None, turns)
        assert "【记忆内容】" in result
        assert "【相关历史】" in result
        assert "【会话摘要】" not in result

    def test_both_summary_and_turns_renders_all_sections(self):
        turns = [("问题", "答案")]
        result = format_memory_context("摘要内容", turns)
        assert "【记忆内容】" in result
        assert "【会话摘要】" in result
        assert "【相关历史】" in result

    def test_mem_tag_included_when_content_exists(self):
        result = format_memory_context("摘要", [])
        assert "[mem]" in result

    def test_whitespace_only_summary_treated_as_empty(self):
        result = format_memory_context("   ", [])
        assert result == ""

    def test_summary_stripped_before_render(self):
        result = format_memory_context("  摘要内容  ", [])
        assert "摘要内容" in result
        assert "  摘要内容  " not in result

    def test_sections_joined_with_double_newline(self):
        result = format_memory_context("摘要", [("问", "答")])
        assert "\n\n" in result


class TestFormatPlannerHistory:
    def test_labels_user_and_untrusted_assistant(self):
        result = format_planner_history([("韩立是如何秒杀天哭的", "元婴中期顶峰")])
        assert "用户: 韩立是如何秒杀天哭的" in result
        assert "助手（事实可能有误，禁止写入检索句）: 元婴中期顶峰" in result
        assert "Q1:" not in result
