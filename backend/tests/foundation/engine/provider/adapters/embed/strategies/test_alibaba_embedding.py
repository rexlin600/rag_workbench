import os
import sys
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

MODEL_CONFIG = {"dimensions": [1536]}


def _build_strategy():
    mock_ds = MagicMock()
    mock_te = MagicMock()
    mock_ds.TextEmbedding = mock_te
    sys.modules["dashscope"] = mock_ds

    with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-key"}):
        from foundation.engine.provider.adapters.embed.strategies.alibaba_cloud_embedding import (
            AlibabaCloudEmbeddingStrategy,
        )
        strategy = AlibabaCloudEmbeddingStrategy.__new__(AlibabaCloudEmbeddingStrategy)
        strategy.provider = "alibaba"
        strategy.model_name = "text-embedding-v2"
        strategy.model_config = MODEL_CONFIG
        strategy.client = mock_ds
        strategy.dashscope = mock_ds
        strategy.max_retries = 4
        strategy.request_timeout = 30.0
        strategy.short_connection = False
        strategy.retry_delay = 0
        strategy.retry_backoff = 2
        strategy.rate_limit_min_wait = 0
        strategy.api_batch_size = 25
        strategy.concurrent_threads = 3
        strategy.rate_limit_wait_tpm = 0
        strategy.rate_limit_wait_rps = 0
        strategy.max_rate_limit_wait = 1.0
        strategy._rl_event = threading.Event()
        strategy._rl_event.set()
        strategy._rl_lock = threading.Lock()
        strategy._req_interval = 0
        strategy._last_req_time = 0.0
        strategy._req_time_lock = threading.Lock()
        strategy._metrics_lock = threading.Lock()
        strategy._embed_started_at = 0.0
        strategy._completed_items = 0
        strategy._retry_count = 0
        strategy.last_batch_metrics = {}
        import logging
        strategy.logger = logging.getLogger("test")

    return strategy, mock_ds, mock_te


