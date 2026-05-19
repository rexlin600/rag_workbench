"""
MemoryBuilder 单元测试

覆盖场景：
A. _load_related_top_n — 滑动窗口 / 去噪 / 去重基础逻辑
B. _is_low_value_turn — P2-4 回归测试（低价值规则，含 startswith 修复）
C. _apply_relevance  — P2-3 embedding/SequenceMatcher/fallback 路径
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.services.workflow.memory.builder import MemoryBuilder


# ── 工具函数 ─────────────────────────────────────────────────────────────────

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


def _turns(data):
    """_load_related_top_n 返回 (turns, mode, after_filter_count, pre_relevance_count)，取第一个元素"""
    turns, *_ = data
    return turns


def _mode(data):
    _, mode, *_ = data
    return mode


# ── A. _load_related_top_n ────────────────────────────────────────────────────

class TestLoadRecentTurns:
    """基础滑动窗口逻辑；关闭去噪/去重以隔离测试目标。"""

    @pytest.mark.asyncio
    async def test_empty_history_returns_empty(self):
        builder = MemoryBuilder(_make_session([]))
        result = await builder._load_related_top_n(session_id=1, turns=3)
        assert _turns(result) == []

    @pytest.mark.asyncio
    async def test_turns_zero_returns_empty_without_db_query(self):
        mock_session = AsyncMock()
        builder = MemoryBuilder(mock_session)
        result = await builder._load_related_top_n(session_id=1, turns=0)
        assert _turns(result) == []
        mock_session.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_only_current_question_returns_empty(self):
        """最新消息是未匹配 assistant 的 user 问题（当前问题），应跳过"""
        rows = [_make_msg(1, "user", "current question")]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(session_id=1, turns=1)
        assert _turns(result) == []

    @pytest.mark.asyncio
    async def test_one_qa_pair_returned(self):
        """1 轮历史 + 当前问题 → 返回 1 对"""
        rows = [
            _make_msg(3, "user", "current question"),
            _make_msg(2, "assistant", "the detailed answer about deployment process"),
            _make_msg(1, "user", "how to deploy on kubernetes"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=1, denoise=False, dedup_threshold=1.0
        )
        turns = _turns(result)
        assert len(turns) == 1
        assert turns[0]["q"] == "how to deploy on kubernetes"
        assert turns[0]["a"] == "the detailed answer about deployment process"
        assert turns[0]["q_id"] == 1
        assert turns[0]["a_id"] == 2

    @pytest.mark.asyncio
    async def test_turns_limit_respected(self):
        """3 轮历史 + 当前问题，turns=2 → 只返回最近 2 对（禁用去重以隔离窗口逻辑）"""
        rows = [
            _make_msg(7, "user", "current q"),
            _make_msg(6, "assistant", "docker swarm uses overlay networks for container communication"),
            _make_msg(5, "user", "explain docker swarm networking"),
            _make_msg(4, "assistant", "kubernetes uses etcd for distributed state management"),
            _make_msg(3, "user", "what is kubernetes etcd used for"),
            _make_msg(2, "assistant", "microservices pattern helps with independent deployments"),
            _make_msg(1, "user", "benefits of microservices architecture"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=2, denoise=False, dedup_threshold=1.0
        )
        turns = _turns(result)
        assert len(turns) == 2
        assert turns[0]["q"] == "what is kubernetes etcd used for"
        assert turns[1]["q"] == "explain docker swarm networking"

    @pytest.mark.asyncio
    async def test_result_is_chronological_order(self):
        """结果按时间正序排列（最旧的轮次排在前面）"""
        rows = [
            _make_msg(5, "user", "current question"),
            _make_msg(4, "assistant", "redis uses memory for fast key-value storage"),
            _make_msg(3, "user", "how does redis store data"),
            _make_msg(2, "assistant", "postgresql supports ACID transactions by design"),
            _make_msg(1, "user", "explain postgresql transactions"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=5, denoise=False, dedup_threshold=1.0
        )
        turns = _turns(result)
        assert len(turns) == 2
        assert turns[0]["q"] == "explain postgresql transactions"
        assert turns[1]["q"] == "how does redis store data"

    @pytest.mark.asyncio
    async def test_no_history_only_assistant_message(self):
        """只有 assistant 消息，没有配对的 user 问题 → []"""
        rows = [_make_msg(1, "assistant", "some answer")]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(session_id=1, turns=3)
        assert _turns(result) == []

    @pytest.mark.asyncio
    async def test_exact_turns_match(self):
        """历史轮数恰好等于 turns 时全部返回"""
        rows = [
            _make_msg(5, "user", "current question"),
            _make_msg(4, "assistant", "redis provides pub-sub messaging capabilities"),
            _make_msg(3, "user", "what messaging features does redis have"),
            _make_msg(2, "assistant", "kafka partitions allow parallel message processing"),
            _make_msg(1, "user", "how does kafka partitioning work"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=2, denoise=False, dedup_threshold=1.0
        )
        assert len(_turns(result)) == 2

    @pytest.mark.asyncio
    async def test_turns_larger_than_available_history(self):
        """请求的 turns 超过实际历史轮数时，返回全部可用轮次"""
        rows = [
            _make_msg(3, "user", "current question"),
            _make_msg(2, "assistant", "machine learning uses gradient descent optimization"),
            _make_msg(1, "user", "how does gradient descent work"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=10, denoise=False, dedup_threshold=1.0
        )
        assert len(_turns(result)) == 1

    @pytest.mark.asyncio
    async def test_returns_mode_none_when_no_current_question(self):
        """current_question 为空时 mode 应为 none"""
        rows = [
            _make_msg(3, "user", "current question"),
            _make_msg(2, "assistant", "nginx handles load balancing efficiently"),
            _make_msg(1, "user", "what is nginx load balancing"),
        ]
        builder = MemoryBuilder(_make_session(rows))
        turns, mode, *_ = await builder._load_related_top_n(
            session_id=1, turns=5, denoise=False, dedup_threshold=1.0,
            current_question=""
        )
        assert mode == "none"


# ── B. _is_low_value_turn (P2-4 回归测试) ────────────────────────────────────

class TestIsLowValueTurn:
    """
    低价值轮次检测回归测试，覆盖所有 4 条规则及 startswith 修复。
    """

    def _check(self, q: str, a: str) -> bool:
        return MemoryBuilder._is_low_value_turn(q, a)

    # 规则 1：精确词表匹配
    def test_exact_match_thank_you(self):
        assert self._check("谢谢", "不客气") is True

    def test_exact_match_ok(self):
        assert self._check("好的", "收到") is True

    def test_exact_match_ok_english(self):
        assert self._check("OK", "好的") is True

    # 规则 2：startswith 前缀匹配
    def test_pattern_prefix_no_remainder(self):
        """纯客套前缀，无后续实质内容 → 低价值"""
        assert self._check("好的，谢谢", "不客气") is True

    def test_pattern_prefix_with_meaningful_remainder_preserved(self):
        """startswith 修复：前缀客套 + 后跟实质问题 → 应保留"""
        assert self._check("好的，谢谢，退款流程是什么？", "退款需 3-5 个工作日") is False

    def test_pattern_prefix_with_short_remainder_filtered(self):
        """前缀后余量极短无内容（如"了"）→ 低价值"""
        assert self._check("感谢你的解答", "不客气") is True

    def test_pattern_with_followup_preserved(self):
        """感谢你的解答，所以我应该按什么顺序操作？→ 保留"""
        assert self._check("感谢你的解答，我应该按什么顺序操作？", "先安装依赖再配置环境") is False

    def test_pattern_with_number_in_remainder(self):
        """余量含数字 → 保留（有信息量）"""
        assert self._check("好的，谢谢，第3步是什么", "第3步是配置") is False

    # 规则 3：双短 + 无实质内容（无数字、词字符总数 < 4）
    def test_both_short_no_substance(self):
        # q="好" a="嗯"：规则1先捕获（精确词表） → filtered
        assert self._check("好", "嗯") is True

    def test_both_short_with_digit_preserved(self):
        """双短但含数字 → 保留"""
        assert self._check("3台服务器", "部署成功") is False

    def test_both_short_with_long_word_preserved(self):
        """双短但词字符总数 ≥ 4（nginx=5 ASCII chars） → 保留"""
        assert self._check("nginx配置", "已完成") is False

    # 规则 4：总长 ≤ 30 + 无实质内容
    def test_combined_short_no_substance(self):
        # 规则1：q="可以" 在精确词表中 → filtered
        assert self._check("可以", "好的") is True

    def test_combined_short_with_substance(self):
        """词字符总数 ≥ 4（redis=5 ASCII chars） → 保留"""
        assert self._check("redis安装", "完成了") is False

    # 规则 3/4 修复：短中文问答不应被误删
    def test_short_chinese_qa_with_4_word_chars_preserved(self):
        """'退款吗？' + '支持'：词字符总数=5（退款吗支持） ≥ 4 → 保留"""
        assert self._check("退款吗？", "支持") is False

    def test_short_chinese_intent_preserved(self):
        """'可以吗？' + '好的'：词字符总数=5（可以吗好的） ≥ 4 → 保留"""
        assert self._check("可以吗？", "好的") is False

    def test_pure_filler_still_filtered(self):
        """'嗯' + '哦'：词字符总数=2 < 4，且规则1未覆盖变体 → 由规则3/4 过滤"""
        assert self._check("嗯嗯", "哦") is True

    # 反例：正常问题不应被过滤
    def test_normal_question_not_filtered(self):
        assert self._check("什么是机器学习？", "机器学习是让计算机从数据中学习规律的技术") is False

    def test_normal_question_with_context(self):
        assert self._check("如何配置 nginx 反向代理？", "修改 nginx.conf 文件") is False


# ── C. _apply_relevance (P2-3 embedding/fallback 路径) ───────────────────────

class TestApplyRelevance:
    """
    相关性评分路径测试：
    - embed_fn 可用 → embedding 余弦相似度路径
    - embed_fn=None → SequenceMatcher fallback
    - embed_fn 抛异常 → 降级到 SequenceMatcher，主流程不中断
    - P1-1 优化：候选 ≤ turns 且 threshold=0 → 跳过评分直接返回
    """

    def _builder(self):
        return MemoryBuilder(AsyncMock())

    def _make_turns(self, questions: list[str]) -> list[dict]:
        return [{"q": q, "a": f"answer for {q}", "q_id": i, "a_id": i + 100}
                for i, q in enumerate(questions)]

    @pytest.mark.asyncio
    async def test_embed_fn_used_when_available(self):
        """embed_fn 可用时走 embedding cosine 路径，mode='embedding'"""
        builder = self._builder()
        turns = self._make_turns(["部署 k8s", "redis 配置", "nginx 反向代理"])

        # 构造向量：第1条(k8s部署)与 current_question 高相似
        q_vec = [1.0, 0.0, 0.0]
        high_sim = [0.95, 0.1, 0.0]   # cos ~ 0.95
        low_sim1 = [0.0, 1.0, 0.0]    # cos ~ 0.0
        low_sim2 = [0.0, 0.0, 1.0]    # cos ~ 0.0

        async def mock_embed_fn(texts):
            return [q_vec, high_sim, low_sim1, low_sim2]

        selected, mode, _ = await builder._apply_relevance(
            turns, turns=3,
            current_question="kubernetes 集群部署",
            relevance_min_score=0.5,
            embed_fn=mock_embed_fn,
        )
        assert mode == "embedding"
        assert len(selected) == 1
        assert selected[0]["q"] == "部署 k8s"

    @pytest.mark.asyncio
    async def test_sequence_matcher_used_when_no_embed_fn(self):
        """embed_fn=None 时走 SequenceMatcher 路径，mode='sequence'"""
        builder = self._builder()
        turns = self._make_turns(["python 语法", "如何部署应用"])

        selected, mode, _ = await builder._apply_relevance(
            turns, turns=2,
            current_question="python 语法",
            relevance_min_score=0.5,
            embed_fn=None,
        )
        assert mode == "sequence"
        # "python 语法" 与 current_question="python 语法" 相似度为 1.0 → 保留
        assert any(t["q"] == "python 语法" for t in selected)

    @pytest.mark.asyncio
    async def test_embed_fn_exception_falls_back_to_sequence_matcher(self):
        """embed_fn 抛异常时降级 SequenceMatcher，主流程不中断"""
        builder = self._builder()
        # 3 个候选 > turns=2，确保 P1-1 不会提前返回 (threshold > 0)
        turns = self._make_turns(["nginx 配置", "redis 缓存", "docker 部署"])

        async def failing_embed_fn(texts):
            raise RuntimeError("embedding service timeout")

        selected, mode, _ = await builder._apply_relevance(
            turns, turns=2,
            current_question="nginx 配置教程",
            relevance_min_score=0.3,   # threshold > 0 → P1-1 不跳过
            embed_fn=failing_embed_fn,
        )
        assert mode == "sequence"   # fallback 路径
        # nginx 相关应被保留
        assert any("nginx" in t["q"] for t in selected)

    @pytest.mark.asyncio
    async def test_p1_1_skips_scoring_when_candidates_le_turns_and_threshold_zero(self):
        """P1-1：候选数 ≤ turns 且 threshold=0 时跳过评分，mode='none'"""
        builder = self._builder()
        turns_data = self._make_turns(["question a", "question b"])

        called = []

        async def tracking_embed_fn(texts):
            called.append(len(texts))
            return [[1.0, 0.0]] * len(texts)

        selected, mode, _ = await builder._apply_relevance(
            turns_data, turns=5,           # 候选 2 ≤ turns 5
            current_question="question x",
            relevance_min_score=0.0,       # 阈值为 0
            embed_fn=tracking_embed_fn,
        )
        assert mode == "none"
        assert not called, "P1-1 应跳过 embed_fn 调用"
        assert len(selected) == 2

    @pytest.mark.asyncio
    async def test_p1_1_does_not_skip_when_threshold_gt_zero(self):
        """P1-1：threshold > 0 时即使候选 ≤ turns 也必须评分"""
        builder = self._builder()
        turns_data = self._make_turns(["question a", "question b"])

        called = []

        async def tracking_embed_fn(texts):
            called.append(len(texts))
            return [[1.0, 0.0]] * len(texts)

        _, mode, _ = await builder._apply_relevance(
            turns_data, turns=5,
            current_question="question x",
            relevance_min_score=0.3,       # 有阈值 → 必须评分
            embed_fn=tracking_embed_fn,
        )
        assert mode == "embedding"
        assert called, "有 threshold 时不应跳过 embed_fn"

    @pytest.mark.asyncio
    async def test_relevance_threshold_filters_low_scoring_turns(self):
        """低相关 turns 被阈值过滤后不进入结果"""
        builder = self._builder()
        turns_data = self._make_turns(["python 类型注解", "redis 过期策略"])

        # SequenceMatcher path（embed_fn=None）；"python 类型注解" 与 "python" 高相似
        selected, mode, _ = await builder._apply_relevance(
            turns_data, turns=5,
            current_question="python",
            relevance_min_score=0.4,
            embed_fn=None,
        )
        assert mode == "sequence"
        assert all(t["q"] != "redis 过期策略" for t in selected)

    @pytest.mark.asyncio
    async def test_top_n_selection_when_candidates_exceed_turns(self):
        """候选超过 turns 时选 top-N，结果按时间正序"""
        builder = self._builder()
        # 4 个候选，turns=2
        turns_data = [
            {"q": "topic_a high", "a": "ans", "q_id": 1, "a_id": 101},
            {"q": "topic_b low",  "a": "ans", "q_id": 2, "a_id": 102},
            {"q": "topic_a mid", "a": "ans", "q_id": 3, "a_id": 103},
            {"q": "topic_b low2", "a": "ans", "q_id": 4, "a_id": 104},
        ]

        async def mock_embed_fn(texts):
            # texts[0]=query, texts[1..4]=turns
            return [
                [1.0, 0.0],   # query
                [0.9, 0.1],   # topic_a high → cosine ≈ 0.9
                [0.0, 1.0],   # topic_b low  → cosine ≈ 0.0
                [0.7, 0.3],   # topic_a mid  → cosine ≈ 0.7
                [0.0, 1.0],   # topic_b low2 → cosine ≈ 0.0
            ]

        selected, mode, _ = await builder._apply_relevance(
            turns_data, turns=2,
            current_question="topic a query",
            relevance_min_score=0.0,
            embed_fn=mock_embed_fn,
        )
        assert mode == "embedding"
        assert len(selected) == 2
        # top-2：topic_a high(q_id=1) 和 topic_a mid(q_id=3)，按时间正序
        assert selected[0]["q_id"] == 1
        assert selected[1]["q_id"] == 3

    @pytest.mark.asyncio
    async def test_no_current_question_returns_all_up_to_turns(self):
        """current_question 为空时直接返回最近 turns 条，mode='none'"""
        builder = self._builder()
        turns_data = self._make_turns(["q1", "q2", "q3", "q4"])
        selected, mode, _ = await builder._apply_relevance(
            turns_data, turns=2,
            current_question="",
        )
        assert mode == "none"
        assert len(selected) == 2


class TestSummaryRelevance:
    def _builder(self):
        return MemoryBuilder(AsyncMock())

    @pytest.mark.asyncio
    async def test_summary_filtered_when_irrelevant(self):
        builder = self._builder()

        async def mock_embed_fn(texts):
            return [
                [1.0, 0.0],
                [0.0, 1.0],
            ]

        summary, score, mode = await builder._apply_summary_relevance(
            summary="这是关于篮球明星的会话摘要",
            current_question="如何部署 Kubernetes 集群",
            relevance_min_score=0.3,
            embed_fn=mock_embed_fn,
        )
        assert summary is None
        assert mode == "embedding"
        assert score == pytest.approx(0.0, rel=1e-6)

    @pytest.mark.asyncio
    async def test_summary_kept_when_relevant(self):
        builder = self._builder()

        async def mock_embed_fn(texts):
            return [
                [1.0, 0.0],
                [0.95, 0.05],
            ]

        summary, score, mode = await builder._apply_summary_relevance(
            summary="这是关于 Kubernetes 集群部署步骤的摘要",
            current_question="如何部署 Kubernetes 集群",
            relevance_min_score=0.3,
            embed_fn=mock_embed_fn,
        )
        assert summary == "这是关于 Kubernetes 集群部署步骤的摘要"
        assert mode == "embedding"
        assert score is not None and score > 0.9

    @pytest.mark.asyncio
    async def test_build_drops_irrelevant_summary_only_memory(self):
        builder = self._builder()
        answer_llm = MagicMock(provider="test_provider", model_name="test_model")
        memory_config = MagicMock(
            enabled=True,
            related_top_n=5,
            denoise_enabled=True,
            dedup_threshold=0.85,
            relevance_min_score=0.3,
            session_history_scan_enabled=False,
            session_history_max_messages=2000,
        )

        async def mock_embed_fn(texts):
            return [
                [1.0, 0.0],
                [0.0, 1.0],
            ]

        memory_text, stats = await builder.build(
            session_id=1,
            memory_config=memory_config,
            answer_llm=answer_llm,
            current_question="如何部署 Kubernetes 集群",
            embed_fn=mock_embed_fn,
            preloaded=("这是关于篮球明星的会话摘要", []),
        )
        assert memory_text == ""
        assert stats["summary_injected"] is False
        assert stats["memory_tokens"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


# ---------------------------------------------------------------------------
# _turn_similarity — 去重阈值 0.85 边界行为验证
# ---------------------------------------------------------------------------

class TestTurnSimilarityBoundary:
    """验证 _turn_similarity 在阈值 0.85 边界两侧的行为。

    构造原则：
      "abcdefghijklmnopqrst" (20 chars) vs "abcdefghijklmnopqXYZ" (20 chars)
      LCS = "abcdefghijklmnopq" (17 chars) → ratio = 2*17/40 = 0.85
    Q 短于 10 字时 A 权重不计入 (见 _turn_similarity 实现)，所以 turn_sim = q_sim。
    """

    _BASE = "abcdefghijklmnopqrst"   # 20 chars
    _AT_085 = "abcdefghijklmnopqXYZ"  # 17 common → ratio 0.85
    _BELOW_085 = "abcdefghijklmnopXYZW" # 16 common → ratio 0.80
    _ABOVE_085 = "abcdefghijklmnopqrXY" # 18 common → ratio 0.90

    def _turn(self, q: str) -> dict:
        return {"q": q, "a": "x"}  # "x" len=1 < 10, so A weight skipped

    def test_similarity_at_threshold_equals_085(self):
        from difflib import SequenceMatcher
        sim = SequenceMatcher(None, self._BASE, self._AT_085).ratio()
        assert abs(sim - 0.85) < 1e-9, f"期望 0.85，实际 {sim}"

    def test_turn_similarity_at_085(self):
        sim = MemoryBuilder._turn_similarity(
            self._turn(self._BASE), self._turn(self._AT_085)
        )
        assert abs(sim - 0.85) < 1e-9, f"期望 0.85，实际 {sim}"

    def test_turn_similarity_below_085(self):
        sim = MemoryBuilder._turn_similarity(
            self._turn(self._BASE), self._turn(self._BELOW_085)
        )
        assert sim < 0.85, f"期望 < 0.85，实际 {sim}"

    def test_turn_similarity_above_085(self):
        sim = MemoryBuilder._turn_similarity(
            self._turn(self._BASE), self._turn(self._ABOVE_085)
        )
        assert sim > 0.85, f"期望 > 0.85，实际 {sim}"

    @pytest.mark.asyncio
    async def test_dedup_removes_at_threshold(self):
        """相似度 == 阈值 (0.85)：应被去重（>= threshold）。"""
        rows = [
            _make_msg(4, "user", "current"),
            _make_msg(3, "assistant", "answer B"),
            _make_msg(2, "assistant", "answer A"),
            _make_msg(1, "user", self._BASE),
        ]
        # Inject second turn with same user message at threshold similarity
        rows.insert(2, _make_msg(2, "user", self._AT_085))

        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=5, denoise=False, dedup_threshold=0.85
        )
        turns = _turns(result)
        # Both turns have Q-similarity = 0.85 → one should be deduplicated
        assert len(turns) == 1, f"期望 1（去重后），实际 {len(turns)}"

    @pytest.mark.asyncio
    async def test_dedup_keeps_both_below_threshold(self):
        """相似度 < 阈值 (0.85)：两条都保留。"""
        rows = [
            _make_msg(5, "user", "current"),
            _make_msg(4, "assistant", "answer B"),
            _make_msg(3, "user", self._BELOW_085),
            _make_msg(2, "assistant", "answer A"),
            _make_msg(1, "user", self._BASE),
        ]
        builder = MemoryBuilder(_make_session(rows))
        result = await builder._load_related_top_n(
            session_id=1, turns=5, denoise=False, dedup_threshold=0.85
        )
        turns = _turns(result)
        assert len(turns) == 2, f"期望 2（相似度 < 0.85，不去重），实际 {len(turns)}"
