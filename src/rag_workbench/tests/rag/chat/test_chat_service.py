"""graphrag_app ChatService 单元测试"""
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

from rag_workbench.rag.models.chat_session import ChatSession
from rag_workbench.rag.models.message import Message
from rag_workbench.rag.services.chat.chat_service import ChatService


def _make_mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.execute = AsyncMock()
    return session


def _make_chat_session(session_id: int = 1, user_id: int = 1, title: str = "新对话") -> ChatSession:
    cs = ChatSession(id=session_id, user_id=user_id, title=title, deleted_flag=False)
    return cs


def _make_message(msg_id: int = 1, session_id: int = 1, role: str = "user", content: str = "hello") -> Message:
    msg = Message(id=msg_id, session_id=session_id, role=role, content=content, deleted_flag=False)
    return msg


@pytest.fixture
def mock_session():
    return _make_mock_session()


@pytest.fixture
def chat_service(mock_session):
    return ChatService(mock_session)


class TestBuildAutoTitle:
    def test_build_auto_title_strips_prefix_words(self):
        """_build_auto_title 去除前缀词（请问/帮我等）后生成标题"""
        title = ChatService._build_auto_title("请问一下什么是机器学习")
        assert "请问一下" not in title
        assert len(title) > 0

    def test_build_auto_title_truncates_long_question(self):
        """_build_auto_title 对超长问题截断并添加省略号"""
        long_q = "这是一个非常非常非常非常非常非常非常非常非常非常非常非常长的问题"
        title = ChatService._build_auto_title(long_q)
        assert len(title) <= 30

    def test_build_auto_title_empty_input_returns_default(self):
        """_build_auto_title 空输入返回默认标题"""
        title = ChatService._build_auto_title("")
        assert title == ChatService.DEFAULT_TITLE

    def test_build_auto_title_colon_takes_right_part(self):
        """_build_auto_title 含冒号时取冒号右侧内容"""
        title = ChatService._build_auto_title("问题：什么是向量数据库")
        assert "什么是向量数据库" in title


class TestNormalizeTitleText:
    def test_normalize_removes_markdown_code_blocks(self):
        """_normalize_title_text 去除 markdown 代码块"""
        text = "前言 ```python\nprint('hello')\n``` 后续"
        result = ChatService._normalize_title_text(text)
        assert "```" not in result
        assert "print" not in result

    def test_normalize_removes_markdown_emphasis(self):
        """_normalize_title_text 去除 markdown 强调符号"""
        text = "**加粗文字** 和 _斜体_"
        result = ChatService._normalize_title_text(text)
        assert "**" not in result
        assert "_" not in result


class TestCreateSession:
    async def test_create_session_with_title(self, chat_service, mock_session):
        """create_session 使用传入标题创建会话"""
        ChatSession(id=1, user_id=1, title="自定义标题", deleted_flag=False)

        async def _fake_refresh(obj):
            obj.id = 1

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)

        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.KbSnapshotService.build_snapshot_from_active_config",
            new=AsyncMock(return_value=None),
        ):
            await chat_service.create_session(user_id=1, title="自定义标题")

        mock_session.add.assert_called_once()
        added = mock_session.add.call_args[0][0]
        assert isinstance(added, ChatSession)
        assert added.title == "自定义标题"
        assert added.user_id == 1

    async def test_create_session_without_title_uses_default(self, chat_service, mock_session):
        """create_session 不传标题时使用默认标题"""
        async def _fake_refresh(obj):
            obj.id = 2

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)

        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.KbSnapshotService.build_snapshot_from_active_config",
            new=AsyncMock(return_value=None),
        ):
            await chat_service.create_session(user_id=1, title=None)

        added = mock_session.add.call_args[0][0]
        assert added.title == ChatService.DEFAULT_TITLE

    async def test_create_session_writes_kb_snapshot(self, chat_service, mock_session):
        """绑定有效时新会话写入 kb_snapshot"""
        snapshot = {"provider": "Milvus", "collection_name": "candidate_resume", "dimension": 1024}

        async def _fake_refresh(obj):
            obj.id = 3

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)
        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.KbSnapshotService.build_snapshot_from_active_config",
            new=AsyncMock(return_value=snapshot),
        ):
            await chat_service.create_session(user_id=1, title="新对话")

        added = mock_session.add.call_args[0][0]
        assert added.metadata_json["kb_snapshot"]["collection_name"] == "candidate_resume"

    async def test_create_session_without_binding_has_empty_metadata(self, chat_service, mock_session):
        async def _fake_refresh(obj):
            obj.id = 4

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)
        with patch(
            "rag_workbench.rag.services.chat.kb_snapshot.KbSnapshotService.build_snapshot_from_active_config",
            new=AsyncMock(return_value=None),
        ):
            await chat_service.create_session(user_id=1, title="新对话")

        added = mock_session.add.call_args[0][0]
        assert added.metadata_json == {}


class TestListSessions:
    async def test_list_sessions_returns_sessions_and_total(self, chat_service, mock_session):
        """list_sessions 返回会话列表和总数"""
        sessions = [_make_chat_session(session_id=i, user_id=1) for i in range(1, 4)]

        count_result = MagicMock()
        count_result.scalar.return_value = 3

        sessions_result = MagicMock()
        sessions_result.scalars.return_value.all.return_value = sessions

        mock_session.execute = AsyncMock(side_effect=[count_result, sessions_result])

        result, total = await chat_service.list_sessions(user_id=1, page=1, page_size=20)

        assert total == 3
        assert len(result) == 3

    async def test_list_sessions_second_page(self, chat_service, mock_session):
        """list_sessions 第二页返回正确偏移"""
        count_result = MagicMock()
        count_result.scalar.return_value = 5

        sessions_result = MagicMock()
        sessions_result.scalars.return_value.all.return_value = []

        mock_session.execute = AsyncMock(side_effect=[count_result, sessions_result])

        result, total = await chat_service.list_sessions(user_id=1, page=2, page_size=3)

        assert total == 5
        assert result == []


