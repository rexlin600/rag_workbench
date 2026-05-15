"""
Tests for resource controller endpoints.

Covers:
- CollectionManageService  → /api/v1/collections
- LoadedDocumentService    → /api/v1/loaded-documents
- ChunkedDocumentService   → /api/v1/chunked-documents
- EmbeddedDocumentService  → /api/v1/embedded-documents
- VectorDataManageService  → /api/v1/vector-data
"""

from unittest.mock import AsyncMock, patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

COLLECTION_LIST_RESPONSE = {
    "items": [],
    "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
}

COLLECTION_INFO = {
    "name": "my_collection",
    "description": None,
    "parameters": {},
    "dimension": 1536,
    "vector_type": "FLOAT",
    "metric_type": "COSINE",
    "index_type": None,
    "status": "loaded",
    "count": 0,
    "created_at": None,
    "fields_schema": None,
    "embedding_provider": None,
    "embedding_model": None,
    "embedding_models_used": None,
    "recommended_query_model": None,
}

COLLECTION_CREATE_PAYLOAD = {
    "name": "test_collection",
    "dimension": 1536,
    "metric_type": "COSINE",
}

PAGINATED_DOC_RESPONSE = {
    "success": True,
    "data": {
        "items": [],
        "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
    },
}


# ===========================================================================
# CollectionManageService tests
# ===========================================================================

COLLECTION_PATCH = "src.controller.resource.collection_manage_api.CollectionManageService"


