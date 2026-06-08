import os
import sys
import pytest
from unittest.mock import MagicMock, patch


MODEL_CONFIG = {"dimensions": [1536], "max_input_length": 8192}


def _build_strategy():
    mock_ds = MagicMock()
    mock_te = MagicMock()
    mock_ds.TextEmbedding = mock_te
    sys.modules["dashscope"] = mock_ds

    with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-api-key"}):
        from graphrag_app.engine.embed.strategies.alibaba_cloud_embedding import AlibabaCloudEmbeddingStrategy
        strategy = AlibabaCloudEmbeddingStrategy.__new__(AlibabaCloudEmbeddingStrategy)
        strategy.provider = "alibaba"
        strategy.model_name = "text-embedding-v2"
        strategy.model_config = MODEL_CONFIG
        strategy.client = mock_ds
        strategy.dashscope = mock_ds
        strategy.max_retries = 4
        strategy.retry_delay = 0
        strategy.retry_backoff = 2
        strategy.rate_limit_min_wait = 0
        strategy.api_batch_size = 25
        strategy.concurrent_threads = 3
        import logging
        strategy.logger = logging.getLogger("test")
        return strategy, mock_ds, mock_te


class TestAlibabaCloudEmbeddingStrategy:
    def test_embed_impl_success(self):
        strategy, mock_ds, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}]}
        mock_te.call.return_value = mock_result

        result = strategy._embed_impl("test text", 1536)

        assert len(result) == 1536
        mock_te.call.assert_called_once()

    def test_embed_impl_no_client_raises(self):
        strategy, _, _ = _build_strategy()
        strategy.client = None

        with pytest.raises(RuntimeError, match="客户端未初始化"):
            strategy._embed_impl("text", 1536)

    def test_embed_impl_401_raises_value_error(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 401
        mock_result.message = "Unauthorized"
        mock_te.call.return_value = mock_result

        with pytest.raises(ValueError):
            strategy._embed_impl("text", 1536)

    def test_embed_impl_500_retries(self):
        strategy, _, mock_te = _build_strategy()
        strategy.max_retries = 1

        ok_result = MagicMock()
        ok_result.status_code = 200
        ok_result.output = {"embeddings": [{"embedding": [0.2] * 1536}]}

        fail_result = MagicMock()
        fail_result.status_code = 500
        fail_result.message = "Server Error"

        mock_te.call.side_effect = [fail_result, ok_result]

        with patch("time.sleep"):
            result = strategy._embed_impl("text", 1536)

        assert len(result) == 1536
        assert mock_te.call.call_count == 2

    def test_embed_batch_empty_returns_empty(self):
        strategy, _, _ = _build_strategy()
        result = strategy.embed_batch([], 1536)
        assert result == []

    def test_embed_batch_no_client_raises(self):
        strategy, _, _ = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            strategy.embed_batch(["text"], 1536)

    def test_is_retryable_error_ssl(self):
        strategy, _, _ = _build_strategy()
        from requests.exceptions import SSLError
        assert strategy._is_retryable_error(SSLError("ssl error")) is True

    def test_is_retryable_error_connection(self):
        strategy, _, _ = _build_strategy()
        from requests.exceptions import ConnectionError
        assert strategy._is_retryable_error(ConnectionError("conn error")) is True

    def test_is_retryable_error_value_error(self):
        strategy, _, _ = _build_strategy()
        assert strategy._is_retryable_error(ValueError("bad value")) is False

    def test_embed_batch_stream_yields_sub_batches(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}] * 3}
        mock_te.call.return_value = mock_result

        texts = ["t1", "t2", "t3"]
        chunks = list(strategy.embed_batch_stream(texts, 1536))

        assert len(chunks) >= 1
        total = sum(end - start for start, end, _ in chunks)
        assert total == 3
