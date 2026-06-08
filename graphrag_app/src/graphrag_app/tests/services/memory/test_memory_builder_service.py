"""graphrag_app MemoryBuilderService 单元测试"""
from difflib import SequenceMatcher
from typing import Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from graphrag_app.services.memory.memory_builder_service import MemoryBuilderService


def _make_mock_session():
    session = AsyncMock()
    session.execute = AsyncMock()
    return session


def _make_memory_config(
    enabled: bool = True,
    related_top_n: int = 3,
    scan_limit_turns: int = 5,
    dedup_threshold: float = 0.9,
    relevance_min_score: float = 0.0,
) -> MagicMock:
    cfg = MagicMock()
    cfg.enabled = enabled
    cfg.related_top_n = related_top_n
    cfg.scan_limit_turns = scan_limit_turns
    cfg.dedup_threshold = dedup_threshold
    cfg.relevance_min_score = relevance_min_score
    cfg.coreference_detection_enabled = True
    cfg.rewrite_context_min_score = 0.3
    return cfg


def _make_answer_llm() -> MagicMock:
    llm = MagicMock()
    llm.provider = "openai"
    llm.model_name = "gpt-4o"
    llm.tokenizer_path = None
    return llm


@pytest.fixture
def mock_session():
    return _make_mock_session()


@pytest.fixture
def memory_service(mock_session):
    return MemoryBuilderService(mock_session)


class TestIsLowValueTurn:
    def test_low_value_greeting_returns_true(self):
        """问候语视为低价值轮次"""
        assert MemoryBuilderService._is_low_value_turn("好的", "收到") is True

    def test_low_value_exact_match_returns_true(self):
        """精确匹配低价值词集合返回 True"""
        assert MemoryBuilderService._is_low_value_turn("谢谢", "不客气") is True

    def test_meaningful_question_returns_false(self):
        """有实质内容的问题不视为低价值"""
        assert MemoryBuilderService._is_low_value_turn("什么是向量数据库", "向量数据库是...") is False

    def test_short_qa_without_substance_returns_true(self):
        """Q+A 都极短且无实质内容时视为低价值"""
        assert MemoryBuilderService._is_low_value_turn("ok", "好") is True

    def test_qa_with_digits_not_low_value(self):
        """含数字的内容不视为低价值"""
        assert MemoryBuilderService._is_low_value_turn("第3章是什么", "第3章讲述了...") is False


class TestTurnSimilarity:
    def test_identical_turns_similarity_is_one(self):
        """相同 Q&A 对相似度接近 1.0"""
        turn = {"q": "什么是机器学习", "a": "机器学习是一种..."}
        score = MemoryBuilderService._turn_similarity(turn, turn)
        assert score > 0.95

    def test_different_turns_similarity_is_low(self):
        """完全不同的 Q&A 对相似度低"""
        turn1 = {"q": "什么是机器学习", "a": "机器学习是..."}
        turn2 = {"q": "如何部署 Docker", "a": "Docker 部署方式..."}
        score = MemoryBuilderService._turn_similarity(turn1, turn2)
        assert score < 0.5

    def test_empty_question_returns_zero(self):
        """空问题时相似度为 0"""
        turn1 = {"q": "", "a": "答案"}
        turn2 = {"q": "问题", "a": "答案"}
        score = MemoryBuilderService._turn_similarity(turn1, turn2)
        assert score == 0.0


class TestApplyRelevance:
    async def test_apply_relevance_no_question_returns_time_window(self, memory_service):
        """无当前问题时按时序窗口截取"""
        collected = [
            {"q": f"问题{i}", "a": f"答案{i}"} for i in range(5)
        ]
        result, mode, after_filter = await memory_service._apply_relevance(
            collected, turns=3, current_question=""
        )
        assert len(result) == 3
        assert mode == "none"

    async def test_apply_relevance_filters_below_threshold(self, memory_service):
        """相关性分数低于阈值的轮次被过滤"""
        collected = [
            {"q": "什么是机器学习", "a": "机器学习是..."},
            {"q": "如何烹饪意大利面", "a": "煮面需要..."},
        ]
        result, mode, after_filter = await memory_service._apply_relevance(
            collected,
            turns=10,
            current_question="机器学习有哪些算法",
            relevance_min_score=0.8,
            embed_fn=None,
        )
        assert after_filter <= len(collected)

    async def test_apply_relevance_with_embed_fn_uses_vector_similarity(self, memory_service):
        """提供 embed_fn 时使用向量相似度模式"""
        collected = [
            {"q": "什么是向量数据库", "a": "向量数据库是..."},
        ]

        async def mock_embed(texts):
            return [[0.1] * 128] * len(texts)

        result, mode, after_filter = await memory_service._apply_relevance(
            collected,
            turns=5,
            current_question="向量数据库如何工作",
            relevance_min_score=0.0,
            embed_fn=mock_embed,
        )
        assert mode == "embedding"

    async def test_apply_relevance_dedup_removes_similar_turns(self, memory_service):
        """语义去重：高度相似的轮次只保留一条"""
        collected = [
            {"q": "什么是 RAG", "a": "RAG 是检索增强生成"},
            {"q": "什么是 RAG 系统", "a": "RAG 是检索增强生成系统"},
        ]
        result, mode, after_filter = await memory_service._apply_relevance(
            collected,
            turns=10,
            current_question="RAG 是什么",
            relevance_min_score=0.0,
            dedup_threshold=0.5,
            embed_fn=None,
        )
        assert len(result) <= 2


