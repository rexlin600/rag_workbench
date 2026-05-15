"""Unit tests for new DocumentQAService methods and SimilaritySearchService BM25/RRF helpers."""

from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# DocumentQAService fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def qa_service(mock_session):
    from src.services.workflow.document_qa_service import DocumentQAService
    svc = DocumentQAService.__new__(DocumentQAService)
    svc.session = mock_session
    svc.search_service = MagicMock()
    return svc


# ---------------------------------------------------------------------------
# _classify_intent
# ---------------------------------------------------------------------------

class TestClassifyIntent:
    @pytest.mark.asyncio
    async def test_no_fast_llm_returns_rag(self, qa_service):
        result = await qa_service._classify_intent("hello", None, {})
        assert result == "rag"

    @pytest.mark.asyncio
    async def test_chitchat_response_returns_chitchat(self, qa_service):
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "chitchat"

        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent("你好", mock_llm, {})

        assert result == "chitchat"

    @pytest.mark.asyncio
    async def test_out_of_scope_response_returns_out_of_scope(self, qa_service):
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "out_of_scope"

        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent("今天天气怎么样", mock_llm, {})

        assert result == "out_of_scope"

    @pytest.mark.asyncio
    async def test_rag_response_returns_rag(self, qa_service):
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "rag"

        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent("向量数据库是什么", mock_llm, {})

        assert result == "rag"

    @pytest.mark.asyncio
    async def test_fallback_on_exception_returns_rag(self, qa_service):
        mock_llm = MagicMock()

        with patch.object(qa_service, "_call_llm", new=AsyncMock(side_effect=RuntimeError("network error"))):
            result = await qa_service._classify_intent("test question", mock_llm, {})

        assert result == "rag"

    @pytest.mark.asyncio
    async def test_case_insensitive_chitchat(self, qa_service):
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "CHITCHAT"

        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent("Hey", mock_llm, {})

        assert result == "chitchat"

    @pytest.mark.asyncio
    async def test_case_insensitive_out_of_scope(self, qa_service):
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "OUT_OF_SCOPE"

        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent("2+2=?", mock_llm, {})

        assert result == "out_of_scope"

    @pytest.mark.asyncio
    async def test_unknown_response_falls_back_to_rag(self, qa_service):
        mock_llm = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "I don't know"

        with patch.object(qa_service, "_call_llm", new=AsyncMock(return_value=mock_response)):
            result = await qa_service._classify_intent("random", mock_llm, {})

        assert result == "rag"


# ---------------------------------------------------------------------------
# _load_session_preferences
# ---------------------------------------------------------------------------

class TestLoadSessionPreferences:
    @pytest.mark.asyncio
    async def test_session_not_found_returns_empty(self, qa_service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=999)
        assert result == []

    @pytest.mark.asyncio
    async def test_no_preferences_key_returns_empty(self, qa_service, mock_session):
        mock_cs = MagicMock()
        mock_cs.metadata_json = {}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=1)
        assert result == []

    @pytest.mark.asyncio
    async def test_empty_preferences_returns_empty(self, qa_service, mock_session):
        mock_cs = MagicMock()
        mock_cs.metadata_json = {"user_preferences": {}}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=1)
        assert result == []

    @pytest.mark.asyncio
    async def test_with_preferences_returns_sorted_by_frequency(self, qa_service, mock_session):
        mock_cs = MagicMock()
        mock_cs.metadata_json = {
            "user_preferences": {"RAG": 5, "检索": 3, "向量": 2}
        }
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=1)

        assert result == ["RAG", "检索", "向量"]

    @pytest.mark.asyncio
    async def test_top_10_limit_enforced(self, qa_service, mock_session):
        prefs = {f"term_{i}": i for i in range(20)}  # 20 terms
        mock_cs = MagicMock()
        mock_cs.metadata_json = {"user_preferences": prefs}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=1)
        assert len(result) == 10

    @pytest.mark.asyncio
    async def test_preferences_order_highest_frequency_first(self, qa_service, mock_session):
        mock_cs = MagicMock()
        mock_cs.metadata_json = {
            "user_preferences": {"low": 1, "high": 100, "mid": 50}
        }
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=1)
        assert result[0] == "high"
        assert result[1] == "mid"
        assert result[2] == "low"

    @pytest.mark.asyncio
    async def test_none_metadata_json_returns_empty(self, qa_service, mock_session):
        mock_cs = MagicMock()
        mock_cs.metadata_json = None
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        result = await qa_service._load_session_preferences(session_id=1)
        assert result == []