class TestDeleteSession:
    async def test_delete_session_soft_deletes_and_returns_true(self, chat_service, mock_session):
        """delete_session 软删除会话及关联消息，返回 True"""
        cs = _make_chat_session()

        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs

        update_result = MagicMock()

        mock_session.execute = AsyncMock(side_effect=[first_result, update_result, update_result])

        result = await chat_service.delete_session(user_id=1, session_id=1)

        assert result is True
        assert cs.deleted_flag is True
        mock_session.commit.assert_called_once()

    async def test_delete_session_not_found_returns_false(self, chat_service, mock_session):
        """delete_session 会话不存在时返回 False"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.delete_session(user_id=1, session_id=999)

        assert result is False
        mock_session.commit.assert_not_called()


class TestGetMessages:
    async def test_get_messages_returns_messages_and_pagination_info(self, chat_service, mock_session):
        """get_messages 返回消息列表、总数、has_more 和 next_before_id"""
        msgs = [_make_message(msg_id=i, session_id=1) for i in range(5, 0, -1)]

        count_result = MagicMock()
        count_result.scalar.return_value = 5

        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = msgs

        mock_session.execute = AsyncMock(side_effect=[count_result, msgs_result])

        result_msgs, total, has_more, next_id = await chat_service.get_messages(
            user_id=1, session_id=1, page=1, page_size=10
        )

        assert total == 5
        assert has_more is False
        assert next_id is None

    async def test_get_messages_with_before_id_filters_correctly(self, chat_service, mock_session):
        """get_messages 传入 before_id 时只返回 id 更小的消息"""
        count_result = MagicMock()
        count_result.scalar.return_value = 2

        msg1 = _make_message(msg_id=1)
        msg2 = _make_message(msg_id=2)
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [msg2, msg1]

        mock_session.execute = AsyncMock(side_effect=[count_result, msgs_result])

        result_msgs, total, has_more, next_id = await chat_service.get_messages(
            user_id=1, session_id=1, page=1, page_size=10, before_id=5
        )

        assert total == 2

    async def test_get_messages_has_more_when_extra_row_exists(self, chat_service, mock_session):
        """get_messages 当返回行数超过 page_size 时 has_more=True"""
        page_size = 2
        msgs = [_make_message(msg_id=i) for i in range(3, 0, -1)]

        count_result = MagicMock()
        count_result.scalar.return_value = 3

        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = msgs

        mock_session.execute = AsyncMock(side_effect=[count_result, msgs_result])

        result_msgs, total, has_more, next_id = await chat_service.get_messages(
            user_id=1, session_id=1, page=1, page_size=page_size
        )

        assert has_more is True
        assert len(result_msgs) == page_size
        assert next_id is not None


class TestUpdateSession:
    async def test_update_session_title(self, chat_service, mock_session):
        """update_session 更新标题并标记 title_source=manual"""
        cs = _make_chat_session(title="旧标题")

        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs

        async def _fake_refresh(obj):
            pass

        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)

        await chat_service.update_session(
            user_id=1, session_id=1, title="新标题", summary=None
        )

        assert cs.title == "新标题"
        assert cs.metadata_json.get("title_source") == "manual"

    async def test_update_session_not_found_returns_none(self, chat_service, mock_session):
        """update_session 会话不存在时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.update_session(
            user_id=1, session_id=999, title="x", summary=None
        )

        assert result is None


class TestFilterSummaryMessages:
    def test_filter_removes_early_return_pairs(self):
        """_filter_summary_messages 过滤掉早返回（early_reason）的消息对"""
        user_msg = Message(id=1, session_id=1, role="user", content="你好", deleted_flag=False)
        assistant_msg = Message(
            id=2, session_id=1, role="assistant", content="你好！",
            statistics_data={"qa_stats": {"early_reason": "chitchat"}},
            deleted_flag=False,
        )
        normal_user = Message(id=3, session_id=1, role="user", content="什么是RAG", deleted_flag=False)
        normal_assistant = Message(id=4, session_id=1, role="assistant", content="RAG是...", deleted_flag=False)

        messages = [user_msg, assistant_msg, normal_user, normal_assistant]
        result = ChatService._filter_summary_messages(messages)

        ids = {m.id for m in result}
        assert 1 not in ids
        assert 2 not in ids
        assert 3 in ids
        assert 4 in ids

    def test_filter_keeps_normal_messages(self):
        """_filter_summary_messages 保留无 early_reason 的正常消息"""
        user_msg = Message(id=1, session_id=1, role="user", content="什么是机器学习", deleted_flag=False)
        assistant_msg = Message(id=2, session_id=1, role="assistant", content="机器学习是...", deleted_flag=False)
        messages = [user_msg, assistant_msg]

        result = ChatService._filter_summary_messages(messages)

        assert len(result) == 2


class TestFormatTurnsForSummaryRatingFilter:
    def test_format_turns_produces_qa_format(self):
        """_format_turns_for_summary 输出 Q:/A: 格式文本"""
        user_msg = Message(id=1, session_id=1, role="user", content="什么是RAG", deleted_flag=False)
        assistant_msg = Message(id=2, session_id=1, role="assistant", content="RAG是检索增强生成", deleted_flag=False)
        messages = [user_msg, assistant_msg]

        result = ChatService._format_turns_for_summary(messages)

        assert "Q: 什么是RAG" in result
        assert "A: RAG是检索增强生成" in result

    def test_format_turns_skips_unknown_roles(self):
        """_format_turns_for_summary 忽略 user/assistant 之外的角色"""
        system_msg = Message(id=1, session_id=1, role="system", content="你是助手", deleted_flag=False)
        user_msg = Message(id=2, session_id=1, role="user", content="什么是向量", deleted_flag=False)
        messages = [system_msg, user_msg]

        result = ChatService._format_turns_for_summary(messages)

        assert "Q: 什么是向量" in result
        assert "你是助手" not in result

    def test_format_turns_empty_messages_returns_empty(self):
        """_format_turns_for_summary 空列表返回空字符串"""
        result = ChatService._format_turns_for_summary([])
        assert result == ""


class TestTruncateTitle:
    def test_truncate_short_text_unchanged(self):
        """短文本不截断"""
        text = "短标题"
        assert ChatService._truncate_title(text, 24) == "短标题"

    def test_truncate_adds_ellipsis(self):
        """超宽文本添加省略号"""
        text = "这是一个非常非常非常长的标题文字内容超出最大宽度"
        result = ChatService._truncate_title(text, 24)
        assert result.endswith("…")

    def test_truncate_empty_returns_empty(self):
        """空文本返回空字符串"""
        assert ChatService._truncate_title("", 24) == ""

    def test_truncate_ascii_counted_as_single_width(self):
        """ASCII 字符计单宽"""
        text = "a" * 30
        result = ChatService._truncate_title(text, 24)
        assert result.endswith("…")
        assert len(result) <= 25


class TestNormalizeMessageJsonFields:
    def test_normalizes_statistics_data(self):
        """_normalize_message_json_fields 序列化 statistics_data 字段"""
        msg = {"content": "answer", "statistics_data": {"qa_stats": {"total_tokens": 100}}}
        result = ChatService._normalize_message_json_fields(msg)
        assert "qa_stats" in result["statistics_data"]

    def test_normalizes_retrieval_refs(self):
        """_normalize_message_json_fields 序列化 retrieval_refs 字段"""
        msg = {"content": "answer", "retrieval_refs": [{"id": 1}]}
        result = ChatService._normalize_message_json_fields(msg)
        assert result["retrieval_refs"] == [{"id": 1}]

    def test_returns_empty_dict_for_none(self):
        """_normalize_message_json_fields 对 None 返回空字典"""
        result = ChatService._normalize_message_json_fields(None)
        assert result == {}

    def test_preserves_other_fields(self):
        """_normalize_message_json_fields 保留其他字段不变"""
        msg = {"content": "hello", "role": "user"}
        result = ChatService._normalize_message_json_fields(msg)
        assert result["content"] == "hello"
        assert result["role"] == "user"


