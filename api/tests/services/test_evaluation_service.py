"""Unit tests for EvaluationService — create_run, list/get/delete, feedback stats, task management."""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import ProgrammingError

from src.services.workflow.evaluation_service import EvaluationService
from src.schemas.workflow.evaluation import EvaluationRunCreate, EvaluationResultCreate, EvaluationTaskCreate


@pytest.fixture
def svc(mock_session):
    return EvaluationService(mock_session)


def _scalar_result(value):
    r = MagicMock()
    r.scalar.return_value = value
    return r


def _rows_result(rows):
    r = MagicMock()
    r.scalars.return_value.all.return_value = rows
    return r


def _missing_table_error(table_name: str) -> ProgrammingError:
    return ProgrammingError(
        "SELECT 1",
        {},
        Exception(f'relation "{table_name}" does not exist'),
    )


def _run_payload(n_results=0):
    results = [
        EvaluationResultCreate(
            question_id=str(i),
            category="concept",
            question="Q?",
            answer_preview="A",
            context_count=1,
            keyword_recall=1.0,
            context_hit_rate=1.0,
        )
        for i in range(n_results)
    ]
    return EvaluationRunCreate(
        name="test-run",
        eval_set_name="sample",
        collection_name="coll",
        embedding_provider="hf",
        embedding_model="bge",
        llm_provider="openai",
        llm_model="gpt-4",
        total_questions=n_results or 1,
        success_count=n_results or 1,
        avg_latency_s=1.0,
        results=results,
    )


# ---------------------------------------------------------------------------
# create_run
# ---------------------------------------------------------------------------

class TestCreateRun:
    def test_adds_run_and_results(self, svc, mock_session):
        async def _flush(obj=None): ...
        async def _refresh(obj): obj.id = 1
        mock_session.flush.side_effect = _flush
        mock_session.refresh.side_effect = _refresh

        payload = _run_payload(n_results=2)
        asyncio.run(svc.create_run(payload))

        # add called once for run + once for each result = 3 total
        assert mock_session.add.call_count == 3
        mock_session.commit.assert_called_once()

    def test_adds_run_with_no_results(self, svc, mock_session):
        async def _flush(obj=None): ...
        async def _refresh(obj): obj.id = 1
        mock_session.flush.side_effect = _flush
        mock_session.refresh.side_effect = _refresh

        asyncio.run(svc.create_run(_run_payload(n_results=0)))
        assert mock_session.add.call_count == 1


# ---------------------------------------------------------------------------
# list_runs
# ---------------------------------------------------------------------------

class TestListRuns:
    def test_returns_items_and_total(self, svc, mock_session):
        mock_run = MagicMock()
        rc_result = MagicMock()
        rc_result.all.return_value = []
        mock_session.execute.side_effect = [_scalar_result(1), _rows_result([mock_run]), rc_result]

        items, total = asyncio.run(svc.list_runs())
        assert total == 1
        assert len(items) == 1

    def test_empty_returns_zero(self, svc, mock_session):
        mock_session.execute.side_effect = [_scalar_result(0), _rows_result([])]
        items, total = asyncio.run(svc.list_runs())
        assert total == 0
        assert items == []

    def test_collection_filter_applied(self, svc, mock_session):
        mock_run = MagicMock()
        rc_result = MagicMock()
        rc_result.all.return_value = []
        mock_session.execute.side_effect = [_scalar_result(1), _rows_result([mock_run]), rc_result]
        items, total = asyncio.run(svc.list_runs(collection_name="my_coll"))
        assert total == 1

    def test_returns_empty_when_table_missing(self, svc, mock_session):
        mock_session.execute.side_effect = _missing_table_error("evaluation_runs")

        items, total = asyncio.run(svc.list_runs())

        assert items == []
        assert total == 0


# ---------------------------------------------------------------------------
# get_run
# ---------------------------------------------------------------------------