class TestListCollections:
    def test_list_collections_success(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_collections.return_value = COLLECTION_LIST_RESPONSE

            resp = client.get("/api/v1/collections/Milvus/milvus_default")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "items" in body["data"]

    def test_list_collections_value_error_returns_400(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_collections.side_effect = ValueError("bad provider")

            resp = client.get("/api/v1/collections/Milvus/milvus_default")

        assert resp.status_code == 400
        assert "bad provider" in resp.json()["detail"]

    def test_list_collections_connection_error_returns_empty_list(self, client):
        """Connection-style exceptions should return 200 with empty items list."""
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_collections.side_effect = Exception("无法连接到 Milvus")

            resp = client.get("/api/v1/collections/Milvus/milvus_default")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["items"] == []

    def test_list_collections_generic_exception_returns_500(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.list_collections.side_effect = Exception("unexpected boom")

            resp = client.get("/api/v1/collections/Milvus/milvus_default")

        # Generic non-connection exception → 500
        assert resp.status_code == 500


class TestGetCollection:
    def test_get_collection_success(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_collection.return_value = COLLECTION_INFO

            resp = client.get("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["name"] == "my_collection"

    def test_get_collection_not_found_returns_404(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_collection.return_value = None

            resp = client.get("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 404

    def test_get_collection_value_error_returns_400(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_collection.side_effect = ValueError("invalid name")

            resp = client.get("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 400

    def test_get_collection_runtime_connection_error_returns_503(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_collection.side_effect = RuntimeError("连接失败: host unreachable")

            resp = client.get("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 503

    def test_get_collection_generic_exception_returns_500(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_collection.side_effect = Exception("random failure")

            resp = client.get("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 500


class TestCreateCollection:
    def test_create_collection_success(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.return_value = COLLECTION_INFO

            resp = client.post(
                "/api/v1/collections/Milvus/milvus_default",
                json=COLLECTION_CREATE_PAYLOAD,
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    def test_create_collection_value_error_returns_400(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.side_effect = ValueError("name already exists")

            resp = client.post(
                "/api/v1/collections/Milvus/milvus_default",
                json=COLLECTION_CREATE_PAYLOAD,
            )

        assert resp.status_code == 400

    def test_create_collection_runtime_connection_error_returns_503(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.side_effect = RuntimeError("连接失败: timeout")

            resp = client.post(
                "/api/v1/collections/Milvus/milvus_default",
                json=COLLECTION_CREATE_PAYLOAD,
            )

        assert resp.status_code == 503

    def test_create_collection_generic_exception_returns_500(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.create_collection.side_effect = Exception("disk full")

            resp = client.post(
                "/api/v1/collections/Milvus/milvus_default",
                json=COLLECTION_CREATE_PAYLOAD,
            )

        assert resp.status_code == 500


class TestDeleteCollection:
    def test_delete_collection_success(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_collection.return_value = True

            resp = client.delete("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_collection_not_found_returns_404(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_collection.return_value = False

            resp = client.delete("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 404

    def test_delete_collection_value_error_returns_400(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_collection.side_effect = ValueError("invalid collection name")

            resp = client.delete("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 400

    def test_delete_collection_runtime_connection_error_returns_503(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_collection.side_effect = RuntimeError("连接失败: refused")

            resp = client.delete("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 503

    def test_delete_collection_generic_exception_returns_500(self, client):
        with patch(COLLECTION_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_collection.side_effect = Exception("network error")

            resp = client.delete("/api/v1/collections/Milvus/milvus_default/my_collection")

        assert resp.status_code == 500


# ===========================================================================
# LoadedDocumentService tests
# ===========================================================================

LOADED_DOC_PATCH = "src.controller.resource.loaded_document_api.LoadedDocumentService"


class TestGetLoadedDocuments:
    def test_list_loaded_documents_success(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/loaded-documents")

        assert resp.status_code == 200

    def test_list_loaded_documents_exception_returns_500(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.side_effect = Exception("db error")

            resp = client.get("/api/v1/loaded-documents")

        assert resp.status_code == 500

    def test_list_loaded_documents_pagination_params(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/loaded-documents?page=2&page_size=5")

        assert resp.status_code == 200
        mock_svc.get_loaded_documents_paginated.assert_called_once_with(page=2, page_size=5, search=None)

    def test_list_loaded_documents_with_search(self, client):
        """Search parameter is passed to loaded document service."""
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/loaded-documents?search=report")

        assert resp.status_code == 200
        mock_svc.get_loaded_documents_paginated.assert_called_once_with(page=1, page_size=20, search="report")


class TestGetLoadedDocumentDetail:
    def test_get_loaded_document_detail_success(self, client):
        detail_result = {"success": True, "data": {"file_id": "abc123", "docs": []}}
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.return_value = detail_result

            resp = client.get("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 200

    def test_get_loaded_document_detail_not_found_returns_404(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.return_value = None

            resp = client.get("/api/v1/loaded-documents/nonexistent")

        assert resp.status_code == 404

    def test_get_loaded_document_detail_exception_returns_500(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_loaded_document_by_id.side_effect = Exception("read error")

            resp = client.get("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 500


class TestDeleteLoadedDocument:
    def test_delete_loaded_document_success(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_loaded_document.return_value = {"success": True, "message": "deleted"}

            resp = client.delete("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_loaded_document_not_found_returns_404(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_loaded_document.return_value = {
                "success": False,
                "message": "file not found",
            }

            resp = client.delete("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 404

    def test_delete_loaded_document_exception_returns_500(self, client):
        with patch(LOADED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_loaded_document.side_effect = Exception("delete failed")

            resp = client.delete("/api/v1/loaded-documents/abc123")

        assert resp.status_code == 500


# ===========================================================================
# ChunkedDocumentService tests
# ===========================================================================

CHUNKED_DOC_PATCH = "src.controller.resource.chunked_document_api.ChunkedDocumentService"


class TestGetChunkedDocuments:
    def test_list_chunked_documents_success(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/chunked-documents")

        assert resp.status_code == 200

    def test_list_chunked_documents_exception_returns_500(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_documents_paginated.side_effect = Exception("db failure")

            resp = client.get("/api/v1/chunked-documents")

        assert resp.status_code == 500

    def test_list_chunked_documents_pagination_params(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/chunked-documents?page=3&page_size=10")

        assert resp.status_code == 200
        mock_svc.get_chunked_documents_paginated.assert_called_once_with(page=3, page_size=10, search=None)

    def test_list_chunked_documents_with_search(self, client):
        """Search parameter is passed to chunked document service."""
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/chunked-documents?search=policy")

        assert resp.status_code == 200
        mock_svc.get_chunked_documents_paginated.assert_called_once_with(page=1, page_size=20, search="policy")


class TestGetChunkedDocumentDetail:
    def test_get_chunked_document_detail_success(self, client):
        detail = {"success": True, "data": {"chunk_file_id": "cid1"}}
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_document_by_id.return_value = detail

            resp = client.get("/api/v1/chunked-documents/cid1")

        assert resp.status_code == 200

    def test_get_chunked_document_detail_not_found_returns_404(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_document_by_id.return_value = None

            resp = client.get("/api/v1/chunked-documents/nonexistent")

        assert resp.status_code == 404

    def test_get_chunked_document_detail_exception_returns_500(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_chunked_document_by_id.side_effect = Exception("io error")

            resp = client.get("/api/v1/chunked-documents/cid1")

        assert resp.status_code == 500


class TestDeleteChunkedDocument:
    def test_delete_chunked_document_success(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_chunked_document.return_value = {"success": True, "message": "ok"}

            resp = client.delete("/api/v1/chunked-documents/cid1")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_chunked_document_not_found_returns_404(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_chunked_document.return_value = {
                "success": False,
                "message": "not found",
            }

            resp = client.delete("/api/v1/chunked-documents/cid1")

        assert resp.status_code == 404

    def test_delete_chunked_document_exception_returns_500(self, client):
        with patch(CHUNKED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_chunked_document.side_effect = Exception("delete error")

            resp = client.delete("/api/v1/chunked-documents/cid1")

        assert resp.status_code == 500


# ===========================================================================
# EmbeddedDocumentService tests
# ===========================================================================

EMBEDDED_DOC_PATCH = "src.controller.resource.embedded_document_api.EmbeddedDocumentService"


class TestGetEmbeddedDocuments:
    def test_list_embedded_documents_success(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/embedded-documents")

        assert resp.status_code == 200

    def test_list_embedded_documents_exception_returns_500(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_documents_paginated.side_effect = Exception("query failed")

            resp = client.get("/api/v1/embedded-documents")

        assert resp.status_code == 500

    def test_list_embedded_documents_pagination_params(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/embedded-documents?page=2&page_size=50")

        assert resp.status_code == 200
        mock_svc.get_embedded_documents_paginated.assert_called_once_with(page=2, page_size=50, search=None)

    def test_list_embedded_documents_with_search(self, client):
        """Search parameter is passed to embedded document service."""
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_documents_paginated.return_value = PAGINATED_DOC_RESPONSE

            resp = client.get("/api/v1/embedded-documents?search=manual")

        assert resp.status_code == 200
        mock_svc.get_embedded_documents_paginated.assert_called_once_with(page=1, page_size=20, search="manual")


class TestGetEmbeddedDocumentDetail:
    def test_get_embedded_document_detail_success(self, client):
        detail = {"success": True, "data": {"embed_file_id": "eid1"}}
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_document_by_id.return_value = detail

            resp = client.get("/api/v1/embedded-documents/eid1")

        assert resp.status_code == 200

    def test_get_embedded_document_detail_not_found_returns_404(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_document_by_id.return_value = None

            resp = client.get("/api/v1/embedded-documents/nonexistent")

        assert resp.status_code == 404

    def test_get_embedded_document_detail_exception_returns_500(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_embedded_document_by_id.side_effect = Exception("lookup error")

            resp = client.get("/api/v1/embedded-documents/eid1")

        assert resp.status_code == 500


class TestDeleteEmbeddedDocument:
    def test_delete_embedded_document_success(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_embedded_document.return_value = {"success": True, "message": "ok"}

            resp = client.delete("/api/v1/embedded-documents/eid1")

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_embedded_document_not_found_returns_404(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_embedded_document.return_value = {
                "success": False,
                "message": "file not found",
            }

            resp = client.delete("/api/v1/embedded-documents/eid1")

        assert resp.status_code == 404

    def test_delete_embedded_document_exception_returns_500(self, client):
        with patch(EMBEDDED_DOC_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_embedded_document.side_effect = Exception("storage error")

            resp = client.delete("/api/v1/embedded-documents/eid1")

        assert resp.status_code == 500


# ===========================================================================
# VectorDataManageService tests
# ===========================================================================

VECTOR_DATA_PATCH = "src.controller.resource.vector_data_manage_api.VectorDataManageService"

VECTOR_LIST_RESPONSE = {
    "items": [],
    "total": 0,
    "page": 1,
    "page_size": 20,
    "total_pages": 0,
}

VECTOR_ITEM = {
    "id": "vec_001",
    "content": "test content",
    "vector": [0.1, 0.2],
    "metadata": {},
    "custom_fields": {},
}


class TestQueryVectors:
    def test_query_vectors_success(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.query_vectors.return_value = VECTOR_LIST_RESPONSE

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

    def test_query_vectors_value_error_returns_400(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.query_vectors.side_effect = ValueError("bad collection")

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll")

        assert resp.status_code == 400

    def test_query_vectors_runtime_connection_error_returns_503(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.query_vectors.side_effect = RuntimeError("连接失败: cannot reach host")

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll")

        assert resp.status_code == 503

    def test_query_vectors_generic_exception_returns_500(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.query_vectors.side_effect = Exception("unknown error")

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll")

        assert resp.status_code == 500

    def test_query_vectors_with_filter_expression(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.query_vectors.return_value = VECTOR_LIST_RESPONSE

            resp = client.get(
                "/api/v1/vector-data/Milvus/milvus_default/my_coll?expr=age>18"
            )

        assert resp.status_code == 200


class TestGetVectorById:
    def test_get_vector_by_id_success(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_vector_by_id.return_value = VECTOR_ITEM

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll/vec_001")

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["id"] == "vec_001"

    def test_get_vector_by_id_not_found_returns_404(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_vector_by_id.return_value = None

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll/missing_vec")

        assert resp.status_code == 404

    def test_get_vector_by_id_value_error_returns_400(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_vector_by_id.side_effect = ValueError("invalid id format")

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll/bad_id")

        assert resp.status_code == 400

    def test_get_vector_by_id_runtime_connection_error_returns_503(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_vector_by_id.side_effect = RuntimeError("无法连接 vector db")

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll/vec_001")

        assert resp.status_code == 503

    def test_get_vector_by_id_generic_exception_returns_500(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.get_vector_by_id.side_effect = Exception("lookup failure")

            resp = client.get("/api/v1/vector-data/Milvus/milvus_default/my_coll/vec_001")

        assert resp.status_code == 500


class TestDeleteVectors:
    def test_delete_vectors_success(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_vectors.return_value = 3

            resp = client.delete(
                "/api/v1/vector-data/Milvus/milvus_default/my_coll",
                json={"ids": ["v1", "v2", "v3"]},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert "3" in body["message"]

    def test_delete_vectors_value_error_returns_400(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_vectors.side_effect = ValueError("empty id list")

            resp = client.delete(
                "/api/v1/vector-data/Milvus/milvus_default/my_coll",
                json={"ids": []},
            )

        assert resp.status_code == 400

    def test_delete_vectors_runtime_connection_error_returns_503(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_vectors.side_effect = RuntimeError("连接失败: server down")

            resp = client.delete(
                "/api/v1/vector-data/Milvus/milvus_default/my_coll",
                json={"ids": ["v1"]},
            )

        assert resp.status_code == 503

    def test_delete_vectors_generic_exception_returns_500(self, client):
        with patch(VECTOR_DATA_PATCH) as MockSvc:
            mock_svc = AsyncMock()
            MockSvc.return_value = mock_svc
            mock_svc.delete_vectors.side_effect = Exception("batch delete failed")

            resp = client.delete(
                "/api/v1/vector-data/Milvus/milvus_default/my_coll",
                json={"ids": ["v1"]},
            )

        assert resp.status_code == 500
