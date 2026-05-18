"""Unit tests for ChatService."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.workflow.chat_service import ChatService

# ---------------------------------------------------------------------------
# Fixtures & helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def chat_svc(mock_session):
    return ChatService(mock_session)


def _make_mock_db_session(*execute_returns):
    """Create a mock AsyncSession with execute returning values in sequence."""
    sess = MagicMock()
    sess.execute = AsyncMock(side_effect=list(execute_returns))
    sess.commit = AsyncMock()
    sess.rollback = AsyncMock()
    sess.add = MagicMock()
    return sess


def _make_asl_mock(*sessions):
    """Return a mock for AsyncSessionLocal that yields each session in sequence."""
    cms = []
    for s in sessions:
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=s)
        cm.__aexit__ = AsyncMock(return_value=None)
        cms.append(cm)
    return MagicMock(side_effect=cms)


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

        await chat_svc.create_session(user_id=2, title="My Topic")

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


# ---------------------------------------------------------------------------
# get_messages
# ---------------------------------------------------------------------------

class TestGetMessages:
    @pytest.mark.asyncio
    async def test_returns_reversed_items_with_pagination(self, chat_svc, mock_session):
        # Code fetches limit+1 rows to detect has_more
        msg1 = MagicMock()
        msg1.id = 1
        msg2 = MagicMock()
        msg2.id = 2
        msg3 = MagicMock()
        msg3.id = 3  # extra row to signal has_more

        count_result = MagicMock()
        count_result.scalar.return_value = 3

        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = [msg3, msg2, msg1]  # desc

        mock_session.execute.side_effect = [count_result, items_result]

        messages, total, has_more, next_id = await chat_svc.get_messages(
            user_id=1, session_id=1, page_size=2
        )

        assert total == 3
        assert has_more is True
        assert next_id == 2  # last item of the page (desc: [msg3, msg2], last.id=2)
        assert len(messages) == 2
        assert messages[0].id == 2  # reversed: [msg2, msg3] after slicing to [msg3, msg2]

    @pytest.mark.asyncio
    async def test_before_id_filter(self, chat_svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 1

        items_result = MagicMock()
        msg = MagicMock()
        msg.id = 5
        items_result.scalars.return_value.all.return_value = [msg]

        mock_session.execute.side_effect = [count_result, items_result]

        messages, total, has_more, next_id = await chat_svc.get_messages(
            user_id=1, session_id=1, page_size=10, before_id=10
        )

        assert total == 1
        assert has_more is False
        assert next_id is None

    @pytest.mark.asyncio
    async def test_empty_result(self, chat_svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = []

        mock_session.execute.side_effect = [count_result, items_result]

        messages, total, has_more, next_id = await chat_svc.get_messages(
            user_id=1, session_id=1
        )

        assert messages == []
        assert total == 0


# ---------------------------------------------------------------------------
# get_retrieval_details
# ---------------------------------------------------------------------------

class TestGetRetrievalDetails:
    @pytest.mark.asyncio
    async def test_returns_details(self, chat_svc, mock_session):
        detail1 = MagicMock()
        detail1.id = 1
        detail2 = MagicMock()
        detail2.id = 2

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [detail1, detail2]
        mock_session.execute.return_value = mock_result

        details = await chat_svc.get_retrieval_details(
            user_id=1, session_id=1, message_id=10
        )
        assert len(details) == 2

    @pytest.mark.asyncio
    async def test_empty_result(self, chat_svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        details = await chat_svc.get_retrieval_details(
            user_id=1, session_id=1, message_id=999
        )
        assert details == []


# ---------------------------------------------------------------------------
# list_questions
# ---------------------------------------------------------------------------

class TestListQuestions:
    @pytest.mark.asyncio
    async def test_returns_questions_with_pagination(self, chat_svc, mock_session):
        msg1 = MagicMock()
        msg1.id = 1
        msg1.content = "hello"
        msg1.created_at = "2024-01-01"
        msg2 = MagicMock()
        msg2.id = 3
        msg2.content = "world"
        msg2.created_at = "2024-01-02"

        count_result = MagicMock()
        count_result.scalar.return_value = 2

        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = [msg2, msg1]

        mock_session.execute.side_effect = [count_result, items_result]

        payload, total, has_more, next_id = await chat_svc.list_questions(
            user_id=1, session_id=1, page_size=1
        )

        assert total == 2
        assert has_more is True
        assert next_id == 3
        assert len(payload) == 1  # limited to page_size=1

    @pytest.mark.asyncio
    async def test_before_id_filter(self, chat_svc, mock_session):
        msg = MagicMock()
        msg.id = 5
        msg.content = "test"
        msg.created_at = "2024-01-01"

        count_result = MagicMock()
        count_result.scalar.return_value = 1
        items_result = MagicMock()
        items_result.scalars.return_value.all.return_value = [msg]

        mock_session.execute.side_effect = [count_result, items_result]

        payload, total, has_more, next_id = await chat_svc.list_questions(
            user_id=1, session_id=1, before_id=10
        )

        assert total == 1


# ---------------------------------------------------------------------------
# append_message
# ---------------------------------------------------------------------------

class TestAppendMessage:
    @pytest.mark.asyncio
    async def test_session_not_found_returns_none(self, chat_svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await chat_svc.append_message(
            user_id=1, session_id=999, message={"role": "user", "content": "hi"}
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_user_message_triggers_auto_title(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "新对话"
        mock_cs.metadata_json = {}

        found = MagicMock()
        found.scalar_one_or_none.return_value = mock_cs
        no_dedup = MagicMock()
        no_dedup.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [found, no_dedup, MagicMock()]

        async def _flush():
            pass
        mock_session.flush.side_effect = _flush

        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            await chat_svc.append_message(
                user_id=1, session_id=1,
                message={"role": "user", "content": "向量数据库是什么？"},
            )

        assert mock_cs.title != "新对话"
        mock_session.add.assert_called()

    @pytest.mark.asyncio
    async def test_assistant_message_persists_retrieval_details(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Test Session"
        mock_cs.metadata_json = {}

        found = MagicMock()
        found.scalar_one_or_none.return_value = mock_cs
        no_dedup = MagicMock()
        no_dedup.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [found, no_dedup, MagicMock()]

        async def _flush():
            pass
        mock_session.flush.side_effect = _flush

        assistant_msg = {
            "role": "assistant",
            "content": "answer",
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "doc1", "title": "Doc 1", "content": "text1", "score": 0.9}
                    ]
                }
            },
        }

        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            await chat_svc.append_message(
                user_id=1, session_id=1, message=assistant_msg,
            )

        mock_session.add.assert_called()

    @pytest.mark.asyncio
    async def test_dedup_by_client_message_id_returns_existing(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Test"
        mock_cs.metadata_json = {}

        existing_msg = MagicMock()
        existing_msg.id = 42

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_cs

        dedup_result = MagicMock()
        dedup_result.scalar_one_or_none.return_value = existing_msg

        mock_session.execute.side_effect = [session_result, dedup_result]

        result = await chat_svc.append_message(
            user_id=1, session_id=1,
            message={"role": "user", "content": "hi", "client_message_id": "c1"},
        )

        assert result is existing_msg

    @pytest.mark.asyncio
    async def test_no_client_message_id_skips_dedup(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Existing Title"
        mock_cs.metadata_json = {}

        found = MagicMock()
        found.scalar_one_or_none.return_value = mock_cs

        mock_session.execute.side_effect = [found, MagicMock()]

        async def _flush():
            pass
        mock_session.flush.side_effect = _flush

        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            await chat_svc.append_message(
                user_id=1, session_id=1,
                message={"role": "user", "content": "hi"},
            )

        mock_session.add.assert_called()


# ---------------------------------------------------------------------------
# append_message_pair additional paths
# ---------------------------------------------------------------------------

class TestAppendMessagePairExtra:
    @pytest.mark.asyncio
    async def test_dedup_user_message_reuses_existing(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Existing"
        mock_cs.metadata_json = {}

        existing_user = MagicMock()
        existing_user.id = 10

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_cs

        user_dedup = MagicMock()
        user_dedup.scalar_one_or_none.return_value = existing_user

        assistant_dedup = MagicMock()
        assistant_dedup.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [
            session_result, user_dedup, assistant_dedup, MagicMock()
        ]

        async def _flush():
            pass
        mock_session.flush.side_effect = _flush

        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            result = await chat_svc.append_message_pair(
                user_id=1, session_id=1,
                user_msg={"role": "user", "content": "hi", "client_message_id": "u1"},
                assistant_msg={"role": "assistant", "content": "hey"},
            )

        assert result is True

    @pytest.mark.asyncio
    async def test_auto_title_generated_for_new_session(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "新对话"
        mock_cs.metadata_json = {}

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_cs

        no_result = MagicMock()
        no_result.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [
            session_result, no_result, no_result, MagicMock()
        ]

        async def _flush():
            pass
        mock_session.flush.side_effect = _flush

        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            await chat_svc.append_message_pair(
                user_id=1, session_id=1,
                user_msg={"role": "user", "content": "什么是RAG技术？"},
                assistant_msg={"role": "assistant", "content": "RAG是..."},
            )

        assert mock_cs.title != "新对话"

    @pytest.mark.asyncio
    async def test_retrieval_details_persisted_for_assistant(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Existing"
        mock_cs.metadata_json = {}

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_cs

        no_result = MagicMock()
        no_result.scalar_one_or_none.return_value = None

        mock_session.execute.side_effect = [
            session_result, no_result, no_result, MagicMock()
        ]

        async def _flush():
            pass
        mock_session.flush.side_effect = _flush

        assistant_msg = {
            "role": "assistant",
            "content": "answer",
            "statistics_data": {
                "search_results_full": {
                    "results": [
                        {"id": 1, "title": "Doc", "content": "text", "score": 0.9}
                    ]
                }
            },
        }

        with patch.object(chat_svc, "_maybe_update_summary", new=AsyncMock()):
            result = await chat_svc.append_message_pair(
                user_id=1, session_id=1,
                user_msg={"role": "user", "content": "question"},
                assistant_msg=assistant_msg,
            )

        assert result is True


# ---------------------------------------------------------------------------
# _format_turns_for_summary
# ---------------------------------------------------------------------------

class TestFormatTurnsForSummary:
    def test_formats_user_and_assistant(self):
        msgs = [
            MagicMock(role="user", content="Q1"),
            MagicMock(role="assistant", content="A1"),
            MagicMock(role="user", content="Q2"),
        ]
        result = ChatService._format_turns_for_summary(msgs)
        assert "Q: Q1" in result
        assert "A: A1" in result
        assert "Q: Q2" in result

    def test_skips_unknown_roles(self):
        msgs = [
            MagicMock(role="user", content="Q1"),
            MagicMock(role="system", content="sys"),
        ]
        result = ChatService._format_turns_for_summary(msgs)
        assert "Q: Q1" in result
        assert "system" not in result

    def test_empty_list_returns_empty(self):
        result = ChatService._format_turns_for_summary([])
        assert result == ""

    def test_none_role_treated_as_unknown(self):
        msgs = [MagicMock(role=None, content="hello")]
        result = ChatService._format_turns_for_summary(msgs)
        assert result == ""


# ---------------------------------------------------------------------------
# _persist_retrieval_details
# ---------------------------------------------------------------------------

class TestPersistRetrievalDetails:
    def test_no_stats_no_add(self, chat_svc, mock_session):
        chat_svc._persist_retrieval_details(1, {"role": "assistant", "content": "hi"})
        mock_session.add.assert_not_called()

    def test_no_search_results_no_add(self, chat_svc, mock_session):
        chat_svc._persist_retrieval_details(1, {
            "statistics_data": {"search_results": {}}
        })
        mock_session.add.assert_not_called()

    def test_persists_results(self, chat_svc, mock_session):
        chat_svc._persist_retrieval_details(1, {
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "doc1", "title": "Title", "content": "text", "score": 0.9},
                        {"id": 2, "title": "T2", "custom_fields": {"text": "ct"}, "score": 0.8},
                    ]
                }
            }
        })
        assert mock_session.add.call_count == 2

    def test_skips_non_dict_results(self, chat_svc, mock_session):
        chat_svc._persist_retrieval_details(1, {
            "statistics_data": {
                "search_results": {
                    "results": ["not a dict", 42, None]
                }
            }
        })
        mock_session.add.assert_not_called()

    def test_uses_rerank_score_when_available(self, chat_svc, mock_session):
        chat_svc._persist_retrieval_details(1, {
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "d1", "rerank_score": 0.95, "score": 0.7, "content": "c"},
                    ]
                }
            }
        })
        assert mock_session.add.call_count == 1

    def test_fallback_to_metadata_text(self, chat_svc, mock_session):
        chat_svc._persist_retrieval_details(1, {
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "d1", "score": 0.5, "metadata": {"text": "meta text"}},
                    ]
                }
            }
        })
        assert mock_session.add.call_count == 1


# ---------------------------------------------------------------------------
# update_session extra paths
# ---------------------------------------------------------------------------

class TestUpdateSessionExtra:
    @pytest.mark.asyncio
    async def test_metadata_update_without_title(self, chat_svc, mock_session):
        mock_cs = MagicMock()
        mock_cs.title = "Existing"
        mock_cs.summary = None
        mock_cs.metadata_json = {}

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        await chat_svc.update_session(
            user_id=1, session_id=1,
            title=None, summary=None,
            metadata={"key": "value"},
        )

        assert mock_cs.metadata_json.get("key") == "value"


# ---------------------------------------------------------------------------
# _maybe_update_summary
# ---------------------------------------------------------------------------

class TestMaybeUpdateSummary:
    @pytest.mark.asyncio
    async def test_skips_when_memory_disabled(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        mock_resolver.resolve_active = AsyncMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = False
        mock_resolver.resolve_active.return_value = resolved

        with patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

        mock_session.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_when_no_fast_llm(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = None
        mock_resolver.resolve_active.return_value = resolved
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        with patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

    @pytest.mark.asyncio
    async def test_skips_when_session_not_found(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock()
        mock_resolver.resolve_active.return_value = resolved
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = session_result

        with patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=999)

    @pytest.mark.asyncio
    async def test_skips_when_no_new_messages(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock()
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = []

        phase1 = _make_mock_db_session(session_result, msg_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

    @pytest.mark.asyncio
    async def test_skips_when_no_summary_binding(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock()
        resolved.fast_llm_config.prompt_template_config = [
            MagicMock(category=2, enabled=True)  # not category=1
        ]
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        phase1 = _make_mock_db_session(session_result, msg_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

    @pytest.mark.asyncio
    async def test_skips_when_summary_max_tokens_zero(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock()
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=0)
        resolved.fast_llm_config.prompt_template_config = [binding]
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        phase1 = _make_mock_db_session(session_result, msg_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

    @pytest.mark.asyncio
    async def test_skips_on_overflow_below_threshold(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock()
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=500, summary_update="on_overflow")
        resolved.fast_llm_config.prompt_template_config = [binding]
        resolved.memory_config.related_top_n = 5
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        phase1 = _make_mock_db_session(session_result, msg_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

    @pytest.mark.asyncio
    async def test_on_overflow_triggers_summary(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock(provider="test", model_name="model")
        resolved.fast_llm.llm_parameters = {}
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=500,
                            summary_update="on_overflow", prompt_template_id=None)
        resolved.fast_llm_config.prompt_template_config = [binding]
        resolved.memory_config.related_top_n = 1
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        mock_session_row.summary = "old summary"
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        # Phase 1: reads ChatSession + Messages; Phase 3: reads ChatSession for write-back
        phase1 = _make_mock_db_session(session_result, msg_result)
        phase3 = _make_mock_db_session(session_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1, phase3)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver), \
             patch("src.services.workflow.chat_service.generate_summary", new=AsyncMock(return_value="new summary")):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

        assert mock_session_row.summary == "new summary"
        phase3.commit.assert_called()

    @pytest.mark.asyncio
    async def test_every_turn_triggers_summary(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock(provider="test", model_name="model")
        resolved.fast_llm.llm_parameters = {}
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=500,
                            summary_update="every_turn", prompt_template_id=None)
        resolved.fast_llm_config.prompt_template_config = [binding]
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        mock_session_row.summary = None
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        phase1 = _make_mock_db_session(session_result, msg_result)
        phase3 = _make_mock_db_session(session_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1, phase3)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver), \
             patch("src.services.workflow.chat_service.generate_summary", new=AsyncMock(return_value="summary")):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

        assert mock_session_row.summary == "summary"

    @pytest.mark.asyncio
    async def test_skips_when_summary_empty(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock(provider="test", model_name="model")
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=500,
                            summary_update="every_turn", prompt_template_id=None)
        resolved.fast_llm_config.prompt_template_config = [binding]
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        phase1 = _make_mock_db_session(session_result, msg_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver), \
             patch("src.services.workflow.chat_service.generate_summary", new=AsyncMock(return_value="")):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_every_turn_when_no_assistant_messages(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock()
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=500,
                            summary_update="every_turn", prompt_template_id=None)
        resolved.fast_llm_config.prompt_template_config = [binding]
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "user"
        msg1.content = "question"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        phase1 = _make_mock_db_session(session_result, msg_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_with_prompt_template_lookup(self, chat_svc, mock_session):
        mock_resolver = MagicMock()
        resolved = MagicMock()
        resolved.memory_config.enabled = True
        resolved.fast_llm = MagicMock(provider="test", model_name="model")
        resolved.fast_llm.llm_parameters = {}
        binding = MagicMock(category=1, enabled=True, summary_max_tokens=500,
                            summary_update="every_turn", prompt_template_id=10)
        resolved.fast_llm_config.prompt_template_config = [binding]
        mock_resolver.resolve_active = AsyncMock(return_value=resolved)

        mock_session_row = MagicMock()
        mock_session_row.metadata_json = {}
        mock_session_row.summary = None
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = mock_session_row

        msg1 = MagicMock()
        msg1.role = "assistant"
        msg1.content = "answer"
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [msg1]

        mock_template = MagicMock()
        mock_template.system_prompt = "sys"
        mock_template.user_prompt_template = "tpl"
        template_result = MagicMock()
        template_result.scalar_one_or_none.return_value = mock_template

        # Phase 1: ChatSession + Messages + PromptTemplate; Phase 3: ChatSession for write-back
        phase1 = _make_mock_db_session(session_result, msg_result, template_result)
        phase3 = _make_mock_db_session(session_result)

        with patch("src.core.database.AsyncSessionLocal", _make_asl_mock(phase1, phase3)), \
             patch("src.services.workflow.chat_service.QAConfigResolver", return_value=mock_resolver), \
             patch("src.services.workflow.chat_service.generate_summary", new=AsyncMock(return_value="new sum")):
            await chat_svc._maybe_update_summary(user_id=1, session_id=1)

        assert mock_session_row.summary == "new sum"


# ---------------------------------------------------------------------------
# update_message_rating
# ---------------------------------------------------------------------------

class TestUpdateMessageRating:
    def test_returns_true_and_updates_rating_when_found(self, chat_svc, mock_session):
        import asyncio
        mock_msg = MagicMock()
        mock_msg.rating = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_msg
        mock_session.execute.return_value = mock_result

        result = asyncio.run(chat_svc.update_message_rating(
            user_id=1, session_id=1, message_id=10, rating=True
        ))

        assert result is True
        assert mock_msg.rating is True
        mock_session.commit.assert_called_once()

    def test_returns_false_when_message_not_found(self, chat_svc, mock_session):
        import asyncio
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(chat_svc.update_message_rating(
            user_id=1, session_id=1, message_id=999, rating=True
        ))

        assert result is False
        mock_session.commit.assert_not_called()

    def test_sets_rating_to_none_on_toggle_off(self, chat_svc, mock_session):
        import asyncio
        mock_msg = MagicMock()
        mock_msg.rating = True

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_msg
        mock_session.execute.return_value = mock_result

        result = asyncio.run(chat_svc.update_message_rating(
            user_id=1, session_id=1, message_id=5, rating=None
        ))

        assert result is True
        assert mock_msg.rating is None

    def test_sets_rating_to_false_for_thumbdown(self, chat_svc, mock_session):
        import asyncio
        mock_msg = MagicMock()
        mock_msg.rating = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_msg
        mock_session.execute.return_value = mock_result

        result = asyncio.run(chat_svc.update_message_rating(
            user_id=1, session_id=1, message_id=7, rating=False
        ))

        assert result is True
        assert mock_msg.rating is False

    def test_rollback_on_commit_exception(self, chat_svc, mock_session):
        import asyncio
        mock_msg = MagicMock()
        mock_msg.rating = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_msg
        mock_session.execute.return_value = mock_result
        mock_session.commit.side_effect = Exception("DB error")

        with pytest.raises(Exception, match="DB error"):
            asyncio.run(chat_svc.update_message_rating(
                user_id=1, session_id=1, message_id=10, rating=True
            ))

        mock_session.rollback.assert_called_once()