class TestDocStudioAlibabaEmbedding:
    def test_embed_impl_success(self):
        strategy, mock_ds, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}]}
        mock_te.call.return_value = mock_result

        result = strategy._embed_impl("test text", 1536)

        assert len(result) == 1536
        mock_te.call.assert_called_once()
        assert mock_te.call.call_args.kwargs["request_timeout"] == 30.0
        assert "timeout" not in mock_te.call.call_args.kwargs

    def test_short_connection_passes_dedicated_session(self):
        strategy, _, mock_te = _build_strategy()
        strategy.short_connection = True
        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}]}
        mock_te.call.return_value = mock_result

        strategy._embed_impl("test text", 1536)

        assert mock_te.call.call_args.kwargs["request_timeout"] == 30.0
        assert mock_te.call.call_args.kwargs["session"] is not None

    def test_embed_impl_no_client_raises(self):
        strategy, _, _ = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError, match="客户端未初始化"):
            strategy._embed_impl("text", 1536)

    def test_short_connection_string_false_is_false(self):
        strategy, _, _ = _build_strategy()
        strategy.model_config["short_connection"] = "false"

        assert strategy._read_bool("short_connection", default=True) is False

    def test_embed_impl_401_raises(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 401
        mock_result.message = "Unauthorized"
        mock_te.call.return_value = mock_result

        with pytest.raises(ValueError):
            strategy._embed_impl("text", 1536)

    def test_embed_batch_empty_returns_empty(self):
        strategy, _, _ = _build_strategy()
        result = strategy.embed_batch([], 1536)
        assert result == []

    def test_embed_batch_no_client_raises(self):
        strategy, _, _ = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            strategy.embed_batch(["text"], 1536)

    def test_embed_impl_500_retries_then_raises(self):
        strategy, _, mock_te = _build_strategy()
        strategy.max_retries = 1

        mock_result = MagicMock()
        mock_result.status_code = 500
        mock_result.message = "server error"
        mock_te.call.return_value = mock_result

        with pytest.raises(ValueError):
            strategy._embed_impl("text", 1536)

    def test_embed_impl_dimension_mismatch_logs_warning(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 768}]}
        mock_te.call.return_value = mock_result

        result = strategy._embed_impl("text", 1536)
        assert len(result) == 768

    def test_embed_batch_single_batch(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}]}
        mock_te.call.return_value = mock_result

        result = strategy.embed_batch(["single text"], 1536)
        assert len(result) == 1
        assert len(result[0]) == 1536

    def test_embed_batch_stream_empty_yields_nothing(self):
        strategy, _, _ = _build_strategy()
        result = list(strategy.embed_batch_stream([], 1536))
        assert result == []

    def test_embed_batch_stream_no_client_raises(self):
        strategy, _, _ = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            list(strategy.embed_batch_stream(["text"], 1536))

    def test_embed_batch_stream_single_batch(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}]}
        mock_te.call.return_value = mock_result

        chunks = list(strategy.embed_batch_stream(["text1"], 1536))
        assert len(chunks) == 1
        start, end, embeddings = chunks[0]
        assert start == 0
        assert end == 1
        assert len(embeddings) == 1

    def test_process_single_batch_success(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536}, {"embedding": [0.2] * 1536}]}
        mock_te.call.return_value = mock_result

        result = strategy._process_single_batch(["text1", "text2"], 0, 1536)
        assert len(result) == 2

    def test_process_single_batch_no_client_raises(self):
        strategy, _, _ = _build_strategy()
        strategy.client = None
        with pytest.raises(RuntimeError):
            strategy._process_single_batch(["text"], 0, 1536)

    def test_process_single_batch_401_raises(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 401
        mock_result.message = "Unauthorized"
        mock_te.call.return_value = mock_result

        with pytest.raises(ValueError):
            strategy._process_single_batch(["text"], 0, 1536)

    def test_process_single_batch_dimension_mismatch_logs_warning(self):
        strategy, _, mock_te = _build_strategy()

        mock_result = MagicMock()
        mock_result.status_code = 200
        mock_result.output = {"embeddings": [{"embedding": [0.1] * 768}]}
        mock_te.call.return_value = mock_result

        result = strategy._process_single_batch(["text"], 0, 1536)
        assert len(result[0]) == 768

    def test_is_retryable_ssl_error(self):
        strategy, _, _ = _build_strategy()
        import ssl
        assert strategy._is_retryable_error(ssl.SSLError("ssl error")) is True

    def test_is_retryable_connection_error(self):
        strategy, _, _ = _build_strategy()
        from requests.exceptions import ConnectionError
        assert strategy._is_retryable_error(ConnectionError("conn")) is True

    def test_is_retryable_timeout(self):
        strategy, _, _ = _build_strategy()
        from requests.exceptions import Timeout
        assert strategy._is_retryable_error(Timeout("timeout")) is True

    def test_is_retryable_value_error_false(self):
        strategy, _, _ = _build_strategy()
        assert strategy._is_retryable_error(ValueError("bad value")) is False

    def test_embed_batch_splits_into_sub_batches(self):
        strategy, _, mock_te = _build_strategy()
        strategy.api_batch_size = 2

        call_inputs = []

        def capture_call(**kwargs):
            call_inputs.append(kwargs["input"])
            mock_result = MagicMock()
            mock_result.status_code = 200
            texts = kwargs["input"] if isinstance(kwargs["input"], list) else [kwargs["input"]]
            mock_result.output = {"embeddings": [{"embedding": [0.1] * 1536} for _ in texts]}
            return mock_result

        mock_te.call.side_effect = capture_call

        result = strategy.embed_batch(["a", "b", "c"], 1536)
        assert len(result) == 3
        assert all(len(batch) <= 2 for batch in call_inputs)

    def test_embed_batch_stream_keeps_only_configured_batches_in_flight(self):
        strategy, _, mock_te = _build_strategy()
        strategy.api_batch_size = 2
        strategy.concurrent_threads = 2
        active_calls = 0
        max_active_calls = 0
        active_lock = threading.Lock()

        def delayed_call(**kwargs):
            nonlocal active_calls, max_active_calls
            with active_lock:
                active_calls += 1
                max_active_calls = max(max_active_calls, active_calls)
            time.sleep(0.02)
            with active_lock:
                active_calls -= 1
            result = MagicMock()
            result.status_code = 200
            result.output = {
                "embeddings": [{"embedding": [0.1] * 1536} for _ in kwargs["input"]]
            }
            return result

        mock_te.call.side_effect = delayed_call
        chunks = list(strategy.embed_batch_stream([str(i) for i in range(10)], 1536))

        assert len(chunks) == 5
        assert max_active_calls <= 2
        assert strategy.last_batch_metrics["concurrency"] == 2
        assert strategy.last_batch_metrics["throughput_per_second"] > 0
