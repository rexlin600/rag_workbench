"""Unit tests for ChatService."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.workflow.chat_service import ChatService


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def chat_svc(mock_session):
    return ChatService(mock_session)


# ---------------------------------------------------------------------------
# _normalize_title_text (static method, no async)
# ---------------------------------------------------------------------------

class TestNormalizeTitleText:
    def test_removes_fenced_code_blocks(self):
        text = "```python\nprint('hello')\n```"
        result = ChatService._normalize_title_text(text)
        assert "```" not in result
        assert "print" not in result

    def test_removes_inline_code(self):
        result = ChatService._normalize_title_text("`foo`")
        assert "`" not in result
        assert "foo" in result

    def test_removes_markdown_symbols(self):
        result = ChatService._normalize_title_text("# Header **bold**")
        assert "#" not in result
        assert "*" not in result
        assert "Header" in result
        assert "bold" in result

    def test_removes_markdown_link_syntax(self):
        result = ChatService._normalize_title_text("[click here](http://example.com)")
        assert "[" not in result
        assert "click here" in result

    def test_empty_string_returns_empty(self):
        assert ChatService._normalize_title_text("") == ""

    def test_none_treated_as_empty(self):
        # The implementation does `text or ""`, so None should not crash
        result = ChatService._normalize_title_text(None)
        assert result == ""

    def test_plain_text_unchanged(self):
        result = ChatService._normalize_title_text("hello world")
        assert result == "hello world"

    def test_strips_leading_and_trailing_whitespace(self):
        result = ChatService._normalize_title_text("  hello  ")
        assert result == "hello"


# ---------------------------------------------------------------------------
# _truncate_title (classmethod, no async)
# ---------------------------------------------------------------------------

class TestTruncateTitle:
    def test_ascii_under_limit_unchanged(self):
        result = ChatService._truncate_title("hello", max_width=10)
        assert result == "hello"

    def test_ascii_over_limit_truncated_with_ellipsis(self):
        result = ChatService._truncate_title("hello world", max_width=5)
        assert result.endswith("…")
        # Visible content before ellipsis must fit in 5 width units
        content = result[:-1]  # remove trailing "…"
        assert len(content) <= 5

    def test_cjk_chars_count_as_two(self):
        # "中文" = 2 CJK chars × 2 width units = 4 width units
        # max_width=4 means exactly fits, no ellipsis
        result = ChatService._truncate_title("中文", max_width=4)
        assert result == "中文"

    def test_cjk_truncation_adds_ellipsis(self):
        # "中文测试" = 4 chars × 2 width each = 8 width
        # max_width=4 → only "中文" fits (4 units), then next char (测) adds 2 → 6 > 4
        result = ChatService._truncate_title("中文测试内容", max_width=4)
        assert result.endswith("…")
        assert "中文" in result

    def test_empty_string_returns_empty(self):
        assert ChatService._truncate_title("") == ""

    def test_exact_fit_no_ellipsis(self):
        # ASCII: "abcde" = 5 chars, max_width=5
        result = ChatService._truncate_title("abcde", max_width=5)
        assert result == "abcde"
        assert "…" not in result

    def test_mixed_ascii_and_cjk(self):
        # "a中" = 1 (ASCII) + 2 (CJK) = 3 width
        result = ChatService._truncate_title("a中b", max_width=3)
        # 'a'=1, '中'=2 → total 3, exactly fits; next char 'b'=1 would push to 4 > 3
        assert result.endswith("…")


# ---------------------------------------------------------------------------
# _build_auto_title (classmethod, no async)
# ---------------------------------------------------------------------------

class TestBuildAutoTitle:
    def test_strips_leading_question_prefix(self):
        result = ChatService._build_auto_title("请问一下什么是RAG？")
        assert not result.startswith("请问一下")

    def test_strips_leading_qin_wen(self):
        result = ChatService._build_auto_title("请问RAG是什么？")
        assert not result.startswith("请问")

    def test_strips_trailing_chinese_punctuation(self):
        result = ChatService._build_auto_title("RAG是什么？")
        assert not result.endswith("？")
        assert not result.endswith("。")

    def test_empty_input_returns_default_title(self):
        result = ChatService._build_auto_title("")
        assert result == "新对话"

    def test_whitespace_only_returns_default_title(self):
        result = ChatService._build_auto_title("   ")
        assert result == "新对话"

    def test_normal_question_returns_nonempty_string(self):
        result = ChatService._build_auto_title("向量数据库的使用场景有哪些")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_strips_summarize_verb_prefix(self):
        result = ChatService._build_auto_title("总结一下RAG的优缺点")
        assert not result.startswith("总结")

    def test_colon_extraction(self):
        # "标题：内容" → the part after "：" becomes the title
        result = ChatService._build_auto_title("关于RAG：向量检索技术的应用")
        assert "关于RAG" not in result
        assert "向量检索" in result

    def test_result_respects_max_width(self):
        long_question = "这是一个非常非常长的问题，用来测试标题截断是否正常工作，不应该超过24个宽度单位"
        result = ChatService._build_auto_title(long_question)
        # Width calculation: each CJK char counts as 2
        width = sum(1 if ord(c) <= 0x00FF else 2 for c in result.rstrip("…"))
        assert width <= 24


# ---------------------------------------------------------------------------
# create_session
# ---------------------------------------------------------------------------

class TestCreateSession:
    @pytest.mark.asyncio
    async def test_success_calls_add_flush_refresh(self, chat_svc, mock_session):
        async def _refresh(obj):
            obj.id = 1

        mock_session.refresh.side_effect = _refresh

        session_obj = await chat_svc.create_session(user_id=1, title="My Chat")

        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
        mock_session.refresh.assert_called_once()
        assert session_obj is not None

    @pytest.mark.asyncio
    async def test_returns_chat_session_with_given_title(self, chat_svc, mock_session):
        async def _refresh(obj):
            obj.id = 10

        mock_session.refresh.side_effect = _refresh

        session_obj = await chat_svc.create_session(user_id=2, title="My Topic")

        added_obj = mock_session.add.call_args[0][0]
        assert added_obj.title == "My Topic"

    @pytest.mark.asyncio
    async def test_none_title_defaults_to_new_conversation(self, chat_svc, mock_session):
        async def _refresh(obj):
            obj.id = 5

        mock_session.refresh.side_effect = _refresh

        await chat_svc.create_session(user_id=3, title=None)

        added_obj = mock_session.add.call_args[0][0]
        assert added_obj.title == "新对话"

    @pytest.mark.asyncio
    async def test_empty_title_defaults_to_new_conversation(self, chat_svc, mock_session):
        async def _refresh(obj):
            obj.id = 6

        mock_session.refresh.side_effect = _refresh

        await chat_svc.create_session(user_id=4, title="")

        added_obj = mock_session.add.call_args[0][0]
        assert added_obj.title == "新对话"


# ---------------------------------------------------------------------------
# list_sessions
# ---------------------------------------------------------------------------

class TestListSessions:
    @pytest.mark.asyncio
    async def test_returns_sessions_and_total_count(self, chat_svc, mock_session):
        mock_cs1 = MagicMock()
        mock_cs1.id = 1
        mock_cs2 = MagicMock()
        mock_cs2.id = 2

        # First execute → count query
        count_result = MagicMock()
        count_result.scalar.return_value = 2

        # Second execute → data query
        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = [mock_cs1, mock_cs2]

        mock_session.execute.side_effect = [count_result, items_result]

        sessions, total = await chat_svc.list_sessions(user_id=1, page=1, page_size=20)

        assert total == 2
        assert len(sessions) == 2

    @pytest.mark.asyncio
    async def test_returns_tuple_of_list_and_int(self, chat_svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0
        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = []

        mock_session.execute.side_effect = [count_result, items_result]

        result = await chat_svc.list_sessions(user_id=99, page=1, page_size=10)
        assert isinstance(result, tuple)
        assert isinstance(result[0], list)
        assert isinstance(result[1], int)

    @pytest.mark.asyncio
    async def test_zero_total_when_no_sessions(self, chat_svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = None  # simulate None from DB (falls back to 0)
        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = []

        mock_session.execute.side_effect = [count_result, items_result]

        sessions, total = await chat_svc.list_sessions(user_id=1, page=1, page_size=10)
        assert total == 0
        assert sessions == []


# ---------------------------------------------------------------------------
# update_session
# ---------------------------------------------------------------------------

class TestUpdateSession:
    @pytest.mark.asyncio
    async def test_not_found_returns_none(self, chat_svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await chat_svc.update_session(
            user_id=1, session_id=999, title="New", summary=None
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_found_updates_title_and_returns_session(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Old Title"
        mock_cs.summary = None
        mock_cs.metadata_json = {}

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await chat_svc.update_session(
            user_id=1, session_id=1, title="New Title", summary=None
        )

        assert result is mock_cs
        assert mock_cs.title == "New Title"
        mock_session.flush.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_found_updates_summary(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Title"
        mock_cs.summary = "Old Summary"
        mock_cs.metadata_json = {}

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        await chat_svc.update_session(
            user_id=1, session_id=1, title=None, summary="New Summary"
        )

        assert mock_cs.summary == "New Summary"

    @pytest.mark.asyncio
    async def test_title_source_set_to_manual_when_title_provided(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Old"
        mock_cs.summary = None
        mock_cs.metadata_json = {}

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        await chat_svc.update_session(
            user_id=1, session_id=1, title="New Title", summary=None
        )

        # metadata_json should contain title_source = "manual"
        assert mock_cs.metadata_json.get("title_source") == "manual"

    @pytest.mark.asyncio
    async def test_whitespace_only_title_does_not_overwrite_existing(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Existing Title"
        mock_cs.summary = None
        mock_cs.metadata_json = {}

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        await chat_svc.update_session(
            user_id=1, session_id=1, title="   ", summary=None
        )

        # Stripped whitespace-only title → keep old title
        assert mock_cs.title == "Existing Title"


# ---------------------------------------------------------------------------
# delete_session
# ---------------------------------------------------------------------------

class TestDeleteSession:
    @pytest.mark.asyncio
    async def test_not_found_returns_false(self, chat_svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await chat_svc.delete_session(user_id=1, session_id=999)
        assert result is False

    @pytest.mark.asyncio
    async def test_found_sets_deleted_flag_and_returns_true(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.deleted_flag = False

        # First execute → select ChatSession
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = mock_cs

        # Subsequent executes → update statements (return MagicMock, don't need specifics)
        mock_session.execute.side_effect = [first_result, MagicMock(), MagicMock()]

        result = await chat_svc.delete_session(user_id=1, session_id=1)

        assert result is True
        assert mock_cs.deleted_flag is True
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_found_commits(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.deleted_flag = False

        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = mock_cs

        mock_session.execute.side_effect = [first_result, MagicMock(), MagicMock()]

        await chat_svc.delete_session(user_id=1, session_id=1)

        mock_session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# append_message_pair
# ---------------------------------------------------------------------------

class TestAppendMessagePair:
    @pytest.mark.asyncio
    async def test_session_not_found_returns_false(self, chat_svc, mock_session):
        # First execute returns None for the session lookup
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = first_result

        result = await chat_svc.append_message_pair(
            user_id=1,
            session_id=999,
            user_msg={"role": "user", "content": "hello"},
            assistant_msg={"role": "assistant", "content": "hi"},
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_session_found_adds_messages_and_returns_true(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "新对话"
        mock_cs.metadata_json = {}

        # execute call sequence:
        # 1 → select ChatSession → found
        # 2 → select Message (user dedup check) → not found
        # 3 → select Message (assistant dedup check) → not found
        # 4 → update ChatSession.updated_at
        found_result = MagicMock()
        found_result.scalar_one_or_none.return_value = mock_cs

        not_found_result = MagicMock()
        not_found_result.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [
            found_result,   # session lookup
            not_found_result,  # user msg dedup
            not_found_result,  # assistant msg dedup
            MagicMock(),    # update updated_at
        ]

        # Mock flush to give messages a fake id
        async def _flush():
            pass

        mock_session.flush.side_effect = _flush

        # Patch out _maybe_update_summary to avoid deep chain
        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            result = await chat_svc.append_message_pair(
                user_id=1,
                session_id=1,
                user_msg={"role": "user", "content": "What is RAG?", "client_message_id": "u1"},
                assistant_msg={"role": "assistant", "content": "RAG is...", "client_message_id": "a1"},
            )

        assert result is True
        # Both messages should have been added
        assert mock_session.add.call_count >= 2
