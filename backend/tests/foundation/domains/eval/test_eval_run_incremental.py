import asyncio
import math
from types import SimpleNamespace

import pytest
from foundation.domains.eval.services.eval_run_service import (
    _bounded_async_map,
    _build_run_item,
    _compute_qa_error_rate,
    _EvalProgressTracker,
    _is_retryable_qa_exception,
    _is_timeout_message,
    _merge_qa_retry_trace,
    _missing_ragas_metrics,
    _qa_error_message,
    _QaAttemptsExhausted,
    _ragas_metric_timeout,
    _retry_missing_ragas_metrics,
    _run_qa_with_retries,
    _score_update_values,
    build_eval_qa_request,
    compute_ragas_score,
)
from foundation.infra.settings import jobs as _job_settings


def _row(**kwargs):
    item = SimpleNamespace(
        id=kwargs.get("item_id", 11),
        question=kwargs.get("question", "韩立是谁？"),
        ground_truth=kwargs.get("ground_truth", "凡人修仙传主角"),
    )
    return {
        "item": item,
        "answer": kwargs.get("answer", "韩立"),
        "contexts": kwargs.get("contexts", ["ctx"]),
        "tokens_used": kwargs.get("tokens_used", 12),
        "error": kwargs.get("error"),
    }


class TestQaErrorMessage:
    def test_prefers_explicit_error(self):
        assert _qa_error_message(_row(error="维度非法", contexts=[])) == "维度非法"

    def test_no_context_is_not_a_qa_error(self):
        assert _qa_error_message(_row(error=None, contexts=[])) is None

    def test_success_has_no_error(self):
        assert _qa_error_message(_row(error=None, contexts=["一段检索"])) is None


class TestTimeoutClassification:
    def test_recognizes_chinese_and_english_timeout(self):
        assert _is_timeout_message("QA 超时（总预算 500s）") is True
        assert _is_timeout_message("request timed out") is True
        assert _is_timeout_message("配置不存在") is False


class TestEvalProgressTracker:
    @pytest.mark.asyncio
    async def test_snapshot_preserves_running_stage_after_timeout(self):
        tracker = _EvalProgressTracker()
        tracker.begin_attempt(1)
        await tracker.callback("vector_retrieve", "start", "正在执行向量检索")

        snapshot = tracker.snapshot()

        assert tracker.last_stage() == "vector_retrieve"
        assert snapshot[0]["status"] == "running"
        assert snapshot[0]["data"]["attempt"] == 1
        assert snapshot[0]["elapsed_ms"] >= 0

    @pytest.mark.asyncio
    async def test_retry_keeps_attempts_distinct(self):
        tracker = _EvalProgressTracker()
        tracker.begin_attempt(1)
        await tracker.callback("resolve_config", "start", None)
        await tracker.callback("resolve_config", "end", "完成")
        tracker.record_retry("timeout")
        tracker.begin_attempt(2)
        await tracker.callback("resolve_config", "start", None)

        snapshot = tracker.snapshot()
        assert [row["data"]["attempt"] for row in snapshot] == [1, 1, 2]


class TestQaRetryClassification:
    def test_transient_failures_retry(self):
        assert _is_retryable_qa_exception(asyncio.TimeoutError()) is True
        assert _is_retryable_qa_exception(ConnectionError("reset")) is True
        assert _is_retryable_qa_exception(RuntimeError("upstream 503")) is True

    def test_configuration_error_does_not_retry(self):
        assert _is_retryable_qa_exception(ValueError("维度非法")) is False

    @pytest.mark.asyncio
    async def test_timeout_is_retried_once_and_second_attempt_can_succeed(self):
        calls = 0

        async def ask(progress):
            nonlocal calls
            calls += 1
            await progress("vector_retrieve", "start", None)
            if calls == 1:
                await asyncio.sleep(0.03)
            await progress("vector_retrieve", "end", "完成")
            return "ok"

        result, tracker, _elapsed, attempts = await _run_qa_with_retries(
            ask,
            total_timeout=0.1,
            attempt_timeout=0.01,
            max_attempts=2,
            retry_delay=0,
        )

        assert result == "ok"
        assert attempts == 2
        assert any(row["node"] == "qa_retry" for row in tracker.snapshot())

    @pytest.mark.asyncio
    async def test_non_transient_error_is_not_retried(self):
        calls = 0

        async def ask(_progress):
            nonlocal calls
            calls += 1
            raise ValueError("维度非法")

        with pytest.raises(_QaAttemptsExhausted) as caught:
            await _run_qa_with_retries(
                ask,
                total_timeout=1,
                attempt_timeout=0.5,
                max_attempts=2,
                retry_delay=0,
            )
        assert calls == 1
        assert caught.value.attempts == 1