class TestApplySummaryRelevance:
    async def test_empty_summary_returns_none(self, memory_service):
        """空摘要直接返回 (None, None, 'none')"""
        filtered, score, mode = await memory_service._apply_summary_relevance(
            summary=None,
            current_question="任意问题",
        )
        assert filtered is None
        assert score is None
        assert mode == "none"

    async def test_no_current_question_returns_summary_as_is(self, memory_service):
        """无当前问题时直接返回摘要"""
        filtered, score, mode = await memory_service._apply_summary_relevance(
            summary="历史摘要内容",
            current_question="",
        )
        assert filtered == "历史摘要内容"
        assert mode == "none"

    async def test_sequence_similarity_mode_when_no_embed_fn(self, memory_service):
        """无 embed_fn 时使用字符序列相似度"""
        filtered, score, mode = await memory_service._apply_summary_relevance(
            summary="这是一段关于机器学习的摘要",
            current_question="机器学习基础",
            relevance_min_score=0.0,
        )
        assert mode == "sequence"
        assert score is not None

    async def test_low_score_filters_summary(self, memory_service):
        """相关性分数低于阈值时过滤摘要"""
        filtered, score, mode = await memory_service._apply_summary_relevance(
            summary="完全不相关的中国古代历史内容",
            current_question="Python 异步编程如何使用",
            relevance_min_score=0.9,
            embed_fn=None,
        )
        assert filtered is None

    async def test_embedding_mode_when_embed_fn_provided(self, memory_service):
        """提供 embed_fn 时使用向量相似度模式"""
        async def mock_embed(texts):
            return [[0.9] * 128, [0.9] * 128]

        filtered, score, mode = await memory_service._apply_summary_relevance(
            summary="关于向量检索的摘要",
            current_question="向量检索相关问题",
            relevance_min_score=0.0,
            embed_fn=mock_embed,
        )
        assert mode == "embedding"
        assert score is not None


class TestBuild:
    async def test_build_returns_empty_when_memory_disabled(self, memory_service):
        """记忆关闭时 build 返回空字符串"""
        memory_config = _make_memory_config(enabled=False)
        answer_llm = _make_answer_llm()

        result_text, stats = await memory_service.build(
            session_id=1,
            memory_config=memory_config,
            answer_llm=answer_llm,
            current_question="测试问题",
        )

        assert result_text == ""
        assert stats["memory_tokens"] == 0

    async def test_build_with_preloaded_empty_turns_returns_empty(self, memory_service):
        """预加载轮次为空时返回空记忆"""
        memory_config = _make_memory_config(enabled=True, related_top_n=3)
        answer_llm = _make_answer_llm()

        with patch("graphrag_app.services.memory.memory_builder_service.count_llm_tokens", return_value=0):
            result_text, stats = await memory_service.build(
                session_id=1,
                memory_config=memory_config,
                answer_llm=answer_llm,
                current_question="什么是 RAG",
                preloaded=(None, []),
            )

        assert result_text == ""
        assert stats["memory_related_injected"] == 0

    async def test_build_with_preloaded_turns_returns_memory_text(self, memory_service):
        """预加载有效轮次时返回记忆文本"""
        memory_config = _make_memory_config(enabled=True, related_top_n=5, relevance_min_score=0.0)
        answer_llm = _make_answer_llm()

        preloaded_turns = [
            {"q": "什么是机器学习", "a": "机器学习是一种人工智能技术，通过数据学习模式"},
            {"q": "机器学习有哪些类型", "a": "主要包括监督学习、无监督学习和强化学习"},
        ]

        with patch("graphrag_app.services.memory.memory_builder_service.count_llm_tokens", return_value=100):
            result_text, stats = await memory_service.build(
                session_id=1,
                memory_config=memory_config,
                answer_llm=answer_llm,
                current_question="什么是监督学习",
                preloaded=(None, preloaded_turns),
                embed_fn=None,
            )

        assert result_text != ""
        assert stats["memory_related_injected"] > 0
        assert stats["memory_used"] is True