class TestGetRun:
    def test_returns_run_when_found(self, svc, mock_session):
        mock_run = MagicMock(); mock_run.id = 1
        mock_result = MagicMock(); mock_result.scalar_one_or_none.return_value = mock_run
        mock_session.execute.return_value = mock_result
        result = asyncio.run(svc.get_run(1))
        assert result is mock_run

    def test_returns_none_when_not_found(self, svc, mock_session):
        mock_result = MagicMock(); mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        result = asyncio.run(svc.get_run(999))
        assert result is None


# ---------------------------------------------------------------------------
# list_results
# ---------------------------------------------------------------------------

class TestListResults:
    def test_returns_results_and_total(self, svc, mock_session):
        mock_r = MagicMock()
        mock_session.execute.side_effect = [_scalar_result(1), _rows_result([mock_r])]
        items, total = asyncio.run(svc.list_results(run_id=1))
        assert total == 1
        assert len(items) == 1

    def test_empty_results(self, svc, mock_session):
        mock_session.execute.side_effect = [_scalar_result(0), _rows_result([])]
        items, total = asyncio.run(svc.list_results(run_id=1))
        assert total == 0
        assert items == []

    def test_returns_empty_when_table_missing(self, svc, mock_session):
        mock_session.execute.side_effect = _missing_table_error("evaluation_results")

        items, total = asyncio.run(svc.list_results(run_id=1))

        assert items == []
        assert total == 0


# ---------------------------------------------------------------------------
# get_trend
# ---------------------------------------------------------------------------

class TestGetTrend:
    def test_returns_runs_in_order(self, svc, mock_session):
        mock_r1 = MagicMock(); mock_r2 = MagicMock()
        mock_session.execute.return_value = _rows_result([mock_r1, mock_r2])
        runs = asyncio.run(svc.get_trend())
        assert len(runs) == 2

    def test_collection_filter(self, svc, mock_session):
        mock_session.execute.return_value = _rows_result([MagicMock()])
        runs = asyncio.run(svc.get_trend(collection_name="coll"))
        assert len(runs) == 1

    def test_returns_empty_when_table_missing(self, svc, mock_session):
        mock_session.execute.side_effect = _missing_table_error("evaluation_runs")

        runs = asyncio.run(svc.get_trend())

        assert runs == []


# ---------------------------------------------------------------------------
# delete_run
# ---------------------------------------------------------------------------

class TestDeleteRun:
    def test_soft_deletes_and_returns_true(self, svc, mock_session):
        mock_run = MagicMock(); mock_run.id = 1; mock_run.deleted_flag = False
        mock_result = MagicMock(); mock_result.scalar_one_or_none.return_value = mock_run
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.delete_run(1))
        assert result is True

    def test_returns_false_when_not_found(self, svc, mock_session):
        mock_result = MagicMock(); mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        result = asyncio.run(svc.delete_run(999))
        assert result is False


# ---------------------------------------------------------------------------
# get_feedback_stats
# ---------------------------------------------------------------------------

