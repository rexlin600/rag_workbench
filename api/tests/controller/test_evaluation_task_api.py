"""Controller tests for EvaluationTask API endpoints and pre-existing evaluation endpoints."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

EVAL_SVC = "src.controller.workflow.evaluation_api.EvaluationService"


def _mock_task(id=1, status="pending", progress=0):
    obj = MagicMock()
    obj.id = id
    obj.eval_set_id = 1
    obj.collection_name = "test_coll"
    obj.llm_provider = "openai"
    obj.llm_model = "gpt-4"
    obj.rerank_enabled = False
    obj.eval_mode = "baseline"
    obj.sample_size = 100
    obj.sample_strategy = "random"
    obj.selected_categories_text = "[]"
    obj.total_candidates = 0
    obj.actual_sample_size = 0
    obj.status = status
    obj.progress = progress
    obj.progress_detail = ""
    obj.run_id = None
    obj.error_message = None
    obj.created_at = None
    obj.updated_at = None
    return obj


# ---------------------------------------------------------------------------
# POST /api/v1/evaluations/tasks
# ---------------------------------------------------------------------------

class TestCreateTask:
    def test_creates_task_returns_200(self, client):
        task = _mock_task(id=1)

        with patch(EVAL_SVC) as MockSvc, \
             patch("src.controller.workflow.evaluation_api._run_eval_task"):
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.has_running_task.return_value = False
            mock_svc.create_task.return_value = task

            resp = client.post("/api/v1/evaluations/tasks", json={
                "eval_set_id": 1,
                "provider": "milvus",
                "vector_db_name": "Milvus",
                "collection_name": "test_coll",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-large",
                "llm_provider": "openai",
                "llm_model": "gpt-4",
            })

        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == 1
        assert body["status"] == "pending"

    def test_returns_409_when_running(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.has_running_task.return_value = True

            resp = client.post("/api/v1/evaluations/tasks", json={
                "eval_set_id": 1,
                "provider": "milvus",
                "vector_db_name": "Milvus",
                "collection_name": "test_coll",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-large",
                "llm_provider": "openai",
                "llm_model": "gpt-4",
            })

        assert resp.status_code == 409

    def test_missing_fields_returns_422(self, client):
        resp = client.post("/api/v1/evaluations/tasks", json={"eval_set_id": 1})
        assert resp.status_code == 422

    def test_category_strategy_requires_categories(self, client):
        resp = client.post("/api/v1/evaluations/tasks", json={
            "eval_set_id": 1,
            "provider": "milvus",
            "vector_db_name": "Milvus",
            "collection_name": "test_coll",
            "embedding_provider": "openai",
            "embedding_model": "text-embedding-3-large",
            "llm_provider": "openai",
            "llm_model": "gpt-4",
            "sample_strategy": "category",
            "selected_categories": [],
        })
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# GET /api/v1/evaluations/tasks
# ---------------------------------------------------------------------------

class TestListTasks:
    def test_returns_list(self, client):
        task = _mock_task(id=1, status="done", progress=100)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_tasks.return_value = ([task], 1)

            resp = client.get("/api/v1/evaluations/tasks")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert body["items"][0]["status"] == "done"

    def test_returns_empty_list(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_tasks.return_value = ([], 0)

            resp = client.get("/api/v1/evaluations/tasks")

        assert resp.status_code == 200
        assert resp.json()["total"] == 0


# ---------------------------------------------------------------------------
# GET /api/v1/evaluations/tasks/{task_id}
# ---------------------------------------------------------------------------

class TestGetTask:
    def test_returns_task_when_found(self, client):
        task = _mock_task(id=3, status="running", progress=60)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_task.return_value = task

            resp = client.get("/api/v1/evaluations/tasks/3")

        assert resp.status_code == 200
        body = resp.json()
        assert body["progress"] == 60
        assert body["status"] == "running"

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_task.return_value = None

            resp = client.get("/api/v1/evaluations/tasks/999")

        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Pre-existing evaluation endpoints
# ---------------------------------------------------------------------------

def _mock_run(id=1):
    obj = MagicMock()
    obj.id = id
    obj.name = "test-run"
    obj.notes = None
    obj.eval_framework = "baseline"
    obj.eval_set_name = "sample"
    obj.collection_name = "coll"
    obj.embedding_provider = "hf"
    obj.embedding_model = "bge"
    obj.llm_provider = "openai"
    obj.llm_model = "gpt-4"
    obj.rerank_enabled = False
    obj.eval_mode = "baseline"
    obj.sample_size = 100
    obj.sample_strategy = "random"
    obj.selected_categories_text = None
    obj.total_candidates = 1000
    obj.total_questions = 5
    obj.success_count = 5
    obj.avg_latency_s = 1.5
    obj.avg_keyword_recall = 0.8
    obj.avg_context_hit_rate = 0.9
    obj.avg_answer_relevance = None
    obj.avg_faithfulness = None
    obj.avg_context_precision = None
    obj.avg_context_recall = None
    obj.deleted_flag = False
    obj.created_at = None
    obj.updated_at = None
    return obj


def _mock_result(id=1):
    obj = MagicMock()
    obj.id = id
    obj.run_id = 1
    obj.question_id = "q1"
    obj.category = "concept"
    obj.question = "Q?"
    obj.reference_answer = None
    obj.answer_preview = "A"
    obj.latency_s = 1.0
    obj.context_count = 2
    obj.keyword_recall = 0.9
    obj.context_hit_rate = 1.0
    obj.answer_relevance = None
    obj.faithfulness = None
    obj.context_precision = None
    obj.context_recall = None
    obj.error = None
    obj.created_at = None
    return obj


class TestCreateEvaluationRun:
    def test_creates_run_returns_200(self, client):
        run = _mock_run(id=1)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_run.return_value = run

            resp = client.post("/api/v1/evaluations", json={
                "name": "test-run",
                "eval_set_name": "sample",
                "collection_name": "coll",
                "embedding_provider": "hf",
                "embedding_model": "bge",
                "llm_provider": "openai",
                "llm_model": "gpt-4",
                "total_questions": 5,
                "success_count": 5,
                "avg_latency_s": 1.5,
            })

        assert resp.status_code == 200
        assert resp.json()["name"] == "test-run"


class TestListEvaluationRuns:
    def test_returns_list(self, client):
        run = _mock_run(id=1)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_runs.return_value = ([run], 1)

            resp = client.get("/api/v1/evaluations")

        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_empty_list(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_runs.return_value = ([], 0)

            resp = client.get("/api/v1/evaluations")

        assert resp.json()["total"] == 0


class TestGetEvaluationRun:
    def test_returns_run_when_found(self, client):
        run = _mock_run(id=5)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_run.return_value = run

            resp = client.get("/api/v1/evaluations/5")

        assert resp.status_code == 200
        assert resp.json()["id"] == 5

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_run.return_value = None

            resp = client.get("/api/v1/evaluations/999")

        assert resp.status_code == 404


class TestGetEvaluationTrend:
    def test_returns_trend_points(self, client):
        run = _mock_run(id=1)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_trend.return_value = [run]

            resp = client.get("/api/v1/evaluations/trend")

        assert resp.status_code == 200
        assert len(resp.json()["points"]) == 1


class TestListEvaluationResults:
    def test_returns_results(self, client):
        result = _mock_result(id=1)

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_results.return_value = ([result], 1)

            resp = client.get("/api/v1/evaluations/1/results")

        assert resp.status_code == 200
        assert resp.json()["total"] == 1


# ---------------------------------------------------------------------------
# _load_judge_config helper function tests
# ---------------------------------------------------------------------------

class TestLoadJudgeConfig:
    """Tests for _load_judge_config behavior added in the RAGAS bug-fix batch."""

    def test_returns_none_when_judge_disabled(self):
        """When judge_enabled=False, _load_judge_config must return None immediately."""
        import asyncio
        from src.controller.workflow.evaluation_api import _load_judge_config
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
            judge_enabled=False,
        )
        mock_session = AsyncMock()
        result = asyncio.run(_load_judge_config(mock_session, payload))
        assert result is None
        mock_session.execute.assert_not_called()

    def test_falls_back_to_rag_llm_when_config_deleted(self, monkeypatch):
        """When judge_llm_config_id is set but the record is deleted/disabled, falls back to RAG LLM."""
        import asyncio
        from src.controller.workflow.evaluation_api import _load_judge_config
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        monkeypatch.setenv("OPENAI_API_KEY", "sk-fallback")

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
            judge_enabled=True,
            judge_llm_config_id=999,
        )

        mock_session = AsyncMock()
        mock_execute_result = MagicMock()
        mock_execute_result.scalar_one_or_none.return_value = None  # deleted/disabled → not found
        mock_session.execute.return_value = mock_execute_result

        result = asyncio.run(_load_judge_config(mock_session, payload))

        assert result is not None
        assert result.provider == "openai"
        assert result.model_name == "gpt-4"

    def test_fallback_picks_up_rag_base_url_from_db(self, monkeypatch):
        """When no judge_llm_config_id, fallback should query RAG LLM config for base_url."""
        import asyncio
        from src.controller.workflow.evaluation_api import _load_judge_config
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
            judge_enabled=True,
            judge_llm_config_id=None,  # use same as RAG
        )

        mock_rag_row = MagicMock()
        mock_rag_row.base_url = "https://my-proxy.example.com/v1"

        mock_session = AsyncMock()
        mock_execute_result = MagicMock()
        mock_execute_result.scalar_one_or_none.return_value = mock_rag_row
        mock_session.execute.return_value = mock_execute_result

        result = asyncio.run(_load_judge_config(mock_session, payload))

        assert result is not None
        assert result.base_url == "https://my-proxy.example.com/v1"

    def test_returns_judge_config_from_db_when_found(self, monkeypatch):
        """When judge_llm_config_id finds a valid (non-deleted, enabled) record, uses its config."""
        import asyncio
        from src.controller.workflow.evaluation_api import _load_judge_config
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-deepseek")

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
            judge_enabled=True,
            judge_llm_config_id=7,
        )

        mock_row = MagicMock()
        mock_row.provider = "deepseek"
        mock_row.model_name = "deepseek-chat"
        mock_row.base_url = "https://api.deepseek.com/v1"

        mock_session = AsyncMock()
        mock_execute_result = MagicMock()
        mock_execute_result.scalar_one_or_none.return_value = mock_row
        mock_session.execute.return_value = mock_execute_result

        result = asyncio.run(_load_judge_config(mock_session, payload))

        assert result is not None
        assert result.provider == "deepseek"
        assert result.model_name == "deepseek-chat"


# ---------------------------------------------------------------------------
# embed_fn construction and initial avg_* = None tests
# ---------------------------------------------------------------------------

class TestRunEvalTaskNewFixes:
    """Tests specifically for bug-fix batches: embed_fn wiring, avg_* init, and judge-cfg-in-try."""

    def test_judge_config_failure_marks_task_failed(self):
        """When judge_enabled=True and API key is missing, task must be marked failed
        (not stuck in 'running'). Verifies _load_judge_config is inside the try block."""
        import asyncio
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="no_such_provider", llm_model="some-model",
            judge_enabled=True,
        )

        mock_question = MagicMock()
        mock_question.id = 1; mock_question.category = "c"
        mock_question.question = "Q?"; mock_question.expected_keywords = ""
        mock_question.reference_answer = ""

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.SimilaritySearchService") as MockSimSvc:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]

            # _load_judge_config will raise ValueError (no API key for unknown provider)
            MockSimSvc.return_value.create_embed_fn = AsyncMock(return_value=None)

            asyncio.run(_run_eval_task(1, payload, "tok"))

        calls = mock_svc.update_task.call_args_list
        statuses = [c.kwargs.get("status") for c in calls]
        assert "failed" in statuses, "task must be marked failed when judge config raises"

    def test_embed_fn_created_when_judge_enabled(self):
        """When judge_enabled=True, SimilaritySearchService.create_embed_fn is called."""
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
            judge_enabled=True,
        )

        mock_question = MagicMock()
        mock_question.id = 1; mock_question.category = "concept"
        mock_question.question = "Q?"; mock_question.expected_keywords = ""
        mock_question.reference_answer = "A"

        mock_run = MagicMock(); mock_run.id = 10
        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = {
            "data": {"answer": "answer", "search_results": {"results": []}}
        }

        mock_cm, _ = _make_mock_session()
        mock_sim_svc = AsyncMock()
        mock_embed_fn = AsyncMock(return_value=[[0.1, 0.2]])
        mock_sim_svc.create_embed_fn.return_value = mock_embed_fn

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.SimilaritySearchService", return_value=mock_sim_svc), \
             patch("src.controller.workflow.evaluation_api._load_judge_config", return_value=None), \
             patch("src.controller.workflow.evaluation_api.httpx.AsyncClient") as MockClient:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_empty_run.return_value = mock_run

            mock_eval_set = MagicMock(); mock_eval_set.name = "s"
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]
            mock_eval_set_svc.get_set.return_value = mock_eval_set

            mock_http_client = AsyncMock()
            MockClient.return_value.__aenter__.return_value = mock_http_client
            MockClient.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_http_client.post.return_value = mock_http_response

            import asyncio
            asyncio.run(_run_eval_task(1, payload, "tok"))

        mock_sim_svc.create_embed_fn.assert_called_once_with("openai", "text-embedding-3-large")

    def test_embed_fn_not_created_when_judge_disabled(self):
        """When judge_enabled=False (default), SimilaritySearchService is not instantiated."""
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
            judge_enabled=False,
        )

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.SimilaritySearchService") as MockSimSvc:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = []

            import asyncio
            asyncio.run(_run_eval_task(1, payload, "tok"))

        MockSimSvc.assert_not_called()

    def test_initial_avg_ragas_metrics_are_none(self):
        """EvaluationRunCreate must initialise all RAGAS avg_* fields to None, not 0.0."""
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
        )

        mock_question = MagicMock()
        mock_question.id = 1; mock_question.category = "concept"
        mock_question.question = "Q?"; mock_question.expected_keywords = ""
        mock_question.reference_answer = "A"

        mock_run = MagicMock(); mock_run.id = 99
        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = {
            "data": {"answer": "ok", "search_results": {"results": []}}
        }

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.httpx.AsyncClient") as MockClient:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_empty_run.return_value = mock_run

            mock_eval_set = MagicMock(); mock_eval_set.name = "s"
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]
            mock_eval_set_svc.get_set.return_value = mock_eval_set

            mock_http_client = AsyncMock()
            MockClient.return_value.__aenter__.return_value = mock_http_client
            MockClient.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_http_client.post.return_value = mock_http_response

            import asyncio
            asyncio.run(_run_eval_task(1, payload, "tok"))

        run_payload = mock_svc.create_empty_run.call_args.args[0]
        assert run_payload.avg_faithfulness is None
        assert run_payload.avg_answer_relevance is None
        assert run_payload.avg_context_precision is None
        assert run_payload.avg_context_recall is None


class TestDeleteEvaluationRun:
    def test_deletes_and_returns_success(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_run.return_value = True

            resp = client.delete("/api/v1/evaluations/1")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_returns_404_when_not_found(self, client):
        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_run.return_value = False

            resp = client.delete("/api/v1/evaluations/999")

        assert resp.status_code == 404


class TestGetFeedbackStats:
    def test_returns_stats(self, client):
        from src.schemas.workflow.evaluation import FeedbackStats
        stats = FeedbackStats(
            total_messages=100, rated_messages=40,
            thumb_up_count=30, thumb_down_count=10,
            satisfaction_rate=0.75,
        )

        with patch(EVAL_SVC) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_feedback_stats.return_value = stats

            resp = client.get("/api/v1/evaluations/feedback-stats")

        assert resp.status_code == 200
        assert resp.json()["satisfaction_rate"] == 0.75


# ---------------------------------------------------------------------------
# _run_eval_task background function unit test
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# _keyword_recall helper function
# ---------------------------------------------------------------------------

class TestKeywordRecall:
    def test_returns_1_when_no_keywords(self):
        from src.controller.workflow.evaluation_api import _keyword_recall
        assert _keyword_recall("any answer", []) == 1.0

    def test_full_recall(self):
        from src.controller.workflow.evaluation_api import _keyword_recall
        assert _keyword_recall("RAG retrieval answer", ["RAG", "retrieval"]) == 1.0

    def test_partial_recall(self):
        from src.controller.workflow.evaluation_api import _keyword_recall
        assert _keyword_recall("RAG answer", ["RAG", "retrieval"]) == 0.5

    def test_case_insensitive(self):
        from src.controller.workflow.evaluation_api import _keyword_recall
        assert _keyword_recall("rag is great", ["RAG"]) == 1.0

    def test_zero_recall(self):
        from src.controller.workflow.evaluation_api import _keyword_recall
        assert _keyword_recall("unrelated answer", ["RAG", "BM25"]) == 0.0


class TestExtractSearchResults:
    def test_returns_results_field_from_dict(self):
        from src.controller.workflow.evaluation_api import _extract_search_results
        assert _extract_search_results({"results": [{"id": 1}]}) == [{"id": 1}]

    def test_returns_empty_when_results_field_missing(self):
        from src.controller.workflow.evaluation_api import _extract_search_results
        assert _extract_search_results({"total": 0}) == []


class TestSelectEvalQuestions:
    def test_random_sampling_returns_requested_size(self):
        from src.controller.workflow.evaluation_api import _select_eval_questions
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4", sample_size=2, sample_strategy="random",
        )
        questions = [MagicMock(id=i, category="concept") for i in range(5)]
        sampled, total = _select_eval_questions(questions, payload)
        assert total == 5
        assert len(sampled) == 2

    def test_category_sampling_filters_categories(self):
        from src.controller.workflow.evaluation_api import _select_eval_questions
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4", sample_size=10, sample_strategy="category",
            selected_categories=["concept"],
        )
        q1 = MagicMock(id=1, category="concept")
        q2 = MagicMock(id=2, category="technical")
        sampled, total = _select_eval_questions([q1, q2], payload)
        assert total == 1
        assert sampled == [q1]


# ---------------------------------------------------------------------------
# _run_eval_task background function unit test
# ---------------------------------------------------------------------------

def _make_mock_session():
    mock_session = AsyncMock()
    mock_cm = AsyncMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=None)
    return mock_cm, mock_session


class TestRunEvalTask:
    def test_marks_failed_when_no_questions(self):
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
        )

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = []

            asyncio.run(_run_eval_task(1, payload, "token"))

            mock_svc.update_task.assert_called_with(
                1, status="failed", error_message="评估集无题目"
            )

    def test_handles_http_error_response(self):
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
        )

        mock_question = MagicMock()
        mock_question.id = 1
        mock_question.category = "concept"
        mock_question.question = "Q?"
        mock_question.expected_keywords = ""
        mock_question.reference_answer = ""

        mock_run = MagicMock(); mock_run.id = 10

        mock_http_response = MagicMock()
        mock_http_response.status_code = 500  # non-200 → error branch (line 84)

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.httpx.AsyncClient") as MockClient:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_run.return_value = mock_run

            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]

            mock_http_client = AsyncMock()
            MockClient.return_value.__aenter__.return_value = mock_http_client
            MockClient.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_http_client.post.return_value = mock_http_response

            asyncio.run(_run_eval_task(1, payload, "token"))

            mock_svc.create_run.assert_not_called()
            assert any(call.kwargs.get("status") == "failed" for call in mock_svc.update_task.call_args_list)

    def test_marks_failed_on_exception(self):
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
        )

        mock_question = MagicMock()
        mock_question.id = 1
        mock_question.category = "concept"
        mock_question.question = "Q?"
        mock_question.expected_keywords = ""
        mock_question.reference_answer = ""

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.httpx.AsyncClient") as MockClient:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc

            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]

            mock_http_client = AsyncMock()
            MockClient.return_value.__aenter__.return_value = mock_http_client
            MockClient.return_value.__aexit__ = AsyncMock(return_value=None)
            # Simulate httpx exception
            mock_http_client.post.side_effect = Exception("Connection refused")

            # create_run will also raise to trigger outer except (line 133)
            mock_svc.create_run.side_effect = RuntimeError("DB error")

            asyncio.run(_run_eval_task(1, payload, "token"))

            calls = mock_svc.update_task.call_args_list
            last = calls[-1]
            assert last.kwargs.get("status") == "failed"

    def test_runs_eval_and_creates_run(self):
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
        )

        mock_question = MagicMock()
        mock_question.id = 1
        mock_question.category = "concept"
        mock_question.question = "What is RAG?"
        mock_question.expected_keywords = "RAG,retrieval"
        mock_question.reference_answer = "RAG stands for..."

        mock_run = MagicMock()
        mock_run.id = 42

        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = {
            "data": {
                "answer": "RAG retrieval answer",
                "search_results": {"results": [{"id": 1}], "total": 1},
            }
        }

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.httpx.AsyncClient") as MockClient:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_empty_run.return_value = mock_run

            mock_eval_set = MagicMock()
            mock_eval_set.name = "sample"
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]
            mock_eval_set_svc.get_set.return_value = mock_eval_set

            mock_http_client = AsyncMock()
            MockClient.return_value.__aenter__.return_value = mock_http_client
            MockClient.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_http_client.post.return_value = mock_http_response

            asyncio.run(_run_eval_task(1, payload, "test-token"))

            mock_svc.create_empty_run.assert_called_once()
            create_run_payload = mock_svc.create_empty_run.call_args.args[0]
            assert create_run_payload.embedding_provider == "openai"
            assert create_run_payload.embedding_model == "text-embedding-3-large"
            request_json = mock_http_client.post.call_args.kwargs["json"]
            assert request_json["provider"] == "milvus"
            assert request_json["vector_db_name"] == "Milvus"
            assert request_json["embedding_provider"] == "openai"
            assert request_json["embedding_model"] == "text-embedding-3-large"
            # Results are flushed via append_run_results, check it was called
            mock_svc.append_run_results.assert_called()
            flushed_results = mock_svc.append_run_results.call_args.args[1]
            assert flushed_results[0].context_count == 1
            assert flushed_results[0].context_hit_rate == 1.0
            # Final update: status=done, run_id=42
            calls = mock_svc.update_task.call_args_list
            last_call = calls[-1]
            assert last_call.kwargs.get("status") == "done"
            assert last_call.kwargs.get("run_id") == 42

    def test_uses_results_field_for_context_metrics(self):
        from src.controller.workflow.evaluation_api import _run_eval_task
        from src.schemas.workflow.evaluation import EvaluationTaskCreate

        payload = EvaluationTaskCreate(
            eval_set_id=1, provider="milvus", vector_db_name="Milvus", collection_name="coll",
            embedding_provider="openai", embedding_model="text-embedding-3-large",
            llm_provider="openai", llm_model="gpt-4",
        )

        mock_question = MagicMock()
        mock_question.id = 1
        mock_question.category = "concept"
        mock_question.question = "What is RAG?"
        mock_question.expected_keywords = "RAG"
        mock_question.reference_answer = "RAG stands for..."

        mock_run = MagicMock()
        mock_run.id = 42

        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = {
            "data": {
                "answer": "RAG retrieval answer",
                "search_results": {"results": [], "total": 0, "metric_type": "COSINE"},
            }
        }

        mock_cm, _ = _make_mock_session()

        with patch("src.controller.workflow.evaluation_api.AsyncSessionLocal", return_value=mock_cm), \
             patch("src.controller.workflow.evaluation_api.EvaluationService") as MockSvc, \
             patch("src.controller.workflow.evaluation_api.EvalSetService") as MockEvalSet, \
             patch("src.controller.workflow.evaluation_api.httpx.AsyncClient") as MockClient:

            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_empty_run.return_value = mock_run

            mock_eval_set = MagicMock()
            mock_eval_set.name = "sample"
            mock_eval_set_svc = AsyncMock()
            MockEvalSet.return_value = mock_eval_set_svc
            mock_eval_set_svc.list_all_questions.return_value = [mock_question]
            mock_eval_set_svc.get_set.return_value = mock_eval_set

            mock_http_client = AsyncMock()
            MockClient.return_value.__aenter__.return_value = mock_http_client
            MockClient.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_http_client.post.return_value = mock_http_response

            asyncio.run(_run_eval_task(1, payload, "test-token"))

            # Results are flushed via append_run_results
            mock_svc.append_run_results.assert_called()
            flushed_results = mock_svc.append_run_results.call_args.args[1]
            assert flushed_results[0].context_count == 0
            assert flushed_results[0].context_hit_rate == 0.0