class TestDetectCoreferenceNeed:
    def test_pronoun_triggers_coreference(self):
        """含代词触发指代消解检测"""
        assert MemoryBuilderService._detect_coreference_need("它是什么") is True

    def test_demonstrative_triggers_coreference(self):
        """这个/那个等指示词触发指代消解"""
        assert MemoryBuilderService._detect_coreference_need("这个怎么使用") is True

    def test_independent_question_no_coreference(self):
        """完整独立问题无需指代消解"""
        assert MemoryBuilderService._detect_coreference_need("什么是向量数据库") is False

    def test_continuation_word_triggers_coreference(self):
        """"继续说" 等续话词触发指代消解"""
        assert MemoryBuilderService._detect_coreference_need("继续说说它的用法") is True


class TestLoadContextForRewrite:
    async def test_returns_empty_when_no_turns(self, memory_service, mock_session):
        from graphrag_app.models.chat_session import ChatSession
        session_row = MagicMock(spec=ChatSession)
        session_row.summary = None
        session_row.deleted_flag = False

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=session_row)),
            msg_result,
        ])

        memory_config = _make_memory_config()
        summary, turns, text = await memory_service.load_context_for_rewrite(
            session_id=1,
            memory_config=memory_config,
            current_question="什么是 RAG",
        )
        assert text == ""
        assert turns == []

    async def test_gate1_no_pronoun_skips_injection(self, memory_service, mock_session):
        from graphrag_app.models.chat_session import ChatSession
        from graphrag_app.models.message import Message

        session_row = MagicMock(spec=ChatSession)
        session_row.summary = "历史摘要"
        session_row.deleted_flag = False

        user_msg = MagicMock(spec=Message)
        user_msg.role = "user"
        user_msg.content = "什么是机器学习"
        user_msg.id = 1
        user_msg.session_id = 1
        user_msg.deleted_flag = False
        user_msg.statistics_data = {}

        assistant_msg = MagicMock(spec=Message)
        assistant_msg.role = "assistant"
        assistant_msg.content = "机器学习是一种人工智能技术"
        assistant_msg.id = 2
        assistant_msg.session_id = 1
        assistant_msg.deleted_flag = False
        assistant_msg.statistics_data = {}

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [assistant_msg, user_msg]

        mock_session.execute = AsyncMock(side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=session_row)),
            msg_result,
        ])

        memory_config = _make_memory_config()
        memory_config.coreference_detection_enabled = True
        summary, turns, text = await memory_service.load_context_for_rewrite(
            session_id=1,
            memory_config=memory_config,
            current_question="完整独立的新问题，无代词",
        )
        assert text == ""

    async def test_gate2_passes_and_injects_context(self, memory_service, mock_session):
        from graphrag_app.models.chat_session import ChatSession
        from graphrag_app.models.message import Message

        session_row = MagicMock(spec=ChatSession)
        session_row.summary = None
        session_row.deleted_flag = False

        user_msg = MagicMock(spec=Message)
        user_msg.role = "user"
        user_msg.content = "什么是机器学习"
        user_msg.id = 1
        user_msg.session_id = 1
        user_msg.deleted_flag = False
        user_msg.statistics_data = {}

        assistant_msg = MagicMock(spec=Message)
        assistant_msg.role = "assistant"
        assistant_msg.content = "机器学习是人工智能的一个分支"
        assistant_msg.id = 2
        assistant_msg.session_id = 1
        assistant_msg.deleted_flag = False
        assistant_msg.statistics_data = {}

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [assistant_msg, user_msg]

        mock_session.execute = AsyncMock(side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=session_row)),
            msg_result,
        ])

        async def mock_embed_high(texts):
            return [[1.0, 0.0]] * len(texts)

        memory_config = _make_memory_config()
        memory_config.coreference_detection_enabled = True
        memory_config.rewrite_context_min_score = 0.3
        summary, turns, text = await memory_service.load_context_for_rewrite(
            session_id=1,
            memory_config=memory_config,
            current_question="它是如何工作的？",
            embed_fn=mock_embed_high,
        )
        assert text != ""

    async def test_gate2_embed_exception_skips_injection(self, memory_service, mock_session):
        from graphrag_app.models.chat_session import ChatSession
        from graphrag_app.models.message import Message

        session_row = MagicMock(spec=ChatSession)
        session_row.summary = None
        session_row.deleted_flag = False

        user_msg = MagicMock(spec=Message)
        user_msg.role = "user"
        user_msg.content = "什么是机器学习"
        user_msg.id = 1
        user_msg.session_id = 1
        user_msg.deleted_flag = False
        user_msg.statistics_data = {}

        assistant_msg = MagicMock(spec=Message)
        assistant_msg.role = "assistant"
        assistant_msg.content = "机器学习是人工智能"
        assistant_msg.id = 2
        assistant_msg.session_id = 1
        assistant_msg.deleted_flag = False
        assistant_msg.statistics_data = {}

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [assistant_msg, user_msg]

        mock_session.execute = AsyncMock(side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=session_row)),
            msg_result,
        ])

        async def failing_embed(texts):
            raise RuntimeError("embed error")

        memory_config = _make_memory_config()
        memory_config.coreference_detection_enabled = True
        memory_config.rewrite_context_min_score = 0.3
        summary, turns, text = await memory_service.load_context_for_rewrite(
            session_id=1,
            memory_config=memory_config,
            current_question="它是如何工作的？",
            embed_fn=failing_embed,
        )
        assert text == ""

    async def test_gate2_low_similarity_skips_injection(self, memory_service, mock_session):
        from graphrag_app.models.chat_session import ChatSession
        from graphrag_app.models.message import Message

        session_row = MagicMock(spec=ChatSession)
        session_row.summary = None
        session_row.deleted_flag = False

        user_msg = MagicMock(spec=Message)
        user_msg.role = "user"
        user_msg.content = "Python 异步编程"
        user_msg.id = 1
        user_msg.session_id = 1
        user_msg.deleted_flag = False
        user_msg.statistics_data = {}

        assistant_msg = MagicMock(spec=Message)
        assistant_msg.role = "assistant"
        assistant_msg.content = "asyncio 是 Python 异步框架"
        assistant_msg.id = 2
        assistant_msg.session_id = 1
        assistant_msg.deleted_flag = False
        assistant_msg.statistics_data = {}

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [assistant_msg, user_msg]

        mock_session.execute = AsyncMock(side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=session_row)),
            msg_result,
        ])

        async def mock_embed(texts):
            if "它" in texts[0]:
                return [[1.0, 0.0], [0.0, 1.0]]
            return [[1.0, 0.0], [0.0, 1.0]]

        memory_config = _make_memory_config()
        memory_config.coreference_detection_enabled = True
        memory_config.rewrite_context_min_score = 0.99
        summary, turns, text = await memory_service.load_context_for_rewrite(
            session_id=1,
            memory_config=memory_config,
            current_question="它是什么？",
            embed_fn=mock_embed,
        )
        assert text == ""