class TestAppendMessagePairImpl:
    async def test_persists_turn_and_task_identity(self, chat_service, mock_session):
        cs = _make_chat_session()
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs
        update_result = MagicMock()
        mock_session.execute = AsyncMock(side_effect=[session_result, update_result])
        turn_id = uuid4()

        async def _assign_ids():
            for index, call in enumerate(mock_session.add.call_args_list, start=101):
                call.args[0].id = index

        mock_session.flush = AsyncMock(side_effect=_assign_ids)

        ok = await chat_service._append_message_pair_impl(
            user_id=1,
            session_id=1,
            user_msg={
                "role": "user",
                "content": "问题",
                "turn_id": turn_id,
                "task_id": "task-1",
            },
            assistant_msg={
                "role": "assistant",
                "content": "回答",
                "turn_id": turn_id,
                "task_id": "task-1",
                "reply_to_message_id": 101,
            },
        )

        assert ok is True
        user_message = mock_session.add.call_args_list[0].args[0]
        assistant_message = mock_session.add.call_args_list[1].args[0]
        assert user_message.turn_id == turn_id
        assert assistant_message.turn_id == turn_id
        assert assistant_message.task_id == "task-1"
        assert assistant_message.reply_to_message_id == 101

    async def test_rejects_deduplication_across_different_turns(
        self, chat_service, mock_session
    ):
        cs = _make_chat_session()
        existing_user_msg = _make_message(msg_id=10)
        existing_user_msg.turn_id = uuid4()
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs
        dedup_result = MagicMock()
        dedup_result.scalar_one_or_none.return_value = existing_user_msg
        mock_session.execute = AsyncMock(side_effect=[session_result, dedup_result])

        with pytest.raises(ValueError, match="turn_id"):
            await chat_service._append_message_pair_impl(
                user_id=1,
                session_id=1,
                user_msg={
                    "role": "user",
                    "content": "问题",
                    "client_message_id": "uid-1",
                    "turn_id": uuid4(),
                },
                assistant_msg={"role": "assistant", "content": "回答"},
            )

    async def test_returns_false_when_session_not_found(self, chat_service, mock_session):
        """_append_message_pair_impl 会话不存在时返回 False"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        ok = await chat_service._append_message_pair_impl(
            user_id=1, session_id=999,
            user_msg={"role": "user", "content": "问题"},
            assistant_msg={"role": "assistant", "content": "回答"},
        )
        assert ok is False

    async def test_creates_message_pair_when_no_client_id(self, chat_service, mock_session):
        """_append_message_pair_impl 无 client_message_id 时直接创建两条消息"""
        cs = _make_chat_session()
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs

        update_result = MagicMock()

        mock_session.execute = AsyncMock(side_effect=[
            session_result,
            update_result,
        ])

        ok = await chat_service._append_message_pair_impl(
            user_id=1, session_id=1,
            user_msg={"role": "user", "content": "问题"},
            assistant_msg={"role": "assistant", "content": "回答", "total_tokens": 100},
        )

        assert ok is True
        assert mock_session.add.call_count == 2

    async def test_deduplicates_by_client_message_id(self, chat_service, mock_session):
        """_append_message_pair_impl client_message_id 已存在时不重复创建"""
        cs = _make_chat_session()
        existing_user_msg = _make_message(msg_id=10)
        existing_asst_msg = _make_message(msg_id=11, role="assistant")

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs

        dedup_result1 = MagicMock()
        dedup_result1.scalar_one_or_none.return_value = existing_user_msg

        dedup_result2 = MagicMock()
        dedup_result2.scalar_one_or_none.return_value = existing_asst_msg

        update_result = MagicMock()

        mock_session.execute = AsyncMock(side_effect=[
            session_result,
            dedup_result1,
            dedup_result2,
            update_result,
        ])

        ok = await chat_service._append_message_pair_impl(
            user_id=1, session_id=1,
            user_msg={"role": "user", "content": "问题", "client_message_id": "uid-1"},
            assistant_msg={"role": "assistant", "content": "回答", "client_message_id": "aid-1"},
        )

        assert ok is True
        mock_session.add.assert_not_called()

    async def test_auto_title_set_when_default_title(self, chat_service, mock_session):
        """_append_message_pair_impl 标题为默认时根据问题自动生成标题"""
        cs = _make_chat_session(title="新对话")
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs
        update_result = MagicMock()

        mock_session.execute = AsyncMock(side_effect=[session_result, update_result])

        await chat_service._append_message_pair_impl(
            user_id=1, session_id=1,
            user_msg={"role": "user", "content": "什么是向量数据库"},
            assistant_msg={"role": "assistant", "content": "向量数据库是..."},
        )

        assert cs.title != "新对话"
        assert cs.metadata_json.get("title_source") == "auto_generated"


class TestAppendMessageImpl:
    async def test_persists_single_message_identity(self, chat_service, mock_session):
        cs = _make_chat_session(title="已有标题")
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs
        update_result = MagicMock()
        mock_session.execute = AsyncMock(side_effect=[session_result, update_result])
        turn_id = uuid4()

        result = await chat_service._append_message_impl(
            user_id=1,
            session_id=1,
            message={
                "role": "user",
                "content": "hello",
                "turn_id": str(turn_id),
                "task_id": "task-1",
            },
        )

        assert result is not None
        assert isinstance(result.turn_id, UUID)
        assert result.turn_id == turn_id
        assert result.task_id == "task-1"

    async def test_rejects_existing_client_message_from_another_turn(
        self, chat_service, mock_session
    ):
        cs = _make_chat_session()
        existing_msg = _make_message(msg_id=5)
        existing_msg.turn_id = uuid4()
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs
        dedup_result = MagicMock()
        dedup_result.scalar_one_or_none.return_value = existing_msg
        mock_session.execute = AsyncMock(side_effect=[session_result, dedup_result])

        with pytest.raises(ValueError, match="turn_id"):
            await chat_service._append_message_impl(
                user_id=1,
                session_id=1,
                message={
                    "role": "user",
                    "content": "hello",
                    "client_message_id": "uid-1",
                    "turn_id": uuid4(),
                },
            )

    async def test_returns_none_when_session_not_found(self, chat_service, mock_session):
        """_append_message_impl 会话不存在时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service._append_message_impl(
            user_id=1, session_id=999,
            message={"role": "user", "content": "hello"},
        )
        assert result is None

    async def test_returns_existing_when_client_id_found(self, chat_service, mock_session):
        """_append_message_impl client_message_id 已存在时返回已有消息"""
        cs = _make_chat_session()
        existing_msg = _make_message(msg_id=5)

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs

        dedup_result = MagicMock()
        dedup_result.scalar_one_or_none.return_value = existing_msg

        mock_session.execute = AsyncMock(side_effect=[session_result, dedup_result])

        result = await chat_service._append_message_impl(
            user_id=1, session_id=1,
            message={"role": "user", "content": "hello", "client_message_id": "uid-1"},
        )
        assert result is existing_msg

    async def test_creates_user_message_and_sets_auto_title(self, chat_service, mock_session):
        """_append_message_impl 用户消息写入后自动更新标题"""
        cs = _make_chat_session(title="新对话")
        _make_message(msg_id=20)

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs

        update_result = MagicMock()

        mock_session.execute = AsyncMock(side_effect=[session_result, update_result])

        async def _fake_refresh(obj):
            pass

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)
        mock_session.add = MagicMock()

        await chat_service._append_message_impl(
            user_id=1, session_id=1,
            message={"role": "user", "content": "什么是机器学习"},
        )

        assert cs.title != "新对话"

    async def test_creates_assistant_message_without_title_update(self, chat_service, mock_session):
        """_append_message_impl assistant 消息不触发标题更新"""
        cs = _make_chat_session(title="已有标题")
        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = cs
        update_result = MagicMock()

        mock_session.execute = AsyncMock(side_effect=[session_result, update_result])

        async def _fake_refresh(obj):
            pass

        mock_session.refresh = AsyncMock(side_effect=_fake_refresh)

        await chat_service._append_message_impl(
            user_id=1, session_id=1,
            message={"role": "assistant", "content": "这是回答"},
        )

        assert cs.title == "已有标题"


