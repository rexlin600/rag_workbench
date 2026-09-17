"""DocumentQASubmitRequest 入参校验。"""
import pytest
from pydantic import ValidationError

from rag_workbench.schemas.chat.req.document_qa_req import DocumentQASubmitRequest


def _payload(**overrides):
    data = {
        "provider": "Milvus",
        "vector_db_name": "db",
        "collection_name": "col",
        "question": "什么是RAG",
        "embedding_provider": "OpenAI",
        "embedding_model": "text-embedding-ada-002",
        "session_id": 12,
        "user_client_id": "cid-1",
        "persist_user": False,
    }
    data.update(overrides)
    return data


def test_submit_requires_session_id():
    payload = _payload()
    payload.pop("session_id")
    with pytest.raises(ValidationError) as exc:
        DocumentQASubmitRequest.model_validate(payload)
    assert "session_id" in str(exc.value)


def test_submit_accepts_top_k_aligned_with_qa_config():
    req = DocumentQASubmitRequest.model_validate(_payload(top_k=200, recall_top_k=500))
    assert req.top_k == 200
    assert req.recall_top_k == 500


def test_submit_rejects_top_k_above_retrieve_n_cap():
    with pytest.raises(ValidationError) as exc:
        DocumentQASubmitRequest.model_validate(_payload(top_k=1001))
    assert "top_k" in str(exc.value)


def test_submit_accepts_answer_llm_config_id():
    req = DocumentQASubmitRequest.model_validate(_payload(answer_llm_config_id=7))
    assert req.answer_llm_config_id == 7


def test_submit_allows_persist_user_false():
    req = DocumentQASubmitRequest.model_validate(_payload(persist_user=False))
    assert req.persist_user is False
    assert req.session_id == 12