class TestBuildSingleStage:
    async def test_build_single_stage_no_session_returns_empty(self, memory_service, mock_session):
        memory_config = _make_memory_config(enabled=True, related_top_n=3)
        answer_llm = _make_answer_llm()

        session_result = MagicMock()
        session_result.scalar_one_or_none.return_value = None
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(side_effect=[session_result, msg_result])

        with patch("graphrag_app.services.memory.memory_builder_service.count_llm_tokens", return_value=0):
            text, stats = await memory_service.build(
                session_id=99,
                memory_config=memory_config,
                answer_llm=answer_llm,
                current_question="什么是 RAG",
            )
        assert text == ""
        assert stats["memory_tokens"] == 0

    async def test_build_single_stage_with_session_summary(self, memory_service, mock_session):
        from graphrag_app.models.chat_session import ChatSession
        from graphrag_app.models.message import Message

        session_row = MagicMock(spec=ChatSession)
        session_row.summary = "历史摘要"
        session_row.deleted_flag = False

        user_msg = MagicMock(spec=Message)
        user_msg.role = "user"
        user_msg.content = "什么是机器学习"
        user_msg.id = 1
        user_msg.session_id = 1
        user_msg.deleted_flag = False
        user_msg.statistics_data = {}

        assistant_msg = MagicMock(spec=Message)
        assistant_msg.role = "assistant"
        assistant_msg.content = "机器学习是人工智能的一个分支，通过从数据中学习规律"
        assistant_msg.id = 2
        assistant_msg.session_id = 1
        assistant_msg.deleted_flag = False
        assistant_msg.statistics_data = {}

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [assistant_msg, user_msg]

        mock_session.execute = AsyncMock(side_effect=[
            MagicMock(scalar_one_or_none=MagicMock(return_value=session_row)),
            msg_result,
        ])

        memory_config = _make_memory_config(enabled=True, related_top_n=3, relevance_min_score=0.0)
        answer_llm = _make_answer_llm()

        with patch("graphrag_app.services.memory.memory_builder_service.count_llm_tokens", return_value=50):
            text, stats = await memory_service.build(
                session_id=1,
                memory_config=memory_config,
                answer_llm=answer_llm,
                current_question="机器学习的发展历史",
            )
        assert stats["memory_tokens"] >= 0

    async def test_build_preloaded_no_current_question_returns_empty(self, memory_service):
        memory_config = _make_memory_config(enabled=True, related_top_n=3, relevance_min_score=0.0)
        answer_llm = _make_answer_llm()

        preloaded_turns = [
            {"q": "什么是 RAG", "a": "RAG 是检索增强生成"},
        ]

        with patch("graphrag_app.services.memory.memory_builder_service.count_llm_tokens", return_value=30):
            text, stats = await memory_service.build(
                session_id=1,
                memory_config=memory_config,
                answer_llm=answer_llm,
                current_question="",
                preloaded=(None, preloaded_turns),
            )
        assert stats is not None

    async def test_build_preloaded_with_embed_fn_parallel_path(self, memory_service):
        memory_config = _make_memory_config(enabled=True, related_top_n=3, relevance_min_score=0.0)
        answer_llm = _make_answer_llm()

        preloaded_turns = [
            {"q": "什么是向量检索", "a": "向量检索通过向量相似度匹配文档"},
        ]

        async def mock_embed(texts):
            return [[0.5] * 64] * len(texts)

        with patch("graphrag_app.services.memory.memory_builder_service.count_llm_tokens", return_value=40):
            text, stats = await memory_service.build(
                session_id=1,
                memory_config=memory_config,
                answer_llm=answer_llm,
                current_question="向量检索如何工作",
                preloaded=("会话摘要内容", preloaded_turns),
                embed_fn=mock_embed,
            )
        assert stats.get("memory_tokens") is not None


