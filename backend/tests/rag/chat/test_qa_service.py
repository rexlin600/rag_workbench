"""DocumentQAService 配置驱动行为的单元测试。"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from foundation.domains.qa.services.chat.qa_service import (
    DocumentQAService,
    _get_answer_generation_time,
    _get_pure_search_time,
    _safe_duration,
    render_answer_history,
)
from foundation.domains.qa.services.chat.query_plan import DecisionOutputError
from foundation.domains.qa.services.retrieval.search_types import (
    VectorSearchResponseData,
    VectorSearchResultItem,
)
from foundation.domains.ai_config.schemas.runtime_config import (
    LLMRuntimeConfig,
    PromptTemplateRuntime,
)


@pytest.fixture
def qa_service():
    return DocumentQAService(AsyncMock())


def _llm(*, max_input_tokens=8192, context_window=8192) -> LLMRuntimeConfig:
    return LLMRuntimeConfig(
        id=1,
        provider="openai",
        model_name="test-model",
        model_display_name="test-model",
        base_url=None,
        api_key_env=None,
        max_input_tokens=max_input_tokens,
        max_output_tokens=1024,
        context_window=context_window,
        supports_reasoning=False,
        supports_streaming=True,
        supports_vision=False,
        supports_function=False,
        default_parameters={},
        provider_extra={},
        extra_headers=None,
        is_enabled=True,
        deleted_flag=False,
    )


def _template(template_type: int, body: str, *, system="contract") -> PromptTemplateRuntime:
    return PromptTemplateRuntime(
        id=template_type,
        template_code=f"type-{template_type}",
        template_name=f"type-{template_type}",
        template_type=template_type,
        language=1,
        version="1.0",
        system_prompt=system,
        user_prompt_template=body,
        variables={},
        example_input=None,
        example_output=None,
        description=None,
        is_enabled=True,
        deleted_flag=False,
    )


def _response(content: str):
    return MagicMock(content=content, input_tokens=3, output_tokens=2)


class TestConfiguredIntentDecision:
    async def test_renders_template_and_accepts_strict_json(self, qa_service):
        call = AsyncMock(return_value=_response('{"intent":"rag"}'))
        with patch.object(qa_service, "_call_llm", call):
            result = await qa_service._classify_intent(
                "current question",
                _llm(),
                {},
                _template(
                    12,
                    "question={{question}};kb={{knowledge_base}};allowed={{allowed_intents}}",
                ),
                kb_snapshot={"collection_name": "docs"},
            )
        assert result == "rag"
        assert '"collection_name": "docs"' in call.await_args.args[1]
        assert '["rag"]' in call.await_args.args[1]

    async def test_adaptive_route_is_explicitly_allowed(self, qa_service):
        adaptive = MagicMock(enabled=True)
        with patch.object(
            qa_service,
            "_call_llm",
            AsyncMock(return_value=_response('{"intent":"quick_reply"}')),
        ):
            result = await qa_service._classify_intent(
                "hello",
                _llm(),
                {},
                _template(
                    12,
                    "{{question}} {{knowledge_base}} {{allowed_intents}}",
                ),
                adaptive_routing=adaptive,
            )
        assert result == "quick_reply"

    async def test_invalid_or_disabled_intent_fails_fast(self, qa_service):
        with patch.object(
            qa_service,
            "_call_llm",
            AsyncMock(return_value=_response('{"intent":"quick_reply"}')),
        ):
            with pytest.raises(DecisionOutputError, match="未启用"):
                await qa_service._classify_intent(
                    "hello",
                    _llm(),
                    {},
                    _template(
                        12,
                        "{{question}} {{knowledge_base}} {{allowed_intents}}",
                    ),
                )


class TestConfiguredQueryPlan:
    async def test_planner_returns_query_and_history_decision(self, qa_service):
        call = AsyncMock(
            return_value=_response(
                '{"retrieval_query":"standalone query","use_history":true}'
            )
        )
        with patch.object(qa_service, "_call_llm", call):
            plan = await qa_service._rewrite_query(
                "follow up",
                "configured history",
                _llm(),
                {},
                _template(2, "history={{history}};question={{question}}"),
                history_enabled=True,
                max_query_chars=100,
            )
        assert plan.retrieval_query == "standalone query"
        assert plan.use_history is True
        assert "configured history" in call.await_args.args[1]

    async def test_history_decision_cannot_bypass_switch(self, qa_service):
        with patch.object(
            qa_service,
            "_call_llm",
            AsyncMock(
                return_value=_response(
                    '{"retrieval_query":"query","use_history":true}'
                )
            ),
        ):
            with pytest.raises(DecisionOutputError, match="历史参考开关未开启"):
                await qa_service._rewrite_query(
                    "question",
                    "history must not leak",
                    _llm(),
                    {},
                    _template(2, "{{history}} {{question}}"),
                    history_enabled=False,
                    max_query_chars=100,
                )


class TestAnswerPromptAndBudget:
    def test_uses_answer_model_max_input_tokens(self, qa_service):
        results = VectorSearchResponseData(
            results=[
                VectorSearchResultItem(
                    id="1",
                    content="retrieved context",
                    score=0.9,
                    raw_score=0.9,
                    rank=1,
                )
            ],
            total=1,
        )
        template = _template(
            1,
            "{{context}}|{{question}}|{{history}}|{{profile}}|{{long_term_memory}}",
        )
        with patch(
            "foundation.domains.qa.services.chat.qa_service.count_llm_tokens",
            side_effect=lambda text, *_args: max(len(text) // 4, 1),
        ):
            system, user, contexts, memory, budget = qa_service._build_prompts(
                "question",
                results,
                template,
                _llm(max_input_tokens=4096),
                {"max_tokens": 256},
                "Q: previous question\nA: previous answer",
                "configured history",
                10,
                return_budget_stats=True,
            )
        assert system == "contract"
        assert "retrieved context" in user
        # {{history}} 槽位承载调用方会话历史
        assert "Q: previous question" in user
        # memory_context 以非知识库语境块追加，不进 {{history}}
        assert "调用方提供的非知识库上下文" in user
        assert "configured history" in user
        assert len(contexts) == 1
        assert memory == "configured history"
        assert budget["context_limit_tokens"] == 4096
        assert budget["context_limit_source"] == "max_input_tokens"

    def test_answer_history_pairs_turns_and_caps_tail(self):
        messages = [
            MagicMock(role="system", content="caller instruction"),
            MagicMock(role="user", content="q1"),
            MagicMock(role="assistant", content="a1"),
            MagicMock(role="user", content="q2"),
            MagicMock(role="assistant", content="a2"),
            MagicMock(role="user", content="q3"),
        ]
        history = render_answer_history(messages, enabled=True)
        assert "caller instruction" not in history
        assert "Q: q1\nA: a1" in history
        assert "Q: q2\nA: a2" in history
        # 末尾未被应答的追问也保留，供指代消解
        assert history.endswith("Q: q3")

        capped = render_answer_history(
            messages, enabled=False,
        )
        assert capped == ""
        empty = render_answer_history([], enabled=True)
        assert empty == ""

    def test_missing_model_input_limit_fails_fast(self, qa_service):
        llm = _llm(max_input_tokens=None, context_window=128000)
        with pytest.raises(ValueError, match="max_input_tokens"):
            qa_service._resolve_generation_input_limit(llm)


class TestMachineCitationNormalization:
    def test_normalizes_protocol_markers_only(self, qa_service):
        answer = "fact 【doc:2】 memory 【mem】"
        assert qa_service._repair_answer_citations(answer, memory_used=True) == (
            "fact [doc:2] memory [mem]"
        )

    def test_removes_memory_marker_when_memory_not_used(self, qa_service):
        assert qa_service._repair_answer_citations(
            "answer [mem]", memory_used=False
        ) == "answer"


class TestDurationHelpers:
    def test_duration_values_are_non_negative(self):
        assert _safe_duration(-1) == 0
        assert _get_pure_search_time(0.2, 0.5) == 0
        assert _get_answer_generation_time(0.2, 0.5) == 0
