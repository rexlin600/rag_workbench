"""
MemoryBuilder._load_recent_turns 滑动窗口单元测试

覆盖场景：
- 空历史记录 → []
- turns=0 → 直接返回 []
- 仅有当前用户问题（无匹配的 assistant 回复）→ []
- 1 轮对话 + 当前问题 → 返回 1 对
- 3 轮对话 + 当前问题，turns=2 → 返回最近 2 对（时间正序）
- 结果按时间正序排列（最旧的轮次在前）
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.services.workflow.memory.builder import MemoryBuilder


def _make_msg(msg_id: int, role: str, content: str):
    m = MagicMock()
    m.id = msg_id
    m.role = role
    m.content = content
    m.deleted_flag = False
    return m


def _make_session(rows):
    """返回 mock session，execute() 给出指定 rows"""
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = rows
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)
    return mock_session


class TestLoadRecentTurns:
    @pytest.mark.asyncio
    async def test_empty_history_returns_empty(self):
        builder = MemoryBuilder(_make_session([]))
        result = await builder._load_recent_turns(session_id=1, turns=3)
        assert result == []

    @pytest.mark.asyncio
    async def test_turns_zero_returns_empty_without_db_query(self):
        mock_session = AsyncMock()
        builder = MemoryBuilder(mock_session)
        result = await builder._load_recent_turns(session_id=1, turns=0)
        assert result == []
        # turns=0 时不应查询数据库
        mock_session.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_only_current_question_returns_empty(self):
        """最新消息是未匹配 assistant 的 user 问题（当前问题），应跳过"""
        rows = [_make_msg(1, "user", "current question")]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=1)
        assert result == []

    @pytest.mark.asyncio
    async def test_one_qa_pair_returned(self):
        """1 轮历史 + 当前问题 → 返回 1 对"""
        # DESC 顺序：当前问题在最前
        rows = [
            _make_msg(3, "user", "current question"),
            _make_msg(2, "assistant", "answer to q1"),
            _make_msg(1, "user", "question 1"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=1)

        assert len(result) == 1
        assert result[0]["q"] == "question 1"
        assert result[0]["a"] == "answer to q1"
        assert result[0]["q_id"] == 1
        assert result[0]["a_id"] == 2

    @pytest.mark.asyncio
    async def test_turns_limit_respected(self):
        """3 轮历史 + 当前问题，turns=2 → 只返回最近 2 对"""
        rows = [
            _make_msg(7, "user", "current question"),
            _make_msg(6, "assistant", "answer to q3"),
            _make_msg(5, "user", "question 3"),
            _make_msg(4, "assistant", "answer to q2"),
            _make_msg(3, "user", "question 2"),
            _make_msg(2, "assistant", "answer to q1"),
            _make_msg(1, "user", "question 1"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=2)

        assert len(result) == 2
        # 最近 2 轮：q2 和 q3
        assert result[0]["q"] == "question 2"
        assert result[1]["q"] == "question 3"

    @pytest.mark.asyncio
    async def test_result_is_chronological_order(self):
        """结果按时间正序排列（最旧的轮次排在前面）"""
        rows = [
            _make_msg(5, "user", "current question"),
            _make_msg(4, "assistant", "answer 2"),
            _make_msg(3, "user", "question 2"),
            _make_msg(2, "assistant", "answer 1"),
            _make_msg(1, "user", "question 1"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=5)

        assert len(result) == 2
        # 时间正序：question 1 先，question 2 后
        assert result[0]["q"] == "question 1"
        assert result[1]["q"] == "question 2"

    @pytest.mark.asyncio
    async def test_no_history_only_assistant_message(self):
        """只有 assistant 消息，没有配对的 user 问题 → []"""
        rows = [
            _make_msg(1, "assistant", "some answer"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=3)
        # pending_answer 设置后没有遇到 user 消息，collected 为空
        assert result == []

    @pytest.mark.asyncio
    async def test_exact_turns_match(self):
        """历史轮数恰好等于 turns 时全部返回"""
        rows = [
            _make_msg(5, "user", "current question"),
            _make_msg(4, "assistant", "answer 2"),
            _make_msg(3, "user", "question 2"),
            _make_msg(2, "assistant", "answer 1"),
            _make_msg(1, "user", "question 1"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=2)
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_turns_larger_than_available_history(self):
        """请求的 turns 超过实际历史轮数时，返回全部可用轮次"""
        rows = [
            _make_msg(3, "user", "current question"),
            _make_msg(2, "assistant", "answer 1"),
            _make_msg(1, "user", "question 1"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_recent_turns(session_id=1, turns=10)
        # 实际只有 1 轮，turns=10 不应崩溃
        assert len(result) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