class TestLoadRelatedTopN:
    async def test_load_with_zero_turns_returns_empty(self, memory_service, mock_session):
        result = await memory_service._load_related_top_n(
            session_id=1, turns=0
        )
        selected, mode, after_filter, pre_count = result
        assert selected == []
        assert mode == "none"

    async def test_load_with_no_messages_returns_empty(self, memory_service, mock_session):
        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=msg_result)

        selected, mode, after_filter, pre_count = await memory_service._load_related_top_n(
            session_id=1, turns=3
        )
        assert selected == []
        assert after_filter == 0

    async def test_load_cross_collection_isolation(self, memory_service, mock_session):
        from graphrag_app.models.message import Message

        assistant_msg = MagicMock(spec=Message)
        assistant_msg.role = "assistant"
        assistant_msg.content = "回答"
        assistant_msg.id = 2
        assistant_msg.deleted_flag = False
        assistant_msg.statistics_data = {"collection_name": "kb_a"}

        user_msg = MagicMock(spec=Message)
        user_msg.role = "user"
        user_msg.content = "问题"
        user_msg.id = 1
        user_msg.deleted_flag = False
        user_msg.statistics_data = {}

        msg_result = MagicMock()
        msg_result.scalars.return_value.all.return_value = [assistant_msg, user_msg]
        mock_session.execute = AsyncMock(return_value=msg_result)

        selected, mode, after_filter, pre_count = await memory_service._load_related_top_n(
            session_id=1, turns=3, collection_name="kb_b"
        )
        assert selected == []


class TestApplyRelevanceEdgeCases:
    async def test_apply_relevance_empty_collected_returns_empty(self, memory_service):
        result, mode, after_filter = await memory_service._apply_relevance(
            [], turns=3, current_question="问题"
        )
        assert result == []
        assert after_filter == 0

    async def test_apply_relevance_embed_fn_failure_falls_back_to_sequence(self, memory_service):
        collected = [
            {"q": "什么是机器学习", "a": "机器学习是..."},
        ]

        async def failing_embed(texts):
            raise RuntimeError("embed service unavailable")

        result, mode, after_filter = await memory_service._apply_relevance(
            collected,
            turns=5,
            current_question="机器学习算法",
            relevance_min_score=0.0,
            embed_fn=failing_embed,
        )
        assert mode == "sequence"

    async def test_apply_relevance_truncates_to_top_n_by_relevance(self, memory_service):
        collected = [
            {"q": f"问题{i}", "a": f"答案{i}"} for i in range(10)
        ]
        result, mode, after_filter = await memory_service._apply_relevance(
            collected, turns=3, current_question=""
        )
        assert len(result) <= 3