class TestBoundedAsyncMap:
    @pytest.mark.asyncio
    async def test_preserves_order_and_caps_active_tasks(self):
        active = 0
        peak = 0

        async def work(value):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return value * 2

        result = await _bounded_async_map(work, list(range(12)), concurrency=3)

        assert result == [value * 2 for value in range(12)]
        assert peak == 3


class TestEvalSafetyCaps:
    def test_eval_concurrency_is_adjustable_but_has_safe_upper_bounds(self, monkeypatch):
        """允许压测调档，但不能重回旧版按 provider=20 放大的模式。

        settings.jobs 现读 env（不设上限）；上限钳制在消费方 eval_run_service。
        """
        monkeypatch.setenv("EVAL_QA_CONCURRENCY", "20")
        monkeypatch.setenv("EVAL_SCORE_CONCURRENCY", "20")

        assert min(8, _job_settings.eval_qa_concurrency()) == 8
        assert min(4, _job_settings.eval_score_concurrency()) == 4


class TestQaErrorRate:
    def test_counts_explicit_qa_errors(self):
        count, rate = _compute_qa_error_rate([
            {"error": None}, {"error": "timeout"}, {"error": "failed"},
        ])
        assert count == 2
        assert rate == pytest.approx(2 / 3)

    def test_empty_run_is_not_reported_healthy(self):
        assert _compute_qa_error_rate([]) == (0, 1.0)


class TestRagasScoreCompleteness:
    def test_reports_only_missing_metrics(self):
        scores = {
            "faithfulness": None,
            "answer_relevancy": 0.8,
            "context_precision": None,
            "context_recall": 1.0,
        }

        assert _missing_ragas_metrics(scores, scores) == [
            "faithfulness", "context_precision",
        ]

    def test_zero_is_a_valid_score_not_missing(self):
        scores = {"faithfulness": 0.0}
        assert _missing_ragas_metrics(scores, scores) == []

    def test_metric_timeout_is_not_divided_by_metric_count(self, monkeypatch):
        """Faithfulness 的两段串行调用应共享完整指标预算，而不是 360/4。"""
        monkeypatch.delenv("RAGAS_TIMEOUT", raising=False)
        assert _ragas_metric_timeout(360) == 300

    def test_metric_timeout_keeps_room_for_sandbox_cleanup(self, monkeypatch):
        monkeypatch.setenv("RAGAS_TIMEOUT", "900")
        assert _ragas_metric_timeout(360) == 350

    @pytest.mark.asyncio
    async def test_missing_metric_is_retried_without_rerunning_successes(self):
        calls = []

        async def retry_one(metric_key):
            calls.append(metric_key)
            return {metric_key: 0.93}

        scores, errors = await _retry_missing_ragas_metrics(
            {"faithfulness": None, "context_recall": 0.8},
            ["faithfulness", "context_recall"],
            retry_one,
        )

        assert calls == ["faithfulness"]
        assert scores == {"faithfulness": 0.93, "context_recall": 0.8}
        assert errors == {}

    @pytest.mark.asyncio
    async def test_metric_retry_preserves_exact_failure_for_diagnostics(self):
        async def retry_one(_metric_key):
            raise RuntimeError("LLMDidNotFinishException")

        scores, errors = await _retry_missing_ragas_metrics(
            {"faithfulness": None}, ["faithfulness"], retry_one,
        )

        assert scores["faithfulness"] is None
        assert errors == {
            "faithfulness": "RuntimeError: LLMDidNotFinishException",
        }

    @pytest.mark.asyncio
    async def test_successful_retry_trace_keeps_failed_attempt_history(self):
        tracker = _EvalProgressTracker()
        tracker.begin_attempt(1)
        await tracker.callback("vector_retrieve", "start", None)
        tracker.record_retry("timeout")
        tracker.begin_attempt(2)

        merged = _merge_qa_retry_trace(
            tracker,
            [{"node": "answer_generate", "data": {}, "order": 1}],
            final_attempt=2,
        )

        assert [row["node"] for row in merged] == [
            "vector_retrieve", "qa_retry", "answer_generate",
        ]
        assert [row["data"]["attempt"] for row in merged] == [1, 1, 2]
        assert [row["order"] for row in merged] == [1, 2, 3]


