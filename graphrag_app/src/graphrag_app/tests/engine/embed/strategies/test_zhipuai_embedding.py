import os
import pytest
from unittest.mock import MagicMock, patch


MODEL_CONFIG = {"dimensions": [1024], "max_input_length": 8192}


def _build_strategy():
    import sys
    mock_zai = MagicMock()
    mock_client = MagicMock()
    mock_zai.ZhipuAiClient.return_value = mock_client
    sys.modules.setdefault("zai", mock_zai)

    with patch.dict(os.environ, {"ZHIPUAI_API_KEY": "test-key"}):
        from graphrag_app.engine.embed.strategies.zhipuai_embedding import ZhipuAIEmbeddingStrategy
        strategy = ZhipuAIEmbeddingStrategy.__new__(ZhipuAIEmbeddingStrategy)
        strategy.provider = "zhipuai"
        strategy.model_name = "embedding-3"
        strategy.model_config = MODEL_CONFIG
        strategy.client = mock_client
        strategy.ZhipuAiClient = mock_zai.ZhipuAiClient
        strategy.max_retries = 3
        strategy.retry_delay = 0
        strategy.retry_backoff = 2
        strategy.api_batch_size = 64
        strategy.max_tokens_per_batch = 8192
        strategy.concurrent_threads = 5
        strategy.model_dimensions = {"embedding-3": [1024, 768, 512], "embedding-2": [1024]}
        import logging
        strategy.logger = logging.getLogger("test")
        # tokenizer_path 是只读 property，通过 model_config 控制，无需单独赋值
        return strategy, mock_client


class TestZhipuAIEmbeddingStrategy:
    def test_embed_impl_success(self):
        strategy, mock_client = _build_strategy()

        mock_result = MagicMock()
        mock_result.data = [MagicMock(embedding=[0.1] * 1024)]
        mock_client.embeddings.create.return_value = mock_result

        result = strategy._embed_impl("hello world", 1024)
        assert len(result) == 1024

    def test_embed_impl_no_client_raises(self):
        strategy, _ = _build_strategy()
        strategy.client = None

        with pytest.raises(RuntimeError, match="客户端未初始化"):
            strategy._embed_impl("text", 1024)

    def test_embed_impl_empty_response_raises(self):
        strategy, mock_client = _build_strategy()
        mock_result = MagicMock()
        mock_result.data = []
        mock_client.embeddings.create.return_value = mock_result

        with pytest.raises(ValueError, match="空响应"):
            strategy._embed_impl("text", 1024)

    def test_embed_batch_empty_returns_empty(self):
        strategy, _ = _build_strategy()
        result = strategy.embed_batch([], 1024)
        assert result == []

    def test_embed_batch_no_client_raises(self):
        strategy, _ = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            strategy.embed_batch(["text"], 1024)

    def test_process_single_batch_empty_texts_raises(self):
        strategy, _ = _build_strategy()
        with pytest.raises(ValueError, match="没有有效文本"):
            import asyncio
            from concurrent.futures import ThreadPoolExecutor
            strategy._process_single_batch(["", "  "], 0, 1024)

    def test_process_single_batch_success(self):
        strategy, mock_client = _build_strategy()
        mock_result = MagicMock()
        mock_result.data = [MagicMock(embedding=[0.2] * 1024)]
        mock_client.embeddings.create.return_value = mock_result

        result = strategy._process_single_batch(["valid text"], 0, 1024)
        assert len(result) == 1

    def test_is_retryable_error_connection(self):
        strategy, _ = _build_strategy()
        from requests.exceptions import ConnectionError
        assert strategy._is_retryable_error(ConnectionError()) is True

    def test_is_retryable_error_value_error_not_retryable(self):
        strategy, _ = _build_strategy()
        assert strategy._is_retryable_error(ValueError("bad")) is False

    def test_create_token_aware_batches_splits_large(self):
        strategy, _ = _build_strategy()
        strategy.api_batch_size = 2
        texts = ["a", "b", "c", "d", "e"]

        with patch("graphrag_app.engine.embed.strategies.zhipuai_embedding.count_tokens", return_value=10):
            batches = strategy._create_token_aware_batches(texts)

        assert len(batches) >= 2
        total = sum(len(b) for b in batches)
        assert total == 5

    def test_embed_batch_stream_empty_yields_nothing(self):
        strategy, _ = _build_strategy()
        chunks = list(strategy.embed_batch_stream([], 1024))
        assert chunks == []
