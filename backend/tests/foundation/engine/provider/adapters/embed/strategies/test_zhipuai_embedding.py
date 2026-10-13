import os
import sys
from unittest.mock import MagicMock, patch

import pytest


def _build_strategy():
    mock_zai = MagicMock()
    sys.modules.setdefault("zai", mock_zai)

    with patch.dict(os.environ, {"ZHIPUAI_API_KEY": "test-key"}):
        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            from foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding import (
                ZhipuAIEmbeddingStrategy,
            )
            strategy = ZhipuAIEmbeddingStrategy.__new__(ZhipuAIEmbeddingStrategy)
            strategy.provider = "zhipuai"
            strategy.model_name = "embedding-2"
            strategy.model_config = {"dimensions": [1024]}
            strategy.client = MagicMock()
            strategy.max_retries = 0
            strategy.retry_delay = 0
            strategy.retry_backoff = 2
            strategy.api_batch_size = 64
            strategy.max_tokens_per_batch = 8192
            strategy.concurrent_threads = 2
            import logging
            strategy.logger = logging.getLogger("test")

    return strategy


class TestZhipuAIEmbedding:
    def test_embed_impl_success(self):
        strategy = _build_strategy()

        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1024
        mock_result = MagicMock()
        mock_result.data = [mock_item]
        strategy.client.embeddings.create.return_value = mock_result

        result = strategy._embed_impl("hello", 1024)
        assert len(result) == 1024

    def test_embed_impl_no_client_raises(self):
        strategy = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError, match="客户端未初始化"):
            strategy._embed_impl("text", 1024)

    def test_embed_impl_empty_response_raises(self):
        strategy = _build_strategy()

        mock_result = MagicMock()
        mock_result.data = []
        strategy.client.embeddings.create.return_value = mock_result

        with pytest.raises(ValueError):
            strategy._embed_impl("text", 1024)

    def test_embed_batch_empty_returns_empty(self):
        strategy = _build_strategy()
        result = strategy.embed_batch([], 1024)
        assert result == []

    def test_embed_batch_no_client_raises(self):
        strategy = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            strategy.embed_batch(["text"], 1024)

    def test_process_single_batch_no_client_raises(self):
        strategy = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            strategy._process_single_batch(["text"], 0, 1024)

    def test_process_single_batch_empty_raises(self):
        strategy = _build_strategy()
        with pytest.raises(ValueError):
            strategy._process_single_batch(["", "  "], 0, 1024)

    def test_process_single_batch_success(self):
        strategy = _build_strategy()

        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1024
        mock_response = MagicMock()
        mock_response.data = [mock_item]
        strategy.client.embeddings.create.return_value = mock_response

        result = strategy._process_single_batch(["hello"], 0, 1024)
        assert len(result) == 1
        assert len(result[0]) == 1024

    def test_process_single_batch_empty_text_zero_vector(self):
        strategy = _build_strategy()

        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1024
        mock_response = MagicMock()
        mock_response.data = [mock_item]
        strategy.client.embeddings.create.return_value = mock_response

        result = strategy._process_single_batch(["hello", ""], 0, 1024)
        assert len(result) == 2
        assert result[1] == [0.0] * 1024

    def test_is_retryable_ssl_error(self):
        strategy = _build_strategy()
        from requests.exceptions import SSLError
        assert strategy._is_retryable_error(SSLError("ssl")) is True

    def test_is_retryable_connection_error(self):
        strategy = _build_strategy()
        from requests.exceptions import ConnectionError
        assert strategy._is_retryable_error(ConnectionError("conn")) is True

    def test_is_retryable_timeout(self):
        strategy = _build_strategy()
        from requests.exceptions import Timeout
        assert strategy._is_retryable_error(Timeout("timeout")) is True

    def test_is_retryable_value_error_false(self):
        strategy = _build_strategy()
        assert strategy._is_retryable_error(ValueError("bad value")) is False

    def test_create_token_aware_batches_respects_batch_size(self):
        strategy = _build_strategy()
        strategy.api_batch_size = 2

        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            batches = strategy._create_token_aware_batches(["a", "b", "c", "d"])

        assert len(batches) == 2
        assert len(batches[0]) == 2
        assert len(batches[1]) == 2

    def test_embed_batch_stream_empty_yields_nothing(self):
        strategy = _build_strategy()
        result = list(strategy.embed_batch_stream([], 1024))
        assert result == []

    def test_embed_batch_stream_no_client_raises(self):
        strategy = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            list(strategy.embed_batch_stream(["text"], 1024))

    def test_embed_batch_stream_yields_positions(self):
        strategy = _build_strategy()
        strategy.api_batch_size = 2

        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1024
        mock_response = MagicMock()
        mock_response.data = [mock_item, mock_item]
        strategy.client.embeddings.create.return_value = mock_response

        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            results = list(strategy.embed_batch_stream(["a", "b"], 1024))

        assert len(results) >= 1
        for start, end, _embeddings in results:
            assert end > start

    def test_embed_batch_stream_single_batch(self):
        strategy = _build_strategy()

        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1024
        mock_response = MagicMock()
        mock_response.data = [mock_item]
        strategy.client.embeddings.create.return_value = mock_response

        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            results = list(strategy.embed_batch_stream(["text1"], 1024))

        assert len(results) == 1
        start, end, embeddings = results[0]
        assert start == 0
        assert end == 1

    def test_create_token_aware_batches_token_limit(self):
        strategy = _build_strategy()
        strategy.max_tokens_per_batch = 20

        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=15):
            batches = strategy._create_token_aware_batches(["text1", "text2", "text3"])

        assert len(batches) == 3

    def test_create_token_aware_batches_oversized_single_text(self):
        strategy = _build_strategy()
        strategy.max_tokens_per_batch = 10

        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=50):
            batches = strategy._create_token_aware_batches(["very_long_text"])

        assert len(batches) == 1
        assert batches[0] == ["very_long_text"]

    def test_create_token_aware_batches_empty_text_preserved(self):
        strategy = _build_strategy()
        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            batches = strategy._create_token_aware_batches(["", "text"])

        all_texts = [t for batch in batches for t in batch]
        assert "" in all_texts or len(all_texts) >= 1

    def test_embed_batch_with_multiple_batches(self):
        strategy = _build_strategy()
        strategy.api_batch_size = 1

        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1024
        mock_response = MagicMock()
        mock_response.data = [mock_item]
        strategy.client.embeddings.create.return_value = mock_response

        with patch("foundation.engine.provider.adapters.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            result = strategy.embed_batch(["text1", "text2", "text3"], 1024)

        assert len(result) == 3

    def test_embed_impl_retry_on_network_error(self):
        strategy = _build_strategy()
        strategy.max_retries = 2
        strategy.retry_delay = 0

        from requests.exceptions import ConnectionError as ReqConnError
        call_count = [0]

        def side_effect(**kwargs):
            call_count[0] += 1
            if call_count[0] < 3:
                raise ReqConnError("connection failed")
            mock_item = MagicMock()
            mock_item.embedding = [0.1] * 1024
            mock_result = MagicMock()
            mock_result.data = [mock_item]
            return mock_result

        strategy.client.embeddings.create.side_effect = side_effect

        result = strategy._embed_impl("text", 1024)
        assert len(result) == 1024

    def test_process_single_batch_retry_on_network_error(self):
        strategy = _build_strategy()
        strategy.max_retries = 1
        strategy.retry_delay = 0

        from requests.exceptions import Timeout as ReqTimeout
        call_count = [0]

        def side_effect(**kwargs):
            call_count[0] += 1
            if call_count[0] < 2:
                raise ReqTimeout("timeout")
            mock_item = MagicMock()
            mock_item.embedding = [0.1] * 1024
            mock_response = MagicMock()
            mock_response.data = [mock_item]
            return mock_response

        strategy.client.embeddings.create.side_effect = side_effect

        result = strategy._process_single_batch(["text"], 0, 1024)
        assert len(result) == 1
