"""
Tests for workflow controller endpoints.

Covers:
- DocumentQAService        → /api/v1/document-qa
- ChatService              → /api/v1/chat
- SimilaritySearchService  → /api/v1/similarity-search
- CollectionFuncService    → /api/v1/collections-func
"""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Shared test data
# ---------------------------------------------------------------------------

DOCUMENT_QA_PAYLOAD = {
    "provider": "Milvus",
    "vector_db_name": "milvus_default",
    "collection_name": "test",
    "question": "What is RAG?",
    "embedding_provider": "ZhipuAI",
    "embedding_model": "embedding-3",
    "llm_provider": "ZhipuAI",
    "llm_model": "glm-4-flash",
}

DOCUMENT_QA_RESULT = {
    "search_results": None,
    "answer": "RAG is...",
    "reasoning_content": None,
    "prompt_used": {"system_prompt": "", "user_prompt": ""},
    "stats": {
        "search_time": 0.1,
        "generation_time": 0.1,
        "total_time": 0.2,
        "input_tokens": 10,
        "output_tokens": 20,
        "total_tokens": 30,
    },
}


# ===========================================================================
# DocumentQAService tests
# ===========================================================================

DOCUMENT_QA_PATCH = "src.controller.workflow.document_qa_api.DocumentQAService"


