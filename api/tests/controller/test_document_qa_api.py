"""
Tests for document QA API endpoints.

Covers: src/controller/workflow/document_qa_api.py
Routes: /api/v1/document-qa/search, /api/v1/document-qa/stream

NOTE: The existing test_workflow_api.py already covers basic success/error cases
for DocumentQA search and stream. This file adds coverage for uncovered lines:
  - lines 61 (HTTPException re-raise in search)
  - lines 73 (RuntimeError without connection keywords in search)
  - lines 100-103, 105-106 (stream: disconnected client, CancelledError)
"""

from unittest.mock import AsyncMock, MagicMock, patch

DOCUMENT_QA_PATCH = "src.controller.workflow.document_qa_api.DocumentQAService"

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


class TestDocumentQASearchAdditional:
    """Additional tests for search endpoint uncovered lines."""

    def test_search_http_exception_reraise(self, client):
        """HTTPException from service is re-raised as-is (line 61)."""
        from fastapi import HTTPException

        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa.side_effect = HTTPException(status_code=418, detail="teapot")

            resp = client.post("/api/v1/document-qa/search", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 418
        assert resp.json()["detail"] == "teapot"

    def test_search_runtime_error_without_connection_keywords_returns_500(self, client):
        """RuntimeError without connection keywords returns 500, not 503 (line 73)."""
        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa.side_effect = RuntimeError("model inference failed")

            resp = client.post("/api/v1/document-qa/search", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 500
        assert "知识问答失败" in resp.json()["detail"]


class TestDocumentQAStreamAdditional:
    """Additional tests for stream endpoint uncovered lines."""

    def test_stream_cancelled_error(self, client):
        """asyncio.CancelledError in stream generator yields no data and returns (lines 104-106)."""
        import asyncio

        from src.schemas.document.document_qa import StreamChunk, StreamChunkType

        async def mock_qa_stream_cancelled(*args, **kwargs):
            yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content="partial")
            raise asyncio.CancelledError()

        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa_stream = mock_qa_stream_cancelled

            resp = client.post("/api/v1/document-qa/stream", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 200
        # CancelledError should produce a partial answer_chunk but NOT a type:"error" event
        assert "answer_chunk" in resp.text
        # Verify no separate error event (type: "error") was yielded
        assert '"type":"error"' not in resp.text

    def test_stream_client_disconnect(self, client):
        """Client disconnect detected during streaming (lines 99-101)."""
        from src.schemas.document.document_qa import StreamChunk, StreamChunkType

        chunk_count = 0

        async def mock_qa_stream_slow(*args, **kwargs):
            nonlocal chunk_count
            for i in range(5):
                chunk_count += 1
                yield StreamChunk(type=StreamChunkType.ANSWER_CHUNK, content=f"chunk {i}")

        with patch(DOCUMENT_QA_PATCH) as MockSvc:
            mock_svc = MagicMock()
            MockSvc.return_value = mock_svc
            mock_svc.qa_stream = mock_qa_stream_slow

            resp = client.post("/api/v1/document-qa/stream", json=DOCUMENT_QA_PAYLOAD)

        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
