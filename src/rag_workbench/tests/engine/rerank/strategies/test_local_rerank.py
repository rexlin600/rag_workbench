import asyncio
from unittest.mock import MagicMock, patch

import pytest


def _build_strategy(model_path="/tmp/test-model"):
    from rag_workbench.engine.rerank.strategies.local_rerank import LocalRerankStrategy
    return LocalRerankStrategy("local", "bge-reranker", {"model_path": model_path})


class TestLocalRerankStrategy:
    def test_init_raises_without_model_path(self):
        from rag_workbench.engine.rerank.strategies.local_rerank import LocalRerankStrategy
        with pytest.raises(ValueError, match="model_path"):
            LocalRerankStrategy("local", "model", {})

    def test_init_success(self):
        strategy = _build_strategy()
        assert strategy.model_path == "/tmp/test-model"
        assert strategy._model is None

    def test_load_model_raises_without_flag_embedding(self):
        strategy = _build_strategy()

        with patch("builtins.__import__", side_effect=ImportError("No module named 'FlagEmbedding'")):
            with pytest.raises(ImportError):
                strategy._load_model()

    def test_rerank_impl_calls_compute_score(self):
        strategy = _build_strategy()

        mock_model = MagicMock()
        mock_model.compute_score.return_value = [0.9, 0.5, 0.7]
        strategy._model = mock_model

        result = asyncio.get_event_loop().run_until_complete(
            strategy._rerank_impl("test query", ["doc1", "doc2", "doc3"])
        )

        assert len(result) == 3
        assert result[0]["score"] >= result[1]["score"]

    def test_rerank_impl_top_n_truncates(self):
        strategy = _build_strategy()

        mock_model = MagicMock()
        mock_model.compute_score.return_value = [0.9, 0.5, 0.7]
        strategy._model = mock_model

        result = asyncio.get_event_loop().run_until_complete(
            strategy._rerank_impl("query", ["doc1", "doc2", "doc3"], top_n=2)
        )

        assert len(result) == 2

    def test_rerank_impl_results_sorted_descending(self):
        strategy = _build_strategy()

        mock_model = MagicMock()
        mock_model.compute_score.return_value = [0.3, 0.9, 0.6]
        strategy._model = mock_model

        result = asyncio.get_event_loop().run_until_complete(
            strategy._rerank_impl("query", ["doc1", "doc2", "doc3"])
        )

        scores = [r["score"] for r in result]
        assert scores == sorted(scores, reverse=True)

    def test_rerank_impl_model_not_loaded_calls_load(self):
        strategy = _build_strategy()

        mock_model = MagicMock()
        mock_model.compute_score.return_value = [0.8]
        strategy._model = None

        with patch.object(strategy, "_load_model", side_effect=lambda: setattr(strategy, "_model", mock_model)):
            result = asyncio.get_event_loop().run_until_complete(
                strategy._rerank_impl("query", ["doc1"])
            )

        assert len(result) == 1

    def test_rerank_impl_model_error_raises(self):
        strategy = _build_strategy()

        mock_model = MagicMock()
        mock_model.compute_score.side_effect = RuntimeError("model crashed")
        strategy._model = mock_model

        with pytest.raises(RuntimeError, match="model crashed"):
            asyncio.get_event_loop().run_until_complete(
                strategy._rerank_impl("query", ["doc1"])
            )