class TestBuildRunItem:
    def test_persists_answer_before_scores(self):
        item = _build_run_item(7, _row())
        assert item.eval_run_id == 7
        assert item.eval_set_item_id == 11
        assert item.generated_answer == "韩立"
        assert item.retrieved_contexts == ["ctx"]
        assert item.faithfulness is None
        assert item.error_message is None
        assert item.status == "pending_score"

    def test_empty_answer_and_contexts_become_none(self):
        item = _build_run_item(1, _row(answer="", contexts=[], error="QA 超时"))
        assert item.generated_answer is None
        assert item.retrieved_contexts is None
        assert item.error_message == "QA 超时"
        assert item.status == "timeout"

    def test_non_timeout_qa_failure_is_error(self):
        item = _build_run_item(1, _row(answer="", contexts=[], error="嵌入维度非法"))
        assert item.status == "error"

    def test_persists_successful_answer_without_contexts(self):
        item = _build_run_item(1, _row(answer="知识库未提及该内容", contexts=[]))
        assert item.generated_answer == "知识库未提及该内容"
        assert item.retrieved_contexts is None
        assert item.error_message is None

    def test_optional_scores_filled_when_provided(self):
        item = _build_run_item(
            1,
            _row(),
            {"faithfulness": 0.8, "answer_relevancy": 0.7, "ragas_score": 0.75},
        )
        assert item.faithfulness == 0.8
        assert item.answer_relevancy == 0.7
        assert item.ragas_score == 0.75
        assert item.context_precision is None
        assert item.status == "scored"


class TestEvalQaRequest:
    def test_keeps_standard_qa_pipeline_enabled(self):
        request = build_eval_qa_request(
            "韩立是谁？",
            {
                "provider": "milvus",
                "vector_db_name": "kb",
                "collection_name": "novel",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-small",
            },
        )
        assert request.force_rag is True
        assert request.eval_mode is False

    def test_retrieval_mode_archived_in_collection_config_passes_through(self):
        """发起页按次选模式（H10 归档）：collection_config 里的 retrieval_mode
        必须透传为请求级覆盖，QA 侧优先于问答编排默认。"""
        request = build_eval_qa_request(
            "韩立是谁？",
            {
                "provider": "milvus",
                "vector_db_name": "kb",
                "collection_name": "novel",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-small",
                "retrieval_mode": "global",
            },
        )
        assert request.retrieval_mode == "global"

    def test_missing_retrieval_mode_falls_back_to_orchestration(self):
        request = build_eval_qa_request(
            "韩立是谁？",
            {
                "provider": "milvus",
                "vector_db_name": "kb",
                "collection_name": "novel",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-small",
            },
        )
        assert request.retrieval_mode is None

    def test_retrieval_snapshot_passed_as_request_overrides(self):
        """评测与编排解耦：run 冻结的检索快照整体透传为请求级覆盖。"""
        request = build_eval_qa_request(
            "韩立是谁？",
            {
                "provider": "milvus",
                "vector_db_name": "kb",
                "collection_name": "novel",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-small",
                "retrieval_mode": "local",
            },
            {"top_k": 3, "graph_max_hops": 1, "retrieval_mode": "local"},
        )
        assert request.retrieval_overrides == {"top_k": 3, "graph_max_hops": 1, "retrieval_mode": "local"}
        assert request.retrieval_mode == "local"

    def test_missing_snapshot_keeps_live_orchestration(self):
        """旧 run（无快照）：retrieval_overrides 为 None，检索参数跟随实时编排。"""
        request = build_eval_qa_request(
            "韩立是谁？",
            {
                "provider": "milvus",
                "vector_db_name": "kb",
                "collection_name": "novel",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-small",
            },
            None,
        )
        assert request.retrieval_overrides is None


