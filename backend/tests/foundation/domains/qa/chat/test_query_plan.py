import pytest

from foundation.domains.qa.services.chat.query_plan import (
    DecisionOutputError,
    parse_intent_decision,
    parse_query_plan,
)


def test_parse_query_plan_accepts_contract():
    plan = parse_query_plan(
        '{"retrieval_query":"current query","use_history":false}',
        history_enabled=True,
        max_query_chars=100,
    )
    assert plan.retrieval_query == "current query"
    assert plan.use_history is False


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '```json\n{"retrieval_query":"q","use_history":false}\n```',
        '{"retrieval_query":"q"}',
        '{"retrieval_query":"q","use_history":"yes"}',
        '{"retrieval_query":"q","use_history":false,"extra":1}',
    ],
)
def test_parse_query_plan_rejects_invalid_contract(raw):
    with pytest.raises(DecisionOutputError):
        parse_query_plan(raw, history_enabled=True, max_query_chars=100)


def test_parse_query_plan_rejects_history_when_disabled():
    with pytest.raises(DecisionOutputError, match="历史参考开关未开启"):
        parse_query_plan(
            '{"retrieval_query":"q","use_history":true}',
            history_enabled=False,
            max_query_chars=100,
        )


def test_parse_query_plan_rejects_oversized_query():
    with pytest.raises(DecisionOutputError, match="最大字符数"):
        parse_query_plan(
            '{"retrieval_query":"too long","use_history":false}',
            history_enabled=True,
            max_query_chars=3,
        )


def test_parse_intent_decision_accepts_enabled_intent():
    result = parse_intent_decision(
        '{"intent":"rag"}',
        allowed_intents={"rag", "quick_reply"},
    )
    assert result.intent == "rag"


def test_parse_intent_decision_rejects_disabled_intent():
    with pytest.raises(DecisionOutputError, match="未启用"):
        parse_intent_decision(
            '{"intent":"no_retrieval"}',
            allowed_intents={"rag", "quick_reply"},
        )
