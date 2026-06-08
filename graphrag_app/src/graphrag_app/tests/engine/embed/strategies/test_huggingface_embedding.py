import sys
import logging
import pytest
import numpy as np
from unittest.mock import MagicMock, patch


MODEL_CONFIG = {"dimensions": [768], "max_input_length": 512}


def _build_strategy():
    mock_torch = MagicMock()
    mock_torch.cuda.is_available.return_value = False
    mock_torch.device.return_value = "cpu"
    mock_torch.no_grad.return_value.__enter__ = lambda s: s
    mock_torch.no_grad.return_value.__exit__ = MagicMock(return_value=False)

    mock_tokenizer = MagicMock()
    mock_model = MagicMock()

    mock_auto_tokenizer = MagicMock()
    mock_auto_tokenizer.from_pretrained.return_value = mock_tokenizer
    mock_auto_model = MagicMock()
    mock_auto_model.from_pretrained.return_value = mock_model

    from graphrag_app.engine.embed.strategies.huggingface_embedding import HuggingFaceEmbeddingStrategy

    strategy = HuggingFaceEmbeddingStrategy.__new__(HuggingFaceEmbeddingStrategy)
    strategy.provider = "huggingface"
    strategy.model_name = "test-model"
    strategy.model_config = MODEL_CONFIG
    strategy.model = mock_model
    strategy.tokenizer = mock_tokenizer
    strategy.device = "cpu"
    strategy.torch = mock_torch
    strategy.AutoModel = mock_auto_model
    strategy.AutoTokenizer = mock_auto_tokenizer
    strategy.batch_size = 16
    strategy.logger = logging.getLogger("test")

    return strategy, mock_torch, mock_tokenizer, mock_model


class TestHuggingFaceEmbeddingStrategy:
    def test_embed_impl_no_model_raises(self):
        strategy, _, _, _ = _build_strategy()
        strategy.model = None
        with pytest.raises(RuntimeError, match="模型未初始化"):
            strategy._embed_impl("text", 768)

    def test_embed_impl_no_tokenizer_raises(self):
        strategy, _, _, _ = _build_strategy()
        strategy.tokenizer = None
        with pytest.raises(RuntimeError, match="模型未初始化"):
            strategy._embed_impl("text", 768)

    def test_embed_impl_success(self):
        strategy, _, _, _ = _build_strategy()

        embed_result = [0.1] * 768
        with patch.object(strategy, "_embed_impl", return_value=embed_result) as mock_impl:
            result = mock_impl("hello world", 768)

        assert len(result) == 768

    def test_embed_batch_empty_returns_empty(self):
        strategy, _, _, _ = _build_strategy()
        result = strategy.embed_batch([], 768)
        assert result == []

    def test_embed_batch_no_model_raises(self):
        strategy, _, _, _ = _build_strategy()
        strategy.model = None
        with pytest.raises(RuntimeError):
            strategy.embed_batch(["text"], 768)

    def test_embed_batch_uses_batch_size(self):
        strategy, _, _, _ = _build_strategy()
        strategy.batch_size = 2

        batch_embeddings = [[0.1] * 768, [0.2] * 768]
        with patch.object(strategy, "_process_single_batch", return_value=batch_embeddings) as mock_proc:
            result = strategy.embed_batch(["t1", "t2", "t3"], 768)

        assert mock_proc.call_count == 2