class TestGetFeedbackStats:
    def test_returns_zeros_when_no_messages(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(0),
            _scalar_result(0),
            _scalar_result(0),
            _scalar_result(0),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 0
        assert stats.rated_messages == 0
        assert stats.thumb_up_count == 0
        assert stats.thumb_down_count == 0
        assert stats.satisfaction_rate is None

    def test_calculates_satisfaction_rate(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(100),
            _scalar_result(40),
            _scalar_result(30),
            _scalar_result(10),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 100
        assert stats.rated_messages == 40
        assert stats.thumb_up_count == 30
        assert stats.thumb_down_count == 10
        assert stats.satisfaction_rate == round(30 / 40, 4)

    def test_satisfaction_rate_is_none_when_no_rated(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(50),
            _scalar_result(0),
            _scalar_result(0),
            _scalar_result(0),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 50
        assert stats.satisfaction_rate is None

    def test_satisfaction_rate_at_100_percent(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(20),
            _scalar_result(20),
            _scalar_result(20),
            _scalar_result(0),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.satisfaction_rate == 1.0

    def test_executes_four_queries(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(10),
            _scalar_result(5),
            _scalar_result(3),
            _scalar_result(2),
        ]

        asyncio.run(svc.get_feedback_stats())

        assert mock_session.execute.call_count == 4

    def test_date_filters_applied(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(5),
            _scalar_result(3),
            _scalar_result(2),
            _scalar_result(1),
        ]

        start = datetime(2025, 1, 1)
        end = datetime(2025, 12, 31)
        stats = asyncio.run(svc.get_feedback_stats(start_date=start, end_date=end))

        assert mock_session.execute.call_count == 4
        assert stats.total_messages == 5
        assert stats.thumb_up_count == 2

    def test_handles_none_scalar_as_zero(self, svc, mock_session):
        mock_session.execute.side_effect = [
            _scalar_result(None),
            _scalar_result(None),
            _scalar_result(None),
            _scalar_result(None),
        ]

        stats = asyncio.run(svc.get_feedback_stats())

        assert stats.total_messages == 0
        assert stats.satisfaction_rate is None


# ---------------------------------------------------------------------------
# EvaluationTask management
# ---------------------------------------------------------------------------

def _task_payload():
    return EvaluationTaskCreate(
        eval_set_id=1,
        provider="milvus",
        vector_db_name="Milvus",
        collection_name="my_coll",
        embedding_provider="openai",
        embedding_model="text-embedding-3-large",
        llm_provider="openai",
        llm_model="gpt-4",
        rerank_enabled=False,
        sample_size=1000,
        sample_strategy="random",
        selected_categories=[],
    )


class TestCreateTask:
    def test_adds_and_commits(self, svc, mock_session):
        async def _refresh(obj):
            obj.id = 1
        mock_session.refresh.side_effect = _refresh

        asyncio.run(svc.create_task(_task_payload()))

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

    def test_task_fields_set(self, svc, mock_session):
        async def _refresh(obj):
            obj.id = 2
        mock_session.refresh.side_effect = _refresh

        asyncio.run(svc.create_task(_task_payload()))

        added = mock_session.add.call_args[0][0]
        assert added.eval_set_id == 1
        assert added.collection_name == "my_coll"
        assert added.llm_provider == "openai"
        assert added.sample_size == 1000
        assert added.sample_strategy == "random"


class TestHasRunningTask:
    def test_returns_true_when_running(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = MagicMock()
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.has_running_task(1, "my_coll"))
        assert result is True

    def test_returns_false_when_none(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.has_running_task(1, "other_coll"))
        assert result is False


class TestGetTask:
    def test_returns_task_when_found(self, svc, mock_session):
        mock_task = MagicMock()
        mock_task.id = 5
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_task
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.get_task(5))
        assert result is mock_task

    def test_returns_none_when_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        result = asyncio.run(svc.get_task(999))
        assert result is None


class TestListTasks:
    def test_returns_items_and_total(self, svc, mock_session):
        mock_task = MagicMock()

        count_result = MagicMock()
        count_result.scalar.return_value = 1

        rows_result = MagicMock()
        rows_result.scalars.return_value.all.return_value = [mock_task]

        mock_session.execute.side_effect = [count_result, rows_result]

        items, total = asyncio.run(svc.list_tasks())
        assert total == 1
        assert len(items) == 1

    def test_empty_list(self, svc, mock_session):
        count_result = MagicMock()
        count_result.scalar.return_value = 0

        rows_result = MagicMock()
        rows_result.scalars.return_value.all.return_value = []

        mock_session.execute.side_effect = [count_result, rows_result]

        items, total = asyncio.run(svc.list_tasks())
        assert total == 0
        assert items == []

    def test_returns_empty_when_table_missing(self, svc, mock_session):
        mock_session.execute.side_effect = _missing_table_error("evaluation_tasks")

        items, total = asyncio.run(svc.list_tasks())

        assert items == []
        assert total == 0


class TestUpdateTask:
    def _mock_get(self, mock_session, task):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = task
        mock_session.execute.return_value = mock_result

    def test_updates_status_and_progress(self, svc, mock_session):
        mock_task = MagicMock()
        mock_task.id = 1
        mock_task.status = "pending"
        mock_task.progress = 0
        self._mock_get(mock_session, mock_task)

        asyncio.run(svc.update_task(1, status="running", progress=50, progress_detail="5/10 完成"))

        assert mock_task.status == "running"
        assert mock_task.progress == 50
        assert mock_task.progress_detail == "5/10 完成"
        mock_session.commit.assert_called_once()

    def test_updates_run_id_on_done(self, svc, mock_session):
        mock_task = MagicMock()
        mock_task.id = 1
        self._mock_get(mock_session, mock_task)

        asyncio.run(svc.update_task(1, status="done", run_id=42, progress=100))

        assert mock_task.status == "done"
        assert mock_task.run_id == 42

    def test_updates_error_on_failed(self, svc, mock_session):
        mock_task = MagicMock()
        mock_task.id = 1
        self._mock_get(mock_session, mock_task)

        asyncio.run(svc.update_task(1, status="failed", error_message="Connection refused"))

        assert mock_task.status == "failed"
        assert mock_task.error_message == "Connection refused"

    def test_noop_when_task_not_found(self, svc, mock_session):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        asyncio.run(svc.update_task(999, status="running"))
        mock_session.commit.assert_not_called()

    def test_updates_only_progress_without_status(self, svc, mock_session):
        mock_task = MagicMock()
        mock_task.id = 1
        mock_task.status = "running"
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_task
        mock_session.execute.return_value = mock_result

        asyncio.run(svc.update_task(1, progress=75, progress_detail="15/20 完成"))

        # status not changed (was not passed)
        assert mock_task.progress == 75
        assert mock_task.progress_detail == "15/20 完成"
        mock_session.commit.assert_called_once()


class TestUpdateResultsRagasMetrics:
    """Tests for update_results_ragas_metrics — focus on context_recall overwrite behavior."""

    def _make_row(self, question_id, context_recall=0.75):
        row = MagicMock()
        row.question_id = question_id
        row.faithfulness = None
        row.answer_relevance = None
        row.context_precision = None
        row.context_recall = context_recall  # ROUGE-L value from Phase 1
        return row

    def test_context_recall_always_overwritten_even_when_none(self, svc, mock_session):
        """When RAGAS returns None for context_recall, the ROUGE fallback must be cleared."""
        row = self._make_row("q1", context_recall=0.75)
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [row]
        mock_session.execute = AsyncMock(return_value=mock_result)

        metrics = {"q1": {"faithfulness": None, "answer_relevance": None,
                          "context_precision": None, "context_recall": None}}
        asyncio.run(svc.update_results_ragas_metrics(1, metrics))

        assert row.context_recall is None, "ROUGE fallback must be replaced by RAGAS None"
        mock_session.commit.assert_called_once()

    def test_context_recall_overwritten_with_ragas_value(self, svc, mock_session):
        """When RAGAS returns a valid context_recall, it replaces the ROUGE fallback."""
        row = self._make_row("q1", context_recall=0.40)
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [row]
        mock_session.execute = AsyncMock(return_value=mock_result)

        metrics = {"q1": {"faithfulness": 0.9, "answer_relevance": 0.8,
                          "context_precision": 0.7, "context_recall": 0.85}}
        asyncio.run(svc.update_results_ragas_metrics(1, metrics))

        assert row.context_recall == 0.85
        assert row.faithfulness == 0.9

    def test_other_metrics_not_overwritten_when_none(self, svc, mock_session):
        """faithfulness/answer_relevance/context_precision are only written when non-None
        (they have no Phase-1 fallback value, so skipping None is correct)."""
        row = self._make_row("q1", context_recall=0.50)
        row.faithfulness = None
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [row]
        mock_session.execute = AsyncMock(return_value=mock_result)

        metrics = {"q1": {"faithfulness": None, "answer_relevance": None,
                          "context_precision": None, "context_recall": 0.60}}
        asyncio.run(svc.update_results_ragas_metrics(1, metrics))

        # faithfulness etc stay None (no overwrite when value is None)
        assert row.faithfulness is None
        # context_recall was overwritten
        assert row.context_recall == 0.60


# ---------------------------------------------------------------------------
# recalculate_run_averages — RAGAS 部分失败时 None 正确排除
# ---------------------------------------------------------------------------

class TestRecalculateRunAverages:
    """验证 recalculate_run_averages 在 RAGAS 部分失败（返回 None）时
    avg_* 字段正确排除 None，不将失败项计入平均值。"""

    def _make_run(self, run_id=1):
        run = MagicMock()
        run.id = run_id
        run.collection_name = "test_coll"
        run.avg_faithfulness = None
        run.avg_answer_relevance = None
        run.avg_context_precision = None
        run.avg_context_recall = None
        return run

    def _make_result(self, faithfulness, answer_relevance=None, context_precision=None, context_recall=None):
        r = MagicMock()
        r.faithfulness = faithfulness
        r.answer_relevance = answer_relevance
        r.context_precision = context_precision
        r.context_recall = context_recall
        return r

    def test_partial_none_excluded_faithfulness(self, svc, mock_session):
        """95 成功 + 5 失败（faithfulness=None）：avg 只计算 95 个有效值。"""
        run = self._make_run()
        # 3 success: 0.9, 0.8, 0.7；2 failures: None
        rows = [
            self._make_result(0.9),
            self._make_result(0.8),
            self._make_result(0.7),
            self._make_result(None),
            self._make_result(None),
        ]
        # Two execute calls: one for get_run, one for listing results
        mock_run_result = MagicMock()
        mock_run_result.scalar_one_or_none.return_value = run
        mock_rows_result = MagicMock()
        mock_rows_result.scalars.return_value.all.return_value = rows
        mock_session.execute = AsyncMock(side_effect=[mock_run_result, mock_rows_result])

        asyncio.run(svc.recalculate_run_averages(1))

        expected = round((0.9 + 0.8 + 0.7) / 3, 4)
        assert run.avg_faithfulness == expected, (
            f"avg_faithfulness 应排除 None，期望 {expected}，实际 {run.avg_faithfulness}"
        )

    def test_all_none_gives_none_avg(self, svc, mock_session):
        """全部 faithfulness=None（RAGAS 完全失败）：avg_faithfulness 应为 None，不为 0。"""
        run = self._make_run()
        rows = [self._make_result(None), self._make_result(None)]
        mock_run_result = MagicMock()
        mock_run_result.scalar_one_or_none.return_value = run
        mock_rows_result = MagicMock()
        mock_rows_result.scalars.return_value.all.return_value = rows
        mock_session.execute = AsyncMock(side_effect=[mock_run_result, mock_rows_result])

        asyncio.run(svc.recalculate_run_averages(1))

        assert run.avg_faithfulness is None, "全部 None 时 avg 应为 None，而不是 0"

    def test_mixed_metrics_independent_averaging(self, svc, mock_session):
        """faithfulness 部分有值，context_recall 全部有值：两个指标独立计算。"""
        run = self._make_run()
        rows = [
            self._make_result(faithfulness=0.8, context_recall=0.9),
            self._make_result(faithfulness=None, context_recall=0.7),
        ]
        mock_run_result = MagicMock()
        mock_run_result.scalar_one_or_none.return_value = run
        mock_rows_result = MagicMock()
        mock_rows_result.scalars.return_value.all.return_value = rows
        mock_session.execute = AsyncMock(side_effect=[mock_run_result, mock_rows_result])

        asyncio.run(svc.recalculate_run_averages(1))

        assert run.avg_faithfulness == 0.8, "faithfulness：1个有效值，avg=0.8"
        assert run.avg_context_recall == round((0.9 + 0.7) / 2, 4), "context_recall：2个有效值"
