from types import SimpleNamespace

from rag_workbench.rag.services.eval.eval_run_service import (
    _build_run_item,
    _qa_error_message,
    _score_update_values,
)


def _row(**kwargs):
    item = SimpleNamespace(
        id=kwargs.get("item_id", 11),
        question=kwargs.get("question", "韩立是谁？"),
        ground_truth=kwargs.get("ground_truth", "凡人修仙传主角"),
        category=kwargs.get("category", "人物"),
        difficulty=kwargs.get("difficulty", "简单"),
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

    def test_no_context_uses_skip_message(self):
        assert "未检索到任何上下文" in _qa_error_message(_row(error=None, contexts=[]))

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

    def test_optional_scores_filled_when_provided(self):
        item = _build_run_item(1, _row(), {"faithfulness": 0.8, "answer_relevancy": 0.7})
        assert item.faithfulness == 0.8
        assert item.answer_relevancy == 0.7
        assert item.context_precision is None


class TestScoreUpdateValues:
    def test_only_metric_keys(self):
        values = _score_update_values({"faithfulness": 0.9, "ignored": 1})
        assert set(values) == {
            "faithfulness",
            "answer_relevancy",
            "context_precision",
            "context_recall",
            "answer_correctness",
        }
        assert values["faithfulness"] == 0.9
        assert values["answer_relevancy"] is None