class TestAppendMessage:
    async def test_returns_none_when_session_not_found(self, chat_service, mock_session):
        """append_message 会话不存在时返回 None"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.append_message(
            user_id=1, session_id=999,
            message={"role": "user", "content": "hello"},
        )
        assert result is None

    async def test_rollback_on_exception(self, chat_service, mock_session):
        """append_message 异常时调用 rollback 并重新抛出"""
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await chat_service.append_message(
                user_id=1, session_id=1,
                message={"role": "user", "content": "hello"},
            )

        mock_session.rollback.assert_called_once()


class TestAppendMessagePair:
    async def test_rollback_on_exception(self, chat_service, mock_session):
        """append_message_pair 异常时调用 rollback 并重新抛出"""
        mock_session.execute = AsyncMock(side_effect=RuntimeError("db error"))

        with pytest.raises(RuntimeError):
            await chat_service.append_message_pair(
                user_id=1, session_id=1,
                user_msg={"role": "user", "content": "q"},
                assistant_msg={"role": "assistant", "content": "a"},
            )

        mock_session.rollback.assert_called_once()

    async def test_returns_false_when_session_not_found(self, chat_service, mock_session):
        """append_message_pair 会话不存在时返回 False"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        ok = await chat_service.append_message_pair(
            user_id=1, session_id=999,
            user_msg={"role": "user", "content": "q"},
            assistant_msg={"role": "assistant", "content": "a"},
        )
        assert ok is False


class TestUpdateMessageRating:
    async def test_returns_false_when_message_not_found(self, chat_service, mock_session):
        """update_message_rating 消息不存在时返回 False"""
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.update_message_rating(
            user_id=1, session_id=1, message_id=999, rating=True
        )
        assert result is False

    async def test_updates_rating_and_commits(self, chat_service, mock_session):
        """update_message_rating 找到消息时更新 rating 并提交"""
        msg = _make_message(msg_id=1, role="assistant")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = msg
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.update_message_rating(
            user_id=1, session_id=1, message_id=1, rating=True
        )

        assert result is True
        assert msg.rating is True
        mock_session.commit.assert_called_once()

    async def test_rollback_on_commit_failure(self, chat_service, mock_session):
        """update_message_rating 提交失败时执行 rollback 并重新抛出"""
        msg = _make_message(msg_id=1, role="assistant")
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = msg
        mock_session.execute = AsyncMock(return_value=result_mock)
        mock_session.commit = AsyncMock(side_effect=RuntimeError("commit error"))

        with pytest.raises(RuntimeError):
            await chat_service.update_message_rating(
                user_id=1, session_id=1, message_id=1, rating=False
            )

        mock_session.rollback.assert_called_once()


class TestGetRetrievalDetails:
    async def test_returns_details_list(self, chat_service, mock_session):
        """get_retrieval_details 正常返回检索明细列表"""
        from rag_workbench.rag.models.message_retrieval_detail import MessageRetrievalDetail
        detail = MagicMock(spec=MessageRetrievalDetail)
        detail.id = 1
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = [detail]
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.get_retrieval_details(
            user_id=1, session_id=1, message_id=1
        )
        assert len(result) == 1

    async def test_returns_empty_list_when_no_details(self, chat_service, mock_session):
        """get_retrieval_details 无明细时返回空列表"""
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=result_mock)

        result = await chat_service.get_retrieval_details(
            user_id=1, session_id=1, message_id=999
        )
        assert result == []


class TestUpdateSessionEdgeCases:
    async def test_update_session_with_empty_title_keeps_existing(self, chat_service, mock_session):
        """update_session 传入空白标题时保留原标题"""
        cs = _make_chat_session(title="原标题")
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.refresh = AsyncMock()

        await chat_service.update_session(
            user_id=1, session_id=1, title="   ", summary=None
        )

        assert cs.title == "原标题"

    async def test_update_session_with_summary_only(self, chat_service, mock_session):
        """update_session 只更新 summary 时不触发 title_source 标记"""
        cs = _make_chat_session()
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.refresh = AsyncMock()

        await chat_service.update_session(
            user_id=1, session_id=1, title=None, summary="这是摘要"
        )

        assert cs.summary == "这是摘要"
        metadata = cs.metadata_json or {}
        assert "title_source" not in metadata

    async def test_update_session_rollback_on_exception(self, chat_service, mock_session):
        """update_session 提交失败时执行 rollback 并重新抛出"""
        cs = _make_chat_session()
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.commit = AsyncMock(side_effect=RuntimeError("commit error"))

        with pytest.raises(RuntimeError):
            await chat_service.update_session(
                user_id=1, session_id=1, title="新标题", summary=None
            )

        mock_session.rollback.assert_called_once()


