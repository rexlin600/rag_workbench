from unittest.mock import MagicMock, patch

import pytest


def _build_strategy(config=None):
    cfg = config or {"mode": "local", "data_path": "/tmp/test_chroma"}

    with patch("chromadb.PersistentClient") as mock_pc:
        mock_client = MagicMock()
        mock_pc.return_value = mock_client
        from rag_workbench.engine.vector.search.strategies.chroma import ChromaVectorStoreStrategy
        strategy = ChromaVectorStoreStrategy.__new__(ChromaVectorStoreStrategy)
        strategy.config = cfg
        strategy._client = mock_client
        strategy._connection_error = None

        mock_chromadb = MagicMock()
        mock_chromadb.PersistentClient.return_value = mock_client
        mock_chromadb.HttpClient.return_value = mock_client
        strategy.chromadb = mock_chromadb

    return strategy, mock_client


class TestChromaVectorStoreStrategy:
    def test_similarity_search_success(self):
        strategy, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_collection.metadata = {"hnsw:space": "cosine"}
        mock_collection.query.return_value = {
            "ids": [["id1", "id2"]],
            "distances": [[0.1, 0.3]],
            "documents": [["doc1 content", "doc2 content"]],
            "embeddings": [[[0.1] * 4, [0.2] * 4]],
            "metadatas": [[{"embedding_id": "e1", "word_count": 10, "dimension": 4},
                           {"embedding_id": "e2", "word_count": 5, "dimension": 4}]],
        }
        mock_client.get_collection.return_value = mock_collection

        result = strategy.similarity_search("test_col", [0.1, 0.2, 0.3, 0.4], top_k=2)

        assert result.total == 2
        assert result.results[0].id == "id1"
        assert result.results[0].rank == 1

    def test_similarity_search_empty_results(self):
        strategy, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_collection.metadata = {}
        mock_collection.query.return_value = {
            "ids": [[]],
            "distances": [[]],
            "documents": [[]],
            "embeddings": [[]],
            "metadatas": [[]],
        }
        mock_client.get_collection.return_value = mock_collection

        result = strategy.similarity_search("test_col", [0.1, 0.2, 0.3, 0.4], top_k=5)
        assert result.total == 0

    def test_similarity_search_collection_not_found_raises(self):
        strategy, mock_client = _build_strategy()
        mock_client.get_collection.side_effect = Exception("does not exist")

        with pytest.raises(RuntimeError, match="missing_col"):
            strategy.similarity_search("missing_col", [0.1], top_k=5)

    def test_batch_insert_vectors_success(self):
        strategy, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_client.get_collection.return_value = mock_collection

        vectors = [
            {"content": "text1", "vector": [0.1] * 4, "metadata": {"embedding_id": "e1", "word_count": 5, "dimension": 4}},
        ]
        count = strategy.batch_insert_vectors("test_col", vectors, 4)
        assert count == 1
        mock_collection.upsert.assert_called_once()

    def test_batch_insert_empty_returns_zero(self):
        strategy, mock_client = _build_strategy()
        count = strategy.batch_insert_vectors("col", [], 4)
        assert count == 0

    def test_delete_vectors_success(self):
        strategy, mock_client = _build_strategy()
        mock_collection = MagicMock()
        mock_client.get_collection.return_value = mock_collection

        count = strategy.delete_vectors("col", ["id1", "id2"])
        assert count == 2
        mock_collection.delete.assert_called_once_with(ids=["id1", "id2"])

    def test_delete_vectors_empty_returns_zero(self):
        strategy, mock_client = _build_strategy()
        count = strategy.delete_vectors("col", [])
        assert count == 0

    def test_query_vectors_empty_collection(self):
        strategy, mock_client = _build_strategy()

        mock_collection = MagicMock()
        mock_collection.count.return_value = 0
        mock_client.get_collection.return_value = mock_collection

        result = strategy.query_vectors("col", page=1, page_size=10)
        assert result.total == 0
        assert result.items == []
