import pytest
from pydantic import ValidationError

from foundation.domains.qa.schemas.chat.req.document_qa_req import DocumentQARequest


def _payload(**extra):
    base = {
        "provider": "Milvus",
        "vector_db_name": "test_db",
        "collection_name": "docs",
        "question": "产品 A 的保修期？",
        "embedding_provider": "ZhipuAI",
        "embedding_model": "embedding-2",
    }
    return {**base, **extra}


def test_default_response_controls_are_lightweight():
    request = DocumentQARequest.model_validate(_payload())
    assert request.include_references is False
    assert request.include_chunk_content is False
    assert request.trace_level == "none"
    assert request.max_references == 5


def test_chunk_content_requires_references():
    with pytest.raises(ValidationError, match="include_references"):
        DocumentQARequest.model_validate(_payload(include_chunk_content=True))


def test_caller_context_is_bounded_and_not_identity_bound():
    request = DocumentQARequest.model_validate(
        _payload(
            conversation_history=[{"role": "user", "content": "介绍产品 A"}],
            memory_context="用户偏好中文且简洁",
        )
    )
    assert request.conversation_history[0].role == "user"
    assert request.memory_context == "用户偏好中文且简洁"


def test_history_switches_default_on_and_can_be_disabled_per_role():
    request = DocumentQARequest.model_validate(
        _payload(conversation_history=[{"role": "user", "content": "上一轮"}])
    )
    assert request.rewrite_use_history is True
    assert request.answer_use_history is True

    disabled = DocumentQARequest.model_validate(
        _payload(rewrite_use_history=False, answer_use_history=False)
    )
    assert disabled.rewrite_use_history is False
    assert disabled.answer_use_history is False
