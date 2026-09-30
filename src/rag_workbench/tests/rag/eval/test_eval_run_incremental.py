import math
from types import SimpleNamespace

import pytest
from rag_workbench.rag.services.eval.eval_run_service import (
    _build_run_item,
    _qa_error_message,
    _score_update_values,
    build_eval_qa_request,
    compute_ragas_score,
)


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


class TestBuildRunItem:
    def test_persists_answer_before_scores(self):
        item = _build_run_item(7, _row())
        assert item.eval_run_id == 7
        assert item.eval_set_item_id == 11
        assert item.generated_answer == "韩立"
        assert item.retrieved_contexts == ["ctx"]
        assert item.faithfulness is None
        assert item.error_message is None

    def test_empty_answer_and_contexts_become_none(self):
        item = _build_run_item(1, _row(answer="", contexts=[], error="QA 超时"))
        assert item.generated_answer is None
        assert item.retrieved_contexts is None
        assert item.error_message == "QA 超时"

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
        from rag_workbench.schemas.eval.eval_run_schema import EvalRunCreateReq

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

        from rag_workbench.schemas.eval.eval_run_schema import EvalRunCreateReq

        with _pytest.raises(Exception):
            EvalRunCreateReq.model_validate(
                self._payload(retrieval_snapshot={"bogus_field": 1})
            )


class TestOfflineMetricSelection:
    def test_answer_only_evaluation_excludes_context_metrics(self, monkeypatch):
        eval_metrics = pytest.importorskip("rag_workbench.engine.eval.metrics")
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
    """对齐 LightRAG：有效分项均值；无有效分项为 0；round 4 位。"""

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