class TestDocumentQASearch:
    def test_document_qa_search_success(self, client):
        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa.return_value = DOCUMENT_QA_RESULT

            resp = client.post("/api/v1/document-qa/search", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["answer"] == "RAG is..."

    def test_document_qa_search_value_error_returns_400(self, client):
        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa.side_effect = ValueError("collection not found")

            resp = client.post("/api/v1/document-qa/search", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 400
        assert "collection not found" in resp.json()["detail"]

    def test_document_qa_search_connection_runtime_error_returns_503(self, client):
        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa.side_effect = RuntimeError("无法连接 vector db")

            resp = client.post("/api/v1/document-qa/search", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 503

    def test_document_qa_search_generic_exception_returns_500(self, client):
        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa.side_effect = Exception("unexpected llm error")

            resp = client.post("/api/v1/document-qa/search", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 500

    def test_document_qa_search_missing_required_fields_returns_422(self, client):
        resp = client.post("/api/v1/document-qa/search", json={"question": "hi"})
        assert resp.status_code == 422


class TestDocumentQAStream:
    def test_document_qa_stream_success(self, client):
        """SSE stream endpoint returns 200 with text/event-stream media type."""
        from src.schemas.document.document_qa import StreamChunk, StreamChunkType

        async def mock_qa_stream(*args, **kwargs):
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="hello")

        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa_stream = mock_qa_stream

            resp = client.post("/api/v1/document-qa/stream", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")

    def test_document_qa_stream_contains_data(self, client):
        """Stream response body contains SSE data lines."""
        from src.schemas.document.document_qa import StreamChunk, StreamChunkType

        async def mock_qa_stream(*args, **kwargs):
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="world")

        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa_stream = mock_qa_stream

            resp = client.post("/api/v1/document-qa/stream", json=DOCUMENT_QA_PAYLOAD)

        assert "data:" in resp.text

    def test_document_qa_stream_exception_yields_error_chunk(self, client):
        """When the stream raises an exception an error chunk is yielded."""
        from src.schemas.document.document_qa import StreamChunk, StreamChunkType

        async def mock_qa_stream_error(*args, **kwargs):
            raise RuntimeError("llm exploded")
            yield  # make it an async generator

        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa_stream = mock_qa_stream_error

            resp = client.post("/api/v1/document-qa/stream", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 200
        assert "error" in resp.text

    def test_document_qa_stream_missing_required_fields_returns_422(self, client):
        resp = client.post("/api/v1/document-qa/stream", json={"question": "hi"})
        assert resp.status_code == 422


# ===========================================================================
# ChatService tests
# ===========================================================================

CHAT_PATCH = "src.controller.workflow.chat_api.ChatService"


def _make_mock_session():
    """Build a MagicMock that looks like a ChatSession ORM object."""
    from src.models.chat_session import ChatSession

    mock_cs = MagicMock(spec=ChatSession)
    mock_cs.id = 1
    mock_cs.title = "test"
    mock_cs.user_id = 1
    mock_cs.summary = None
    mock_cs.metadata_json = {}
    mock_cs.deleted_flag = False
    mock_cs.created_at = datetime(2024, 1, 1)
    mock_cs.updated_at = datetime(2024, 1, 1)
    return mock_cs


def _make_mock_message():
    """Build a MagicMock that looks like a Message ORM object."""
    from src.models.message import Message

    mock_msg = MagicMock(spec=Message)
    mock_msg.id = 10
    mock_msg.session_id = 1
    mock_msg.client_message_id = None
    mock_msg.role = "user"
    mock_msg.content = "hi"
    mock_msg.thought_content = None
    mock_msg.rating = None
    mock_msg.total_tokens = 0
    mock_msg.retrieval_refs = []
    mock_msg.statistics_data = {}
    mock_msg.deleted_flag = False
    mock_msg.created_at = datetime(2024, 1, 1)
    mock_msg.updated_at = datetime(2024, 1, 1)
    return mock_msg


class TestCreateChatSession:
    def test_create_session_success(self, client):
        mock_cs = _make_mock_session()

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_session.return_value = mock_cs

            resp = client.post("/api/v1/chat/sessions", json={"title": "test"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == 1
        assert body["title"] == "test"

    def test_create_session_no_title(self, client):
        mock_cs = _make_mock_session()
        mock_cs.title = "新对话"

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_session.return_value = mock_cs

            resp = client.post("/api/v1/chat/sessions", json={})

        assert resp.status_code == 200

    def test_create_session_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_session.side_effect = Exception("db write failed")

            resp = client.post("/api/v1/chat/sessions", json={"title": "test"})

        assert resp.status_code == 500


class TestListChatSessions:
    def test_list_sessions_success(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_sessions.return_value = ([], 0)

            resp = client.get("/api/v1/chat/sessions")

        assert resp.status_code == 200
        body = resp.json()
        assert body["items"] == []
        assert body["total"] == 0

    def test_list_sessions_with_items(self, client):
        mock_cs = _make_mock_session()

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_sessions.return_value = ([mock_cs], 1)

            resp = client.get("/api/v1/chat/sessions")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert len(body["items"]) == 1

    def test_list_sessions_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_sessions.side_effect = Exception("query failed")

            resp = client.get("/api/v1/chat/sessions")

        assert resp.status_code == 500


class TestUpdateChatSession:
    def test_update_session_success(self, client):
        mock_cs = _make_mock_session()
        mock_cs.title = "updated"

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_session.return_value = mock_cs

            resp = client.patch("/api/v1/chat/sessions/1", json={"title": "updated"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["title"] == "updated"

    def test_update_session_not_found_returns_404(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_session.return_value = None

            resp = client.patch("/api/v1/chat/sessions/999", json={"title": "updated"})

        assert resp.status_code == 404
        assert "Session not found" in resp.json()["detail"]

    def test_update_session_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.update_session.side_effect = Exception("db error")

            resp = client.patch("/api/v1/chat/sessions/1", json={"title": "updated"})

        assert resp.status_code == 500


class TestDeleteChatSession:
    def test_delete_session_success(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_session.return_value = True

            resp = client.delete("/api/v1/chat/sessions/1")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_session_not_found_returns_404(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_session.return_value = False

            resp = client.delete("/api/v1/chat/sessions/999")

        assert resp.status_code == 404
        assert "Session not found" in resp.json()["detail"]

    def test_delete_session_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_session.side_effect = Exception("delete failed")

            resp = client.delete("/api/v1/chat/sessions/1")

        assert resp.status_code == 500


class TestListMessages:
    def test_list_messages_success(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_messages.return_value = ([], 0, False, None)

            resp = client.get("/api/v1/chat/sessions/1/messages")

        assert resp.status_code == 200
        body = resp.json()
        assert body["items"] == []
        assert body["total"] == 0
        assert body["has_more"] is False
        assert body["next_before_id"] is None

    def test_list_messages_with_messages(self, client):
        mock_msg = _make_mock_message()

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_messages.return_value = ([mock_msg], 1, False, None)

            resp = client.get("/api/v1/chat/sessions/1/messages")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert len(body["items"]) == 1

    def test_list_messages_has_more(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_messages.return_value = ([], 100, True, 42)

            resp = client.get("/api/v1/chat/sessions/1/messages")

        assert resp.status_code == 200
        body = resp.json()
        assert body["has_more"] is True
        assert body["next_before_id"] == 42

    def test_list_messages_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_messages.side_effect = Exception("fetch failed")

            resp = client.get("/api/v1/chat/sessions/1/messages")

        assert resp.status_code == 500


class TestAppendMessagePair:
    MESSAGE_PAIR_PAYLOAD = {
        "user": {"role": "user", "content": "hi"},
        "assistant": {"role": "assistant", "content": "hello"},
    }

    def test_append_message_pair_success(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.append_message_pair.return_value = True

            resp = client.post(
                "/api/v1/chat/sessions/1/messages",
                json=self.MESSAGE_PAIR_PAYLOAD,
            )

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_append_message_pair_session_not_found_returns_404(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.append_message_pair.return_value = False

            resp = client.post(
                "/api/v1/chat/sessions/999/messages",
                json=self.MESSAGE_PAIR_PAYLOAD,
            )

        assert resp.status_code == 404

    def test_append_message_pair_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.append_message_pair.side_effect = Exception("write error")

            resp = client.post(
                "/api/v1/chat/sessions/1/messages",
                json=self.MESSAGE_PAIR_PAYLOAD,
            )

        assert resp.status_code == 500


class TestAppendSingleMessage:
    SINGLE_MSG_PAYLOAD = {"role": "user", "content": "hi"}

    def test_append_single_message_success(self, client):
        mock_msg = _make_mock_message()

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.append_message.return_value = mock_msg

            resp = client.post(
                "/api/v1/chat/sessions/1/messages/single",
                json=self.SINGLE_MSG_PAYLOAD,
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == 10
        assert body["role"] == "user"

    def test_append_single_message_session_not_found_returns_404(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.append_message.return_value = None

            resp = client.post(
                "/api/v1/chat/sessions/999/messages/single",
                json=self.SINGLE_MSG_PAYLOAD,
            )

        assert resp.status_code == 404

    def test_append_single_message_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.append_message.side_effect = Exception("insert error")

            resp = client.post(
                "/api/v1/chat/sessions/1/messages/single",
                json=self.SINGLE_MSG_PAYLOAD,
            )

        assert resp.status_code == 500


class TestGetRetrievalDetails:
    def test_get_retrieval_details_success_empty(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_retrieval_details.return_value = []

            resp = client.get("/api/v1/chat/sessions/1/messages/5/retrieval-details")

        assert resp.status_code == 200
        assert resp.json() == []

    def test_get_retrieval_details_with_results(self, client):
        from src.models.message_retrieval_detail import MessageRetrievalDetail

        mock_detail = MagicMock(spec=MessageRetrievalDetail)
        mock_detail.id = 1
        mock_detail.message_id = 5
        mock_detail.doc_id = "doc123"
        mock_detail.title = "Test Doc"
        mock_detail.raw_content = "some content"
        mock_detail.score = 0.95
        mock_detail.created_at = datetime(2024, 1, 1)

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_retrieval_details.return_value = [mock_detail]

            resp = client.get("/api/v1/chat/sessions/1/messages/5/retrieval-details")

        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 1

    def test_get_retrieval_details_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_retrieval_details.side_effect = Exception("lookup failed")

            resp = client.get("/api/v1/chat/sessions/1/messages/5/retrieval-details")

        assert resp.status_code == 500


class TestListQuestions:
    def test_list_questions_success(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_questions.return_value = ([], 0, False, None)

            resp = client.get("/api/v1/chat/sessions/1/questions")

        assert resp.status_code == 200
        body = resp.json()
        assert body["items"] == []
        assert body["total"] == 0
        assert body["has_more"] is False

    def test_list_questions_with_items(self, client):
        from src.schemas.workflow.chat import QuestionInfo

        mock_q = MagicMock()
        mock_q.id = 1
        mock_q.content = "What is RAG?"
        mock_q.created_at = datetime(2024, 1, 1)

        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_questions.return_value = ([mock_q], 1, False, None)

            resp = client.get("/api/v1/chat/sessions/1/questions")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1

    def test_list_questions_has_more(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_questions.return_value = ([], 50, True, 30)

            resp = client.get("/api/v1/chat/sessions/1/questions")

        assert resp.status_code == 200
        body = resp.json()
        assert body["has_more"] is True
        assert body["next_before_id"] == 30

    def test_list_questions_exception_returns_500(self, client):
        with patch(CHAT_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_questions.side_effect = Exception("db error")

            resp = client.get("/api/v1/chat/sessions/1/questions")

        assert resp.status_code == 500


# ===========================================================================
# SimilaritySearchService tests
# ===========================================================================

SIMILARITY_SEARCH_PATCH = (
    "src.controller.workflow.similarity_search_api.SimilaritySearchService"
)

SIMILARITY_SEARCH_PAYLOAD = {
    "provider": "Milvus",
    "vector_db_name": "milvus_default",
    "collection_name": "test",
    "query_text": "RAG",
    "embedding_provider": "ZhipuAI",
    "embedding_model": "embedding-3",
    "top_k": 5,
}


class TestSimilaritySearch:
    def _make_mock_result(self):
        mock_result = MagicMock()
        mock_result.results = []
        mock_result.total = 0
        mock_result.query_vector = None
        mock_result.metric_type = "COSINE"
        mock_result.vector_db_name = "milvus_default"
        return mock_result

    def test_similarity_search_success_empty_results(self, client):
        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.return_value = self._make_mock_result()

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["results"] == []
        assert body["data"]["total"] == 0

    def test_similarity_search_value_error_returns_400(self, client):
        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.side_effect = ValueError("invalid collection")

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 400

    def test_similarity_search_runtime_connection_error_returns_503(self, client):
        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.side_effect = RuntimeError("连接失败: milvus unreachable")

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 503

    def test_similarity_search_generic_exception_returns_500(self, client):
        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.side_effect = Exception("embedding failed")

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 500

    def test_similarity_search_missing_required_fields_returns_422(self, client):
        resp = client.post(
            "/api/v1/similarity-search",
            json={"query_text": "RAG"},
        )
        assert resp.status_code == 422

    def test_similarity_search_returns_vector_search_response_data(self, client):
        """Verify response shape when results list is empty (no rerank)."""
        mock_result = self._make_mock_result()

        with patch(SIMILARITY_SEARCH_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.search.return_value = mock_result

            resp = client.post("/api/v1/similarity-search", json=SIMILARITY_SEARCH_PAYLOAD)

        assert resp.status_code == 200
        body = resp.json()
        data = body["data"]
        assert "metric_type" in data
        assert "vector_db_name" in data
        assert data["metric_type"] == "COSINE"
        assert data["vector_db_name"] == "milvus_default"


# ===========================================================================
# CollectionFuncService tests
# ===========================================================================

COLLECTION_FUNC_PATCH = (
    "src.controller.workflow.collection_func_api.CollectionFuncService"
)

COLLECTION_FUNC_CREATE_PAYLOAD = {
    "name": "new_coll",
    "dimension": 1536,
    "metric_type": "COSINE",
}


class TestCollectionFuncCreate:
    def test_create_collection_func_success(self, client):
        with patch(COLLECTION_FUNC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.return_value = {"name": "new_coll", "dimension": 1536}

            resp = client.post(
                "/api/v1/collections-func/Milvus/milvus_default",
                json=COLLECTION_FUNC_CREATE_PAYLOAD,
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "message" in body

    def test_create_collection_func_value_error_returns_400(self, client):
        with patch(COLLECTION_FUNC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.side_effect = ValueError("name taken")

            resp = client.post(
                "/api/v1/collections-func/Milvus/milvus_default",
                json=COLLECTION_FUNC_CREATE_PAYLOAD,
            )

        assert resp.status_code == 400
        assert "name taken" in resp.json()["detail"]

    def test_create_collection_func_generic_exception_returns_500(self, client):
        with patch(COLLECTION_FUNC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.side_effect = Exception("internal error")

            resp = client.post(
                "/api/v1/collections-func/Milvus/milvus_default",
                json=COLLECTION_FUNC_CREATE_PAYLOAD,
            )

        assert resp.status_code == 500

    def test_create_collection_func_missing_required_fields_returns_422(self, client):
        resp = client.post(
            "/api/v1/collections-func/Milvus/milvus_default",
            json={"name": "x"},  # missing dimension
        )
        assert resp.status_code == 422

    def test_create_collection_func_passes_index_type_from_parameters(self, client):
        """index_type extracted from parameters dict and passed to service."""
        payload_with_index = {
            "name": "indexed_coll",
            "dimension": 1536,
            "metric_type": "COSINE",
            "parameters": {"index_type": "IVF_FLAT"},
        }

        with patch(COLLECTION_FUNC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.return_value = {"name": "indexed_coll"}

            resp = client.post(
                "/api/v1/collections-func/Milvus/milvus_default",
                json=payload_with_index,
            )

        assert resp.status_code == 200
        # Verify the service was called with index_type keyword
        call_kwargs = mock_svc.create_collection.call_args
        assert call_kwargs.kwargs.get("index_type") == "IVF_FLAT"