class TestRetrievalSnapshotValidation:
    def _payload(self, **extra):
        base = {
            "eval_set_id": 1,
            "collection_config": {
                "provider": "milvus",
                "vector_db_name": "kb",
                "collection_name": "novel",
                "embedding_provider": "openai",
                "embedding_model": "text-embedding-3-small",
            },
        }
        base.update(extra)
        return base

    def test_snapshot_normalized_to_full_retrieval_config(self):
        from foundation.domains.eval.schemas.eval_run_schema import EvalRunCreateReq

        req = EvalRunCreateReq.model_validate(
            self._payload(retrieval_snapshot={"top_k": 3})
        )
        assert req.retrieval_snapshot["top_k"] == 3
        # 归一化为 RetrievalConfig 全量字段（缺省补齐），未知字段被剔除路径不存在——
        # 而是直接拒绝（见下）
        assert "retrieve_n" in req.retrieval_snapshot
        assert "retrieval_mode" in req.retrieval_snapshot

    def test_snapshot_with_unknown_field_rejected(self):
        import pytest as _pytest
        from foundation.domains.eval.schemas.eval_run_schema import EvalRunCreateReq

        with _pytest.raises(Exception):
            EvalRunCreateReq.model_validate(
                self._payload(retrieval_snapshot={"bogus_field": 1})
            )


class TestOfflineMetricSelection:
    def test_answer_only_evaluation_excludes_context_metrics(self, monkeypatch):
        eval_metrics = pytest.importorskip("foundation.domains.eval.services.ragas.metrics")
        monkeypatch.setattr(eval_metrics, "AnswerRelevancy", lambda **_: "answer")
        monkeypatch.setattr(eval_metrics, "Faithfulness", lambda **_: "faithfulness")
        monkeypatch.setattr(eval_metrics, "ConfiguredContextPrecision", lambda **_: "precision")
        monkeypatch.setattr(eval_metrics, "PartialUsefulContextPrecision", lambda **_: "precision")
        monkeypatch.setattr(eval_metrics, "ContextRecall", lambda **_: "recall")

        metrics = eval_metrics.build_offline_metrics(
            ragas_llm=object(),
            ragas_embeddings=object(),
            include_context_metrics=False,
        )

        assert metrics == {"answer_relevancy": "answer"}


class TestScoreUpdateValues:
    def test_only_metric_keys_and_ragas_score(self):
        values = _score_update_values({"faithfulness": 0.9, "ignored": 1, "ragas_score": 0.85})
        assert set(values) == {
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
            "ragas_score",
        }
        assert values["faithfulness"] == 0.9
        assert values["answer_relevancy"] is None
        assert values["ragas_score"] == 0.85


class TestComputeRagasScore:
    """口径：有效分项均值；无有效分项为 0；round 4 位。"""

    def test_mean_of_valid_metrics(self):
        assert compute_ragas_score({
            "faithfulness": 1.0,
            "answer_relevancy": 0.5,
            "context_precision": None,
            "context_recall": 0.75,
        }) == 0.75

    def test_excludes_nan(self):
        assert compute_ragas_score({
            "faithfulness": 0.8,
            "answer_relevancy": float("nan"),
            "context_precision": 0.4,
            "context_recall": None,
        }) == 0.6

    def test_empty_returns_zero(self):
        assert compute_ragas_score({}) == 0.0
        assert compute_ragas_score({
            "faithfulness": None,
            "answer_relevancy": float("nan"),
        }) == 0.0
        assert not math.isnan(compute_ragas_score({}))