class TestGetMessagesEdgeCases:
    async def test_get_messages_returns_reversed_order(self, chat_service, mock_session):
        """get_messages 返回结果按正向时间排序（id 从小到大）"""
        msgs = [_make_message(msg_id=3), _make_message(msg_id=2), _make_message(msg_id=1)]

        count_result = MagicMock()
        count_result.scalar.return_value = 3

        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = msgs

        mock_session.execute = AsyncMock(side_effect=[count_result, msgs_result])

        result_msgs, total, has_more, next_id = await chat_service.get_messages(
            user_id=1, session_id=1, page=1, page_size=10
        )

        assert result_msgs[0].id == 1
        assert result_msgs[2].id == 3

    async def test_get_messages_zero_results(self, chat_service, mock_session):
        """get_messages 空结果时 has_more=False next_id=None"""
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = []

        mock_session.execute = AsyncMock(side_effect=[count_result, msgs_result])

        result_msgs, total, has_more, next_id = await chat_service.get_messages(
            user_id=1, session_id=1, page=1, page_size=10
        )

        assert total == 0
        assert result_msgs == []
        assert has_more is False
        assert next_id is None


class TestPersistRetrievalDetails:
    def test_does_nothing_when_no_search_results(self, chat_service, mock_session):
        """_persist_retrieval_details 无检索结果时不添加任何记录"""
        chat_service._persist_retrieval_details(1, {"statistics_data": {}})
        mock_session.add.assert_not_called()

    def test_adds_details_for_each_result(self, chat_service, mock_session):
        """_persist_retrieval_details 为每个检索结果添加一条明细"""
        assistant_msg = {
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "doc1", "title": "标题1", "content": "内容1", "score": 0.9},
                        {"id": "doc2", "title": "标题2", "content": "内容2", "score": 0.8},
                    ]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        assert mock_session.add.call_count == 2

    def test_uses_rerank_score_when_available(self, chat_service, mock_session):
        """_persist_retrieval_details 优先使用 rerank_score"""
        assistant_msg = {
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "doc1", "title": "T", "content": "C", "score": 0.5, "rerank_score": 0.95},
                    ]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        added = mock_session.add.call_args[0][0]
        assert added.score == 0.95

    def test_extracts_content_from_custom_fields(self, chat_service, mock_session):
        """_persist_retrieval_details 从 custom_fields.text 提取内容"""
        assistant_msg = {
            "statistics_data": {
                "search_results_full": {
                    "results": [
                        {"id": "doc1", "title": "T", "content": "", "custom_fields": {"text": "来自custom"}, "score": 0.7},
                    ]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        added = mock_session.add.call_args[0][0]
        assert added.raw_content == "来自custom"


class TestListQuestions:
    async def test_list_questions_returns_payload(self, chat_service, mock_session):
        """list_questions 正常返回问题列表"""
        from datetime import datetime

        count_result = MagicMock()
        count_result.scalar.return_value = 2

        row1 = MagicMock()
        row1.id = 1
        row1.content = "什么是机器学习"
        row1.created_at = datetime(2024, 1, 1)

        row2 = MagicMock()
        row2.id = 3
        row2.content = "什么是向量数据库"
        row2.created_at = datetime(2024, 1, 2)

        rows_result = MagicMock()
        rows_result.all.return_value = [row2, row1]

        mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

        payload, total, has_more, next_id = await chat_service.list_questions(
            user_id=1, session_id=1, page_size=10
        )

        assert total == 2
        assert has_more is False
        assert next_id is None
        assert len(payload) == 2

    async def test_list_questions_has_more_when_exceeds_page_size(self, chat_service, mock_session):
        """list_questions 超出 page_size 时 has_more=True"""
        from datetime import datetime

        count_result = MagicMock()
        count_result.scalar.return_value = 3

        rows = []
        for i in range(3):
            r = MagicMock()
            r.id = i + 1
            r.content = f"问题{i}"
            r.created_at = datetime(2024, 1, i + 1)
            rows.append(r)

        rows_result = MagicMock()
        rows_result.all.return_value = rows

        mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

        payload, total, has_more, next_id = await chat_service.list_questions(
            user_id=1, session_id=1, page_size=2
        )

        assert has_more is True
        assert len(payload) == 2
        assert next_id is not None

    async def test_list_questions_with_before_id(self, chat_service, mock_session):
        """list_questions before_id 过滤正常工作"""
        count_result = MagicMock()
        count_result.scalar.return_value = 1

        from datetime import datetime
        row1 = MagicMock()
        row1.id = 2
        row1.content = "问题2"
        row1.created_at = datetime(2024, 1, 1)

        rows_result = MagicMock()
        rows_result.all.return_value = [row1]

        mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

        payload, total, has_more, next_id = await chat_service.list_questions(
            user_id=1, session_id=1, page_size=10, before_id=5
        )

        assert total == 1
        assert len(payload) == 1

    async def test_list_questions_empty_result(self, chat_service, mock_session):
        """list_questions 无结果时返回空列表"""
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        rows_result = MagicMock()
        rows_result.all.return_value = []

        mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

        payload, total, has_more, next_id = await chat_service.list_questions(
            user_id=1, session_id=1, page_size=10
        )

        assert total == 0
        assert payload == []
        assert has_more is False
        assert next_id is None


class TestMaybeUpdateSummary:
    async def test_skips_when_summary_scene_disabled(self, chat_service):
        """_maybe_update_summary 摘要场景未启用时提前返回，不调用 LLM"""
        mock_resolved = MagicMock()
        mock_resolved.memory_config.rewrite_context_enabled = False
        mock_resolved.memory_config.inject_enabled = False
        mock_resolved.memory_config.stm_enabled = False
        mock_resolved.memory_config.enabled = False
        mock_resolved.summary_scene.enabled = False
        mock_resolved.fast_llm = MagicMock()

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock()

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_inner_session.execute.assert_not_called()

    async def test_skips_when_no_fast_llm(self, chat_service):
        """_maybe_update_summary fast_llm 未配置时提前返回"""
        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = None

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                await chat_service._maybe_update_summary(user_id=1, session_id=1)

    async def test_handles_exception_gracefully(self, chat_service):
        """_maybe_update_summary 读取数据失败时不抛出异常"""
        mock_session_factory = MagicMock(side_effect=Exception("db error"))

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            await chat_service._maybe_update_summary(user_id=1, session_id=1)


class TestBuildAutoTitleEdgeCases:
    def test_strips_verb_prefix(self):
        """_build_auto_title 去除动词前缀（总结/分析等）"""
        title = ChatService._build_auto_title("总结一下RAG的工作原理")
        assert "总结" not in title
        assert len(title) > 0

    def test_strips_trailing_punctuation(self):
        """_build_auto_title 去除末尾标点"""
        title = ChatService._build_auto_title("什么是向量数据库？")
        assert not title.endswith("？")

    def test_handles_colon_with_short_prefix(self):
        """_build_auto_title 冒号前缀超出10字时不提取右侧"""
        title = ChatService._build_auto_title("这是一个超长前缀超过十个字：内容")
        assert len(title) > 0

    def test_strips_markdown_from_title(self):
        """_build_auto_title 去除 markdown 格式后生成标题"""
        title = ChatService._build_auto_title("**帮我**分析一下 `RAG` 的原理")
        assert "**" not in title
        assert "`" not in title


class TestFilterSummaryMessagesEdgeCases:
    def test_all_messages_early_return_gives_empty(self):
        """所有消息都是 early_reason 时返回空列表"""
        u1 = Message(id=1, session_id=1, role="user", content="你好", deleted_flag=False)
        a1 = Message(
            id=2, session_id=1, role="assistant", content="你好！",
            statistics_data={"qa_stats": {"early_reason": "chitchat"}},
            deleted_flag=False,
        )
        result = ChatService._filter_summary_messages([u1, a1])
        assert result == []

    def test_multiple_early_return_pairs_all_filtered(self):
        """多组 early_return 消息对全部被过滤"""
        u1 = Message(id=1, session_id=1, role="user", content="你好", deleted_flag=False)
        a1 = Message(
            id=2, session_id=1, role="assistant", content="hi",
            statistics_data={"qa_stats": {"early_reason": "chitchat"}},
            deleted_flag=False,
        )
        u2 = Message(id=3, session_id=1, role="user", content="天气", deleted_flag=False)
        a2 = Message(
            id=4, session_id=1, role="assistant", content="不知道",
            statistics_data={"qa_stats": {"early_reason": "out_of_scope"}},
            deleted_flag=False,
        )
        normal_u = Message(id=5, session_id=1, role="user", content="什么是RAG", deleted_flag=False)
        normal_a = Message(id=6, session_id=1, role="assistant", content="RAG是...", deleted_flag=False)

        result = ChatService._filter_summary_messages([u1, a1, u2, a2, normal_u, normal_a])
        ids = {m.id for m in result}
        assert ids == {5, 6}

    def test_no_skip_ids_returns_original(self):
        """无 early_reason 时直接返回原列表对象（短路优化）"""
        msgs = [
            Message(id=1, session_id=1, role="user", content="q", deleted_flag=False),
            Message(id=2, session_id=1, role="assistant", content="a", deleted_flag=False),
        ]
        result = ChatService._filter_summary_messages(msgs)
        assert result is msgs


class TestUpdateSessionWithMetadata:
    async def test_update_session_merges_metadata(self, chat_service, mock_session):
        """update_session 同时传 metadata 时合并到 metadata_json"""
        cs = _make_chat_session(title="原标题")
        cs.metadata_json = {"existing_key": "value"}
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.refresh = AsyncMock()

        await chat_service.update_session(
            user_id=1, session_id=1, title=None, summary=None,
            metadata={"new_key": "new_value"}
        )

        assert cs.metadata_json.get("new_key") == "new_value"
        assert cs.metadata_json.get("existing_key") == "value"

    async def test_update_session_kb_snapshot_keeps_title_source(self, chat_service, mock_session):
        """只更新 kb_snapshot 时保留 title_source"""
        cs = _make_chat_session(title="原标题")
        cs.metadata_json = {"title_source": "auto_generated", "user_preferences": {"foo": 1}}
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.refresh = AsyncMock()

        await chat_service.update_session(
            user_id=1, session_id=1, title=None, summary=None,
            metadata={"kb_snapshot": {"collection_name": "candidate_resume"}},
        )

        assert cs.metadata_json.get("title_source") == "auto_generated"
        assert cs.metadata_json.get("user_preferences") == {"foo": 1}
        assert cs.metadata_json["kb_snapshot"]["collection_name"] == "candidate_resume"

    async def test_update_session_metadata_only_no_title_source(self, chat_service, mock_session):
        """update_session 只传 metadata 不传 title 时不写入 title_source"""
        cs = _make_chat_session(title="原标题")
        first_result = MagicMock()
        first_result.scalar_one_or_none.return_value = cs
        mock_session.execute = AsyncMock(return_value=first_result)
        mock_session.refresh = AsyncMock()

        await chat_service.update_session(
            user_id=1, session_id=1, title=None, summary=None,
            metadata={"key": "val"}
        )

        assert "title_source" not in (cs.metadata_json or {})


class TestPersistRetrievalDetailsEdgeCases:
    def test_skips_non_dict_result_items(self, chat_service, mock_session):
        """_persist_retrieval_details 跳过非字典类型的 result 条目"""
        assistant_msg = {
            "statistics_data": {
                "search_results": {
                    "results": ["not-a-dict", None, 42]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        mock_session.add.assert_not_called()

    def test_uses_search_results_full_over_search_results(self, chat_service, mock_session):
        """_persist_retrieval_details 优先使用 search_results_full 字段"""
        assistant_msg = {
            "statistics_data": {
                "search_results_full": {
                    "results": [{"id": "full-doc", "title": "Full", "content": "全量内容", "score": 0.9}]
                },
                "search_results": {
                    "results": [{"id": "abbrev-doc", "title": "Abbrev", "content": "摘要内容", "score": 0.8}]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        added = mock_session.add.call_args[0][0]
        assert added.doc_id == "full-doc"

    def test_extracts_content_from_metadata_text(self, chat_service, mock_session):
        """_persist_retrieval_details 从 metadata.text 提取内容"""
        assistant_msg = {
            "statistics_data": {
                "search_results": {
                    "results": [
                        {"id": "doc1", "title": "T", "content": "", "metadata": {"text": "来自metadata"}, "score": 0.7}
                    ]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        added = mock_session.add.call_args[0][0]
        assert added.raw_content == "来自metadata"

    def test_doc_id_none_stored_as_none(self, chat_service, mock_session):
        """_persist_retrieval_details doc_id 为 None 时字段保持 None"""
        assistant_msg = {
            "statistics_data": {
                "search_results": {
                    "results": [{"id": None, "title": "T", "content": "内容", "score": 0.5}]
                }
            }
        }
        mock_session.add = MagicMock()
        chat_service._persist_retrieval_details(1, assistant_msg)
        added = mock_session.add.call_args[0][0]
        assert added.doc_id is None


class TestMaybeUpdateSummaryFullFlow:
    async def test_full_flow_writes_summary(self, chat_service):
        """_maybe_update_summary 正常流程调用 LLM 并写回摘要"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="标题", deleted_flag=False, summary=None)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="什么是RAG", deleted_flag=False)
        assistant_msg = Message(id=2, session_id=1, role="assistant", content="RAG是...", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.fast_llm.provider = "openai"
        mock_resolved.fast_llm.model_name = "gpt-4"
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 1000
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs

        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, assistant_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result, cs_result])
        mock_inner_session.commit = AsyncMock()

        cs_write = ChatSession(id=1, user_id=1, title="标题", deleted_flag=False, summary=None)
        cs_write.metadata_json = {}
        cs_write_result = MagicMock()
        cs_write_result.scalar_one_or_none.return_value = cs_write

        write_session = AsyncMock()
        write_session.__aenter__ = AsyncMock(return_value=write_session)
        write_session.__aexit__ = AsyncMock(return_value=False)
        write_session.execute = AsyncMock(return_value=cs_write_result)
        write_session.commit = AsyncMock()

        call_count = [0]

        def _session_factory():
            call_count[0] += 1
            if call_count[0] == 1:
                return mock_inner_session
            return write_session

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary", AsyncMock(return_value="新摘要")):
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        assert cs_write.summary == "新摘要"

    async def test_llm_failure_does_not_raise(self, chat_service):
        """_maybe_update_summary LLM 调用失败时不抛出异常"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="标题", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        assistant_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, assistant_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary", AsyncMock(side_effect=RuntimeError("LLM down"))):
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

    async def test_on_overflow_skips_when_few_turns(self, chat_service):
        """_maybe_update_summary on_overflow 模式下未超阈值时跳过"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False, summary="已有摘要")
        cs.metadata_json = {}

        assistant_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "on_overflow"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.memory_config.related_top_n = 5

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [assistant_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_skips_when_session_row_not_found_in_phase1(self, chat_service):
        """_maybe_update_summary 阶段一查不到会话时提前返回"""
        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = None

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(return_value=cs_result)

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_skips_when_messages_empty_after_filter(self, chat_service):
        """_maybe_update_summary 过滤后消息为空时提前返回"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        early_user = Message(id=1, session_id=1, role="user", content="你好", deleted_flag=False)
        early_asst = Message(
            id=2, session_id=1, role="assistant", content="嗨",
            statistics_data={"qa_stats": {"early_reason": "chitchat"}},
            deleted_flag=False,
        )

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [early_user, early_asst]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_skips_when_summary_scene_disabled(self, chat_service):
        """_maybe_update_summary summary_scene 未启用时提前返回"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_scene = MagicMock()
        mock_resolved.summary_scene.enabled = False

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_skips_when_summary_max_tokens_zero(self, chat_service):
        """_maybe_update_summary summary_max_tokens=0 时提前返回"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 0
        mock_resolved.summary_scene.prompt_template_id = None

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_on_overflow_skips_when_stm_tail_turns_zero(self, chat_service):
        """_maybe_update_summary on_overflow 且 stm_tail_turns=0 时提前返回"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False, summary="旧摘要")
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "on_overflow"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.memory_config.stm_tail_turns = 0
        mock_resolved.memory_config.related_top_n = 0

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_non_overflow_skips_when_no_assistant_turn(self, chat_service):
        """_maybe_update_summary 非 on_overflow 模式下无 assistant 消息时跳过"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_uses_cursor_id_to_filter_messages(self, chat_service):
        """_maybe_update_summary cursor_id 存在时只取 id > cursor 的消息"""
        from rag_workbench.rag.models.chat_session import ChatSession

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {"summary_cursor_message_id": 5}

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = []

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_loads_prompt_template_when_configured(self, chat_service):
        """_maybe_update_summary summary_scene.prompt_template_id 存在时查询模板"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message
        from rag_workbench.rag.models.prompt_template import PromptTemplate

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_template = MagicMock(spec=PromptTemplate)
        mock_template.system_prompt = "摘要系统提示"
        mock_template.user_prompt_template = "摘要用户提示{turns}"

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.fast_llm.provider = "openai"
        mock_resolved.fast_llm.model_name = "gpt-4"
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = 99
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]
        template_result = MagicMock()
        template_result.scalar_one_or_none.return_value = mock_template

        cs_write = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs_write.metadata_json = {}
        cs_write_result = MagicMock()
        cs_write_result.scalar_one_or_none.return_value = cs_write

        write_session = AsyncMock()
        write_session.__aenter__ = AsyncMock(return_value=write_session)
        write_session.__aexit__ = AsyncMock(return_value=False)
        write_session.execute = AsyncMock(return_value=cs_write_result)
        write_session.commit = AsyncMock()

        call_count = [0]

        read_session = AsyncMock()
        read_session.__aenter__ = AsyncMock(return_value=read_session)
        read_session.__aexit__ = AsyncMock(return_value=False)
        read_session.execute = AsyncMock(side_effect=[cs_result, msgs_result, template_result])

        def _session_factory():
            call_count[0] += 1
            if call_count[0] == 1:
                return read_session
            return write_session

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary", AsyncMock(return_value="新摘要")) as mock_gen:
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_called_once()
        call_kwargs = mock_gen.call_args
        assert call_kwargs.kwargs.get("prompt_template") is mock_resolved.summary_prompt_template

    async def test_phase3_skips_when_session_row_not_found(self, chat_service):
        """_maybe_update_summary 阶段三查不到会话时不写回摘要"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.fast_llm.provider = "openai"
        mock_resolved.fast_llm.model_name = "gpt-4"
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        not_found_result = MagicMock()
        not_found_result.scalar_one_or_none.return_value = None

        write_session = AsyncMock()
        write_session.__aenter__ = AsyncMock(return_value=write_session)
        write_session.__aexit__ = AsyncMock(return_value=False)
        write_session.execute = AsyncMock(return_value=not_found_result)
        write_session.commit = AsyncMock()

        call_count = [0]

        read_session = AsyncMock()
        read_session.__aenter__ = AsyncMock(return_value=read_session)
        read_session.__aexit__ = AsyncMock(return_value=False)
        read_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        def _session_factory():
            call_count[0] += 1
            if call_count[0] == 1:
                return read_session
            return write_session

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary", AsyncMock(return_value="新摘要")):
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        write_session.commit.assert_not_called()

    async def test_phase3_exception_does_not_raise(self, chat_service):
        """_maybe_update_summary 阶段三写回失败时不抛出异常"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.fast_llm.provider = "openai"
        mock_resolved.fast_llm.model_name = "gpt-4"
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        read_session = AsyncMock()
        read_session.__aenter__ = AsyncMock(return_value=read_session)
        read_session.__aexit__ = AsyncMock(return_value=False)
        read_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        write_session = AsyncMock()
        write_session.__aenter__ = AsyncMock(return_value=write_session)
        write_session.__aexit__ = AsyncMock(return_value=False)
        write_session.execute = AsyncMock(side_effect=RuntimeError("写回失败"))

        call_count = [0]

        def _session_factory():
            call_count[0] += 1
            if call_count[0] == 1:
                return read_session
            return write_session

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary", AsyncMock(return_value="新摘要")):
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

    async def test_skips_when_new_turns_text_is_empty(self, chat_service):
        """_maybe_update_summary _format_turns_for_summary 返回空字符串时跳过"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.ChatService._format_turns_for_summary", return_value="   "):
                    with patch("rag_workbench.rag.services.chat.chat_service.generate_summary") as mock_gen:
                        await chat_service._maybe_update_summary(user_id=1, session_id=1)

        mock_gen.assert_not_called()

    async def test_skips_when_summary_is_empty_string(self, chat_service):
        """_maybe_update_summary LLM 返回空摘要时不写回"""
        from rag_workbench.rag.models.chat_session import ChatSession
        from rag_workbench.rag.models.message import Message

        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}

        user_msg = Message(id=1, session_id=1, role="user", content="问题", deleted_flag=False)
        asst_msg = Message(id=2, session_id=1, role="assistant", content="回答", deleted_flag=False)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.enabled = True
        mock_resolved.fast_llm = MagicMock()
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm_config.llm_parameters = {}
        mock_resolved.summary_scene.enabled = True
        mock_resolved.summary_scene.summary_max_tokens = 500
        mock_resolved.summary_scene.summary_update = "always"
        mock_resolved.summary_scene.prompt_template_id = None
        mock_resolved.summary_scene.llm_parameters = {}
        mock_resolved.memory_config.related_top_n = 1

        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = [user_msg, asst_msg]

        mock_inner_session = AsyncMock()
        mock_inner_session.__aenter__ = AsyncMock(return_value=mock_inner_session)
        mock_inner_session.__aexit__ = AsyncMock(return_value=False)
        mock_inner_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])
        mock_inner_session.commit = AsyncMock()

        mock_session_factory = MagicMock(return_value=mock_inner_session)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=mock_session_factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.chat.chat_service.generate_summary", AsyncMock(return_value="")):
                    await chat_service._maybe_update_summary(user_id=1, session_id=1)

        assert cs.summary is None


class TestFormatTurnsForSummary:
    def test_skips_downvoted_assistant(self, chat_service):
        user_msg = _make_message(1, 1, "user", "问")
        bad = _make_message(2, 1, "assistant", "错答")
        bad.rating = False
        user2 = _make_message(3, 1, "user", "再问")
        good = _make_message(4, 1, "assistant", "对答")
        good.rating = True
        text = ChatService._format_turns_for_summary([user_msg, bad, user2, good])
        assert "错答" not in text
        assert "对答" in text
        assert "问" in text


class TestRunMemoryExtraction:
    def _session_factory(self, cs, messages):
        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = messages
        inner = AsyncMock()
        inner.__aenter__ = AsyncMock(return_value=inner)
        inner.__aexit__ = AsyncMock(return_value=False)
        inner.execute = AsyncMock(side_effect=[cs_result, msgs_result])
        inner.commit = AsyncMock()
        return MagicMock(return_value=inner), inner

    async def test_skips_add_when_pairs_below_flush(self, chat_service):
        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}
        messages = [
            _make_message(1, 1, "user", "问题1"),
            _make_message(2, 1, "assistant", "回答1"),
        ]
        mock_resolved = MagicMock()
        mock_resolved.memory_config.long_term.enabled = True
        mock_resolved.memory_config.long_term.flush_every_n_turns = 5
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm = MagicMock()
        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)
        factory, _ = self._session_factory(cs, messages)

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.memory.mem0_service.Mem0Service") as mock_mem0:
                    await chat_service._run_memory_extraction(user_id=1, session_id=1)

        mock_mem0.assert_not_called()
        assert cs.metadata_json.get("memory_cursor_message_id") is None

    async def test_user_only_skips_downvoted_when_flush_reached(self, chat_service):
        cs = ChatSession(id=1, user_id=1, title="t", deleted_flag=False)
        cs.metadata_json = {}
        messages = []
        for i in range(5):
            messages.append(_make_message(i * 2 + 1, 1, "user", f"用户问题{i}"))
            asst = _make_message(i * 2 + 2, 1, "assistant", f"助手回答{i}")
            asst.rating = False if i == 0 else None
            asst.statistics_data = {"intent": "rag"}
            messages.append(asst)

        mock_resolved = MagicMock()
        mock_resolved.memory_config.long_term.enabled = True
        mock_resolved.memory_config.long_term.flush_every_n_turns = 5
        mock_resolved.memory_config.long_term.embedding_config_id = 1
        mock_resolved.memory_config.long_term.vector_db_provider = "pg"
        mock_resolved.memory_config.long_term.vector_db_name = "mem"
        mock_resolved.memory_config.long_term.llm_config_id = 1
        mock_resolved.memory_config.long_term.profile_enabled = False
        mock_resolved.summary_llm = None
        mock_resolved.fast_llm = MagicMock()
        mock_resolver = AsyncMock()
        mock_resolver.resolve_active = AsyncMock(return_value=mock_resolved)

        cs_result = MagicMock()
        cs_result.scalar_one_or_none.return_value = cs
        msgs_result = MagicMock()
        msgs_result.scalars.return_value.all.return_value = messages

        read_session = AsyncMock()
        read_session.__aenter__ = AsyncMock(return_value=read_session)
        read_session.__aexit__ = AsyncMock(return_value=False)
        read_session.execute = AsyncMock(side_effect=[cs_result, msgs_result])
        read_session.commit = AsyncMock()

        write_session = AsyncMock()
        write_session.__aenter__ = AsyncMock(return_value=write_session)
        write_session.__aexit__ = AsyncMock(return_value=False)
        write_session.execute = AsyncMock(side_effect=[cs_result])
        write_session.commit = AsyncMock()

        factory = MagicMock(side_effect=[read_session, write_session, write_session])

        captured = {}

        class _FakeMem0:
            def __init__(self, session):
                pass

            async def add(self, **kwargs):
                captured["messages"] = kwargs.get("messages")
                return []

            @staticmethod
            def has_memory_changes(events):
                return False

        with patch("rag_workbench.utils.app_context_util.get_async_session_local", return_value=factory):
            with patch("rag_workbench.rag.services.chat.chat_service.QAConfigResolver", return_value=mock_resolver):
                with patch("rag_workbench.rag.services.memory.mem0_service.Mem0Service", _FakeMem0):
                    await chat_service._run_memory_extraction(user_id=1, session_id=1)

        assert captured.get("messages") is not None
        assert all(m["role"] == "user" for m in captured["messages"])
        assert "用户问题0" not in [m["content"] for m in captured["messages"]]
        assert "用户问题1" in [m["content"] for m in captured["messages"]]
        assert all("助手回答" not in m["content"] for m in captured["messages"])