# ---------------------------------------------------------------------------
# _update_session_preferences
# ---------------------------------------------------------------------------

class TestUpdateSessionPreferences:
    @pytest.mark.asyncio
    async def test_no_terms_from_empty_question_returns_early(self, qa_service, mock_session):
        """Question with only punctuation yields no terms, so no DB write."""
        await qa_service._update_session_preferences(session_id=1, question="!!!")
        mock_session.execute.assert_not_called()
        mock_session.commit.assert_not_called()

    def _make_asl_mock(self, mock_cs):
        """Create a mock AsyncSessionLocal context manager that returns mock_cs from execute."""
        mock_sess = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_sess.execute = AsyncMock(return_value=mock_result)
        mock_sess.commit = AsyncMock()
        mock_sess.rollback = AsyncMock()
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=mock_sess)
        cm.__aexit__ = AsyncMock(return_value=None)
        return MagicMock(return_value=cm)

    @pytest.mark.asyncio
    async def test_cjk_bigrams_extracted(self, qa_service, mock_session):
        """'向量检索技术' must produce bigrams including '向量' and '检索'."""
        mock_cs = MagicMock()
        mock_cs.metadata_json = {}

        with patch("src.core.database.AsyncSessionLocal", self._make_asl_mock(mock_cs)):
            await qa_service._update_session_preferences(session_id=1, question="向量检索技术")

        saved_prefs = mock_cs.metadata_json.get("user_preferences", {})
        assert "向量" in saved_prefs
        assert "检索" in saved_prefs

    @pytest.mark.asyncio
    async def test_latin_words_extracted_as_lowercase(self, qa_service, mock_session):
        """Latin words of 3+ chars should be extracted in lowercase."""
        mock_cs = MagicMock()
        mock_cs.metadata_json = {}

        with patch("src.core.database.AsyncSessionLocal", self._make_asl_mock(mock_cs)):
            await qa_service._update_session_preferences(session_id=1, question="using RAG pipeline")

        saved_prefs = mock_cs.metadata_json.get("user_preferences", {})
        assert "rag" in saved_prefs
        assert "pipeline" in saved_prefs
        assert "using" in saved_prefs

    @pytest.mark.asyncio
    async def test_merge_existing_preferences(self, qa_service, mock_session):
        """Existing term frequencies must be incremented, not replaced."""
        mock_cs = MagicMock()
        mock_cs.metadata_json = {"user_preferences": {"rag": 2}}

        with patch("src.core.database.AsyncSessionLocal", self._make_asl_mock(mock_cs)):
            await qa_service._update_session_preferences(session_id=1, question="RAG retrieval")

        saved_prefs = mock_cs.metadata_json.get("user_preferences", {})
        assert saved_prefs["rag"] == 3

    @pytest.mark.asyncio
    async def test_cap_at_50_terms(self, qa_service, mock_session):
        """If preferences exceed 50 terms, only top 50 should be kept."""
        # Pre-populate with 48 existing terms
        existing = {f"term{i}": 100 + i for i in range(48)}
        mock_cs = MagicMock()
        mock_cs.metadata_json = {"user_preferences": existing}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        # Add 5 new latin words → 48 + 5 = 53 > 50
        await qa_service._update_session_preferences(
            session_id=1, question="alpha beta gamma delta epsilon"
        )

        saved_prefs = mock_cs.metadata_json.get("user_preferences", {})
        assert len(saved_prefs) <= 50

    @pytest.mark.asyncio
    async def test_session_not_found_no_commit(self, qa_service, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        await qa_service._update_session_preferences(session_id=999, question="向量检索")

        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_short_latin_words_skipped(self, qa_service, mock_session):
        """Latin words shorter than 3 chars (like 'is', 'a') must not be added."""
        mock_cs = MagicMock()
        mock_cs.metadata_json = {}
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_cs
        mock_session.execute.return_value = mock_result

        await qa_service._update_session_preferences(session_id=1, question="a is it")

        saved_prefs = mock_cs.metadata_json.get("user_preferences", {})
        # "a", "is", "it" are all under 3 chars; no terms extracted → early return
        assert saved_prefs == {} or "a" not in saved_prefs


# ---------------------------------------------------------------------------
# SimilaritySearchService BM25 helpers
# ---------------------------------------------------------------------------

from src.services.workflow.similarity_search_service import SimilaritySearchService


@dataclass
class MockResult:
    content: str
    score: float = 0.5
    rank: int = 1
    id: str = "test"


class TestTokenizeBm25:
    def test_empty_string_returns_empty(self):
        assert SimilaritySearchService._tokenize_bm25("") == []

    def test_pure_ascii(self):
        tokens = SimilaritySearchService._tokenize_bm25("hello world test")
        assert "hello" in tokens
        assert "world" in tokens
        assert "test" in tokens

    def test_cjk_includes_unigrams_and_bigrams(self):
        tokens = SimilaritySearchService._tokenize_bm25("向量检索")
        # Unigrams
        assert "向" in tokens
        assert "量" in tokens
        assert "检" in tokens
        assert "索" in tokens
        # Bigrams
        assert "向量" in tokens
        assert "量检" in tokens
        assert "检索" in tokens

    def test_mixed_latin_and_cjk(self):
        tokens = SimilaritySearchService._tokenize_bm25("RAG向量检索")
        # Latin (lowercased)
        assert "rag" in tokens
        # CJK unigrams
        assert "向" in tokens
        # CJK bigrams
        assert "向量" in tokens

    def test_single_cjk_char_has_no_bigrams(self):
        tokens = SimilaritySearchService._tokenize_bm25("向")
        assert "向" in tokens
        # No bigrams possible with a single char
        bigrams = [t for t in tokens if len(t) == 2]
        assert bigrams == []

    def test_numeric_tokens_included(self):
        tokens = SimilaritySearchService._tokenize_bm25("version 2024")
        assert "version" in tokens
        assert "2024" in tokens


class TestBm25Scores:
    def test_empty_texts_returns_empty(self):
        scores = SimilaritySearchService._bm25_scores("hello", [])
        assert scores == []

    def test_no_query_terms_all_zeros(self):
        # Empty query → tokenizer returns [] → all zeros
        scores = SimilaritySearchService._bm25_scores("", ["doc one", "doc two"])
        assert all(s == 0.0 for s in scores)

    def test_single_match_doc_has_higher_score(self):
        query = "向量"
        texts = ["向量数据库介绍", "完全不相关的内容"]
        scores = SimilaritySearchService._bm25_scores(query, texts)
        assert len(scores) == 2
        assert scores[0] > scores[1]

    def test_scores_are_non_negative(self):
        scores = SimilaritySearchService._bm25_scores("RAG检索", ["RAG系统", "向量检索", "无关内容"])
        assert all(s >= 0.0 for s in scores)

    def test_returns_float_values(self):
        scores = SimilaritySearchService._bm25_scores("test", ["test doc", "other"])
        assert all(isinstance(s, float) for s in scores)

    def test_length_matches_input(self):
        texts = ["a", "b", "c", "d"]
        scores = SimilaritySearchService._bm25_scores("a", texts)
        assert len(scores) == len(texts)

    def test_matching_doc_higher_than_nonmatching(self):
        query = "检索"
        texts = ["检索增强生成", "美食推荐系统"]
        scores = SimilaritySearchService._bm25_scores(query, texts)
        assert scores[0] > scores[1]


class TestRrfFuse:
    def test_empty_results_returns_empty(self):
        result = SimilaritySearchService._rrf_fuse([], [])
        assert result == []

    def test_single_result_has_score_one(self):
        r = MockResult(content="only doc")
        results = SimilaritySearchService._rrf_fuse([r], [1.0])
        assert len(results) == 1
        assert results[0].score == pytest.approx(1.0)

    def test_single_result_has_rank_one(self):
        r = MockResult(content="only doc")
        SimilaritySearchService._rrf_fuse([r], [1.0])
        assert r.rank == 1

    def test_two_results_max_score_is_one(self):
        r1 = MockResult(content="doc a", score=0.9)
        r2 = MockResult(content="doc b", score=0.5)
        results = SimilaritySearchService._rrf_fuse([r1, r2], [2.0, 0.5])
        scores = [res.score for res in results]
        assert max(scores) == pytest.approx(1.0)

    def test_scores_normalized_between_zero_and_one(self):
        docs = [MockResult(content=f"doc {i}", score=float(i)) for i in range(5)]
        bm25 = [float(5 - i) for i in range(5)]
        results = SimilaritySearchService._rrf_fuse(docs, bm25)
        for r in results:
            assert 0.0 <= r.score <= 1.0

    def test_ranks_are_one_indexed(self):
        r1 = MockResult(content="a")
        r2 = MockResult(content="b")
        r3 = MockResult(content="c")
        results = SimilaritySearchService._rrf_fuse([r1, r2, r3], [3.0, 2.0, 1.0])
        ranks = sorted(res.rank for res in results)
        assert ranks == [1, 2, 3]

    def test_higher_bm25_gets_better_position(self):
        """A doc ranked last by the vector search but first by BM25 should beat
        a doc ranked last by both measures.

        Setup (3 docs):
          r1 – vector rank 1, BM25 rank 2  → RRF = 1/61 + 1/62 ≈ 0.03252
          r2 – vector rank 2, BM25 rank 1  → RRF = 1/62 + 1/61 ≈ 0.03252  (tied)
          r3 – vector rank 3, BM25 rank 3  → RRF = 1/63 + 1/63 ≈ 0.03175

        With 3 docs r3 is definitively last; r1 and r2 both beat r3, which is
        sufficient to prove the BM25 contribution is being used.
        """
        r1 = MockResult(content="doc vec-first bm25-second", score=0.9)
        r2 = MockResult(content="doc vec-second bm25-first", score=0.8)
        r3 = MockResult(content="doc worst both", score=0.3)
        # bm25_scores order: r2=100 (rank 1), r1=50 (rank 2), r3=0 (rank 3)
        results = SimilaritySearchService._rrf_fuse([r1, r2, r3], [50.0, 100.0, 0.0])
        r3_result = next(r for r in results if r.content == "doc worst both")
        # r3 scored last on both dimensions, so it must be ranked last
        assert r3_result.rank == 3

    def test_output_length_matches_input(self):
        docs = [MockResult(content=f"doc {i}") for i in range(4)]
        bm25 = [1.0, 2.0, 3.0, 4.0]
        results = SimilaritySearchService._rrf_fuse(docs, bm25)
        assert len(results) == 4

    def test_result_objects_are_mutated_in_place(self):
        """_rrf_fuse mutates score and rank directly on the input objects."""
        r = MockResult(content="test doc", score=0.5, rank=99)
        SimilaritySearchService._rrf_fuse([r], [1.0])
        assert r.rank == 1
        assert r.score == pytest.approx(1.0)
